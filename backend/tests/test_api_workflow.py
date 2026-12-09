import asyncio
import os
import threading
import unittest
import uuid
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

import main
from services.battery_anomaly_ml import analyze_battery_reading


def make_test_database():
    database_name = "file:fastfleet_test_" + uuid.uuid4().hex
    engine = create_engine(
        "sqlite+pysqlite:///" + database_name + "?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False},
        poolclass=QueuePool,
    )
    main.Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False)


class ApiWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.engine, self.sessions = make_test_database()
        self.engine_patch = patch.object(main, "engine", self.engine)
        self.session_patch = patch.object(main, "SessionLocal", self.sessions)
        self.engine_patch.start()
        self.session_patch.start()
        self.vehicle = main.Vehicle(
            vehicle_number="EV-TEST-01",
            model="Test Demonstrator",
            vehicle_type="Van",
            status="Active",
        )
        with self.sessions() as db:
            db.add(self.vehicle)
            db.commit()
            db.refresh(self.vehicle)
        main.app.state.simulator_wakeup = asyncio.Event()
        main.app.state.simulator_task = None
        main.app.state.simulator_leader = False

    def tearDown(self):
        self.session_patch.stop()
        self.engine_patch.stop()
        self.engine.dispose()

    def test_openapi_preserves_existing_and_adds_expected_api_routes(self):
        paths = main.app.openapi()["paths"]
        for route in (
            "/api/vehicles",
            "/api/maintenance",
            "/api/battery/overview",
            "/api/battery/anomaly-detection",
            "/api/maintenance/predictions",
            "/api/simulation/status",
            "/api/fleet/priority",
            "/api/assistant/chat",
            "/api/operations",
        ):
            self.assertIn(route, paths)
        self.assertIn("get", paths["/api/vehicles"])
        self.assertIn("get", paths["/api/maintenance/predictions"])

    def test_xai_additivity_and_legacy_prediction_fields_with_and_without_battery(self):
        missing = main.maintenance_predictions()["predictions"][0]
        self.assertFalse(missing["telemetry_available"])
        self.assertIn("baseline_probability", missing)
        self.assertIn("predicted_probability", missing)
        self.assertIn("feature_contributions", missing)
        self.assertIn("factors", missing)
        self.assertIn("recommendations", missing)
        self.assertAlmostEqual(
            sum(item["contribution"] for item in missing["feature_contributions"]),
            missing["predicted_probability"] - missing["baseline_probability"],
            delta=1e-6,
        )
        self.assertIn("deterministic", missing["data_quality"]["imputation_reference"].lower())

        main.record_battery_telemetry(main.BatteryReadingCreate(
            vehicle_id=self.vehicle.id,
            soc=34,
            soh=76,
            temperature=46,
            voltage=355,
            current=22,
            range_km=120,
            source="Simulated",
        ))
        complete = main.maintenance_predictions()["predictions"][0]
        self.assertTrue(complete["telemetry_available"])
        self.assertAlmostEqual(
            sum(item["contribution"] for item in complete["feature_contributions"]),
            complete["predicted_probability"] - complete["baseline_probability"],
            delta=1e-6,
        )

    def test_anomaly_missing_values_are_unknown_and_scores_are_not_probabilities(self):
        unknown = analyze_battery_reading({"soc": None})
        self.assertEqual(unknown["category"], "Unknown")
        self.assertIsNone(unknown["anomaly_score"])
        self.assertIn("not a probability", unknown["score_type"].lower())

    def test_priority_assistant_and_existing_payload_shapes(self):
        battery = main.battery_overview()
        self.assertIn("vehicles", battery)
        self.assertIn("data_notice", battery)
        prediction = main.maintenance_predictions()["predictions"][0]
        self.assertEqual(prediction["vehicle_number"], self.vehicle.vehicle_number)

        priority = main.fleet_priority_queue()
        item = priority["priority_items"][0]
        self.assertIn("priority_rank", item)
        self.assertIn("reasons", item)
        self.assertIn("recommended_action", item)
        self.assertNotIn("priority_score", item)

        with patch.dict(os.environ, {"OPENAI_API_KEY": "", "OPENAI_MODEL": ""}):
            first = main.assistant_chat(main.AssistantChatRequest(
                message="How many vehicles are registered?"
            ))
            priority_followup = main.assistant_chat(main.AssistantChatRequest(
                message="Which vehicle needs maintenance first?",
                session_id=first["session_id"],
            ))
            risk_followup = main.assistant_chat(main.AssistantChatRequest(
                message="Why?",
                session_id=first["session_id"],
            ))
        self.assertEqual(first["intent"], "vehicle_count")
        self.assertEqual(priority_followup["intent"], "priority")
        self.assertEqual(risk_followup["intent"], "vehicle_risk")
        self.assertEqual(risk_followup["context_vehicle_id"], self.vehicle.id)
        self.assertTrue(first["answer"])
        self.assertIn("not causal", risk_followup["answer"])
        self.assertTrue(main.assistant_status()["available"])

    def test_manager_confirmed_actions_persist_and_require_confirmation(self):
        denied = main.MaintenanceActionCreate(
            vehicle_id=self.vehicle.id,
            maintenance_type="Battery inspection",
            manager_confirmed=False,
        )
        with self.assertRaises(HTTPException) as error:
            main.schedule_maintenance_action(denied)
        self.assertEqual(error.exception.status_code, 403)

        scheduled = main.schedule_maintenance_action(main.MaintenanceActionCreate(
            vehicle_id=self.vehicle.id,
            maintenance_type="Battery inspection",
            description="Inspect battery pack",
            manager_confirmed=True,
        ))
        record_id = scheduled["maintenance_id"]
        main.assign_maintenance(record_id, main.MaintenanceAssignRequest(
            assigned_to="Workshop A",
            manager_confirmed=True,
        ))
        main.add_maintenance_note(record_id, main.MaintenanceNoteRequest(
            note="Initial diagnostic completed",
            manager_confirmed=True,
        ))
        main.complete_maintenance(record_id, main.MaintenanceCompleteRequest(
            note="Pack inspected",
            manager_confirmed=True,
        ))
        main.update_vehicle_status(self.vehicle.id, main.VehicleStatusActionRequest(
            status="Idle",
            manager_confirmed=True,
        ))

        reading = main.record_battery_telemetry(main.BatteryReadingCreate(
            vehicle_id=self.vehicle.id,
            soc=5,
            soh=90,
            temperature=30,
            voltage=360,
            current=2,
            range_km=15,
            source="Simulated",
        ))
        self.assertEqual(reading["source"], "Simulated")
        alerts = main.list_fleet_alerts(include_acknowledged=False, limit=100)
        self.assertGreaterEqual(alerts["total_alerts"], 1)
        main.acknowledge_fleet_alert(alerts["alerts"][0]["id"], main.AlertAcknowledgeRequest(
            manager_confirmed=True,
        ))

        tasks = main.get_maintenance()
        completed = next(item for item in tasks if item["id"] == record_id)
        self.assertEqual(completed["status"], "Completed")
        self.assertEqual(completed["assigned_to"], "Workshop A")
        self.assertIn("Initial diagnostic completed", completed["service_notes"])
        self.assertEqual(main.get_vehicles()[0]["status"], "Idle")
        history = main.list_fleet_operations(limit=100)["operations"]
        action_types = {item["action_type"] for item in history}
        self.assertTrue({
            "maintenance.scheduled",
            "maintenance.assigned",
            "maintenance.note_added",
            "maintenance.completed",
            "vehicle.status_changed",
            "alert.acknowledged",
        }.issubset(action_types))

    def test_manual_simulation_persists_vehicle_telemetry_and_run_status(self):
        status_before = main.simulation_status()
        self.assertFalse(status_before["enabled"])
        main.update_simulation_config(main.SimulationConfigUpdate(interval_seconds=15))
        result = main.simulate_battery_telemetry()
        self.assertEqual(result["readings_generated"], 1)
        self.assertEqual(result["source"], "Simulated")
        status_after = main.simulation_status()
        self.assertEqual(status_after["run_count"], 1)
        self.assertEqual(status_after["vehicles_with_fresh_telemetry"], 1)
        self.assertTrue(main.get_battery_telemetry(vehicle_id=self.vehicle.id, limit=10))


class BackgroundSimulatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_background_simulator_starts_once_generates_and_stops(self):
        engine, sessions = make_test_database()
        engine_patch = patch.object(main, "engine", engine)
        session_patch = patch.object(main, "SessionLocal", sessions)
        engine_patch.start()
        session_patch.start()
        try:
            async with main.lifespan(main.app):
                first_task = main.app.state.simulator_task
                self.assertIsNotNone(first_task)
                self.assertFalse(first_task.done())
                completed_cycle = threading.Event()
                cycle_calls = []
                def record_and_signal():
                    cycle_calls.append(1)
                    completed_cycle.set()
                    return {"readings_generated": 8}
                with patch.object(main, "_record_simulator_run", record_and_signal):
                    main.start_simulation()
                    did_run = await asyncio.wait_for(asyncio.to_thread(completed_cycle.wait, 5), timeout=6)
                    self.assertTrue(did_run)
                    main.stop_simulation()
                    await asyncio.sleep(0.1)
                    self.assertFalse(main.simulation_status()["enabled"])
                    self.assertEqual(len(cycle_calls), 1)
                    self.assertIs(main.app.state.simulator_task, first_task)
        finally:
            session_patch.stop()
            engine_patch.stop()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
