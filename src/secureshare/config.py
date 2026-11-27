from __future__ import annotations

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = "sqlite:///./data/secureshare.db"
    public_base_url: str = "http://localhost:8000"

    upstream_api_base_url: str = "http://127.0.0.1:8001"
    upstream_api_key: str = Field(min_length=1)

    token_pepper: str = Field(min_length=16)
    internal_users: str = Field(min_length=3)

    share_ttl_hours: int = Field(default=48, ge=1, le=168)
    otp_ttl_minutes: int = Field(default=10, ge=1, le=60)
    otp_max_attempts: int = Field(default=5, ge=1, le=10)
    download_grant_ttl_minutes: int = Field(default=15, ge=1, le=60)

    enable_dev_outbox: bool = False

    @field_validator("upstream_api_key", "token_pepper", "internal_users")
    @classmethod
    def _must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Configuration value must not be empty")
        return cleaned

    @property
    def parsed_internal_users(self) -> dict[str, str]:
        accounts: dict[str, str] = {}
        for item in self.internal_users.split(","):
            pair = item.strip()
            if not pair:
                continue
            if ":" not in pair:
                raise ValueError("INTERNAL_USERS entries must use email:password format")
            email, password = pair.split(":", 1)
            email_clean = email.strip().lower()
            password_clean = password.strip()
            if not email_clean or not password_clean:
                raise ValueError("INTERNAL_USERS email and password must be non-empty")
            accounts[email_clean] = password_clean
        if not accounts:
            raise ValueError("At least one operator account must be configured in INTERNAL_USERS")
        return accounts
