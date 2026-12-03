"""Battery intelligence and charging operations endpoints."""

import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    Vehicle,
    BatteryPack,
    BatterySnapshot,
    ChargingStation,
    ChargingSession,
)

router = APIRouter(tags=["Battery & Charging"])

LOW_BATTERY_SOC = 20          # % at or below which a vehicle is "low"
ENERGY_PRICE_PER_KWH = 9.5    # INR, used when seeding session costs
CELLS_PER_PACK = 96           # 8 rows x 12 columns in the UI


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _round(value, digits=1):
    return round(value, digits) if value is not None else None


def _bucket(value, edges):
    """Return the bucket index for value. edges are ascending upper bounds."""
    for i, edge in enumerate(edges):
        if value < edge:
            return i
    return len(edges)


# ======================================================================
# BATTERY
# ======================================================================

@router.get("/battery/overview")
def battery_overview(db: Session = Depends(get_db)):
    packs = db.query(BatteryPack).all()
    vehicles = {v.id: v for v in db.query(Vehicle).all()}

    def driver_name(vehicle):
        return vehicle.driver.name if vehicle and vehicle.driver else None

    count = len(packs)
    avg_soc = sum(p.soc for p in packs) / count if count else 0
    avg_soh = sum(p.soh for p in packs) / count if count else 0

    # SOC vs SOH scatter + vehicle picker for the pack inspector
    scatter = []
    for p in packs:
        v = vehicles.get(p.vehicle_id)
        if v is None:
            continue
        scatter.append({
            "vehicle_id": p.vehicle_id,
            "vehicle_number": v.vehicle_number,
            "soc": _round(p.soc),
            "soh": _round(p.soh),
        })

    # Health distribution
    health_labels = ["<80", "80-84", "85-89", "90-94", "95+"]
    health_counts = [0] * 5
    for p in packs:
        health_counts[_bucket(p.soh, [80, 85, 90, 95])] += 1

    # Pack temperature spread
    temp_labels = ["<30", "30-35", "35-40", "40-45", "45+"]
    temp_counts = [0] * 5
    for p in packs:
        temp_counts[_bucket(p.avg_temp, [30, 35, 40, 45])] += 1

    # Low battery vehicles
    low = sorted(
        [p for p in packs if p.soc <= LOW_BATTERY_SOC],
        key=lambda p: p.soc
    )
    low_battery = []
    for p in low:
        v = vehicles.get(p.vehicle_id)
        if v is None:
            continue
        low_battery.append({
            "vehicle_id": p.vehicle_id,
            "vehicle_number": v.vehicle_number,
            "driver": driver_name(v),
            "soc": _round(p.soc, 0),
            "temp": _round(p.avg_temp, 0),
        })

    # SOH degradation by vehicle category
    snapshots = db.query(BatterySnapshot).all()
    by_category = {}
    months = set()
    for s in snapshots:
        v = vehicles.get(s.vehicle_id)
        if v is None:
            continue
        category = v.vehicle_type or "Unspecified"
        months.add(s.month)
        by_category.setdefault(category, {}).setdefault(s.month, []).append(s.soh)

    months = sorted(months)
    degradation = {
        "months": months,
        "series": [
            {
                "category": category,
                "values": [
                    _round(sum(per_month[m]) / len(per_month[m]))
                    if m in per_month else None
                    for m in months
                ],
            }
            for category, per_month in sorted(by_category.items())
        ],
    }

    return {
        "fleet": {
            "vehicle_count": count,
            "avg_soc": _round(avg_soc),
            "avg_soh": _round(avg_soh),
        },
        "vehicles": sorted(scatter, key=lambda x: x["vehicle_number"]),
        "health_distribution": [
            {"label": l, "count": c}
            for l, c in zip(health_labels, health_counts)
        ],
        "temperature_spread": [
            {"label": l, "count": c}
            for l, c in zip(temp_labels, temp_counts)
        ],
        "low_battery": low_battery,
        "degradation": degradation,
    }


@router.get("/battery/vehicles/{vehicle_id}")
def battery_pack_detail(vehicle_id: int, db: Session = Depends(get_db)):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    pack = db.query(BatteryPack).filter(
        BatteryPack.vehicle_id == vehicle_id
    ).first()
    if pack is None:
        raise HTTPException(
            status_code=404,
            detail="No battery data for this vehicle"
        )

    return {
        "vehicle_id": vehicle.id,
        "vehicle_number": vehicle.vehicle_number,
        "soc": _round(pack.soc),
        "soh": _round(pack.soh),
        "avg_temp": _round(pack.avg_temp),
        "hottest_cell_temp": _round(pack.hottest_cell_temp),
        "cell_delta_mv": _round(pack.cell_delta_mv, 0),
        "charge_cycles": pack.charge_cycles,
        "internal_resistance": _round(pack.internal_resistance, 2),
        "cells": pack.cells or [],
    }


# ======================================================================
# CHARGING
# ======================================================================

def _eta_minutes(session, capacity_kwh):
    remaining_pct = max(session.target_soc - session.current_soc, 0)
    remaining_kwh = remaining_pct / 100 * (capacity_kwh or 60.0)
    if not session.power_kw:
        return None
    return int(round(remaining_kwh / session.power_kw * 60))


@router.get("/charging/overview")
def charging_overview(db: Session = Depends(get_db)):
    now = datetime.now()
    stations = db.query(ChargingStation).order_by(ChargingStation.id).all()
    active = db.query(ChargingSession).filter(
        ChargingSession.status == "In Progress"
    ).order_by(ChargingSession.started_at).all()
    completed = db.query(ChargingSession).filter(
        ChargingSession.status == "Completed"
    ).order_by(ChargingSession.ended_at.desc()).all()

    packs = {
        p.vehicle_id: p for p in db.query(BatteryPack).all()
    }

    # ---- station availability
    occupied_by_station = {}
    for s in active:
        occupied_by_station[s.station_id] = \
            occupied_by_station.get(s.station_id, 0) + 1

    station_rows = []
    total_ports = 0
    for st in stations:
        occupied = min(occupied_by_station.get(st.id, 0), st.total_ports)
        total_ports += st.total_ports
        station_rows.append({
            "id": st.id,
            "name": st.name,
            "charger_type": st.charger_type,
            "power_kw": st.power_kw,
            "total_ports": st.total_ports,
            "occupied_ports": occupied,
            "free_ports": st.total_ports - occupied,
        })

    free_ports = sum(r["free_ports"] for r in station_rows)

    # ---- sessions in progress
    sessions_in_progress = []
    for s in active:
        pack = packs.get(s.vehicle_id)
        sessions_in_progress.append({
            "id": s.id,
            "vehicle_number": s.vehicle.vehicle_number,
            "station": s.station.name,
            "power_kw": s.power_kw,
            "start_soc": _round(s.start_soc, 0),
            "current_soc": _round(s.current_soc, 0),
            "target_soc": _round(s.target_soc, 0),
            "eta_minutes": _eta_minutes(s, pack.capacity_kwh if pack else None),
        })

    # ---- summary (all completed sessions + energy delivered so far)
    all_energy = sum(s.energy_kwh or 0 for s in completed) + \
        sum(s.energy_kwh or 0 for s in active)
    all_cost = sum(s.cost or 0 for s in completed) + \
        sum(s.cost or 0 for s in active)
    durations = [
        (s.ended_at - s.started_at).total_seconds() / 60
        for s in completed if s.ended_at
    ]
    avg_duration = sum(durations) / len(durations) if durations else 0

    # ---- history (most recent completed)
    history = [{
        "id": s.id,
        "vehicle_number": s.vehicle.vehicle_number,
        "station": s.station.name,
        "ended_at": s.ended_at.isoformat() if s.ended_at else None,
        "energy_kwh": _round(s.energy_kwh, 0),
        "cost": _round(s.cost, 0),
    } for s in completed[:10]]

    # ---- last-24h timeline per station
    window_start = now - timedelta(hours=24)
    timeline = []
    for st in stations:
        segments = []
        for s in st.sessions:
            end = s.ended_at or now
            if end < window_start:
                continue
            start = max(s.started_at, window_start)
            left = (start - window_start).total_seconds() / (24 * 3600) * 100
            width = (end - start).total_seconds() / (24 * 3600) * 100
            segments.append({
                "left": _round(left),
                "width": _round(max(width, 0.8)),
            })
        timeline.append({"station": st.name, "segments": segments})

    return {
        "summary": {
            "in_progress": len(active),
            "free_ports": free_ports,
            "total_ports": total_ports,
            "energy_kwh": _round(all_energy, 0),
            "cost": _round(all_cost, 0),
            "avg_session_minutes": _round(avg_duration, 0),
        },
        "sessions": sessions_in_progress,
        "stations": station_rows,
        "history": history,
        "timeline": timeline,
    }


# ======================================================================
# DEMO DATA
# ======================================================================

STATION_SEED = [
    ("Alpha DC-1", "DC", 60, 8),
    ("Bravo DC", "DC", 120, 6),
    ("Central AC", "AC", 22, 12),
    ("Delta AC", "AC", 22, 10),
    ("Echo DC", "DC", 60, 6),
    ("Foxtrot AC", "AC", 11, 8),
    ("Midtown Public", "DC", 120, 4),
    ("Ring Rd Public", "DC", 60, 6),
]

SNAPSHOT_MONTHS = 6  # monthly points per vehicle


def _month_key(dt):
    return dt.strftime("%Y-%m")


def _make_cells(rng, avg_temp, delta_mv, soh):
    cells = []
    for _ in range(CELLS_PER_PACK):
        cells.append({
            "temp": round(avg_temp + rng.gauss(0, 2.2), 1),
            "voltage_delta": round(abs(rng.gauss(0, delta_mv / 2.5)), 1),
            "health": round(min(100, max(60, soh + rng.gauss(0, 3))), 1),
        })
    return cells


@router.post("/seed-demo-data")
def seed_demo_data(reset: bool = False, db: Session = Depends(get_db)):
    """Generate sample battery and charging data for existing vehicles.

    Safe to call repeatedly: existing data is kept unless ?reset=true.
    """
    vehicles = db.query(Vehicle).all()
    if not vehicles:
        raise HTTPException(
            status_code=400,
            detail="Add some vehicles first, then seed battery data."
        )

    rng = random.Random(42)

    if reset:
        db.query(ChargingSession).delete()
        db.query(ChargingStation).delete()
        db.query(BatterySnapshot).delete()
        db.query(BatteryPack).delete()
        db.commit()

    # ---- battery packs + monthly SOH history
    existing_packs = {
        p.vehicle_id for p in db.query(BatteryPack).all()
    }
    now = datetime.now()
    created_packs = 0

    for v in vehicles:
        if v.id in existing_packs:
            continue

        soh = round(rng.uniform(78, 99), 1)
        soc = round(rng.uniform(6, 95), 1)
        avg_temp = round(rng.uniform(26, 47), 1)
        delta = round(rng.uniform(8, 120), 0)
        cells = _make_cells(rng, avg_temp, delta, soh)

        db.add(BatteryPack(
            vehicle_id=v.id,
            capacity_kwh=rng.choice([40.0, 60.0, 75.0]),
            soc=soc,
            soh=soh,
            avg_temp=avg_temp,
            hottest_cell_temp=max(c["temp"] for c in cells),
            cell_delta_mv=delta,
            charge_cycles=int((100 - soh) * rng.uniform(25, 45)),
            internal_resistance=round(rng.uniform(0.8, 2.4), 2),
            cells=cells,
        ))

        # slow, slightly noisy degradation ending at the current SOH
        monthly_loss = (100 - soh) / SNAPSHOT_MONTHS
        for i in range(SNAPSHOT_MONTHS):
            months_ago = SNAPSHOT_MONTHS - 1 - i
            point = now - timedelta(days=30 * months_ago)
            db.add(BatterySnapshot(
                vehicle_id=v.id,
                month=_month_key(point),
                soh=round(
                    min(100, soh + monthly_loss * months_ago
                        + rng.uniform(-0.4, 0.4)), 1
                ),
            ))
        created_packs += 1

    db.commit()

    # ---- charging stations
    existing_stations = {
        s.name for s in db.query(ChargingStation).all()
    }
    for name, kind, kw, ports in STATION_SEED:
        if name not in existing_stations:
            db.add(ChargingStation(
                name=name, charger_type=kind,
                power_kw=kw, total_ports=ports,
            ))
    db.commit()

    # ---- charging sessions (only if none exist yet)
    created_sessions = 0
    if db.query(ChargingSession).count() == 0:
        stations = db.query(ChargingStation).all()
        packs = {p.vehicle_id: p for p in db.query(BatteryPack).all()}

        def pick_station():
            return rng.choice(stations)

        # completed sessions across the last 24 h
        for _ in range(min(40, max(len(vehicles) * 2, 6))):
            v = rng.choice(vehicles)
            st = pick_station()
            pack = packs[v.id]
            start_soc = rng.uniform(8, 50)
            end_soc = min(100, start_soc + rng.uniform(20, 55))
            energy = (end_soc - start_soc) / 100 * pack.capacity_kwh
            minutes = max(8, energy / st.power_kw * 60)
            started = now - timedelta(hours=rng.uniform(1, 23))
            db.add(ChargingSession(
                vehicle_id=v.id, station_id=st.id, status="Completed",
                start_soc=round(start_soc, 1),
                current_soc=round(end_soc, 1),
                target_soc=round(end_soc, 1),
                power_kw=st.power_kw,
                energy_kwh=round(energy, 1),
                cost=round(energy * ENERGY_PRICE_PER_KWH, 0),
                started_at=started,
                ended_at=started + timedelta(minutes=minutes),
            ))
            created_sessions += 1

        # sessions in progress now: each vehicle at most once, and never
        # more sessions at a station than it has ports
        free_by_station = {s.id: s.total_ports for s in stations}
        in_progress_vehicles = rng.sample(
            vehicles, k=min(len(vehicles), 8)
        )
        for v in in_progress_vehicles:
            candidates = [s for s in stations if free_by_station[s.id] > 0]
            if not candidates:
                break
            st = rng.choice(candidates)
            free_by_station[st.id] -= 1
            pack = packs[v.id]
            start_soc = rng.uniform(8, 40)
            current = start_soc + rng.uniform(2, 25)
            delivered = (current - start_soc) / 100 * pack.capacity_kwh
            db.add(ChargingSession(
                vehicle_id=v.id, station_id=st.id, status="In Progress",
                start_soc=round(start_soc, 1),
                current_soc=round(current, 1),
                target_soc=80.0,
                power_kw=st.power_kw,
                energy_kwh=round(delivered, 1),
                cost=round(delivered * ENERGY_PRICE_PER_KWH, 0),
                started_at=now - timedelta(minutes=rng.randint(5, 40)),
            ))
            created_sessions += 1

        db.commit()

    return {
        "message": "Demo data ready",
        "battery_packs_created": created_packs,
        "charging_sessions_created": created_sessions,
    }
