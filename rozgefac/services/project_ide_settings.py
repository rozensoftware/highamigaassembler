"""Project-folder editor settings: General, Musashi, and Emulator preferences."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .ide_settings import (
    IdeSettings,
    clone_ide_settings,
    ide_settings_from_dict,
    ide_settings_to_dict,
)

log = logging.getLogger(__name__)

PROJECT_IDE_FILENAME = "rozgefac-ide.json"
PROJECT_IDE_FORMAT = 1


@dataclass
class ProjectIdeState:
    """Editor settings stored in the open project folder."""

    ide: IdeSettings | None = None


def project_ide_path(root: Path) -> Path:
    return Path(root) / PROJECT_IDE_FILENAME


def load_project_ide_state(
    root: Path,
    *,
    fallback: IdeSettings | None = None,
) -> ProjectIdeState | None:
    """Return saved project editor state, or None when the file is missing."""
    path = project_ide_path(root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return None
    if not isinstance(data, dict):
        return None
    ide_raw = data.get("ide")
    ide = None
    if isinstance(ide_raw, dict):
        ide = ide_settings_from_dict(ide_raw, fallback or IdeSettings())
    return ProjectIdeState(ide=ide)


def save_project_ide_state(root: Path, *, ide: IdeSettings) -> Path:
    """Write IDE preferences into the project folder."""
    path = project_ide_path(root)
    payload: dict[str, Any] = {
        "format": PROJECT_IDE_FORMAT,
        "ide": ide_settings_to_dict(clone_ide_settings(ide)),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
