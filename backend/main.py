from services.battery_anomaly_ml import analyze_battery_reading, get_battery_anomaly_model_info

import asyncio
import json
import hashlib
import hmac
import logging
import re
import secrets
from contextvars import ContextVar
import os
import random
import uuid
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from services.fleet_priority import rank_fleet
from services.fleet_assistant import classify_intent
from services.maintenance_ml import (
    predict_maintenance_risk,
    get_model_info,
)
from sqlalchemy import (
    create_engine,
    Column,
    Boolean,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Float,
    DateTime,
    ForeignKey,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
    relationship,
    joinedload,
)
from security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# =========================================================
# 1. CONFIGURATION AND DATABASE CONNECTION
# =========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from backend/.env")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    echo=False,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# =========================================================
# 2. DATABASE MODELS
# =========================================================

class Base(DeclarativeBase):
    pass


class AuthUser(Base):
    __tablename__ = "auth_users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(254), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False)
    password_hash = Column(String(200), nullable=False)
    role = Column(String(20), nullable=False, default="Operator")
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    last_login_at = Column(DateTime(timezone=True), nullable=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    jti = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class AuthPasswordReset(Base):
    __tablename__ = "auth_password_resets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)


class AuthLoginThrottle(Base):
    __tablename__ = "auth_login_throttles"

    fingerprint = Column(String(64), primary_key=True)
    failures = Column(Integer, nullable=False, default=0)
    window_started_at = Column(DateTime(timezone=True), nullable=False)
    blocked_until = Column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_email = Column(String(254), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    target_type = Column(String(80), nullable=True)
    target_id = Column(String(100), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20))
    status = Column(String(30), default="Available")

    vehicles = relationship(
        "Vehicle",
        back_populates="assigned_driver",
    )


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_number = Column(String(30), unique=True, nullable=False)
    model = Column(String(100), nullable=False)
    vehicle_type = Column(String(50), default="Car")
    status = Column(String(30), default="Active")

    driver_id = Column(
        Integer,
        ForeignKey("drivers.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    assigned_driver = relationship(
        "Driver",
        back_populates="vehicles",
    )

    maintenance_records = relationship(
        "Maintenance",
        back_populates="vehicle",
    )


class Maintenance(Base):
    __tablename__ = "maintenance"

    id = Column(Integer, primary_key=True, index=True)

    vehicle_id = Column(
        Integer,
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )

    maintenance_type = Column(String(100), nullable=False)
    description = Column(String(300))
    status = Column(String(30), default="Pending")
    cost = Column(Float, default=0)
    assigned_to = Column(String(100), nullable=True)
    service_notes = Column(Text, nullable=True)
    scheduled_for = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    vehicle = relationship(
        "Vehicle",
        back_populates="maintenance_records",
    )


# NEW: BATTERY TELEMETRY TABLE

class BatteryTelemetry(Base):
    __tablename__ = "battery_telemetry"

    id = Column(Integer, primary_key=True, index=True)

    vehicle_id = Column(
        Integer,
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    soc = Column(Float, nullable=False)
    soh = Column(Float, nullable=False)
    temperature = Column(Float, nullable=False)
    voltage = Column(Float, nullable=False)
    current = Column(Float, nullable=False)
    range_km = Column(Float, nullable=False)

    source = Column(String(30), default="Simulated")

    recorded_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )


class FleetOperation(Base):
    __tablename__ = "fleet_operations"

    id = Column(Integer, primary_key=True, index=True)
    action_type = Column(String(60), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True, index=True)
    performed_by = Column(String(100), nullable=False, default="Demonstration operator")
    summary = Column(String(300), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class FleetAlert(Base):
    __tablename__ = "fleet_alerts"
    __table_args__ = (
        UniqueConstraint("reading_id", "alert_type", name="uq_fleet_alert_reading_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True)
    reading_id = Column(Integer, ForeignKey("battery_telemetry.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type = Column(String(80), nullable=False)
    severity = Column(String(20), nullable=False)
    message = Column(String(300), nullable=False)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class SimulatorConfig(Base):
    __tablename__ = "simulator_config"

    id = Column(Integer, primary_key=True, default=1)
    enabled = Column(Boolean, nullable=False, default=False)
    interval_seconds = Column(Integer, nullable=False, default=60)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(String(500), nullable=True)
    run_count = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AssistantSession(Base):
    __tablename__ = "assistant_sessions"

    session_id = Column(String(64), primary_key=True)
    last_intent = Column(String(40), nullable=True)
    last_vehicle_id = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

# =========================================================
# 3. REQUEST VALIDATION MODELS
# =========================================================

class DriverCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    status: str = "Available"


class DriverUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    status: str | None = None


class VehicleCreate(BaseModel):
    vehicle_number: str = Field(min_length=3, max_length=30)
    model: str = Field(min_length=2, max_length=100)
    vehicle_type: str = "Car"
    status: str = "Active"
    driver_id: int | None = None


class VehicleUpdate(BaseModel):
    vehicle_number: str | None = None
    model: str | None = None
    vehicle_type: str | None = None
    status: str | None = None


class AssignmentRequest(BaseModel):
    driver_id: int | None = None


class MaintenanceCreate(BaseModel):
    vehicle_id: int
    maintenance_type: str = Field(min_length=2, max_length=100)
    description: str | None = None
    status: str = "Pending"
    cost: float = Field(default=0, ge=0)


class MaintenanceUpdate(BaseModel):
    maintenance_type: str | None = None
    description: str | None = None
    status: str | None = None
    cost: float | None = Field(default=None, ge=0)


# NEW: BATTERY READING INPUT

class BatteryReadingCreate(BaseModel):
    vehicle_id: int
    soc: float = Field(ge=0, le=100)
    soh: float = Field(ge=0, le=100)
    temperature: float = Field(ge=-50, le=150)
    voltage: float = Field(gt=0)
    current: float
    range_km: float = Field(ge=0)
    source: str = "Manual"


class SimulationConfigUpdate(BaseModel):
    interval_seconds: int = Field(ge=5, le=3600)


class MaintenanceActionCreate(BaseModel):
    vehicle_id: int
    maintenance_type: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    scheduled_for: datetime | None = None
    cost: float = Field(default=0, ge=0)
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class MaintenanceAssignRequest(BaseModel):
    assigned_to: str = Field(min_length=2, max_length=100)
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class MaintenanceNoteRequest(BaseModel):
    note: str = Field(min_length=2, max_length=2000)
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class MaintenanceCompleteRequest(BaseModel):
    note: str | None = Field(default=None, max_length=2000)
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class VehicleStatusActionRequest(BaseModel):
    status: str = Field(min_length=2, max_length=30)
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class AlertAcknowledgeRequest(BaseModel):
    manager_confirmed: bool = False
    performed_by: str = Field(default="Demonstration operator", min_length=2, max_length=100)


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=64)


AuthRole = Literal["Admin", "Manager", "Operator"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class AdminUserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    full_name: str = Field(min_length=2, max_length=100)
    role: AuthRole
    password: str = Field(min_length=12, max_length=1024)


class AdminUserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    role: AuthRole | None = None
    is_active: bool | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordResetComplete(BaseModel):
    token: str = Field(min_length=24, max_length=200)
    new_password: str = Field(min_length=12, max_length=1024)


class AdminSimulatorUpdate(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = Field(default=None, ge=5, le=3600)


class ChargingStationCreate(BaseModel):
    station_code: str = Field(min_length=2, max_length=30)
    location: str = Field(min_length=2, max_length=150)
    charger_type: str = Field(default="DC Fast Charger", min_length=2, max_length=50)
    power_kw: float = Field(default=60, gt=0, le=1000)
    status: str = Field(default="Available", min_length=2, max_length=30)


class ChargingStationUpdate(BaseModel):
    location: str | None = Field(default=None, min_length=2, max_length=150)
    charger_type: str | None = Field(default=None, min_length=2, max_length=50)
    power_kw: float | None = Field(default=None, gt=0, le=1000)
    status: str | None = Field(default=None, min_length=2, max_length=30)

# =========================================================
# 4. AUTHENTICATION AND AUDIT HELPERS
# =========================================================

ROLE_PERMISSIONS = {
    "Admin": [
        "Read fleet data", "Manage users and roles", "Manage fleet records",
        "Manage maintenance and alerts", "Control synthetic simulation",
        "Review audit history", "Manage system settings",
    ],
    "Manager": [
        "Read fleet data", "Manage fleet records", "Manage maintenance and alerts",
        "Control synthetic simulation",
    ],
    "Operator": [
        "Read fleet data", "Add notes to assigned maintenance",
        "Complete assigned maintenance",
    ],
}
AUTH_PUBLIC_PATHS = {"/", "/api/health", "/api/auth/login", "/api/auth/password-reset/complete"}
REQUEST_ACTOR = ContextVar("fastfleet_request_actor", default=None)
LOGGER = logging.getLogger("fastfleet.security")
DUMMY_PASSWORD_HASH = hash_password("FastFleet invalid login sentinel")


def auth_secret():
    secret = os.getenv("AUTH_SECRET_KEY", "").strip()
    if len(secret.encode("utf-8")) < 32 or secret.lower() in {"change_me", "changeme"}:
        raise HTTPException(
            503,
            "Authentication is unavailable until a unique AUTH_SECRET_KEY of at least 32 characters is configured.",
        )
    return secret


def production_environment():
    environment = (os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "production").strip().lower()
    return environment in {"prod", "production"}


def production_simulation_allowed():
    if not production_environment():
        return True
    return os.getenv("ALLOW_PRODUCTION_SIMULATION", "").strip().lower() in {
        "1", "true", "yes",
    }


def ensure_simulation_allowed():
    if not production_simulation_allowed():
        raise HTTPException(
            403,
            "Synthetic simulation is disabled in production unless ALLOW_PRODUCTION_SIMULATION is explicitly enabled.",
        )


def auth_token_ttl_seconds():
    raw = os.getenv("AUTH_TOKEN_TTL_MINUTES", "60")
    try:
        minutes = int(raw)
    except ValueError as exc:
        raise HTTPException(503, "AUTH_TOKEN_TTL_MINUTES must be an integer from 5 to 240.") from exc
    if not 5 <= minutes <= 240:
        raise HTTPException(503, "AUTH_TOKEN_TTL_MINUTES must be an integer from 5 to 240.")
    return minutes * 60


def normalize_email(value):
    email = (value or "").strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email address.")
    return email


def utc_datetime(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def safe_user(user):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": bool(user.is_active),
        "must_change_password": bool(user.must_change_password),
        "created_at": user.created_at,
        "updated_at": user.updated_at,
        "last_login_at": user.last_login_at,
    }


def write_audit(db, action, *, actor=None, target_type=None, target_id=None, details=None):
    actor = actor or REQUEST_ACTOR.get()
    entry = AuditLog(
        actor_user_id=actor.get("id") if actor else None,
        actor_email=actor.get("email") if actor else None,
        action=str(action)[:100],
        target_type=str(target_type)[:80] if target_type else None,
        target_id=str(target_id)[:100] if target_id is not None else None,
        details=json.dumps(details or {}, default=str, separators=(",", ":"))[:4000],
    )
    db.add(entry)
    return entry


def record_request_audit(request, status_code):
    actor = getattr(request.state, "current_user", None)
    db = SessionLocal()
    try:
        write_audit(
            db,
            f"api.{request.method.lower()}",
            actor=actor,
            target_type="api",
            target_id=request.url.path,
            details={"method": request.method, "status_code": status_code},
        )
        db.commit()
    except Exception:
        db.rollback()
        LOGGER.exception("Could not persist an API audit event.")
    finally:
        db.close()


def request_ip(request):
    # Do not trust forwarded headers unless a trusted proxy is explicitly configured.
    return request.client.host if request.client else "unknown"


def create_user_session(db, user, request):
    secret = auth_secret()
    ttl = auth_token_ttl_seconds()
    token, claims = create_access_token(user.id, user.role, secret, ttl_seconds=ttl)
    expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    db.add(AuthSession(jti=claims["jti"], user_id=user.id, expires_at=expires_at))
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl,
        "user": safe_user(user),
    }


def current_actor():
    return REQUEST_ACTOR.get()


def actor_name(suggested_name=""):
    actor = current_actor()
    if actor:
        return actor["full_name"] or actor["email"]
    return suggested_name or "Demonstration operator"


def require_manager_confirmation(requested_confirmation, *, allow_assigned_operator=False):
    actor = current_actor()
    if actor is None:
        if not requested_confirmation:
            raise HTTPException(403, "Manager confirmation is required before this action.")
        return
    permitted = {"Admin", "Manager"}
    if allow_assigned_operator:
        permitted.add("Operator")
    if actor["role"] not in permitted:
        raise HTTPException(403, "Your account is not permitted to perform this action.")


def ensure_operator_assignment(record):
    actor = current_actor()
    if actor and actor["role"] == "Operator":
        assigned_email = (actor.get("email") or "").casefold()
        if not record.assigned_to or record.assigned_to.strip().casefold() != assigned_email:
            raise HTTPException(403, "Operators can only update maintenance assigned to their exact login email.")


def route_required_roles(method, path):
    if path.startswith("/api/admin/") or path in {"/docs", "/redoc", "/openapi.json"}:
        return {"Admin"}
    if path in {"/api/auth/me", "/api/auth/logout", "/api/auth/change-password"}:
        return {"Admin", "Manager", "Operator"}
    if method == "GET":
        return {"Admin", "Manager", "Operator"}
    if method == "POST" and path == "/api/assistant/chat":
        return {"Admin", "Manager", "Operator"}
    if method == "POST" and re.fullmatch(r"/api/maintenance/\d+/(notes|complete)", path):
        return {"Admin", "Manager", "Operator"}
    if method in {"POST", "PUT"} and (
        path.startswith("/api/vehicles")
        or path.startswith("/api/drivers")
        or path.startswith("/api/maintenance")
        or path == "/api/actions/maintenance"
        or re.fullmatch(r"/api/vehicles/\d+/status", path)
        or re.fullmatch(r"/api/alerts/\d+/acknowledge", path)
        or path.startswith("/api/battery/telemetry")
        or path.startswith("/api/battery/simulate")
        or path.startswith("/api/charging/simulate")
        or path.startswith("/api/simulation/")
        or path.startswith("/api/charging/stations")
    ):
        return {"Admin", "Manager"}
    if method == "DELETE" and path.startswith(("/api/vehicles/", "/api/drivers/", "/api/maintenance/")):
        return {"Admin"}
    return set()


def verify_request_identity(request):
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    claims = decode_access_token(token, auth_secret())
    db = SessionLocal()
    try:
        session = db.query(AuthSession).filter(AuthSession.jti == claims["jti"]).first()
        user = db.query(AuthUser).filter(AuthUser.id == int(claims["sub"])).first()
        now = datetime.now(timezone.utc)
        if (
            session is None
            or session.user_id != int(claims["sub"])
            or session.revoked_at is not None
            or utc_datetime(session.expires_at) <= now
            or user is None
            or not user.is_active
        ):
            raise HTTPException(401, "Session is invalid or expired.", headers={"WWW-Authenticate": "Bearer"})
        principal = {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "must_change_password": bool(user.must_change_password),
            "jti": session.jti,
        }
        return principal
    finally:
        db.close()


def admin_write_audit(action, target_type, target_id, details=None):
    db = SessionLocal()
    try:
        write_audit(db, action, target_type=target_type, target_id=target_id, details=details)
        db.commit()
    except Exception:
        db.rollback()
        LOGGER.exception("Could not persist an administrative audit event.")
        raise HTTPException(503, "The administrative change could not be audited.")
    finally:
        db.close()


# =========================================================
# 5. HELPER FUNCTIONS
# =========================================================

def get_vehicle_or_404(db, vehicle_id):
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id
    ).first()

    if not vehicle:
        raise HTTPException(404, "Vehicle not found")

    return vehicle


def get_driver_or_404(db, driver_id):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if not driver:
        raise HTTPException(404, "Driver not found")

    return driver


def get_maintenance_or_404(db, maintenance_id):
    record = db.query(Maintenance).filter(
        Maintenance.id == maintenance_id
    ).first()

    if not record:
        raise HTTPException(404, "Maintenance record not found")

    return record


def validate_driver_assignment(db, driver_id, current_vehicle_id=None):
    if driver_id is None:
        return

    get_driver_or_404(db, driver_id)

    query = db.query(Vehicle).filter(
        Vehicle.driver_id == driver_id
    )

    if current_vehicle_id is not None:
        query = query.filter(Vehicle.id != current_vehicle_id)

    if query.first():
        raise HTTPException(
            409,
            "This driver is already assigned to another vehicle",
        )


def update_driver_assignment_status(db, driver_id):
    if driver_id is None:
        return

    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if driver:
        count = db.query(Vehicle).filter(
            Vehicle.driver_id == driver_id
        ).count()

        driver.status = "Assigned" if count else "Available"


def latest_battery_reading(db, vehicle_id):
    return (
        db.query(BatteryTelemetry)
        .filter(BatteryTelemetry.vehicle_id == vehicle_id)
        .order_by(BatteryTelemetry.recorded_at.desc())
        .first()
    )


def battery_alerts(reading):
    alerts = []

    if reading.soc <= 20:
        alerts.append({
            "type": "Low Battery",
            "severity": "High",
            "message": "Battery charge is critically low.",
        })

    if reading.temperature >= 45:
        alerts.append({
            "type": "High Temperature",
            "severity": "High",
            "message": "Battery temperature is above the safe monitoring threshold.",
        })

    if reading.soh <= 75:
        alerts.append({
            "type": "Battery Degradation",
            "severity": "Medium",
            "message": "Battery health is low and requires inspection.",
        })

    return alerts


def battery_status(reading):
    alerts = battery_alerts(reading)

    if any(alert["severity"] == "High" for alert in alerts):
        return "Warning"

    if alerts:
        return "Attention Required"

    return "Normal"


def battery_reading_response(reading, db=None):
    age_seconds = _telemetry_age_seconds(reading.recorded_at)
    stale_after_seconds = _stale_after_seconds(db)
    return {
        "id": reading.id,
        "vehicle_id": reading.vehicle_id,
        "age_seconds": age_seconds,
        "is_stale": age_seconds is None or age_seconds > stale_after_seconds,
        "freshness": "unknown" if age_seconds is None else "stale" if age_seconds > stale_after_seconds else "fresh",
        "stale_after_seconds": stale_after_seconds,
        "soc": reading.soc,
        "soh": reading.soh,
        "temperature": reading.temperature,
        "voltage": reading.voltage,
        "current": reading.current,
        "range_km": reading.range_km,
        "source": reading.source,
        "recorded_at": reading.recorded_at,
        "battery_status": battery_status(reading),
        "alerts": battery_alerts(reading),
    }


def _telemetry_age_seconds(recorded_at, now=None):
    if recorded_at is None:
        return None
    now = now or datetime.now(timezone.utc)
    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return max(0, int((now - recorded_at).total_seconds()))


def _stale_after_seconds(db=None):
    try:
        configured = max(60, int(os.getenv("TELEMETRY_STALE_AFTER_SECONDS", "900")))
    except (TypeError, ValueError):
        configured = 900
    if db is not None:
        config = db.query(SimulatorConfig).filter(SimulatorConfig.id == 1).first()
        if config:
            configured = max(configured, int(config.interval_seconds) * 3)
    return configured


def get_simulator_config(db):
    config = db.query(SimulatorConfig).filter(SimulatorConfig.id == 1).first()
    if config is None:
        config = SimulatorConfig(id=1, enabled=False, interval_seconds=60, run_count=0)
        db.add(config)
        db.flush()
    return config


def record_fleet_operation(
    db, action_type, entity_type, entity_id, summary,
    vehicle_id=None, performed_by="Demonstration operator", details=None,
):
    operation = FleetOperation(
        action_type=action_type,
        entity_type=entity_type,
        entity_id=entity_id,
        vehicle_id=vehicle_id,
        performed_by=actor_name(performed_by),
        summary=summary,
        details=json.dumps(details, default=str) if details is not None else None,
    )
    db.add(operation)
    return operation


def persist_battery_alerts(db, vehicle, reading):
    candidates = [
        {
            "alert_type": alert["type"],
            "severity": alert["severity"],
            "message": alert["message"],
        }
        for alert in battery_alerts(reading)
    ]
    prediction = analyze_battery_reading({
        "soc": reading.soc,
        "soh": reading.soh,
        "temperature": reading.temperature,
        "voltage": reading.voltage,
        "current": reading.current,
        "range_km": reading.range_km,
    })
    if prediction.get("category") in {"Anomaly", "Warning"}:
        candidates.append({
            "alert_type": "Battery anomaly",
            "severity": prediction.get("severity", "Medium"),
            "message": (
                f"Isolation Forest marked telemetry as {prediction['category']} "
                f"(score {prediction['anomaly_score']}/100; not a probability)."
            ),
        })

    for candidate in candidates:
        exists = db.query(FleetAlert.id).filter(
            FleetAlert.reading_id == reading.id,
            FleetAlert.alert_type == candidate["alert_type"],
        ).first()
        if exists:
            continue
        db.add(FleetAlert(
            vehicle_id=vehicle.id,
            reading_id=reading.id,
            alert_type=candidate["alert_type"],
            severity=candidate["severity"],
            message=candidate["message"],
        ))
    return prediction


def migrate_existing_schema():
    if engine.dialect.name != "postgresql":
        return
    statements = (
        "ALTER TABLE maintenance ADD COLUMN IF NOT EXISTS assigned_to VARCHAR(100)",
        "ALTER TABLE maintenance ADD COLUMN IF NOT EXISTS service_notes TEXT",
        "ALTER TABLE maintenance ADD COLUMN IF NOT EXISTS scheduled_for TIMESTAMPTZ",
        "ALTER TABLE maintenance ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ",
    )
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))

# =========================================================
# 5. INITIAL DEMONSTRATION DATA
# =========================================================

def seed_database():
    db = SessionLocal()

    try:
        if db.query(Driver).count() == 0:
            db.add_all([
                Driver(name="Demo Driver 01", phone="9000000001"),
                Driver(name="Demo Driver 02", phone="9000000002"),
                Driver(name="Demo Driver 03", phone="9000000003"),
                Driver(name="Demo Driver 04", phone="9000000004"),
                Driver(name="Demo Driver 05", phone="9000000005"),
            ])
            db.commit()

        drivers = db.query(Driver).order_by(Driver.id).all()

        if db.query(Vehicle).count() == 0:
            db.add_all([
                Vehicle(
                    vehicle_number="KA03EV1001",
                    model="Tata Nexon EV",
                    vehicle_type="Car",
                    status="Active",
                    driver_id=drivers[0].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1002",
                    model="MG ZS EV",
                    vehicle_type="Car",
                    status="Charging",
                    driver_id=drivers[1].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1003",
                    model="Mahindra Treo",
                    vehicle_type="Three-wheeler",
                    status="Active",
                    driver_id=drivers[2].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1004",
                    model="Tata Tigor EV",
                    vehicle_type="Car",
                    status="Maintenance",
                    driver_id=drivers[3].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1005",
                    model="Electric Delivery Van",
                    vehicle_type="Van",
                    status="Active",
                    driver_id=drivers[4].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1006",
                    model="Electric Bus",
                    vehicle_type="Bus",
                    status="Idle",
                ),
                Vehicle(
                    vehicle_number="KA03EV1007",
                    model="Electric Scooter",
                    vehicle_type="Two-wheeler",
                    status="Active",
                    driver_id=drivers[0].id,
                ),
                Vehicle(
                    vehicle_number="KA03EV1008",
                    model="Electric Cargo Three Wheeler",
                    vehicle_type="Three-wheeler",
                    status="Charging",
                    driver_id=drivers[2].id,
                ),
            ])
            db.commit()

        if db.query(Maintenance).count() == 0:
            vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

            db.add_all([
                Maintenance(
                    vehicle_id=vehicles[0].id,
                    maintenance_type="Battery Inspection",
                    description="Routine battery health inspection",
                    status="Scheduled",
                    cost=2500,
                ),
                Maintenance(
                    vehicle_id=vehicles[1].id,
                    maintenance_type="Brake Inspection",
                    description="Brake system inspection",
                    status="Pending",
                    cost=1800,
                ),
                Maintenance(
                    vehicle_id=vehicles[3].id,
                    maintenance_type="Motor Service",
                    description="Electric motor maintenance",
                    status="In Progress",
                    cost=4500,
                ),
                Maintenance(
                    vehicle_id=vehicles[4].id,
                    maintenance_type="Tyre Replacement",
                    description="Scheduled tyre replacement",
                    status="Completed",
                    cost=6000,
                ),
            ])
            db.commit()

        print("EV FastFleet database initialised successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# =========================================================
# 6. FASTAPI APPLICATION
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    migrate_existing_schema()
    seed_database()

    db = SessionLocal()
    try:
        get_simulator_config(db)
        db.commit()
        for vehicle in db.query(Vehicle).all():
            reading = latest_battery_reading(db, vehicle.id)
            if reading is not None:
                persist_battery_alerts(db, vehicle, reading)
        db.commit()
    finally:
        db.close()

    app.state.simulator_stop = asyncio.Event()
    app.state.simulator_wakeup = asyncio.Event()
    app.state.simulator_leader = False
    app.state.simulator_task = asyncio.create_task(_simulator_worker(app))
    try:
        yield
    finally:
        app.state.simulator_stop.set()
        app.state.simulator_wakeup.set()
        task = app.state.simulator_task
        if task is not None:
            await task


app = FastAPI(
    title="EV FastFleet API",
    description="Intelligent Operations and Analytics Platform for Electric Vehicle Fleets",
    version="1.1.0",
    lifespan=lifespan,
)

_configured_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
if "*" in _configured_origins:
    raise RuntimeError("CORS_ALLOWED_ORIGINS must list explicit trusted origins; wildcards are not supported.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def authenticate_and_authorize(request: Request, call_next):
    path = request.url.path
    method = request.method.upper()

    if method == "OPTIONS" or path in AUTH_PUBLIC_PATHS or path in {"/docs", "/redoc", "/openapi.json"}:
        return await call_next(request)
    if not path.startswith("/api/") and path not in {"/docs", "/redoc", "/openapi.json"}:
        return await call_next(request)

    try:
        principal = verify_request_identity(request)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    except TokenError:
        return JSONResponse(
            status_code=401,
            content={"detail": "Session is invalid or expired."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    allowed_roles = route_required_roles(method, path)
    if principal["role"] not in allowed_roles:
        return JSONResponse(status_code=403, content={"detail": "Your account is not permitted to perform this action."})

    limited_password_paths = {
        "/api/auth/me",
        "/api/auth/logout",
        "/api/auth/change-password",
    }
    if principal["must_change_password"] and path not in limited_password_paths:
        return JSONResponse(status_code=403, content={"detail": "Change your temporary password before continuing."})

    request.state.current_user = principal
    actor_token = REQUEST_ACTOR.set(principal)
    try:
        response = await call_next(request)
    except Exception:
        if method in {"POST", "PUT", "PATCH", "DELETE"} and path.startswith("/api/"):
            record_request_audit(request, 500)
        raise
    finally:
        REQUEST_ACTOR.reset(actor_token)

    if method in {"POST", "PUT", "PATCH", "DELETE"} and path.startswith("/api/") and not path.startswith(("/api/auth/", "/api/admin/")):
        record_request_audit(request, response.status_code)
    return response


# =========================================================
# 7. HOME AND HEALTH APIs
# =========================================================

@app.get("/")
def home():
    return {
        "message": "Welcome to EV FastFleet API",
        "status": "running",
    }


@app.get("/api/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
            "application": "EV FastFleet",
        }

    except Exception:
        raise HTTPException(
            503,
            "Database connection unavailable",
        )


@app.post("/api/auth/login")
def auth_login(data: LoginRequest, request: Request):
    secret = auth_secret()
    token_ttl = auth_token_ttl_seconds()
    email = normalize_email(data.email)
    fingerprint = hmac.new(
        secret.encode("utf-8"),
        f"{request_ip(request)}|{email}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        throttle = db.query(AuthLoginThrottle).filter(
            AuthLoginThrottle.fingerprint == fingerprint
        ).first()
        if throttle and throttle.blocked_until and utc_datetime(throttle.blocked_until) > now:
            write_audit(
                db, "auth.login_throttled",
                target_type="authentication",
                details={"fingerprint": fingerprint[:16]},
            )
            db.commit()
            raise HTTPException(429, "Too many sign-in attempts. Wait before trying again.")

        user = db.query(AuthUser).filter(AuthUser.email == email).first()
        password_matches = verify_password(
            data.password,
            user.password_hash if user else DUMMY_PASSWORD_HASH,
        )
        if user is None or not user.is_active or not password_matches:
            if throttle is None:
                throttle = AuthLoginThrottle(
                    fingerprint=fingerprint,
                    failures=0,
                    window_started_at=now,
                )
                db.add(throttle)
            if utc_datetime(throttle.window_started_at) < now - timedelta(minutes=15):
                throttle.failures = 0
                throttle.window_started_at = now
            throttle.failures = int(throttle.failures or 0) + 1
            if throttle.failures >= 5:
                throttle.blocked_until = now + timedelta(minutes=15)
            write_audit(
                db, "auth.login_failed",
                target_type="authentication",
                details={"fingerprint": fingerprint[:16]},
            )
            db.commit()
            raise HTTPException(401, "Email or password is incorrect.")

        if throttle is not None:
            db.delete(throttle)
        user.last_login_at = now
        user.updated_at = now
        result = create_user_session(db, user, request)
        write_audit(
            db, "auth.login_succeeded", actor={"id": user.id, "email": user.email},
            target_type="user", target_id=user.id,
        )
        db.commit()
        return result
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/api/auth/me")
def auth_me(request: Request):
    principal = request.state.current_user
    return {
        "id": principal["id"],
        "email": principal["email"],
        "full_name": principal["full_name"],
        "role": principal["role"],
        "must_change_password": principal["must_change_password"],
    }


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    principal = request.state.current_user
    db = SessionLocal()
    try:
        session = db.query(AuthSession).filter(
            AuthSession.jti == principal["jti"],
            AuthSession.user_id == principal["id"],
        ).first()
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
        write_audit(
            db, "auth.logout", actor=principal,
            target_type="user", target_id=principal["id"],
        )
        db.commit()
        return {"message": "Signed out."}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/auth/change-password")
def auth_change_password(data: PasswordChangeRequest, request: Request):
    principal = request.state.current_user
    db = SessionLocal()
    try:
        user = db.query(AuthUser).filter(AuthUser.id == principal["id"]).with_for_update().first()
        if user is None or not verify_password(data.current_password, user.password_hash):
            raise HTTPException(400, "Current password is incorrect.")
        user.password_hash = hash_password(data.new_password)
        user.must_change_password = False
        user.updated_at = datetime.now(timezone.utc)
        for session in db.query(AuthSession).filter(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        ).all():
            session.revoked_at = datetime.now(timezone.utc)
        result = create_user_session(db, user, request)
        write_audit(
            db, "auth.password_changed", actor=principal,
            target_type="user", target_id=user.id,
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/auth/password-reset/complete")
def auth_password_reset_complete(data: PasswordResetComplete, request: Request):
    token_hash = hashlib.sha256(data.token.encode("utf-8")).hexdigest()
    db = SessionLocal()
    try:
        reset = db.query(AuthPasswordReset).filter(
            AuthPasswordReset.token_hash == token_hash,
            AuthPasswordReset.used_at.is_(None),
        ).with_for_update().first()
        now = datetime.now(timezone.utc)
        if reset is None or utc_datetime(reset.expires_at) <= now:
            raise HTTPException(400, "Password reset token is invalid or expired.")
        user = db.query(AuthUser).filter(AuthUser.id == reset.user_id).with_for_update().first()
        if user is None or not user.is_active:
            raise HTTPException(400, "Password reset token is invalid or expired.")
        user.password_hash = hash_password(data.new_password)
        user.must_change_password = False
        user.updated_at = now
        reset.used_at = now
        for session in db.query(AuthSession).filter(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        ).all():
            session.revoked_at = now
        write_audit(
            db, "auth.password_reset_completed",
            actor={"id": user.id, "email": user.email},
            target_type="user", target_id=user.id,
        )
        db.commit()
        return {"message": "Password updated. Sign in with the new password."}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/api/admin/overview")
def admin_overview():
    db = SessionLocal()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        config = get_simulator_config(db)
        users = db.query(AuthUser).all()
        return {
            "database": {"connected": True},
            "users": {
                "total": len(users),
                "active": sum(1 for user in users if user.is_active),
                "admins": sum(1 for user in users if user.is_active and user.role == "Admin"),
                "managers": sum(1 for user in users if user.is_active and user.role == "Manager"),
                "operators": sum(1 for user in users if user.is_active and user.role == "Operator"),
            },
            "fleet": {
                "vehicles": db.query(Vehicle).count(),
                "drivers": db.query(Driver).count(),
                "maintenance_records": db.query(Maintenance).count(),
                "charging_stations": db.query(ChargingStation).count(),
            },
            "simulator": {
                "enabled": bool(config.enabled),
                "simulation_allowed": production_simulation_allowed(),
                "interval_seconds": int(config.interval_seconds),
                "run_count": int(config.run_count or 0),
                "last_run_at": config.last_run_at,
            },
            "data_notice": "Fleet telemetry and predictive outputs are synthetic demonstration data.",
        }
    except Exception:
        raise HTTPException(503, "System overview is unavailable.")
    finally:
        db.close()


@app.get("/api/admin/roles")
def admin_roles():
    return {
        "roles": [
            {"name": role, "permissions": permissions}
            for role, permissions in ROLE_PERMISSIONS.items()
        ],
        "enforcement": "Roles are checked by the backend against the active account on every API request.",
    }


@app.get("/api/admin/audit-logs")
def admin_audit_logs(limit: int = Query(default=100, ge=1, le=200)):
    db = SessionLocal()
    try:
        entries = db.query(AuditLog).order_by(
            AuditLog.created_at.desc(), AuditLog.id.desc()
        ).limit(limit).all()
        return {
            "items": [
                {
                    "id": item.id,
                    "actor_user_id": item.actor_user_id,
                    "actor_email": item.actor_email,
                    "action": item.action,
                    "target_type": item.target_type,
                    "target_id": item.target_id,
                    "details": json.loads(item.details or "{}"),
                    "created_at": item.created_at,
                }
                for item in entries
            ],
            "limit": limit,
            "retention": "Audit entries are append-only through the application API.",
        }
    finally:
        db.close()


@app.get("/api/admin/system")
def admin_system_status():
    database_connected = False
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database_connected = True
    except Exception:
        pass
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        provider_configured = bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"))
        return {
            "application": "EV FastFleet",
            "database_connected": database_connected,
            "authentication_secret_configured": len(os.getenv("AUTH_SECRET_KEY", "").strip().encode("utf-8")) >= 32,
            "token_ttl_minutes": int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "60")) if os.getenv("AUTH_TOKEN_TTL_MINUTES", "60").isdigit() else None,
            "cors_allowed_origins": _configured_origins,
            "assistant_mode": "configured_llm_with_data_context" if provider_configured else "database_grounded_local",
            "assistant_provider_configured": provider_configured,
            "simulator": {
                "enabled": bool(config.enabled),
                "interval_seconds": int(config.interval_seconds),
                "run_count": int(config.run_count or 0),
                "last_run_at": config.last_run_at,
            },
            "secrets": "Secret values are never returned by this endpoint.",
        }
    finally:
        db.close()


@app.get("/api/admin/users")
def admin_list_users():
    db = SessionLocal()
    try:
        users = db.query(AuthUser).order_by(AuthUser.created_at, AuthUser.id).all()
        return {"items": [safe_user(user) for user in users]}
    finally:
        db.close()


@app.post("/api/admin/users", status_code=201)
def admin_create_user(data: AdminUserCreate):
    email = normalize_email(data.email)
    db = SessionLocal()
    try:
        if db.query(AuthUser.id).filter(AuthUser.email == email).first():
            raise HTTPException(409, "An account with this email already exists.")
        user = AuthUser(
            email=email,
            full_name=data.full_name.strip(),
            password_hash=hash_password(data.password),
            role=data.role,
            is_active=True,
            must_change_password=True,
        )
        db.add(user)
        db.flush()
        write_audit(
            db, "admin.user_created", target_type="user", target_id=user.id,
            details={"email": email, "role": user.role},
        )
        db.commit()
        db.refresh(user)
        return {"user": safe_user(user), "message": "Account created. The user must change the initial password after sign-in."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.put("/api/admin/users/{user_id}")
def admin_update_user(user_id: int, data: AdminUserUpdate, request: Request):
    principal = request.state.current_user
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(422, "Provide at least one account field to update.")
    if "full_name" in updates and updates["full_name"] is not None:
        updates["full_name"] = updates["full_name"].strip()
        if len(updates["full_name"]) < 2:
            raise HTTPException(422, "Full name must contain at least two characters.")

    db = SessionLocal()
    try:
        user = db.query(AuthUser).filter(AuthUser.id == user_id).with_for_update().first()
        if user is None:
            raise HTTPException(404, "Account not found.")
        if user.id == principal["id"] and (
            updates.get("is_active") is False or updates.get("role", user.role) != "Admin"
        ):
            raise HTTPException(409, "You cannot deactivate or demote your own administrator account.")
        next_role = updates.get("role", user.role)
        next_active = updates.get("is_active", user.is_active)
        if user.is_active and user.role == "Admin" and (next_role != "Admin" or not next_active):
            active_admins = db.query(AuthUser).filter(
                AuthUser.role == "Admin",
                AuthUser.is_active.is_(True),
            ).with_for_update().all()
            if len(active_admins) <= 1:
                raise HTTPException(409, "At least one active administrator must remain.")
        for field, value in updates.items():
            setattr(user, field, value)
        user.updated_at = datetime.now(timezone.utc)
        if "role" in updates or updates.get("is_active") is False:
            for session in db.query(AuthSession).filter(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
            ).all():
                session.revoked_at = datetime.now(timezone.utc)
        write_audit(
            db, "admin.user_updated", target_type="user", target_id=user.id,
            details={"changed_fields": sorted(updates.keys()), "role": user.role, "is_active": bool(user.is_active)},
        )
        db.commit()
        db.refresh(user)
        return {"user": safe_user(user), "message": "Account updated."}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/admin/users/{user_id}/password-reset", status_code=201)
def admin_create_password_reset(user_id: int):
    db = SessionLocal()
    try:
        user = db.query(AuthUser).filter(AuthUser.id == user_id).first()
        if user is None or not user.is_active:
            raise HTTPException(404, "Active account not found.")
        now = datetime.now(timezone.utc)
        for old_reset in db.query(AuthPasswordReset).filter(
            AuthPasswordReset.user_id == user.id,
            AuthPasswordReset.used_at.is_(None),
        ).all():
            old_reset.used_at = now
        raw_token = secrets.token_urlsafe(32)
        reset = AuthPasswordReset(
            user_id=user.id,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            expires_at=now + timedelta(minutes=15),
        )
        db.add(reset)
        write_audit(
            db, "admin.password_reset_issued", target_type="user", target_id=user.id,
            details={"expires_in_minutes": 15},
        )
        db.commit()
        return {
            "user_id": user.id,
            "reset_token": raw_token,
            "expires_at": reset.expires_at,
            "message": "Copy this one-time token and deliver it to the user through a trusted private channel. It is shown only once; no email delivery is configured.",
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.put("/api/admin/simulator")
def admin_update_simulator(data: AdminSimulatorUpdate):
    if data.enabled is True:
        ensure_simulation_allowed()
    if data.enabled is None and data.interval_seconds is None:
        raise HTTPException(422, "Provide simulator enabled or interval_seconds.")
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        if data.interval_seconds is not None:
            config.interval_seconds = data.interval_seconds
        if data.enabled is True and db.query(Vehicle).count() == 0:
            raise HTTPException(409, "Register at least one vehicle before starting simulation.")
        if data.enabled is not None:
            config.enabled = data.enabled
        config.updated_at = datetime.now(timezone.utc)
        write_audit(
            db,
            "admin.simulator_updated",
            target_type="simulator",
            target_id=1,
            details={
                "enabled": bool(config.enabled),
                "interval_seconds": int(config.interval_seconds),
            },
        )
        db.commit()
        app.state.simulator_wakeup.set()
        return {
            "enabled": bool(config.enabled),
            "interval_seconds": int(config.interval_seconds),
            "message": "Simulator settings saved. Telemetry remains synthetic demonstration data.",
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# Simulation controls persist in PostgreSQL; the background worker is started once per app
# and a PostgreSQL advisory lock elects one generator when multiple API workers run.
@app.get("/api/simulation/status")
def simulation_status():
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
        fresh_count = 0
        latest_recorded_at = None
        stale_after = _stale_after_seconds(db)
        now = datetime.now(timezone.utc)
        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)
            if reading is None:
                continue
            if latest_recorded_at is None or reading.recorded_at > latest_recorded_at:
                latest_recorded_at = reading.recorded_at
            age = _telemetry_age_seconds(reading.recorded_at, now)
            if age is not None and age <= stale_after:
                fresh_count += 1

        task = getattr(app.state, "simulator_task", None)
        return {
            "enabled": bool(config.enabled),
            "simulation_allowed": production_simulation_allowed(),
            "interval_seconds": int(config.interval_seconds),
            "background_task_running": bool(task and not task.done()),
            "active_generator_instance": bool(getattr(app.state, "simulator_leader", False)),
            "run_count": int(config.run_count or 0),
            "last_run_at": config.last_run_at,
            "last_reading_at": latest_recorded_at,
            "last_error": config.last_error,
            "registered_vehicles": len(vehicles),
            "vehicles_with_fresh_telemetry": fresh_count,
            "stale_after_seconds": stale_after,
            "source": "Simulated",
            "notice": "Generated readings are synthetic demonstration data, not physical vehicle telemetry.",
        }
    finally:
        db.close()


@app.put("/api/simulation/config")
def update_simulation_config(data: SimulationConfigUpdate):
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        config.interval_seconds = data.interval_seconds
        config.updated_at = datetime.now(timezone.utc)
        db.commit()
        app.state.simulator_wakeup.set()
        return {
            "message": "Simulation interval saved.",
            "interval_seconds": config.interval_seconds,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/simulation/start")
def start_simulation():
    ensure_simulation_allowed()
    db = SessionLocal()
    try:
        if db.query(Vehicle).count() == 0:
            raise HTTPException(409, "Register at least one vehicle before starting simulation.")
        config = get_simulator_config(db)
        config.enabled = True
        config.last_error = None
        config.updated_at = datetime.now(timezone.utc)
        db.commit()
        app.state.simulator_wakeup.set()
        return {
            "message": "Synthetic telemetry simulation started.",
            "enabled": True,
            "interval_seconds": config.interval_seconds,
            "source": "Simulated",
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/simulation/stop")
def stop_simulation():
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        config.enabled = False
        config.updated_at = datetime.now(timezone.utc)
        db.commit()
        app.state.simulator_wakeup.set()
        return {"message": "Synthetic telemetry simulation stopped.", "enabled": False}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

# =========================================================
# 8. VEHICLE MANAGEMENT APIs
# =========================================================

@app.get("/api/vehicles")
def get_vehicles():
    db = SessionLocal()

    try:
        vehicles = (
            db.query(Vehicle)
            .options(joinedload(Vehicle.assigned_driver))
            .order_by(Vehicle.id)
            .all()
        )

        return [
            {
                "id": v.id,
                "vehicle_number": v.vehicle_number,
                "model": v.model,
                "vehicle_type": v.vehicle_type,
                "status": v.status,
                "driver": (
                    v.assigned_driver.name
                    if v.assigned_driver else None
                ),
            }
            for v in vehicles
        ]

    finally:
        db.close()


@app.post("/api/vehicles", status_code=201)
def create_vehicle(data: VehicleCreate):
    db = SessionLocal()

    try:
        existing = db.query(Vehicle).filter(
            Vehicle.vehicle_number == data.vehicle_number
        ).first()

        if existing:
            raise HTTPException(
                409,
                "Vehicle registration number already exists",
            )

        validate_driver_assignment(db, data.driver_id)

        vehicle = Vehicle(**data.model_dump())
        db.add(vehicle)
        db.flush()

        update_driver_assignment_status(db, vehicle.driver_id)
        db.commit()
        db.refresh(vehicle)

        return {
            "message": "Vehicle registered successfully",
            "vehicle_id": vehicle.id,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.put("/api/vehicles/{vehicle_id}")
def update_vehicle(vehicle_id: int, data: VehicleUpdate):
    db = SessionLocal()

    try:
        vehicle = get_vehicle_or_404(db, vehicle_id)
        updates = data.model_dump(exclude_unset=True)

        if "vehicle_number" in updates and updates["vehicle_number"] is None:
            raise HTTPException(422, "Vehicle number cannot be empty")

        if "model" in updates and updates["model"] is None:
            raise HTTPException(422, "Model cannot be empty")

        if "vehicle_number" in updates:
            existing = db.query(Vehicle).filter(
                Vehicle.vehicle_number == updates["vehicle_number"],
                Vehicle.id != vehicle_id,
            ).first()

            if existing:
                raise HTTPException(
                    409,
                    "Vehicle registration number already exists",
                )

        for key, value in updates.items():
            setattr(vehicle, key, value)

        db.commit()

        return {"message": "Vehicle updated successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.put("/api/vehicles/{vehicle_id}/assign")
def assign_driver(vehicle_id: int, data: AssignmentRequest):
    db = SessionLocal()

    try:
        vehicle = get_vehicle_or_404(db, vehicle_id)
        old_driver_id = vehicle.driver_id

        validate_driver_assignment(
            db,
            data.driver_id,
            vehicle_id,
        )

        vehicle.driver_id = data.driver_id
        db.flush()

        update_driver_assignment_status(db, old_driver_id)
        update_driver_assignment_status(db, data.driver_id)

        db.commit()

        return {
            "message": (
                "Driver unassigned successfully"
                if data.driver_id is None
                else "Driver assigned successfully"
            ),
            "vehicle_id": vehicle.id,
            "driver_id": vehicle.driver_id,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.delete("/api/vehicles/{vehicle_id}")
def delete_vehicle(vehicle_id: int):
    db = SessionLocal()

    try:
        vehicle = get_vehicle_or_404(db, vehicle_id)

        if vehicle.maintenance_records:
            raise HTTPException(
                409,
                "Cannot delete vehicle with maintenance records",
            )

        old_driver_id = vehicle.driver_id
        db.delete(vehicle)
        db.flush()

        update_driver_assignment_status(db, old_driver_id)
        db.commit()

        return {"message": "Vehicle deleted successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# =========================================================
# 9. DRIVER MANAGEMENT APIs
# =========================================================

@app.get("/api/drivers")
def get_drivers():
    db = SessionLocal()

    try:
        drivers = db.query(Driver).order_by(Driver.id).all()

        return [
            {
                "id": d.id,
                "name": d.name,
                "phone": d.phone if not current_actor() or current_actor()["role"] in {"Admin", "Manager"} else None,
                "status": d.status,
            }
            for d in drivers
        ]

    finally:
        db.close()


@app.post("/api/drivers", status_code=201)
def create_driver(data: DriverCreate):
    db = SessionLocal()

    try:
        driver = Driver(**data.model_dump())
        db.add(driver)
        db.commit()
        db.refresh(driver)

        return {
            "message": "Driver registered successfully",
            "driver_id": driver.id,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.put("/api/drivers/{driver_id}")
def update_driver(driver_id: int, data: DriverUpdate):
    db = SessionLocal()

    try:
        driver = get_driver_or_404(db, driver_id)
        updates = data.model_dump(exclude_unset=True)

        if "name" in updates and updates["name"] is None:
            raise HTTPException(422, "Driver name cannot be empty")

        for key, value in updates.items():
            setattr(driver, key, value)

        db.commit()

        return {"message": "Driver details updated successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.delete("/api/drivers/{driver_id}")
def delete_driver(driver_id: int):
    db = SessionLocal()

    try:
        driver = get_driver_or_404(db, driver_id)

        assigned = db.query(Vehicle).filter(
            Vehicle.driver_id == driver_id
        ).first()

        if assigned:
            raise HTTPException(
                409,
                "Unassign this driver before deleting the record",
            )

        db.delete(driver)
        db.commit()

        return {"message": "Driver deleted successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# =========================================================
# 10. MAINTENANCE MANAGEMENT APIs
# =========================================================

@app.get("/api/maintenance")
def get_maintenance():
    db = SessionLocal()

    try:
        records = (
            db.query(Maintenance)
            .order_by(Maintenance.id.desc())
            .all()
        )

        return [
            {
                "id": r.id,
                "vehicle_id": r.vehicle_id,
                "maintenance_type": r.maintenance_type,
                "description": r.description,
                "status": r.status,
                "cost": r.cost,
                "assigned_to": r.assigned_to,
                "service_notes": r.service_notes,
                "scheduled_for": r.scheduled_for,
                "completed_at": r.completed_at,
            }
            for r in records
        ]

    finally:
        db.close()


@app.post("/api/maintenance", status_code=201)
def create_maintenance(data: MaintenanceCreate):
    db = SessionLocal()

    try:
        get_vehicle_or_404(db, data.vehicle_id)

        record = Maintenance(**data.model_dump())
        db.add(record)
        db.commit()
        db.refresh(record)

        return {
            "message": "Maintenance record created successfully",
            "maintenance_id": record.id,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.put("/api/maintenance/{maintenance_id}")
def update_maintenance(maintenance_id: int, data: MaintenanceUpdate):
    db = SessionLocal()

    try:
        record = get_maintenance_or_404(db, maintenance_id)
        updates = data.model_dump(exclude_unset=True)

        for key, value in updates.items():
            if value is None and key != "description":
                raise HTTPException(
                    422,
                    f"{key} cannot be empty",
                )

            setattr(record, key, value)

        db.commit()

        return {"message": "Maintenance record updated successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.delete("/api/maintenance/{maintenance_id}")
def delete_maintenance(maintenance_id: int):
    db = SessionLocal()

    try:
        record = get_maintenance_or_404(db, maintenance_id)

        db.delete(record)
        db.commit()

        return {"message": "Maintenance record deleted successfully"}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.post("/api/actions/maintenance", status_code=201)
def schedule_maintenance_action(data: MaintenanceActionCreate):
    require_manager_confirmation(data.manager_confirmed)
    db = SessionLocal()
    try:
        vehicle = get_vehicle_or_404(db, data.vehicle_id)
        scheduled_for = data.scheduled_for
        if scheduled_for is not None:
            if scheduled_for.tzinfo is None:
                scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)
            if scheduled_for < datetime.now(timezone.utc):
                raise HTTPException(422, "Scheduled time must not be in the past.")
        record = Maintenance(
            vehicle_id=vehicle.id,
            maintenance_type=data.maintenance_type.strip(),
            description=data.description.strip() if data.description else None,
            status="Scheduled",
            cost=data.cost,
            scheduled_for=scheduled_for,
        )
        db.add(record)
        db.flush()
        record_fleet_operation(
            db,
            "maintenance.scheduled",
            "maintenance",
            record.id,
            f"Scheduled {record.maintenance_type} for {vehicle.vehicle_number}.",
            vehicle_id=vehicle.id,
            performed_by=data.performed_by,
            details={"scheduled_for": scheduled_for, "cost": data.cost},
        )
        db.commit()
        db.refresh(record)
        return {"message": "Maintenance scheduled.", "maintenance_id": record.id}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/maintenance/{maintenance_id}/assign")
def assign_maintenance(maintenance_id: int, data: MaintenanceAssignRequest):
    require_manager_confirmation(data.manager_confirmed)
    db = SessionLocal()
    try:
        record = get_maintenance_or_404(db, maintenance_id)
        ensure_operator_assignment(record)
        if record.status == "Completed":
            raise HTTPException(409, "Completed maintenance cannot be reassigned.")
        record.assigned_to = data.assigned_to.strip()
        record_fleet_operation(
            db,
            "maintenance.assigned",
            "maintenance",
            record.id,
            f"Assigned {record.maintenance_type} to {record.assigned_to}.",
            vehicle_id=record.vehicle_id,
            performed_by=data.performed_by,
            details={"assigned_to": record.assigned_to},
        )
        db.commit()
        return {"message": "Maintenance task assigned.", "maintenance_id": record.id, "assigned_to": record.assigned_to}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/maintenance/{maintenance_id}/notes")
def add_maintenance_note(maintenance_id: int, data: MaintenanceNoteRequest):
    require_manager_confirmation(data.manager_confirmed, allow_assigned_operator=True)
    db = SessionLocal()
    try:
        record = get_maintenance_or_404(db, maintenance_id)
        ensure_operator_assignment(record)
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {actor_name(data.performed_by)}: {data.note.strip()}"
        record.service_notes = "\n".join(
            part for part in (record.service_notes, entry) if part
        )
        record_fleet_operation(
            db,
            "maintenance.note_added",
            "maintenance",
            record.id,
            f"Recorded a service note for {record.maintenance_type}.",
            vehicle_id=record.vehicle_id,
            performed_by=data.performed_by,
            details={"note": data.note.strip()},
        )
        db.commit()
        return {"message": "Service note recorded.", "maintenance_id": record.id}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/maintenance/{maintenance_id}/complete")
def complete_maintenance(maintenance_id: int, data: MaintenanceCompleteRequest):
    require_manager_confirmation(data.manager_confirmed, allow_assigned_operator=True)
    db = SessionLocal()
    try:
        record = get_maintenance_or_404(db, maintenance_id)
        ensure_operator_assignment(record)
        if record.status == "Completed":
            raise HTTPException(409, "This maintenance task is already completed.")
        record.status = "Completed"
        record.completed_at = datetime.now(timezone.utc)
        if data.note:
            entry = f"[{record.completed_at.isoformat()}] {actor_name(data.performed_by)}: {data.note.strip()}"
            record.service_notes = "\n".join(
                part for part in (record.service_notes, entry) if part
            )
        record_fleet_operation(
            db,
            "maintenance.completed",
            "maintenance",
            record.id,
            f"Completed {record.maintenance_type}.",
            vehicle_id=record.vehicle_id,
            performed_by=data.performed_by,
            details={"note": data.note.strip() if data.note else None},
        )
        db.commit()
        return {"message": "Maintenance marked completed.", "maintenance_id": record.id}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.post("/api/vehicles/{vehicle_id}/status")
def update_vehicle_status(vehicle_id: int, data: VehicleStatusActionRequest):
    require_manager_confirmation(data.manager_confirmed)
    allowed_statuses = {"Active", "Charging", "Idle", "Maintenance"}
    normalized_status = data.status.strip().title()
    if normalized_status not in allowed_statuses:
        raise HTTPException(422, "Status must be Active, Charging, Idle, or Maintenance.")
    db = SessionLocal()
    try:
        vehicle = get_vehicle_or_404(db, vehicle_id)
        previous_status = vehicle.status
        vehicle.status = normalized_status
        record_fleet_operation(
            db,
            "vehicle.status_changed",
            "vehicle",
            vehicle.id,
            f"Changed {vehicle.vehicle_number} from {previous_status} to {normalized_status}.",
            vehicle_id=vehicle.id,
            performed_by=data.performed_by,
            details={"previous_status": previous_status, "status": normalized_status},
        )
        db.commit()
        return {"message": "Vehicle status updated.", "vehicle_id": vehicle.id, "status": vehicle.status}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/api/alerts")
def list_fleet_alerts(
    include_acknowledged: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
):
    db = SessionLocal()
    try:
        query = db.query(FleetAlert)
        if not include_acknowledged:
            query = query.filter(FleetAlert.acknowledged_at.is_(None))
        records = query.order_by(FleetAlert.created_at.desc()).limit(limit).all()
        alerts = []
        for record in records:
            vehicle = db.query(Vehicle).filter(Vehicle.id == record.vehicle_id).first()
            reading = db.query(BatteryTelemetry).filter(BatteryTelemetry.id == record.reading_id).first()
            alerts.append({
                "id": record.id,
                "vehicle_id": record.vehicle_id,
                "vehicle_number": vehicle.vehicle_number if vehicle else None,
                "alert_type": record.alert_type,
                "severity": record.severity,
                "message": record.message,
                "reading_id": record.reading_id,
                "recorded_at": reading.recorded_at if reading else None,
                "acknowledged": record.acknowledged_at is not None,
                "acknowledged_at": record.acknowledged_at,
                "acknowledged_by": record.acknowledged_by,
                "created_at": record.created_at,
            })
        return {
            "total_alerts": len(alerts),
            "unacknowledged_count": sum(1 for alert in alerts if not alert["acknowledged"]),
            "alerts": alerts,
            "notice": "Alerts are based on persisted simulated or manually recorded telemetry; anomaly scores are not failure probabilities.",
        }
    finally:
        db.close()


@app.post("/api/alerts/{alert_id}/acknowledge")
def acknowledge_fleet_alert(alert_id: int, data: AlertAcknowledgeRequest):
    require_manager_confirmation(data.manager_confirmed)
    db = SessionLocal()
    try:
        alert = db.query(FleetAlert).filter(FleetAlert.id == alert_id).first()
        if alert is None:
            raise HTTPException(404, "Alert not found.")
        if alert.acknowledged_at is not None:
            raise HTTPException(409, "This alert has already been acknowledged.")
        alert.acknowledged_at = datetime.now(timezone.utc)
        alert.acknowledged_by = actor_name(data.performed_by)
        vehicle = get_vehicle_or_404(db, alert.vehicle_id)
        record_fleet_operation(
            db,
            "alert.acknowledged",
            "alert",
            alert.id,
            f"Acknowledged {alert.alert_type} for {vehicle.vehicle_number}.",
            vehicle_id=vehicle.id,
            performed_by=data.performed_by,
            details={"severity": alert.severity, "message": alert.message},
        )
        db.commit()
        return {"message": "Alert acknowledged.", "alert_id": alert.id}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/api/operations")
def list_fleet_operations(limit: int = Query(default=100, ge=1, le=500)):
    db = SessionLocal()
    try:
        records = (
            db.query(FleetOperation)
            .order_by(FleetOperation.created_at.desc(), FleetOperation.id.desc())
            .limit(limit)
            .all()
        )
        operations = []
        for record in records:
            details = None
            if record.details:
                try:
                    details = json.loads(record.details)
                except (TypeError, json.JSONDecodeError):
                    details = {"text": record.details}
            operations.append({
                "id": record.id,
                "action_type": record.action_type,
                "entity_type": record.entity_type,
                "entity_id": record.entity_id,
                "vehicle_id": record.vehicle_id,
                "performed_by": record.performed_by,
                "summary": record.summary,
                "details": details,
                "created_at": record.created_at,
            })
        return {"total_operations": len(operations), "operations": operations}
    finally:
        db.close()

# =========================================================
# 11. FLEET ANALYTICS API
# =========================================================

@app.get("/api/analytics/summary")
def fleet_summary():
    db = SessionLocal()

    try:
        total_cost = sum(
            row[0] or 0
            for row in db.query(Maintenance.cost).all()
        )

        return {
            "total_vehicles": db.query(Vehicle).count(),
            "total_drivers": db.query(Driver).count(),
            "total_maintenance_records": db.query(Maintenance).count(),
            "active_vehicles": db.query(Vehicle).filter(
                Vehicle.status == "Active"
            ).count(),
            "charging_vehicles": db.query(Vehicle).filter(
                Vehicle.status == "Charging"
            ).count(),
            "maintenance_vehicles": db.query(Vehicle).filter(
                Vehicle.status == "Maintenance"
            ).count(),
            "total_maintenance_cost": round(total_cost, 2),
        }

    finally:
        db.close()


# =========================================================
# 12. BATTERY INTELLIGENCE APIs
# =========================================================

@app.get("/api/battery/overview")
def battery_overview():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        results = []

        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)

            if reading is None:
                results.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "data_available": False,
                    "message": "No battery telemetry recorded yet.",
                })
                continue

            results.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                "model": vehicle.model,
                "data_available": True,
                **battery_reading_response(reading, db),
            })

        return {
            "total_vehicles": len(vehicles),
            "vehicles_with_battery_data": sum(
                1 for item in results if item["data_available"]
            ),
            "vehicles": results,
            "data_notice": "Simulated readings are demonstrations, not live vehicle measurements.",
        }

    finally:
        db.close()


@app.get("/api/battery/telemetry")
def get_battery_telemetry(
    vehicle_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
):
    db = SessionLocal()

    try:
        query = db.query(BatteryTelemetry)

        if vehicle_id is not None:
            get_vehicle_or_404(db, vehicle_id)
            query = query.filter(
                BatteryTelemetry.vehicle_id == vehicle_id
            )

        readings = (
            query.order_by(BatteryTelemetry.recorded_at.desc())
            .limit(limit)
            .all()
        )

        return [
            battery_reading_response(reading, db)
            for reading in readings
        ]

    finally:
        db.close()


@app.post("/api/battery/telemetry", status_code=201)
def record_battery_telemetry(data: BatteryReadingCreate):
    db = SessionLocal()

    try:
        get_vehicle_or_404(db, data.vehicle_id)

        reading = BatteryTelemetry(**data.model_dump())

        db.add(reading)
        db.flush()
        vehicle = get_vehicle_or_404(db, reading.vehicle_id)
        persist_battery_alerts(db, vehicle, reading)
        record_fleet_operation(db, "telemetry.recorded", "telemetry", reading.id, f"Recorded battery telemetry for {vehicle.vehicle_number}.", vehicle_id=vehicle.id, details={"source": reading.source})
        db.commit()
        db.refresh(reading)

        return {
            "message": "Battery telemetry recorded successfully",
            **battery_reading_response(reading, db),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def generate_simulated_telemetry(db):
    ensure_simulation_allowed()
    vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
    if not vehicles:
        raise HTTPException(404, "No registered vehicles are available for simulation.")

    generated = []
    for vehicle in vehicles:
        previous = latest_battery_reading(db, vehicle.id)
        if previous:
            soc = max(5, min(100, previous.soc + random.uniform(-12, 8)))
            soh = max(65, min(100, previous.soh - random.uniform(0, 0.08)))
            temperature = max(18, min(62, previous.temperature + random.uniform(-4, 5)))
        else:
            soc = random.uniform(15, 100)
            soh = random.uniform(85, 99)
            temperature = random.uniform(22, 44)

        voltage = random.uniform(320, 420)
        current = random.uniform(-80, 80)
        range_km = round(soc * random.uniform(2.5, 4.0), 2)
        reading = BatteryTelemetry(
            vehicle_id=vehicle.id,
            soc=round(soc, 2),
            soh=round(soh, 2),
            temperature=round(temperature, 2),
            voltage=round(voltage, 2),
            current=round(current, 2),
            range_km=range_km,
            source="Simulated",
            recorded_at=datetime.now(timezone.utc),
        )
        db.add(reading)
        db.flush()
        persist_battery_alerts(db, vehicle, reading)
        generated.append({
            "vehicle_id": vehicle.id,
            "vehicle_number": vehicle.vehicle_number,
            **battery_reading_response(reading, db),
        })

    record_fleet_operation(
        db,
        action_type="simulator.telemetry_generated",
        entity_type="telemetry_batch",
        entity_id=None,
        summary=f"Simulator generated readings for {len(generated)} registered vehicles.",
        details={"readings_generated": len(generated), "source": "Simulated"},
    )
    return {
        "message": "Simulated battery telemetry generated successfully",
        "readings_generated": len(generated),
        "source": "Simulated",
        "notice": "These are synthetic demonstration readings, not physical EV measurements.",
        "readings": generated,
    }


def _record_simulator_run():
    db = SessionLocal()
    try:
        result = generate_simulated_telemetry(db)
        config = get_simulator_config(db)
        config.last_run_at = datetime.now(timezone.utc)
        config.last_error = None
        config.run_count = int(config.run_count or 0) + 1
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _read_simulator_settings():
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        db.commit()
        return bool(config.enabled), max(5, min(3600, int(config.interval_seconds)))
    finally:
        db.close()


def _store_simulator_error(error):
    db = SessionLocal()
    try:
        config = get_simulator_config(db)
        config.last_error = f"{type(error).__name__}: simulation cycle failed"
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


async def _wait_for_simulator_signal(app, seconds):
    try:
        await asyncio.wait_for(app.state.simulator_wakeup.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass
    app.state.simulator_wakeup.clear()


async def _simulator_worker(app):
    lock_connection = None
    lock_acquired = False
    app.state.simulator_leader = False
    try:
        while not app.state.simulator_stop.is_set():
            try:
                enabled, interval_seconds = await asyncio.to_thread(_read_simulator_settings)
            except Exception as error:
                _store_simulator_error(error)
                await _wait_for_simulator_signal(app, 10)
                continue

            if enabled and not production_simulation_allowed():
                app.state.simulator_leader = False
                if lock_connection is not None:
                    try:
                        if lock_acquired:
                            lock_connection.execute(
                                text("SELECT pg_advisory_unlock(:lock_id)"),
                                {"lock_id": 874120063},
                            )
                    finally:
                        lock_connection.close()
                        lock_connection = None
                        lock_acquired = False
                await _wait_for_simulator_signal(app, 60)
                continue

            if not enabled:
                app.state.simulator_leader = False
                if lock_connection is not None:
                    try:
                        if lock_acquired:
                            lock_connection.execute(
                                text("SELECT pg_advisory_unlock(:lock_id)"),
                                {"lock_id": 874120063},
                            )
                    finally:
                        lock_connection.close()
                        lock_connection = None
                        lock_acquired = False
                await _wait_for_simulator_signal(app, 5)
                continue

            if engine.dialect.name == "postgresql" and not lock_acquired:
                try:
                    lock_connection = engine.connect()
                    lock_acquired = bool(lock_connection.execute(
                        text("SELECT pg_try_advisory_lock(:lock_id)"),
                        {"lock_id": 874120063},
                    ).scalar())
                    if not lock_acquired:
                        lock_connection.close()
                        lock_connection = None
                        app.state.simulator_leader = False
                        await _wait_for_simulator_signal(app, 5)
                        continue
                except Exception as error:
                    if lock_connection is not None:
                        lock_connection.close()
                        lock_connection = None
                    _store_simulator_error(error)
                    await _wait_for_simulator_signal(app, 10)
                    continue

            app.state.simulator_leader = True
            # Consume the wake-up that may have started this cycle so it does
            # not immediately schedule a duplicate cycle afterward.
            app.state.simulator_wakeup.clear()
            try:
                await asyncio.to_thread(_record_simulator_run)
            except Exception as error:
                _store_simulator_error(error)
            await _wait_for_simulator_signal(app, interval_seconds)
    finally:
        app.state.simulator_leader = False
        if lock_connection is not None:
            try:
                if lock_acquired and engine.dialect.name == "postgresql":
                    lock_connection.execute(
                        text("SELECT pg_advisory_unlock(:lock_id)"),
                        {"lock_id": 874120063},
                    )
            except Exception:
                pass
            finally:
                lock_connection.close()


@app.post("/api/battery/simulate")
def simulate_battery_telemetry():
    db = SessionLocal()
    try:
        result = generate_simulated_telemetry(db)
        config = get_simulator_config(db)
        config.last_run_at = datetime.now(timezone.utc)
        config.last_error = None
        config.run_count = int(config.run_count or 0) + 1
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

@app.get("/api/battery/anomaly-detection")
def battery_anomaly_detection():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        analyses = []

        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)

            if reading is None:
                analyses.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "data_available": False,
                    "message": "No battery telemetry available.",
                })
                continue

            required_values = {
                "soc": reading.soc,
                "soh": reading.soh,
                "temperature": reading.temperature,
                "voltage": reading.voltage,
                "current": reading.current,
                "range_km": reading.range_km,
            }

            missing = [
                key for key, value in required_values.items()
                if value is None
            ]

            if missing:
                analyses.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "data_available": False,
                    "missing_fields": missing,
                    "message": "Some telemetry fields are missing.",
                })
                continue

            prediction = analyze_battery_reading(
                required_values
            )

            analyses.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                "model": vehicle.model,
                "data_available": True,
                "recorded_at": reading.recorded_at,
                "age_seconds": _telemetry_age_seconds(reading.recorded_at),
                "is_stale": (_telemetry_age_seconds(reading.recorded_at) or 0) > _stale_after_seconds(db),
                "source": reading.source,
                "soc": reading.soc,
                "soh": reading.soh,
                "temperature": reading.temperature,
                "voltage": reading.voltage,
                "current": reading.current,
                "range_km": reading.range_km,
                **prediction,
            })

        return {
            "total_vehicles": len(vehicles),
            "vehicles_analyzed": sum(
                1 for item in analyses
                if item["data_available"]
            ),
            "analyses": analyses,
            "model_info": get_battery_anomaly_model_info(),
            "notice": (
                "Experimental anomaly detection using synthetic "
                "baseline data and latest recorded telemetry. "
                "Scores are not battery failure probabilities."
            ),
        }

    finally:
        db.close()

@app.get("/api/battery/alerts")
def get_battery_alerts():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
        alerts = []

        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)

            if reading is None:
                continue

            for alert in battery_alerts(reading):
                stored = db.query(FleetAlert).filter(
                    FleetAlert.reading_id == reading.id,
                    FleetAlert.alert_type == alert["type"],
                ).first()
                alerts.append({
                    "id": stored.id if stored else None,
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "reading_id": reading.id,
                    "recorded_at": reading.recorded_at,
                    "acknowledged": bool(stored and stored.acknowledged_at),
                    "acknowledged_at": stored.acknowledged_at if stored else None,
                    **alert,
                })

        return {
            "total_alerts": len(alerts),
            "alerts": alerts,
            "notice": "Alerts are generated from the latest recorded telemetry.",
        }

    finally:
        db.close()


# =========================================================
# 13. CHARGING OPERATIONS
# =========================================================

class ChargingStation(Base):
    __tablename__ = "charging_stations"

    id = Column(Integer, primary_key=True, index=True)
    station_code = Column(String(30), unique=True, nullable=False)
    location = Column(String(150), nullable=False)
    charger_type = Column(String(50), default="DC Fast Charger")
    power_kw = Column(Float, default=60)
    status = Column(String(30), default="Available")


class ChargingSession(Base):
    __tablename__ = "charging_sessions"

    id = Column(Integer, primary_key=True, index=True)

    vehicle_id = Column(
        Integer,
        ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False,
    )

    station_id = Column(
        Integer,
        ForeignKey("charging_stations.id"),
        nullable=False,
    )

    energy_kwh = Column(Float, default=0)
    charging_rate = Column(Float, default=0)
    cost = Column(Float, default=0)
    status = Column(String(30), default="Charging")

    started_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    completed_at = Column(DateTime(timezone=True), nullable=True)


def charging_session_response(session, db):
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == session.vehicle_id
    ).first()

    station = db.query(ChargingStation).filter(
        ChargingStation.id == session.station_id
    ).first()

    return {
        "id": session.id,
        "vehicle_id": session.vehicle_id,
        "vehicle_number": vehicle.vehicle_number if vehicle else None,
        "vehicle_model": vehicle.model if vehicle else None,
        "station_id": session.station_id,
        "station_code": station.station_code if station else None,
        "station_location": station.location if station else None,
        "energy_kwh": round(session.energy_kwh, 2),
        "charging_rate": round(session.charging_rate, 2),
        "cost": round(session.cost, 2),
        "status": session.status,
        "started_at": session.started_at,
        "completed_at": session.completed_at,
        "source": "Simulated",
    }


# ---------------------------------------------------------
# CHARGING STATIONS
# ---------------------------------------------------------

@app.get("/api/charging/stations")
def get_charging_stations():
    db = SessionLocal()

    try:
        stations = db.query(ChargingStation).order_by(
            ChargingStation.id
        ).all()

        return [
            {
                "id": station.id,
                "station_code": station.station_code,
                "location": station.location,
                "charger_type": station.charger_type,
                "power_kw": station.power_kw,
                "status": station.status,
            }
            for station in stations
        ]

    finally:
        db.close()


# ---------------------------------------------------------
# CHARGING SESSIONS
# ---------------------------------------------------------

@app.post("/api/charging/stations", status_code=201)
def create_charging_station(data: ChargingStationCreate):
    db = SessionLocal()
    try:
        station_code = data.station_code.strip().upper()
        if db.query(ChargingStation.id).filter(ChargingStation.station_code == station_code).first():
            raise HTTPException(409, "A charging station with this code already exists.")
        station = ChargingStation(
            station_code=station_code,
            location=data.location.strip(),
            charger_type=data.charger_type.strip(),
            power_kw=data.power_kw,
            status=data.status.strip(),
        )
        db.add(station)
        db.commit()
        db.refresh(station)
        return {"id": station.id, "station_code": station.station_code, "message": "Charging station created."}
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A charging station with this code already exists.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.put("/api/charging/stations/{station_id}")
def update_charging_station(station_id: int, data: ChargingStationUpdate):
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(422, "Provide at least one station field to update.")
    if any(value is None for value in updates.values()):
        raise HTTPException(422, "Station fields cannot be null.")
    db = SessionLocal()
    try:
        station = db.query(ChargingStation).filter(ChargingStation.id == station_id).first()
        if station is None:
            raise HTTPException(404, "Charging station not found.")
        for field, value in updates.items():
            setattr(station, field, value.strip() if isinstance(value, str) else value)
        db.commit()
        return {"id": station.id, "message": "Charging station updated."}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/api/charging/sessions")
def get_charging_sessions(
    limit: int = Query(default=50, ge=1, le=500),
):
    db = SessionLocal()

    try:
        sessions = (
            db.query(ChargingSession)
            .order_by(ChargingSession.id.desc())
            .limit(limit)
            .all()
        )

        return [
            charging_session_response(session, db)
            for session in sessions
        ]

    finally:
        db.close()


# ---------------------------------------------------------
# CHARGING OPERATIONS OVERVIEW
# ---------------------------------------------------------

@app.get("/api/charging/overview")
def charging_overview():
    db = SessionLocal()

    try:
        stations = db.query(ChargingStation).all()
        sessions = db.query(ChargingSession).all()

        total_energy = sum(
            session.energy_kwh or 0 for session in sessions
        )

        total_cost = sum(
            session.cost or 0 for session in sessions
        )

        active_sessions = sum(
            1 for session in sessions
            if session.status == "Charging"
        )

        completed_sessions = sum(
            1 for session in sessions
            if session.status == "Completed"
        )

        return {
            "total_stations": len(stations),
            "available_stations": sum(
                1 for station in stations
                if station.status == "Available"
            ),
            "occupied_stations": sum(
                1 for station in stations
                if station.status == "Occupied"
            ),
            "total_sessions": len(sessions),
            "active_sessions": active_sessions,
            "completed_sessions": completed_sessions,
            "total_energy_delivered_kwh": round(total_energy, 2),
            "total_charging_cost": round(total_cost, 2),
            "currency": "INR",
            "source": "Simulated demonstration data",
        }

    finally:
        db.close()


# ---------------------------------------------------------
# SIMULATE CHARGING OPERATIONS
# ---------------------------------------------------------

@app.post("/api/charging/simulate")
def simulate_charging_operations():
    ensure_simulation_allowed()
    db = SessionLocal()

    try:
        # Create demonstration stations only when none exist.
        if db.query(ChargingStation).count() == 0:
            stations = [
                ChargingStation(
                    station_code="FF-CH-001",
                    location="Bengaluru Central",
                    charger_type="DC Fast Charger",
                    power_kw=60,
                    status="Available",
                ),
                ChargingStation(
                    station_code="FF-CH-002",
                    location="Whitefield Charging Hub",
                    charger_type="DC Fast Charger",
                    power_kw=120,
                    status="Available",
                ),
                ChargingStation(
                    station_code="FF-CH-003",
                    location="Electronic City Hub",
                    charger_type="AC Charger",
                    power_kw=22,
                    status="Available",
                ),
            ]

            db.add_all(stations)
            db.flush()

        stations = db.query(ChargingStation).order_by(
            ChargingStation.id
        ).all()

        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        if not vehicles:
            raise HTTPException(404, "No vehicles available")

        generated = []

        for index, vehicle in enumerate(vehicles):
            station = stations[index % len(stations)]

            energy = round(random.uniform(8, 45), 2)
            rate = round(random.uniform(8, 18), 2)
            cost = round(energy * rate, 2)

            session_status = random.choice([
                "Charging",
                "Completed",
            ])

            started = datetime.now(timezone.utc)

            completed = (
                datetime.now(timezone.utc)
                if session_status == "Completed"
                else None
            )

            charging_session = ChargingSession(
                vehicle_id=vehicle.id,
                station_id=station.id,
                energy_kwh=energy,
                charging_rate=rate,
                cost=cost,
                status=session_status,
                started_at=started,
                completed_at=completed,
            )

            db.add(charging_session)

            if session_status == "Charging":
                station.status = "Occupied"

            db.flush()

            generated.append(
                charging_session_response(charging_session, db)
            )

        db.commit()

        return {
            "message": "Charging simulation completed successfully",
            "sessions_generated": len(generated),
            "source": "Simulated",
            "notice": "Demonstration charging data, not live charger readings.",
            "sessions": generated,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# =========================================================
# END OF CHARGING OPERATIONS
# =========================================================

# =========================================================
# 14. ADVANCED FLEET ANALYTICS
# =========================================================
# =========================================================
# MACHINE LEARNING - PREDICTIVE MAINTENANCE
# =========================================================

@app.get("/api/maintenance/predictions")
def maintenance_predictions():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).all()
        all_records = db.query(Maintenance).all()

        records_by_vehicle = {}

        for record in all_records:
            records_by_vehicle.setdefault(
                record.vehicle_id, []
            ).append(record)

        predictions = []

        for vehicle in vehicles:
            records = records_by_vehicle.get(vehicle.id, [])

            battery = latest_battery_reading(db, vehicle.id)

            pending_count = sum(
                1 for record in records
                if record.status in ("Pending", "Scheduled", "In Progress")
            )

            features = {
                "battery_soh": battery.soh if battery else None,
                "battery_temp": battery.temperature if battery else None,
                "battery_soc": battery.soc if battery else None,
                "maintenance_count": len(records),
                "pending_count": pending_count,
                "maintenance_cost": sum(
                    record.cost or 0 for record in records
                ),
                "battery_data_available": 1 if battery else 0,
                "vehicle_in_maintenance": (
                    1 if vehicle.status == "Maintenance" else 0
                ),
            }

            result = predict_maintenance_risk(features)

            predictions.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                "vehicle_model": vehicle.model,
                "vehicle_status": vehicle.status,
                **result,
            })

        return {
            "predictions": predictions,
            "model": get_model_info(),
            "disclaimer": (
                "Prototype predictions use a Random Forest trained on "
                "synthetic demonstration scenarios. They are not validated "
                "real-world failure predictions."
            ),
        }

    finally:
        db.close()
@app.get("/api/fleet/priority")
def fleet_priority_queue():
    risk_payload = maintenance_predictions()
    anomaly_payload = battery_anomaly_detection()
    risks_by_id = {
        item["vehicle_id"]: item
        for item in risk_payload.get("predictions", [])
    }
    anomalies_by_id = {
        item["vehicle_id"]: item
        for item in anomaly_payload.get("analyses", [])
    }

    db = SessionLocal()
    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
        records = []
        for vehicle in vehicles:
            maintenance_records = db.query(Maintenance).filter(
                Maintenance.vehicle_id == vehicle.id
            ).all()
            pending_count = sum(
                1 for item in maintenance_records
                if str(item.status or "").lower() in {"pending", "scheduled", "in progress"}
            )
            reading = latest_battery_reading(db, vehicle.id)
            reading_data = None
            if reading is not None:
                reading_data = {
                    "soc": reading.soc,
                    "soh": reading.soh,
                    "temperature": reading.temperature,
                    "voltage": reading.voltage,
                    "current": reading.current,
                    "range_km": reading.range_km,
                    "recorded_at": reading.recorded_at,
                    "source": reading.source,
                }
            anomaly = anomalies_by_id.get(vehicle.id, {})
            if not anomaly.get("data_available"):
                anomaly = {}
            records.append({
                "vehicle": {
                    "id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "status": vehicle.status,
                },
                "reading": reading_data,
                "risk": risks_by_id.get(vehicle.id, {}),
                "anomaly": anomaly,
                "pending_count": pending_count,
            })

        stale_after = _stale_after_seconds(db)
        priorities = rank_fleet(records, stale_after_seconds=stale_after)
        return {
            "total_vehicles": len(priorities),
            "priority_items": priorities,
            "items": priorities,
            "generated_at": datetime.now(timezone.utc),
            "ranking_method": (
                "Transparent urgency tiers followed by a lexicographic sort "
                "on the existing Random Forest estimate, Isolation Forest "
                "anomaly score, unresolved task count, telemetry age, and "
                "vehicle number. No composite priority score is calculated."
            ),
            "limitations": [
                "Maintenance risk is estimated by a Random Forest trained on synthetic demonstration scenarios and is not a validated failure probability.",
                "Isolation Forest scores indicate unusualness relative to synthetic normal scenarios and are not failure probabilities.",
                "Battery and vehicle status signals reflect the latest database records; missing or stale telemetry is shown explicitly.",
                "Prioritisation is a triage aid, not a causal explanation or automatic action.",
            ],
        }
    finally:
        db.close()

def _assistant_find_vehicle(db, message, previous_vehicle_id=None):
    vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
    lowered = str(message or "").lower()
    for vehicle in vehicles:
        if vehicle.vehicle_number.lower() in lowered:
            return vehicle
    import re
    match = re.search(r"\bvehicle\s*(?:id|#)?\s*(\d+)\b", lowered)
    if match:
        requested_id = int(match.group(1))
        return next((item for item in vehicles if item.id == requested_id), None)
    if previous_vehicle_id is not None:
        return next((item for item in vehicles if item.id == previous_vehicle_id), None)
    return None


def _assistant_grounded_answer(db, message, intent, session):
    vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
    context = {"intent": intent, "records_used": {}, "answer": ""}
    sources = ["vehicles"]
    target_vehicle_id = None

    if intent == "vehicle_count":
        counts = {}
        for vehicle in vehicles:
            key = str(vehicle.status or "Unknown")
            counts[key] = counts.get(key, 0) + 1
        context["records_used"] = {"total_vehicles": len(vehicles), "vehicles_by_status": counts}
        context["answer"] = (
            f"The database contains {len(vehicles)} registered vehicle(s). "
            + ("Status counts: " + ", ".join(f"{key}: {value}" for key, value in sorted(counts.items())) + "."
               if counts else "No vehicle status records are available.")
        )
        return context, sources, None

    if intent == "priority":
        priority_data = fleet_priority_queue()
        items = priority_data.get("priority_items", [])
        if not items:
            context["answer"] = "There are no registered vehicles to prioritize."
        else:
            first = items[0]
            target_vehicle_id = first.get("vehicle_id")
            context["records_used"] = {"top_priority": first, "total_vehicles": len(items)}
            reasons = "; ".join(first.get("reasons", [])[:3])
            context["answer"] = (
                f"{first.get('vehicle_number')} is ranked first with {first.get('urgency')} urgency. "
                f"Reasons from current records: {reasons} "
                f"Recommended next step: {first.get('recommended_action')} "
                "This is a triage aid, not a failure prediction or automatic action."
            )
        sources.extend(["maintenance", "battery_telemetry", "Random Forest maintenance model", "Isolation Forest anomaly model"])
        return context, sources, target_vehicle_id

    if intent == "vehicle_risk":
        vehicle = _assistant_find_vehicle(db, message, session.last_vehicle_id if session else None)
        if vehicle is None:
            priority_data = fleet_priority_queue()
            first = next(iter(priority_data.get("priority_items", [])), None)
            vehicle_id = first.get("vehicle_id") if first else None
            vehicle = next((item for item in vehicles if item.id == vehicle_id), None)
        if vehicle is None:
            context["answer"] = "No registered vehicle is available to explain. Register a vehicle and record telemetry to get a data-grounded assessment."
            return context, sources, None
        predictions = maintenance_predictions().get("predictions", [])
        prediction = next((item for item in predictions if item["vehicle_id"] == vehicle.id), None)
        target_vehicle_id = vehicle.id
        sources.extend(["maintenance", "battery_telemetry", "Random Forest maintenance model"])
        if prediction is None:
            context["answer"] = f"No maintenance prediction is available for {vehicle.vehicle_number}."
            return context, sources, target_vehicle_id

        contributions = prediction.get("feature_contributions", [])
        positive = [item for item in contributions if item.get("contribution", 0) > 0][:3]
        negative = [item for item in contributions if item.get("contribution", 0) < 0][:3]
        positive_text = "; ".join(
            f"{item['label']} ({item['display_value']}) contributes +{item['contribution'] * 100:.2f} percentage points"
            for item in positive
        ) or "No positive feature contribution was measured"
        negative_text = "; ".join(
            f"{item['label']} ({item['display_value']}) contributes {item['contribution'] * 100:.2f} percentage points"
            for item in negative
        ) or "No negative feature contribution was measured"
        data_quality = prediction.get("data_quality", {})
        note = ""
        if not prediction.get("telemetry_available"):
            note = (
                " Battery values are missing and were imputed from deterministic medians "
                "of the synthetic training distribution; they are not vehicle measurements."
            )
        context["records_used"] = {
            "vehicle_number": vehicle.vehicle_number,
            "risk_category": prediction.get("risk_category"),
            "risk_score": prediction.get("risk_score"),
            "predicted_probability": prediction.get("predicted_probability"),
            "baseline_probability": prediction.get("baseline_probability"),
            "positive_contributions": positive,
            "negative_contributions": negative,
            "data_quality": data_quality,
        }
        context["answer"] = (
            f"{vehicle.vehicle_number} has a {prediction['risk_category'].lower()} model risk score "
            f"({prediction['risk_score']}%). The model estimate moves from a synthetic reference "
            f"baseline of {prediction['baseline_probability'] * 100:.1f}% to "
            f"{prediction['predicted_probability'] * 100:.1f}%. Positive contributors: {positive_text}. "
            f"Negative contributors: {negative_text}. These are model contributions, not causal effects "
            f"or validated real-world failure probabilities.{note}"
        )
        return context, sources, target_vehicle_id

    if intent == "anomalies":
        anomaly_data = battery_anomaly_detection()
        analyses = anomaly_data.get("analyses", [])
        flagged = [
            item for item in analyses
            if item.get("data_available") and item.get("category") in {"Anomaly", "Warning"}
        ]
        unavailable = [
            item.get("vehicle_number") for item in analyses
            if not item.get("data_available")
        ]
        context["records_used"] = {"flagged": flagged, "telemetry_unavailable": unavailable}
        sources.extend(["battery_telemetry", "Isolation Forest anomaly model"])
        if flagged:
            summaries = []
            for item in flagged:
                summaries.append(
                    f"{item['vehicle_number']}: {item['category']} (severity {item.get('severity', 'Unknown')}, "
                    f"anomaly score {item.get('anomaly_score')}/100, not a probability); "
                    f"SOC {item.get('soc')}%, SOH {item.get('soh')}%, temperature {item.get('temperature')}°C"
                )
                if target_vehicle_id is None:
                    target_vehicle_id = item["vehicle_id"]
            context["answer"] = "Flagged battery telemetry: " + "; ".join(summaries) + "."
        elif unavailable:
            context["answer"] = (
                "No anomaly or warning is available for vehicles without complete telemetry. "
                "Telemetry is missing for: " + ", ".join(unavailable) + "."
            )
        else:
            context["answer"] = (
                f"No battery anomaly or warning is present in the {anomaly_data.get('vehicles_analyzed', 0)} "
                "latest readings returned by the database. Isolation Forest scores indicate unusualness, "
                "not battery failure probabilities."
            )
        return context, sources, target_vehicle_id

    if intent == "maintenance":
        records = db.query(Maintenance).filter(
            Maintenance.status.notin_(["Completed", "Cancelled"])
        ).order_by(Maintenance.scheduled_for.asc().nulls_last(), Maintenance.id.asc()).all()
        output = []
        for record in records:
            vehicle = db.query(Vehicle).filter(Vehicle.id == record.vehicle_id).first()
            output.append({
                "maintenance_id": record.id,
                "vehicle_number": vehicle.vehicle_number if vehicle else "Unknown vehicle",
                "maintenance_type": record.maintenance_type,
                "status": record.status,
                "assigned_to": record.assigned_to,
                "scheduled_for": record.scheduled_for,
            })
        context["records_used"] = {"pending_tasks": output}
        sources.append("maintenance")
        if output:
            context["answer"] = "Unresolved maintenance tasks: " + "; ".join(
                f"{item['maintenance_type']} for {item['vehicle_number']} is {item['status']}"
                + (f", assigned to {item['assigned_to']}" if item["assigned_to"] else ", unassigned")
                + (f", scheduled {item['scheduled_for'].isoformat()}" if item["scheduled_for"] else "")
                for item in output[:12]
            ) + "."
        else:
            context["answer"] = "There are no unresolved maintenance tasks in the database."
        return context, sources, output[0]["maintenance_id"] if output else None

    if intent in {"charging", "energy"}:
        stations = db.query(ChargingStation).order_by(ChargingStation.id).all()
        sessions = db.query(ChargingSession).order_by(ChargingSession.started_at.desc()).all()
        active_sessions = [item for item in sessions if str(item.status).lower() == "charging"]
        total_energy = sum(float(item.energy_kwh or 0) for item in sessions)
        total_cost = sum(float(item.cost or 0) for item in sessions)
        context["records_used"] = {
            "station_count": len(stations),
            "stations_by_status": {
                status: sum(1 for item in stations if str(item.status).lower() == status.lower())
                for status in sorted({str(item.status or "Unknown") for item in stations})
            },
            "charging_sessions": len(sessions),
            "active_sessions": len(active_sessions),
            "energy_kwh": round(total_energy, 2),
            "cost": round(total_cost, 2),
        }
        sources.extend(["charging_stations", "charging_sessions"])
        if intent == "charging":
            context["answer"] = (
                f"The database has {len(stations)} charging station(s), {len(sessions)} recorded session(s), "
                f"and {len(active_sessions)} session(s) marked Charging. Recorded session energy is "
                f"{total_energy:.2f} kWh. These are database records, not a live charger connection."
            )
        else:
            context["answer"] = (
                f"Charging-session records total {total_energy:.2f} kWh and ₹{total_cost:,.2f}. "
                f"There are {len(sessions)} session(s) in the database. Figures reflect stored demonstration or operational records."
            )
        return context, sources, None

    context["answer"] = (
        "I can answer from current FastFleet records about vehicle counts, maintenance priority, "
        "a vehicle's model risk contributions, battery anomaly flags, pending maintenance, "
        "charging sessions, and recorded energy. Ask one of those questions or include a vehicle number."
    )
    return context, sources, None


def _optional_llm_answer(question, grounded_context):
    api_key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL")
    if not api_key or not model:
        return None, "local_grounded"

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    request_body = {
        "model": model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer only from the supplied FastFleet database and model context. "
                    "Do not invent records, measurements, causes, probabilities, or actions. "
                    "Preserve uncertainty and synthetic-data limitations. Do not execute actions. "
                    "The supplied deterministic answer is the source of truth; you may only make it clearer."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"question": question, "grounded_context": grounded_context},
                    default=str,
                ),
            },
        ],
    }
    request = Request(
        f"{base_url}/chat/completions",
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
        answer = result["choices"][0]["message"]["content"].strip()
        if not answer:
            return None, "local_provider_empty"
        return answer, "configured_llm"
    except (HTTPError, URLError, TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError):
        return None, "local_provider_unavailable"


@app.get("/api/assistant/status")
def assistant_status():
    provider_configured = bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"))
    return {
        "available": True,
        "mode": "configured_llm_with_data_context" if provider_configured else "database_grounded_local",
        "provider_configured": provider_configured,
        "provider": "OpenAI-compatible" if provider_configured else "Local rule-based assistant",
        "uses_current_database_records": True,
        "notice": (
            "Responses are grounded in current database records and experimental model output. "
            "The assistant cannot execute operational actions."
        ),
    }


@app.post("/api/assistant/chat")
def assistant_chat(data: AssistantChatRequest):
    db = SessionLocal()
    try:
        session_id = data.session_id or uuid.uuid4().hex
        session = db.query(AssistantSession).filter(
            AssistantSession.session_id == session_id
        ).first()
        if session is None:
            session = AssistantSession(session_id=session_id)
            db.add(session)
            db.flush()

        intent = classify_intent(data.message, session.last_intent)
        grounded_context, sources, target_vehicle_id = _assistant_grounded_answer(
            db, data.message, intent, session
        )
        llm_answer, response_mode = _optional_llm_answer(data.message, grounded_context)
        answer = llm_answer or grounded_context["answer"]
        session.last_intent = intent
        if target_vehicle_id is not None:
            session.last_vehicle_id = target_vehicle_id
        session.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "session_id": session_id,
            "intent": intent,
            "answer": answer,
            "response_mode": response_mode,
            "sources": sources,
            "context_vehicle_id": session.last_vehicle_id,
            "notice": (
                "Fleet data reflects stored records. Model outputs are experimental and non-causal; "
                "manager confirmation is required for operational actions."
            ),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

# ---------------------------------------------------------
# FLEET UTILISATION ANALYTICS
# ---------------------------------------------------------

@app.get("/api/analytics/utilisation")
def fleet_utilisation():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).all()
        total = len(vehicles)

        active = sum(1 for v in vehicles if v.status == "Active")
        charging = sum(1 for v in vehicles if v.status == "Charging")
        maintenance = sum(1 for v in vehicles if v.status == "Maintenance")
        idle = sum(1 for v in vehicles if v.status == "Idle")

        operational = active + charging

        utilisation = (
            round((operational / total) * 100, 2)
            if total else 0
        )

        return {
            "total_vehicles": total,
            "active_vehicles": active,
            "charging_vehicles": charging,
            "maintenance_vehicles": maintenance,
            "idle_vehicles": idle,
            "operational_vehicles": operational,
            "fleet_utilisation_percentage": utilisation,
        }

    finally:
        db.close()


# ---------------------------------------------------------
# INDIVIDUAL VEHICLE PERFORMANCE
# ---------------------------------------------------------

@app.get("/api/analytics/vehicle-performance")
def vehicle_performance():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
        results = []

        for vehicle in vehicles:
            battery = latest_battery_reading(db, vehicle.id)

            sessions = db.query(ChargingSession).filter(
                ChargingSession.vehicle_id == vehicle.id
            ).all()

            maintenance_records = db.query(Maintenance).filter(
                Maintenance.vehicle_id == vehicle.id
            ).all()

            energy = sum(s.energy_kwh or 0 for s in sessions)
            charging_cost = sum(s.cost or 0 for s in sessions)
            maintenance_cost = sum(
                m.cost or 0 for m in maintenance_records
            )

            results.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                "model": vehicle.model,
                "status": vehicle.status,
                "battery_data_available": battery is not None,
                "battery_soc": battery.soc if battery else None,
                "battery_soh": battery.soh if battery else None,
                "estimated_range_km": battery.range_km if battery else None,
                "charging_sessions": len(sessions),
                "energy_consumed_kwh": round(energy, 2),
                "charging_cost": round(charging_cost, 2),
                "maintenance_records": len(maintenance_records),
                "maintenance_cost": round(maintenance_cost, 2),
            })

        return {
            "total_vehicles": len(results),
            "vehicles": results,
            "notice": "Performance figures are based on available database records and simulated telemetry.",
        }

    finally:
        db.close()


# ---------------------------------------------------------
# ENERGY CONSUMPTION ANALYTICS
# ---------------------------------------------------------

@app.get("/api/analytics/energy")
def energy_analytics():
    db = SessionLocal()

    try:
        sessions = db.query(ChargingSession).all()

        total_energy = sum(
            session.energy_kwh or 0 for session in sessions
        )

        total_cost = sum(
            session.cost or 0 for session in sessions
        )

        completed_energy = sum(
            session.energy_kwh or 0
            for session in sessions
            if session.status == "Completed"
        )

        active_energy = sum(
            session.energy_kwh or 0
            for session in sessions
            if session.status == "Charging"
        )

        return {
            "total_charging_sessions": len(sessions),
            "total_energy_delivered_kwh": round(total_energy, 2),
            "completed_session_energy_kwh": round(completed_energy, 2),
            "active_session_energy_kwh": round(active_energy, 2),
            "total_charging_cost": round(total_cost, 2),
            "average_energy_per_session_kwh": (
                round(total_energy / len(sessions), 2)
                if sessions else 0
            ),
            "currency": "INR",
            "source": "Simulated charging records",
        }

    finally:
        db.close()


# ---------------------------------------------------------
# MAINTENANCE COST ANALYTICS
# ---------------------------------------------------------

@app.get("/api/analytics/maintenance")
def maintenance_analytics():
    db = SessionLocal()

    try:
        records = db.query(Maintenance).all()

        total_cost = sum(
            record.cost or 0 for record in records
        )

        completed = sum(
            1 for record in records
            if record.status == "Completed"
        )

        pending = sum(
            1 for record in records
            if record.status == "Pending"
        )

        in_progress = sum(
            1 for record in records
            if record.status == "In Progress"
        )

        scheduled = sum(
            1 for record in records
            if record.status == "Scheduled"
        )

        vehicle_costs = {}

        for record in records:
            vehicle = db.query(Vehicle).filter(
                Vehicle.id == record.vehicle_id
            ).first()

            if vehicle:
                number = vehicle.vehicle_number
                vehicle_costs[number] = (
                    vehicle_costs.get(number, 0) + (record.cost or 0)
                )

        return {
            "total_records": len(records),
            "completed_records": completed,
            "pending_records": pending,
            "in_progress_records": in_progress,
            "scheduled_records": scheduled,
            "total_maintenance_cost": round(total_cost, 2),
            "average_maintenance_cost": (
                round(total_cost / len(records), 2)
                if records else 0
            ),
            "vehicle_maintenance_costs": [
                {
                    "vehicle_number": number,
                    "maintenance_cost": round(cost, 2),
                }
                for number, cost in vehicle_costs.items()
            ],
            "currency": "INR",
        }

    finally:
        db.close()


# ---------------------------------------------------------
# AUTOMATED OPERATIONAL INSIGHTS
# ---------------------------------------------------------

@app.get("/api/analytics/insights")
def operational_insights():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).all()
        maintenance_records = db.query(Maintenance).all()
        sessions = db.query(ChargingSession).all()

        insights = []

        total = len(vehicles)
        active = sum(1 for v in vehicles if v.status == "Active")
        charging = sum(1 for v in vehicles if v.status == "Charging")
        maintenance_count = sum(
            1 for v in vehicles if v.status == "Maintenance"
        )

        if total:
            utilisation = ((active + charging) / total) * 100

            if utilisation < 50:
                insights.append({
                    "category": "Fleet Utilisation",
                    "severity": "Medium",
                    "message": "Fleet utilisation is below 50%. Review idle vehicle allocation.",
                })
            else:
                insights.append({
                    "category": "Fleet Utilisation",
                    "severity": "Low",
                    "message": "Fleet utilisation is at a healthy operational level.",
                })

        low_battery = []

        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)

            if reading and reading.soc <= 20:
                low_battery.append(vehicle.vehicle_number)

        if low_battery:
            insights.append({
                "category": "Battery",
                "severity": "High",
                "message": "Low battery detected in: " + ", ".join(low_battery),
            })

        high_temperature = []

        for vehicle in vehicles:
            reading = latest_battery_reading(db, vehicle.id)

            if reading and reading.temperature >= 45:
                high_temperature.append(vehicle.vehicle_number)

        if high_temperature:
            insights.append({
                "category": "Battery Temperature",
                "severity": "High",
                "message": "High battery temperature detected in: " + ", ".join(high_temperature),
            })

        pending_maintenance = sum(
            1 for record in maintenance_records
            if record.status in ("Pending", "Scheduled")
        )

        if pending_maintenance:
            insights.append({
                "category": "Maintenance",
                "severity": "Medium",
                "message": f"{pending_maintenance} maintenance tasks require attention.",
            })

        total_energy = sum(
            session.energy_kwh or 0 for session in sessions
        )

        if total_energy > 0:
            insights.append({
                "category": "Energy",
                "severity": "Low",
                "message": f"{round(total_energy, 2)} kWh of energy recorded across charging sessions.",
            })

        if maintenance_count:
            insights.append({
                "category": "Vehicle Maintenance",
                "severity": "Medium",
                "message": f"{maintenance_count} vehicles are currently marked for maintenance.",
            })

        if not insights:
            insights.append({
                "category": "Fleet Status",
                "severity": "Low",
                "message": "No operational issues detected from the available records.",
            })

        return {
            "total_insights": len(insights),
            "insights": insights,
            "notice": "Insights are rule-based observations generated from available fleet data, not predictions.",
        }

    finally:
        db.close()


# =========================================================
# END OF ADVANCED FLEET ANALYTICS
# =========================================================

# =========================================================
# END OF EV FASTFLEET BACKEND
# =========================================================
