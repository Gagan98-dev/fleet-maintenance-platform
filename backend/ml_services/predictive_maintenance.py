
"""Synthetic-data Random Forest demonstration for maintenance risk.

IMPORTANT: Labels are generated from documented rules, not real failure events.
The model demonstrates the ML workflow and must not be used for safety decisions.
"""
from pathlib import Path
import csv
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = BASE_DIR / "ml_artifacts"
DATASET_PATH = ARTIFACT_DIR / "synthetic_maintenance_training.csv"
MODEL_PATH = ARTIFACT_DIR / "maintenance_risk_model.joblib"

FEATURES = [
    "soh", "temperature", "soc", "voltage",
    "current_abs", "range_km", "maintenance_count",
    "days_since_service"
]
LABELS = ["Low", "Medium", "High"]


def _make_dataset(rows=2400, seed=42):
    rng = np.random.default_rng(seed)

    soh = rng.uniform(65, 100, rows)
    temperature = rng.uniform(20, 55, rows)
    soc = rng.uniform(5, 100, rows)
    voltage = rng.uniform(300, 440, rows)
    current_abs = rng.uniform(0, 100, rows)
    range_km = rng.uniform(15, 450, rows)
    maintenance_count = rng.integers(0, 9, rows)
    days_since_service = rng.integers(0, 730, rows)

    score = (
        (100 - soh) * 0.075
        + np.maximum(temperature - 35, 0) * 0.13
        + np.maximum(20 - soc, 0) * 0.035
        + maintenance_count * 0.22
        + np.maximum(days_since_service - 180, 0) / 180 * 0.45
        + np.maximum(330 - voltage, 0) * 0.008
        + np.maximum(current_abs - 75, 0) * 0.018
        + rng.normal(0, 0.35, rows)
    )

    risk = np.where(
        score >= 4.0, "High",
        np.where(score >= 2.0, "Medium", "Low")
    )

    return {
        "soh": soh,
        "temperature": temperature,
        "soc": soc,
        "voltage": voltage,
        "current_abs": current_abs,
        "range_km": range_km,
        "maintenance_count": maintenance_count,
        "days_since_service": days_since_service,
    }, risk


def train_and_evaluate(force=False):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    metrics_path = ARTIFACT_DIR / "evaluation_metrics.joblib"

    if MODEL_PATH.exists() and DATASET_PATH.exists() and not force:
        model = joblib.load(MODEL_PATH)
        metrics = joblib.load(metrics_path) if metrics_path.exists() else None
        if metrics:
            return model, metrics

    features, labels = _make_dataset()

    x = np.column_stack([features[name] for name in FEATURES])

    x_train, x_test, y_train, y_test = train_test_split(
        x,
        labels,
        test_size=0.25,
        random_state=42,
        stratify=labels
    )

    model = RandomForestClassifier(
        n_estimators=250,
        max_depth=10,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    )

    model.fit(x_train, y_train)
    predicted = model.predict(x_test)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, predicted)), 4),
        "test_samples": int(len(y_test)),
        "train_samples": int(len(y_train)),
        "classification_report": classification_report(
            y_test,
            predicted,
            labels=LABELS,
            output_dict=True,
            zero_division=0
        ),
        "confusion_matrix": confusion_matrix(
            y_test, predicted, labels=LABELS
        ).tolist(),
        "labels": LABELS,
        "notice": (
            "Evaluation uses a held-out split of synthetic, "
            "rule-labelled data. It is not evidence of real-world "
            "predictive accuracy."
        )
    }

    joblib.dump(model, MODEL_PATH)
    joblib.dump(metrics, metrics_path)

    with DATASET_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=FEATURES + ["risk_label"]
        )
        writer.writeheader()

        for i in range(len(labels)):
            row = {
                name: round(float(features[name][i]), 3)
                for name in FEATURES
            }
            row["risk_label"] = str(labels[i])
            writer.writerow(row)

    return model, metrics


def predict(features):
    model, _ = train_and_evaluate()

    vector = np.array([
        [float(features[name]) for name in FEATURES]
    ])

    prediction = str(model.predict(vector)[0])
    probabilities = model.predict_proba(vector)[0]

    confidence = {
        str(label): round(float(prob), 4)
        for label, prob in zip(model.classes_, probabilities)
    }

    recommendations = {
        "High": [
            "Prioritise a technician inspection.",
            "Review battery temperature and voltage readings.",
            "Check recent maintenance history before returning the vehicle to service."
        ],
        "Medium": [
            "Schedule a preventive inspection.",
            "Monitor battery temperature and state of health.",
            "Review service interval and charging behaviour."
        ],
        "Low": [
            "Continue routine maintenance.",
            "Keep collecting battery telemetry for trend analysis."
        ]
    }

    return {
        "risk_level": prediction,
        "class_probabilities": confidence,
        "recommendations": recommendations[prediction]
    }
