"""App-wide IDE UI settings (QSettings)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QSettings, Signal


ORG = "Rozensoftware"
APP = "RozGEfAC"

# File → recent project directories (full paths); same QSettings conf as other IDE prefs.
RECENT_PROJECTS_KEY = "recent/projects"
RECENT_PROJECTS_MAX = 5

# View → dock enabled/disabled flags; global IDE layout, not per project.
VIEW_WINDOWS_GROUP = "view/windows"


def _as_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _as_int(value: object, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


@dataclass
class IdeSettings:
    """Persisted IDE UI preferences."""

    build_log_word_wrap: bool = False  # False → horizontal scroll, no wrap
    musashi_runner: str = ""  # empty → <has_root>/build/has-musashi-runner
    musashi_cpu: str = "68000"
    musashi_cycle_budget: int = 4_000_000
    # Emulator backends (Linux): fs-uae | winuae
    emulator_backend: str = "fs-uae"
    emulator_fs_uae: str = ""  # empty → shutil.which("fs-uae")
    emulator_winuae: str = ""  # empty → shutil.which("winuae")
    emulator_kickstart: str = ""  # required to launch
    emulator_amiga_model: str = "A600"
    # Amiga RAM in KiB. 0 chip follows the selected model's stock size.
    emulator_chip_memory_kb: int = 0
    emulator_slow_memory_kb: int = 0
    emulator_fast_memory_kb: int = 0
    # Cursor keys + Right Ctrl/Alt as fire on Amiga joystick port 1
    emulator_keyboard_joystick: bool = True
    emulator_extra_args: str = ""


# FS-UAE / WinUAE accept these sizes. Values are KiB.
CHIP_MEMORY_KB_CHOICES = (256, 512, 1024, 1536, 2048, 4096, 8192)
SLOW_MEMORY_KB_CHOICES = (0, 512, 1024, 1536, 1792)
FAST_MEMORY_KB_CHOICES = (0, 1024, 2048, 4096, 8192)

_MODEL_CHIP_MEMORY_KB = {
    "A500": 512,
    # HAS / RozGEfAC games target an expanded A600 with 2 MB chip.
    "A600": 2048,
    "A1200": 2048,
    "A4000": 2048,
}


def default_chip_memory_kb(model: object) -> int:
    """Default chip RAM for a known Amiga model; A600 2 MB otherwise."""
    key = str(model or "A600").strip().upper() or "A600"
    return _MODEL_CHIP_MEMORY_KB.get(key, 2048)


def normalize_memory_kb(value: object, choices: tuple[int, ...], default: int) -> int:
    """Return ``value`` when it is an allowed KiB size, otherwise ``default``."""
    size = _as_int(value, default)
    if size in choices:
        return size
    return default


def normalize_chip_memory_kb(value: object, model: object = "A600") -> int:
    return normalize_memory_kb(value, CHIP_MEMORY_KB_CHOICES, default_chip_memory_kb(model))


def normalize_slow_memory_kb(value: object) -> int:
    return normalize_memory_kb(value, SLOW_MEMORY_KB_CHOICES, 0)


def normalize_fast_memory_kb(value: object) -> int:
    return normalize_memory_kb(value, FAST_MEMORY_KB_CHOICES, 0)


def memory_kb_label(kb: int) -> str:
    """Human label for a RAM size stored in KiB."""
    size = int(kb)
    if size <= 0:
        return "None"
    if size == 1536:
        return "1.5 MB"
    if size == 1792:
        return "1.8 MB"
    if size % 1024 == 0:
        return f"{size // 1024} MB"
    return f"{size} KB"


def clone_ide_settings(cfg: IdeSettings, **overrides: Any) -> IdeSettings:
    """Copy IDE settings, optionally replacing selected fields."""
    return replace(cfg, **overrides)


def ide_settings_to_dict(cfg: IdeSettings) -> dict[str, Any]:
    """Serialize IDE settings for a project-local JSON file."""
    return {
        "build_log_word_wrap": bool(cfg.build_log_word_wrap),
        "musashi_runner": str(cfg.musashi_runner or ""),
        "musashi_cpu": str(cfg.musashi_cpu or "68000"),
        "musashi_cycle_budget": int(cfg.musashi_cycle_budget or 4_000_000),
        "emulator_backend": normalize_emulator_backend(cfg.emulator_backend),
        "emulator_fs_uae": str(cfg.emulator_fs_uae or ""),
        "emulator_winuae": str(cfg.emulator_winuae or ""),
        "emulator_kickstart": str(cfg.emulator_kickstart or ""),
        "emulator_amiga_model": str(cfg.emulator_amiga_model or "A600"),
        "emulator_chip_memory_kb": normalize_chip_memory_kb(
            cfg.emulator_chip_memory_kb, cfg.emulator_amiga_model
        ),
        "emulator_slow_memory_kb": normalize_slow_memory_kb(cfg.emulator_slow_memory_kb),
        "emulator_fast_memory_kb": normalize_fast_memory_kb(cfg.emulator_fast_memory_kb),
        "emulator_keyboard_joystick": bool(cfg.emulator_keyboard_joystick),
        "emulator_extra_args": str(cfg.emulator_extra_args or ""),
    }


def ide_settings_from_dict(data: object, fallback: IdeSettings) -> IdeSettings:
    """Overlay a mapping onto ``fallback``; unknown keys are ignored."""
    if not isinstance(data, dict):
        return clone_ide_settings(fallback)
    return IdeSettings(
        build_log_word_wrap=_as_bool(
            data.get("build_log_word_wrap", fallback.build_log_word_wrap),
            fallback.build_log_word_wrap,
        ),
        musashi_runner=str(data.get("musashi_runner", fallback.musashi_runner) or ""),
        musashi_cpu=str(data.get("musashi_cpu", fallback.musashi_cpu) or "68000"),
        musashi_cycle_budget=_as_int(
            data.get("musashi_cycle_budget", fallback.musashi_cycle_budget),
            fallback.musashi_cycle_budget,
        ),
        emulator_backend=normalize_emulator_backend(
            data.get("emulator_backend", fallback.emulator_backend)
        ),
        emulator_fs_uae=str(data.get("emulator_fs_uae", fallback.emulator_fs_uae) or ""),
        emulator_winuae=str(data.get("emulator_winuae", fallback.emulator_winuae) or ""),
        emulator_kickstart=str(
            data.get("emulator_kickstart", fallback.emulator_kickstart) or ""
        ),
        emulator_amiga_model=str(
            data.get("emulator_amiga_model", fallback.emulator_amiga_model) or "A600"
        ),
        emulator_chip_memory_kb=normalize_chip_memory_kb(
            data["emulator_chip_memory_kb"]
            if "emulator_chip_memory_kb" in data
            else default_chip_memory_kb(
                data.get("emulator_amiga_model", fallback.emulator_amiga_model)
            ),
            data.get("emulator_amiga_model", fallback.emulator_amiga_model),
        ),
        emulator_slow_memory_kb=normalize_slow_memory_kb(
            data.get("emulator_slow_memory_kb", fallback.emulator_slow_memory_kb)
        ),
        emulator_fast_memory_kb=normalize_fast_memory_kb(
            data.get("emulator_fast_memory_kb", fallback.emulator_fast_memory_kb)
        ),
        emulator_keyboard_joystick=_as_bool(
            data.get("emulator_keyboard_joystick", fallback.emulator_keyboard_joystick),
            fallback.emulator_keyboard_joystick,
        ),
        emulator_extra_args=str(
            data.get("emulator_extra_args", fallback.emulator_extra_args) or ""
        ),
    )


def normalize_emulator_backend(value: object) -> str:
    raw = str(value or "").strip().lower().replace("_", "-")
    if raw in {"winuae", "win-uae"}:
        return "winuae"
    return "fs-uae"


def _normalize_project_path(path: Path | str) -> str:
    return str(Path(path).expanduser().resolve())


def is_ephemeral_recent_path(path: Path | str) -> bool:
    """True for pytest temp project folders that must not appear in File → recent."""
    try:
        resolved = Path(path).expanduser().resolve()
    except OSError:
        resolved = Path(str(path))
    return any(part.startswith("pytest-of-") for part in resolved.parts)


def _recent_path_items(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        # Native INI storage may return one comma-separated string.
        if "," in text and not Path(text).exists():
            return [part.strip() for part in text.split(",") if part.strip()]
        return [text]
    try:
        return [str(item) for item in list(raw)]
    except TypeError:
        return []


def load_recent_projects() -> list[str]:
    """Return stored recent project roots (full paths, MRU first). Does not prune."""
    settings = QSettings(ORG, APP)
    raw = settings.value(RECENT_PROJECTS_KEY, [])
    out: list[str] = []
    seen: set[str] = set()
    for item in _recent_path_items(raw):
        text = str(item or "").strip()
        if not text:
            continue
        try:
            text = _normalize_project_path(text)
        except OSError:
            pass
        if text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out[:RECENT_PROJECTS_MAX]


def save_recent_projects(paths: list[str]) -> None:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in paths:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        cleaned.append(text)
        if len(cleaned) >= RECENT_PROJECTS_MAX:
            break
    settings = QSettings(ORG, APP)
    settings.setValue(RECENT_PROJECTS_KEY, cleaned)
    settings.sync()


def prune_missing_recent_projects() -> list[str]:
    """Drop missing dirs; also drop pytest temp folders from the real IDE conf."""
    current = load_recent_projects()
    kept = [p for p in current if Path(p).is_dir()]
    if ORG == "Rozensoftware" and APP == "RozGEfAC":
        kept = [p for p in kept if not is_ephemeral_recent_path(p)]
    if kept != current:
        save_recent_projects(kept)
    return kept


def remove_recent_project(path: Path | str) -> list[str]:
    raw = str(path).strip()
    try:
        normalized = _normalize_project_path(path)
    except OSError:
        normalized = raw
    drop = {raw, normalized}
    kept = [p for p in load_recent_projects() if p not in drop]
    save_recent_projects(kept)
    return kept


def remember_recent_project(path: Path | str) -> list[str]:
    """Push project root to MRU front; drop duplicates; trim to max (oldest last)."""
    root_path = Path(path).expanduser()
    if not root_path.is_dir():
        return prune_missing_recent_projects()
    if (
        ORG == "Rozensoftware"
        and APP == "RozGEfAC"
        and is_ephemeral_recent_path(root_path)
    ):
        return prune_missing_recent_projects()
    root = _normalize_project_path(root_path)
    items = [p for p in prune_missing_recent_projects() if p != root]
    items.insert(0, root)
    items = items[:RECENT_PROJECTS_MAX]
    save_recent_projects(items)
    return items


def load_view_windows() -> dict[str, bool]:
    """Return saved View window flags keyed by dock id. Empty if none stored."""
    settings = QSettings(ORG, APP)
    settings.beginGroup(VIEW_WINDOWS_GROUP)
    out: dict[str, bool] = {}
    for key in settings.childKeys():
        name = str(key or "").strip()
        if not name:
            continue
        out[name] = _as_bool(settings.value(key), True)
    settings.endGroup()
    return out


def save_view_windows(windows: dict[str, bool]) -> None:
    """Persist the global View window enabled/disabled layout."""
    settings = QSettings(ORG, APP)
    settings.beginGroup(VIEW_WINDOWS_GROUP)
    settings.remove("")
    for key, value in sorted(windows.items()):
        name = str(key or "").strip()
        if not name:
            continue
        settings.setValue(name, bool(value))
    settings.endGroup()
    settings.sync()


def load_ide_settings() -> IdeSettings:
    settings = QSettings(ORG, APP)
    return IdeSettings(
        build_log_word_wrap=_as_bool(
            settings.value("build_log/word_wrap", False),
            False,
        ),
        musashi_runner=str(settings.value("musashi/runner", "") or ""),
        musashi_cpu=str(settings.value("musashi/cpu", "68000") or "68000"),
        musashi_cycle_budget=_as_int(
            settings.value("musashi/cycle_budget", 4_000_000),
            4_000_000,
        ),
        emulator_backend=normalize_emulator_backend(
            settings.value("emulator/backend", "fs-uae")
        ),
        emulator_fs_uae=str(settings.value("emulator/fs_uae", "") or ""),
        emulator_winuae=str(settings.value("emulator/winuae", "") or ""),
        emulator_kickstart=str(settings.value("emulator/kickstart", "") or ""),
        emulator_amiga_model=str(settings.value("emulator/amiga_model", "A600") or "A600"),
        emulator_chip_memory_kb=normalize_chip_memory_kb(
            settings.value("emulator/chip_memory", None)
            if settings.contains("emulator/chip_memory")
            else default_chip_memory_kb(settings.value("emulator/amiga_model", "A600")),
            settings.value("emulator/amiga_model", "A600"),
        ),
        emulator_slow_memory_kb=normalize_slow_memory_kb(
            settings.value("emulator/slow_memory", 0)
        ),
        emulator_fast_memory_kb=normalize_fast_memory_kb(
            settings.value("emulator/fast_memory", 0)
        ),
        emulator_keyboard_joystick=_as_bool(
            settings.value("emulator/keyboard_joystick", True),
            True,
        ),
        emulator_extra_args=str(settings.value("emulator/extra_args", "") or ""),
    )


def save_ide_settings(cfg: IdeSettings) -> None:
    settings = QSettings(ORG, APP)
    settings.setValue("build_log/word_wrap", bool(cfg.build_log_word_wrap))
    settings.setValue("musashi/runner", cfg.musashi_runner)
    settings.setValue("musashi/cpu", cfg.musashi_cpu)
    settings.setValue("musashi/cycle_budget", int(cfg.musashi_cycle_budget))
    settings.setValue("emulator/backend", normalize_emulator_backend(cfg.emulator_backend))
    settings.setValue("emulator/fs_uae", cfg.emulator_fs_uae)
    settings.setValue("emulator/winuae", cfg.emulator_winuae)
    settings.setValue("emulator/kickstart", cfg.emulator_kickstart)
    settings.setValue("emulator/amiga_model", cfg.emulator_amiga_model)
    settings.setValue(
        "emulator/chip_memory",
        normalize_chip_memory_kb(cfg.emulator_chip_memory_kb, cfg.emulator_amiga_model),
    )
    settings.setValue(
        "emulator/slow_memory", normalize_slow_memory_kb(cfg.emulator_slow_memory_kb)
    )
    settings.setValue(
        "emulator/fast_memory", normalize_fast_memory_kb(cfg.emulator_fast_memory_kb)
    )
    settings.setValue("emulator/keyboard_joystick", bool(cfg.emulator_keyboard_joystick))
    settings.setValue("emulator/extra_args", cfg.emulator_extra_args)
    settings.sync()


class IdeSettingsService(QObject):
    """Live IDE settings; emits when values change."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = load_ide_settings()

    @property
    def settings(self) -> IdeSettings:
        return self._settings

    def reload(self) -> None:
        self._settings = load_ide_settings()
        self.changed.emit()

    def apply(self, cfg: IdeSettings, *, persist_global: bool = False) -> None:
        """Replace live settings. Project overlays skip the machine QSettings."""
        self._settings = clone_ide_settings(
            cfg,
            build_log_word_wrap=bool(cfg.build_log_word_wrap),
            musashi_runner=str(cfg.musashi_runner or ""),
            musashi_cpu=str(cfg.musashi_cpu or "68000"),
            musashi_cycle_budget=int(cfg.musashi_cycle_budget or 4_000_000),
            emulator_backend=normalize_emulator_backend(cfg.emulator_backend),
            emulator_fs_uae=str(cfg.emulator_fs_uae or ""),
            emulator_winuae=str(cfg.emulator_winuae or ""),
            emulator_kickstart=str(cfg.emulator_kickstart or ""),
            emulator_amiga_model=str(cfg.emulator_amiga_model or "A600"),
            emulator_chip_memory_kb=normalize_chip_memory_kb(
                cfg.emulator_chip_memory_kb, cfg.emulator_amiga_model
            ),
            emulator_slow_memory_kb=normalize_slow_memory_kb(cfg.emulator_slow_memory_kb),
            emulator_fast_memory_kb=normalize_fast_memory_kb(cfg.emulator_fast_memory_kb),
            emulator_keyboard_joystick=bool(cfg.emulator_keyboard_joystick),
            emulator_extra_args=str(cfg.emulator_extra_args or ""),
        )
        if persist_global:
            save_ide_settings(self._settings)
        self.changed.emit()

    def update(self, cfg: IdeSettings) -> None:
        self.apply(cfg, persist_global=True)

    def set_build_log_word_wrap(self, enabled: bool) -> None:
        if self._settings.build_log_word_wrap == enabled:
            return
        self.update(clone_ide_settings(self._settings, build_log_word_wrap=enabled))
