-- PowerMap Rwanda — local schema (no PostGIS required)
-- Uses built-in gen_random_uuid() (PostgreSQL 13+); no extension required.
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

DROP TABLE IF EXISTS notification_queue CASCADE;
DROP TABLE IF EXISTS engagement_logs CASCADE;
DROP TABLE IF EXISTS user_badges CASCADE;
DROP TABLE IF EXISTS badges CASCADE;
DROP TABLE IF EXISTS district_leaderboard CASCADE;
DROP TABLE IF EXISTS outage_tickets CASCADE;
DROP TABLE IF EXISTS sector_risk_scores CASCADE;
DROP TABLE IF EXISTS outage_clusters CASCADE;
DROP TABLE IF EXISTS outage_reports CASCADE;
DROP TABLE IF EXISTS synthetic_weather CASCADE;
DROP TABLE IF EXISTS historical_outages CASCADE;
DROP TABLE IF EXISTS reg_schedules CASCADE;
DROP TABLE IF EXISTS reg_stations CASCADE;
DROP TABLE IF EXISTS sectors CASCADE;
DROP TABLE IF EXISTS users CASCADE;

DROP TYPE IF EXISTS user_role CASCADE;
DROP TYPE IF EXISTS report_status CASCADE;
DROP TYPE IF EXISTS risk_level CASCADE;
DROP TYPE IF EXISTS station_type CASCADE;
DROP TYPE IF EXISTS ticket_status CASCADE;

CREATE TYPE user_role AS ENUM ('citizen', 'technician', 'admin');
CREATE TYPE report_status AS ENUM ('pending', 'verified', 'unverified', 'noise', 'closed');
CREATE TYPE risk_level AS ENUM ('low', 'medium', 'high', 'critical');
CREATE TYPE station_type AS ENUM ('generation', 'transmission', 'distribution');
CREATE TYPE ticket_status AS ENUM ('open', 'acknowledged', 'closed');

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_encrypted BYTEA NOT NULL,
    phone_hash VARCHAR(64) NOT NULL UNIQUE,
    display_name VARCHAR(100),
    district VARCHAR(100),
    home_latitude DOUBLE PRECISION,
    home_longitude DOUBLE PRECISION,
    role user_role NOT NULL DEFAULT 'citizen',
    language VARCHAR(5) DEFAULT 'en',
    points INTEGER DEFAULT 0,
    streak_days INTEGER DEFAULT 0,
    last_active_at TIMESTAMPTZ,
    push_token TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE sectors (
    id SERIAL PRIMARY KEY,
    sector_code VARCHAR(20) UNIQUE NOT NULL,
    sector_name VARCHAR(100) NOT NULL,
    district VARCHAR(100) NOT NULL,
    province VARCHAR(100),
    urban_rural_class VARCHAR(20) DEFAULT 'rural',
    elevation_m FLOAT,
    centroid_lat DOUBLE PRECISION,
    centroid_lon DOUBLE PRECISION
);

CREATE TABLE reg_stations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    station_type station_type NOT NULL,
    capacity_mw FLOAT,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    metadata JSONB DEFAULT '{}'
);

CREATE TABLE reg_schedules (
    id SERIAL PRIMARY KEY,
    title TEXT,
    description TEXT,
    reason_category VARCHAR(50),
    scheduled_start TIMESTAMPTZ NOT NULL,
    scheduled_end TIMESTAMPTZ NOT NULL,
    affected_districts TEXT[],
    affected_sectors TEXT[],
    source_url TEXT,
    scraped_at TIMESTAMPTZ DEFAULT NOW(),
    is_stale BOOLEAN DEFAULT FALSE
);

CREATE TABLE historical_outages (
    id SERIAL PRIMARY KEY,
    sector_id INTEGER REFERENCES sectors(id),
    district VARCHAR(100),
    reason_category VARCHAR(50),
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ,
    duration_hours FLOAT,
    multi_district BOOLEAN DEFAULT FALSE,
    source VARCHAR(50) DEFAULT 'reg'
);

CREATE TABLE synthetic_weather (
    id BIGSERIAL PRIMARY KEY,
    sector_id INTEGER REFERENCES sectors(id),
    timestamp TIMESTAMPTZ NOT NULL,
    rainfall_intensity_mm_h FLOAT,
    lightning_probability FLOAT,
    wind_speed_kmh FLOAT,
    temperature_c FLOAT,
    UNIQUE (sector_id, timestamp)
);

CREATE TABLE outage_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    sector_id INTEGER REFERENCES sectors(id),
    description TEXT,
    reported_at TIMESTAMPTZ DEFAULT NOW(),
    status report_status DEFAULT 'pending',
    cluster_id INTEGER,
    offline_queued BOOLEAN DEFAULT FALSE,
    synced_at TIMESTAMPTZ
);

CREATE TABLE outage_clusters (
    id SERIAL PRIMARY KEY,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    sector_id INTEGER REFERENCES sectors(id),
    cluster_size INTEGER DEFAULT 0,
    cluster_radius_km FLOAT,
    status report_status DEFAULT 'pending',
    schedule_match BOOLEAN DEFAULT FALSE,
    opened_at TIMESTAMPTZ DEFAULT NOW(),
    restored_at TIMESTAMPTZ,
    predicted_restoration_hours FLOAT,
    actual_restoration_hours FLOAT
);

CREATE TABLE sector_risk_scores (
    id BIGSERIAL PRIMARY KEY,
    sector_id INTEGER REFERENCES sectors(id),
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    risk_level risk_level NOT NULL,
    risk_score FLOAT,
    report_count_1h INTEGER DEFAULT 0,
    report_count_6h INTEGER DEFAULT 0,
    model_version VARCHAR(50),
    features JSONB,
    valid_until TIMESTAMPTZ
);

CREATE TABLE outage_tickets (
    id SERIAL PRIMARY KEY,
    cluster_id INTEGER REFERENCES outage_clusters(id),
    status ticket_status DEFAULT 'open',
    assigned_to UUID REFERENCES users(id),
    acknowledged_at TIMESTAMPTZ,
    closed_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE badges (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    points_required INTEGER DEFAULT 0
);

CREATE TABLE user_badges (
    user_id UUID REFERENCES users(id),
    badge_id INTEGER REFERENCES badges(id),
    awarded_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (user_id, badge_id)
);

CREATE TABLE engagement_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id),
    event_type VARCHAR(50) NOT NULL,
    metadata JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE district_leaderboard (
    district VARCHAR(100) PRIMARY KEY,
    total_points INTEGER DEFAULT 0,
    report_count INTEGER DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE notification_queue (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id),
    channel VARCHAR(10) NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    sent_at TIMESTAMPTZ
);

INSERT INTO badges (code, name, description, points_required) VALUES
    ('first_report', 'First Reporter', 'Submitted your first outage report', 0),
    ('streak_7', 'Week Warrior', '7-day reporting streak', 100),
    ('streak_30', 'Monthly Champion', '30-day reporting streak', 500),
    ('top_district', 'District Hero', 'Top contributor in your district', 200);
