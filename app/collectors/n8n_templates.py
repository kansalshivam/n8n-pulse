"""
n8n Official Templates API collector.

Data source: https://api.n8n.io — n8n's own public, unauthenticated template library API.
This is the strongest data source in the entire build: first-party, officially documented,
and provides real `totalViews` counts for actual named n8n workflows.

Endpoints used:
  - GET /templates/search?search={query}&rows=100&page=1 — search templates
  - GET /templates/workflows/{id} — full template detail (wrapped in "workflow" key)

Rate limits: Unknown/unpublished → self-throttle to 1 req/sec.
Auth: None required.
"""

import asyncio
import logging
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Curated search queries covering popular automation categories
SEARCH_QUERIES = [
    "gmail",
    "slack",
    "google sheets",
    "webhook",
    "ai agent",
    "whatsapp",
    "discord",
    "notion",
    "airtable",
    "telegram",
    "http request",
    "database",
    "scraping",
    "crm",
    "email",
    "openai",
    "pdf",
    "invoice",
    "lead",
    "chatbot",
    "hubspot",
    "salesforce",
    "twitter",
    "wordpress",
    "shopify",
    "stripe",
    "jira",
    "github",
    "trello",
    "calendar",
]


async def _search_templates(
    client: httpx.AsyncClient, query: str, page: int = 1, rows: int = 100
) -> dict:
    """Search n8n templates by keyword. Returns raw JSON response."""
    resp = await client.get(
        f"{settings.N8N_API_BASE_URL}/templates/search",
        params={"search": query, "rows": rows, "page": page},
        headers={"User-Agent": settings.COLLECTOR_USER_AGENT},
        timeout=20.0,
    )
    resp.raise_for_status()
    return resp.json()




async def collect_n8n_templates(
    queries: list[str] | None = None,
    max_per_query: int = 50,
) -> list[dict]:
    """Collect n8n workflow templates from the official API.

    Searches a curated set of keywords, deduplicates by template ID, and
    returns structured workflow data ready for upsert.

    Args:
        queries: List of search keywords. Defaults to SEARCH_QUERIES.
        max_per_query: Max templates to process per query (for self-throttling).

    Returns:
        List of dicts, each representing a workflow ready for database upsert.
    """
    if queries is None:
        queries = SEARCH_QUERIES

    logger.info(f"n8n Templates collector starting with {len(queries)} queries...")

    seen_ids: set[int] = set()
    results: list[dict] = []

    async with httpx.AsyncClient() as client:
        for query in queries:
            try:
                search_result = await _search_templates(client, query)
                workflows = search_result.get("workflows", [])
                logger.info(f"  Query '{query}': {len(workflows)} results")

                for item in workflows[:max_per_query]:
                    template_id = item.get("id")
                    if template_id is None or template_id in seen_ids:
                        continue
                    seen_ids.add(template_id)

                    # The search results already include totalViews, name, etc.
                    # Use search data directly — only fetch detail if we need more info
                    name = item.get("name", f"Template #{template_id}")
                    total_views = item.get("totalViews")
                    description = item.get("description", "")

                    # Clean up description (may contain HTML)
                    if description and len(description) > 300:
                        description = description[:300] + "..."

                    results.append({
                        "platform": "n8n_templates",
                        "platform_id": str(template_id),
                        "name": name,
                        "description": description or None,
                        "views": total_views if total_views is not None else None,
                        "source_url": f"https://n8n.io/workflows/{template_id}",
                        # No country segmentation available from this API
                        "country": None,
                        "country_inferred": True,
                        "country_basis": "not_available",
                    })

                # Self-throttle: 1 second between search queries
                await asyncio.sleep(1.0)

            except httpx.HTTPError as e:
                logger.warning(f"Search query '{query}' failed: {e}")
                continue
            except Exception as e:
                logger.warning(f"Unexpected error for query '{query}': {e}")
                continue

    logger.info(f"n8n Templates collector complete: {len(results)} unique templates found.")
    return results
