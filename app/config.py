"""
Configuration management for n8n Workflow Popularity System.

Loads settings from environment variables (via .env file) with sensible defaults.
All config is centralized here — no other module reads os.environ directly.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)


class Settings:
    """Application settings loaded from environment variables."""

    # --- Required ---
    YOUTUBE_API_KEY: str = os.environ.get("YOUTUBE_API_KEY", "")
    SERPAPI_KEY: str = os.environ.get("SERPAPI_KEY", "")

    # --- Optional ---
    GITHUB_TOKEN: str | None = os.environ.get("GITHUB_TOKEN") or None

    # --- Database ---
    DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite:///./app.db")

    # --- Logging ---
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")

    # --- Cron Schedule (UTC, 24h) ---
    CRON_HOUR: int = int(os.environ.get("CRON_HOUR", "3"))
    CRON_MINUTE: int = int(os.environ.get("CRON_MINUTE", "0"))

    # --- Collector Base URLs ---
    N8N_API_BASE_URL: str = os.environ.get("N8N_API_BASE_URL", "https://api.n8n.io")
    DISCOURSE_BASE_URL: str = os.environ.get("DISCOURSE_BASE_URL", "https://community.n8n.io")
    COLLECTOR_USER_AGENT: str = os.environ.get(
        "COLLECTOR_USER_AGENT", "n8n-workflow-popularity-tracker/1.0"
    )

    # --- Google Trends collector ---
    GOOGLE_TRENDS_TIMEFRAME: str = os.environ.get("GOOGLE_TRENDS_TIMEFRAME", "today 12-m")
    GOOGLE_TRENDS_MAX_RETRIES: int = int(os.environ.get("GOOGLE_TRENDS_MAX_RETRIES", "2"))
    GOOGLE_TRENDS_RETRY_WAIT: float = float(os.environ.get("GOOGLE_TRENDS_RETRY_WAIT", "5"))


# Singleton instance — import this everywhere
settings = Settings()
