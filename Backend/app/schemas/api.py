from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


# Auth
class OTPRequest(BaseModel):
    phone: str = Field(..., example="+250788123456")


class OTPVerify(BaseModel):
    phone: str
    otp: str | None = None
    display_name: str | None = None
    role: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    district: str | None = None
    registration_code: str | None = None
    national_id: str | None = None
    profile_picture: str | None = None


class PhoneCheckResponse(BaseModel):
    exists: bool
    role: str | None = None


class LocationResolveResponse(BaseModel):
    district: str | None = None
    sector_name: str | None = None
    sector_id: int | None = None
    latitude: float
    longitude: float


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: UUID
    role: str
    display_name: str | None = None
    is_new_user: bool = False


# Reports
class OutageReportCreate(BaseModel):
    latitude: float
    longitude: float
    description: str | None = None
    reported_at: datetime | None = None
    offline_queued: bool = False


class OutageReportResponse(BaseModel):
    id: UUID
    latitude: float
    longitude: float
    description: str | None
    reported_at: datetime
    status: str
    cluster_id: int | None
    points_earned: int | None = None
    total_points: int | None = None
    badges_awarded: list[str] | None = None

    class Config:
        from_attributes = True


# Map layers
class StationResponse(BaseModel):
    id: int
    name: str
    station_type: str
    latitude: float
    longitude: float
    capacity_mw: float | None


class HeatmapPoint(BaseModel):
    latitude: float
    longitude: float
    intensity: float


class RiskZoneResponse(BaseModel):
    sector_id: int
    sector_name: str
    district: str
    risk_level: str
    risk_score: float | None
    latitude: float
    longitude: float


class ClusterResponse(BaseModel):
    id: int
    latitude: float
    longitude: float
    cluster_size: int
    status: str
    schedule_match: bool
    predicted_restoration_hours: float | None
    opened_at: datetime


# Technician
class TicketAcknowledge(BaseModel):
    notes: str | None = None


class TicketClose(BaseModel):
    notes: str | None = None
    actual_restoration_hours: float | None = None


class TicketResponse(BaseModel):
    id: int
    cluster_id: int
    status: str
    notes: str | None
    created_at: datetime
    acknowledged_at: datetime | None
    closed_at: datetime | None


# Gamification
class LeaderboardEntry(BaseModel):
    rank: int
    display_name: str | None
    district: str
    points: int
    report_count: int


class UserProfileResponse(BaseModel):
    id: UUID
    display_name: str | None
    role: str
    national_id: str | None = None
    profile_picture: str | None = None
    district: str | None = None
    sector_name: str | None = None
    home_latitude: float | None = None
    home_longitude: float | None = None
    points: int
    streak_days: int
    badges: list[str]
    language: str


class ProfileUpdate(BaseModel):
    display_name: str | None = None
    national_id: str | None = None
    profile_picture: str | None = None


# REG Schedules
class ScheduleCreate(BaseModel):
    title: str
    description: str | None = None
    reason_category: str | None = "Maintenance"
    scheduled_start: datetime
    scheduled_end: datetime
    affected_districts: list[str] = Field(default_factory=list)
    affected_sectors: list[str] = Field(default_factory=list)


class ScheduleResponse(BaseModel):
    id: int
    title: str | None
    description: str | None
    reason_category: str | None
    scheduled_start: datetime
    scheduled_end: datetime
    affected_districts: list[str] | None
    affected_sectors: list[str] | None
    is_stale: bool
    timeframe: str


class ComplaintStatusUpdate(BaseModel):
    status: str


# Citizen complaints (technician view)
class ComplaintResponse(BaseModel):
    id: UUID
    latitude: float
    longitude: float
    sector_name: str | None
    district: str | None
    description: str | None
    status: str
    reported_at: datetime


# Analytics (technician dashboard)
class AnalyticsSummary(BaseModel):
    total_reports: int
    verified_clusters: int
    avg_duration_hours: float
    top_districts: list[dict[str, Any]]
    reason_distribution: list[dict[str, Any]]
