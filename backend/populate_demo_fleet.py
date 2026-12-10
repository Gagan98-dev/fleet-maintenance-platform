
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from main import (
    SessionLocal,
    Driver,
    Vehicle,
    Maintenance,
    BatteryTelemetry,
    FleetAlert,
    ChargingStation,
    ChargingSession,
    persist_battery_alerts,
)

TARGET_VEHICLES = 50

MODELS = [
    ("Tata Nexon EV", "Car"),
    ("MG ZS EV", "Car"),
    ("Tata Tigor EV", "Car"),
    ("Mahindra XUV400", "Car"),
    ("BYD Atto 3", "Car"),
    ("Tata Tiago EV", "Car"),
    ("Electric Delivery Van", "Van"),
    ("Electric Cargo Van", "Van"),
    ("Mahindra Treo", "Three-wheeler"),
    ("Electric Cargo Three Wheeler", "Three-wheeler"),
    ("Electric Bus", "Bus"),
    ("Electric Scooter", "Two-wheeler"),
]

STATUSES = [
    "Active", "Active", "Active",
    "Charging", "Idle", "Maintenance",
]

STATIONS = [
    ("FF-DEMO-001", "Bengaluru Central", "DC Fast Charger", 60),
    ("FF-DEMO-002", "Whitefield Hub", "DC Fast Charger", 120),
    ("FF-DEMO-003", "Electronic City", "AC Charger", 22),
    ("FF-DEMO-004", "Yelahanka Hub", "DC Fast Charger", 60),
    ("FF-DEMO-005", "Peenya Industrial Area", "DC Fast Charger", 90),
]


def main():
    db = SessionLocal()

    try:
        existing_count = db.query(Vehicle).count()
        needed = max(0, TARGET_VEHICLES - existing_count)

        print(f"Existing vehicles: {existing_count}")
        print(f"Vehicles to add: {needed}")

        if needed == 0:
            print("Fleet already has at least 50 vehicles.")
            return

        # Create demo drivers, including required database license numbers.
        drivers = db.query(Driver).order_by(Driver.id).all()

        for i in range(1, needed + 1):
            driver_name = f"FastFleet Demo Driver {i:03d}"

            driver = db.query(Driver).filter(
                Driver.name == driver_name
            ).first()

            if not driver:
                result = db.execute(
                    text("""
                        INSERT INTO drivers
                            (name, phone, license_number, status)
                        VALUES
                            (:name, :phone, :license, :status)
                        RETURNING id
                    """),
                    {
                        "name": driver_name,
                        "phone": f"91000{i:05d}",
                        "license": f"FF-DEMO-LIC-{i:04d}",
                        "status": "Available",
                    },
                )

                driver_id = result.scalar_one()

                driver = db.query(Driver).filter(
                    Driver.id == driver_id
                ).first()

            drivers.append(driver)

        # Create demonstration charging stations if missing.
        for code, location, charger_type, power in STATIONS:
            station = db.query(ChargingStation).filter(
                ChargingStation.station_code == code
            ).first()

            if not station:
                db.add(ChargingStation(
                    station_code=code,
                    location=location,
                    charger_type=charger_type,
                    power_kw=power,
                    status="Available",
                ))

        db.flush()

        stations = db.query(ChargingStation).order_by(
            ChargingStation.id
        ).all()

        created_vehicles = []

        # Add vehicles without duplicating existing registration numbers.
        for i in range(1, 1000):
            if db.query(Vehicle).count() >= TARGET_VEHICLES:
                break

            vehicle_number = f"KA03FF5{i:03d}"

            exists = db.query(Vehicle.id).filter(
                Vehicle.vehicle_number == vehicle_number
            ).first()

            if exists:
                continue

            model, vehicle_type = MODELS[(i - 1) % len(MODELS)]
            driver = drivers[(i - 1) % len(drivers)]

            vehicle = Vehicle(
                vehicle_number=vehicle_number,
                model=model,
                vehicle_type=vehicle_type,
                status=STATUSES[(i - 1) % len(STATUSES)],
                driver_id=driver.id,
            )

            db.add(vehicle)
            db.flush()
            created_vehicles.append(vehicle)

        now = datetime.now(timezone.utc)

        # Generate initial telemetry for vehicles without existing readings.
        all_vehicles = db.query(Vehicle).order_by(Vehicle.id).all()

        for vehicle in all_vehicles:
            exists = db.query(BatteryTelemetry.id).filter(
                BatteryTelemetry.vehicle_id == vehicle.id
            ).first()

            if exists:
                continue

            random.seed(vehicle.id)

            soc = 16 if vehicle.id % 13 == 0 else random.uniform(35, 95)
            soh = 72 if vehicle.id % 17 == 0 else random.uniform(82, 99)
            temperature = (
                48 if vehicle.id % 19 == 0
                else random.uniform(24, 42)
            )

            reading = BatteryTelemetry(
                vehicle_id=vehicle.id,
                soc=round(soc, 2),
                soh=round(soh, 2),
                temperature=round(temperature, 2),
                voltage=round(random.uniform(320, 420), 2),
                current=round(random.uniform(-60, 60), 2),
                range_km=round(soc * random.uniform(2.5, 4), 2),
                source="Simulated demonstration data",
                recorded_at=now - timedelta(minutes=vehicle.id),
            )

            db.add(reading)
            db.flush()

            persist_battery_alerts(db, vehicle, reading)

        # Add maintenance history for selected new vehicles.
        maintenance_types = [
            "Battery Inspection",
            "Brake Inspection",
            "Motor Service",
            "Tyre Replacement",
            "Cooling System Check",
        ]

        for index, vehicle in enumerate(created_vehicles):
            if index % 5 != 0:
                continue

            db.add(Maintenance(
                vehicle_id=vehicle.id,
                maintenance_type=maintenance_types[
                    index % len(maintenance_types)
                ],
                description="Demonstration fleet maintenance record",
                status=["Pending", "Scheduled", "Completed"][index % 3],
                cost=[1800, 2500, 3200, 4500][index % 4],
                assigned_to="FastFleet Service Team",
                created_at=now - timedelta(days=index % 20),
            ))

        # Add charging history for selected new vehicles.
        for index, vehicle in enumerate(created_vehicles):
            if index % 3 != 0 or not stations:
                continue

            station = stations[index % len(stations)]
            energy = round(random.uniform(12, 45), 2)
            rate = round(random.uniform(8, 18), 2)

            db.add(ChargingSession(
                vehicle_id=vehicle.id,
                station_id=station.id,
                energy_kwh=energy,
                charging_rate=rate,
                cost=round(energy * rate, 2),
                status="Completed",
                started_at=now - timedelta(days=index % 10, hours=2),
                completed_at=now - timedelta(days=index % 10, hours=1),
            ))

        db.commit()

        print("\nDemo fleet population completed successfully.")
        print(f"Vehicles: {db.query(Vehicle).count()}")
        print(f"Drivers: {db.query(Driver).count()}")
        print(f"Battery readings: {db.query(BatteryTelemetry).count()}")
        print(f"Maintenance records: {db.query(Maintenance).count()}")
        print(f"Charging stations: {db.query(ChargingStation).count()}")
        print(f"Charging sessions: {db.query(ChargingSession).count()}")
        print(f"Fleet alerts: {db.query(FleetAlert).count()}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
