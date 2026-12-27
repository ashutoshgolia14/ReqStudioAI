"""Validated, secret-free model profile configuration."""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from typing import Any
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

class ModelProfileError(ValueError):
    pass

class ModelProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    model: str = Field(min_length=1)
    api_key_env: str = Field(min_length=1)
    api_base_env: str | None = None
    timeout_seconds: float = Field(default=60, gt=0, le=600)
    max_output_tokens: int = Field(default=4000, ge=1, le=32000)
    temperature: float = Field(default=0.0, ge=0, le=2)
    json_mode: bool = True

class ModelProfileSet(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str
    default_profile: str
    profiles: dict[str, ModelProfile]

    def resolve(self, profile_id: str | None = None) -> tuple[str, ModelProfile]:
        selected = profile_id or self.default_profile
        try:
            return selected, self.profiles[selected]
        except KeyError as exc:
            raise ModelProfileError(f"Unknown AI model profile: {selected}") from exc

def load_model_profiles(path: Path | str) -> ModelProfileSet:
    profile_path = Path(path)
    try:
        raw: Any = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ModelProfileError(f"{profile_path}: model profile document must be a mapping")
        profiles = ModelProfileSet.model_validate(raw)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ModelProfileError(f"Unable to load AI model profiles from {profile_path}: {exc}") from exc
    if profiles.schema_version != "1.0":
        raise ModelProfileError(f"Unsupported AI model profile schema_version: {profiles.schema_version}")
    if profiles.default_profile not in profiles.profiles:
        raise ModelProfileError("default_profile must reference a configured profile")
    return profiles

@lru_cache
def get_model_profiles(path: str) -> ModelProfileSet:
    return load_model_profiles(path)
