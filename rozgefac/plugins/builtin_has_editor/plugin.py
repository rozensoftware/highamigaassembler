"""HAS editor plugin: .has documents + compile-current fallback."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QTabWidget

from rozgefac.core.plugin_api import (
    ActionContribution,
    EditorContribution,
    HostAPI,
    Plugin,
)

from .editor import create_has_editor


class HasEditorPlugin(Plugin):
    id = "builtin_has_editor"
    name = "HAS Editor"
    version = "0.2.0"

    def activate(self, host: HostAPI) -> None:
        self._host = host
        host.register_editor(
            EditorContribution(
                id="has_editor",
                suffixes=[".has", ".s", ".md", ".txt", ".json", ".toml", ".mk"],
                factory=create_has_editor,
                display_name="HAS / Text",
            )
        )
        host.register_action(
            ActionContribution(
                id="build.compile_current",
                text="Compile Current HAS File…",
                callback=self._build_current,
                menu="Build",
                shortcut="Ctrl+Shift+B",
            )
        )

    def _build_current(self) -> None:
        host = self._host
        win = host.main_window
        tabs = win.findChild(QTabWidget)
        if tabs is None or tabs.currentWidget() is None:
            QMessageBox.information(win, "Compile", "No document open.")
            return
        widget = tabs.currentWidget()
        path = getattr(widget, "path", None)
        if path is None and hasattr(widget, "source_path"):
            path = widget.source_path()
        if path is None:
            QMessageBox.information(win, "Compile", "Current tab is not a file editor.")
            return
        path = Path(path)
        if path.suffix.lower() != ".has":
            QMessageBox.information(win, "Compile", "Compile works on .has files.")
            return
        if hasattr(widget, "is_dirty") and widget.is_dirty():
            widget.save()

        build = host.services.get("build")
        cfg = host.project.toolchain()
        build.set_toolchain(cfg)
        out = path.with_suffix(".s")
        if host.project.root:
            out = host.project.root / "build" / f"{path.stem}.s"
            out.parent.mkdir(parents=True, exist_ok=True)
        result = build.build_has_sync(path, out, cfg=cfg)
        if result.exit_code == 0:
            host.main_window.set_status(f"Compile OK → {out}")
        else:
            host.main_window.set_status("Compile failed")
            QMessageBox.warning(
                win,
                "Compile failed",
                (result.stderr or result.stdout or "Unknown error")[-4000:],
            )
