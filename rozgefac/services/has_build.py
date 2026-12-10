"""Invoke make / hasc using the resolved HAS toolchain."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from .toolchain import ToolchainConfig, load_app_toolchain

log = logging.getLogger(__name__)


@dataclass
class BuildResult:
    exit_code: int
    stdout: str
    stderr: str
    command: list[str]


class HasBuildService(QObject):
    """Run ``make`` or ``python -m hasc.cli`` asynchronously or synchronously."""

    build_started = Signal(str)
    build_finished = Signal(object)  # BuildResult
    build_output = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._process: Optional[QProcess] = None
        self._toolchain: ToolchainConfig = load_app_toolchain()

    def set_toolchain(self, cfg: ToolchainConfig) -> None:
        self._toolchain = cfg

    def toolchain(self) -> ToolchainConfig:
        return self._toolchain

    def _env_for(self, cfg: ToolchainConfig) -> dict[str, str]:
        env = os.environ.copy()
        pp = cfg.pythonpath_for_build()
        if pp:
            env["PYTHONPATH"] = pp + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        return env

    def build_has_sync(
        self,
        source: Path,
        output: Optional[Path] = None,
        extra_args: Optional[Sequence[str]] = None,
        *,
        cfg: Optional[ToolchainConfig] = None,
    ) -> BuildResult:
        cfg = cfg or self._toolchain
        source = Path(source)
        out = Path(output) if output else source.with_suffix(".s")
        cmd = [
            cfg.python,
            "-m",
            "hasc.cli",
            str(source),
            "-o",
            str(out),
        ]
        if extra_args:
            cmd.extend(extra_args)

        import subprocess

        self.build_started.emit(" ".join(cmd))
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            env=self._env_for(cfg),
        )
        result = BuildResult(
            exit_code=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            command=cmd,
        )
        if result.stdout:
            self.build_output.emit(result.stdout)
        if result.stderr:
            self.build_output.emit(result.stderr)
        self.build_finished.emit(result)
        return result

    # Back-compat alias used by M1 HAS editor plugin
    def build_sync(
        self,
        source: Path,
        output: Optional[Path] = None,
        extra_args: Optional[Sequence[str]] = None,
    ) -> BuildResult:
        return self.build_has_sync(source, output, extra_args)

    def make_async(
        self,
        project_root: Path,
        target: str = "all",
        *,
        cfg: Optional[ToolchainConfig] = None,
    ) -> None:
        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self.build_output.emit("Build already running\n")
            return

        cfg = cfg or self._toolchain
        project_root = Path(project_root)
        make_bin = cfg.make or "make"
        args = ["-C", str(project_root), target]

        self._process = QProcess(self)
        self._process.setProgram(make_bin)
        self._process.setArguments(args)
        self._process.setWorkingDirectory(str(project_root))

        qenv = QProcessEnvironment.systemEnvironment()
        for key, value in self._env_for(cfg).items():
            qenv.insert(key, value)
        self._process.setProcessEnvironment(qenv)

        self._process.readyReadStandardOutput.connect(self._read_stdout)
        self._process.readyReadStandardError.connect(self._read_stderr)
        self._process.finished.connect(self._on_finished)
        cmdline = f"{make_bin} {' '.join(args)}"
        self.build_started.emit(cmdline)
        self.build_output.emit(f"$ {cmdline}\n")
        self._process.start()

    def make_sync(
        self,
        project_root: Path,
        target: str = "all",
        *,
        cfg: Optional[ToolchainConfig] = None,
    ) -> BuildResult:
        import subprocess

        cfg = cfg or self._toolchain
        project_root = Path(project_root)
        cmd = [cfg.make or "make", "-C", str(project_root), target]
        self.build_started.emit(" ".join(cmd))
        self.build_output.emit(f"$ {' '.join(cmd)}\n")
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            env=self._env_for(cfg),
            cwd=str(project_root),
        )
        if proc.stdout:
            self.build_output.emit(proc.stdout)
        if proc.stderr:
            self.build_output.emit(proc.stderr)
        result = BuildResult(
            exit_code=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            command=cmd,
        )
        self.build_finished.emit(result)
        return result

    def _read_stdout(self) -> None:
        if self._process:
            text = bytes(self._process.readAllStandardOutput()).decode("utf-8", errors="replace")
            self.build_output.emit(text)

    def _read_stderr(self) -> None:
        if self._process:
            text = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace")
            self.build_output.emit(text)

    def _on_finished(self, exit_code: int, _status) -> None:  # noqa: ANN001
        result = BuildResult(exit_code=exit_code, stdout="", stderr="", command=[])
        self.build_finished.emit(result)
