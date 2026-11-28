from collections import defaultdict
from datetime import datetime, timedelta

from store import active_bookings, is_bookable, now


ROUTE_FIELDS = ("id", "routeName", "origin", "destination", "departureTime")


def public_user(user):
    return {key: user[key] for key in ("id", "name", "phone", "role", "creditScore")}


def ordered_trips(data):
    return sorted(data["trips"].values(), key=lambda trip: trip["departureTime"])


def passenger_workspace(data, user_id):
    bookings = [row for row in reversed(data["bookings"].values()) if row["userId"] == user_id]
    booked_trips = {row["tripId"] for row in bookings}
    cutoff = now().isoformat()
    return {
        "trips": [
            {
                **{key: trip[key] for key in (*ROUTE_FIELDS, "totalSeats", "fare", "status")},
                "occupiedSeats": sorted(row["seatNo"] for row in active_bookings(data, trip["id"])),
            }
            for trip in ordered_trips(data) if trip["id"] in booked_trips or is_bookable(trip, cutoff)
        ],
        "bookings": bookings,
        "notifications": [
            row for row in reversed(data["notifications"]) if row["userId"] == user_id
        ][:200],
    }


def passengers_for_trip(data, trip):
    passengers = [
        {
            "name": data["users"][row["userId"]]["name"],
            "phoneSuffix": data["users"][row["userId"]]["phone"][-4:],
            "pickupPoint": trip["origin"],
            "seatNo": row["seatNo"],
        }
        for row in data["bookings"].values()
        if row["tripId"] == trip["id"] and row["status"] != "cancelled"
    ]
    return sorted(passengers, key=lambda row: row["seatNo"])


def driver_workspace(data, user_id):
    tasks = [
        {
            **{key: trip[key] for key in (*ROUTE_FIELDS, "vehicleId", "driverId", "distanceKm")},
            "tripNo": trip["id"][:8],
            "plateNo": data["vehicles"][trip["vehicleId"]]["plateNo"],
            "status": "pending" if trip["status"] == "scheduled" else trip["status"],
            "passengers": passengers_for_trip(data, trip),
        }
        for trip in ordered_trips(data) if trip["driverId"] == user_id and trip["status"] != "cancelled"
    ]
    trips = {task["id"]: task for task in tasks}
    return {
        "tasks": tasks,
        "activeTaskId": next((row["id"] for row in tasks if row["status"] == "running"), None),
        "locations": [
            {**row, "vehicleId": trips[row["tripId"]]["vehicleId"]}
            for row in reversed(data["locations"]) if row["tripId"] in trips
        ][:200],
        "stats": driver_stats(completed_trips(data, user_id)),
    }


def pending_demands(data):
    cutoff = now().isoformat()
    return [
        {
            **{key: trip[key] for key in ROUTE_FIELDS},
            "requiredSeats": trip["totalSeats"],
            "passengerCount": len(active_bookings(data, trip["id"])),
            "status": "pending",
        }
        for trip in ordered_trips(data) if trip["vehicleId"] is None and is_bookable(trip, cutoff)
    ]


def visible_plans(data):
    cutoff = now().isoformat()
    plans = []
    for plan in reversed(data["plans"].values()):
        trip = data["trips"][plan["tripId"]]
        if plan["isConfirmed"] or trip["departureTime"] > cutoff:
            seats = data["vehicles"][plan["vehicleId"]]["seatCount"]
            plans.append({
                **plan,
                "demandId": trip["id"],
                "routeName": trip["routeName"],
                "departureTime": trip["departureTime"],
                "loadRate": plan["passengerCount"] / seats,
            })
    return plans


def latest_vehicle_positions(data):
    positions = {}
    for row in reversed(data["locations"]):
        trip = data["trips"][row["tripId"]]
        vehicle_id = trip["vehicleId"]
        if trip["status"] == "running" and vehicle_id not in positions:
            positions[vehicle_id] = dict(
                vehicleId=vehicle_id, tripNo=trip["id"][:8], driverId=trip["driverId"],
                lat=row["lat"], lng=row["lng"], speed=row["speed"], updatedAt=row["timestamp"],
            )
    return list(positions.values())


def admin_workspace(data):
    return {
        "vehicles": sorted(data["vehicles"].values(), key=lambda row: row["plateNo"]),
        "drivers": sorted(
            (row for row in data["users"].values() if row["role"] == "driver"),
            key=lambda row: row["phone"],
        ),
        "demands": pending_demands(data),
        "plans": visible_plans(data),
        "locations": latest_vehicle_positions(data),
        "analytics": admin_stats(completed_trips(data)),
    }


def completed_trips(data, user_id=None):
    cutoff = (now() - timedelta(days=30)).isoformat()
    rows = []
    for trip in data["trips"].values():
        if trip["status"] != "completed" or trip["completedAt"] < cutoff:
            continue
        if user_id is not None and trip["driverId"] != user_id:
            continue
        passengers = [
            row for row in data["bookings"].values()
            if row["tripId"] == trip["id"] and row["status"] == "completed"
        ]
        rows.append({
            **trip,
            "completedAt": datetime.fromisoformat(trip["completedAt"]),
            "onTime": trip["startedAt"] <= trip["departureTime"],
            "passengers": len(passengers),
            "revenue": sum(row["fare"] for row in passengers if row["paymentStatus"] == "paid"),
        })
    return rows


def period_stats(trips):
    end = now()
    for period, label, days in (("day", "日", 1), ("week", "周", 7), ("month", "月", 30)):
        start = end - timedelta(days=days)
        yield period, label, start, [trip for trip in trips if trip["completedAt"] >= start]


def driver_stats(trips):
    return [
        {
            "period": label,
            "totalTrips": len(rows),
            "totalPassengers": sum(row["passengers"] for row in rows),
            "totalDistance": sum(row["distanceKm"] for row in rows),
            "onTimeRate": sum(row["onTime"] for row in rows) / len(rows) if rows else 0,
        }
        for _, label, _, rows in period_stats(trips)
    ]


def usage(rows):
    seats = sum(row["totalSeats"] for row in rows)
    return sum(row["passengers"] for row in rows) / seats if seats else 0


def admin_stats(trips):
    snapshots = []
    today = now().date()
    for period, _, start, rows in period_stats(trips):
        by_route = defaultdict(list)
        by_day = defaultdict(list)
        for row in rows:
            by_route[row["routeName"]].append(row)
            by_day[row["completedAt"].date()].append(row)
        days = sorted({start.date(), today} | by_day.keys())
        snapshots.append({
            "period": period,
            "totalPassengers": sum(row["passengers"] for row in rows),
            "totalRevenue": sum(row["revenue"] for row in rows),
            "vehicleUtilization": usage(rows),
            "trend": [
                {
                    "label": day.strftime("%m-%d"),
                    "passengers": sum(row["passengers"] for row in by_day[day]),
                    "revenue": sum(row["revenue"] for row in by_day[day]),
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
        })
    return snapshots
