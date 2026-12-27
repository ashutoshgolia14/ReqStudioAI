"""Dependency providers for Agent catalogue and execution services."""

from functools import lru_cache

from app.agents.catalogue.registry import CatalogueRegistry
from app.core.config import get_settings


@lru_cache
def get_catalogue_registry() -> CatalogueRegistry:
    return CatalogueRegistry(get_settings().agent_catalogue_path)
