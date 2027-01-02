from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    """Environment/deployment settings. Tenant preferences belong in Config Manager later."""
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore", enable_decoding=False)
    app_name: str = "ReqStudio"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_debug: bool = False
    app_api_prefix: str = "/api/v1"
    app_cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    database_url: str = "postgresql+psycopg://reqstudio:reqstudio_dev_only@localhost:5432/reqstudio"
    redis_url: str = "redis://localhost:6379/0"
    agent_catalogue_path: str = str(Path(__file__).resolve().parents[3] / "config" / "catalogue")
    agent_max_parallel_nodes: int = Field(default=4, ge=1, le=32)
    ai_model_profiles_path: str = str(Path(__file__).resolve().parents[3] / "config" / "ai" / "model_profiles.yaml")
    keycloak_issuer: str = "http://localhost:8081/realms/reqstudio"
    keycloak_jwks_url: str = "http://localhost:8081/realms/reqstudio/protocol/openid-connect/certs"
    keycloak_client_id: str = "reqstudio-web"
    @field_validator("app_cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value
@lru_cache
def get_settings() -> Settings:
    return Settings()
