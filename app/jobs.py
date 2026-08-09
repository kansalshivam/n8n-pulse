"""
Cron orchestration for the n8n Workflow Popularity System.

The `refresh_all_collectors()` function is called by:
  - APScheduler's daily cron job (configured in main.py lifespan)
  - POST /refresh endpoint (manual trigger)

Design:
  - Each collector runs independently — one failure never prevents others from running.
  - CollectorStatus is updated after each collector finishes (success or failure).
  - After all collectors: scoring engine recalculates all popularity_score values.
  - After scoring: optional trends enrichment is applied (never blocks).
  - An asyncio.Lock prevents concurrent refresh executions.
"""

import asyncio
import logging
import re
from datetime import datetime, timezone

from app.database import get_session
from app.models import CollectorStatus, Workflow

logger = logging.getLogger(__name__)

# Module-level lock prevents overlapping refresh executions
_refresh_lock = asyncio.Lock()


def _sanitize_error(error: Exception) -> str:
    """Strip potential API keys/tokens from error messages before storage.

    Prevents credential leakage via GET /status endpoint.
    Covers both URL query params (?key=...) and HTTP headers (Authorization: Bearer ...).
    """
    msg = str(error)[:500]
    # Strip key=... and token=... from URLs
    msg = re.sub(r'[?&](key|token|access_token|api_key)=[^&\s"\']+', r'?\1=REDACTED', msg, flags=re.IGNORECASE)
    # Strip Authorization/Bearer headers from httpx/httplib2 error representations
    msg = re.sub(r'(Authorization:\s*)(Bearer\s+)?[^\s,\'"}\]]+', r'\1REDACTED', msg, flags=re.IGNORECASE)
    # Strip standalone Bearer tokens (e.g., in curl-style output)
    msg = re.sub(r'(Bearer\s+)[A-Za-z0-9_\-\.]+', r'\1REDACTED', msg, flags=re.IGNORECASE)
    return msg


async def refresh_all_collectors():
    """Run all collectors, update statuses, and recalculate scores.

    This function is designed to be safe to call from both:
      - APScheduler's AsyncIOScheduler (async context)
      - FastAPI's BackgroundTasks (async context)

    It NEVER raises — all exceptions are caught, logged, and recorded in CollectorStatus.
    Uses an asyncio.Lock to prevent concurrent executions.
    """
    if _refresh_lock.locked():
        logger.warning("Refresh already in progress. Skipping.")
        return

    async with _refresh_lock:
        logger.info("=== Starting full collection refresh ===")

        # Import collectors here to avoid circular imports and to allow
        # the app to boot even if a collector has an import error
        from app.collectors.n8n_templates import collect_n8n_templates
        from app.collectors.youtube import collect_youtube_videos
        from app.collectors.discourse import collect_discourse_workflows
        from app.collectors.github_collector import collect_github_repos
        from app.collectors.google_trends import collect_google_trends
        from app.collectors.trends import collect_trends_enrichment
        from app.scoring import compute_and_store_scores, upsert_workflows

        collectors = {
            "n8n_templates": collect_n8n_templates,
            "youtube": collect_youtube_videos,
            "discourse": collect_discourse_workflows,
            "github": collect_github_repos,
            "google": collect_google_trends,
        }

        all_results: dict[str, list[dict]] = {}

        for name, fn in collectors.items():
            logger.info(f"Running collector: {name}")
            status = CollectorStatus(
                platform_name=name,
                last_run_timestamp=datetime.now(timezone.utc),
            )
            try:
                # Handle both async and sync collectors properly
                if asyncio.iscoroutinefunction(fn):
                    result = await fn()
                else:
                    # Run sync collectors in a thread to avoid blocking the event loop
                    result = await asyncio.to_thread(fn)

                all_results[name] = result
                status.last_status = "SUCCESS"
                status.records_processed = len(result)
                status.last_error_message = None
                logger.info(f"Collector {name}: SUCCESS — {len(result)} records")

            except Exception as e:
                logger.exception(f"Collector {name}: FAILED — {e}")
                all_results[name] = []
                status.last_status = "FAILURE"
                status.records_processed = 0
                status.last_error_message = _sanitize_error(e)

            finally:
                # Persist collector status
                with get_session() as session:
                    existing = session.get(CollectorStatus, name)
                    if existing:
                        existing.last_run_timestamp = status.last_run_timestamp
                        existing.last_status = status.last_status
                        existing.records_processed = status.records_processed
                        existing.last_error_message = status.last_error_message
                        session.add(existing)
                    else:
                        session.add(status)
                    session.commit()

        # --- Upsert all collected workflows AND recalculate scores atomically ---
        # Single session: if scoring fails, upserts are also rolled back.
        total_upserted = 0
        with get_session() as session:
            for platform_name, results in all_results.items():
                if results:
                    count = upsert_workflows(session, results)
                    total_upserted += count
                    logger.info(f"Upserted {count} workflows from {platform_name}")

            # Score within the same session — no separate commit between upsert and scoring
            logger.info("Recalculating popularity scores...")
            compute_and_store_scores(session=session)

            # Single commit: upserts + scores persisted together
            session.commit()
        logger.info(f"Scoring complete. Total workflows upserted this run: {total_upserted}")

        # --- Optional: Trends enrichment (NEVER blocks) ---
        trends_status = CollectorStatus(
            platform_name="trends",
            last_run_timestamp=datetime.now(timezone.utc),
        )
        try:
            trends_data = collect_trends_enrichment()
            trends_status.last_status = "SUCCESS" if trends_data else "PARTIAL"
            trends_status.records_processed = sum(len(v) for v in trends_data.values()) if trends_data else 0
            trends_status.last_error_message = None
            logger.info(f"Trends enrichment: {trends_status.last_status}")

            # Wire trends data to matching Workflow rows
            if trends_data:
                _store_trends_data(trends_data)

        except Exception as e:
            logger.warning(f"Trends enrichment failed (non-blocking): {e}")
            trends_status.last_status = "FAILURE"
            trends_status.records_processed = 0
            trends_status.last_error_message = _sanitize_error(e)
        finally:
            with get_session() as session:
                existing = session.get(CollectorStatus, "trends")
                if existing:
                    existing.last_run_timestamp = trends_status.last_run_timestamp
                    existing.last_status = trends_status.last_status
                    existing.records_processed = trends_status.records_processed
                    existing.last_error_message = trends_status.last_error_message
                    session.add(existing)
                else:
                    session.add(trends_status)
                session.commit()

        logger.info("=== Collection refresh complete ===")


def _store_trends_data(trends_data: dict) -> None:
    """Write Google Trends enrichment data to matching Workflow rows.

    Previously missing — trends data was collected but never saved.

    Matching strategy: for each trend keyword, find workflows whose name contains
    the keyword (case-insensitive) and attach the trend data as JSON.
    """
    import json
    from sqlmodel import select

    with get_session() as session:
        stored_count = 0
        for keyword, trend_entries in trends_data.items():
            if not trend_entries:
                continue
            # Find workflows matching this keyword
            workflows = session.exec(
                select(Workflow).where(Workflow.name.ilike(f"%{keyword}%"))
            ).all()
            for w in workflows:
                # Merge with existing trends_data if any
                existing = w.trends_data or {}
                existing[keyword] = trend_entries
                w.trends_data = existing
                session.add(w)
                stored_count += 1
        session.commit()
        if stored_count:
            logger.info(f"Trends enrichment: updated {stored_count} workflow rows.")


def is_refresh_running() -> bool:
    """Check if a refresh is currently in progress. Used by POST /refresh endpoint."""
    return _refresh_lock.locked()
