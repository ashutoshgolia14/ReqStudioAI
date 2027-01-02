"""Safe YAML catalogue loading with duplicate-key and path-traversal protection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from yaml.constructor import ConstructorError


class CatalogueLoadError(ValueError):
    pass


class UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False):
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ConstructorError(
                "while constructing a mapping", node.start_mark,
                f"duplicate key {key!r}", key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as stream:
            data = yaml.load(stream, Loader=UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise CatalogueLoadError(f"cannot load YAML file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogueLoadError(f"catalogue file '{path}' must contain a YAML mapping")
    return data


def resolve_asset_path(definition_file: Path, package_root: Path, asset: str) -> Path:
    root = package_root.resolve()
    candidate = (definition_file.parent / asset).resolve()
    if not candidate.is_relative_to(root):
        raise CatalogueLoadError(f"asset path escapes catalogue root: {asset}")
    if not candidate.is_file():
        raise CatalogueLoadError(f"referenced asset does not exist: {asset}")
    return candidate
