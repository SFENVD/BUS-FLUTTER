CREATE TABLE IF NOT EXISTS users (
    id text PRIMARY KEY,
    name text NOT NULL,
    phone text NOT NULL UNIQUE,
    role text NOT NULL CHECK (role IN ('passenger', 'driver', 'admin')),
    credit_score integer NOT NULL DEFAULT 96 CHECK (credit_score BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS sessions (
    token text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '12 hours'
);

CREATE TABLE IF NOT EXISTS vehicles (
    id text PRIMARY KEY,
    plate_no text NOT NULL UNIQUE,
    model text NOT NULL,
    seat_count integer NOT NULL CHECK (seat_count > 0),
    status text NOT NULL CHECK (status IN ('idle', 'running', 'maintenance'))
);

CREATE TABLE IF NOT EXISTS drivers (
    id text PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    license_no text NOT NULL,
    vehicle_id text UNIQUE REFERENCES vehicles(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS trips (
    id text PRIMARY KEY,
    route_name text NOT NULL,
    origin text NOT NULL,
    destination text NOT NULL,
    departure_time timestamptz NOT NULL,
    total_seats integer NOT NULL CHECK (total_seats > 0),
    fare double precision NOT NULL CHECK (fare >= 0),
    distance_km double precision NOT NULL,
    status text NOT NULL DEFAULT 'scheduled'
        CHECK (status IN ('scheduled', 'running', 'completed', 'cancelled')),
    vehicle_id text REFERENCES vehicles(id),
    driver_id text REFERENCES drivers(id),
    started_at timestamptz,
    completed_at timestamptz,
    CHECK ((vehicle_id IS NULL) = (driver_id IS NULL))
);

CREATE UNIQUE INDEX IF NOT EXISTS trips_busy_vehicle ON trips(vehicle_id)
    WHERE status IN ('scheduled', 'running');
CREATE UNIQUE INDEX IF NOT EXISTS trips_busy_driver ON trips(driver_id)
    WHERE status IN ('scheduled', 'running');

CREATE TABLE IF NOT EXISTS bookings (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id),
    trip_id text NOT NULL REFERENCES trips(id),
    seat_no integer NOT NULL CHECK (seat_no > 0),
    fare double precision NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'completed', 'cancelled')),
    payment_status text NOT NULL DEFAULT 'unpaid'
        CHECK (payment_status IN ('unpaid', 'paid', 'refunded')),
    payment_method text CHECK (payment_method IN ('wechat', 'alipay')),
    created_at timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    credit_penalty integer NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS bookings_active_seat ON bookings(trip_id, seat_no)
    WHERE status = 'pending';
CREATE UNIQUE INDEX IF NOT EXISTS bookings_active_user ON bookings(trip_id, user_id)
    WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS dispatch_plans (
    id text PRIMARY KEY,
    trip_id text NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    vehicle_id text NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
    driver_id text NOT NULL REFERENCES drivers(id) ON DELETE CASCADE,
    passenger_count integer NOT NULL,
    is_ai_generated boolean NOT NULL,
    is_confirmed boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS dispatch_plans_pending_trip
    ON dispatch_plans(trip_id) WHERE NOT is_confirmed;

CREATE TABLE IF NOT EXISTS locations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id text NOT NULL REFERENCES trips(id),
    lat double precision NOT NULL,
    lng double precision NOT NULL,
    speed double precision NOT NULL,
    reported_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS locations_trip_latest ON locations(trip_id, id DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id),
    title text NOT NULL,
    message text NOT NULL,
    type text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    is_read boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS notifications_user_latest
    ON notifications(user_id, created_at DESC);
