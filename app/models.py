"""
SQLModel table definitions for the n8n Workflow Popularity System.

Two tables:
  - Workflow: stores collected workflow data, metrics, scores, and country segmentation.
  - CollectorStatus: tracks the last run status of each platform collector.

Design decisions:
  - platform_id is unique per row — the upsert natural key is (platform, platform_id).
  - popularity_score is MATERIALIZED at write time (not computed on read) for fast queries.
  - country_inferred is always True — we never have ground-truth geography in this pipeline.
  - trends_data is a JSON blob for optional Google Trends enrichment.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Column, Field, JSON, SQLModel


def _utcnow() -> datetime:
    """Return current UTC time as a timezone-aware datetime."""
    return datetime.now(timezone.utc)


class Workflow(SQLModel, table=True):
    """A single workflow entry collected from any platform."""

    __table_args__ = (
        UniqueConstraint("platform", "platform_id", name="uq_platform_platform_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)


    # --- Identity ---
    name: str = Field(index=True)
    platform: str = Field(index=True)  # "youtube" | "forum" | "n8n_templates" | "github"
    platform_id: str  # Natural key per platform: video ID, topic ID, template ID, repo full_name
    source_url: str
    description: Optional[str] = None

    # --- Raw metrics (nullable — not every platform has every field) ---
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    replies: Optional[int] = None
    contributors: Optional[int] = None
    stars: Optional[int] = None
    forks: Optional[int] = None

    # --- Google Trends evidence (relative 0-100 interest index) ---
    trend_interest: Optional[float] = None
    trend_momentum: Optional[float] = None
    source_metadata: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # --- Derived ratios ---
    like_to_view_ratio: Optional[float] = None
    comment_to_view_ratio: Optional[float] = None

    # --- Scoring — materialized at write time, not computed per API call ---
    popularity_score: float = Field(default=0.0, index=True)

    # --- Country segmentation — always explicit about being inferred ---
    country: Optional[str] = Field(default=None, index=True)  # "US" | "IN" | None
    country_inferred: bool = Field(default=True)
    country_basis: Optional[str] = None  # Human-readable heuristic explanation

    # --- Trends enrichment (optional JSON blob) ---
    trends_data: Optional[dict] = Field(default=None, sa_column=Column(JSON))

    # --- Timestamps ---
    first_seen_at: datetime = Field(default_factory=_utcnow)
    last_updated_at: datetime = Field(default_factory=_utcnow)


class CollectorStatus(SQLModel, table=True):
    """Tracks the last run status of each platform collector for observability."""

    platform_name: str = Field(primary_key=True)  # "n8n_templates" | "youtube" | "discourse" | "github" | "trends"
    last_run_timestamp: Optional[datetime] = None
    last_status: str = "NEVER_RUN"  # "SUCCESS" | "PARTIAL" | "FAILURE" | "NEVER_RUN"
    records_processed: int = 0
    last_error_message: Optional[str] = None
