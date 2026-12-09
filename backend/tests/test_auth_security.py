import asyncio
import json
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

import main
from security import TokenError, create_access_token, decode_access_token, hash_password, verify_password


def test_request(path, token=None, method="GET"):
    headers = []
    if token:
        headers.append((b"authorization", ("Bearer " + token).encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 49301),
        "server": ("testserver", 80),
    }
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    return Request(scope, receive)


class AuthenticationAndAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///file:fastfleet_auth_test_" + uuid.uuid4().hex +
            "?mode=memory&cache=shared&uri=true",
            connect_args={"check_same_thread": False},
            poolclass=QueuePool,
        )
        self.sessions = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.engine_patch = patch.object(main, "engine", self.engine)
        self.session_patch = patch.object(main, "SessionLocal", self.sessions)
        self.env_patch = patch.dict(os.environ, {
            "AUTH_SECRET_KEY": "test-only-key-never-used-outside-isolated-tests-123456",
            "AUTH_TOKEN_TTL_MINUTES": "60",
        })
        self.engine_patch.start()
        self.session_patch.start()
        self.env_patch.start()
        main.Base.metadata.create_all(bind=self.engine)
        self.admin = self._add_user("admin@example.test", "Test Admin", "Admin")
        self.manager = self._add_user("manager@example.test", "Test Manager", "Manager")
        self.operator = self._add_user("operator@example.test", "Assigned Operator", "Operator")

    def tearDown(self):
        self.env_patch.stop()
        self.session_patch.stop()
        self.engine_patch.stop()
        self.engine.dispose()

    def _add_user(self, email, name, role, *, must_change=False):
        with self.sessions() as db:
            user = main.AuthUser(
                email=email,
                full_name=name,
                password_hash=hash_password("Initial testing password 1!"),
                role=role,
                is_active=True,
                must_change_password=must_change,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user.id

    def _token(self, user_id, claim_role=None):
        with self.sessions() as db:
            user = db.query(main.AuthUser).filter(main.AuthUser.id == user_id).one()
            role = claim_role or user.role
            token, claims = create_access_token(user.id, role, main.auth_secret())
            db.add(main.AuthSession(
                jti=claims["jti"],
                user_id=user.id,
                expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc),
            ))
            db.commit()
            return token

    def _middleware(self, path, token=None, method="GET", endpoint=None):
        request = test_request(path, token, method)
        async def call_next(req):
            if endpoint:
                result = endpoint(req)
                if asyncio.iscoroutine(result):
                    result = await result
                return JSONResponse(jsonable_encoder(result))
            return Response("reached endpoint", status_code=200)
        return asyncio.run(main.authenticate_and_authorize(request, call_next))

    def _http_exchange(self, path, method="GET", token=None, body=None):
        raw_body = json.dumps(body or {}).encode("utf-8") if body is not None else b""
        headers = [(b"host", b"testserver"), (b"content-length", str(len(raw_body)).encode("ascii"))]
        if body is not None:
            headers.append((b"content-type", b"application/json"))
        if token:
            headers.append((b"authorization", ("Bearer " + token).encode("ascii")))
        sent_request = False
        response_messages = []
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": method, "scheme": "http", "path": path,
            "raw_path": path.encode("ascii"), "query_string": b"", "headers": headers,
            "client": ("127.0.0.1", 49001), "server": ("testserver", 80),
            "root_path": "", "state": {},
        }

        async def receive():
            nonlocal sent_request
            if not sent_request:
                sent_request = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            response_messages.append(message)

        async def invoke():
            await main.app(scope, receive, send)

        asyncio.run(invoke())
        status = next(item["status"] for item in response_messages if item["type"] == "http.response.start")
        content = b"".join(item.get("body", b"") for item in response_messages if item["type"] == "http.response.body")
        return status, json.loads(content) if content else None

    def test_real_asgi_login_existing_api_mutation_identity_and_logout(self):
        with self.sessions() as db:
            db.add(main.Vehicle(vehicle_number="HTTP-001", model="API test EV", vehicle_type="Van", status="Active"))
            db.commit()
        status, _ = self._http_exchange("/api/vehicles")
        self.assertEqual(status, 401)

        status, login = self._http_exchange(
            "/api/auth/login", "POST",
            body={"email": "manager@example.test", "password": "Initial testing password 1!"},
        )
        self.assertEqual(status, 200)
        token = login["access_token"]

        status, vehicles = self._http_exchange("/api/vehicles", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(vehicles[0]["vehicle_number"], "HTTP-001")
        self.assertIn("driver", vehicles[0])

        status, scheduled = self._http_exchange(
            "/api/actions/maintenance",
            "POST",
            token,
            {
                "vehicle_id": 1,
                "maintenance_type": "API inspection",
                "manager_confirmed": False,
                "performed_by": "Caller supplied fake identity",
            },
        )
        self.assertEqual(status, 201)
        status, history = self._http_exchange("/api/operations", token=token)
        self.assertEqual(status, 200)
        operation = next(item for item in history["operations"] if item["entity_id"] == scheduled["maintenance_id"])
        self.assertEqual(operation["performed_by"], "Test Manager")
        with self.sessions() as db:
            audit = db.query(main.AuditLog).filter(
                main.AuditLog.action == "api.post",
                main.AuditLog.target_id == "/api/actions/maintenance",
            ).one()
            self.assertEqual(json.loads(audit.details)["status_code"], 201)
            self.assertNotIn("Caller supplied fake identity", audit.details)

        status, _ = self._http_exchange("/api/auth/logout", "POST", token)
        self.assertEqual(status, 200)
        status, _ = self._http_exchange("/api/vehicles", token=token)
        self.assertEqual(status, 401)

    def test_admin_account_bootstrap_policy_system_secrets_and_temporary_password(self):
        admin_token = self._token(self.admin)
        status, denied_self_demotion = self._http_exchange(
            "/api/admin/users/" + str(self.admin),
            "PUT",
            admin_token,
            {"role": "Manager"},
        )
        self.assertEqual(status, 409)
        with self.sessions() as db:
            self.assertEqual(db.query(main.AuthUser).filter(main.AuthUser.id == self.admin).one().role, "Admin")

        status, system = self._http_exchange("/api/admin/system", token=admin_token)
        self.assertEqual(status, 200)
        self.assertTrue(system["authentication_secret_configured"])
        self.assertNotIn(os.environ["AUTH_SECRET_KEY"], json.dumps(system))

        status, created = self._http_exchange(
            "/api/admin/users",
            "POST",
            admin_token,
            {
                "email": "newoperator@example.test",
                "full_name": "New Operator",
                "role": "Operator",
                "password": "Temporary new account 4!",
            },
        )
        self.assertEqual(status, 201)
        self.assertNotIn("password_hash", created["user"])
        self.assertTrue(created["user"]["must_change_password"])

        status, login = self._http_exchange(
            "/api/auth/login",
            "POST",
            body={"email": "newoperator@example.test", "password": "Temporary new account 4!"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(login["user"]["role"], "Operator")
        status, blocked = self._http_exchange("/api/vehicles", token=login["access_token"])
        self.assertEqual(status, 403)

        status, changed = self._http_exchange(
            "/api/auth/change-password",
            "POST",
            login["access_token"],
            {"current_password": "Temporary new account 4!", "new_password": "Permanent account password 5!"},
        )
        self.assertEqual(status, 200)
        self.assertFalse(changed["user"]["must_change_password"])
        status, _ = self._http_exchange("/api/vehicles", token=changed["access_token"])
        self.assertEqual(status, 200)

    def test_production_simulator_requires_explicit_opt_in(self):
        with patch.dict(os.environ, {"APP_ENV": "", "ENVIRONMENT": "", "ALLOW_PRODUCTION_SIMULATION": "false"}):
            self.assertTrue(main.production_environment())
            self.assertFalse(main.production_simulation_allowed())
        with patch.dict(os.environ, {"APP_ENV": "production", "ALLOW_PRODUCTION_SIMULATION": "false"}):
            self.assertFalse(main.production_simulation_allowed())
            with self.assertRaises(Exception) as error:
                main.ensure_simulation_allowed()
            self.assertEqual(getattr(error.exception, "status_code", None), 403)
            with self.assertRaises(Exception) as error:
                main.simulate_battery_telemetry()
            self.assertEqual(getattr(error.exception, "status_code", None), 403)
        with patch.dict(os.environ, {"APP_ENV": "production", "ALLOW_PRODUCTION_SIMULATION": "true"}):
            self.assertTrue(main.production_simulation_allowed())

    def test_password_hash_and_signed_token_reject_tampering_and_expiry(self):
        encoded = hash_password("Correct horse battery staple!")
        self.assertNotEqual(encoded, "Correct horse battery staple!")
        self.assertTrue(verify_password("Correct horse battery staple!", encoded))
        self.assertFalse(verify_password("wrong password", encoded))
        token, _ = create_access_token(7, "Admin", "a-sufficiently-long-test-signing-secret", now=1000, ttl_seconds=60)
        self.assertEqual(decode_access_token(token, "a-sufficiently-long-test-signing-secret", now=1010)["sub"], "7")
        with self.assertRaises(TokenError):
            decode_access_token(token + "tampered", "a-sufficiently-long-test-signing-secret", now=1010)
        with self.assertRaises(TokenError):
            decode_access_token(token, "a-sufficiently-long-test-signing-secret", now=1060)

    def test_unauthenticated_api_is_denied_and_db_role_overrides_token_role(self):
        denied = self._middleware("/api/vehicles")
        self.assertEqual(denied.status_code, 401)

        operator_token_with_admin_claim = self._token(self.operator, "Admin")
        denied_admin = self._middleware("/api/admin/users", operator_token_with_admin_claim)
        self.assertEqual(denied_admin.status_code, 403)

        manager_token = self._token(self.manager)
        manager_admin = self._middleware("/api/admin/overview", manager_token)
        self.assertEqual(manager_admin.status_code, 403)
        manager_read = self._middleware("/api/vehicles", manager_token)
        self.assertEqual(manager_read.status_code, 200)

    def test_login_returns_session_and_logout_revokes_it(self):
        login = main.auth_login(
            main.LoginRequest(email="ADMIN@example.test", password="Initial testing password 1!"),
            test_request("/api/auth/login", method="POST"),
        )
        self.assertEqual(login["user"]["role"], "Admin")
        self.assertNotIn("password_hash", login["user"])
        self.assertEqual(self._middleware("/api/vehicles", login["access_token"]).status_code, 200)

        logged_out = self._middleware(
            "/api/auth/logout",
            login["access_token"],
            "POST",
            endpoint=main.auth_logout,
        )
        self.assertEqual(logged_out.status_code, 200)
        self.assertEqual(self._middleware("/api/vehicles", login["access_token"]).status_code, 401)

        with self.assertRaises(Exception) as error:
            main.auth_login(
                main.LoginRequest(email="admin@example.test", password="incorrect password"),
                test_request("/api/auth/login", method="POST"),
            )
        self.assertEqual(getattr(error.exception, "status_code", None), 401)

    def test_manager_confirmation_flag_and_performed_by_body_are_not_authoritative(self):
        with self.sessions() as db:
            vehicle = main.Vehicle(vehicle_number="AUTH-001", model="Test EV", vehicle_type="Van", status="Active")
            db.add(vehicle)
            db.commit()
            db.refresh(vehicle)
            vehicle_id = vehicle.id

        manager_token = self._token(self.manager)
        request = main.MaintenanceActionCreate(
            vehicle_id=vehicle_id,
            maintenance_type="Inspection",
            manager_confirmed=False,
            performed_by="Fake Administrator",
        )
        response = self._middleware(
            "/api/actions/maintenance",
            manager_token,
            "POST",
            endpoint=lambda _request: main.schedule_maintenance_action(request),
        )
        self.assertEqual(response.status_code, 200)
        with self.sessions() as db:
            operation = db.query(main.FleetOperation).filter(
                main.FleetOperation.action_type == "maintenance.scheduled"
            ).one()
            self.assertEqual(operation.performed_by, "Test Manager")

    def test_operator_can_only_add_notes_to_work_assigned_to_account(self):
        with self.sessions() as db:
            vehicle = main.Vehicle(vehicle_number="AUTH-002", model="Test EV", vehicle_type="Van", status="Active")
            db.add(vehicle)
            db.flush()
            task = main.Maintenance(
                vehicle_id=vehicle.id,
                maintenance_type="Battery check",
                status="Scheduled",
                assigned_to="operator@example.test",
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            task_id = task.id
            other = main.Maintenance(
                vehicle_id=vehicle.id, maintenance_type="Other task",
                status="Scheduled", assigned_to="Someone Else",
            )
            db.add(other)
            db.commit()
            db.refresh(other)
            other_id = other.id

        token = self._token(self.operator)
        note = main.MaintenanceNoteRequest(
            note="Inspected pack connector",
            manager_confirmed=False,
            performed_by="Spoofed Name",
        )
        response = self._middleware(
            "/api/maintenance/" + str(task_id) + "/notes", token, "POST",
            endpoint=lambda _request: main.add_maintenance_note(task_id, note),
        )
        self.assertEqual(response.status_code, 200)
        with self.sessions() as db:
            saved = db.query(main.Maintenance).filter(main.Maintenance.id == task_id).one()
            self.assertIn("Assigned Operator", saved.service_notes)
            self.assertNotIn("Spoofed Name", saved.service_notes)

        with self.assertRaises(Exception) as error:
            self._middleware(
                "/api/maintenance/" + str(other_id) + "/notes", token, "POST",
                endpoint=lambda _request: main.add_maintenance_note(other_id, note),
            )
        self.assertEqual(getattr(error.exception, "status_code", None), 403)

        complete = main.MaintenanceCompleteRequest(
            note="Work completed",
            manager_confirmed=False,
            performed_by="Spoofed Name",
        )
        completed = self._middleware(
            "/api/maintenance/" + str(task_id) + "/complete", token, "POST",
            endpoint=lambda _request: main.complete_maintenance(task_id, complete),
        )
        self.assertEqual(completed.status_code, 200)

        with self.assertRaises(Exception) as error:
            self._middleware(
                "/api/maintenance/" + str(other_id) + "/complete", token, "POST",
                endpoint=lambda _request: main.complete_maintenance(other_id, complete),
            )
        self.assertEqual(getattr(error.exception, "status_code", None), 403)

    def test_admin_reset_token_is_one_time_and_changes_password(self):
        admin_token = self._token(self.admin)
        response = self._middleware(
            "/api/admin/users/" + str(self.operator) + "/password-reset",
            admin_token,
            "POST",
            endpoint=lambda _request: main.admin_create_password_reset(self.operator),
        )
        self.assertEqual(response.status_code, 200)
        payload = response.body
        import json
        reset = json.loads(payload)
        raw_token = reset["reset_token"]
        result = main.auth_password_reset_complete(
            main.PasswordResetComplete(token=raw_token, new_password="A new secure password 2!"),
            test_request("/api/auth/password-reset/complete", method="POST"),
        )
        self.assertIn("Password updated", result["message"])
        with self.sessions() as db:
            user = db.query(main.AuthUser).filter(main.AuthUser.id == self.operator).one()
            self.assertTrue(verify_password("A new secure password 2!", user.password_hash))
        with self.assertRaises(Exception) as error:
            main.auth_password_reset_complete(
                main.PasswordResetComplete(token=raw_token, new_password="Another secure password 3!"),
                test_request("/api/auth/password-reset/complete", method="POST"),
            )
        self.assertEqual(getattr(error.exception, "status_code", None), 400)


class ProductionSimulatorPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_persisted_enabled_flag_does_not_generate_in_production_by_default(self):
        engine = create_engine(
            "sqlite+pysqlite:///file:fastfleet_prod_sim_test_" + uuid.uuid4().hex +
            "?mode=memory&cache=shared&uri=true",
            connect_args={"check_same_thread": False},
            poolclass=QueuePool,
        )
        sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        main.Base.metadata.create_all(bind=engine)
        with sessions() as db:
            db.add(main.SimulatorConfig(id=1, enabled=True, interval_seconds=5))
            db.commit()

        engine_patch = patch.object(main, "engine", engine)
        sessions_patch = patch.object(main, "SessionLocal", sessions)
        environment_patch = patch.dict(os.environ, {
            "APP_ENV": "production",
            "ALLOW_PRODUCTION_SIMULATION": "false",
        })
        run_calls = []
        run_patch = patch.object(main, "_record_simulator_run", lambda: run_calls.append(True))
        engine_patch.start()
        sessions_patch.start()
        environment_patch.start()
        run_patch.start()
        try:
            async with main.lifespan(main.app):
                await asyncio.sleep(0.1)
                self.assertEqual(run_calls, [])
                with sessions() as db:
                    self.assertEqual(db.query(main.BatteryTelemetry).count(), 0)
        finally:
            run_patch.stop()
            environment_patch.stop()
            sessions_patch.stop()
            engine_patch.stop()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
