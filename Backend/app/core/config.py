from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://powermap:powermap_secret@localhost:5432/powermap_rwanda"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    aes_encryption_key: str = "0123456789abcdef0123456789abcdef"
    otp_mock_mode: bool = True
    otp_expire_seconds: int = 300
    technician_registration_code: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    fcm_server_key: str = ""
    cors_origins: str = "http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:3000"
    reg_schedule_url: str = "https://www.reg.rw/updates/power-outages"
    scraper_interval_hours: int = 24
    ml_artifacts_path: str = str(__import__("pathlib").Path(__file__).resolve().parents[3] / "ml" / "artifacts")
    risk_refresh_hours: int = 6

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    class Config:
        env_file = ".env"


settings = Settings()