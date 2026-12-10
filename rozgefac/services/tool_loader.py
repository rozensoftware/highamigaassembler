"""Load HAS ``tools/*.py`` modules by path (same pattern as hasc.asset_import)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def tools_dir() -> Path:
    return repo_root() / "tools"


def load_tool(module_name: str, filename: str):
    path = tools_dir() / filename
    if not path.exists():
        raise RuntimeError(f"Asset tool not found: {path}")
    pkg_name = f"tools.{module_name}"
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]
    if module_name in sys.modules and str(
        getattr(sys.modules[module_name], "__file__", "")
    ).endswith(filename):
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(f"rozgefac_tool_{module_name}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load asset tool: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod
