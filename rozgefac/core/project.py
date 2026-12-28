"""Project model for ``*.rozproj`` files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from rozgefac.services.project_screen_mode import (
    DEFAULT_SCREEN_MODE,
    resolve_project_screen_mode,
)
from rozgefac.services.toolchain import (
    ToolchainConfig,
    load_app_toolchain,
    merge_toolchain,
)


class ProjectModel:
    """In-memory project state; persists as JSON ``.rozproj``."""

    def __init__(self) -> None:
        self.path: Optional[Path] = None
        self.root: Optional[Path] = None
        self.name: str = "Untitled"
        self.settings: dict[str, Any] = {}
        self.open_files: list[str] = []

    @property
    def is_open(self) -> bool:
        return self.root is not None

    def toolchain(self) -> ToolchainConfig:
        return merge_toolchain(load_app_toolchain(), self.settings)

    def screen_mode_state(self):
        return resolve_project_screen_mode(self.root, self.settings)

    def screen_mode(self) -> str:
        state = self.screen_mode_state()
        if state.locked and state.mode:
            return state.mode
        return DEFAULT_SCREEN_MODE

    def screen_mode_mixed(self) -> bool:
        return self.screen_mode_state().mixed

    def set_screen_mode(self, mode: str, *, save_project: bool = True) -> None:
        from rozgefac.services.project_screen_mode import normalize_screen_mode

        locked = normalize_screen_mode(mode)
        if locked is None:
            raise ValueError(f"Unsupported screen mode: {mode}")
        self.settings["screen_mode"] = locked
        self.settings.pop("screen_mode_mixed", None)
        if save_project and self.path is not None:
            self.save()

    def set_toolchain(self, cfg: ToolchainConfig, *, save_project: bool = True) -> None:
        tc = cfg.to_dict()
        # Keep libs/main_has in project settings even when mirroring app fields.
        self.settings["toolchain"] = tc
        if save_project and self.path is not None:
            self.save()

    def open_directory(self, directory: Path) -> None:
        directory = directory.resolve()
        if not directory.is_dir():
            raise NotADirectoryError(directory)
        self.root = directory
        self.name = directory.name
        self.path = directory / f"{directory.name}.rozproj"
        self.settings = {}
        self.open_files = []
        if self.path.is_file():
            self.load(self.path)

    def open_file(self, rozproj: Path) -> None:
        rozproj = rozproj.resolve()
        if not rozproj.is_file():
            raise FileNotFoundError(rozproj)
        self.load(rozproj)

    def load(self, rozproj: Path) -> None:
        data = json.loads(rozproj.read_text(encoding="utf-8"))
        self.path = rozproj
        root = data.get("root")
        self.root = (rozproj.parent / root).resolve() if root else rozproj.parent
        self.name = data.get("name", self.root.name)
        self.settings = dict(data.get("settings") or {})
        self.open_files = list(data.get("open_files") or [])

    def save(self) -> None:
        if self.path is None or self.root is None:
            raise RuntimeError("No project open")
        payload = {
            "name": self.name,
            "root": ".",
            "settings": self.settings,
            "open_files": self.open_files,
            "format": 1,
        }
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def create_new(
        self,
        directory: Path,
        name: str,
        *,
        settings: Optional[dict[str, Any]] = None,
    ) -> None:
        directory = directory.resolve()
        directory.mkdir(parents=True, exist_ok=True)
        self.root = directory
        self.name = name
        self.path = directory / f"{name}.rozproj"
        self.settings = dict(settings or {})
        self.open_files = []
        self.save()

    def relative_to_root(self, path: Path) -> str:
        if self.root is None:
            return str(path)
        try:
            return str(path.resolve().relative_to(self.root))
        except ValueError:
            return str(path)
