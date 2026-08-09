"""Tests for the operator-facing insights endpoints."""

from fastapi.testclient import TestClient

from app.main import app


def test_overview_reports_cached_dataset_coverage():
    with TestClient(app) as client:
        response = client.get("/insights/overview")

    assert response.status_code == 200
    assert response.headers["x-data-source"] == "CACHED_FALLBACK"
    payload = response.json()
    assert payload["total_records"] >= 50
    assert payload["platforms"]["youtube"] > 0
    assert payload["score_range"]["min"] == 0.0
    assert payload["score_range"]["max"] == 1.0


def test_quality_reports_machine_readable_checks():
    with TestClient(app) as client:
        response = client.get("/insights/quality")

    assert response.status_code == 200
    payload = response.json()
    assert payload["records_checked"] >= 50
    assert payload["checks"]["invalid_source_urls"] == 0
    assert payload["checks"]["scores_outside_unit_range"] == 0


def test_deployment_readiness_is_available():
    with TestClient(app) as client:
        ready = client.get("/ready")

    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


def test_operator_dashboard_is_available():
    with TestClient(app) as client:
        dashboard = client.get("/")

    assert dashboard.status_code == 200
    assert "n8n Pulse" in dashboard.text
