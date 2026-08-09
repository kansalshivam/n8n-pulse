"""Google Trends collector for country-segmented n8n search demand via SerpApi.

The collector compares a small, curated set of n8n workflow terms on Google's
shared 0-100 relative-interest scale. Each record preserves its geography,
timeframe, provider, and observed values so clients can interpret the score
without treating it as absolute search volume.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import quote_plus

from serpapi import GoogleSearch

from app.config import settings

logger = logging.getLogger(__name__)

GOOGLE_TRENDS_TERMS = (
    "n8n workflow",
    "n8n automation",
    "n8n AI agent",
    "n8n integration",
)
COUNTRIES = ("US", "IN")


def _momentum(timeline_data: list[dict], keyword: str) -> float | None:
    """Return the change in relative interest from early to recent observations."""
    values = []
    for point in timeline_data:
        # Ignore partial data (usually the last point is incomplete)
        if point.get("is_partial"):
            continue
            
        # Find the value for our specific keyword in this timeframe
        for val_dict in point.get("values", []):
            if val_dict.get("query") == keyword:
                val = val_dict.get("extracted_value")
                if isinstance(val, (int, float)):
                    values.append(val)
                break
                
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
    """Collect country-specific Google Trends evidence via SerpApi.
    
    This replaces headless Chromium scraping with a managed API to bypass
    cloud IP blocking (e.g., Render datacenter IPs).
    """
    if not settings.SERPAPI_KEY:
        logger.warning("SERPAPI_KEY is not set. Google Trends collection will be skipped.")
        return []

    results: list[dict] = []
    failed_countries: list[str] = []
    last_error: Exception | None = None
    
    # SerpApi requires comma-separated terms for a comparison query
    q_param = ",".join(terms)

    for country in countries:
        try:
            params = {
                "engine": "google_trends",
                "q": q_param,
                "geo": country,
                "data_type": "TIMESERIES",
                "date": settings.GOOGLE_TRENDS_TIMEFRAME,
                "api_key": settings.SERPAPI_KEY,
            }
            
            search = GoogleSearch(params)
            response = search.get_dict()
            
            if "error" in response:
                raise RuntimeError(f"SerpApi error: {response['error']}")
                
            timeline_data = response.get("interest_over_time", {}).get("timeline_data", [])
            
            # Compute averages from the timeline
            averages = {}
            counts = {}
            for point in timeline_data:
                for val_dict in point.get("values", []):
                    kw = val_dict.get("query")
                    val = val_dict.get("extracted_value")
                    if isinstance(val, (int, float)):
                        averages[kw] = averages.get(kw, 0) + val
                        counts[kw] = counts.get(kw, 0) + 1
                        
            for kw in counts:
                averages[kw] = averages[kw] / counts[kw]

            fetched_at = datetime.now(timezone.utc).isoformat()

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
                    "trend_momentum": _momentum(timeline_data, term),
                    "source_metadata": {
                        "provider": "Google Trends (SerpApi)",
                        "metric": "relative_interest_index_0_to_100",
                        "timeframe": settings.GOOGLE_TRENDS_TIMEFRAME,
                        "fetched_at": fetched_at,
                        "comparison_terms": list(terms),
                    },
                    "country": country,
                    "country_inferred": False,
                    "country_basis": "google_trends_geo_filter",
                })
            logger.info("Google Trends %s: %s terms collected via SerpApi", country, len(terms))
        except Exception as exc:
            logger.warning("Google Trends collection failed for %s: %s", country, exc)
            failed_countries.append(country)
            last_error = exc

    if not results and failed_countries:
        raise RuntimeError(
            f"Google Trends collection via SerpApi failed for all {len(failed_countries)} "
            f"region(s): {', '.join(failed_countries)}. "
            f"Last error: {last_error}"
        )

    return results
