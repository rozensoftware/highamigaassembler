"""HAS toolchain settings: source-tree vs wheel + lib/tools paths."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from PySide6.QtCore import QSettings

# Libs suggested checked for a new takeover-style game project.
DEFAULT_LIBS = (
    "takeover",
    "graphics",
    "sprite",  # graphics.s references UpdateSpritePointers
    "helpers",
    "copper",
    "heap",
    "math",
    "str",
    "keyboard",
    "input",
)

# Shown in wizard checklist (order preserved).
WIZARD_LIB_CHOICES = (
    "takeover",
    "graphics",
    "helpers",
    "copper",
    "sprite",
    "bob",
    "textbob",
    "font8x8",
    "heap",
    "math",
    "str",
    "keyboard",
    "input",
    "audio",
    "ptplayer",
    "tilemap",
    "collision",
    "palette_fade",
    "timer",
)


@dataclass
class ToolchainConfig:
    mode: str = "source"  # source | wheel
    python: str = ""
    has_root: str = ""
    lib_dir: str = ""  # optional override
    tools_dir: str = ""  # optional override
    vasm: str = "vasmm68k_mot"
    vlink: str = "vlink"
    make: str = "make"
    default_target: str = "all"
    main_has: str = ""
    libs: list[str] = field(default_factory=lambda: list(DEFAULT_LIBS))

    def __post_init__(self) -> None:
        if not self.python:
            self.python = sys.executable

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> "ToolchainConfig":
        if not data:
            return cls()
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        cfg = cls(**filtered)
        if isinstance(cfg.libs, tuple):
            cfg.libs = list(cfg.libs)
        return cfg

    def resolved_has_root(self) -> Optional[Path]:
        if not self.has_root:
            return None
        return Path(self.has_root).expanduser().resolve()

    def resolved_lib_dir(self) -> Optional[Path]:
        if self.lib_dir:
            return Path(self.lib_dir).expanduser().resolve()
        root = self.resolved_has_root()
        if root is None:
            return None
        return root / "lib"

    def resolved_tools_dir(self) -> Optional[Path]:
        if self.tools_dir:
            return Path(self.tools_dir).expanduser().resolve()
        root = self.resolved_has_root()
        if root is None:
            return None
        return root / "tools"

    def pythonpath_for_build(self) -> str:
        """PYTHONPATH value for Makefile / subprocess (source mode needs HAS root)."""
        if self.mode == "source":
            root = self.resolved_has_root()
            return str(root) if root else ""
        return ""

    def detect_mode_hint(self) -> str:
        """Best-effort: if has_root contains hasc/, prefer source."""
        root = self.resolved_has_root()
        if root and (root / "hasc").is_dir() and (root / "lib").is_dir():
            return "source"
        return self.mode or "wheel"


@dataclass
class ToolchainTestResult:
    ok: bool
    messages: list[str] = field(default_factory=list)


def guess_has_root() -> str:
    """Prefer the monorepo containing this package."""
    here = Path(__file__).resolve()
    # rozgefac/services/toolchain.py → repo root
    candidate = here.parents[2]
    if (candidate / "hasc").is_dir() and (candidate / "lib").is_dir():
        return str(candidate)
    return ""


def load_app_toolchain() -> ToolchainConfig:
    settings = QSettings("Rozensoftware", "RozGEfAC")
    raw = {
        "mode": settings.value("toolchain/mode", "source"),
        "python": settings.value("toolchain/python", sys.executable),
        "has_root": settings.value("toolchain/has_root", guess_has_root()),
        "lib_dir": settings.value("toolchain/lib_dir", ""),
        "tools_dir": settings.value("toolchain/tools_dir", ""),
        "vasm": settings.value("toolchain/vasm", "vasmm68k_mot"),
        "vlink": settings.value("toolchain/vlink", "vlink"),
        "make": settings.value("toolchain/make", "make"),
        "default_target": settings.value("toolchain/default_target", "all"),
    }
    cfg = ToolchainConfig.from_dict(raw)
    if not cfg.has_root:
        cfg.has_root = guess_has_root()
    return cfg


def save_app_toolchain(cfg: ToolchainConfig) -> None:
    settings = QSettings("Rozensoftware", "RozGEfAC")
    settings.setValue("toolchain/mode", cfg.mode)
    settings.setValue("toolchain/python", cfg.python)
    settings.setValue("toolchain/has_root", cfg.has_root)
    settings.setValue("toolchain/lib_dir", cfg.lib_dir)
    settings.setValue("toolchain/tools_dir", cfg.tools_dir)
    settings.setValue("toolchain/vasm", cfg.vasm)
    settings.setValue("toolchain/vlink", cfg.vlink)
    settings.setValue("toolchain/make", cfg.make)
    settings.setValue("toolchain/default_target", cfg.default_target)
    settings.sync()


def merge_toolchain(app: ToolchainConfig, project_settings: dict[str, Any]) -> ToolchainConfig:
    """Project settings.toolchain overrides app defaults."""
    proj = project_settings.get("toolchain") if project_settings else None
    if not proj:
        return ToolchainConfig.from_dict(app.to_dict())
    merged = app.to_dict()
    merged.update({k: v for k, v in proj.items() if v not in (None, "")})
    if "libs" in proj and proj["libs"] is not None:
        merged["libs"] = list(proj["libs"])
    if proj.get("main_has"):
        merged["main_has"] = proj["main_has"]
    return ToolchainConfig.from_dict(merged)


def validate_toolchain(cfg: ToolchainConfig) -> ToolchainTestResult:
    messages: list[str] = []
    ok = True

    py = Path(cfg.python)
    if not py.is_file() and shutil.which(cfg.python) is None:
        ok = False
        messages.append(f"Python not found: {cfg.python}")
    else:
        messages.append(f"Python: {cfg.python}")

    # hasc import check
    env = None
    cmd = [cfg.python, "-c", "import hasc; print(getattr(hasc, '__file__', 'ok'))"]
    run_kw: dict[str, Any] = {"capture_output": True, "text": True, "check": False}
    if cfg.mode == "source":
        root = cfg.resolved_has_root()
        if root is None or not root.is_dir():
            ok = False
            messages.append("HAS root missing or not a directory (required for source mode)")
        else:
            import os

            env = os.environ.copy()
            env["PYTHONPATH"] = str(root) + (
                os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
            )
            run_kw["env"] = env
            if not (root / "hasc").is_dir():
                ok = False
                messages.append(f"No hasc/ under HAS root: {root}")
            else:
                messages.append(f"HAS root (source): {root}")
    else:
        root = cfg.resolved_has_root()
        if root is None or not root.is_dir():
            ok = False
            messages.append("HAS data root missing (wheel mode still needs lib/ on disk)")
        else:
            messages.append(f"HAS data root (wheel): {root}")

    proc = subprocess.run(cmd, **run_kw)
    if proc.returncode != 0:
        ok = False
        err = (proc.stderr or proc.stdout or "").strip()
        messages.append(f"hasc import failed: {err or 'nonzero exit'}")
    else:
        messages.append(f"hasc: {(proc.stdout or '').strip()}")

    lib_dir = cfg.resolved_lib_dir()
    if lib_dir is None or not lib_dir.is_dir():
        ok = False
        messages.append("lib/ directory not found")
    else:
        s_files = list(lib_dir.glob("*.s"))
        if not s_files:
            ok = False
            messages.append(f"No *.s in {lib_dir}")
        else:
            messages.append(f"lib/: {lib_dir} ({len(s_files)} .s files)")

    tools_dir = cfg.resolved_tools_dir()
    if tools_dir is None or not tools_dir.is_dir():
        messages.append("tools/ not found (optional for preview; warned)")
    else:
        messages.append(f"tools/: {tools_dir}")

    for tool_name, label in ((cfg.vasm, "vasm"), (cfg.vlink, "vlink"), (cfg.make, "make")):
        path = shutil.which(tool_name)
        if path is None and not Path(tool_name).is_file():
            ok = False
            messages.append(f"{label} not found: {tool_name}")
        else:
            messages.append(f"{label}: {path or tool_name}")

    return ToolchainTestResult(ok=ok, messages=messages)


def list_lib_basenames(cfg: ToolchainConfig) -> list[str]:
    lib_dir = cfg.resolved_lib_dir()
    if lib_dir is None or not lib_dir.is_dir():
        return list(WIZARD_LIB_CHOICES)
    names = sorted(p.stem for p in lib_dir.glob("*.s"))
    return names


def ordered_lib_names(cfg: ToolchainConfig) -> list[str]:
    """Wizard/project library checklist order: preferred names, then the rest."""
    names = list_lib_basenames(cfg)
    if not names:
        names = list(WIZARD_LIB_CHOICES)
    ordered = [name for name in WIZARD_LIB_CHOICES if name in names]
    ordered += [name for name in names if name not in ordered]
    return ordered


def apply_lib_autodeps(libs: list[str]) -> list[str]:
    """Add libraries the stock sources expect once a related lib is selected."""
    out = list(libs)
    if "graphics" in out and "sprite" not in out:
        out.append("sprite")
    if "audio" in out and "ptplayer" not in out:
        out.append("ptplayer")
    if "bob" in out and "graphics" in out and "sprite" not in out:
        out.append("sprite")
    return out
