"""Scheduled and on-demand collection orchestration."""

import asyncio
import logging
import re
from datetime import datetime, timezone

from app.database import get_session
from app.models import CollectorStatus

logger = logging.getLogger(__name__)
_refresh_lock = asyncio.Lock()


def _sanitize_error(error: Exception) -> str:
    """Remove likely credentials before a collector error is persisted or exposed."""
    message = str(error)[:500]
    message = re.sub(
        r'[?&](key|token|access_token|api_key)=[^&\s"\']+',
        r'?\1=REDACTED',
        message,
        flags=re.IGNORECASE,
    )
    message = re.sub(
        r'(Authorization:\s*)(Bearer\s+)?[^\s,\'"}\]]+',
        r'\1REDACTED',
        message,
        flags=re.IGNORECASE,
    )
    return re.sub(r'(Bearer\s+)[A-Za-z0-9_\-.]+', r'\1REDACTED', message, flags=re.IGNORECASE)


def _save_status(status: CollectorStatus) -> None:
    """Upsert one collector run record independently of the data transaction."""
    with get_session() as session:
        existing = session.get(CollectorStatus, status.platform_name)
        if existing:
            existing.last_run_timestamp = status.last_run_timestamp
            existing.last_status = status.last_status
            existing.records_processed = status.records_processed
            existing.last_error_message = status.last_error_message
            session.add(existing)
        else:
            session.add(status)
        session.commit()


async def refresh_all_collectors() -> None:
    """Collect every source, atomically persist records and scores, and never raise.

    Each collector is isolated: one source can fail without preventing other
    sources from being refreshed. Status records are intentionally committed
    separately so operational evidence survives a data-transaction rollback.
    """
    if _refresh_lock.locked():
        logger.warning("Refresh already in progress; skipping overlapping request.")
        return

    async with _refresh_lock:
        from app.collectors.discourse import collect_discourse_workflows
        from app.collectors.github_collector import collect_github_repos
        from app.collectors.google_trends import collect_google_trends
        from app.collectors.n8n_templates import collect_n8n_templates
        from app.collectors.youtube import collect_youtube_videos
        from app.scoring import compute_and_store_scores, upsert_workflows

        collectors = {
            "n8n_templates": collect_n8n_templates,
            "youtube": collect_youtube_videos,
            "discourse": collect_discourse_workflows,
            "github": collect_github_repos,
            "google": collect_google_trends,
        }
        results_by_platform: dict[str, list[dict]] = {}

        logger.info("Starting full collection refresh.")
        for platform, collector in collectors.items():
            status = CollectorStatus(
                platform_name=platform,
                last_run_timestamp=datetime.now(timezone.utc),
            )
            try:
                result = await collector() if asyncio.iscoroutinefunction(collector) else await asyncio.to_thread(collector)
                results_by_platform[platform] = result
                status.last_status = "SUCCESS"
                status.records_processed = len(result)
                logger.info("Collector %s succeeded with %s records.", platform, len(result))
            except Exception as exc:  # source failures must not abort a full refresh
                logger.exception("Collector %s failed.", platform)
                results_by_platform[platform] = []
                status.last_status = "FAILURE"
                status.last_error_message = _sanitize_error(exc)
            _save_status(status)

        try:
            total_upserted = 0
            with get_session() as session:
                for records in results_by_platform.values():
                    if records:
                        total_upserted += upsert_workflows(session, records)
                compute_and_store_scores(session=session)
                session.commit()
            logger.info("Refresh committed successfully: %s records upserted.", total_upserted)
        except Exception:
            logger.exception("Refresh persistence transaction rolled back.")

        logger.info("Collection refresh complete.")


def is_refresh_running() -> bool:
    """Return whether a collection job currently owns the refresh lock."""
    return _refresh_lock.locked()
