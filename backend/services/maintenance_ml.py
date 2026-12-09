
from functools import lru_cache
import math
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, roc_auc_score


FEATURE_NAMES = [
    "battery_soh",
    "battery_temp",
    "battery_soc",
    "maintenance_count",
    "pending_count",
    "maintenance_cost",
    "battery_data_available",
    "vehicle_in_maintenance",
]

FEATURE_LABELS = {
    "battery_soh": "Battery state of health",
    "battery_temp": "Battery temperature",
    "battery_soc": "Battery state of charge",
    "maintenance_count": "Recorded maintenance events",
    "pending_count": "Unresolved maintenance tasks",
    "maintenance_cost": "Recorded maintenance cost",
    "battery_data_available": "Battery telemetry availability",
    "vehicle_in_maintenance": "Vehicle marked in maintenance",
}

FEATURE_RECOMMENDATIONS = {
    "battery_soh": "Review the latest battery health reading and schedule an inspection if needed.",
    "battery_temp": "Review recent temperature readings and inspect battery cooling if elevated.",
    "battery_soc": "Check charge level and plan charging before the next duty cycle.",
    "maintenance_count": "Review maintenance history for recurring issues.",
    "pending_count": "Review and update unresolved maintenance tasks.",
    "maintenance_cost": "Review recent maintenance records and associated costs.",
    "battery_data_available": "Record current battery telemetry before relying on this assessment.",
    "vehicle_in_maintenance": "Confirm the vehicle's maintenance status and work order.",
}

EXPLANATION_BACKGROUND_SIZE = 64


def _generate_training_data(samples=4000):
    """
    Generate illustrative synthetic fleet scenarios.
    These are not real vehicle failure records.
    """
    rng = np.random.default_rng(42)

    soh = rng.uniform(55, 100, samples)
    temperature = np.clip(rng.normal(32, 10, samples), 10, 65)
    soc = rng.uniform(5, 100, samples)
    maintenance_count = np.clip(
        rng.poisson(3, samples), 0, 12
    )
    pending_count = rng.binomial(4, 0.22, samples)
    maintenance_cost = np.clip(
        rng.gamma(2.0, 4500, samples), 0, 50000
    )
    battery_available = rng.binomial(1, 0.85, samples)
    vehicle_in_maintenance = rng.binomial(1, 0.08, samples)

    X = np.column_stack([
        soh,
        temperature,
        soc,
        maintenance_count,
        pending_count,
        maintenance_cost,
        battery_available,
        vehicle_in_maintenance,
    ])

    # Synthetic risk relationship with some uncertainty.
    logit = (
        -3.4
        + (85 - soh) * 0.055
        + np.maximum(temperature - 35, 0) * 0.075
        + np.maximum(25 - soc, 0) * 0.035
        + maintenance_count * 0.18
        + pending_count * 0.55
        + np.log1p(maintenance_cost) * 0.10
        + vehicle_in_maintenance * 0.9
        + (1 - battery_available) * 0.25
    )

    probabilities = 1 / (1 + np.exp(-logit))
    y = rng.binomial(1, probabilities)

    return X, y


@lru_cache(maxsize=1)
def _get_trained_model():
    X, y = _generate_training_data()

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.25,
        random_state=42,
        stratify=y,
    )

    model = RandomForestClassifier(
        n_estimators=180,
        max_depth=9,
        min_samples_leaf=4,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )

    model.fit(X_train, y_train)

    predictions = model.predict(X_test)
    probabilities = model.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probabilities)), 4),
        "training_samples": int(len(X_train)),
        "testing_samples": int(len(X_test)),
    }

    return model, metrics


@lru_cache(maxsize=1)
def _get_explanation_background():
    """Return a deterministic sample from the synthetic training distribution."""
    X, y = _generate_training_data()
    X_train, _, _, _ = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )
    indices = np.linspace(
        0, len(X_train) - 1,
        min(EXPLANATION_BACKGROUND_SIZE, len(X_train)),
        dtype=int,
    )
    return X_train[indices]


def _exact_interventional_shapley(model, row):
    """Compute exact Shapley values for class-1 probability over all coalitions.

    Missing coalition features are filled from a fixed background sample drawn
    deterministically from the same synthetic training distribution used by
    the model. With eight features this evaluates all 2**8 coalitions.
    """
    background = _get_explanation_background()
    feature_count = len(FEATURE_NAMES)
    coalition_count = 1 << feature_count
    background_count = len(background)
    counterfactuals = np.tile(background, (coalition_count, 1))

    for mask in range(coalition_count):
        selected = [
            index for index in range(feature_count)
            if mask & (1 << index)
        ]
        if selected:
            start = mask * background_count
            stop = start + background_count
            counterfactuals[start:stop, selected] = row[selected]

    probabilities = model.predict_proba(counterfactuals)[:, 1].reshape(
        coalition_count, background_count
    )
    coalition_values = probabilities.mean(axis=1)
    contributions = np.zeros(feature_count, dtype=float)

    for feature_index in range(feature_count):
        feature_bit = 1 << feature_index
        for mask in range(coalition_count):
            if mask & feature_bit:
                continue
            coalition_size = mask.bit_count()
            weight = 1.0 / (
                feature_count * math.comb(feature_count - 1, coalition_size)
            )
            contributions[feature_index] += weight * (
                coalition_values[mask | feature_bit] - coalition_values[mask]
            )

    return float(coalition_values[0]), float(coalition_values[-1]), contributions


def _format_feature_value(name, value):
    if name in ("battery_soh", "battery_soc"):
        return f"{value:g}%"
    if name == "battery_temp":
        return f"{value:g}°C"
    if name == "maintenance_cost":
        return f"₹{value:,.0f}"
    if name == "battery_data_available":
        return "available" if value == 1 else "unavailable"
    if name == "vehicle_in_maintenance":
        return "marked for maintenance" if value == 1 else "not marked for maintenance"
    return f"{value:g}"


def get_model_info():
    model, metrics = _get_trained_model()

    importance = sorted(
        [
            {
                "feature": FEATURE_NAMES[index],
                "importance": round(float(value), 4),
            }
            for index, value in enumerate(model.feature_importances_)
        ],
        key=lambda item: item["importance"],
        reverse=True,
    )

    return {
        "model_name": "Random Forest Classifier",
        "training_data": "Synthetic demonstration scenarios",
        "explainability": {
            "method": "Exact interventional Shapley values",
            "reference_data": (
                "A deterministic sample of 64 rows from the synthetic "
                "training distribution."
            ),
            "interpretation": (
                "Contributions describe how model inputs shift the model's "
                "probability relative to the reference baseline. They are "
                "not causal effects."
            ),
        },
        "metrics": metrics,
        "feature_importance": importance,
        "limitation": (
            "Metrics are measured on synthetic test data and do not "
            "represent validated real-world breakdown prediction accuracy."
        ),
    }


def predict_maintenance_risk(features):
    supplied = dict(features or {})
    background = _get_explanation_background()
    reference_medians = np.median(background, axis=0)
    battery_names = ("battery_soh", "battery_temp", "battery_soc")
    supplied_battery_available = bool(supplied.get("battery_data_available", 0))
    battery_values_complete = all(
        supplied.get(name) is not None for name in battery_names
    )
    battery_available = supplied_battery_available and battery_values_complete

    resolved = {}
    missing_fields = []
    imputed_features = []
    for index, name in enumerate(FEATURE_NAMES):
        raw_value = supplied.get(name)
        should_impute = (
            name in battery_names and not battery_available
        ) or raw_value is None
        if should_impute:
            missing_fields.append(name)
            imputed_features.append(name)
            if name in battery_names:
                raw_value = float(reference_medians[index])
            elif name == "battery_data_available":
                raw_value = 0.0
            else:
                raw_value = 0.0
        try:
            numeric_value = float(raw_value)
        except (TypeError, ValueError):
            numeric_value = float("nan")
        if not np.isfinite(numeric_value):
            missing_fields.append(name)
            imputed_features.append(name)
            if name in battery_names:
                numeric_value = float(reference_medians[index])
            else:
                numeric_value = 0.0
        resolved[name] = numeric_value

    resolved["battery_data_available"] = 1.0 if battery_available else 0.0
    if not battery_available:
        for name in battery_names:
            if name not in missing_fields:
                missing_fields.append(name)
            if name not in imputed_features:
                imputed_features.append(name)
            index = FEATURE_NAMES.index(name)
            resolved[name] = float(reference_medians[index])

    model, _ = _get_trained_model()
    values = np.array(
        [[resolved[name] for name in FEATURE_NAMES]],
        dtype=float,
    )

    baseline_probability, risk_probability, raw_contributions = (
        _exact_interventional_shapley(model, values[0])
    )
    risk_score = round(risk_probability * 100)

    feature_contributions = []
    model_recommendations = []
    for index, name in enumerate(FEATURE_NAMES):
        contribution = float(raw_contributions[index])
        value = float(resolved[name])
        direction = (
            "raises" if contribution > 1e-10
            else "lowers" if contribution < -1e-10
            else "neutral"
        )
        percentage_points = contribution * 100
        if direction == "neutral":
            explanation = (
                f"At {_format_feature_value(name, value)}, this input has "
                "no measurable contribution to the model estimate."
            )
        else:
            explanation = (
                f"At {_format_feature_value(name, value)}, this input "
                f"{direction} the model's estimated risk by "
                f"{abs(percentage_points):.2f} percentage points relative "
                "to the reference baseline."
            )
        feature_contributions.append({
            "feature": name,
            "label": FEATURE_LABELS[name],
            "value": value,
            "display_value": _format_feature_value(name, value),
            "contribution": round(contribution, 8),
            "direction": direction,
            "input_source": (
                "Synthetic reference imputation; not a vehicle measurement"
                if name in imputed_features
                else "Available database input"
            ),
            "explanation": explanation,
        })
        if contribution > 0.005:
            model_recommendations.append(FEATURE_RECOMMENDATIONS[name])

    feature_contributions.sort(
        key=lambda item: abs(item["contribution"]), reverse=True
    )
    model_recommendations = list(dict.fromkeys(model_recommendations))

    if risk_score >= 65:
        category = "High"
    elif risk_score >= 35:
        category = "Medium"
    else:
        category = "Low"

    factors = []
    recommendations = []

    if not battery_available:
        factors.append(
            "Battery telemetry is unavailable; battery inputs were imputed "
            "from deterministic synthetic reference medians."
        )
        recommendations.append(
            "Record current battery telemetry before using this risk assessment for a maintenance decision."
        )
    else:
        if resolved["battery_soh"] < 80:
            factors.append("Battery state of health is below 80%.")
            recommendations.append("Schedule a battery health inspection.")

        if resolved["battery_temp"] >= 40:
            factors.append("Battery temperature is elevated.")
            recommendations.append("Inspect battery cooling and temperature readings.")

        if resolved["battery_soc"] <= 20:
            factors.append("Battery charge level is critically low.")
            recommendations.append("Plan charging before the next duty cycle.")

    if resolved["pending_count"] > 0:
        factors.append("The vehicle has unresolved maintenance records.")
        recommendations.append("Review and close unresolved maintenance work.")

    if resolved["maintenance_count"] >= 4:
        factors.append("The vehicle has several recorded maintenance events.")
        recommendations.append("Review its maintenance history for recurring issues.")

    if not factors:
        factors.append("No major warning indicators were found in the available inputs.")
        recommendations.append("Continue routine inspections and telemetry monitoring.")

    unique_missing_fields = list(dict.fromkeys(missing_fields))
    return {
        "risk_score": risk_score,
        "risk_category": category,
        "predicted_probability": round(risk_probability, 8),
        "baseline_probability": round(baseline_probability, 8),
        "input_features": {
            name: float(resolved[name]) for name in FEATURE_NAMES
        },
        "feature_contributions": feature_contributions,
        "model_recommendations": model_recommendations,
        "factors": factors,
        "recommendations": recommendations,
        "telemetry_available": battery_available,
        "data_quality": {
            "battery_telemetry_available": battery_available,
            "missing_fields": unique_missing_fields,
            "imputed_features": list(dict.fromkeys(imputed_features)),
            "imputation_reference": (
                "Deterministic feature medians from a sample of the synthetic training distribution."
            ),
        },
    }