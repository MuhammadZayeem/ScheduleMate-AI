from functools import lru_cache
from pathlib import Path
import pickle

import joblib
import pandas as pd


MODEL_PATH = Path(__file__).with_name("priority_model.pkl")
CATEGORIES = ("Assignment", "Exam", "Project", "Reading")
FEATURES = ("days_left", "duration", "category")


@lru_cache(maxsize=2)
def _load_model(path, modified_ns):
    artifact = joblib.load(path)
    if not isinstance(artifact, dict) or not {"model", "label_encoder"} <= artifact.keys():
        raise ValueError("The model bundle is incomplete.")
    return artifact


def get_model():
    path = Path(MODEL_PATH)
    try:
        return _load_model(path, path.stat().st_mtime_ns)
    except FileNotFoundError as error:
        raise RuntimeError("The trained model is missing.") from error
    except (OSError, ValueError, EOFError, ImportError, AttributeError,
            IndexError, TypeError, pickle.UnpicklingError) as error:
        raise RuntimeError("The trained model could not be loaded. Retrain it with train_model.py.") from error


def predict_priority(days_left, duration, category):
    artifact = get_model()
    features = pd.DataFrame([(days_left, duration, category)], columns=FEATURES)
    return str(artifact["label_encoder"].inverse_transform(
        artifact["model"].predict(features)
    )[0])


def estimate_priority(days_left, duration, category):
    """Return the priority and whether it came from the trained model."""
    try:
        return predict_priority(days_left, duration, category), True
    except RuntimeError:
        if days_left <= 2 or (days_left <= 4 and (category == "Exam" or duration >= 4)):
            return "High", False
        if days_left <= 7 or duration >= 4:
            return "Medium", False
        return "Low", False
