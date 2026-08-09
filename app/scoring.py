"""
Scoring, normalization, and upsert logic for the n8n Workflow Popularity System.

Scoring is MATERIALIZED at write time — popularity_score is stored in the DB,
not recomputed on every API read. This makes GET /workflows/top a fast
ORDER BY popularity_score DESC query.

Scoring methodology (documented in README, inspired by HN/Reddit ranking):
  - YouTube:       0.5 × norm_views + 0.3 × norm_like_ratio + 0.2 × norm_comment_ratio
  - Forum:         0.4 × norm_views + 0.3 × norm_likes + 0.2 × norm_replies + 0.1 × norm_contributors
  - n8n Templates: 1.0 × norm_totalViews (single strong first-party signal)
  - GitHub:        0.6 × norm_stars + 0.4 × norm_forks
"""

import logging
from datetime import datetime, timezone

from sqlmodel import select

from app.database import get_session
from app.models import Workflow

logger = logging.getLogger(__name__)


def _clamp_score(val: float) -> float:
    """Clamp a computed score to [0.0, 1.0] and replace NaN/inf with 0.0.

    Guards against edge cases where normalization arithmetic produces
    invalid floats that would corrupt the DB or produce invalid JSON.
    """
    import math
    if math.isnan(val) or math.isinf(val):
        return 0.0
    return max(0.0, min(1.0, val))


# =============================================================================
# NORMALIZATION
# =============================================================================

def normalize(value: float | None, min_val: float, max_val: float) -> float:
    """Min-max normalize a value to the 0–1 range.

    - Returns 0.0 if value is None (missing data).
    - Returns 0.0 if min_val == max_val (all values identical — no differentiation possible).
    - Never raises.
    """
    if value is None:
        return 0.0
    if max_val == min_val:
        return 0.0
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


# =============================================================================
# PLATFORM-SPECIFIC SCORING FUNCTIONS
# =============================================================================

def compute_youtube_score(
    views_norm: float, like_ratio_norm: float, comment_ratio_norm: float
) -> float:
    """YouTube: views-heavy weighting with engagement ratio boosters."""
    return 0.5 * views_norm + 0.3 * like_ratio_norm + 0.2 * comment_ratio_norm


def compute_forum_score(
    views_norm: float, likes_norm: float, replies_norm: float, contributors_norm: float
) -> float:
    """Forum: balanced engagement signals."""
    return 0.4 * views_norm + 0.3 * likes_norm + 0.2 * replies_norm + 0.1 * contributors_norm


def compute_templates_score(views_norm: float) -> float:
    """n8n Templates: single strong first-party signal — totalViews."""
    return 1.0 * views_norm


def compute_github_score(stars_norm: float, forks_norm: float) -> float:
    """GitHub: stars dominate, forks secondary."""
    return 0.6 * stars_norm + 0.4 * forks_norm


def compute_google_score(interest_norm: float, momentum_norm: float) -> float:
    """Google Trends: sustained relative interest matters more than momentum."""
    return 0.75 * interest_norm + 0.25 * momentum_norm


# =============================================================================
# SCORE COMPUTATION & STORAGE
# =============================================================================

def _get_min_max(workflows: list[Workflow], attr: str) -> tuple[float, float]:
    """Get min and max of a numeric attribute across a list of workflows.
    Skips None values. Returns (0, 0) if no valid values exist."""
    values = [getattr(w, attr) for w in workflows if getattr(w, attr) is not None]
    if not values:
        return 0.0, 0.0
    return float(min(values)), float(max(values))


def compute_and_store_scores(session=None) -> None:
    """Recompute popularity_score for ALL workflows in the database.

    Groups workflows by platform, normalizes metrics within each platform,
    applies the platform-specific formula, and writes scores back to DB.

    Args:
        session: Optional database session. When provided, scoring operates
                 within the caller's transaction (caller is responsible for
                 commit). When omitted, creates and commits its own session.
    """
    owns_session = session is None
    if owns_session:
        session = get_session().__enter__()

    try:
        all_workflows = session.exec(select(Workflow)).all()

        if not all_workflows:
            logger.info("No workflows in DB — skipping score computation.")
            return

        # Group by platform
        platforms: dict[str, list[Workflow]] = {}
        for w in all_workflows:
            platforms.setdefault(w.platform, []).append(w)

        for platform, workflows in platforms.items():
            logger.info(f"Scoring {len(workflows)} workflows for platform: {platform}")

            if platform == "youtube":
                min_v, max_v = _get_min_max(workflows, "views")
                min_lr, max_lr = _get_min_max(workflows, "like_to_view_ratio")
                min_cr, max_cr = _get_min_max(workflows, "comment_to_view_ratio")
                for w in workflows:
                    w.popularity_score = _clamp_score(compute_youtube_score(
                        normalize(w.views, min_v, max_v),
                        normalize(w.like_to_view_ratio, min_lr, max_lr),
                        normalize(w.comment_to_view_ratio, min_cr, max_cr),
                    ))

            elif platform == "forum":
                min_v, max_v = _get_min_max(workflows, "views")
                min_l, max_l = _get_min_max(workflows, "likes")
                min_r, max_r = _get_min_max(workflows, "replies")
                min_c, max_c = _get_min_max(workflows, "contributors")
                for w in workflows:
                    w.popularity_score = _clamp_score(compute_forum_score(
                        normalize(w.views, min_v, max_v),
                        normalize(w.likes, min_l, max_l),
                        normalize(w.replies, min_r, max_r),
                        normalize(w.contributors, min_c, max_c),
                    ))

            elif platform == "n8n_templates":
                min_v, max_v = _get_min_max(workflows, "views")
                for w in workflows:
                    w.popularity_score = _clamp_score(compute_templates_score(
                        normalize(w.views, min_v, max_v),
                    ))

            elif platform == "github":
                min_s, max_s = _get_min_max(workflows, "stars")
                min_f, max_f = _get_min_max(workflows, "forks")
                for w in workflows:
                    w.popularity_score = _clamp_score(compute_github_score(
                        normalize(w.stars, min_s, max_s),
                        normalize(w.forks, min_f, max_f),
                    ))

            elif platform == "google":
                min_i, max_i = _get_min_max(workflows, "trend_interest")
                min_m, max_m = _get_min_max(workflows, "trend_momentum")
                for w in workflows:
                    w.popularity_score = _clamp_score(compute_google_score(
                        normalize(w.trend_interest, min_i, max_i),
                        normalize(w.trend_momentum, min_m, max_m),
                    ))

            else:
                logger.warning(f"Unknown platform '{platform}' — skipping scoring.")
                continue

            # Write scores back
            for w in workflows:
                session.add(w)

        if owns_session:
            session.commit()
        logger.info(f"Scoring complete for {len(all_workflows)} total workflows.")
    finally:
        if owns_session:
            session.close()


# =============================================================================
# UPSERT LOGIC
# =============================================================================

def upsert_workflow(session, data: dict) -> Workflow:
    """Upsert a single workflow by (platform, platform_id).

    - If exists: update all fields except id, first_seen_at.
    - If not: insert new row.
    - Always updates last_updated_at.

    Returns the Workflow instance (new or updated).
    """
    existing = session.exec(
        select(Workflow).where(
            Workflow.platform == data["platform"],
            Workflow.platform_id == data["platform_id"],
        )
    ).first()

    if existing:
        for key, value in data.items():
            if key not in ("id", "first_seen_at", "platform", "platform_id"):
                setattr(existing, key, value)
        existing.last_updated_at = datetime.now(timezone.utc)
        session.add(existing)
        return existing
    else:
        workflow = Workflow(**data)
        session.add(workflow)
        return workflow


def upsert_workflows(session, workflows_data: list[dict]) -> int:
    """Upsert a batch of workflows. Returns the count of workflows processed."""
    count = 0
    for data in workflows_data:
        try:
            upsert_workflow(session, data)
            count += 1
        except Exception as e:
            logger.warning(f"Failed to upsert workflow {data.get('name', 'unknown')}: {e}")
            continue
    return count
