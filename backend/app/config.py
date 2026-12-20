from typing import Literal

from cryptography.fernet import Fernet
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PFA_", env_file=".env", extra="ignore"
    )
    database_url: str
    data_key: SecretStr
    session_hours: int = 12
    enable_ai: bool = False
    ai_runtime: Literal["full", "lightweight"] = "full"
    ai_module_root: str | None = None
    ai_device: str = "cpu"
    cors_origins: list[str] = ["http://localhost:8080", "http://127.0.0.1:8080"]

    @field_validator("data_key")
    @classmethod
    def valid_key(cls, value):
        try:
            Fernet(value.get_secret_value().encode("ascii"))
        except (ValueError, UnicodeError):
            raise ValueError("A valid persistent Fernet key is required")
        return value

    @field_validator("session_hours")
    @classmethod
    def session_limit(cls, value):
        if not 1 <= value <= 168:
            raise ValueError("Session duration must be 1..168 hours")
        return value
