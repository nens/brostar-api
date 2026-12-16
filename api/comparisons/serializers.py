"""Shared request fields for all correction endpoints."""

from typing import Any


def to_snake_case(key: str) -> str:
    return "".join(f"_{char.lower()}" if char.isupper() else char for char in key)


def normalize_keys(data: Any) -> Any:
    """Accept both camelCase and snake_case keys in (nested) request bodies."""
    if isinstance(data, dict):
        return {
            to_snake_case(key): normalize_keys(value) for key, value in data.items()
        }
    if isinstance(data, list):
        return [normalize_keys(item) for item in data]
    return data
