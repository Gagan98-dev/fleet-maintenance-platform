<<<<<<< Updated upstream
from fastapi import FastAPI, Depends, HTTPException
=======

import os
import random
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
>>>>>>> Stashed changes
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from database import engine, Base, SessionLocal
from models import Vehicle, Driver, Maintenance
from telemetry import router as telemetry_router
from schemas import (
    VehicleCreate,
    DriverCreate,
    VehicleAssign,
    MaintenanceCreate,
    MaintenanceUpdate
)
<<<<<<< Updated upstream
=======
from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
    relationship,
    joinedload,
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


# =========================================================
# 4. HELPER FUNCTIONS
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


def battery_reading_response(reading):
    return {
        "id": reading.id,
        "vehicle_id": reading.vehicle_id,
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
                ),
                Vehicle(
                    vehicle_number="KA03EV1008",
                    model="Electric Cargo Three Wheeler",
                    vehicle_type="Three-wheeler",
                    status="Charging",
                ),
            ])
            db.commit()

            # Mark drivers that now have a vehicle as Assigned.
            for driver in drivers:
                update_driver_assignment_status(db, driver.id)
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
    seed_database()
    yield

>>>>>>> Stashed changes

TAGS_METADATA = [
    {"name": "Health", "description": "Service and database status."},
    {"name": "Vehicles", "description": "Register, update, assign and remove vehicles."},
    {"name": "Drivers", "description": "Manage drivers."},
    {"name": "Maintenance", "description": "Maintenance records."},
    {"name": "Battery Intelligence", "description": "Battery telemetry, alerts and simulation."},
    {"name": "Charging Operations", "description": "Stations, sessions and simulation."},
    {"name": "Analytics", "description": "Fleet summaries and rule-based insights."},
]

app = FastAPI(
<<<<<<< Updated upstream
    title="Fleet Management API",
    version="1.0"
)

# Allow the React frontend to connect to the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
=======
    openapi_tags=TAGS_METADATA,
    title="EV FastFleet API",
    description="Intelligent Operations and Analytics Platform for Electric Vehicle Fleets",
    version="1.1.0",
    lifespan=lifespan,
)

# Extra allowed origins can be set in backend/.env, for example:
# CORS_ORIGINS=https://fleet.example.com
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    # Vite picks 5174, 5175... when 5173 is busy, so allow any local port.
>>>>>>> Stashed changes
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

Base.metadata.create_all(bind=engine)

app.include_router(telemetry_router)


# Database connection
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ================= HOME =================

@app.get("/")
def home():
<<<<<<< Updated upstream
    return {"message": "Fleet Management API is running!"}


# ================= VEHICLES =================
=======
    return {
        "message": "Welcome to EV FastFleet API",
        "status": "running",
        "swagger_ui": "/docs",
        "redoc": "/redoc",
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
>>>>>>> Stashed changes

@app.get("/vehicles")
def get_vehicles(db: Session = Depends(get_db)):
    vehicles = db.query(Vehicle).all()

    result = []
    for vehicle in vehicles:
        result.append({
            "id": vehicle.id,
            "vehicle_number": vehicle.vehicle_number,
            "model": vehicle.model,
            "vehicle_type": vehicle.vehicle_type,
            "status": vehicle.status,
            "driver": vehicle.driver.name if vehicle.driver else None
        })

    return result


@app.post("/vehicles")
def add_vehicle(
    vehicle: VehicleCreate,
    db: Session = Depends(get_db)
):
    existing_vehicle = db.query(Vehicle).filter(
        Vehicle.vehicle_number == vehicle.vehicle_number
    ).first()

    if existing_vehicle:
        raise HTTPException(
            status_code=400,
            detail="Vehicle number already exists"
        )

    new_vehicle = Vehicle(**vehicle.model_dump())
    db.add(new_vehicle)
    db.commit()
    db.refresh(new_vehicle)

    return new_vehicle

<<<<<<< Updated upstream

@app.put("/vehicles/{vehicle_id}")
def update_vehicle(
    vehicle_id: int,
    vehicle: VehicleCreate,
    db: Session = Depends(get_db)
=======
@app.get("/api/vehicles", tags=["Vehicles"])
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


@app.post("/api/vehicles", status_code=201, tags=["Vehicles"])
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


@app.put("/api/vehicles/{vehicle_id}", tags=["Vehicles"])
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


@app.put("/api/vehicles/{vehicle_id}/assign", tags=["Vehicles"])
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


@app.delete("/api/vehicles/{vehicle_id}", tags=["Vehicles"])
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

@app.get("/api/drivers", tags=["Drivers"])
def get_drivers():
    db = SessionLocal()

    try:
        drivers = db.query(Driver).order_by(Driver.id).all()

        return [
            {
                "id": d.id,
                "name": d.name,
                "phone": d.phone,
                "status": d.status,
            }
            for d in drivers
        ]

    finally:
        db.close()


@app.post("/api/drivers", status_code=201, tags=["Drivers"])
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


@app.put("/api/drivers/{driver_id}", tags=["Drivers"])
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


@app.delete("/api/drivers/{driver_id}", tags=["Drivers"])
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

@app.get("/api/maintenance", tags=["Maintenance"])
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
            }
            for r in records
        ]

    finally:
        db.close()


@app.post("/api/maintenance", status_code=201, tags=["Maintenance"])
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


@app.put("/api/maintenance/{maintenance_id}", tags=["Maintenance"])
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


@app.delete("/api/maintenance/{maintenance_id}", tags=["Maintenance"])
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


# =========================================================
# 11. FLEET ANALYTICS API
# =========================================================

@app.get("/api/analytics/summary", tags=["Analytics"])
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

@app.get("/api/battery/overview", tags=["Battery Intelligence"])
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
                **battery_reading_response(reading),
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


@app.get("/api/battery/telemetry", tags=["Battery Intelligence"])
def get_battery_telemetry(
    vehicle_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=500),
>>>>>>> Stashed changes
):
    old_vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id
    ).first()

    if old_vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    old_vehicle.vehicle_number = vehicle.vehicle_number
    old_vehicle.model = vehicle.model
    old_vehicle.vehicle_type = vehicle.vehicle_type
    old_vehicle.status = vehicle.status

    db.commit()
    db.refresh(old_vehicle)

    return old_vehicle


<<<<<<< Updated upstream
@app.delete("/vehicles/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db)
):
=======
@app.post("/api/battery/telemetry", status_code=201, tags=["Battery Intelligence"])
def record_battery_telemetry(data: BatteryReadingCreate):
    db = SessionLocal()

    try:
        get_vehicle_or_404(db, data.vehicle_id)

        reading = BatteryTelemetry(**data.model_dump())

        db.add(reading)
        db.commit()
        db.refresh(reading)

        return {
            "message": "Battery telemetry recorded successfully",
            **battery_reading_response(reading),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.post("/api/battery/simulate", tags=["Battery Intelligence"])
def simulate_battery_telemetry():
    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        if not vehicles:
            raise HTTPException(404, "No vehicles available")

        generated = []

        for vehicle in vehicles:
            previous = latest_battery_reading(db, vehicle.id)

            # Physics-inspired demo model so the values relate to each
            # other (useful as a starting point for analytics / ML):
            #   - SOC falls while driving and rises while charging
            #   - temperature rises with current and with battery ageing
            #   - voltage follows SOC (and sags under load)
            #   - range depends on SOC, SOH and vehicle type
            if previous:
                is_charging = random.random() < 0.35

                if is_charging:
                    soc = previous.soc + random.uniform(4, 18)
                    current = random.uniform(20, 90)       # + = charging
                else:
                    soc = previous.soc - random.uniform(1, 9)
                    current = -random.uniform(15, 110)     # - = discharging

                # Recharged vehicles do not stay at the minimum forever.
                if soc <= 8:
                    soc = random.uniform(65, 95)
                    current = random.uniform(20, 90)

                soc = max(5, min(100, soc))

                # Slow, one-directional wear (never improves).
                soh = max(65, previous.soh - random.uniform(0.01, 0.06))
            else:
                soc = random.uniform(20, 100)
                soh = random.uniform(85, 99)
                current = -random.uniform(15, 110)

            ambient = random.uniform(26, 34)
            temperature = (
                ambient
                + abs(current) * 0.12
                + (100 - soh) * 0.15
                + random.uniform(-1.5, 1.5)
            )
            temperature = max(20, min(65, temperature))

            voltage = 330 + soc * 0.9 + current * 0.04 + random.uniform(-3, 3)

            km_per_percent = {
                "Car": 3.2,
                "Van": 2.6,
                "Bus": 2.2,
                "Three-wheeler": 1.6,
                "Two-wheeler": 1.2,
            }.get(vehicle.vehicle_type, 2.5)

            # Demonstration range estimate, not a certified range figure.
            range_km = round(soc * km_per_percent * (soh / 100), 2)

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

            generated.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                **battery_reading_response(reading),
            })

        db.commit()

        return {
            "message": "Simulated battery telemetry generated successfully",
            "readings_generated": len(generated),
            "source": "Simulated",
            "notice": "These are demonstration values, not live EV measurements.",
            "readings": generated,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.get("/api/battery/alerts", tags=["Battery Intelligence"])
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
                alerts.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "model": vehicle.model,
                    "recorded_at": reading.recorded_at,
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
>>>>>>> Stashed changes
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    db.delete(vehicle)
    db.commit()

    return {"message": "Vehicle deleted successfully"}


# ================= DRIVERS =================

@app.get("/drivers")
def get_drivers(db: Session = Depends(get_db)):
    drivers = db.query(Driver).all()

    result = []
    for driver in drivers:
        result.append({
            "id": driver.id,
            "name": driver.name,
            "phone": driver.phone,
            "license_number": driver.license_number,
            "status": driver.status,
            "vehicles": [
                vehicle.vehicle_number
                for vehicle in driver.vehicles
            ]
        })

    return result


@app.post("/drivers")
def create_driver(
    driver: DriverCreate,
    db: Session = Depends(get_db)
):
    existing_phone = db.query(Driver).filter(
        Driver.phone == driver.phone
    ).first()

    if existing_phone:
        raise HTTPException(
            status_code=400,
            detail="Phone number already exists"
        )

    existing_license = db.query(Driver).filter(
        Driver.license_number == driver.license_number
    ).first()

    if existing_license:
        raise HTTPException(
            status_code=400,
            detail="License number already exists"
        )

    new_driver = Driver(**driver.model_dump())
    db.add(new_driver)
    db.commit()
    db.refresh(new_driver)

    return new_driver


@app.put("/drivers/{driver_id}")
def update_driver(
    driver_id: int,
    driver: DriverCreate,
    db: Session = Depends(get_db)
):
    existing_driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if existing_driver is None:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    existing_driver.name = driver.name
    existing_driver.phone = driver.phone
    existing_driver.license_number = driver.license_number
    existing_driver.status = driver.status

    db.commit()
    db.refresh(existing_driver)

    return existing_driver


@app.delete("/drivers/{driver_id}")
def delete_driver(
    driver_id: int,
    db: Session = Depends(get_db)
):
    driver = db.query(Driver).filter(
        Driver.id == driver_id
    ).first()

    if driver is None:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    db.delete(driver)
    db.commit()

    return {"message": "Driver deleted successfully"}


# ================= ASSIGN DRIVER =================

@app.put("/vehicles/{vehicle_id}/assign")
def assign_driver(
    vehicle_id: int,
    assignment: VehicleAssign,
    db: Session = Depends(get_db)
):
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    driver = db.query(Driver).filter(
        Driver.id == assignment.driver_id
    ).first()

    if driver is None:
        raise HTTPException(
            status_code=404,
            detail="Driver not found"
        )

    vehicle.driver_id = assignment.driver_id
    db.commit()
    db.refresh(vehicle)

    return {
<<<<<<< Updated upstream
        "message": "Driver assigned successfully",
        "vehicle_id": vehicle.id,
        "driver_id": vehicle.driver_id
=======
        "id": session.id,
        "vehicle_id": session.vehicle_id,
        "vehicle_number": vehicle.vehicle_number if vehicle else None,
        "vehicle_model": vehicle.model if vehicle else None,
        "station_id": session.station_id,
        "station_code": station.station_code if station else None,
        "station_location": station.location if station else None,
        "energy_kwh": round(session.energy_kwh, 2),
        # charging_rate stores the price in INR per kWh (kept for
        # compatibility); power_kw is the charger's power in kW.
        "charging_rate": round(session.charging_rate, 2),
        "price_per_kwh": round(session.charging_rate, 2),
        "power_kw": station.power_kw if station else None,
        "cost": round(session.cost, 2),
        "status": session.status,
        "started_at": session.started_at,
        "completed_at": session.completed_at,
        "source": "Simulated",
>>>>>>> Stashed changes
    }


# ================= MAINTENANCE =================

<<<<<<< Updated upstream
@app.post("/maintenance")
def add_maintenance(
    data: MaintenanceCreate,
    db: Session = Depends(get_db)
=======
@app.get("/api/charging/stations", tags=["Charging Operations"])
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

@app.get("/api/charging/sessions", tags=["Charging Operations"])
def get_charging_sessions(
    limit: int = Query(default=50, ge=1, le=500),
>>>>>>> Stashed changes
):
    vehicle = db.query(Vehicle).filter(
        Vehicle.id == data.vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    record = Maintenance(**data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return record


@app.get("/maintenance")
def get_maintenance(db: Session = Depends(get_db)):
    return db.query(Maintenance).all()

<<<<<<< Updated upstream
=======
@app.get("/api/charging/overview", tags=["Charging Operations"])
def charging_overview():
    db = SessionLocal()
>>>>>>> Stashed changes

@app.put("/maintenance/{maintenance_id}")
def update_maintenance(
    maintenance_id: int,
    data: MaintenanceUpdate,
    db: Session = Depends(get_db)
):
    record = db.query(Maintenance).filter(
        Maintenance.id == maintenance_id
    ).first()

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Maintenance record not found"
        )

    vehicle = db.query(Vehicle).filter(
        Vehicle.id == data.vehicle_id
    ).first()

    if vehicle is None:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    for key, value in data.model_dump().items():
        setattr(record, key, value)

    db.commit()
    db.refresh(record)

    return record


@app.delete("/maintenance/{maintenance_id}")
def delete_maintenance(
    maintenance_id: int,
    db: Session = Depends(get_db)
):
    record = db.query(Maintenance).filter(
        Maintenance.id == maintenance_id
    ).first()

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Maintenance record not found"
        )

    db.delete(record)
    db.commit()

<<<<<<< Updated upstream
    return {
        "message": "Maintenance record deleted successfully"
    }
=======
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
# COMPLETE A CHARGING SESSION
# ---------------------------------------------------------

@app.post(
    "/api/charging/sessions/{session_id}/complete",
    tags=["Charging Operations"],
)
def complete_charging_session(session_id: int):
    db = SessionLocal()

    try:
        session = db.query(ChargingSession).filter(
            ChargingSession.id == session_id
        ).first()

        if not session:
            raise HTTPException(404, "Charging session not found")

        if session.status == "Completed":
            raise HTTPException(409, "Charging session is already completed")

        session.status = "Completed"
        session.completed_at = datetime.now(timezone.utc)
        db.flush()

        # Free the station if nothing else is charging on it.
        still_busy = db.query(ChargingSession).filter(
            ChargingSession.station_id == session.station_id,
            ChargingSession.status == "Charging",
        ).count()

        if not still_busy:
            station = db.query(ChargingStation).filter(
                ChargingStation.id == session.station_id
            ).first()

            if station:
                station.status = "Available"

        db.commit()

        return {
            "message": "Charging session completed",
            "session": charging_session_response(session, db),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# ---------------------------------------------------------
# SIMULATE CHARGING OPERATIONS
# ---------------------------------------------------------

@app.post("/api/charging/simulate", tags=["Charging Operations"])
def simulate_charging_operations():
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
        now = datetime.now(timezone.utc)

        # A vehicle can only charge once at a time, and a station serves
        # one vehicle at a time in this demo model.
        active_sessions = db.query(ChargingSession).filter(
            ChargingSession.status == "Charging"
        ).all()
        busy_vehicle_ids = {s.vehicle_id for s in active_sessions}
        busy_station_ids = {s.station_id for s in active_sessions}

        for vehicle in vehicles:
            if vehicle.id in busy_vehicle_ids:
                continue

            session_status = random.choice(
                ["Charging", "Completed", "Completed"]
            )

            free_stations = [
                st for st in stations if st.id not in busy_station_ids
            ]

            if session_status == "Charging" and not free_stations:
                session_status = "Completed"  # no free charger right now

            if session_status == "Charging":
                station = random.choice(free_stations)
                busy_station_ids.add(station.id)
            else:
                station = random.choice(stations)

            full_energy = round(random.uniform(8, 45), 2)
            price_per_kwh = round(random.uniform(8, 18), 2)

            # Charging time follows the charger power (with 10-40% losses
            # and taper), so fast chargers finish sooner than AC ones.
            duration_minutes = max(
                10,
                full_energy / station.power_kw * 60
                * random.uniform(1.1, 1.4),
            )

            if session_status == "Completed":
                started = now - timedelta(hours=random.uniform(1, 72))
                completed = started + timedelta(minutes=duration_minutes)
                energy = full_energy
            else:
                elapsed = duration_minutes * random.uniform(0.1, 0.7)
                started = now - timedelta(minutes=elapsed)
                completed = None
                energy = round(full_energy * (elapsed / duration_minutes), 2)

            charging_session = ChargingSession(
                vehicle_id=vehicle.id,
                station_id=station.id,
                energy_kwh=energy,
                charging_rate=price_per_kwh,  # INR per kWh
                cost=round(energy * price_per_kwh, 2),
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

# ---------------------------------------------------------
# FLEET UTILISATION ANALYTICS
# ---------------------------------------------------------

@app.get("/api/analytics/utilisation", tags=["Analytics"])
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

@app.get("/api/analytics/vehicle-performance", tags=["Analytics"])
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

@app.get("/api/analytics/energy", tags=["Analytics"])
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

@app.get("/api/analytics/maintenance", tags=["Analytics"])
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

@app.get("/api/analytics/insights", tags=["Analytics"])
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

from routers.ai import router as ai_router

app.include_router(ai_router)
>>>>>>> Stashed changes
