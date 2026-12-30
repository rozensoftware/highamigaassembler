"""Linux FS-UAE / WinUAE launcher: build bootable ADF and kill-and-relaunch."""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from .ide_settings import (
    IdeSettings,
    default_chip_memory_kb,
    normalize_chip_memory_kb,
    normalize_emulator_backend,
    normalize_fast_memory_kb,
    normalize_slow_memory_kb,
)
from .toolchain import ToolchainConfig, load_app_toolchain

log = logging.getLogger(__name__)

# WinUAE chipmem_size is in 512 KiB units. Chip size comes from emulator prefs.
_WINUAE_MODEL_PRESETS: dict[str, dict[str, object]] = {
    "A500": {
        "chipset": "ocs",
        "chipset_compatible": "A500",
        "cpu_model": 68000,
        "cpu_type": "68000",
        "cpu_compatible": True,
        "cpu_24bit_addressing": True,
    },
    "A600": {
        "chipset": "ecs",
        "chipset_compatible": "A600",
        "cpu_model": 68000,
        "cpu_type": "68000",
        "cpu_compatible": True,
        "cpu_24bit_addressing": True,
    },
    "A1200": {
        "chipset": "aga",
        "chipset_compatible": "A1200",
        "cpu_model": 68020,
        "cpu_type": "68ec020",
        "cpu_compatible": True,
        "cpu_24bit_addressing": True,
    },
    "A4000": {
        "chipset": "aga",
        "chipset_compatible": "A4000",
        "cpu_model": 68040,
        "cpu_type": "68040",
        "cpu_compatible": True,
        "cpu_24bit_addressing": False,
    },
}


class EmulatorLaunchError(RuntimeError):
    """User-facing emulator / ADF failure."""


def emulator_display_name(backend: str) -> str:
    return "WinUAE" if normalize_emulator_backend(backend) == "winuae" else "FS-UAE"


def emulator_default_binary_name(backend: str) -> str:
    return "winuae" if normalize_emulator_backend(backend) == "winuae" else "fs-uae"


def discover_emulator_binary_on_path(backend: str) -> str:
    """Absolute path from PATH for the backend's default binary name, or empty."""
    which = shutil.which(emulator_default_binary_name(backend))
    return which or ""


def _resolve_named_binary(
    *,
    configured: str,
    default_names: tuple[str, ...],
    label: str,
) -> Path:
    raw = (configured or "").strip()
    if raw:
        path = Path(raw).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return path
        which = shutil.which(raw)
        if which:
            return Path(which)
        raise EmulatorLaunchError(f"{label} not found or not executable: {raw}")
    for name in default_names:
        which = shutil.which(name)
        if which:
            return Path(which)
    joined = " / ".join(default_names)
    raise EmulatorLaunchError(
        f"{label} not found on PATH ({joined}). "
        f"Set Edit → Preferences → Emulator → {label}."
    )


def resolve_fs_uae(ide: IdeSettings) -> Path:
    return _resolve_named_binary(
        configured=ide.emulator_fs_uae,
        default_names=("fs-uae",),
        label="FS-UAE",
    )


def resolve_winuae(ide: IdeSettings) -> Path:
    return _resolve_named_binary(
        configured=ide.emulator_winuae,
        default_names=("winuae",),
        label="WinUAE",
    )


def resolve_emulator_binary(ide: IdeSettings) -> Path:
    if normalize_emulator_backend(ide.emulator_backend) == "winuae":
        return resolve_winuae(ide)
    return resolve_fs_uae(ide)


# Retail 256/512 KiB Kickstarts reset into the ROM window at $F80000 / $FC0000.
# A600 developer ReCode images reset at $2000D2 and boot to a green screen
# when FS-UAE/WinUAE load them as a normal Kickstart.
_KICKSTART_ROM_SIZES = frozenset({262144, 524288})
_RECODE_RESET_BASE = 0x00200000
_RECODE_RESET_END = 0x00280000


def kickstart_reset_vector(path: Path) -> int | None:
    """Return the 68000 reset PC from a raw Kickstart header, or None."""
    try:
        header = Path(path).read_bytes()[:8]
    except OSError:
        return None
    if len(header) < 8 or header[2:4] != b"\x4e\xf9":
        return None
    return int.from_bytes(header[4:8], "big")


def validate_kickstart(ide: IdeSettings) -> Path:
    raw = (ide.emulator_kickstart or "").strip()
    if not raw:
        raise EmulatorLaunchError(
            "Kickstart ROM path is required (Edit → Preferences → Emulator)."
        )
    path = Path(raw).expanduser()
    if not path.is_file():
        raise EmulatorLaunchError(f"Kickstart ROM not found: {path}")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise EmulatorLaunchError(f"Kickstart ROM not readable: {path}") from exc
    if size in _KICKSTART_ROM_SIZES:
        reset = kickstart_reset_vector(path)
        if reset is not None and _RECODE_RESET_BASE <= reset < _RECODE_RESET_END:
            raise EmulatorLaunchError(
                f"Kickstart ROM {path.name} is a developer ReCode image "
                f"(reset ${reset:06X}). It boots to a green screen on A500/A600/A2000. "
                "Choose a retail Kickstart mapped at $F80000 in "
                "Edit → Preferences → Emulator."
            )
    return path


def winuae_chipmem_size(chip_memory_kb: int) -> int:
    """WinUAE chipmem_size: 0 = 256 KiB, otherwise size / 512 KiB."""
    if chip_memory_kb == 256:
        return 0
    return chip_memory_kb // 512


def resolved_emulator_memory(
    *,
    model: str = "A600",
    chip_memory_kb: int | None = None,
    slow_memory_kb: int | None = None,
    fast_memory_kb: int | None = None,
) -> tuple[int, int, int]:
    """Return chip/slow/fast RAM in KiB for the machine being launched."""
    chip = normalize_chip_memory_kb(
        default_chip_memory_kb(model) if chip_memory_kb is None else chip_memory_kb,
        model,
    )
    slow = normalize_slow_memory_kb(0 if slow_memory_kb is None else slow_memory_kb)
    fast = normalize_fast_memory_kb(0 if fast_memory_kb is None else fast_memory_kb)
    return chip, slow, fast


def build_fs_uae_argv(
    *,
    fs_uae: Path,
    kickstart: Path,
    adf: Path,
    model: str = "A600",
    extra_args: str = "",
    keyboard_joystick: bool = True,
    chip_memory_kb: int | None = None,
    slow_memory_kb: int | None = None,
    fast_memory_kb: int | None = None,
) -> list[str]:
    chip, slow, fast = resolved_emulator_memory(
        model=model,
        chip_memory_kb=chip_memory_kb,
        slow_memory_kb=slow_memory_kb,
        fast_memory_kb=fast_memory_kb,
    )
    args = [
        str(fs_uae),
        f"--amiga_model={model or 'A600'}",
        f"--kickstart_file={kickstart}",
        f"--floppy_drive_0={adf}",
        f"--chip_memory={chip}",
        f"--slow_memory={slow}",
        f"--fast_memory={fast}",
        "--fullscreen=0",
    ]
    if keyboard_joystick:
        # Cursors + Right Ctrl / Right Alt as fire on Amiga joystick port 1.
        args.append("--joystick_port_0=mouse")
        args.append("--joystick_port_1=keyboard")
    extra = (extra_args or "").strip()
    if extra:
        args.extend(shlex.split(extra))
    return args


def winuae_config_path_for_adf(adf: Path) -> Path:
    adf = Path(adf)
    return adf.with_name(f"{adf.stem}.rozgefac.uae")


def build_winuae_config_text(
    *,
    kickstart: Path,
    adf: Path,
    model: str = "A600",
    keyboard_joystick: bool = True,
    chip_memory_kb: int | None = None,
    slow_memory_kb: int | None = None,
    fast_memory_kb: int | None = None,
) -> str:
    key = (model or "A600").strip().upper() or "A600"
    preset = _WINUAE_MODEL_PRESETS.get(key, _WINUAE_MODEL_PRESETS["A600"])
    chip, slow, fast = resolved_emulator_memory(
        model=model,
        chip_memory_kb=chip_memory_kb,
        slow_memory_kb=slow_memory_kb,
        fast_memory_kb=fast_memory_kb,
    )
    lines = [
        "; Generated by RozGEfAC — do not edit by hand (overwritten on each Run).",
        "use_gui=no",
        f"kickstart_rom_file={Path(kickstart).resolve()}",
        f"floppy0={Path(adf).resolve()}",
        "floppy0type=0",
        "nr_floppies=1",
        f"chipmem_size={winuae_chipmem_size(chip)}",
        f"bogomem_size={slow // 256}",
        f"fastmem_size={fast // 1024}",
        f"chipset={preset['chipset']}",
        f"chipset_compatible={preset['chipset_compatible']}",
        f"cpu_model={int(preset['cpu_model'])}",  # type: ignore[arg-type]
        f"cpu_type={preset['cpu_type']}",
        f"cpu_compatible={'true' if preset['cpu_compatible'] else 'false'}",
        f"cpu_24bit_addressing={'true' if preset['cpu_24bit_addressing'] else 'false'}",
    ]
    if keyboard_joystick:
        # kbd2 = cursor keys; Right Ctrl / Right Alt = fire (not kbd1 numpad).
        lines.extend(
            [
                "joyport0=mouse",
                "joyport1=kbd2",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def write_winuae_config(
    path: Path,
    *,
    kickstart: Path,
    adf: Path,
    model: str = "A600",
    keyboard_joystick: bool = True,
    chip_memory_kb: int | None = None,
    slow_memory_kb: int | None = None,
    fast_memory_kb: int | None = None,
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        build_winuae_config_text(
            kickstart=kickstart,
            adf=adf,
            model=model,
            keyboard_joystick=keyboard_joystick,
            chip_memory_kb=chip_memory_kb,
            slow_memory_kb=slow_memory_kb,
            fast_memory_kb=fast_memory_kb,
        ),
        encoding="utf-8",
    )
    return path


def build_winuae_argv(
    *,
    winuae: Path,
    kickstart: Path,
    adf: Path,
    model: str = "A600",
    extra_args: str = "",
    keyboard_joystick: bool = True,
    chip_memory_kb: int | None = None,
    slow_memory_kb: int | None = None,
    fast_memory_kb: int | None = None,
    config_path: Path | None = None,
) -> list[str]:
    cfg = write_winuae_config(
        Path(config_path) if config_path else winuae_config_path_for_adf(adf),
        kickstart=kickstart,
        adf=adf,
        model=model,
        keyboard_joystick=keyboard_joystick,
        chip_memory_kb=chip_memory_kb,
        slow_memory_kb=slow_memory_kb,
        fast_memory_kb=fast_memory_kb,
    )
    args = [str(winuae), "-f", str(cfg.resolve())]
    extra = (extra_args or "").strip()
    if extra:
        args.extend(shlex.split(extra))
    return args


def build_emulator_argv(ide: IdeSettings, adf: Path) -> list[str]:
    kick = validate_kickstart(ide)
    model = ide.emulator_amiga_model or "A600"
    extra = ide.emulator_extra_args or ""
    kbd_joy = bool(ide.emulator_keyboard_joystick)
    chip, slow, fast = resolved_emulator_memory(
        model=model,
        chip_memory_kb=ide.emulator_chip_memory_kb,
        slow_memory_kb=ide.emulator_slow_memory_kb,
        fast_memory_kb=ide.emulator_fast_memory_kb,
    )
    backend = normalize_emulator_backend(ide.emulator_backend)
    if backend == "winuae":
        return build_winuae_argv(
            winuae=resolve_winuae(ide),
            kickstart=kick,
            adf=adf,
            model=model,
            extra_args=extra,
            keyboard_joystick=kbd_joy,
            chip_memory_kb=chip,
            slow_memory_kb=slow,
            fast_memory_kb=fast,
        )
    return build_fs_uae_argv(
        fs_uae=resolve_fs_uae(ide),
        kickstart=kick,
        adf=adf,
        model=model,
        extra_args=extra,
        keyboard_joystick=kbd_joy,
        chip_memory_kb=chip,
        slow_memory_kb=slow,
        fast_memory_kb=fast,
    )


def _exe_score(root: Path, main_has: str) -> int:
    """Higher = better Amiga build directory candidate."""
    score = 0
    if (root / "Makefile").is_file():
        score += 10
    try:
        find_project_exe_in(root, main_has)
        score += 50
    except EmulatorLaunchError:
        pass
    if (root / "main.has").is_file() or (root / Path(main_has).name).is_file():
        score += 5
    if (root / f"{root.name}.rozproj").is_file():
        score += 2
    return score


def find_project_exe_in(project_root: Path, main_has: str = "main.has") -> Path:
    """Locate a linked Amiga hunk exe under one directory (build/ or root)."""
    project_root = Path(project_root)
    stem = Path(main_has).stem if main_has else "main"
    if not stem:
        stem = "main"
    candidates = [
        project_root / "build" / f"{stem}.exe",
        project_root / f"{stem}.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    build = project_root / "build"
    if build.is_dir():
        exes = sorted(p for p in build.glob("*.exe") if p.is_file())
        if exes:
            return exes[0]
    root_exes = sorted(p for p in project_root.glob("*.exe") if p.is_file())
    if root_exes:
        return root_exes[0]
    raise EmulatorLaunchError(
        f"Project executable not found under {project_root} "
        f"(tried build/{stem}.exe and *.exe). Build the project first."
    )


def resolve_build_root(project_root: Path, main_has: str = "main.has") -> Path:
    """Pick the directory that actually holds Makefile / build/*.exe.

    Handles nested layouts like ``testhasc/mytestgame/`` when the IDE opened the parent.
    """
    project_root = Path(project_root).resolve()
    main_has = main_has or "main.has"
    if _exe_score(project_root, main_has) >= 50:
        return project_root
    if (project_root / "Makefile").is_file():
        return project_root

    best: Path | None = None
    best_score = 0
    try:
        children = sorted(p for p in project_root.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        children = []
    for child in children:
        score = _exe_score(child, main_has)
        if score > best_score:
            best_score = score
            best = child
    if best is not None and best_score >= 50:
        return best
    if best is not None and best_score >= 10:
        return best
    return project_root


def find_project_exe(project_root: Path, main_has: str = "main.has") -> Path:
    """Locate exe, searching nested build roots if needed."""
    root = resolve_build_root(project_root, main_has)
    try:
        return find_project_exe_in(root, main_has)
    except EmulatorLaunchError:
        # Last resort: any build/*.exe one level down
        project_root = Path(project_root)
        for child in sorted(p for p in project_root.iterdir() if p.is_dir()):
            try:
                return find_project_exe_in(child, main_has)
            except EmulatorLaunchError:
                continue
        raise EmulatorLaunchError(
            f"Project executable not found under {project_root} "
            "(or a game subdirectory). Build the project first (Ctrl+B), "
            "or open the folder that contains Makefile / build/*.exe."
        ) from None


def build_adf_from_exe(exe: Path, adf: Path | None = None) -> Path:
    """Wrap hasc.amiga_toolchain.create_bootable_adf."""
    from hasc.amiga_toolchain import ToolchainError, create_bootable_adf

    exe = Path(exe).resolve()
    out = Path(adf) if adf else exe.with_suffix(".adf")
    try:
        return create_bootable_adf(out, exe)
    except ToolchainError as exc:
        raise EmulatorLaunchError(str(exc)) from exc


def build_adf_from_has(
    source: Path,
    *,
    cfg: ToolchainConfig,
    out_adf: Path,
    cpu: str = "68000",
) -> Path:
    """Compile current .has to a bootable ADF via hasc --adf."""
    source = Path(source).resolve()
    out_adf = Path(out_adf)
    out_adf.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    pp = cfg.pythonpath_for_build()
    if pp:
        env["PYTHONPATH"] = pp + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [
        cfg.python,
        "-m",
        "hasc.cli",
        str(source),
        "--cpu",
        cpu,
        "--adf",
        str(out_adf),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
        env=env,
        cwd=str(cfg.resolved_has_root() or source.parent),
    )
    if proc.returncode != 0 or not out_adf.is_file():
        raise EmulatorLaunchError(
            proc.stderr or proc.stdout or f"hasc --adf failed for {source}"
        )
    return out_adf


class EmulatorLaunchService(QObject):
    """Own one emulator QProcess (FS-UAE or WinUAE); kill-and-relaunch on each Run."""

    started = Signal(str)  # cmdline
    finished = Signal(int)
    error = Signal(str)
    output = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._last_adf: Path | None = None
        self._backend_label: str = "Emulator"

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning

    @property
    def last_adf(self) -> Path | None:
        return self._last_adf

    def stop(self) -> None:
        if self._process is None:
            return
        proc = self._process
        self._process = None
        if proc.state() != QProcess.ProcessState.NotRunning:
            proc.terminate()
            if not proc.waitForFinished(1500):
                proc.kill()
                proc.waitForFinished(2000)
        proc.deleteLater()
        self.output.emit(f"{self._backend_label} stopped\n")

    def run_adf(self, adf: Path, ide: IdeSettings) -> list[str]:
        """Kill any prior session and launch the selected emulator with ``adf``. Returns argv."""
        adf = Path(adf).resolve()
        if not adf.is_file():
            raise EmulatorLaunchError(f"ADF not found: {adf}")
        label = emulator_display_name(ide.emulator_backend)
        self._backend_label = label
        argv = build_emulator_argv(ide, adf)
        self.stop()
        proc = QProcess(self)
        proc.setProgram(argv[0])
        proc.setArguments(argv[1:])
        proc.setWorkingDirectory(str(adf.parent))
        proc.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        proc.readyReadStandardOutput.connect(self._read_stdout)
        proc.readyReadStandardError.connect(self._read_stderr)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_proc_error)
        self._process = proc
        self._last_adf = adf
        cmdline = " ".join(shlex.quote(a) for a in argv)
        log.info("Starting %s: %s", label, cmdline)
        self.output.emit(f"$ {cmdline}\n")
        self.started.emit(cmdline)
        proc.start()
        if not proc.waitForStarted(8000):
            self._process = None
            raise EmulatorLaunchError(f"Failed to start {label}: {argv[0]}")
        return argv

    def prepare_project_adf(
        self,
        project_root: Path,
        *,
        cfg: ToolchainConfig | None = None,
        build: Optional[object] = None,
    ) -> Path:
        """Optionally ``make all``, then create ADF beside an existing/linked exe.

        If ``make all`` fails (e.g. custom Makefile without an ``all`` target) but an
        executable is already present, continue with that binary so Run still works.
        """
        cfg = cfg or load_app_toolchain()
        project_root = Path(project_root)
        main_has = cfg.main_has or "main.has"
        build_root = resolve_build_root(project_root, main_has)
        if build_root != project_root.resolve():
            self.output.emit(f"Using nested build root: {build_root}\n")

        makefile = build_root / "Makefile"
        make_error = ""
        if makefile.is_file():
            if build is not None and hasattr(build, "make_sync"):
                result = build.make_sync(build_root, "all", cfg=cfg)
                if getattr(result, "exit_code", 1) != 0:
                    make_error = (
                        getattr(result, "stderr", None)
                        or getattr(result, "stdout", None)
                        or "make failed"
                    )[-2000:]
            else:
                cmd = [cfg.make or "make", "-C", str(build_root), "all"]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    check=False,
                    cwd=str(build_root),
                    env=os.environ.copy(),
                )
                if proc.returncode != 0:
                    make_error = (proc.stderr or proc.stdout or "make failed")[-2000:]
        else:
            self.output.emit(
                f"No Makefile in {build_root}; using existing executable if present\n"
            )

        try:
            exe = find_project_exe_in(build_root, main_has)
        except EmulatorLaunchError:
            try:
                exe = find_project_exe(project_root, main_has)
            except EmulatorLaunchError:
                if make_error:
                    raise EmulatorLaunchError(make_error) from None
                raise

        if make_error:
            self.output.emit(
                "make all failed; using existing executable "
                f"{exe} ({make_error.splitlines()[0] if make_error else 'error'})\n"
            )

        adf = exe.with_suffix(".adf")
        self.output.emit(f"Creating ADF from {exe.name} → {adf.name}\n")
        return build_adf_from_exe(exe, adf)

    def prepare_has_adf(
        self,
        source: Path,
        *,
        cfg: ToolchainConfig | None = None,
        out_dir: Path | None = None,
        cpu: str = "68000",
    ) -> Path:
        cfg = cfg or load_app_toolchain()
        source = Path(source)
        out_dir = Path(out_dir) if out_dir else source.parent / "build"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_adf = out_dir / f"{source.stem}.adf"
        self.output.emit(f"Building ADF from {source.name}\n")
        return build_adf_from_has(source, cfg=cfg, out_adf=out_adf, cpu=cpu)

    def _read_stdout(self) -> None:
        if self._process:
            text = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
            if text:
                self.output.emit(text)

    def _read_stderr(self) -> None:
        if self._process:
            text = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace")
            if text:
                self.output.emit(text)

    def _on_finished(self, code: int, _status) -> None:  # noqa: ANN001
        self._process = None
        self.finished.emit(int(code))
        self.output.emit(f"{self._backend_label} exited ({code})\n")

    def _on_proc_error(self, _err: QProcess.ProcessError) -> None:
        if self._process is not None:
            self.error.emit(self._process.errorString())
