from collections import defaultdict
from datetime import datetime, timedelta, timezone


USER_FIELDS = 'id, name, phone, role, credit_score AS "creditScore"'
BOOKINGS_COUNT = """
    SELECT count(*) FROM bookings b WHERE b.trip_id = t.id AND b.status = 'pending'
"""


def passenger_workspace(db, user_id):
    return {
        "trips": db.execute(
            """
            SELECT t.id, t.route_name AS "routeName", t.origin, t.destination,
                   t.departure_time AS "departureTime", t.total_seats AS "totalSeats",
                   t.fare, t.status, ARRAY(
                       SELECT seat_no FROM bookings b
                       WHERE b.trip_id = t.id AND b.status = 'pending'
                       ORDER BY seat_no
                   ) AS "occupiedSeats"
            FROM trips t
            WHERE (t.status = 'scheduled' AND t.departure_time > now())
               OR EXISTS (SELECT 1 FROM bookings b WHERE b.trip_id = t.id AND b.user_id = %s)
            ORDER BY t.departure_time
            """,
            (user_id,),
        ).fetchall(),
        "bookings": db.execute(
            """
            SELECT id, user_id AS "userId", trip_id AS "tripId", seat_no AS "seatNo", fare,
                   status, payment_status AS "paymentStatus", payment_method AS "paymentMethod",
                   created_at AS "createdAt", cancelled_at AS "cancelledAt",
                   credit_penalty AS "creditPenalty"
            FROM bookings WHERE user_id = %s ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall(),
        "notifications": db.execute(
            """
            SELECT id, title, message, type, created_at AS "createdAt", is_read AS "isRead"
            FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 200
            """,
            (user_id,),
        ).fetchall(),
    }


def driver_workspace(db, user_id):
    tasks = db.execute(
        """
        SELECT t.id, left(t.id, 8) AS "tripNo", t.route_name AS "routeName", t.origin, t.destination,
               t.vehicle_id AS "vehicleId", t.driver_id AS "driverId", v.plate_no AS "plateNo",
               t.departure_time AS "departureTime", t.distance_km AS "distanceKm",
               CASE WHEN t.status = 'scheduled' THEN 'pending' ELSE t.status END AS status,
               coalesce(json_agg(json_build_object('name', u.name, 'phoneSuffix', right(u.phone, 4),
                   'pickupPoint', t.origin, 'seatNo', b.seat_no) ORDER BY b.seat_no)
                   FILTER (WHERE b.id IS NOT NULL), '[]') AS passengers
        FROM trips t JOIN vehicles v ON t.vehicle_id = v.id
        LEFT JOIN bookings b ON b.trip_id = t.id AND b.status <> 'cancelled'
        LEFT JOIN users u ON b.user_id = u.id
        WHERE t.driver_id = %s AND t.status <> 'cancelled'
        GROUP BY t.id, v.id ORDER BY t.departure_time
        """,
        (user_id,),
    ).fetchall()
    active = next((task["id"] for task in tasks if task["status"] == "running"), None)
    return {
        "tasks": tasks,
        "activeTaskId": active,
        "locations": db.execute(
            """
            SELECT t.vehicle_id AS "vehicleId", l.lat, l.lng, l.speed,
                   l.reported_at AS timestamp
            FROM locations l JOIN trips t ON l.trip_id = t.id
            WHERE t.driver_id = %s ORDER BY l.id DESC LIMIT 200
            """,
            (user_id,),
        ).fetchall(),
        "stats": driver_stats(completed_trips(db, user_id)),
    }


def pending_demands(db, min_passengers=0):
    return db.execute(
        f"""
        SELECT t.id, t.route_name AS "routeName", t.origin, t.destination,
               t.departure_time AS "departureTime", t.total_seats AS "requiredSeats",
               ({BOOKINGS_COUNT}) AS "passengerCount", 'pending' AS status
        FROM trips t
        WHERE t.status = 'scheduled' AND t.vehicle_id IS NULL AND t.departure_time > now()
          AND ({BOOKINGS_COUNT}) >= %s
        ORDER BY t.departure_time
        """,
        (min_passengers,),
    ).fetchall()


def admin_workspace(db):
    return {
        "vehicles": db.execute(
            'SELECT id, plate_no AS "plateNo", model, seat_count AS "seatCount", status '
            "FROM vehicles ORDER BY plate_no"
        ).fetchall(),
        "drivers": db.execute(
            'SELECT u.id, u.name, u.phone, d.license_no AS "licenseNo", d.vehicle_id AS "boundVehicleId" '
            "FROM drivers d JOIN users u ON d.id = u.id ORDER BY u.phone"
        ).fetchall(),
        "demands": pending_demands(db),
        "plans": db.execute(
            """
            SELECT p.id, t.id AS "demandId", t.route_name AS "routeName",
                   p.vehicle_id AS "vehicleId", p.driver_id AS "driverId",
                   p.passenger_count AS "passengerCount", t.departure_time AS "departureTime",
                   p.passenger_count::double precision / v.seat_count AS "loadRate",
                   p.is_ai_generated AS "isAiGenerated", p.is_confirmed AS "isConfirmed"
            FROM dispatch_plans p JOIN trips t ON p.trip_id = t.id
            JOIN vehicles v ON p.vehicle_id = v.id
            WHERE p.is_confirmed OR t.departure_time > now()
            ORDER BY p.created_at DESC
            """
        ).fetchall(),
        "locations": db.execute(
            """
            SELECT DISTINCT ON (t.vehicle_id) t.vehicle_id AS "vehicleId",
                   left(t.id, 8) AS "tripNo", t.driver_id AS "driverId", l.lat, l.lng, l.speed,
                   l.reported_at AS "updatedAt"
            FROM locations l JOIN trips t ON l.trip_id = t.id
            WHERE t.status = 'running'
            ORDER BY t.vehicle_id, l.id DESC
            """
        ).fetchall(),
        "analytics": admin_stats(completed_trips(db)),
    }


def completed_trips(db, user_id=None):
    query = """
        SELECT t.route_name, t.distance_km, t.total_seats, t.completed_at,
               (t.started_at <= t.departure_time) AS on_time,
               count(b.id) AS passengers,
               coalesce(sum(b.fare) FILTER (WHERE b.payment_status = 'paid'),0) AS revenue
        FROM trips t LEFT JOIN bookings b ON b.trip_id = t.id AND b.status = 'completed'
        WHERE t.status = 'completed' AND t.completed_at >= now() - interval '30 days'
    """
    if user_id:
        return db.execute(query + " AND t.driver_id = %s GROUP BY t.id", (user_id,)).fetchall()
    return db.execute(query + " GROUP BY t.id").fetchall()


def period_stats(trips):
    now = datetime.now(timezone.utc)
    for period, label, days in (("day", "日", 1), ("week", "周", 7), ("month", "月", 30)):
        start = now - timedelta(days=days)
        yield period, label, start, [trip for trip in trips if trip["completed_at"] >= start]


def driver_stats(trips):
    return [
        {
            "period": label,
            "totalTrips": len(rows),
            "totalPassengers": sum(row["passengers"] for row in rows),
            "totalDistance": sum(row["distance_km"] for row in rows),
            "onTimeRate": sum(bool(row["on_time"]) for row in rows) / len(rows) if rows else 0,
        }
        for _, label, _, rows in period_stats(trips)
    ]


def usage(rows):
    seats = sum(row["total_seats"] for row in rows)
    return sum(row["passengers"] for row in rows) / seats if seats else 0


def admin_stats(trips):
    snapshots = []
    for period, _, start, rows in period_stats(trips):
        by_route = defaultdict(list)
        for row in rows:
            by_route[row["route_name"]].append(row)
        days = sorted({start.date(), datetime.now(timezone.utc).date()}
                      | {row["completed_at"].date() for row in rows})
        snapshots.append(
            {
                "period": period,
                "totalPassengers": sum(row["passengers"] for row in rows),
                "totalRevenue": sum(row["revenue"] for row in rows),
                "vehicleUtilization": usage(rows),
                "trend": [
                    {
                        "label": day.strftime("%m-%d"),
                        "passengers": sum(row["passengers"] for row in rows
                                          if row["completed_at"].date() == day),
                        "revenue": sum(row["revenue"] for row in rows
                                       if row["completed_at"].date() == day),
                    }
                    for day in days
                ],
                "routeRanking": sorted(
                    (
                        {
                            "routeName": route,
                            "passengers": sum(row["passengers"] for row in route_rows),
                            "revenue": sum(row["revenue"] for row in route_rows),
                            "vehicleUtilization": usage(route_rows),
                        }
                        for route, route_rows in by_route.items()
                    ),
                    key=lambda row: -row["passengers"],
                ),
            }
        )
    return snapshots
