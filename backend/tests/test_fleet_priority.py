import unittest
from datetime import datetime, timedelta, timezone

from services.fleet_assistant import classify_intent
from services.fleet_priority import rank_fleet


class FleetPriorityTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def test_critical_temperature_is_ranked_first_without_composite_score(self):
        records = [
            {
                "vehicle": {"id": 2, "vehicle_number": "EV-2", "status": "Active"},
                "reading": {"soc": 70, "soh": 90, "temperature": 61, "recorded_at": self.now},
                "risk": {"risk_category": "Medium", "predicted_probability": 0.5},
                "anomaly": {"category": "Normal", "anomaly_score": 10},
                "pending_count": 0,
            },
            {
                "vehicle": {"id": 1, "vehicle_number": "EV-1", "status": "Active"},
                "reading": {"soc": 80, "soh": 92, "temperature": 30, "recorded_at": self.now},
                "risk": {"risk_category": "Low", "predicted_probability": 0.1},
                "anomaly": {"category": "Normal", "anomaly_score": 5},
                "pending_count": 0,
            },
        ]
        result = rank_fleet(records, stale_after_seconds=900, now=self.now)
        self.assertEqual([item["vehicle_id"] for item in result], [2, 1])
        self.assertEqual(result[0]["urgency"], "Critical")
        self.assertEqual([item["priority_rank"] for item in result], [1, 2])
        self.assertTrue(all("priority_score" not in item for item in result))

    def test_missing_and_stale_telemetry_are_explicit(self):
        result = rank_fleet([
            {
                "vehicle": {"id": 1, "vehicle_number": "EV-1", "status": "Idle"},
                "reading": {"soc": 70, "soh": 90, "temperature": 30, "recorded_at": self.now - timedelta(seconds=901)},
                "risk": {},
                "anomaly": {},
                "pending_count": 1,
            },
            {
                "vehicle": {"id": 2, "vehicle_number": "EV-2", "status": "Active"},
                "reading": None,
                "risk": {},
                "anomaly": {},
                "pending_count": 0,
            },
        ], stale_after_seconds=900, now=self.now)
        self.assertEqual(result[0]["telemetry_freshness"]["state"], "stale")
        self.assertTrue(any("unresolved maintenance" in reason for reason in result[0]["reasons"]))
        self.assertEqual(result[1]["telemetry_freshness"]["state"], "missing")
        self.assertTrue(any("cannot be assessed" in reason for reason in result[1]["reasons"]))


class AssistantIntentTests(unittest.TestCase):
    def test_known_questions_and_followups(self):
        self.assertEqual(classify_intent("How many vehicles are registered?"), "vehicle_count")
        self.assertEqual(classify_intent("Which vehicle needs maintenance first?"), "priority")
        self.assertEqual(classify_intent("Are there anomalies?"), "anomalies")
        self.assertEqual(classify_intent("Why?", previous_intent="vehicle_risk"), "vehicle_risk")


if __name__ == "__main__":
    unittest.main()
