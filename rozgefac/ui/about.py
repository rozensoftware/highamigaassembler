"""About dialog."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from rozgefac import __version__


class AboutDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About RozGEfAC")
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                f"<h2>RozGEfAC</h2>"
                f"<p>Rozen's Game Environment for Amiga Computers</p>"
                f"<p>Version {__version__}</p>"
                f"<p>HAS-integrated IDE shell — OCS/ECS Amiga 600 focused.</p>"
            )
        )
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
