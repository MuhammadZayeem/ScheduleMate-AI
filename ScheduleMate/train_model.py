import argparse
from io import BytesIO
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from ml_model import FEATURES, MODEL_PATH


def train(data_path, model_path, evaluate_only=False):
    frame = pd.read_csv(data_path)
    frame = frame[[*FEATURES, "priority"]].drop_duplicates()
    features = frame[list(FEATURES)]
    labels = LabelEncoder()
    target = labels.fit_transform(frame["priority"])
    folds = min(5, frame["priority"].value_counts().min())
    if len(labels.classes_) < 2 or folds < 2:
        raise ValueError("Evaluation requires at least two classes with two examples per class.")

    pipeline = Pipeline([
        ("preprocessing", ColumnTransformer([
            ("numeric", StandardScaler(), ["days_left", "duration"]),
            ("categorical", OneHotEncoder(handle_unknown="ignore"), ["category"]),
        ])),
        ("classifier", DecisionTreeClassifier(max_depth=3, random_state=42)),
    ])
    predictions = cross_val_predict(
        pipeline, features, target,
        cv=StratifiedKFold(n_splits=folds, shuffle=True, random_state=42),
    )
    print(f"{len(frame)} distinct labeled examples | {folds}-fold stratified cross-validation")
    print("Label counts:", frame["priority"].value_counts().to_dict())
    print(classification_report(target, predictions, target_names=labels.classes_, zero_division=0))
    print(f"Confusion matrix (labels: {', '.join(labels.classes_)}):")
    print(confusion_matrix(target, predictions))
    print("These results describe this small dataset. Accuracy on new student tasks is unknown.")

    if not evaluate_only:
        pipeline.fit(features, target)
        bundle = BytesIO()
        joblib.dump({"model": pipeline, "label_encoder": labels}, bundle)
        model_path.write_bytes(bundle.getvalue())
        print(f"Saved trained model to {model_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate and train ScheduleMate priority prediction.")
    parser.add_argument("--data", type=Path, default=Path(__file__).with_name("cleaned_data.csv"))
    parser.add_argument("--output", type=Path, default=MODEL_PATH)
    parser.add_argument("--evaluate-only", action="store_true")
    args = parser.parse_args()
    train(args.data, args.output, args.evaluate_only)
