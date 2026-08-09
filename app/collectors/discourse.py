"""
n8n Community Forum (Discourse) collector.

Data source: https://community.n8n.io — running Discourse 2026.8.x.
Uses standard Discourse JSON views (anonymously accessible, confirmed via robots.txt check).

Target categories:
  - built-with-n8n (ID 15) — PRIMARY: 1,408 topics, literal showcase category
  - help-me-build-my-workflow (ID 36) — 1,534 topics
  - tips (ID 14) — 503 topics

Rate limits: Unknown/unpublished → self-throttle to ~1 req/sec.
Auth: None required (public Discourse instance).
"""

import asyncio
import logging
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Confirmed category slugs and IDs (fetched live from community.n8n.io/categories)
TARGET_CATEGORIES = [
    ("built-with-n8n", 15),
    ("help-me-build-my-workflow", 36),
    ("tips", 14),
]


async def _fetch_category_topics(
    client: httpx.AsyncClient,
    slug: str,
    cat_id: int,
    max_pages: int = 3,
) -> list[dict]:
    """Fetch topics from a Discourse category, paginating up to max_pages.

    Returns a list of raw topic dicts from Discourse's JSON API.
    """
    all_topics = []
    page = 0

    for page_num in range(max_pages):
        try:
            url = f"{settings.DISCOURSE_BASE_URL}/c/{slug}/{cat_id}.json"
            params = {"page": page_num} if page_num > 0 else {}

            resp = await client.get(
                url,
                params=params,
                headers={"User-Agent": settings.COLLECTOR_USER_AGENT},
                timeout=20.0,
            )
            resp.raise_for_status()
            data = resp.json()

            topics = data.get("topic_list", {}).get("topics", [])
            if not topics:
                break  # No more topics

            all_topics.extend(topics)
            logger.info(f"  Category '{slug}' page {page_num}: {len(topics)} topics")

            # Check if there are more pages
            more_url = data.get("topic_list", {}).get("more_topics_url")
            if not more_url:
                break

            await asyncio.sleep(1.0)  # Self-throttle

        except httpx.HTTPError as e:
            logger.warning(f"Failed to fetch category '{slug}' page {page_num}: {e}")
            break

    return all_topics


async def _fetch_topic_detail(
    client: httpx.AsyncClient, topic_id: int
) -> Optional[dict]:
    """Fetch detail for a single topic to get participant/contributor count.

    Returns the full topic JSON or None on error.
    """
    try:
        resp = await client.get(
            f"{settings.DISCOURSE_BASE_URL}/t/{topic_id}.json",
            headers={"User-Agent": settings.COLLECTOR_USER_AGENT},
            timeout=20.0,
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as e:
        logger.warning(f"Failed to fetch topic detail for ID {topic_id}: {e}")
        return None


async def collect_discourse_workflows(
    top_n_detail: int = 50,
) -> list[dict]:
    """Collect workflow-related topics from the n8n Discourse forum.

    1. Fetches topics from target categories (with pagination).
    2. Deduplicates by topic ID.
    3. Sorts by like_count to find the most engaging topics.
    4. Fetches participant detail for the top N topics.
    5. Returns structured workflow data ready for upsert.

    Args:
        top_n_detail: How many top topics to fetch detail (participants) for.
                      Kept low to conserve requests (unknown rate limit).

    Returns:
        List of dicts, each representing a forum workflow ready for database upsert.
    """
    logger.info(f"Discourse collector starting for {len(TARGET_CATEGORIES)} categories...")

    all_topics: list[dict] = []
    seen_ids: set[int] = set()

    async with httpx.AsyncClient() as client:
        # --- Phase 1: Fetch topics from all target categories ---
        for slug, cat_id in TARGET_CATEGORIES:
            topics = await _fetch_category_topics(client, slug, cat_id)
            for topic in topics:
                tid = topic.get("id")
                if tid and tid not in seen_ids:
                    seen_ids.add(tid)
                    all_topics.append(topic)
            await asyncio.sleep(1.0)

        logger.info(f"Found {len(all_topics)} unique topics across all categories.")

        # --- Phase 2: Sort by engagement and fetch detail for top N ---
        # Sort by like_count descending (best engagement signal available from listing)
        all_topics.sort(key=lambda t: t.get("like_count", 0), reverse=True)
        top_topics = all_topics[:top_n_detail]

        results: list[dict] = []
        for topic in top_topics:
            tid = topic["id"]
            title = topic.get("title", f"Topic #{tid}")
            views = topic.get("views")
            likes = topic.get("like_count")
            replies = topic.get("posts_count")  # Discourse's posts_count = replies + original post
            contributors = None

            # Fetch detail for contributor count (only for top N)
            detail = await _fetch_topic_detail(client, tid)
            if detail:
                participants = detail.get("details", {}).get("participants", [])
                contributors = len(participants) if participants else None

            await asyncio.sleep(1.0)  # Self-throttle between detail fetches

            # Calculate ratios
            like_to_view = None
            if likes is not None and views and views > 0:
                like_to_view = likes / views

            results.append({
                "platform": "forum",
                "platform_id": str(tid),
                "name": title,
                "description": None,
                "views": views,
                "likes": likes,
                "replies": replies,
                "contributors": contributors,
                "like_to_view_ratio": like_to_view,
                "source_url": f"{settings.DISCOURSE_BASE_URL}/t/{tid}",
                # No country segmentation available from Discourse
                "country": None,
                "country_inferred": True,
                "country_basis": "not_available",
            })

        # --- Phase 3: Add remaining topics (without detail fetch) ---
        remaining_topics = all_topics[top_n_detail:]
        for topic in remaining_topics:
            tid = topic["id"]
            views = topic.get("views")
            likes = topic.get("like_count")

            like_to_view = None
            if likes is not None and views and views > 0:
                like_to_view = likes / views

            results.append({
                "platform": "forum",
                "platform_id": str(tid),
                "name": topic.get("title", f"Topic #{tid}"),
                "description": None,
                "views": views,
                "likes": likes,
                "replies": topic.get("posts_count"),
                "contributors": None,  # Not fetched for non-top topics
                "like_to_view_ratio": like_to_view,
                "source_url": f"{settings.DISCOURSE_BASE_URL}/t/{tid}",
                "country": None,
                "country_inferred": True,
                "country_basis": "not_available",
            })

    logger.info(f"Discourse collector complete: {len(results)} topics collected.")
    return results
