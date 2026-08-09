"""
Workflow REST API endpoints.

GET /workflows — all workflows with filters (platform, country, min_score, pagination)
GET /workflows/top — top N by popularity_score
GET /workflows/{platform} — platform-specific (youtube, forum, n8n_templates, github)

All endpoints include seed-data fallback: if the database is empty (first run, or
all collectors failed), we serve from seed_data.json with an X-Data-Source header
so the consumer knows the data source.
"""

import json
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response
from sqlmodel import select

from app.database import get_session
from app.models import Workflow

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Workflows"])

SEED_PATH = Path(__file__).resolve().parent.parent.parent / "seed_data.json"
VALID_PLATFORMS = {"youtube", "forum", "n8n_templates", "github", "google"}


def _load_seed_data() -> list[dict]:
    """Load the committed seed dataset. Returns empty list if file missing/corrupt."""
    try:
        if SEED_PATH.exists():
            with open(SEED_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.warning(f"Failed to load seed data from {SEED_PATH}: {e}")
    return []


def _safe_float(val: float | None, decimals: int = 6) -> float | None:
    """Sanitize float values for JSON output.

    Python's json.dumps outputs 'Infinity'/'NaN' for inf/nan,
    which is invalid JSON per RFC 8259. Replace with None.
    """
    if val is None:
        return None
    import math
    if math.isnan(val) or math.isinf(val):
        return None
    return round(val, decimals)


def _workflow_to_response(w: Workflow) -> dict:
    """Convert a Workflow DB row to the assignment-specified JSON shape."""
    # Build popularity_metrics with only non-null fields
    metrics = {}
    if w.views is not None:
        metrics["views"] = w.views
    if w.likes is not None:
        metrics["likes"] = w.likes
    if w.comments is not None:
        metrics["comments"] = w.comments
    if w.replies is not None:
        metrics["replies"] = w.replies
    if w.contributors is not None:
        metrics["contributors"] = w.contributors
    if w.stars is not None:
        metrics["stars"] = w.stars
    if w.forks is not None:
        metrics["forks"] = w.forks
    if w.trend_interest is not None:
        metrics["google_trends_interest"] = _safe_float(w.trend_interest, 2)
    if w.trend_momentum is not None:
        metrics["google_trends_momentum"] = _safe_float(w.trend_momentum, 2)
    ratio_ltv = _safe_float(w.like_to_view_ratio)
    if ratio_ltv is not None:
        metrics["like_to_view_ratio"] = ratio_ltv
    ratio_ctv = _safe_float(w.comment_to_view_ratio)
    if ratio_ctv is not None:
        metrics["comment_to_view_ratio"] = ratio_ctv

    return {
        "workflow": w.name,
        "platform": w.platform,
        "popularity_metrics": metrics,
        "popularity_score": _safe_float(w.popularity_score, 4) or 0.0,
        "country": w.country,
        "country_inferred": w.country_inferred,
        "country_basis": w.country_basis,
        "source_url": w.source_url,
        "description": w.description,
        "evidence_metadata": w.source_metadata,
        "last_updated_at": w.last_updated_at.isoformat() if w.last_updated_at else None,
    }



def _apply_seed_fallback(
    response: Response,
    platform: Optional[str] = None,
    country: Optional[str] = None,
    min_score: Optional[float] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """Fallback to seed_data.json when DB is empty."""
    response.headers["X-Data-Source"] = "CACHED_FALLBACK"
    seed = _load_seed_data()
    if platform:
        seed = [w for w in seed if w.get("platform") == platform]
    if country:
        seed = [w for w in seed if w.get("country") == country]
    if min_score is not None:
        seed = [w for w in seed if w.get("popularity_score", 0) >= min_score]
    response.headers["X-Total-Count"] = str(len(seed))
    return seed[offset : offset + limit]


@router.get("/workflows")
def list_workflows(
    response: Response,
    platform: Optional[str] = Query(None, description="Filter by platform: youtube, forum, n8n_templates, github"),
    country: Optional[str] = Query(None, description="Filter by country: US, IN"),
    min_score: Optional[float] = Query(None, ge=0, le=1, description="Minimum popularity score (0-1)"),
    limit: int = Query(50, ge=1, le=500, description="Results per page"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
):
    """Return all workflows with optional filters.

    Supports filtering by platform, country, minimum popularity score, and pagination.
    Falls back to seed_data.json if the database is empty.
    """
    with get_session() as session:
        # Check if DB has ANY workflows before applying fallback
        from sqlmodel import func
        db_total = session.exec(select(func.count()).select_from(Workflow)).one()

        if db_total == 0:
            return _apply_seed_fallback(response, platform, country, min_score, limit, offset)

        query = select(Workflow)
        if platform:
            if platform not in VALID_PLATFORMS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid platform '{platform}'. Valid: {sorted(VALID_PLATFORMS)}",
                )
            query = query.where(Workflow.platform == platform)
        if country:
            query = query.where(Workflow.country == country.upper())
        if min_score is not None:
            query = query.where(Workflow.popularity_score >= min_score)

        # Get filtered count before pagination
        count_query = select(func.count()).select_from(Workflow)
        if platform:
            count_query = count_query.where(Workflow.platform == platform)
        if country:
            count_query = count_query.where(Workflow.country == country.upper())
        if min_score is not None:
            count_query = count_query.where(Workflow.popularity_score >= min_score)
        total = session.exec(count_query).one()

        results = session.exec(
            query.order_by(Workflow.popularity_score.desc(), Workflow.id.asc()).offset(offset).limit(limit)
        ).all()

    response.headers["X-Data-Source"] = "LIVE"
    response.headers["X-Total-Count"] = str(total)
    return [_workflow_to_response(w) for w in results]


@router.get("/workflows/top")
def top_workflows(
    response: Response,
    limit: int = Query(20, ge=1, le=100, description="Number of top workflows to return"),
):
    """Return the top N workflows ranked by popularity_score (descending).

    This is a fast query — popularity_score is materialized and indexed.
    """
    with get_session() as session:
        from sqlmodel import func
        db_total = session.exec(select(func.count()).select_from(Workflow)).one()

        if db_total == 0:
            return _apply_seed_fallback(response, limit=limit)

        results = session.exec(
            select(Workflow).order_by(Workflow.popularity_score.desc(), Workflow.id.asc()).limit(limit)
        ).all()

    response.headers["X-Data-Source"] = "LIVE"
    response.headers["X-Total-Count"] = str(len(results))
    return [_workflow_to_response(w) for w in results]


@router.get("/workflows/{platform}")
def workflows_by_platform(
    platform: str,
    response: Response,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Return all workflows for a specific platform.

    Valid platforms: youtube, forum, n8n_templates, github
    """
    if platform not in VALID_PLATFORMS:
        raise HTTPException(
            status_code=404,
            detail=f"Platform '{platform}' not found. Valid platforms: {sorted(VALID_PLATFORMS)}",
        )

    with get_session() as session:
        from sqlmodel import func
        db_total = session.exec(select(func.count()).select_from(Workflow)).one()

        if db_total == 0:
            return _apply_seed_fallback(response, platform=platform, limit=limit, offset=offset)

        total = session.exec(
            select(func.count()).select_from(Workflow).where(Workflow.platform == platform)
        ).one()

        results = session.exec(
            select(Workflow)
            .where(Workflow.platform == platform)
            .order_by(Workflow.popularity_score.desc(), Workflow.id.asc())
            .offset(offset)
            .limit(limit)
        ).all()

    response.headers["X-Data-Source"] = "LIVE"
    response.headers["X-Total-Count"] = str(total)
    return [_workflow_to_response(w) for w in results]
