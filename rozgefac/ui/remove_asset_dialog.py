"""Remove asset: unlink #import only, or unlink + delete file."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from rozgefac.services.asset_registry import (
    load_registry,
    project_relative,
    reload_open_assets_has,
    unlink_and_delete_file,
    unlink_entries,
)


class RemoveAssetDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        *,
        project_root: Path,
        target: Path,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Remove Asset")
        self._root = Path(project_root)
        self._target = Path(target)
        self._rel = project_relative(self._root, self._target)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                f"<p>Remove from project:</p><p><code>{self._rel}</code></p>"
            )
        )

        self._unlink_only = QRadioButton("Unlink only (remove #import, keep file on disk)")
        self._unlink_delete = QRadioButton("Unlink and delete file from filesystem")
        self._unlink_only.setChecked(True)
        layout.addWidget(self._unlink_only)
        layout.addWidget(self._unlink_delete)

        reg = load_registry(self._root)
        linked = reg.find_by_path(self._rel)
        if linked:
            labels = ", ".join(e.label for e in linked)
            layout.addWidget(QLabel(f"Linked as: {labels}"))
        else:
            layout.addWidget(
                QLabel("No #import in rozgefac_assets.has for this path (orphan file).")
            )

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        reg = load_registry(self._root)
        try:
            if self._unlink_delete.isChecked():
                reply = QMessageBox.question(
                    self,
                    "Delete file",
                    f"Permanently delete:\n{self._target}\n\nContinue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    return
                unlink_and_delete_file(reg, self._rel)
            else:
                removed = unlink_entries(reg, rel_path=self._rel)
                if not removed and not self._target.exists():
                    QMessageBox.information(self, "Remove Asset", "Nothing to unlink.")
                    self.reject()
                    return
        except OSError as exc:
            QMessageBox.critical(self, "Remove Asset", str(exc))
            return
        self.accept()


def run_remove_asset(host, path: Path | None) -> bool:
    project = host.project
    if not project.is_open or project.root is None:
        QMessageBox.information(host.main_window, "Remove Asset", "Open a project first.")
        return False
    if path is None or not path.exists():
        QMessageBox.information(host.main_window, "Remove Asset", "Select a file first.")
        return False
    if path.is_dir():
        QMessageBox.information(host.main_window, "Remove Asset", "Select a file, not a folder.")
        return False
    dlg = RemoveAssetDialog(host.main_window, project_root=project.root, target=path)
    if dlg.exec():
        reload_open_assets_has(host)
        return True
    return False
