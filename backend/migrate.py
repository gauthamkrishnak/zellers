from sqlalchemy import inspect, text

from database import engine
from models import Base, ListingReservation, PaymentEvent


def migrate():
    with engine.begin() as connection:
        # Serialize releases that target the same PostgreSQL database.
        connection.execute(text("SELECT pg_advisory_xact_lock(1940145227)"))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS zellers_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """))
        applied = connection.execute(text(
            "SELECT 1 FROM zellers_schema_migrations WHERE version = 1"
        )).scalar()
        if not applied:
            Base.metadata.create_all(bind=connection)
            inspector = inspect(connection)
            missing = []
            for table in Base.metadata.tables.values():
                present = {column["name"] for column in inspector.get_columns(table.name)}
                missing.extend(f"{table.name}.{column.name}" for column in table.columns if column.name not in present)
            if missing:
                raise RuntimeError("Migration baseline requires missing columns to be repaired: " + ", ".join(missing))
            connection.execute(text("INSERT INTO zellers_schema_migrations (version) VALUES (1)"))

        if not connection.execute(text(
            "SELECT 1 FROM zellers_schema_migrations WHERE version = 2"
        )).scalar():
            ListingReservation.__table__.create(bind=connection, checkfirst=True)
            connection.execute(text("INSERT INTO zellers_schema_migrations (version) VALUES (2)"))

        if not connection.execute(text(
            "SELECT 1 FROM zellers_schema_migrations WHERE version = 3"
        )).scalar():
            PaymentEvent.__table__.create(bind=connection, checkfirst=True)
            connection.execute(text("INSERT INTO zellers_schema_migrations (version) VALUES (3)"))

        if not connection.execute(text(
            "SELECT 1 FROM zellers_schema_migrations WHERE version = 4"
        )).scalar():
            connection.execute(text("""
                ALTER TABLE pending_payments
                    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    ADD COLUMN IF NOT EXISTS reconcile_after TIMESTAMPTZ NOT NULL DEFAULT now()
            """))
            connection.execute(text("""
                CREATE INDEX IF NOT EXISTS ix_pending_payments_reconcile_after
                ON pending_payments (reconcile_after)
            """))
            connection.execute(text("INSERT INTO zellers_schema_migrations (version) VALUES (4)"))


if __name__ == "__main__":
    migrate()
