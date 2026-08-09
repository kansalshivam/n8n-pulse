"""
Mocked collector tests — verifies parsing logic without hitting live APIs.
"""

import pytest
import httpx
import respx

from app.collectors.n8n_templates import collect_n8n_templates
from app.collectors.google_trends import collect_google_trends


@pytest.mark.asyncio
async def test_n8n_templates_parses_response():
    """Verify the n8n templates collector correctly parses search results."""
    mock_search_response = {
        "workflows": [
            {
                "id": 1,
                "name": "Gmail to Slack Notification",
                "totalViews": 5000,
                "description": "Send Slack messages from Gmail",
            },
            {
                "id": 2,
                "name": "Google Sheets Sync",
                "totalViews": 3000,
                "description": "Auto-sync data with Google Sheets",
            },
        ]
    }

    with respx.mock:
        respx.get("https://api.n8n.io/templates/search").mock(
            return_value=httpx.Response(200, json=mock_search_response)
        )

        results = await collect_n8n_templates(queries=["test"], max_per_query=10)

        assert len(results) == 2
        assert results[0]["name"] == "Gmail to Slack Notification"
        assert results[0]["views"] == 5000
        assert results[0]["platform"] == "n8n_templates"
        assert results[0]["platform_id"] == "1"
        assert results[0]["source_url"] == "https://n8n.io/workflows/1"


@pytest.mark.asyncio
async def test_n8n_templates_handles_error():
    """If the API returns an error, collector should return empty list, not crash."""
    with respx.mock:
        respx.get("https://api.n8n.io/templates/search").mock(
            return_value=httpx.Response(500, text="Internal Server Error")
        )

        results = await collect_n8n_templates(queries=["test"])
        assert results == []


@pytest.mark.asyncio
async def test_n8n_templates_deduplicates():
    """Same template ID appearing in multiple queries should not create duplicates."""
    mock_response = {
        "workflows": [
            {"id": 42, "name": "Shared Template", "totalViews": 1000, "description": ""},
        ]
    }

    with respx.mock:
        respx.get("https://api.n8n.io/templates/search").mock(
            return_value=httpx.Response(200, json=mock_response)
        )

        results = await collect_n8n_templates(queries=["query1", "query2"], max_per_query=10)

        # Template ID 42 appears in both queries but should only appear once
        assert len(results) == 1
        assert results[0]["platform_id"] == "42"


def test_google_trends_creates_country_segmented_evidence(monkeypatch):
    """Google Trends records retain country, timeframe, and source evidence."""
    payload = {
        "averages": {"n8n workflow": 42, "n8n automation": 18},
        "fetched_at": "2026-08-09T00:00:00+00:00",
        "interest_over_time": [
            {"values": {"n8n workflow": 20, "n8n automation": 10}, "is_partial": False},
            {"values": {"n8n workflow": 40, "n8n automation": 20}, "is_partial": False},
            {"values": {"n8n workflow": 60, "n8n automation": 30}, "is_partial": False},
            {"values": {"n8n workflow": 80, "n8n automation": 40}, "is_partial": False},
        ],
    }

    monkeypatch.setattr(
        "app.collectors.google_trends.download_google_trends_comparison",
        lambda *args, **kwargs: payload,
    )

    results = collect_google_trends(
        terms=("n8n workflow", "n8n automation"),
        countries=("US", "IN"),
    )

    assert len(results) == 4
    assert {entry["country"] for entry in results} == {"US", "IN"}
    assert all(entry["platform"] == "google" for entry in results)
    assert all(entry["country_inferred"] is False for entry in results)
    assert results[0]["trend_interest"] == 42.0
    assert results[0]["trend_momentum"] == 40.0
    assert results[0]["source_metadata"]["metric"] == "relative_interest_index_0_to_100"
