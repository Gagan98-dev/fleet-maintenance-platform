"""Create the first FastFleet administrator through an interactive local prompt.

Run from backend/ with the production database URL and AUTH_SECRET_KEY configured.
This command creates only the authentication tables and the first admin account;
it does not seed fleet data or start the simulator.
"""
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv(Path(__file__).resolve().parent / ".env")

from main import (  # noqa: E402
    AuditLog,
    AuthPasswordReset,
    AuthSession,
    AuthUser,
    AuthLoginThrottle,
    SessionLocal,
    engine,
    auth_secret,
    hash_password,
    normalize_email,
    write_audit,
)


def main():
    auth_secret()
    # Create only the additive account and audit tables. Existing fleet rows are untouched.
    AuthUser.__table__.create(bind=engine, checkfirst=True)
    AuthSession.__table__.create(bind=engine, checkfirst=True)
    AuthPasswordReset.__table__.create(bind=engine, checkfirst=True)
    AuthLoginThrottle.__table__.create(bind=engine, checkfirst=True)
    AuditLog.__table__.create(bind=engine, checkfirst=True)

    email = normalize_email(input("Administrator email: "))
    full_name = input("Administrator name: ").strip()
    if len(full_name) < 2 or len(full_name) > 100:
        raise SystemExit("Name must contain 2 to 100 characters.")

    password = getpass("Administrator password (12+ characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match.")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    db = SessionLocal()
    try:
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('fastfleet-first-admin-bootstrap'))"))
        if db.query(AuthUser.id).filter(AuthUser.role == "Admin").first():
            raise SystemExit("An administrator account already exists; bootstrap is one-time only.")
        user = AuthUser(
            email=email,
            full_name=full_name,
            password_hash=password_hash,
            role="Admin",
            is_active=True,
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        write_audit(
            db,
            "bootstrap.first_admin_created",
            actor={"id": user.id, "email": user.email},
            target_type="user",
            target_id=user.id,
            details={"role": "Admin"},
        )
        db.commit()
        print(f"First administrator created for {email}. No password was printed or stored in plaintext.")
    except SystemExit:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
