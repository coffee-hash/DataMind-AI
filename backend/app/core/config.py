from pathlib import Path
from secrets import token_urlsafe
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    database_url: SecretStr
    jwt_secret: SecretStr = Field(
        default_factory=lambda: SecretStr(token_urlsafe(48)), min_length=32
    )
    secure_cookies: bool = False
    web_origin: str = "http://localhost:3000"
    access_minutes: int = Field(default=10, ge=1, le=30)
    storage_root: Path = Path("./storage")
    assistant_provider: Literal["offline", "ollama"] = "offline"
    assistant_embeddings: Path | None = None
    sql_provider: Literal["offline", "ollama"] = "offline"
    ollama_origin: str = "http://127.0.0.1:11434"
    ollama_model: str = Field(default="qwen2.5-coder:7b", min_length=1, max_length=100)
    sql_timeout_seconds: int = Field(default=12, ge=2, le=30)
    upload_limit_mb: int = Field(default=100, ge=1, le=100)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("web_origin", "cors_origins", "ollama_origin")
    @classmethod
    def validate_origins(cls, value):
        for origin in [value] if isinstance(value, str) else value:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or "*" in origin
                or origin != f"{parsed.scheme}://{parsed.netloc}"
                or any(c.isspace() for c in origin)
            ):
                raise ValueError(
                    "Expected an explicit HTTP origin without a trailing slash"
                )
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database(cls, value: SecretStr) -> SecretStr:
        if make_url(value.get_secret_value()).drivername != "postgresql+psycopg":
            raise ValueError("Use a postgresql+psycopg URL")
        return value
