"""
Health and status endpoints for observability.

/health — simple liveness check, no DB call
/status — per-collector last-run status from CollectorStatus table
/refresh — manually trigger a collection run (useful for external cron on free-tier hosting)
"""

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlmodel import select, text

from app.database import get_session
from app.models import CollectorStatus

router = APIRouter(tags=["Observability"])


@router.get("/health")
def health():
    """Simple liveness check. No database call — always responds if the app is running."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ready")
def readiness():
    """Readiness probe that verifies the configured database is reachable."""
    try:
        with get_session() as session:
            session.exec(text("SELECT 1")).one()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is not ready") from exc

    return {"status": "ready", "timestamp": datetime.now(timezone.utc).isoformat()}


@router.get("/status")
def status():
    """Per-collector last-run status. Shows when each collector last ran, whether it
    succeeded, how many records it processed, and any error message."""
    with get_session() as session:
        rows = session.exec(select(CollectorStatus)).all()

    if not rows:
        return {"message": "No collectors have run yet. POST /refresh to trigger a collection."}

    return {
        row.platform_name: {
            "last_run": row.last_run_timestamp.isoformat() if row.last_run_timestamp else None,
            "status": row.last_status,
            "records_processed": row.records_processed,
            "last_error": row.last_error_message,
        }
        for row in rows
    }


@router.post("/refresh")
async def refresh(background_tasks: BackgroundTasks):
    """Manually trigger a full collection run. Runs asynchronously in the background —
    returns immediately. Use GET /status to monitor progress.

    Returns 409 if a refresh is already in progress.
    """
    from app.jobs import refresh_all_collectors, is_refresh_running

    if is_refresh_running():
        raise HTTPException(
            status_code=409,
            detail="A refresh is already in progress. Use GET /status to monitor progress.",
        )

    background_tasks.add_task(refresh_all_collectors)
    return {
        "message": "Refresh started in background. Use GET /status to monitor progress.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
