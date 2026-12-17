from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Any

import joblib
import pandas as pd

from app.config import get_settings
from app.schemas import StudentInput

MODEL_INPUT_COLUMNS = [
    "Study_Hours",
    "Avg_Daily_Usage_Hours",
    "Age",
    "Daily_Unlocks",
    "Physical_Activity_Hours",
    "Sleep_Hours_Per_Night",
    "Stress_Level",
    "Gender",
    "Academic_Level",
    "Most_Used_Platform",
    "Purpose_Of_Use",
    "Grouped_country",
]

TRAINING_COUNTRIES = {
    "australia": "Australia",
    "canada": "Canada",
    "france": "France",
    "germany": "Germany",
    "india": "India",
    "mexico": "Mexico",
    "other": "Other",
    "turkey": "Turkey",
    "uk": "UK",
    "usa": "USA",
}


class ModelNotReadyError(RuntimeError):
    """Raised when the trained ML model artifact cannot be loaded or is unavailable."""


class PredictionError(RuntimeError):
    """Raised when inference fails or returns an invalid result."""


_model_lock = Lock()
_model: Any | None = None
_model_error: str | None = None


def load_model(model_path: Path | None = None, *, force: bool = False) -> Any:
    """Load the serialized scikit-learn pipeline from disk in a thread-safe manner."""
    global _model, _model_error
    resolved_path = model_path or get_settings().model_path

    with _model_lock:
        if _model is not None and not force:
            return _model

        try:
            if not resolved_path.is_file():
                raise FileNotFoundError(f"Trained model file was not found: {resolved_path}")
            loaded = joblib.load(resolved_path)
            if not hasattr(loaded, "predict"):
                raise TypeError("Loaded artifact does not implement a predict() method.")
            _model = loaded
            _model_error = None
            return _model
        except Exception as exc:
            _model = None
            _model_error = str(exc)
            raise ModelNotReadyError(f"Model unavailable: {exc}") from exc


def get_model() -> Any:
    """Return the loaded model, attempting lazy initialization if not yet loaded."""
    if _model is not None:
        return _model
    if _model_error is not None:
        raise ModelNotReadyError(f"Model unavailable: {_model_error}")
    return load_model()


def is_model_loaded() -> bool:
    """Return True when the model is loaded and ready for inference."""
    return _model is not None


def get_model_error() -> str | None:
    """Return the last model loading error message, if any."""
    return _model_error


def reset_model_cache() -> None:
    """Clear the cached model instance (intended for isolated testing)."""
    global _model, _model_error
    with _model_lock:
        _model = None
        _model_error = None


def predict_mental_health_score(data: StudentInput) -> float:
    """Run inference on validated student inputs and return a finite score."""
    active_model = get_model()
    country = TRAINING_COUNTRIES.get(data.country.casefold(), "Other")
    input_row = pd.DataFrame(
        [
            {
                "Study_Hours": data.study_hours,
                "Avg_Daily_Usage_Hours": data.avg_daily_usage_hours,
                "Age": data.age,
                "Daily_Unlocks": data.daily_unlocks,
                "Physical_Activity_Hours": data.physical_activity_hours,
                "Sleep_Hours_Per_Night": data.sleep_hours_per_night,
                "Stress_Level": data.stress_level,
                "Gender": data.gender,
                "Academic_Level": data.academic_level,
                "Most_Used_Platform": data.most_used_platform,
                "Purpose_Of_Use": data.purpose_of_use,
                "Grouped_country": country,
            }
        ],
        columns=MODEL_INPUT_COLUMNS,
    )
    try:
        prediction = active_model.predict(input_row)
    except Exception as exc:
        raise PredictionError("Model inference failed.") from exc

    if len(prediction) != 1:
        raise PredictionError("The model returned an unexpected number of predictions.")
    score = float(prediction[0])
    if not isfinite(score):
        raise PredictionError("The model returned a non-finite prediction.")
    return score
