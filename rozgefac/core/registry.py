"""Discover and activate RozGEfAC plugins."""

from __future__ import annotations

import importlib
import logging
from importlib import metadata
from typing import Iterable, List, Type

from .plugin_api import HostAPI, Plugin

log = logging.getLogger(__name__)

# In-tree builtin plugin modules (dotted paths relative to rozgefac.plugins).
BUILTIN_PLUGIN_MODULES = (
    "rozgefac.plugins.builtin_welcome.plugin",
    "rozgefac.plugins.builtin_asset_browser.plugin",
    "rozgefac.plugins.builtin_has_editor.plugin",
    "rozgefac.plugins.builtin_scr_editor.plugin",
    "rozgefac.plugins.builtin_sscr_editor.plugin",
    "rozgefac.plugins.builtin_bob_browser.plugin",
    "rozgefac.plugins.builtin_anim_editor.plugin",
    "rozgefac.plugins.builtin_asm_editor.plugin",
    "rozgefac.plugins.builtin_build_log.plugin",
    "rozgefac.plugins.builtin_terminal.plugin",
    "rozgefac.plugins.builtin_search.plugin",
    "rozgefac.plugins.builtin_cpu_debug.plugin",
    "rozgefac.plugins.builtin_emulator.plugin",
)

ENTRY_POINT_GROUP = "rozgefac.plugins"


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: List[Plugin] = []

    @property
    def plugins(self) -> list[Plugin]:
        return list(self._plugins)

    def discover(self) -> list[Type[Plugin]]:
        classes: list[Type[Plugin]] = []
        for mod_name in BUILTIN_PLUGIN_MODULES:
            try:
                mod = importlib.import_module(mod_name)
            except Exception as exc:  # noqa: BLE001 — isolate plugin load failures
                log.warning("Failed to import builtin plugin %s: %s", mod_name, exc)
                continue
            # Prefer explicit export; never treat imported base ``Plugin`` as the plugin.
            plugin_cls = getattr(mod, "plugin_class", None)
            if plugin_cls is None:
                candidates = []
                for attr in dir(mod):
                    obj = getattr(mod, attr)
                    if (
                        isinstance(obj, type)
                        and issubclass(obj, Plugin)
                        and obj is not Plugin
                        and obj.__module__ == mod.__name__
                    ):
                        candidates.append(obj)
                plugin_cls = candidates[0] if candidates else None
            if plugin_cls is None:
                log.warning("No Plugin subclass in %s", mod_name)
                continue
            classes.append(plugin_cls)

        try:
            eps = metadata.entry_points()
            group = eps.select(group=ENTRY_POINT_GROUP) if hasattr(eps, "select") else eps.get(ENTRY_POINT_GROUP, [])  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001
            group = []
        for ep in group:
            try:
                loaded = ep.load()
                if isinstance(loaded, type) and issubclass(loaded, Plugin):
                    classes.append(loaded)
                elif callable(loaded):
                    # Factory returning a Plugin subclass or instance — skip factories that return instances here
                    maybe = loaded()
                    if isinstance(maybe, type) and issubclass(maybe, Plugin):
                        classes.append(maybe)
                    elif isinstance(maybe, Plugin):
                        # Instantiated already — wrap by storing later; for now skip discovery type list
                        pass
            except Exception as exc:  # noqa: BLE001
                log.warning("Failed to load entry point %s: %s", ep.name, exc)

        return classes

    def activate_all(self, host: HostAPI, classes: Iterable[Type[Plugin]] | None = None) -> None:
        to_load = list(classes) if classes is not None else self.discover()
        for cls in to_load:
            try:
                plugin = cls()
                plugin.activate(host)
                self._plugins.append(plugin)
                log.info("Activated plugin %s (%s)", plugin.id, plugin.name)
            except Exception as exc:  # noqa: BLE001
                log.exception("Plugin %s failed to activate: %s", cls, exc)

    def deactivate_all(self) -> None:
        for plugin in reversed(self._plugins):
            try:
                plugin.deactivate()
            except Exception as exc:  # noqa: BLE001
                log.warning("Plugin %s deactivate error: %s", plugin.id, exc)
        self._plugins.clear()
