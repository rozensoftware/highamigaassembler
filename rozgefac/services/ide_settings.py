"""App-wide IDE UI settings (QSettings)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal


ORG = "Rozensoftware"
APP = "RozGEfAC"

# File → recent project directories (full paths); same QSettings conf as other IDE prefs.
RECENT_PROJECTS_KEY = "recent/projects"
RECENT_PROJECTS_MAX = 5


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
    # Cursor keys + Right Ctrl/Alt as fire on Amiga joystick port 1
    emulator_keyboard_joystick: bool = True
    emulator_extra_args: str = ""


def normalize_emulator_backend(value: object) -> str:
    raw = str(value or "").strip().lower().replace("_", "-")
    if raw in {"winuae", "win-uae"}:
        return "winuae"
    return "fs-uae"


def _normalize_project_path(path: Path | str) -> str:
    return str(Path(path).expanduser().resolve())


def load_recent_projects() -> list[str]:
    """Return stored recent project roots (full paths, MRU first). Does not prune."""
    settings = QSettings(ORG, APP)
    raw = settings.value(RECENT_PROJECTS_KEY, [])
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [raw] if raw.strip() else []
    else:
        try:
            items = list(raw)
        except TypeError:
            items = []
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if not text or text in seen:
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
    """Drop roots that are no longer directories; persist if anything changed."""
    current = load_recent_projects()
    kept = [p for p in current if Path(p).is_dir()]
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
    root = _normalize_project_path(path)
    items = [p for p in load_recent_projects() if p != root]
    items.insert(0, root)
    items = items[:RECENT_PROJECTS_MAX]
    save_recent_projects(items)
    return items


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

    def update(self, cfg: IdeSettings) -> None:
        self._settings = IdeSettings(
            build_log_word_wrap=bool(cfg.build_log_word_wrap),
            musashi_runner=str(cfg.musashi_runner or ""),
            musashi_cpu=str(cfg.musashi_cpu or "68000"),
            musashi_cycle_budget=int(cfg.musashi_cycle_budget or 4_000_000),
            emulator_backend=normalize_emulator_backend(cfg.emulator_backend),
            emulator_fs_uae=str(cfg.emulator_fs_uae or ""),
            emulator_winuae=str(cfg.emulator_winuae or ""),
            emulator_kickstart=str(cfg.emulator_kickstart or ""),
            emulator_amiga_model=str(cfg.emulator_amiga_model or "A600"),
            emulator_keyboard_joystick=bool(cfg.emulator_keyboard_joystick),
            emulator_extra_args=str(cfg.emulator_extra_args or ""),
        )
        save_ide_settings(self._settings)
        self.changed.emit()

    def set_build_log_word_wrap(self, enabled: bool) -> None:
        if self._settings.build_log_word_wrap == enabled:
            return
        cur = self._settings
        self.update(
            IdeSettings(
                build_log_word_wrap=enabled,
                musashi_runner=cur.musashi_runner,
                musashi_cpu=cur.musashi_cpu,
                musashi_cycle_budget=cur.musashi_cycle_budget,
                emulator_backend=cur.emulator_backend,
                emulator_fs_uae=cur.emulator_fs_uae,
                emulator_winuae=cur.emulator_winuae,
                emulator_kickstart=cur.emulator_kickstart,
                emulator_amiga_model=cur.emulator_amiga_model,
                emulator_keyboard_joystick=cur.emulator_keyboard_joystick,
                emulator_extra_args=cur.emulator_extra_args,
            )
        )
