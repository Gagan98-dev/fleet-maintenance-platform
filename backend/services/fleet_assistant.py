import re


def classify_intent(message, previous_intent=None):
    text = str(message or "").strip().lower()
    if not text:
        return "help"

    if previous_intent == "priority" and text in {"why", "why?", "explain", "explain?"}:
        return "vehicle_risk"
    if previous_intent == "vehicle_risk" and text in {
        "why", "why?", "explain", "explain?", "more", "tell me more", "what about it"
    }:
        return "vehicle_risk"

    if any(term in text for term in ("how many", "total vehicles", "registered vehicles", "fleet count")):
        return "vehicle_count"
    if any(term in text for term in ("which vehicle", "needs attention", "attention first", "maintenance first", "priority", "priorit")):
        return "priority"
    if any(term in text for term in ("anomal", "battery issue", "battery fault")):
        return "anomalies"
    if any(term in text for term in ("pending maintenance", "maintenance task", "maintenance tasks", "service task")):
        return "maintenance"
    if any(term in text for term in ("charging", "charger", "station", "charging situation")):
        return "charging"
    if any(term in text for term in ("energy", "consumption", "kwh", "electricity")):
        return "energy"
    if any(term in text for term in ("why", "risk", "explain", "prediction")):
        return "vehicle_risk"
    if any(term in text for term in ("vehicle", "fleet", "status", "attention")):
        return "vehicle_count"
    return "help"
