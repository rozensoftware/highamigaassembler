"""Simple service locator used by the host and plugins."""

from __future__ import annotations

from typing import Any, Optional


class ServiceLocator:
    def __init__(self) -> None:
        self._services: dict[str, Any] = {}

    def register(self, name: str, service: Any) -> None:
        self._services[name] = service

    def get(self, name: str, default: Optional[Any] = None) -> Any:
        if default is None and name not in self._services:
            raise KeyError(f"Service not registered: {name}")
        return self._services.get(name, default)

    def has(self, name: str) -> bool:
        return name in self._services
