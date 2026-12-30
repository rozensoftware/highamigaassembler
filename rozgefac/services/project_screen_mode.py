"""Project-wide screen mode and graphics.s DISABLE_* flags."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

MODE_LORES = "320x256x32"
MODE_HIRES = "640x256x16"
VALID_SCREEN_MODES = (MODE_LORES, MODE_HIRES)
DEFAULT_SCREEN_MODE = MODE_LORES
MIXED_SCREEN_MODE_WARNING = (
    "This project mixes 320x256x32 and 640x256x16 screens. "
    "Both playfield buffers stay allocated. Create a new project to drop the unused mode."
)
MODE_MISMATCH_MESSAGE = (
    "This screen mode does not match the project. "
    "Create a new project to use a different screen mode."
)


@dataclass(frozen=True)
class ProjectScreenMode:
    """Locked playfield mode, or mixed when existing screens disagree."""

    mode: Optional[str]
    mixed: bool = False

    @property
    def locked(self) -> bool:
        return self.mode in VALID_SCREEN_MODES


def normalize_screen_mode(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    if text in VALID_SCREEN_MODES:
        return text
    return None


def graphics_disable_flags(mode: Optional[str], *, mixed: bool = False) -> list[str]:
    """vasm -D flags that drop unused graphics.s chip buffers."""
    flags = ["DISABLE_HAM=1", "DISABLE_DUALPF=1"]
    if mixed:
        return flags
    locked = normalize_screen_mode(mode) or DEFAULT_SCREEN_MODE
    if locked == MODE_LORES:
        flags.insert(0, "DISABLE_640x256=1")
    else:
        flags.insert(0, "DISABLE_320x256=1")
    return flags


def vasm_disable_suffix(mode: Optional[str], *, mixed: bool = False) -> str:
    return " ".join(f"-D {flag}" for flag in graphics_disable_flags(mode, mixed=mixed))


def read_scr_mode(path: Path) -> Optional[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("MODE "):
            return normalize_screen_mode(line[5:].strip())
    return None


def iter_project_scr_files(root: Path) -> list[Path]:
    root = Path(root)
    files = sorted(root.glob("*.scr")) + sorted(root.glob("*.sscr"))
    assets = root / "assets"
    if assets.is_dir():
        files.extend(sorted(assets.glob("*.scr")))
        files.extend(sorted(assets.glob("*.sscr")))
    return files


def scan_project_scr_modes(root: Path) -> set[str]:
    modes: set[str] = set()
    for path in iter_project_scr_files(root):
        mode = read_scr_mode(path)
        if mode:
            modes.add(mode)
    return modes


def read_rozproj_settings(root: Path) -> dict[str, Any]:
    root = Path(root)
    candidates = [root / f"{root.name}.rozproj", *sorted(root.glob("*.rozproj"))]
    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen or not path.is_file():
            continue
        seen.add(resolved)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        settings = data.get("settings")
        if isinstance(settings, dict):
            return settings
    return {}


def resolve_project_screen_mode(
    root: Path | None,
    settings: Optional[dict[str, Any]] = None,
) -> ProjectScreenMode:
    """Return the locked mode, or mixed when screens disagree."""
    stored = None
    if settings:
        stored = normalize_screen_mode(settings.get("screen_mode"))
    elif root is not None:
        stored = normalize_screen_mode(read_rozproj_settings(root).get("screen_mode"))

    scanned = scan_project_scr_modes(root) if root is not None else set()
    if len(scanned) > 1:
        return ProjectScreenMode(mode=stored, mixed=True)
    if stored:
        return ProjectScreenMode(mode=stored, mixed=False)
    if len(scanned) == 1:
        return ProjectScreenMode(mode=next(iter(scanned)), mixed=False)
    return ProjectScreenMode(mode=DEFAULT_SCREEN_MODE, mixed=False)


def locked_screen_mode_for_root(root: Path | None) -> Optional[str]:
    state = resolve_project_screen_mode(root)
    if state.locked:
        return state.mode
    return None


def ensure_project_screen_mode(project: Any) -> ProjectScreenMode:
    """Infer and persist a missing project screen mode. Returns the resolved state."""
    root = getattr(project, "root", None)
    settings = dict(getattr(project, "settings", {}) or {})
    state = resolve_project_screen_mode(root, settings)
    if root is None:
        return state

    changed = False
    if state.mixed:
        if settings.get("screen_mode_mixed") is not True:
            settings["screen_mode_mixed"] = True
            changed = True
    else:
        if settings.get("screen_mode") != state.mode:
            settings["screen_mode"] = state.mode
            changed = True
        if settings.pop("screen_mode_mixed", None) is not None:
            changed = True

    if changed:
        project.settings = settings
        path = getattr(project, "path", None)
        if path is not None and Path(path).is_file():
            project.save()
    return state
