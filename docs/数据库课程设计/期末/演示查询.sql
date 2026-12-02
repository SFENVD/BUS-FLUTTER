-- 第11组　校车预约与调度管理系统（PostgreSQL）
-- 在已由 server/db.py 初始化、完成一趟演示行程的课程库中整段执行。
-- psql 可用 -v ON_ERROR_STOP=1 -f 演示查询.sql。前三项以 demo-passenger、
-- demo-driver 或本月为例。可在对应 WHERE 中替换账号和起止日期。
-- 第 1–6 项共用只读快照。第 7 项单独开事务，最后回滚。
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL TIME ZONE 'Asia/Shanghai';

-- 1. 个人预约明细。按发车日筛选近30日到明日（开区间上界是后天零时）。
-- 车次未指派司机时也显示预约。退款后重订产生新的预约号。
SELECT b.id AS booking_id, passenger.name AS passenger, t.route_name,
       t.departure_time, b.seat_no, v.plate_no, driver_user.name AS driver,
       b.fare, b.status AS booking_status, b.payment_method, b.payment_status
FROM bookings AS b
JOIN users AS passenger ON passenger.id = b.user_id
JOIN trips AS t ON t.id = b.trip_id
LEFT JOIN vehicles AS v ON v.id = t.vehicle_id
LEFT JOIN drivers AS d ON d.id = t.driver_id
LEFT JOIN users AS driver_user ON driver_user.id = d.id
WHERE b.user_id = 'demo-passenger'
  AND t.departure_time >= current_date - 29
  AND t.departure_time < current_date + 2
ORDER BY t.departure_time, b.created_at, b.id;

-- 2. 当日司机任务和乘车名单。LEFT JOIN 保留尚无乘客的任务。
-- 换到跨日班次时，将两个 current_date 改为目标发车日期。
SELECT t.id AS trip_id, t.route_name, t.departure_time, v.plate_no,
       t.origin AS pickup, b.seat_no, u.name AS passenger,
       right(u.phone, 4) AS phone_last_four
FROM trips AS t
JOIN vehicles AS v ON v.id = t.vehicle_id
LEFT JOIN bookings AS b ON b.trip_id = t.id AND b.status <> 'cancelled'
LEFT JOIN users AS u ON u.id = b.user_id
WHERE t.driver_id = 'demo-driver' AND t.status <> 'cancelled'
  AND t.departure_time >= current_date
  AND t.departure_time < current_date + 1
ORDER BY t.departure_time, t.id, b.seat_no;

-- 3. 最近三个自然月，按发车月份及线路统计预约总数、取消数和留存票款。
-- 预约总数含取消，留存票款只累计当前 paid 的票价快照，无预约班次保留为 0。
-- 管理端运营收入另按完成时刻归集，且只计已完成预约。
SELECT date_trunc('month', t.departure_time)::date AS month_start, t.route_name,
       count(DISTINCT t.id) AS trips, count(b.id) AS bookings,
       count(b.id) FILTER (WHERE b.status = 'cancelled') AS cancellations,
       round(coalesce(sum(b.fare::numeric) FILTER (WHERE b.payment_status = 'paid'), 0), 2)
           AS retained_fare
FROM trips AS t
LEFT JOIN bookings AS b ON b.trip_id = t.id
WHERE t.departure_time >= date_trunc('month', current_date) - interval '2 months'
  AND t.departure_time < date_trunc('month', current_date) + interval '1 month'
GROUP BY month_start, t.route_name
ORDER BY month_start DESC, t.route_name;

-- 4. 本月热门线路前五。非取消预约数按乘车人次计，班次数统计该线路
-- 所有未撤销的班次（含空班）。并列时按线路名称排序。
SELECT t.route_name, count(b.id) AS passenger_journeys,
       count(DISTINCT t.id) AS trip_count
FROM trips AS t
LEFT JOIN bookings AS b ON b.trip_id = t.id AND b.status <> 'cancelled'
WHERE t.status <> 'cancelled'
  AND t.departure_time >= date_trunc('month', current_date)
  AND t.departure_time < date_trunc('month', current_date) + interval '1 month'
GROUP BY t.route_name
HAVING count(b.id) > 0
ORDER BY passenger_journeys DESC, t.route_name
LIMIT 5;

-- 5. 需核查的预约。系统允许发车时有未付预约，因此第一类提示需人工复核。
-- 第二类应随取消事务改为 refunded。正常演示可能返回 0 行。
SELECT b.id AS booking_id, u.name AS passenger, t.route_name, t.status AS trip_status,
       b.status AS booking_status, b.payment_status,
       CASE WHEN b.status = 'cancelled' THEN '已取消但仍为已付'
            ELSE '已发车但乘客未付' END AS reason
FROM bookings AS b
JOIN users AS u ON u.id = b.user_id
JOIN trips AS t ON t.id = b.trip_id
WHERE (t.status IN ('running', 'completed') AND b.status <> 'cancelled'
       AND b.payment_status = 'unpaid')
   OR (b.status = 'cancelled' AND b.payment_status = 'paid')
ORDER BY t.departure_time DESC, b.id;

-- 6. 取最近一条已上报位置的所属车次，检查按车次取最新坐标的实际计划。
-- 观察 Limit 之下是否使用 locations_trip_latest (trip_id, id DESC)。
-- 行数、统计信息和数据分布都会影响优化器所选路径。
EXPLAIN (ANALYZE, BUFFERS)
SELECT l.lat, l.lng, l.speed, l.reported_at
FROM locations AS l
WHERE l.trip_id = (SELECT trip_id FROM locations ORDER BY id DESC LIMIT 1)
ORDER BY l.id DESC
LIMIT 1;
COMMIT;

-- 7. 新增、修改、查询、删除一辆临时演示车。每个事务使用独立编号。
-- 在具有车辆表写权限的课程演示库中从 BEGIN 执行至 ROLLBACK。
BEGIN;
INSERT INTO vehicles (id, plate_no, model, seat_count, status)
VALUES ('course-demo-' || txid_current(), '演示-' || txid_current(), '小巴', 16, 'idle')
RETURNING id, model, seat_count, status;

UPDATE vehicles SET seat_count = 18
WHERE id = 'course-demo-' || txid_current()
RETURNING id, seat_count;

SELECT plate_no, model, seat_count, status FROM vehicles
WHERE id = 'course-demo-' || txid_current();

DELETE FROM vehicles WHERE id = 'course-demo-' || txid_current()
RETURNING id;
SELECT count(*) AS remaining_demo_vehicles FROM vehicles
WHERE id = 'course-demo-' || txid_current();
ROLLBACK;
