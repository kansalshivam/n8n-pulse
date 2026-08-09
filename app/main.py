"""
n8n Workflow Popularity System — FastAPI Application Entry Point.

This is the main application module. It:
  1. Creates the FastAPI app with a lifespan context manager (not the deprecated @app.on_event).
  2. On startup: creates DB tables + starts APScheduler with a daily cron job.
  3. On shutdown: cleanly stops the scheduler.
  4. Registers all API routers (/health, /status, /refresh, /workflows, etc.).
  5. Adds CORS middleware (permissive — this is a demo/take-home, not multi-tenant SaaS).
"""

import logging
from contextlib import asynccontextmanager
from datetime import timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import create_db_and_tables

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# --- Scheduler (APScheduler 3.x AsyncIOScheduler) ---
scheduler = AsyncIOScheduler(timezone=timezone.utc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown logic.

    Startup:
      - Create database tables (safe to call multiple times).
      - Register the daily cron job for automated data collection.
      - Start the scheduler.

    Shutdown:
      - Stop the scheduler cleanly.
    """
    # --- Startup ---
    logger.info("Starting n8n Workflow Popularity System...")
    create_db_and_tables()
    logger.info("Database tables created/verified.")

    # Import here to avoid circular imports
    from app.jobs import refresh_all_collectors

    scheduler.add_job(
        refresh_all_collectors,
        trigger="cron",
        hour=settings.CRON_HOUR,
        minute=settings.CRON_MINUTE,
        id="daily_refresh",
        replace_existing=True,
        max_instances=1,  # Prevent overlapping runs
    )
    scheduler.start()
    logger.info(
        f"Scheduler started. Daily refresh at {settings.CRON_HOUR:02d}:{settings.CRON_MINUTE:02d} UTC."
    )

    yield  # --- App is running ---

    # --- Shutdown ---
    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped. Application shutting down.")


# --- FastAPI App ---
app = FastAPI(
    title="n8n Workflow Popularity System",
    description=(
        "Identifies and ranks the most popular n8n automation workflows across "
        "YouTube, n8n Community Forum, n8n Templates, and GitHub. "
        "Provides REST API access to scored, segmented workflow data with "
        "automated daily collection."
    ),
    version="1.1.0",
    lifespan=lifespan,
)

# --- CORS (permissive for demo — no credentials needed since API has no auth) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Register routers ---
from app.api.status import router as status_router
from app.api.workflows import router as workflows_router
from app.api.insights import router as insights_router
from app.api.dashboard import router as dashboard_router

app.include_router(status_router)
app.include_router(workflows_router)
app.include_router(insights_router)
app.include_router(dashboard_router)

logger.info("All routers registered. Application ready.")
