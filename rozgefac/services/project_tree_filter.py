"""Project dock file-tree filter helpers."""

from __future__ import annotations

from pathlib import Path

FILTER_ALL = "all"
FILTER_SOURCES = "sources"
FILTER_ASSEMBLY = "assembly"
FILTER_ASSETS = "assets"

FILTER_CHOICES: tuple[tuple[str, str], ...] = (
    (FILTER_ALL, "All"),
    (FILTER_SOURCES, "Sources"),
    (FILTER_ASSEMBLY, "Assembly"),
    (FILTER_ASSETS, "Assets"),
)

# Heavy dirs always skipped (build/ is kept so All and Assembly show generated .s).
DEFAULT_SKIP_DIRS = frozenset(
    {".git", ".venv", "__pycache__", "dist", ".pytest_cache", "node_modules"}
)
# Sources / Assets still hide build/ noise; All and Assembly include it.
SKIP_BUILD_FILTERS = frozenset({FILTER_SOURCES, FILTER_ASSETS})

# Object files / other build junk never shown in the project tree.
HIDDEN_SUFFIXES = frozenset({".o"})


def skip_dirs_for_filter(filter_id: str) -> frozenset[str]:
    fid = (filter_id or FILTER_ALL).strip().lower()
    if fid in SKIP_BUILD_FILTERS:
        return DEFAULT_SKIP_DIRS | {"build"}
    return DEFAULT_SKIP_DIRS


def file_matches_filter(
    path: Path,
    *,
    filter_id: str,
    project_root: Path,
    linked_paths: set[str] | None = None,
) -> bool:
    """Return True if a file should appear under the given filter."""
    if not path.is_file():
        return False
    suffix = path.suffix.lower()
    if suffix in HIDDEN_SUFFIXES:
        return False
    fid = (filter_id or FILTER_ALL).strip().lower()
    if fid == FILTER_ALL:
        return True
    if fid == FILTER_SOURCES:
        return suffix in {".has", ".scr", ".sscr", ".anim"}
    if fid == FILTER_ASSEMBLY:
        return suffix == ".s"
    if fid == FILTER_ASSETS:
        try:
            rel = path.resolve().relative_to(project_root.resolve())
        except ValueError:
            return False
        parts = rel.parts
        if parts and parts[0] == "assets":
            return True
        if linked_paths:
            from rozgefac.services.asset_registry import project_relative

            return project_relative(project_root, path) in linked_paths
        return False
    return True


def dir_may_contain_matches(
    directory: Path,
    *,
    filter_id: str,
    project_root: Path,
    linked_paths: set[str] | None = None,
    depth: int = 0,
    max_depth: int = 8,
) -> bool:
    """True if directory should be kept because it has matching descendants."""
    fid = (filter_id or FILTER_ALL).strip().lower()
    if fid == FILTER_ALL:
        return True
    if depth > max_depth:
        return False
    if fid == FILTER_ASSETS:
        try:
            rel = directory.resolve().relative_to(project_root.resolve())
            if rel.parts and rel.parts[0] == "assets":
                return True
            if not rel.parts:
                # project root — may contain assets/
                pass
            elif "assets" not in rel.parts and not (linked_paths):
                # Outside assets/: only keep if we might still reach assets/ or linked
                # Keep walking from root; prune unrelated top-level dirs below.
                pass
        except ValueError:
            return False

    skip = skip_dirs_for_filter(fid)
    try:
        entries = list(directory.iterdir())
    except OSError:
        return False
    for entry in entries:
        if entry.name.startswith(".") and not entry.name.endswith(".rozproj"):
            continue
        if entry.name in skip:
            continue
        if entry.is_file():
            if file_matches_filter(
                entry,
                filter_id=fid,
                project_root=project_root,
                linked_paths=linked_paths,
            ):
                return True
        elif entry.is_dir():
            if fid == FILTER_ASSETS:
                try:
                    rel = entry.resolve().relative_to(project_root.resolve())
                except ValueError:
                    continue
                # Under assets, or path that can still reach assets/, or root-level scan
                if rel.parts and rel.parts[0] != "assets" and entry.name != "assets":
                    # Still allow if linked files live elsewhere — rare; skip prune for linked
                    if not linked_paths:
                        continue
            if dir_may_contain_matches(
                entry,
                filter_id=fid,
                project_root=project_root,
                linked_paths=linked_paths,
                depth=depth + 1,
                max_depth=max_depth,
            ):
                return True
    return False
