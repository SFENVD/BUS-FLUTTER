from datetime import datetime, timezone

from fastapi import HTTPException

from db import new_id, notify
from views import BOOKINGS_COUNT, pending_demands


def require(condition, detail, status=409):
    if not condition:
        raise HTTPException(status, detail)


def text(body, key):
    value = body.get(key)
    require(isinstance(value, str) and value.strip(), f"请填写 {key}", 400)
    return value.strip()


def integer(body, key, maximum):
    value = body.get(key)
    require(type(value) is int and 1 <= value <= maximum, f"{key} 的数值无效", 400)
    return value


def book(db, user, body):
    trip_id = text(body, "tripId")
    trip = db.execute(
        "SELECT * FROM trips WHERE id = %s AND status = 'scheduled' AND departure_time > now()",
        (trip_id,),
    ).fetchone()
    require(trip, "该车次已停止预约")
    seat = integer(body, "seatNo", trip["total_seats"])
    conflict = db.execute(
        "SELECT user_id FROM bookings WHERE trip_id = %s AND status = 'pending' "
        "AND (user_id = %s OR seat_no = %s)",
        (trip_id, user["id"], seat),
    ).fetchone()
    require(not conflict, "此车次已预约或座位已被占用，请刷新后选择")
    db.execute(
        "INSERT INTO bookings (id, user_id, trip_id, seat_no, fare) VALUES (%s,%s,%s,%s,%s)",
        (new_id(), user["id"], trip_id, seat, trip["fare"]),
    )
    notify(db, user["id"], "预约成功", f"{trip['route_name']} · {seat} 座", "booking")
    return "预约成功，订单已生成"


def open_booking(db, user, body):
    booking = db.execute(
        """
        SELECT b.*, t.departure_time, t.route_name, t.status AS trip_status
        FROM bookings b JOIN trips t ON b.trip_id = t.id
        WHERE b.id = %s AND b.user_id = %s
        """,
        (text(body, "bookingId"), user["id"]),
    ).fetchone()
    require(booking and booking["status"] == "pending"
            and booking["trip_status"] == "scheduled"
            and booking["departure_time"] > datetime.now(timezone.utc),
            "该车次已停止办理此预约")
    return booking


def pay(db, user, body):
    booking = open_booking(db, user, body)
    require(booking["payment_status"] == "unpaid", "该预约已经支付")
    method = text(body, "method")
    require(method in ("wechat", "alipay"), "请选择支付方式", 400)
    db.execute(
        "UPDATE bookings SET payment_status = 'paid', payment_method = %s WHERE id = %s",
        (method, booking["id"]),
    )
    notify(db, user["id"], "模拟支付成功", booking["route_name"], "payment")
    return "模拟支付成功"


def cancel(db, user, body):
    booking = open_booking(db, user, body)
    minutes = int((booking["departure_time"] - datetime.now(timezone.utc)).total_seconds() / 60)
    penalty = 5 if minutes <= 120 else 2
    db.execute(
        """
        UPDATE bookings SET status = 'cancelled', cancelled_at = now(), credit_penalty = %s,
                            payment_status = CASE WHEN payment_status = 'paid'
                                THEN 'refunded' ELSE payment_status END
        WHERE id = %s
        """,
        (penalty, booking["id"]),
    )
    db.execute("UPDATE users SET credit_score = greatest(credit_score - %s, 0) WHERE id = %s",
               (penalty, user["id"]))
    message = f"预约已取消，扣减信用分 {penalty} 分"
    notify(db, user["id"], "预约已取消", f"{booking['route_name']} · {message}", "credit")
    return message


def mark_read(db, user, _):
    db.execute("UPDATE notifications SET is_read = true WHERE user_id = %s AND NOT is_read",
               (user["id"],))
    return "通知已读"


def save_vehicle(db, _, body):
    vehicle_id = body.get("id")
    plate = text(body, "plateNo")
    model = text(body, "model")
    seats = integer(body, "seatCount", 300)
    status = text(body, "status")
    require(status in ("idle", "maintenance"), "车辆运行状态由调度和任务自动更新", 400)
    if vehicle_id:
        saved = db.execute(
            "UPDATE vehicles SET plate_no=%s, model=%s, seat_count=%s, status=%s "
            "WHERE id=%s AND status <> 'running'",
            (plate, model, seats, status, vehicle_id),
        )
        require(saved.rowcount, "车辆不存在或正在执行调度")
    else:
        db.execute("INSERT INTO vehicles VALUES (%s,%s,%s,%s,%s)",
                   (new_id(), plate, model, seats, status))
    return "车辆已保存"


def delete_vehicle(db, _, body):
    result = db.execute(
        "DELETE FROM vehicles v WHERE id = %s AND status <> 'running' "
        "AND NOT EXISTS (SELECT 1 FROM trips t WHERE t.vehicle_id = v.id)",
        (text(body, "id"),),
    )
    require(result.rowcount, "只能删除未关联车次的车辆")
    return "车辆已删除"


def save_driver(db, _, body):
    driver_id = body.get("id")
    vehicle_id = body.get("vehicleId")
    name, phone, license_no = (text(body, key) for key in ("name", "phone", "licenseNo"))
    require(len(phone) == 11 and phone.isascii() and phone.isdigit(), "请输入 11 位手机号", 400)
    if vehicle_id:
        vehicle = db.execute("SELECT status FROM vehicles WHERE id=%s", (vehicle_id,)).fetchone()
        require(vehicle and vehicle["status"] == "idle", "请选择空闲车辆")
    if driver_id:
        current = db.execute(
            """
            SELECT d.id FROM drivers d WHERE d.id = %s AND NOT EXISTS (
                SELECT 1 FROM trips t WHERE t.driver_id = d.id AND t.status IN ('scheduled','running')
            )
            """,
            (driver_id,),
        ).fetchone()
        require(current, "司机不存在或已被调度")
        db.execute("UPDATE users SET name=%s, phone=%s WHERE id=%s", (name, phone, driver_id))
        db.execute("UPDATE drivers SET license_no=%s, vehicle_id=%s WHERE id=%s",
                   (license_no, vehicle_id, driver_id))
    else:
        driver_id = new_id()
        db.execute("INSERT INTO users (id,name,phone,role) VALUES (%s,%s,%s,'driver')",
                   (driver_id, name, phone))
        db.execute("INSERT INTO drivers (id,license_no,vehicle_id) VALUES (%s,%s,%s)",
                   (driver_id, license_no, vehicle_id))
    return "司机已保存"


def delete_driver(db, _, body):
    deleted = db.execute(
        "DELETE FROM users u WHERE id = %s AND role = 'driver' "
        "AND NOT EXISTS (SELECT 1 FROM trips t WHERE t.driver_id = u.id)",
        (text(body, "id"),),
    )
    require(deleted.rowcount, "只能删除未关联车次的司机")
    return "司机已删除"


def assignment(db, trip_id, vehicle_id, driver_id, ai=False):
    trip = db.execute(
        f"""
        SELECT t.*, ({BOOKINGS_COUNT}) AS passenger_count
        FROM trips t WHERE t.id = %s AND t.status = 'scheduled'
          AND t.vehicle_id IS NULL AND t.departure_time > now()
        """,
        (trip_id,),
    ).fetchone()
    require(trip, "车次已分配或已过期")
    pair = db.execute(
        """
        SELECT v.seat_count, d.vehicle_id FROM vehicles v CROSS JOIN drivers d
        WHERE v.id = %s AND d.id = %s AND v.status = 'idle'
          AND (d.vehicle_id IS NULL OR d.vehicle_id = v.id)
          AND NOT EXISTS (SELECT 1 FROM drivers x WHERE x.vehicle_id = v.id AND x.id <> d.id)
          AND NOT EXISTS (
              SELECT 1 FROM trips t
              WHERE t.driver_id = d.id AND t.status IN ('scheduled','running')
          )
        """,
        (vehicle_id, driver_id),
    ).fetchone()
    require(pair and (not ai or pair["vehicle_id"] == vehicle_id), "车辆或司机不可用")
    require(pair["seat_count"] >= trip["total_seats"], "车辆座位数低于车次售座容量")
    return trip


def insert_plan(db, trip, vehicle_id, driver_id, ai):
    db.execute("DELETE FROM dispatch_plans WHERE trip_id = %s AND NOT is_confirmed", (trip["id"],))
    db.execute(
        """
        INSERT INTO dispatch_plans
            (id,trip_id,vehicle_id,driver_id,passenger_count,is_ai_generated)
        VALUES (%s,%s,%s,%s,%s,%s)
        """,
        (new_id(), trip["id"], vehicle_id, driver_id, trip["passenger_count"], ai),
    )


def manual_plan(db, _, body):
    vehicle_id, driver_id = text(body, "vehicleId"), text(body, "driverId")
    trip = assignment(db, text(body, "tripId"), vehicle_id, driver_id)
    insert_plan(db, trip, vehicle_id, driver_id, False)
    return "调度方案已生成"


def confirm_plan(db, _, body):
    plan = db.execute(
        "SELECT * FROM dispatch_plans WHERE id = %s AND NOT is_confirmed",
        (text(body, "id"),),
    ).fetchone()
    require(plan, "待确认方案不存在")
    vehicle_id, driver_id = plan["vehicle_id"], plan["driver_id"]
    trip = assignment(db, plan["trip_id"], vehicle_id, driver_id, plan["is_ai_generated"])
    require(trip["passenger_count"] == plan["passenger_count"], "预约人数已变化，请重新生成方案")
    db.execute("UPDATE drivers SET vehicle_id = %s WHERE id = %s", (vehicle_id, driver_id))
    db.execute("UPDATE trips SET vehicle_id = %s, driver_id = %s WHERE id = %s",
               (vehicle_id, driver_id, trip["id"]))
    db.execute("UPDATE vehicles SET status = 'running' WHERE id = %s", (vehicle_id,))
    db.execute("UPDATE dispatch_plans SET is_confirmed = true WHERE id = %s", (plan["id"],))
    return "调度已生效，司机可以查看任务"


def ai_input(db):
    demands = pending_demands(db, min_passengers=1)
    candidates = db.execute(
        """
        SELECT d.id AS "driverId", v.id AS "vehicleId", v.seat_count AS "seatCount"
        FROM vehicles v JOIN drivers d ON d.vehicle_id = v.id
        WHERE v.status = 'idle' AND NOT EXISTS (
            SELECT 1 FROM trips t WHERE t.driver_id = d.id AND t.status IN ('scheduled','running')
        )
        ORDER BY v.id
        """
    ).fetchall()
    require(demands, "请先为待调度车次创建乘客预约")
    require(candidates, "没有空闲且已绑定司机的车辆")
    return [
        {
            "tripId": demand["id"],
            "departureTime": demand["departureTime"].isoformat(),
            "passengerCount": demand["passengerCount"],
            "requiredSeats": demand["requiredSeats"],
        }
        for demand in demands
    ], candidates


def save_ai_plans(db, answer, demands, candidates):
    demand_by_id = {item["tripId"]: item for item in demands}
    permitted_pairs = {(item["vehicleId"], item["driverId"]) for item in candidates}
    used_trips, used_vehicles, used_drivers = set(), set(), set()
    plans = []
    for item in answer:
        trip_id, vehicle_id, driver_id = (item[key] for key in ("tripId", "vehicleId", "driverId"))
        require(trip_id in demand_by_id and (vehicle_id, driver_id) in permitted_pairs
                and trip_id not in used_trips and vehicle_id not in used_vehicles
                and driver_id not in used_drivers, "DeepSeek 返回了未知或重复的车次、车辆或司机", 502)
        trip = assignment(db, trip_id, vehicle_id, driver_id, ai=True)
        require(trip["passenger_count"] == demand_by_id[trip_id]["passengerCount"],
                "预约人数已变化，请重新生成方案")
        used_trips.add(trip_id)
        used_vehicles.add(vehicle_id)
        used_drivers.add(driver_id)
        plans.append((trip, vehicle_id, driver_id))
    require(plans, "DeepSeek 未找到可分配的车次")
    db.execute("DELETE FROM dispatch_plans WHERE is_ai_generated AND NOT is_confirmed")
    for trip, vehicle_id, driver_id in plans:
        insert_plan(db, trip, vehicle_id, driver_id, True)
    return f"DeepSeek 已生成 {len(plans)} 条待确认方案"


def record_position(db, trip_id):
    last = db.execute("SELECT lat,lng FROM locations WHERE trip_id = %s ORDER BY id DESC LIMIT 1",
                      (trip_id,)).fetchone()
    lat, lng = (last["lat"] + 0.0018, last["lng"] + 0.0012) if last else (31.2304, 121.4737)
    db.execute("INSERT INTO locations (trip_id,lat,lng,speed) VALUES (%s,%s,%s,24)",
               (trip_id, lat, lng))


def start_trip(db, user, body):
    trip = db.execute(
        "UPDATE trips SET status='running', started_at=now() "
        "WHERE id=%s AND driver_id=%s AND status='scheduled' RETURNING id",
        (text(body, "id"), user["id"]),
    ).fetchone()
    require(trip, "该任务无法开始")
    record_position(db, trip["id"])
    return "已开始任务"


def complete_trip(db, user, _):
    trip = db.execute(
        "UPDATE trips SET status='completed', completed_at=now() "
        "WHERE driver_id=%s AND status='running' RETURNING id, vehicle_id",
        (user["id"],),
    ).fetchone()
    require(trip, "当前没有进行中任务")
    db.execute("UPDATE vehicles SET status='idle' WHERE id=%s", (trip["vehicle_id"],))
    db.execute("UPDATE bookings SET status='completed' WHERE trip_id=%s AND status='pending'",
               (trip["id"],))
    return "任务已完成"


def simulate_location(db, user, _):
    trip = db.execute("SELECT id FROM trips WHERE driver_id=%s AND status='running'",
                      (user["id"],)).fetchone()
    require(trip, "当前没有进行中任务")
    record_position(db, trip["id"])
    return "模拟位置已上报"
