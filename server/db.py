import os
import time
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row


def connect():
    if dsn := os.getenv("DATABASE_URL"):
        params = conninfo_to_dict(dsn)
    else:
        params = {
            "host": os.getenv("PGHOST", "bus-db"),
            "dbname": os.environ["POSTGRES_DB"],
            "user": os.environ["POSTGRES_USER"],
            "password": os.environ["POSTGRES_PASSWORD"],
        }
    params.setdefault("connect_timeout", "4")
    return psycopg.connect(row_factory=dict_row, **params)


def new_id():
    return uuid4().hex


def notify(db, user_id, title, message, kind):
    db.execute(
        "INSERT INTO notifications (id, user_id, title, message, type) VALUES (%s,%s,%s,%s,%s)",
        (new_id(), user_id, title, message, kind),
    )


def add_demo_departures(db):
    with db.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO trips (id, route_name, origin, destination, departure_time,
                               total_seats, fare, distance_km)
            VALUES (%s,%s,%s,%s,now() + %s * interval '1 minute',%s,%s,%s)
            """,
            [
                (new_id(), "大学城早班线", "大学城东门", "主校区", 90, 24, 6, 14.2),
                (new_id(), "科技园通勤线", "科技园", "主校区", 180, 32, 8, 19.5),
                (new_id(), "校区环线", "南校区", "主校区", 240, 16, 4, 8.4),
            ],
        )


def initialize():
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    for attempt in range(20):
        try:
            with connect() as db:
                db.execute("SELECT pg_advisory_xact_lock(71701)")
                db.execute(schema)
                seeded = db.execute(
                    """
                    INSERT INTO users (id,name,phone,role) VALUES
                        ('demo-passenger','张同学','13800000001','passenger')
                    ON CONFLICT DO NOTHING
                    RETURNING id
                    """
                ).fetchone()
                if seeded:
                    db.execute(
                        """
                        INSERT INTO users (id,name,phone,role) VALUES
                            ('demo-driver','王师傅','13800000002','driver'),
                            ('demo-admin','李管理员','13800000003','admin'),
                            ('second-driver','赵师傅','13800000004','driver');
                        INSERT INTO vehicles (id,plate_no,model,seat_count,status) VALUES
                            ('bus-001','校A·2036','校车',32,'idle'),
                            ('bus-002','校A·3091','校车',36,'idle'),
                            ('bus-003','校A·4168','小巴',18,'idle');
                        INSERT INTO drivers (id,license_no,vehicle_id) VALUES
                            ('demo-driver','A1-DEMO-001','bus-001'),
                            ('second-driver','A1-DEMO-002','bus-002');
                        """
                    )
                    add_demo_departures(db)
            return
        except psycopg.OperationalError:
            if attempt == 19:
                raise
            time.sleep(1)


if __name__ == "__main__":
    # Start a fresh set of demo departures without deleting existing records.
    with connect() as database:
        database.execute("SELECT pg_advisory_xact_lock(71701)")
        add_demo_departures(database)
