"""Host Terminal dock: shell picker, cwd, PTY smoke, bottom layout."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from rozgefac.core.registry import BUILTIN_PLUGIN_MODULES
from rozgefac.services.terminal_session import (
    TerminalSession,
    default_shell,
    terminal_cwd,
)

pytest.importorskip("PySide6")


def test_default_shell_linux_prefers_bash():
    if os.name == "nt":
        pytest.skip("Linux shell picker")
    if Path("/bin/bash").is_file():
        assert default_shell() == "/bin/bash"
    else:
        assert default_shell()


def test_terminal_cwd_uses_project_root(tmp_path: Path):
    assert terminal_cwd(tmp_path) == tmp_path.resolve()
    missing = tmp_path / "nope"
    assert terminal_cwd(missing) == Path.cwd().resolve()
    assert terminal_cwd(None) == Path.cwd().resolve()


def test_builtin_terminal_registered_after_build_log():
    build = BUILTIN_PLUGIN_MODULES.index("rozgefac.plugins.builtin_build_log.plugin")
    term = BUILTIN_PLUGIN_MODULES.index("rozgefac.plugins.builtin_terminal.plugin")
    assert term == build + 1


@pytest.mark.skipif(os.name == "nt", reason="Linux PTY session")
def test_pty_pwd_runs_in_project_dir(tmp_path: Path):
    session = TerminalSession(tmp_path, cols=80, rows=24)
    session.start()
    try:
        assert session.alive
        # Drain the prompt, then ask for cwd.
        deadline = time.time() + 3.0
        buf = b""
        while time.time() < deadline and b"$" not in buf and b"#" not in buf:
            buf += session.read()
            time.sleep(0.02)
        session.write(b"pwd\n")
        out = b""
        needle = str(tmp_path.resolve()).encode()
        deadline = time.time() + 3.0
        while time.time() < deadline and needle not in out:
            chunk = session.read()
            if chunk:
                out += chunk
            else:
                time.sleep(0.02)
        assert needle in out, out.decode("utf-8", errors="replace")
    finally:
        session.stop()
        assert not session.alive


@pytest.fixture()
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_bootstrap_places_terminal_beside_build_log(qapp):
    from PySide6.QtWidgets import QDockWidget

    from rozgefac.app import AppCore

    core = AppCore()
    window = core.bootstrap(qapp)
    window.show()
    qapp.processEvents()
    try:
        build = window.findChild(QDockWidget, "build_log")
        term = window.findChild(QDockWidget, "terminal")
        assert build is not None
        assert term is not None
        assert build.isVisible()
        assert term.isVisible()
        # Side by side: Terminal sits to the right of Build Log, not stacked/tabbed.
        assert term.geometry().x() > build.geometry().x()
        assert abs(term.geometry().y() - build.geometry().y()) < 48
        panel = term.widget()
        assert panel is not None
        assert hasattr(panel, "shutdown")
        panel.shutdown()
    finally:
        window.close()
        qapp.processEvents()


def test_project_changed_restarts_only_when_root_changes(qapp, tmp_path: Path):
    from rozgefac.app import AppCore

    core = AppCore()
    window = core.bootstrap(qapp)
    try:
        from PySide6.QtWidgets import QDockWidget

        dock = window.findChild(QDockWidget, "terminal")
        panel = dock.widget()
        first = panel._session_cwd
        # Asset-style project_changed with the same (no) root must keep the shell.
        core.services.get("selection").notify_project_changed()
        assert panel._session_cwd == first
        proj = tmp_path / "game"
        proj.mkdir()
        core.open_project_dir(proj)
        assert panel._session_cwd == proj.resolve()
        panel.shutdown()
    finally:
        window.close()
        qapp.processEvents()
