from __future__ import annotations

import importlib
from pathlib import Path
from typing import Dict

import yaml

from providers.base import BaseProviderAdapter


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "providers.yaml"


class ProviderRegistry:
    """Loads all provider adapters dynamically from config/providers.yaml.
    Adding a new provider only requires 1 adapter file + 1 YAML config entry.
    """

    def __init__(self, config_path: Path = CONFIG_PATH):
        self.config_path = config_path
        self._adapters: Dict[str, BaseProviderAdapter] = {}
        self.reload()

    def reload(self) -> None:
        self._adapters.clear()
        with open(self.config_path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        for entry in raw.get("providers", []):
            module_name, class_name = entry["adapter"].rsplit(".", 1)
            mod = importlib.import_module(f"providers.{module_name}")
            cls = getattr(mod, class_name)
            self._adapters[entry["id"]] = cls(entry)

    def all(self) -> list[BaseProviderAdapter]:
        return list(self._adapters.values())

    def get(self, provider_id: str) -> BaseProviderAdapter | None:
        return self._adapters.get(provider_id)

    def configured_for_task(self, task: str) -> list[BaseProviderAdapter]:
        return [
            adapter
            for adapter in self._adapters.values()
            if adapter.is_configured() and task in adapter.tasks
        ]
