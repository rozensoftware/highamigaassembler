"""Linux FS-UAE launcher: build bootable ADF and kill-and-relaunch emulator."""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from .ide_settings import IdeSettings
from .toolchain import ToolchainConfig, load_app_toolchain

log = logging.getLogger(__name__)


class EmulatorLaunchError(RuntimeError):
    """User-facing emulator / ADF failure."""


def resolve_fs_uae(ide: IdeSettings) -> Path:
    raw = (ide.emulator_fs_uae or "").strip()
    if raw:
        path = Path(raw).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return path
        which = shutil.which(raw)
        if which:
            return Path(which)
        raise EmulatorLaunchError(f"FS-UAE not found or not executable: {raw}")
    which = shutil.which("fs-uae")
    if which:
        return Path(which)
    raise EmulatorLaunchError(
        "FS-UAE not found on PATH. Set Edit → Preferences → Emulator → FS-UAE."
    )


def validate_kickstart(ide: IdeSettings) -> Path:
    raw = (ide.emulator_kickstart or "").strip()
    if not raw:
        raise EmulatorLaunchError(
            "Kickstart ROM path is required (Edit → Preferences → Emulator)."
        )
    path = Path(raw).expanduser()
    if not path.is_file():
        raise EmulatorLaunchError(f"Kickstart ROM not found: {path}")
    return path


def build_fs_uae_argv(
    *,
    fs_uae: Path,
    kickstart: Path,
    adf: Path,
    model: str = "A600",
    extra_args: str = "",
) -> list[str]:
    args = [
        str(fs_uae),
        f"--amiga_model={model or 'A600'}",
        f"--kickstart_file={kickstart}",
        f"--floppy_drive_0={adf}",
        "--fullscreen=0",
    ]
    extra = (extra_args or "").strip()
    if extra:
        args.extend(shlex.split(extra))
    return args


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
    """Own one FS-UAE QProcess; kill-and-relaunch on each Run."""

    started = Signal(str)  # cmdline
    finished = Signal(int)
    error = Signal(str)
    output = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._last_adf: Path | None = None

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
        self.output.emit("FS-UAE stopped\n")

    def run_adf(self, adf: Path, ide: IdeSettings) -> list[str]:
        """Kill any prior session and launch FS-UAE with ``adf``. Returns argv."""
        adf = Path(adf).resolve()
        if not adf.is_file():
            raise EmulatorLaunchError(f"ADF not found: {adf}")
        fs_uae = resolve_fs_uae(ide)
        kick = validate_kickstart(ide)
        argv = build_fs_uae_argv(
            fs_uae=fs_uae,
            kickstart=kick,
            adf=adf,
            model=ide.emulator_amiga_model or "A600",
            extra_args=ide.emulator_extra_args or "",
        )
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
        log.info("Starting FS-UAE: %s", cmdline)
        self.output.emit(f"$ {cmdline}\n")
        self.started.emit(cmdline)
        proc.start()
        if not proc.waitForStarted(8000):
            self._process = None
            raise EmulatorLaunchError(f"Failed to start FS-UAE: {argv[0]}")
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
        self.output.emit(f"FS-UAE exited ({code})\n")

    def _on_proc_error(self, _err: QProcess.ProcessError) -> None:
        if self._process is not None:
            self.error.emit(self._process.errorString())
