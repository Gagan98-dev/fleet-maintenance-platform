r"""Drop and recreate every table, then reseed the demo vehicles/drivers.

Use this ONLY on a development database, for example when the tables were
created by an older version of the models (create_all never alters existing
tables). All data in the fleet tables is deleted.

    cd backend
    venv\Scripts\activate
    python reset_db.py
"""

import sys

from main import Base, engine, seed_database


def main():
    answer = input(
        "This deletes ALL fleet data in the configured database. "
        "Type YES to continue: "
    )

    if answer.strip() != "YES":
        print("Cancelled.")
        sys.exit(0)

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed_database()
    print("Database reset complete.")


if __name__ == "__main__":
    main()
