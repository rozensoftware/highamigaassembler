"""Tests for .anim parse, dump, and validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from tools.anim_export import (
    AnimError,
    collect_project_anims,
    default_anim_text,
    dump_anim,
    load_anim,
    parse_anim_text,
)

ROOT = Path(__file__).resolve().parents[1]


def _write_png(path: Path) -> Path:
    Image.new("RGBA", (16, 16), (40, 180, 80, 255)).save(path)
    return path


def _write_anim(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def _clip_body() -> str:
    return (
        "ANIM walk\n"
        "DELAY 4\n"
        "TYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
        'FRAME PREFAB walk_frame_0 FROM "walk.xml" FRAME frame_0\n'
    )


def test_parse_and_roundtrip(tmp_path: Path):
    _write_png(tmp_path / "hero.png")
    (tmp_path / "walk.xml").write_text("<TextureAtlas imagePath='walk.png'/>\n", encoding="utf-8")
    Image.new("RGBA", (16, 8), (1, 2, 3, 255)).save(tmp_path / "walk.png")
    path = _write_anim(tmp_path / "walk.anim", _clip_body())
    doc = load_anim(path)
    assert doc.name == "walk"
    assert doc.delay == 4
    assert doc.anim_type == "loop"
    assert doc.play_mode == 1
    assert len(doc.frames) == 2
    assert doc.frames[0].prefab == "hero"
    assert doc.frames[0].frame is None
    assert doc.frames[1].frame == "frame_0"
    again = parse_anim_text(dump_anim(doc), path)
    assert again.frames[1].prefab == "walk_frame_0"
    assert dump_anim(again) == dump_anim(doc)


def test_once_type_and_quoted_frame(tmp_path: Path):
    (tmp_path / "walk.xml").write_text("<TextureAtlas imagePath='walk.png'/>\n", encoding="utf-8")
    Image.new("RGBA", (16, 8), (1, 2, 3, 255)).save(tmp_path / "walk.png")
    path = _write_anim(
        tmp_path / "idle.anim",
        "ANIM idle\nDELAY 1\nTYPE once\n"
        'FRAME PREFAB walk_idle FROM "walk.xml" FRAME "idle pose"\n',
    )
    doc = load_anim(path)
    assert doc.anim_type == "once"
    assert doc.play_mode == 0
    assert doc.frames[0].frame == "idle pose"


def test_rejects_bad_delay_type_and_missing_source(tmp_path: Path):
    _write_png(tmp_path / "hero.png")
    with pytest.raises(AnimError, match="DELAY must be"):
        parse_anim_text(
            "ANIM walk\nDELAY 0\nTYPE loop\n"
            'FRAME PREFAB hero FROM "hero.png"\n',
            tmp_path / "walk.anim",
        )
    with pytest.raises(AnimError, match="TYPE must be"):
        parse_anim_text(
            "ANIM walk\nDELAY 4\nTYPE pingpong\n"
            'FRAME PREFAB hero FROM "hero.png"\n',
            tmp_path / "walk.anim",
        )
    with pytest.raises(AnimError, match="FRAME source not found"):
        parse_anim_text(
            "ANIM walk\nDELAY 4\nTYPE loop\n"
            'FRAME PREFAB missing FROM "missing.png"\n',
            tmp_path / "walk.anim",
        )


def test_rejects_nested_animation_and_empty_clip(tmp_path: Path):
    _write_png(tmp_path / "hero.png")
    _write_anim(
        tmp_path / "other.anim",
        "ANIM other\nDELAY 2\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n',
    )
    with pytest.raises(AnimError, match="cannot use another animation"):
        parse_anim_text(
            "ANIM walk\nDELAY 4\nTYPE loop\n"
            'FRAME PREFAB other FROM "other.anim"\n',
            tmp_path / "walk.anim",
        )
    empty = _write_anim(tmp_path / "empty.anim", default_anim_text("empty"))
    load_anim(empty, require_frames=False)
    with pytest.raises(AnimError, match="at least one FRAME"):
        load_anim(empty)


def test_collect_rejects_duplicate_names(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    _write_png(tmp_path / "hero.png")
    _write_png(assets / "hero.png")
    body = (
        "ANIM walk\nDELAY 4\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png"\n'
    )
    _write_anim(tmp_path / "walk.anim", body)
    _write_anim(assets / "other.anim", body)
    with pytest.raises(AnimError, match="duplicate animation name"):
        collect_project_anims(tmp_path, require_frames=True)


def test_unique_stems_and_comments(tmp_path: Path):
    _write_png(tmp_path / "hero.png")
    path = _write_anim(
        tmp_path / "walk.anim",
        "// clip\nANIM walk\nDELAY 6\nTYPE loop\n"
        'FRAME PREFAB hero FROM "hero.png" // first\n',
    )
    docs = collect_project_anims(tmp_path, require_frames=True)
    assert [doc.name for doc in docs] == ["walk"]
    assert docs[0].delay == 6
    assert load_anim(path).frames[0].source_path == "hero.png"
