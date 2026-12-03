# EV FastFleet - Backend

FastAPI + SQLAlchemy + PostgreSQL API for vehicles, drivers, maintenance,
battery intelligence, charging operations and fleet analytics.

## Run (Windows PowerShell)

```powershell
cd backend
python -m venv venv                 # first time only
venv\Scripts\activate
pip install -r requirements.txt     # first time, or after requirements change
copy .env.example .env              # first time only, then edit the password
uvicorn main:app --reload --port 8000
```

| What | URL |
|---|---|
| **Swagger UI (use this one)** | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| Health check | http://127.0.0.1:8000/api/health |

All routes live under `/api/...`. If Swagger shows routes such as `/vehicles`
without `/api`, an **old backend is still running** - stop it with `Ctrl+C`
(or close the old terminal) and start this one.

## First-time demo data

Vehicles, drivers and maintenance records are seeded automatically on first
start. In Swagger (or with the buttons in the app) run:

1. `POST /api/battery/simulate` - battery readings (run it several times for history)
2. `POST /api/charging/simulate` - stations and charging sessions
3. `POST /api/charging/sessions/{id}/complete` - finish a charging session

## If the database was created by an older version

`create_all` never alters existing tables. If you see errors about missing
or NOT NULL columns (for example `license_number`), reset the development
database:

```powershell
python reset_db.py
```

This deletes all fleet data.

## Settings (`backend/.env`)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (URL-encode special characters) |
| `CORS_ORIGINS` | Optional extra frontend origins, comma separated |

Local `http://localhost:<any port>` is always allowed for development.

## Planned structure

`routers/`, `schemas/`, `services/` and `simulator/` are empty placeholders
for splitting `main.py` and adding the ML modules (`services/ml/`).
