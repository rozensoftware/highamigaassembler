"""Unit tests for FS-UAE argv / settings helpers (no real emulator required)."""

from __future__ import annotations

from pathlib import Path

import pytest

from rozgefac.services.emulator_launch import (
    EmulatorLaunchError,
    build_fs_uae_argv,
    validate_kickstart,
)
from rozgefac.services.ide_settings import IdeSettings


def test_build_fs_uae_argv_includes_model_kickstart_adf(tmp_path: Path):
    fs = tmp_path / "fs-uae"
    fs.write_text("#!/bin/sh\n", encoding="utf-8")
    fs.chmod(0o755)
    kick = tmp_path / "kick.rom"
    kick.write_bytes(b"\0" * 16)
    adf = tmp_path / "game.adf"
    adf.write_bytes(b"ADF")
    argv = build_fs_uae_argv(
        fs_uae=fs,
        kickstart=kick,
        adf=adf,
        model="A600",
        extra_args="--foo=1 --bar",
    )
    assert argv[0] == str(fs)
    assert "--amiga_model=A600" in argv
    assert f"--kickstart_file={kick}" in argv
    assert f"--floppy_drive_0={adf}" in argv
    assert "--fullscreen=0" in argv
    assert "--foo=1" in argv
    assert "--bar" in argv


def test_validate_kickstart_required(tmp_path: Path):
    with pytest.raises(EmulatorLaunchError):
        validate_kickstart(IdeSettings(emulator_kickstart=""))
    missing = tmp_path / "nope.rom"
    with pytest.raises(EmulatorLaunchError):
        validate_kickstart(IdeSettings(emulator_kickstart=str(missing)))
    kick = tmp_path / "kick.rom"
    kick.write_bytes(b"x")
    assert validate_kickstart(IdeSettings(emulator_kickstart=str(kick))) == kick


def test_ide_settings_emulator_fields_present():
    cfg = IdeSettings(
        emulator_fs_uae="/usr/bin/fs-uae",
        emulator_kickstart="/roms/kick.rom",
        emulator_amiga_model="A500",
        emulator_extra_args="--zoom=1",
    )
    assert cfg.emulator_fs_uae.endswith("fs-uae")
    assert cfg.emulator_amiga_model == "A500"
    assert "zoom" in cfg.emulator_extra_args


def test_find_project_exe_prefers_build_stem(tmp_path: Path):
    from rozgefac.services.emulator_launch import find_project_exe

    build = tmp_path / "build"
    build.mkdir()
    exe = build / "main.exe"
    exe.write_bytes(b"x")
    assert find_project_exe(tmp_path, "main.has") == exe


def test_resolve_nested_build_root(tmp_path: Path):
    from rozgefac.services.emulator_launch import find_project_exe, resolve_build_root

    parent = tmp_path / "testhasc"
    game = parent / "mytestgame"
    build = game / "build"
    build.mkdir(parents=True)
    (game / "Makefile").write_text("all:\n\t@true\n", encoding="utf-8")
    (game / "main.has").write_text("//x\n", encoding="utf-8")
    exe = build / "main.exe"
    exe.write_bytes(b"x")
    (parent / "testhasc.rozproj").write_text("{}\n", encoding="utf-8")
    assert resolve_build_root(parent, "main.has") == game.resolve()
    assert find_project_exe(parent, "main.has") == exe


def test_prepare_project_adf_falls_back_when_make_fails(tmp_path: Path):
    from PySide6.QtCore import QCoreApplication
    import sys

    from rozgefac.services.emulator_launch import EmulatorLaunchService

    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    build = tmp_path / "build"
    build.mkdir()
    exe = build / "main.exe"
    exe.write_bytes(b"MZ")  # placeholder; create_bootable_adf will be mocked
    (tmp_path / "Makefile").write_text("# no all target\n", encoding="utf-8")

    class FakeBuild:
        def make_sync(self, root, target="all", *, cfg=None):
            from rozgefac.services.has_build import BuildResult

            return BuildResult(
                exit_code=2,
                stdout="",
                stderr="make: *** No rule to make target 'all'. Stop.\n",
                command=["make", "all"],
            )

    svc = EmulatorLaunchService()
    calls: list[tuple] = []

    def fake_adf(exe_path, adf_path=None):
        from pathlib import Path

        out = Path(adf_path) if adf_path else Path(exe_path).with_suffix(".adf")
        out.write_bytes(b"ADF")
        calls.append((Path(exe_path), out))
        return out

    import rozgefac.services.emulator_launch as mod

    orig = mod.build_adf_from_exe
    mod.build_adf_from_exe = fake_adf
    try:
        from rozgefac.services.toolchain import ToolchainConfig

        cfg = ToolchainConfig(main_has="main.has")
        adf = svc.prepare_project_adf(tmp_path, cfg=cfg, build=FakeBuild())
        assert adf.is_file()
        assert calls and calls[0][0] == exe
    finally:
        mod.build_adf_from_exe = orig
    del app
