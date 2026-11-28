from datetime import datetime

from fastapi import HTTPException

from store import active_bookings, is_bookable, new_id, now
from views import pending_demands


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


def notify(data, user_id, title, message, kind):
    data["notifications"].append(dict(
        id=new_id(), userId=user_id, title=title, message=message, type=kind,
        createdAt=now().isoformat(), isRead=False,
    ))


def book(data, user, body):
    trip_id = text(body, "tripId")
    trip = data["trips"].get(trip_id)
    require(is_bookable(trip, now().isoformat()), "该车次已停止预约")
    seat = integer(body, "seatNo", trip["totalSeats"])
    conflict = any(
        booking["userId"] == user["id"] or booking["seatNo"] == seat
        for booking in active_bookings(data, trip_id)
    )
    require(not conflict, "此车次已预约或座位已被占用，请刷新后选择")

    booking_id = new_id()
    data["bookings"][booking_id] = dict(
        id=booking_id, userId=user["id"], tripId=trip_id, seatNo=seat, fare=trip["fare"],
        status="pending", paymentStatus="unpaid", paymentMethod=None,
        createdAt=now().isoformat(), cancelledAt=None, creditPenalty=0,
    )
    notify(data, user["id"], "预约成功", f"{trip['routeName']} · {seat} 座", "booking")
    return "预约成功，订单已生成"


def open_booking(data, user, body):
    booking = data["bookings"].get(text(body, "bookingId"))
    require(
        booking and booking["userId"] == user["id"] and booking["status"] == "pending",
        "该车次已停止办理此预约",
    )
    trip = data["trips"][booking["tripId"]]
    require(is_bookable(trip, now().isoformat()), "该车次已停止办理此预约")
    return booking, trip


def pay(data, user, body):
    booking, trip = open_booking(data, user, body)
    require(booking["paymentStatus"] == "unpaid", "该预约已经支付")
    method = text(body, "method")
    require(method in ("wechat", "alipay"), "请选择支付方式", 400)
    booking.update(paymentStatus="paid", paymentMethod=method)
    notify(data, user["id"], "模拟支付成功", trip["routeName"], "payment")
    return "模拟支付成功"


def cancel(data, user, body):
    booking, trip = open_booking(data, user, body)
    cancelled = now()
    minutes = int((datetime.fromisoformat(trip["departureTime"]) - cancelled).total_seconds() / 60)
    penalty = 5 if minutes <= 120 else 2
    booking.update(status="cancelled", cancelledAt=cancelled.isoformat(), creditPenalty=penalty)
    if booking["paymentStatus"] == "paid":
        booking["paymentStatus"] = "refunded"
    user["creditScore"] = max(user["creditScore"] - penalty, 0)
    message = f"预约已取消，扣减信用分 {penalty} 分"
    notify(data, user["id"], "预约已取消", f"{trip['routeName']} · {message}", "credit")
    return message


def mark_read(data, user, _):
    for notification in data["notifications"]:
        if notification["userId"] == user["id"]:
            notification["isRead"] = True
    return "通知已读"


def save_vehicle(data, _, body):
    vehicles = data["vehicles"]
    vehicle_id = text(body, "id") if body.get("id") else new_id()
    plate, model = text(body, "plateNo"), text(body, "model")
    seats, status = integer(body, "seatCount", 300), text(body, "status")
    require(status in ("idle", "maintenance"), "车辆运行状态由调度和任务自动更新", 400)
    if body.get("id"):
        current = vehicles.get(vehicle_id)
        require(current and current["status"] != "running", "车辆不存在或正在执行调度")
    require(
        all(row["plateNo"] != plate or row["id"] == vehicle_id for row in vehicles.values()),
        "车牌已被使用",
    )
    vehicles[vehicle_id] = dict(id=vehicle_id, plateNo=plate, model=model, seatCount=seats, status=status)
    return "车辆已保存"


def delete_vehicle(data, _, body):
    vehicle_id = text(body, "id")
    vehicle = data["vehicles"].get(vehicle_id)
    require(
        vehicle and vehicle["status"] != "running"
        and all(trip["vehicleId"] != vehicle_id for trip in data["trips"].values()),
        "只能删除未关联车次的车辆",
    )
    del data["vehicles"][vehicle_id]
    for user in data["users"].values():
        if user.get("boundVehicleId") == vehicle_id:
            user["boundVehicleId"] = None
    data["plans"] = {
        key: plan for key, plan in data["plans"].items() if plan["vehicleId"] != vehicle_id
    }
    return "车辆已删除"


def driver_busy(data, driver_id):
    return any(
        trip["driverId"] == driver_id and trip["status"] in ("scheduled", "running")
        for trip in data["trips"].values()
    )


def save_driver(data, _, body):
    users = data["users"]
    name, phone, license_no = (text(body, key) for key in ("name", "phone", "licenseNo"))
    require(len(phone) == 11 and phone.isascii() and phone.isdigit(), "请输入 11 位手机号", 400)
    vehicle_id = text(body, "vehicleId") if body.get("vehicleId") else None
    if body.get("id"):
        driver_id = text(body, "id")
        user = users.get(driver_id)
        require(user and user["role"] == "driver" and not driver_busy(data, driver_id), "司机不存在或已被调度")
    else:
        driver_id = new_id()
        user = dict(id=driver_id, role="driver", creditScore=96)
    require(all(row["phone"] != phone or row["id"] == driver_id for row in users.values()), "手机号已被使用")
    if vehicle_id:
        vehicle = data["vehicles"].get(vehicle_id)
        require(vehicle and vehicle["status"] == "idle", "请选择空闲车辆")
        require(
            all(row.get("boundVehicleId") != vehicle_id or row["id"] == driver_id for row in users.values()),
            "车辆已绑定其他司机",
        )
    user.update(name=name, phone=phone, licenseNo=license_no, boundVehicleId=vehicle_id)
    users[driver_id] = user
    return "司机已保存"


def delete_driver(data, _, body):
    driver_id = text(body, "id")
    user = data["users"].get(driver_id)
    require(
        user and user["role"] == "driver"
        and all(trip["driverId"] != driver_id for trip in data["trips"].values()),
        "只能删除未关联车次的司机",
    )
    del data["users"][driver_id]
    data["sessions"] = {
        key: session for key, session in data["sessions"].items() if session["userId"] != driver_id
    }
    data["plans"] = {
        key: plan for key, plan in data["plans"].items() if plan["driverId"] != driver_id
    }
    return "司机已删除"


def assignment(data, trip_id, vehicle_id, driver_id, *, ai=False):
    trip = data["trips"].get(trip_id)
    require(is_bookable(trip, now().isoformat()) and trip["vehicleId"] is None, "车次已分配或已过期")
    vehicle = data["vehicles"].get(vehicle_id)
    driver = data["users"].get(driver_id)
    require(
        vehicle and vehicle["status"] == "idle" and driver and driver["role"] == "driver"
        and not driver_busy(data, driver_id),
        "车辆或司机不可用",
    )
    bound_vehicle = driver["boundVehicleId"]
    require(
        (bound_vehicle == vehicle_id or (not ai and bound_vehicle is None))
        and all(row.get("boundVehicleId") != vehicle_id or row["id"] == driver_id
                for row in data["users"].values()),
        "车辆与司机绑定不匹配",
    )
    require(vehicle["seatCount"] >= trip["totalSeats"], "车辆座位数低于车次售座容量")
    return len(active_bookings(data, trip_id))


def insert_plan(data, trip_id, vehicle_id, driver_id, passenger_count, *, ai):
    plans = data["plans"]
    for key in tuple(plans):
        if plans[key]["tripId"] == trip_id and not plans[key]["isConfirmed"]:
            del plans[key]
    plan_id = new_id()
    plans[plan_id] = dict(
        id=plan_id, tripId=trip_id, vehicleId=vehicle_id, driverId=driver_id,
        passengerCount=passenger_count, isAiGenerated=ai, isConfirmed=False,
    )


def manual_plan(data, _, body):
    trip_id, vehicle_id, driver_id = (text(body, key) for key in ("tripId", "vehicleId", "driverId"))
    count = assignment(data, trip_id, vehicle_id, driver_id)
    insert_plan(data, trip_id, vehicle_id, driver_id, count, ai=False)
    return "调度方案已生成"


def confirm_plan(data, _, body):
    plan = data["plans"].get(text(body, "id"))
    require(plan and not plan["isConfirmed"], "待确认方案不存在")
    trip_id, vehicle_id, driver_id = (plan[key] for key in ("tripId", "vehicleId", "driverId"))
    count = assignment(data, trip_id, vehicle_id, driver_id, ai=plan["isAiGenerated"])
    require(count == plan["passengerCount"], "预约人数已变化，请重新生成方案")
    data["users"][driver_id]["boundVehicleId"] = vehicle_id
    data["trips"][trip_id].update(vehicleId=vehicle_id, driverId=driver_id)
    data["vehicles"][vehicle_id]["status"] = "running"
    plan["isConfirmed"] = True
    return "调度已生效，司机可以查看任务"


def ai_input(data):
    demands = [demand for demand in pending_demands(data) if demand["passengerCount"]]
    require(demands, "请先为待调度车次创建乘客预约")
    candidates = []
    for user in data["users"].values():
        vehicle = data["vehicles"].get(user.get("boundVehicleId"))
        if vehicle and vehicle["status"] == "idle" and not driver_busy(data, user["id"]):
            candidates.append(dict(driverId=user["id"], vehicleId=vehicle["id"], seatCount=vehicle["seatCount"]))
    require(candidates, "没有空闲且已绑定司机的车辆")
    return [
        dict(
            tripId=row["id"], departureTime=row["departureTime"],
            passengerCount=row["passengerCount"], requiredSeats=row["requiredSeats"],
        )
        for row in demands
    ], candidates


def save_ai_plans(data, answer, demands, candidates):
    demand_by_id = {item["tripId"]: item for item in demands}
    permitted_pairs = {(item["vehicleId"], item["driverId"]) for item in candidates}
    trips, vehicles, drivers = set(), set(), set()
    plans = []
    for item in answer:
        trip_id, vehicle_id, driver_id = (item[key] for key in ("tripId", "vehicleId", "driverId"))
        require(
            trip_id in demand_by_id and (vehicle_id, driver_id) in permitted_pairs
            and trip_id not in trips and vehicle_id not in vehicles and driver_id not in drivers,
            "DeepSeek 返回了未知或重复的车次、车辆或司机", 502,
        )
        count = assignment(data, trip_id, vehicle_id, driver_id, ai=True)
        require(count == demand_by_id[trip_id]["passengerCount"], "预约人数已变化，请重新生成方案")
        trips.add(trip_id)
        vehicles.add(vehicle_id)
        drivers.add(driver_id)
        plans.append((trip_id, vehicle_id, driver_id, count))
    require(plans, "DeepSeek 未找到可分配的车次")
    data["plans"] = {
        key: plan for key, plan in data["plans"].items()
        if plan["isConfirmed"] or not plan["isAiGenerated"]
    }
    for trip_id, vehicle_id, driver_id, count in plans:
        insert_plan(data, trip_id, vehicle_id, driver_id, count, ai=True)
    return f"DeepSeek 已生成 {len(plans)} 条待确认方案"


def record_position(data, trip_id):
    last = next((row for row in reversed(data["locations"]) if row["tripId"] == trip_id), None)
    lat, lng = (last["lat"] + 0.0018, last["lng"] + 0.0012) if last else (31.2304, 121.4737)
    data["locations"].append(dict(tripId=trip_id, lat=lat, lng=lng, speed=24, timestamp=now().isoformat()))


def start_trip(data, user, body):
    trip = data["trips"].get(text(body, "id"))
    require(
        trip and trip["driverId"] == user["id"] and trip["status"] == "scheduled",
        "该任务无法开始",
    )
    trip.update(status="running", startedAt=now().isoformat())
    record_position(data, trip["id"])
    return "已开始任务"


def running_trip(data, user):
    trip = next(
        (row for row in data["trips"].values()
         if row["driverId"] == user["id"] and row["status"] == "running"),
        None,
    )
    require(trip, "当前没有进行中任务")
    return trip


def complete_trip(data, user, _):
    trip = running_trip(data, user)
    trip.update(status="completed", completedAt=now().isoformat())
    data["vehicles"][trip["vehicleId"]]["status"] = "idle"
    for booking in active_bookings(data, trip["id"]):
        booking["status"] = "completed"
    return "任务已完成"


def simulate_location(data, user, _):
    record_position(data, running_trip(data, user)["id"])
    return "模拟位置已上报"
