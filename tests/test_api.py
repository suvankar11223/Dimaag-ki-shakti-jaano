from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.predictor import reset_model_cache


@pytest.mark.integration
def test_static_frontend_and_assets(client: TestClient) -> None:
    home = client.get("/")
    assert home.status_code == 200
    assert "Mental Health" in home.text
    assert "Content-Security-Policy" in home.headers

    css = client.get("/static/style.css")
    assert css.status_code == 200

    js = client.get("/static/script.js")
    assert js.status_code == 200


@pytest.mark.integration
def test_health_endpoints_when_ready(client: TestClient) -> None:
    api_health = client.get("/api/health")
    assert api_health.status_code == 200
    assert api_health.json() == {"status": "ok", "model_loaded": True}

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "model_loaded": True,
        "environment": "test",
        "version": "1.0.0",
    }

    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "alive"}

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "model_loaded": True}


@pytest.mark.integration
def test_health_readiness_returns_503_when_model_missing(tmp_path: Path) -> None:
    reset_model_cache()
    missing_model = tmp_path / "missing.pkl"
    app = create_app(Settings(environment="test", model_path=missing_model))

    with TestClient(app) as test_client:
        live = test_client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}

        ready = test_client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json() == {"status": "not_ready", "model_loaded": False}

        api_health = test_client.get("/api/health")
        assert api_health.status_code == 503
        assert api_health.json() == {"status": "degraded", "model_loaded": False}

    reset_model_cache()


@pytest.mark.integration
def test_predict_endpoint_contract(client: TestClient, valid_payload: dict[str, Any]) -> None:
    response = client.post("/api/predict", json=valid_payload)
    assert response.status_code == 200
    body = response.json()
    assert "predicted_mental_health_score" in body
    assert isinstance(body["predicted_mental_health_score"], float)
    assert 0.0 <= body["predicted_mental_health_score"] <= 10.0

    legacy = client.post("/predict", json=valid_payload)
    assert legacy.status_code == 200
    assert legacy.json() == body


@pytest.mark.integration
def test_country_normalization_and_defaults(
    client: TestClient,
    valid_payload: dict[str, Any],
) -> None:
    payload_blank = {**valid_payload, "country": "   "}
    payload_unknown = {**valid_payload, "country": "Wakanda"}
    payload_other = {**valid_payload, "country": "Other"}

    r_blank = client.post("/api/predict", json=payload_blank)
    r_unknown = client.post("/api/predict", json=payload_unknown)
    r_other = client.post("/api/predict", json=payload_other)

    assert r_blank.status_code == 200
    assert r_unknown.status_code == 200
    assert r_other.status_code == 200
    assert r_blank.json() == r_other.json()
    assert r_unknown.json() == r_other.json()

    payload_lower = {**valid_payload, "country": "india"}
    r_lower = client.post("/api/predict", json=payload_lower)
    r_exact = client.post("/api/predict", json=valid_payload)
    assert r_lower.status_code == 200
    assert r_lower.json() == r_exact.json()


@pytest.mark.integration
@pytest.mark.parametrize(
    "overrides",
    [
        {"age": 0},
        {"age": 101},
        {"gender": "Unknown"},
        {"academic_level": "PhD"},
        {"most_used_platform": "Discord"},
        {"purpose_of_use": "Gaming"},
        {"avg_daily_usage_hours": 0},
        {"avg_daily_usage_hours": 24.5},
        {"daily_unlocks": 0},
        {"daily_unlocks": 501},
        {"study_hours": 0},
        {"physical_activity_hours": -0.5},
        {"sleep_hours_per_night": 0},
        {"stress_level": "Extreme"},
    ],
)
def test_predict_validation_rejects_invalid_inputs(
    client: TestClient,
    valid_payload: dict[str, Any],
    overrides: dict[str, Any],
) -> None:
    response = client.post("/api/predict", json={**valid_payload, **overrides})
    assert response.status_code == 422


@pytest.mark.integration
def test_predict_allows_zero_physical_activity(
    client: TestClient,
    valid_payload: dict[str, Any],
) -> None:
    response = client.post("/api/predict", json={**valid_payload, "physical_activity_hours": 0})
    assert response.status_code == 200


@pytest.mark.integration
def test_security_headers_and_request_id(client: TestClient) -> None:
    response = client.get(
        "/health/live",
        headers={"X-Request-ID": "trace-abc-123", "X-Forwarded-Proto": "https"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-abc-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Strict-Transport-Security" in response.headers


@pytest.mark.integration
def test_oversized_request_rejected_with_413(valid_payload: dict[str, Any]) -> None:
    reset_model_cache()
    app = create_app(
        Settings(environment="test", max_request_body_bytes=1024, rate_limit_enabled=False)
    )
    with TestClient(app) as test_client:
        oversized = {**valid_payload, "country": "A" * 2000}
        response = test_client.post("/api/predict", json=oversized)
        assert response.status_code == 413
    reset_model_cache()


@pytest.mark.integration
def test_rate_limiting_enforced(valid_payload: dict[str, Any]) -> None:
    reset_model_cache()
    app = create_app(
        Settings(
            environment="test",
            rate_limit_enabled=True,
            rate_limit_requests=2,
            rate_limit_window_seconds=60,
        )
    )
    with TestClient(app) as test_client:
        assert test_client.post("/api/predict", json=valid_payload).status_code == 200
        assert test_client.post("/api/predict", json=valid_payload).status_code == 200
        third = test_client.post("/api/predict", json=valid_payload)
        assert third.status_code == 429
        assert "Retry-After" in third.headers
    reset_model_cache()
