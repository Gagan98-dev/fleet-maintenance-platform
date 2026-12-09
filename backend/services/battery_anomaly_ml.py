import numpy as np
from functools import lru_cache
from sklearn.ensemble import IsolationForest

FEATURES = [
    "soc",
    "soh",
    "temperature",
    "voltage",
    "current",
    "range_km",
]

@lru_cache(maxsize=1)
def get_model():
    rng = np.random.default_rng(42)
    normal_data = np.column_stack([
        rng.uniform(25, 100, 3000),
        rng.uniform(85, 100, 3000),
        rng.normal(30, 5, 3000).clip(15, 44),
        rng.normal(360, 20, 3000).clip(300, 420),
        rng.normal(0, 35, 3000).clip(-80, 80),
        rng.normal(250, 55, 3000).clip(80, 450),
    ])
    model = IsolationForest(
        n_estimators=200,
        contamination=0.08,
        random_state=42
    )
    model.fit(normal_data)
    return model

def analyze_battery_reading(reading):
    missing = [
        name for name in FEATURES
        if reading.get(name) is None
    ]
    if missing:
        return {
            "anomaly_score": None,
            "category": "Unknown",
            "severity": "Unknown",
            "score_type": "Isolation Forest anomaly score (not a probability)",
            "missing_fields": missing,
            "factors": ["Battery assessment is unavailable because telemetry fields are missing."],
            "recommendations": ["Record complete battery telemetry before relying on anomaly analysis."],
        }

    values = [float(reading[name]) for name in FEATURES]
    if not all(np.isfinite(value) for value in values):
        return {
            "anomaly_score": None,
            "category": "Unknown",
            "severity": "Unknown",
            "score_type": "Isolation Forest anomaly score (not a probability)",
            "missing_fields": [
                name for name, value in zip(FEATURES, values)
                if not np.isfinite(value)
            ],
            "factors": ["Battery assessment is unavailable because telemetry contains non-finite values."],
            "recommendations": ["Record valid finite battery measurements before relying on anomaly analysis."],
        }

    model = get_model()
    sample = np.array(values).reshape(1, -1)
    raw_score = float(model.decision_function(sample)[0])
    is_anomaly = int(model.predict(sample)[0]) == -1

    score = round(max(0, min(100, 50 - raw_score * 100)), 2)

    factors = []
    recommendations = []

    checks = [
        (values[0] <= 20, "Low state of charge", "Check charging status."),
        (values[1] <= 75, "Low battery health", "Schedule battery inspection."),
        (values[2] >= 45, "High battery temperature", "Inspect battery cooling."),
        (values[3] < 300 or values[3] > 420, "Unusual voltage", "Inspect voltage readings."),
        (abs(values[4]) > 70, "Unusual current", "Check power delivery."),
    ]

    for condition, factor, recommendation in checks:
        if condition:
            factors.append(factor)
            recommendations.append(recommendation)

    if is_anomaly:
        category = "Anomaly"
        if not factors:
            factors.append("Unusual combination of battery telemetry values")
            recommendations.append("Inspect battery telemetry and pack condition.")
    elif score >= 35:
        category = "Warning"
    else:
        category = "Normal"

    severity = (
        "High" if category == "Anomaly" or values[2] >= 55 or values[0] <= 10
        else "Medium" if category == "Warning" or factors
        else "Low"
    )

    return {
        "anomaly_score": score,
        "category": category,
        "severity": severity,
        "score_type": "Isolation Forest anomaly score (0-100), not a probability",
        "factors": factors,
        "recommendations": recommendations,
    }

def get_battery_anomaly_model_info():
    return {
        "model_name": "Isolation Forest",
        "training_data": "Synthetic normal operating scenarios",
        "features": FEATURES,
        "score_description": "Decision-function-derived anomaly score from 0 to 100. It is not a failure probability.",
        "disclaimer": "Experimental anomaly detection trained on synthetic demonstration data. Not validated against real-world EV battery failures."
    }
