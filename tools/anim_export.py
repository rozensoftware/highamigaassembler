#!/usr/bin/env python3
"""Parse a HAS `.anim` BOB animation document.

An `.anim` file names a timed frame sequence built from linked `#import bob`
PNG/IFF assets and TexturePacker atlas frames. The document is not compiled
directly; screen export reads it when a `.scr` places an `ANIM` instance.

    python tools/anim_export.py path/to/walk.anim
    python tools/anim_export.py path/to/walk.anim --validate
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

IMAGE_SUFFIXES = {".png", ".iff", ".ilbm", ".lbm"}
ATLAS_SUFFIXES = {".xml"}
ANIM_SUFFIXES = {".anim"}
TYPES = ("loop", "once")
DEFAULT_DELAY = 4
DEFAULT_TYPE = "loop"
MIN_DELAY = 1
MAX_DELAY = 65535

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(.*)$")
_FRAME_RE = re.compile(
    r"^PREFAB\s+([A-Za-z_][A-Za-z0-9_]*)\s+"
    r'FROM\s+"([^"]+)"'
    r'(?:\s+FRAME\s+(?:"([^"]+)"|(\S+)))?'
    r"\s*$",
    re.IGNORECASE,
)

REQUIRED_KEYS = ("ANIM", "DELAY", "TYPE")


class AnimError(ValueError):
    """Invalid `.anim` document."""


@dataclass(frozen=True)
class AnimFrame:
    """One linked bob or atlas frame in an animation clip."""

    prefab: str
    source_path: str
    source_resolved: Optional[Path] = None
    frame: Optional[str] = None

    @property
    def is_atlas(self) -> bool:
        return self.frame is not None


@dataclass(frozen=True)
class AnimDoc:
    """Validated BOB animation clip."""

    name: str
    delay: int = DEFAULT_DELAY
    anim_type: str = DEFAULT_TYPE
    frames: tuple[AnimFrame, ...] = ()
    source_path: Optional[Path] = None

    @property
    def play_mode(self) -> int:
        return 1 if self.anim_type == "loop" else 0

    @property
    def first_frame(self) -> AnimFrame:
        if not self.frames:
            raise AnimError(f"animation {self.name!r} has no frames")
        return self.frames[0]


def _strip_comment(line: str) -> str:
    in_string = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == '"':
            in_string = not in_string
        elif not in_string and ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            return line[:i]
        i += 1
    return line


def _resolve_frame_source(
    rel: str,
    *,
    base_dir: Path,
    source: Optional[Path],
    line_no: int,
    atlas: bool,
) -> Path:
    suffix = Path(rel).suffix.lower()
    if suffix in ANIM_SUFFIXES:
        raise AnimError(
            f"line {line_no}: FRAME cannot use another animation ({rel!r})"
        )
    allowed = ATLAS_SUFFIXES if atlas else IMAGE_SUFFIXES
    kind = "atlas XML" if atlas else "PNG or IFF"
    if suffix not in allowed:
        raise AnimError(
            f"line {line_no}: FRAME FROM must be {kind} "
            f"({', '.join(sorted(allowed))}); got {rel!r}"
        )
    resolved = (base_dir / rel).resolve()
    if source is not None and not resolved.is_file():
        raise AnimError(f"line {line_no}: FRAME source not found: {resolved}")
    return resolved


def parse_frame_line(
    value: str,
    line_no: int,
    *,
    base_dir: Path,
    source: Optional[Path],
) -> AnimFrame:
    """Parse one FRAME record."""
    match = _FRAME_RE.match(value.strip())
    if not match:
        raise AnimError(
            f"line {line_no}: FRAME must be "
            'PREFAB label FROM "path" [FRAME name]'
        )
    prefab = match.group(1)
    source_path = match.group(2)
    frame = match.group(3) or match.group(4)
    atlas = Path(source_path).suffix.lower() in ATLAS_SUFFIXES
    if atlas and not frame:
        raise AnimError(f"line {line_no}: atlas FRAME needs FRAME <name>")
    if frame and not atlas:
        raise AnimError(
            f"line {line_no}: FRAME name is valid only with an atlas XML FROM path"
        )
    resolved = _resolve_frame_source(
        source_path,
        base_dir=base_dir,
        source=source,
        line_no=line_no,
        atlas=atlas,
    )
    return AnimFrame(
        prefab=prefab,
        source_path=source_path,
        source_resolved=resolved,
        frame=frame,
    )


def format_frame_line(frame: AnimFrame) -> str:
    """Serialize one animation frame to an `.anim` line."""
    parts = [
        "FRAME",
        f"PREFAB {frame.prefab}",
        f'FROM "{frame.source_path}"',
    ]
    if frame.frame:
        name = frame.frame
        if re.search(r"\s", name) or '"' in name:
            parts.append(f'FRAME "{name}"')
        else:
            parts.append(f"FRAME {name}")
    return " ".join(parts)


def default_anim_text(name: str) -> str:
    """Return a starter clip with delay and type, and no frames yet."""
    if not _NAME_RE.match(name):
        raise AnimError(f"ANIM name must be a HAS identifier (got {name!r})")
    return (
        f"ANIM {name}\n"
        f"DELAY {DEFAULT_DELAY}\n"
        f"TYPE {DEFAULT_TYPE}\n"
    )


def parse_anim_text(text: str, source_path: Optional[Path] = None) -> AnimDoc:
    """Parse and validate `.anim` text."""
    fields: dict[str, tuple[str, int]] = {}
    frame_values: list[tuple[str, int]] = []

    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = _strip_comment(raw).strip()
        if not stripped:
            continue
        match = _LINE_RE.match(stripped)
        if not match:
            raise AnimError(f"line {line_no}: expected KEY value, got {stripped!r}")
        key = match.group(1).upper()
        value = match.group(2).strip()
        if key == "FRAME":
            if not value:
                raise AnimError(f"line {line_no}: FRAME needs a value")
            frame_values.append((value, line_no))
            continue
        if key not in REQUIRED_KEYS:
            raise AnimError(f"line {line_no}: unknown key {match.group(1)!r}")
        if key in fields:
            raise AnimError(f"line {line_no}: duplicate key {key}")
        if not value:
            raise AnimError(f"line {line_no}: {key} needs a value")
        fields[key] = (value, line_no)

    missing = [key for key in REQUIRED_KEYS if key not in fields]
    if missing:
        raise AnimError("missing required key(s): " + ", ".join(missing))

    name, name_line = fields["ANIM"]
    if not _NAME_RE.match(name):
        raise AnimError(
            f"line {name_line}: ANIM name must be a HAS identifier (got {name!r})"
        )

    delay_text, delay_line = fields["DELAY"]
    try:
        delay = int(delay_text, 10)
    except ValueError as exc:
        raise AnimError(
            f"line {delay_line}: DELAY must be an integer {MIN_DELAY}..{MAX_DELAY}"
        ) from exc
    if delay < MIN_DELAY or delay > MAX_DELAY:
        raise AnimError(
            f"line {delay_line}: DELAY must be {MIN_DELAY}..{MAX_DELAY} (got {delay})"
        )

    type_text, type_line = fields["TYPE"]
    anim_type = type_text.lower()
    if anim_type not in TYPES:
        raise AnimError(
            f"line {type_line}: TYPE must be loop or once (got {type_text!r})"
        )

    source = Path(source_path).resolve() if source_path is not None else None
    base_dir = source.parent if source is not None else Path.cwd()
    frames: list[AnimFrame] = []
    for value, line_no in frame_values:
        frames.append(
            parse_frame_line(value, line_no, base_dir=base_dir, source=source)
        )

    return AnimDoc(
        name=name,
        delay=delay,
        anim_type=anim_type,
        frames=tuple(frames),
        source_path=source,
    )


def load_anim(path: Path, *, require_frames: bool = True) -> AnimDoc:
    """Read and validate an `.anim` file."""
    anim_path = Path(path)
    if anim_path.suffix.lower() != ".anim":
        raise AnimError(f"expected a .anim file, got {anim_path.name}")
    try:
        text = anim_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AnimError(f"failed to read {anim_path}: {exc}") from exc
    if text.startswith("\ufeff"):
        raise AnimError(f"{anim_path}: UTF-8 BOM is not allowed")
    doc = parse_anim_text(text, anim_path)
    if require_frames and not doc.frames:
        raise AnimError(f"{anim_path}: animation needs at least one FRAME")
    return doc


def dump_anim(doc: AnimDoc) -> str:
    """Serialize a validated animation document back to `.anim` text."""
    lines = [
        f"ANIM {doc.name}",
        f"DELAY {doc.delay}",
        f"TYPE {doc.anim_type}",
    ]
    for frame in doc.frames:
        lines.append(format_frame_line(frame))
    lines.append("")
    return "\n".join(lines)


def write_anim(doc: AnimDoc, path: Path) -> Path:
    """Write an `.anim` document."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(dump_anim(doc), encoding="utf-8")
    return dest


def collect_project_anims(
    project_root: Path, *, require_frames: bool = False
) -> list[AnimDoc]:
    """Load unique `*.anim` and `assets/*.anim` documents, sorted by ANIM name."""
    root = Path(project_root).resolve()
    paths = sorted(root.glob("*.anim")) + sorted((root / "assets").glob("*.anim"))
    docs: list[AnimDoc] = []
    seen: dict[str, Path] = {}
    stems: dict[str, Path] = {}
    for path in paths:
        doc = load_anim(path, require_frames=require_frames)
        if path.stem in stems:
            raise AnimError(
                f"duplicate animation file stem {path.stem!r}: {stems[path.stem]} and {path}"
            )
        if doc.name in seen:
            raise AnimError(
                f"duplicate animation name {doc.name!r}: {seen[doc.name]} and {path}"
            )
        stems[path.stem] = path
        seen[doc.name] = path
        docs.append(doc)
    docs.sort(key=lambda item: item.name)
    return docs


def anim_name_collisions(project_root: Path, prefab_labels: Sequence[str]) -> list[str]:
    """Return animation names that collide with bob/atlas prefab labels."""
    labels = {str(label) for label in prefab_labels}
    collisions: list[str] = []
    for doc in collect_project_anims(project_root, require_frames=False):
        if doc.name in labels:
            collisions.append(doc.name)
    return collisions


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="has-anim-export",
        description="Validate a .anim BOB animation document.",
    )
    parser.add_argument("animation", nargs="?", help="input .anim file")
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate the .anim file (default action)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    if not args.animation:
        print("has-anim-export: missing .anim file", file=sys.stderr)
        return 1
    anim_path = Path(args.animation)
    try:
        doc = load_anim(anim_path, require_frames=True)
    except AnimError as exc:
        print(f"{anim_path}: {exc}", file=sys.stderr)
        return 1
    print(
        f"{anim_path}: OK ({doc.name}, delay={doc.delay}, "
        f"type={doc.anim_type}, frames={len(doc.frames)})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
