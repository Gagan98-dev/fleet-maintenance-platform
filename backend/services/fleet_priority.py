from datetime import datetime, timezone


URGENCY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Monitor": 3}


def _age_seconds(recorded_at, now):
    if recorded_at is None:
        return None
    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return max(0, int((now - recorded_at).total_seconds()))


def rank_fleet(records, stale_after_seconds=900, now=None):
    """Rank fleet records by transparent triage rules, without a composite score.

    The ordering is lexicographic: urgency tier, model risk probability,
    anomaly score, unresolved maintenance count, telemetry age, then vehicle
    number. Urgency thresholds reuse the battery warning thresholds and the
    existing model's risk categories. The rank is an ordinal work queue, not a
    predicted failure probability or a weighted priority score.
    """
    now = now or datetime.now(timezone.utc)
    prepared = []

    for record in records:
        vehicle = record.get("vehicle") or {}
        reading = record.get("reading")
        risk = record.get("risk") or {}
        anomaly = record.get("anomaly") or {}
        pending_count = int(record.get("pending_count") or 0)

        age_seconds = _age_seconds(
            reading.get("recorded_at") if reading else None, now
        )
        telemetry_state = (
            "missing" if reading is None
            else "stale" if age_seconds is None or age_seconds > stale_after_seconds
            else "fresh"
        )

        reasons = []
        recommendations = []
        critical_conditions = []
        high_conditions = []

        if reading:
            soc = reading.get("soc")
            soh = reading.get("soh")
            temperature = reading.get("temperature")
            if soc is not None:
                if soc <= 10:
                    critical_conditions.append("Battery charge is critically low (10% or less).")
                elif soc <= 20:
                    high_conditions.append("Battery charge is low (20% or less).")
            if soh is not None:
                if soh <= 60:
                    critical_conditions.append("Battery state of health is critically low (60% or less).")
                elif soh <= 75:
                    high_conditions.append("Battery state of health is low (75% or less).")
            if temperature is not None:
                if temperature >= 55:
                    critical_conditions.append("Battery temperature is critically elevated (55°C or higher).")
                elif temperature >= 45:
                    high_conditions.append("Battery temperature is elevated (45°C or higher).")

        reasons.extend(critical_conditions)
        reasons.extend(high_conditions)

        risk_probability = risk.get("predicted_probability")
        risk_category = str(risk.get("risk_category") or "").title()
        if risk_probability is not None:
            try:
                risk_probability = float(risk_probability)
            except (TypeError, ValueError):
                risk_probability = None
        if risk_category == "High":
            high_conditions.append(
                "The experimental Random Forest classifies maintenance risk as High."
            )
        elif risk_category == "Medium":
            reasons.append(
                "The experimental Random Forest classifies maintenance risk as Medium."
            )
        if risk_probability is not None:
            reasons.append(
                f"Random Forest model estimate: {risk_probability * 100:.1f}% "
                "relative to its synthetic training distribution; this is not a validated failure probability."
            )

        anomaly_score = anomaly.get("anomaly_score")
        try:
            anomaly_score = float(anomaly_score) if anomaly_score is not None else None
        except (TypeError, ValueError):
            anomaly_score = None
        anomaly_category = str(anomaly.get("category") or "").title()
        if anomaly_category == "Anomaly":
            high_conditions.append("Isolation Forest flagged an unusual battery telemetry pattern.")
        elif anomaly_category == "Warning":
            reasons.append("Isolation Forest marked the battery telemetry for review.")
        if anomaly_score is not None:
            reasons.append(
                f"Battery anomaly score: {anomaly_score:.1f}/100 "
                "(anomaly score, not a probability)."
            )

        reasons.extend(item for item in high_conditions if item not in reasons)
        status = str(vehicle.get("status") or "Unknown")
        if status.lower() == "maintenance":
            reasons.append("Vehicle is already marked as in maintenance; confirm the open work order.")
        elif status.lower() not in {"active", "charging", "idle"}:
            reasons.append(f"Vehicle status is {status}; verify current availability.")

        if pending_count:
            reasons.append(f"{pending_count} unresolved maintenance task(s) are recorded.")
        if telemetry_state == "missing":
            reasons.append("No battery telemetry is available, so battery condition cannot be assessed.")
        elif telemetry_state == "stale":
            reasons.append(
                f"Latest battery telemetry is {age_seconds} seconds old and exceeds the "
                f"{stale_after_seconds}-second freshness window."
            )

        if critical_conditions:
            urgency = "Critical"
        elif high_conditions:
            urgency = "High"
        elif pending_count or telemetry_state != "fresh" or risk_category == "Medium" or anomaly_category == "Warning":
            urgency = "Medium"
        else:
            urgency = "Monitor"

        if reading:
            if reading.get("temperature") is not None and reading["temperature"] >= 45:
                recommended_action = "Have a manager arrange a battery thermal inspection and review service availability."
            elif reading.get("soc") is not None and reading["soc"] <= 20:
                recommended_action = "Have a manager plan charging before the next duty cycle."
            elif reading.get("soh") is not None and reading["soh"] <= 75:
                recommended_action = "Have a manager schedule a battery health inspection."
            elif anomaly_category == "Anomaly":
                recommended_action = "Have a manager review the flagged measurements and arrange an inspection if warranted."
            elif pending_count:
                recommended_action = "Assign an owner and review the unresolved maintenance tasks."
            elif risk_category == "High":
                recommended_action = "Review the signed model contributions and verify the vehicle with an inspection."
            elif telemetry_state != "fresh":
                recommended_action = "Generate fresh simulated telemetry or verify the configured telemetry source."
            else:
                recommended_action = "Continue routine monitoring and follow the next scheduled inspection."
        elif pending_count:
            recommended_action = "Assign an owner to the unresolved maintenance tasks and obtain current telemetry."
        else:
            recommended_action = "Obtain current telemetry before making a battery or maintenance decision."

        if not reasons:
            reasons.append("No elevated maintenance, battery, status, or freshness signals were found.")

        prepared.append({
            "vehicle_id": vehicle.get("id"),
            "vehicle_number": vehicle.get("vehicle_number") or f"Vehicle {vehicle.get('id', 'unknown')}",
            "vehicle_model": vehicle.get("model"),
            "vehicle_status": status,
            "urgency": urgency,
            "risk_category": risk_category or "Unavailable",
            "risk_probability": risk_probability,
            "anomaly_category": anomaly_category or "Unavailable",
            "anomaly_score": anomaly_score,
            "pending_count": pending_count,
            "telemetry_freshness": {
                "state": telemetry_state,
                "age_seconds": age_seconds,
                "stale_after_seconds": stale_after_seconds,
                "recorded_at": reading.get("recorded_at") if reading else None,
            },
            "reasons": reasons,
            "recommended_action": recommended_action,
            "priority_policy": (
                "Rule-based urgency tiers with a transparent lexicographic tie-break; "
                "not a composite score or causal assessment."
            ),
            "_sort": (
                URGENCY_ORDER[urgency],
                -(risk_probability if risk_probability is not None else -1),
                -(anomaly_score if anomaly_score is not None else -1),
                -pending_count,
                -(age_seconds if age_seconds is not None else -1),
                str(vehicle.get("vehicle_number") or ""),
            ),
        })

    prepared.sort(key=lambda item: item["_sort"])
    for index, item in enumerate(prepared, start=1):
        item["priority_rank"] = index
        del item["_sort"]
    return prepared
