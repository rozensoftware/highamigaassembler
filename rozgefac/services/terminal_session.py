"""Host shell session for the RozGEfAC Terminal dock (PTY on Linux)."""

from __future__ import annotations

import errno
import fcntl
import os
import signal
import struct
import subprocess
import termios
from pathlib import Path
from typing import Optional

# Linux PTY; Windows ConPTY is deferred.
_IS_WINDOWS = os.name == "nt"


class TerminalSessionError(RuntimeError):
    """Raised when a terminal session cannot be started."""


def default_shell() -> str:
    """Return the platform interactive shell executable.

    Linux: ``/bin/bash``, then ``$SHELL``, then ``/bin/sh``.
    Windows: ``%COMSPEC%`` or ``cmd.exe`` (ConPTY spawn is not implemented yet).
    """
    if _IS_WINDOWS:
        return os.environ.get("COMSPEC") or "cmd.exe"
    bash = Path("/bin/bash")
    if bash.is_file():
        return str(bash)
    env_shell = os.environ.get("SHELL", "").strip()
    if env_shell:
        return env_shell
    return "/bin/sh"


def terminal_cwd(project_root: Optional[Path]) -> Path:
    """Project root when it is a directory; otherwise the process cwd."""
    if project_root is not None:
        root = Path(project_root).expanduser()
        try:
            resolved = root.resolve()
        except OSError:
            resolved = root
        if resolved.is_dir():
            return resolved
    return Path.cwd().resolve()


def _set_winsize(fd: int, rows: int, cols: int) -> None:
    rows = max(1, int(rows))
    cols = max(1, int(cols))
    packed = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, packed)


class TerminalSession:
    """One interactive shell attached to a pseudo-terminal."""

    def __init__(
        self,
        cwd: Path,
        *,
        cols: int = 80,
        rows: int = 24,
        shell: Optional[str] = None,
    ) -> None:
        self._cwd = Path(cwd)
        self._cols = max(1, int(cols))
        self._rows = max(1, int(rows))
        self._shell = shell or default_shell()
        self._master_fd: Optional[int] = None
        self._proc: Optional[subprocess.Popen[bytes]] = None

    @property
    def cwd(self) -> Path:
        return self._cwd

    @property
    def shell(self) -> str:
        return self._shell

    @property
    def master_fd(self) -> Optional[int]:
        return self._master_fd

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        if self.alive:
            return
        self.stop()
        if _IS_WINDOWS:
            raise TerminalSessionError(
                "Windows ConPTY terminal is not implemented yet; "
                f"planned shell is {self._shell}."
            )
        if not self._cwd.is_dir():
            raise TerminalSessionError(f"Terminal cwd is not a directory: {self._cwd}")

        master_fd, slave_fd = os.openpty()  # type: ignore[attr-defined]
        try:
            _set_winsize(slave_fd, self._rows, self._cols)
            env = os.environ.copy()
            env["TERM"] = "xterm-256color"
            env.setdefault("COLORTERM", "truecolor")

            def _preexec() -> None:
                os.setsid()
                fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

            argv = [self._shell]
            # Interactive, non-login: respects ~/.bashrc without a login MOTD.
            if Path(self._shell).name in {"bash", "sh", "dash", "zsh"}:
                argv.append("-i")

            self._proc = subprocess.Popen(
                argv,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=str(self._cwd),
                env=env,
                preexec_fn=_preexec,
                close_fds=True,
            )
        except Exception:
            os.close(master_fd)
            os.close(slave_fd)
            self._proc = None
            raise
        os.close(slave_fd)
        os.set_blocking(master_fd, False)
        self._master_fd = master_fd

    def write(self, data: bytes) -> None:
        if not data or self._master_fd is None:
            return
        view = memoryview(data)
        while view:
            try:
                written = os.write(self._master_fd, view)
            except BlockingIOError:
                continue
            except OSError as exc:
                if exc.errno in {errno.EIO, errno.EBADF}:
                    return
                raise
            view = view[written:]

    def read(self, max_bytes: int = 65536) -> bytes:
        if self._master_fd is None:
            return b""
        try:
            return os.read(self._master_fd, max_bytes)
        except BlockingIOError:
            return b""
        except OSError as exc:
            if exc.errno in {errno.EIO, errno.EBADF}:
                return b""
            raise

    def resize(self, cols: int, rows: int) -> None:
        self._cols = max(1, int(cols))
        self._rows = max(1, int(rows))
        if self._master_fd is None:
            return
        try:
            _set_winsize(self._master_fd, self._rows, self._cols)
        except OSError:
            return
        if self._proc is not None and self._proc.poll() is None:
            try:
                os.killpg(self._proc.pid, signal.SIGWINCH)
            except (ProcessLookupError, PermissionError, OSError):
                pass

    def poll_exit(self) -> Optional[int]:
        if self._proc is None:
            return None
        return self._proc.poll()

    def stop(self) -> None:
        proc = self._proc
        master_fd = self._master_fd
        self._proc = None
        self._master_fd = None
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGHUP)
            except (ProcessLookupError, PermissionError, OSError):
                proc.terminate()
            try:
                proc.wait(timeout=0.6)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.kill()
                try:
                    proc.wait(timeout=0.6)
                except subprocess.TimeoutExpired:
                    pass
        if master_fd is not None:
            try:
                os.close(master_fd)
            except OSError:
                pass
