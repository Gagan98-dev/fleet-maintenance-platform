# EV FastFleet - Fleet Maintenance and Operational Analytics Platform

React (Vite) frontend + FastAPI backend + PostgreSQL.

## Run

Use two terminals.

**Terminal 1 - backend** (see `backend/README.md` for first-time setup)

```powershell
cd backend
venv\Scripts\activate
uvicorn main:app --reload --port 8000
```

**Terminal 2 - frontend**

```powershell
cd frontend
npm install        # first time only
npm run dev
```

| What | URL |
|---|---|
| App | http://localhost:5173 |
| **Swagger UI** | http://127.0.0.1:8000/docs |

The frontend calls `/api/...` and Vite proxies it to
`http://127.0.0.1:8000`. To use another backend port, create
`frontend/.env` containing `VITE_API_TARGET=http://127.0.0.1:8001`.

## Checks

- Swagger groups endpoints by Vehicles, Drivers, Maintenance, Battery
  Intelligence, Charging Operations, Analytics and Health.
- Open Battery Intelligence / Charging Operations in the app; the backend
  terminal should log `GET /api/battery/overview 200 OK`, etc.
- Battery and charging data are **simulated** until real telemetry exists.
