"""Google Trends collector for country-segmented n8n search demand.

The collector compares a small, curated set of n8n workflow terms on Google's
shared 0-100 relative-interest scale.  Each record preserves its geography,
timeframe, provider, and observed values so clients can interpret the score
without treating it as absolute search volume.
"""

from __future__ import annotations

import logging
from urllib.parse import quote_plus

from trendspyg import download_google_trends_comparison

from app.config import settings

logger = logging.getLogger(__name__)

GOOGLE_TRENDS_TERMS = (
    "n8n workflow",
    "n8n automation",
    "n8n AI agent",
    "n8n integration",
)
COUNTRIES = ("US", "IN")


def _momentum(points: list[dict], keyword: str) -> float | None:
    """Return the change in relative interest from early to recent observations."""
    values = [
        point.get("values", {}).get(keyword)
        for point in points
        if not point.get("is_partial") and isinstance(point.get("values", {}).get(keyword), (int, float))
    ]
    if len(values) < 2:
        return None
    window = min(4, len(values) // 2)
    if window == 0:
        return None
    return round(sum(values[-window:]) / window - sum(values[:window]) / window, 2)


def collect_google_trends(
    terms: tuple[str, ...] = GOOGLE_TRENDS_TERMS,
    countries: tuple[str, ...] = COUNTRIES,
) -> list[dict]:
    """Collect country-specific Google Trends evidence for curated n8n terms.

    ``trendspyg`` uses a headless browser because Google does not expose a
    stable public Explore API.  A failed region is isolated so a transient
    browser or rate-limit issue never blocks the rest of the refresh.
    """
    results: list[dict] = []
    failed_countries: list[str] = []
    last_error: Exception | None = None
    for country in countries:
        try:
            comparison = download_google_trends_comparison(
                terms,
                geo=country,
                timeframe=settings.GOOGLE_TRENDS_TIMEFRAME,
                include_geo=False,
                max_retries=settings.GOOGLE_TRENDS_MAX_RETRIES,
                retry_wait=settings.GOOGLE_TRENDS_RETRY_WAIT,
            )
            averages = comparison.get("averages", {})
            points = comparison.get("interest_over_time", [])
            fetched_at = comparison.get("fetched_at")

            for term in terms:
                interest = averages.get(term)
                if not isinstance(interest, (int, float)):
                    continue
                results.append({
                    "platform": "google",
                    "platform_id": f"{country}:{term.lower().replace(' ', '-')}",
                    "name": f"Google search interest: {term}",
                    "description": (
                        f"Relative Google Trends search interest for '{term}' "
                        f"in {country} over {settings.GOOGLE_TRENDS_TIMEFRAME}."
                    ),
                    "source_url": (
                        "https://trends.google.com/trends/explore?"
                        f"date={quote_plus(settings.GOOGLE_TRENDS_TIMEFRAME)}&geo={country}&q={quote_plus(term)}"
                    ),
                    "trend_interest": float(interest),
                    "trend_momentum": _momentum(points, term),
                    "source_metadata": {
                        "provider": "Google Trends",
                        "metric": "relative_interest_index_0_to_100",
                        "timeframe": settings.GOOGLE_TRENDS_TIMEFRAME,
                        "fetched_at": fetched_at,
                        "comparison_terms": list(terms),
                    },
                    "country": country,
                    "country_inferred": False,
                    "country_basis": "google_trends_geo_filter",
                })
            logger.info("Google Trends %s: %s terms collected", country, len(terms))
        except Exception as exc:
            logger.warning("Google Trends collection failed for %s: %s", country, exc)
            failed_countries.append(country)
            last_error = exc

    # If every country failed, propagate the failure so jobs.py records
    # status=FAILURE instead of the misleading SUCCESS with 0 records.
    if not results and failed_countries:
        raise RuntimeError(
            f"Google Trends collection failed for all {len(failed_countries)} "
            f"region(s): {', '.join(failed_countries)}. "
            f"Likely cause: Google anti-bot blocking from cloud hosting IP. "
            f"Last error: {last_error}"
        )

    return results
