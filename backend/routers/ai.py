
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc

from ml_services.predictive_maintenance import predict, train_and_evaluate


router = APIRouter(
    prefix="/api/ai",
    tags=["AI & Machine Learning"]
)


class MaintenanceFeatures(BaseModel):
    soh: float = Field(ge=0, le=100)
    temperature: float = Field(ge=-50, le=150)
    soc: float = Field(ge=0, le=100)
    voltage: float = Field(gt=0, le=1000)
    current_abs: float = Field(ge=0, le=500)
    range_km: float = Field(ge=0, le=2000)
    maintenance_count: int = Field(ge=0, le=1000)
    days_since_service: int = Field(ge=0, le=10000)


@router.get("/model/evaluation")
def model_evaluation():
    _, metrics = train_and_evaluate()
    return {
        "model": "RandomForestClassifier",
        "dataset": "synthetic",
        **metrics
    }


@router.post("/maintenance/predict")
def predict_custom(data: MaintenanceFeatures):
    result = predict(data.model_dump())

    return {
        "source": "SIMULATED DEMONSTRATION MODEL",
        "model": "RandomForestClassifier",
        "features": data.model_dump(),
        **result
    }


@router.get("/maintenance/predict-all")
def predict_all_vehicles():
    from main import SessionLocal, Vehicle, Maintenance, BatteryTelemetry

    db = SessionLocal()

    try:
        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()
        predictions = []
        skipped = []

        for vehicle in vehicles:
            reading = (
                db.query(BatteryTelemetry)
                .filter(BatteryTelemetry.vehicle_id == vehicle.id)
                .order_by(desc(BatteryTelemetry.recorded_at))
                .first()
            )

            if reading is None:
                skipped.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "reason": "No battery telemetry"
                })
                continue

            records = (
                db.query(Maintenance)
                .filter(Maintenance.vehicle_id == vehicle.id)
                .all()
            )

            dates = [r.created_at for r in records if r.created_at]
            last_service = max(dates) if dates else vehicle.created_at

            if last_service and last_service.tzinfo is None:
                last_service = last_service.replace(tzinfo=timezone.utc)

            days = (
                max(0, (datetime.now(timezone.utc) - last_service).days)
                if last_service else 365
            )

            features = {
                "soh": reading.soh,
                "temperature": reading.temperature,
                "soc": reading.soc,
                "voltage": reading.voltage,
                "current_abs": abs(reading.current),
                "range_km": reading.range_km,
                "maintenance_count": len(records),
                "days_since_service": days
            }

            predictions.append({
                "vehicle_id": vehicle.id,
                "vehicle_number": vehicle.vehicle_number,
                "source": "SIMULATED DEMONSTRATION MODEL",
                **predict(features)
            })

        return {
            "count": len(predictions),
            "predictions": predictions,
            "skipped": skipped,
            "notice": "Demonstration predictions using a model trained on synthetic data."
        }

    finally:
        db.close()


@router.get("/maintenance/predict/{vehicle_id}")
def predict_vehicle(vehicle_id: int):
    from main import SessionLocal, Vehicle, Maintenance, BatteryTelemetry

    db = SessionLocal()

    try:
        vehicle = (
            db.query(Vehicle)
            .filter(Vehicle.id == vehicle_id)
            .first()
        )

        if vehicle is None:
            raise HTTPException(
                status_code=404,
                detail="Vehicle not found"
            )

        reading = (
            db.query(BatteryTelemetry)
            .filter(BatteryTelemetry.vehicle_id == vehicle_id)
            .order_by(desc(BatteryTelemetry.recorded_at))
            .first()
        )

        if reading is None:
            raise HTTPException(
                status_code=404,
                detail="No battery telemetry found. Record battery readings first."
            )

        records = (
            db.query(Maintenance)
            .filter(Maintenance.vehicle_id == vehicle_id)
            .all()
        )

        dates = [r.created_at for r in records if r.created_at]
        last_service = max(dates) if dates else vehicle.created_at

        if last_service and last_service.tzinfo is None:
            last_service = last_service.replace(tzinfo=timezone.utc)

        days = (
            max(0, (datetime.now(timezone.utc) - last_service).days)
            if last_service else 365
        )

        features = {
            "soh": reading.soh,
            "temperature": reading.temperature,
            "soc": reading.soc,
            "voltage": reading.voltage,
            "current_abs": abs(reading.current),
            "range_km": reading.range_km,
            "maintenance_count": len(records),
            "days_since_service": days
        }

        return {
            "vehicle_id": vehicle.id,
            "vehicle_number": vehicle.vehicle_number,
            "model": "RandomForestClassifier",
            "features": features,
            "source": "SIMULATED DEMONSTRATION MODEL",
            **predict(features)
        }

    finally:
        db.close()


@router.get("/battery/analyze/{vehicle_id}")
def analyze_battery(vehicle_id: int):
    from main import SessionLocal, Vehicle, BatteryTelemetry

    db = SessionLocal()

    try:
        vehicle = (
            db.query(Vehicle)
            .filter(Vehicle.id == vehicle_id)
            .first()
        )

        if vehicle is None:
            raise HTTPException(
                status_code=404,
                detail="Vehicle not found"
            )

        reading = (
            db.query(BatteryTelemetry)
            .filter(BatteryTelemetry.vehicle_id == vehicle_id)
            .order_by(desc(BatteryTelemetry.recorded_at))
            .first()
        )

        if reading is None:
            raise HTTPException(
                status_code=404,
                detail="No battery telemetry found"
            )

        warnings = []

        if reading.soh < 80:
            warnings.append("Battery SOH is below 80%. Arrange an inspection.")

        if reading.temperature >= 45:
            warnings.append("High battery temperature. Inspect cooling conditions.")

        if reading.soc <= 20:
            warnings.append("Low battery charge. Plan charging.")

        if reading.soh >= 90 and reading.temperature < 40:
            status = "Healthy"
        elif warnings:
            status = "Needs Attention"
        else:
            status = "Monitor"

        return {
            "vehicle_id": vehicle.id,
            "vehicle_number": vehicle.vehicle_number,
            "analysis_type": "RULE-BASED BATTERY HEALTH CHECK",
            "machine_learning": False,
            "soc": reading.soc,
            "soh": reading.soh,
            "temperature": reading.temperature,
            "status": status,
            "warnings": warnings or [
                "No threshold warning from the latest reading."
            ],
            "notice": "This is rule-based analysis, not an ML prediction."
        }

    finally:
        db.close()


@router.get("/insights")
def ai_fleet_insights():
    from main import SessionLocal, Vehicle, BatteryTelemetry

    db = SessionLocal()

    try:
        insights = []

        vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        for vehicle in vehicles:

            reading = (
                db.query(BatteryTelemetry)
                .filter(BatteryTelemetry.vehicle_id == vehicle.id)
                .order_by(desc(BatteryTelemetry.recorded_at))
                .first()
            )

            if reading is None:
                continue

            if reading.soc <= 20:
                insights.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "type": "Charging",
                    "severity": "High",
                    "method": "Rule-based",
                    "message": "Low battery charge. Plan charging."
                })

            if reading.temperature >= 45:
                insights.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "type": "Battery",
                    "severity": "High",
                    "method": "Rule-based",
                    "message": "Battery temperature is high. Inspect cooling."
                })

            if reading.soh < 80:
                insights.append({
                    "vehicle_id": vehicle.id,
                    "vehicle_number": vehicle.vehicle_number,
                    "type": "Battery Health",
                    "severity": "Medium",
                    "method": "Rule-based",
                    "message": "Battery SOH is low. Schedule inspection."
                })

        return {
            "count": len(insights),
            "insights": insights,
            "notice": "These recommendations use rules, not ML predictions."
        }

    finally:
        db.close()
