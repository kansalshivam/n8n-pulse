"""
Mocked collector tests — verifies parsing logic without hitting live APIs.
"""

import pytest
import httpx
import respx

from app.collectors.n8n_templates import collect_n8n_templates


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
