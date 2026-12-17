from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app.schemas import StudentInput
from app.services import predictor


class _FakeModel:
    def __init__(self, output: list[float]) -> None:
        self._output = output

    def predict(self, _df: Any) -> np.ndarray:
        return np.array(self._output)


def test_predict_rejects_non_finite_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predictor, "get_model", lambda: _FakeModel([float("nan")]))
    payload = StudentInput(
        age=20,
        gender="Male",
        country="India",
        academic_level="Undergraduate",
        most_used_platform="YouTube",
        purpose_of_use="Education",
        avg_daily_usage_hours=3.5,
        daily_unlocks=80,
        study_hours=5.0,
        physical_activity_hours=1.0,
        sleep_hours_per_night=7.5,
        stress_level="Low",
    )
    with pytest.raises(predictor.PredictionError, match="non-finite"):
        predictor.predict_mental_health_score(payload)


def test_predict_rejects_wrong_output_length(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predictor, "get_model", lambda: _FakeModel([5.0, 6.0]))
    payload = StudentInput(
        age=20,
        gender="Male",
        country="India",
        academic_level="Undergraduate",
        most_used_platform="YouTube",
        purpose_of_use="Education",
        avg_daily_usage_hours=3.5,
        daily_unlocks=80,
        study_hours=5.0,
        physical_activity_hours=1.0,
        sleep_hours_per_night=7.5,
        stress_level="Low",
    )
    with pytest.raises(predictor.PredictionError, match="unexpected number"):
        predictor.predict_mental_health_score(payload)


def test_load_model_missing_file_raises(tmp_path: Path) -> None:
    predictor.reset_model_cache()
    with pytest.raises(predictor.ModelNotReadyError):
        predictor.load_model(tmp_path / "does_not_exist.pkl")
    assert predictor.is_model_loaded() is False
    assert predictor.get_model_error() is not None
    predictor.reset_model_cache()
