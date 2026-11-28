import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4


DATA_FILE = Path("/tmp/bus-flutter.json")
_lock = Lock()


def now():
    return datetime.now(timezone.utc)


def new_id():
    return uuid4().hex


def seed():
    users = {}
    for user_id, name, suffix, role in (
        ("demo-passenger", "张同学", "1", "passenger"),
        ("demo-driver", "王师傅", "2", "driver"),
        ("demo-admin", "李管理员", "3", "admin"),
        ("second-driver", "赵师傅", "4", "driver"),
    ):
        users[user_id] = dict(
            id=user_id, name=name, phone=f"1380000000{suffix}", role=role, creditScore=96,
        )
    users["demo-driver"].update(licenseNo="A1-DEMO-001", boundVehicleId="bus-001")
    users["second-driver"].update(licenseNo="A1-DEMO-002", boundVehicleId="bus-002")

    vehicles = {}
    for vehicle_id, plate, model, seats in (
        ("bus-001", "校A·2036", "校车", 32),
        ("bus-002", "校A·3091", "校车", 36),
        ("bus-003", "校A·4168", "小巴", 18),
    ):
        vehicles[vehicle_id] = dict(
            id=vehicle_id, plateNo=plate, model=model, seatCount=seats, status="idle",
        )

    trips = {}
    created = now()
    for route, origin, minutes, seats, fare, distance in (
        ("大学城早班线", "大学城东门", 90, 24, 6, 14.2),
        ("科技园通勤线", "科技园", 180, 32, 8, 19.5),
        ("校区环线", "南校区", 240, 16, 4, 8.4),
    ):
        trip_id = new_id()
        trips[trip_id] = dict(
            id=trip_id, routeName=route, origin=origin, destination="主校区",
            departureTime=(created + timedelta(minutes=minutes)).isoformat(),
            totalSeats=seats, fare=fare, distanceKm=distance, status="scheduled",
            vehicleId=None, driverId=None,
        )
    return dict(
        users=users, vehicles=vehicles, trips=trips, sessions={},
        bookings={}, plans={}, locations=[], notifications=[],
    )


def _write(data):
    pending = DATA_FILE.with_suffix(".tmp")
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    pending.replace(DATA_FILE)


def initialize():
    with _lock:
        if not DATA_FILE.exists():
            _write(seed())


@contextmanager
def store(*, write=False):
    # Uvicorn uses one worker. Serialize the full read–modify–write across threads.
    with _lock:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        yield data
        if write:
            _write(data)


def active_bookings(data, trip_id):
    return [
        booking for booking in data["bookings"].values()
        if booking["tripId"] == trip_id and booking["status"] == "pending"
    ]


def is_bookable(trip, cutoff):
    return (
        trip is not None
        and trip["status"] == "scheduled"
        and trip["departureTime"] > cutoff
    )
