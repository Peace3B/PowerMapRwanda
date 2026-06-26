-- PowerMap Rwanda — PostgreSQL + PostGIS schema
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enums
CREATE TYPE user_role AS ENUM ('citizen', 'technician', 'admin');
CREATE TYPE report_status AS ENUM ('pending', 'verified', 'unverified', 'noise', 'closed');
CREATE TYPE risk_level AS ENUM ('low', 'medium', 'high', 'critical');
CREATE TYPE station_type AS ENUM ('generation', 'transmission', 'distribution');
CREATE TYPE ticket_status AS ENUM ('open', 'acknowledged', 'closed');

-- Users (phone + OTP auth)
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    phone_encrypted BYTEA NOT NULL,
    phone_hash VARCHAR(64) NOT NULL UNIQUE,
    display_name VARCHAR(100),
    role user_role NOT NULL DEFAULT 'citizen',
    language VARCHAR(5) DEFAULT 'en',
    points INTEGER DEFAULT 0,
    streak_days INTEGER DEFAULT 0,
    last_active_at TIMESTAMPTZ,
    push_token TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Administrative boundaries (sectors)
CREATE TABLE sectors (
    id SERIAL PRIMARY KEY,
    sector_code VARCHAR(20) UNIQUE NOT NULL,
    sector_name VARCHAR(100) NOT NULL,
    district VARCHAR(100) NOT NULL,
    province VARCHAR(100),
    urban_rural_class VARCHAR(20) DEFAULT 'rural',
    elevation_m FLOAT,
    geom GEOMETRY(Polygon, 4326),
    centroid GEOMETRY(Point, 4326)
);

CREATE INDEX idx_sectors_geom ON sectors USING GIST (geom);
CREATE INDEX idx_sectors_centroid ON sectors USING GIST (centroid);

-- REG supply stations
CREATE TABLE reg_stations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    station_type station_type NOT NULL,
    capacity_mw FLOAT,
    location GEOMETRY(Point, 4326) NOT NULL,
    metadata JSONB DEFAULT '{}'
);

CREATE INDEX idx_reg_stations_location ON reg_stations USING GIST (location);

-- Scraped REG maintenance schedules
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

CREATE INDEX idx_reg_schedules_time ON reg_schedules (scheduled_start, scheduled_end);

-- Historical REG outage records (ML training)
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

-- Synthetic weather (sector-level, 6-hour resolution)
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

CREATE INDEX idx_weather_sector_time ON synthetic_weather (sector_id, timestamp);

-- Citizen outage reports
CREATE TABLE outage_reports (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id),
    location GEOMETRY(Point, 4326) NOT NULL,
    sector_id INTEGER REFERENCES sectors(id),
    description TEXT,
    reported_at TIMESTAMPTZ DEFAULT NOW(),
    status report_status DEFAULT 'pending',
    cluster_id INTEGER,
    offline_queued BOOLEAN DEFAULT FALSE,
    synced_at TIMESTAMPTZ
);

CREATE INDEX idx_reports_location ON outage_reports USING GIST (location);
CREATE INDEX idx_reports_status ON outage_reports (status);
CREATE INDEX idx_reports_reported_at ON outage_reports (reported_at);

-- DBSCAN clusters (Trust Validation Layer)
CREATE TABLE outage_clusters (
    id SERIAL PRIMARY KEY,
    centroid GEOMETRY(Point, 4326) NOT NULL,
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

CREATE INDEX idx_clusters_centroid ON outage_clusters USING GIST (centroid);

-- Sector risk scores (6-hour rolling)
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

CREATE INDEX idx_risk_sector_time ON sector_risk_scores (sector_id, computed_at DESC);

-- Technician tickets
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

-- Gamification: badges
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

-- Engagement logs
CREATE TABLE engagement_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id),
    event_type VARCHAR(50) NOT NULL,
    metadata JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Leaderboard view helper
CREATE TABLE district_leaderboard (
    district VARCHAR(100) PRIMARY KEY,
    total_points INTEGER DEFAULT 0,
    report_count INTEGER DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Notification queue (push + SMS fallback)
CREATE TABLE notification_queue (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id),
    channel VARCHAR(10) NOT NULL, -- push, sms
    message TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    sent_at TIMESTAMPTZ
);

-- Seed badges
INSERT INTO badges (code, name, description, points_required) VALUES
    ('first_report', 'First Reporter', 'Submitted your first outage report', 0),
    ('streak_7', 'Week Warrior', '7-day reporting streak', 100),
    ('streak_30', 'Monthly Champion', '30-day reporting streak', 500),
    ('top_district', 'District Hero', 'Top contributor in your district', 200);
