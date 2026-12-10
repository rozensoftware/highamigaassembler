"""Welcome / About dock — proves the plugin load path."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from rozgefac import __version__
from rozgefac.core.plugin_api import HostAPI, PanelContribution, Plugin


class WelcomePanel(QWidget):
    def __init__(self, host: HostAPI, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        title = QLabel("RozGEfAC")
        title.setObjectName("welcomeTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("Rozen's Game Environment for Amiga Computers")
        subtitle.setObjectName("welcomeSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body = QLabel(
            f"<p>Version {__version__}</p>"
            "<p>Plugin-hosted IDE for HAS — OCS/ECS, Amiga 600 2MB in mind.</p>"
            "<p>Open a project folder, use <b>Project</b> / <b>Properties</b> docks, edit <code>.has</code> sources.</p>"
            "<p>Themes: <b>Tools → Theme</b></p>"
        )
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(body)
        layout.addStretch(1)


class WelcomePlugin(Plugin):
    id = "builtin_welcome"
    name = "Welcome"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_panel(
            PanelContribution(
                id="welcome",
                title="Welcome",
                factory=lambda h: WelcomePanel(h),
                default_area="right",
                visible_by_default=True,
            )
        )
