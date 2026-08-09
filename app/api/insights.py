"""Operator-facing portfolio insights and data-quality endpoints."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Response
from sqlmodel import select

from app.api.workflows import _load_seed_data
from app.database import get_session
from app.models import Workflow

router = APIRouter(prefix="/insights", tags=["Insights"])


def _seed_overview(seed: list[dict]) -> dict[str, Any]:
    scores = [item.get("popularity_score") for item in seed if isinstance(item.get("popularity_score"), (int, float))]
    return {
        "total_records": len(seed),
        "platforms": dict(sorted(Counter(item.get("platform", "unknown") for item in seed).items())),
        "countries": dict(sorted(Counter(item.get("country") or "unavailable" for item in seed).items())),
        "score_range": {"min": min(scores) if scores else None, "max": max(scores) if scores else None},
        "latest_record_at": max((item.get("last_updated_at") for item in seed if item.get("last_updated_at")), default=None),
    }


@router.get("/overview")
def portfolio_overview(response: Response):
    """Summarize data coverage, score distribution, and freshness for operators."""
    with get_session() as session:
        rows = session.exec(select(Workflow)).all()

    if not rows:
        response.headers["X-Data-Source"] = "CACHED_FALLBACK"
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "data_source": "CACHED_FALLBACK",
            **_seed_overview(_load_seed_data()),
        }

    scores = [row.popularity_score for row in rows]
    response.headers["X-Data-Source"] = "LIVE"
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_source": "LIVE",
        "total_records": len(rows),
        "platforms": dict(sorted(Counter(row.platform for row in rows).items())),
        "countries": dict(sorted(Counter(row.country or "unavailable" for row in rows).items())),
        "score_range": {"min": min(scores), "max": max(scores)},
        "latest_record_at": max(row.last_updated_at for row in rows).isoformat(),
    }


@router.get("/quality")
def data_quality(response: Response):
    """Report transparent, machine-readable quality checks for the live dataset."""
    with get_session() as session:
        rows = session.exec(select(Workflow)).all()

    if not rows:
        seed = _load_seed_data()
        response.headers["X-Data-Source"] = "CACHED_FALLBACK"
        invalid_urls = sum(
            not urlparse(str(item.get("source_url", ""))).scheme
            for item in seed
        )
        out_of_range_scores = sum(
            not isinstance(item.get("popularity_score"), (int, float))
            or not 0 <= item["popularity_score"] <= 1
            for item in seed
        )
        return {
            "data_source": "CACHED_FALLBACK",
            "records_checked": len(seed),
            "checks": {
                "invalid_source_urls": invalid_urls,
                "scores_outside_unit_range": out_of_range_scores,
                "country_labels_missing": sum(item.get("country") is None for item in seed),
            },
        }

    response.headers["X-Data-Source"] = "LIVE"
    return {
        "data_source": "LIVE",
        "records_checked": len(rows),
        "checks": {
            "invalid_source_urls": sum(not urlparse(row.source_url).scheme for row in rows),
            "scores_outside_unit_range": sum(not 0 <= row.popularity_score <= 1 for row in rows),
            "country_labels_missing": sum(row.country is None for row in rows),
            "google_records_missing_provenance": sum(
                row.platform == "google" and not row.source_metadata for row in rows
            ),
        },
    }
