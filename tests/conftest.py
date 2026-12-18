from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.predictor import reset_model_cache


@pytest.fixture
def valid_payload() -> dict[str, Any]:
    return {
        "age": 21,
        "gender": "Female",
        "country": "India",
        "academic_level": "Undergraduate",
        "most_used_platform": "Instagram",
        "purpose_of_use": "Education",
        "avg_daily_usage_hours": 4.0,
        "daily_unlocks": 134,
        "study_hours": 4.5,
        "physical_activity_hours": 1.0,
        "sleep_hours_per_night": 7.0,
        "stress_level": "Medium",
    }


@pytest.fixture
def client() -> Iterator[TestClient]:
    reset_model_cache()
    settings = Settings(environment="test", rate_limit_enabled=False)
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
    reset_model_cache()
