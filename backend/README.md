# FastFleet Backend

FastAPI and SQLAlchemy service for the EV FastFleet demonstration. For full architecture, PostgreSQL configuration, API inventory, model limitations and the Innovista walkthrough, see the repository [README](../README.md).

## Local run

1. Create a PostgreSQL database and set `DATABASE_URL` in `backend/.env` using `backend/.env.example` as a template.
2. Install only the backend runtime dependencies with `python -m pip install -r requirements.txt`.
3. Start from this directory:

```powershell
./venv/Scripts/python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

OpenAPI documentation is served at `http://127.0.0.1:8001/docs`. Startup creates missing tables and applies additive maintenance columns for existing PostgreSQL schemas. Existing demo rows are inserted only when the relevant tables are empty.

## Modules

- `main.py` ? FastAPI routes, SQLAlchemy models, lifecycle, simulator worker and database-grounded assistant.
- `services/maintenance_ml.py` ? synthetic Random Forest model and exact signed interventional Shapley contributions.
- `services/battery_anomaly_ml.py` ? synthetic Isolation Forest assessment (anomaly score, not failure probability).
- `services/fleet_priority.py` ? transparent rule tiers and lexicographic ranking.
- `services/fleet_assistant.py` ? supported question and follow-up intent classification.
- `tests/` ? isolated API/workflow and policy regression tests.

The background simulator generates synthetic demonstration readings only. The application has no physical vehicle or GPS connection. Operational actions require backend-authenticated roles; request-body confirmation and operator-name fields are not authorization.
## Authentication and administration

Authentication is enforced by the API. Accounts use PBKDF2-HMAC-SHA256 password hashes; API access uses expiring HS256 bearer tokens whose session IDs are stored in PostgreSQL and revoked on logout, password reset, account disablement, or role change. The browser keeps the access token in memory only, so users sign in again after a page reload. Passwords and bearer tokens are not written to application logs or returned from account APIs.

Set `APP_ENV=production` for production deployments; if neither `APP_ENV` nor `ENVIRONMENT` is set, the simulator policy treats the app as production. The checked-in example uses production-safe mode. For a local demo that needs synthetic simulator cycles, explicitly set `APP_ENV=development` in the ignored `backend/.env`. Before starting the backend, set a unique `AUTH_SECRET_KEY` with at least 32 UTF-8 bytes. Generate it locally without printing it into logs or committing it, for example with Python's `secrets.token_urlsafe(48)`, then place it in the ignored `backend/.env`. Set `AUTH_TOKEN_TTL_MINUTES` to 5–240 minutes and `CORS_ALLOWED_ORIGINS` to exact trusted browser origins. The API fails closed with HTTP 503 when the signing key is missing or invalid. Do not use wildcard CORS origins.

For an existing database, the next normal backend startup runs SQLAlchemy `create_all` and adds only the new `auth_users`, `auth_sessions`, `auth_password_resets`, `auth_login_throttles`, and `audit_logs` tables. No fleet table or existing record is rewritten. To bootstrap the first Admin, stop before exposing the app publicly, configure the database and signing key, then run from `backend/`:

```powershell
./venv/Scripts/python.exe bootstrap_admin.py
```

The command prompts for the email, name, and password without echoing the password; it refuses to run if an Admin role already exists. It creates only the authentication tables if needed and the initial Admin row. It does not seed fleet rows or start the simulator. Start the API after bootstrap. If the database has already been initialized, bootstrap remains idempotent with respect to existing auth tables and still refuses a second Admin.

When `APP_ENV=production`, synthetic battery and charging simulation is blocked by default even if an old database setting says it is enabled. Explicitly set `ALLOW_PRODUCTION_SIMULATION=true` only when generated demo data is intended; otherwise the worker waits without writing telemetry. The Admin panel reports this policy, and the API rejects attempts to start or manually run synthetic simulation while it is disabled.

The Admin panel provides account creation, role/active-state management, one-time password reset tokens, a role matrix, append-only application audit viewing, system status, simulator controls, and non-destructive fleet/station administration. There is no SMTP integration: a reset token is displayed once to an Admin and must be delivered through a trusted private channel. Alert thresholds and credentials are not exposed as editable settings. Fleet deletion is intentionally omitted from the panel to retain history.

The backend checks active account role on each request rather than trusting role claims or request-body identity fields. Admin and Manager can manage fleet and maintenance; Operators can add notes to and complete only work whose assigned_to value exactly matches their unique login email. Audit rows capture administrative account actions and API mutations without storing request bodies. Do not expose PostgreSQL publicly; use TLS for the public frontend-to-backend hop and restrict the database network to backend hosts. This app still has no organization/tenant isolation, MFA, email delivery, or infrastructure-level audit export, and a single Admin session should not be treated as a production identity-management system.
