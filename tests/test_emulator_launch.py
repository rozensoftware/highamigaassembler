"""Unit tests for FS-UAE / WinUAE argv / settings helpers (no real emulator required)."""

from __future__ import annotations

from pathlib import Path

import pytest

from rozgefac.services.emulator_launch import (
    EmulatorLaunchError,
    build_emulator_argv,
    build_fs_uae_argv,
    build_winuae_argv,
    build_winuae_config_text,
    validate_kickstart,
    winuae_config_path_for_adf,
)
from rozgefac.services.ide_settings import IdeSettings, normalize_emulator_backend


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
        keyboard_joystick=True,
    )
    assert argv[0] == str(fs)
    assert "--amiga_model=A600" in argv
    assert f"--kickstart_file={kick}" in argv
    assert f"--floppy_drive_0={adf}" in argv
    assert "--fullscreen=0" in argv
    assert "--chip_memory=2048" in argv
    assert "--slow_memory=0" in argv
    assert "--fast_memory=0" in argv
    assert "--joystick_port_0=mouse" in argv
    assert "--joystick_port_1=keyboard" in argv
    assert "--foo=1" in argv
    assert "--bar" in argv

    argv_mem = build_fs_uae_argv(
        fs_uae=fs,
        kickstart=kick,
        adf=adf,
        model="A600",
        chip_memory_kb=2048,
        slow_memory_kb=512,
        fast_memory_kb=4096,
    )
    assert "--chip_memory=2048" in argv_mem
    assert "--slow_memory=512" in argv_mem
    assert "--fast_memory=4096" in argv_mem

    argv_off = build_fs_uae_argv(
        fs_uae=fs,
        kickstart=kick,
        adf=adf,
        keyboard_joystick=False,
    )
    assert "--joystick_port_1=keyboard" not in argv_off


def test_build_winuae_argv_writes_config_and_uses_dash_f(tmp_path: Path):
    winuae = tmp_path / "winuae"
    winuae.write_text("#!/bin/sh\n", encoding="utf-8")
    winuae.chmod(0o755)
    kick = tmp_path / "kick.rom"
    kick.write_bytes(b"\0" * 16)
    adf = tmp_path / "game.adf"
    adf.write_bytes(b"ADF")
    argv = build_winuae_argv(
        winuae=winuae,
        kickstart=kick,
        adf=adf,
        model="A600",
        extra_args="-s gfx_width=640",
        keyboard_joystick=True,
    )
    cfg = winuae_config_path_for_adf(adf)
    assert argv[0] == str(winuae)
    assert argv[1:3] == ["-f", str(cfg.resolve())]
    assert "-s" in argv and "gfx_width=640" in argv
    text = cfg.read_text(encoding="utf-8")
    assert "use_gui=no" in text
    assert f"kickstart_rom_file={kick.resolve()}" in text
    assert f"floppy0={adf.resolve()}" in text
    assert "chipset_compatible=A600" in text
    assert "cpu_model=68000" in text
    assert "chipmem_size=4" in text
    assert "bogomem_size=0" in text
    assert "fastmem_size=0" in text
    assert "joyport0=mouse" in text
    assert "joyport1=kbd2" in text


def test_winuae_config_presets_by_model():
    kick = Path("/roms/kick.rom")
    adf = Path("/tmp/game.adf")
    a1200 = build_winuae_config_text(kickstart=kick, adf=adf, model="A1200")
    assert "chipset=aga" in a1200
    assert "chipset_compatible=A1200" in a1200
    assert "cpu_model=68020" in a1200
    a500 = build_winuae_config_text(kickstart=kick, adf=adf, model="A500")
    assert "chipset=ocs" in a500
    assert "chipmem_size=1" in a500
    custom = build_winuae_config_text(
        kickstart=kick,
        adf=adf,
        model="A600",
        chip_memory_kb=2048,
        slow_memory_kb=512,
        fast_memory_kb=2048,
    )
    assert "chipmem_size=4" in custom
    assert "bogomem_size=2" in custom
    assert "fastmem_size=2" in custom
    chip256 = build_winuae_config_text(
        kickstart=kick, adf=adf, model="A600", chip_memory_kb=256
    )
    assert "chipmem_size=0" in chip256
    no_joy = build_winuae_config_text(
        kickstart=kick, adf=adf, model="A600", keyboard_joystick=False
    )
    assert "joyport1=kbd2" not in no_joy


def test_build_emulator_argv_selects_backend(tmp_path: Path):
    fs = tmp_path / "fs-uae"
    fs.write_text("#!/bin/sh\n", encoding="utf-8")
    fs.chmod(0o755)
    winuae = tmp_path / "winuae"
    winuae.write_text("#!/bin/sh\n", encoding="utf-8")
    winuae.chmod(0o755)
    kick = tmp_path / "kick.rom"
    kick.write_bytes(b"\0" * 16)
    adf = tmp_path / "game.adf"
    adf.write_bytes(b"ADF")

    fs_argv = build_emulator_argv(
        IdeSettings(
            emulator_backend="fs-uae",
            emulator_fs_uae=str(fs),
            emulator_kickstart=str(kick),
            emulator_amiga_model="A600",
            emulator_chip_memory_kb=2048,
            emulator_slow_memory_kb=512,
            emulator_fast_memory_kb=1024,
        ),
        adf,
    )
    assert fs_argv[0] == str(fs)
    assert any(a.startswith("--amiga_model=") for a in fs_argv)
    assert "--chip_memory=2048" in fs_argv
    assert "--slow_memory=512" in fs_argv
    assert "--fast_memory=1024" in fs_argv

    win_argv = build_emulator_argv(
        IdeSettings(
            emulator_backend="winuae",
            emulator_winuae=str(winuae),
            emulator_kickstart=str(kick),
            emulator_amiga_model="A600",
            emulator_chip_memory_kb=2048,
            emulator_slow_memory_kb=512,
            emulator_fast_memory_kb=1024,
        ),
        adf,
    )
    assert win_argv[0] == str(winuae)
    assert win_argv[1] == "-f"
    win_text = winuae_config_path_for_adf(adf).read_text(encoding="utf-8")
    assert "chipmem_size=4" in win_text
    assert "bogomem_size=2" in win_text
    assert "fastmem_size=1" in win_text


def test_normalize_emulator_backend():
    assert normalize_emulator_backend("WinUAE") == "winuae"
    assert normalize_emulator_backend("fs_uae") == "fs-uae"
    assert normalize_emulator_backend("") == "fs-uae"


def test_discover_emulator_binary_on_path(monkeypatch, tmp_path: Path):
    from rozgefac.services.emulator_launch import (
        discover_emulator_binary_on_path,
        emulator_default_binary_name,
    )

    assert emulator_default_binary_name("winuae") == "winuae"
    assert emulator_default_binary_name("fs-uae") == "fs-uae"

    winuae = tmp_path / "winuae"
    winuae.write_text("#!/bin/sh\n")
    winuae.chmod(0o755)

    def _which(name: str):
        if name == "winuae":
            return str(winuae)
        return None

    monkeypatch.setattr("rozgefac.services.emulator_launch.shutil.which", _which)
    assert discover_emulator_binary_on_path("winuae") == str(winuae)
    assert discover_emulator_binary_on_path("fs-uae") == ""


def test_validate_kickstart_required(tmp_path: Path):
    with pytest.raises(EmulatorLaunchError):
        validate_kickstart(IdeSettings(emulator_kickstart=""))
    missing = tmp_path / "nope.rom"
    with pytest.raises(EmulatorLaunchError):
        validate_kickstart(IdeSettings(emulator_kickstart=str(missing)))
    kick = tmp_path / "kick.rom"
    kick.write_bytes(b"x")
    assert validate_kickstart(IdeSettings(emulator_kickstart=str(kick))) == kick


def _kick_header(reset: int) -> bytes:
    return b"\x11\x14\x4e\xf9" + reset.to_bytes(4, "big") + b"\x00" * (524288 - 8)


def test_validate_kickstart_rejects_recode_reset(tmp_path: Path):
    retail = tmp_path / "retail.rom"
    retail.write_bytes(_kick_header(0x00F800D2))
    assert validate_kickstart(IdeSettings(emulator_kickstart=str(retail))) == retail

    recode = tmp_path / "recode.rom"
    recode.write_bytes(_kick_header(0x002000D2))
    with pytest.raises(EmulatorLaunchError, match="ReCode"):
        validate_kickstart(IdeSettings(emulator_kickstart=str(recode)))


def test_ide_settings_emulator_fields_present():
    cfg = IdeSettings(
        emulator_backend="winuae",
        emulator_fs_uae="/usr/bin/fs-uae",
        emulator_winuae="/usr/bin/winuae",
        emulator_kickstart="/roms/kick.rom",
        emulator_amiga_model="A500",
        emulator_chip_memory_kb=512,
        emulator_slow_memory_kb=512,
        emulator_fast_memory_kb=1024,
        emulator_extra_args="--zoom=1",
    )
    assert cfg.emulator_backend == "winuae"
    assert cfg.emulator_fs_uae.endswith("fs-uae")
    assert cfg.emulator_winuae.endswith("winuae")
    assert cfg.emulator_amiga_model == "A500"
    assert cfg.emulator_chip_memory_kb == 512
    assert cfg.emulator_slow_memory_kb == 512
    assert cfg.emulator_fast_memory_kb == 1024
    assert "zoom" in cfg.emulator_extra_args


def test_preferences_dialog_roundtrips_emulator_memory():
    import os
    import sys

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from rozgefac.ui.preferences_dialog import PreferencesDialog

    app = QApplication.instance() or QApplication(sys.argv)
    dlg = PreferencesDialog(
        initial_ide=IdeSettings(
            emulator_amiga_model="A600",
            emulator_chip_memory_kb=2048,
            emulator_slow_memory_kb=512,
            emulator_fast_memory_kb=4096,
        )
    )
    saved = dlg.ide_settings()
    assert saved.emulator_chip_memory_kb == 2048
    assert saved.emulator_slow_memory_kb == 512
    assert saved.emulator_fast_memory_kb == 4096
    dlg._model.setCurrentText("A1200")
    assert dlg.ide_settings().emulator_chip_memory_kb == 2048
    dlg._model.setCurrentText("A500")
    assert dlg.ide_settings().emulator_chip_memory_kb == 512
    dlg.close()
    del app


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
