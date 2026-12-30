"""`.sscr` scrolling-screen editor plugin."""

from __future__ import annotations

from rozgefac.core.plugin_api import EditorContribution, HostAPI, Plugin

from .editor import create_sscr_editor


class SscrEditorPlugin(Plugin):
    id = "builtin_sscr_editor"
    name = "Scrolling Screen Editor"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_editor(
            EditorContribution(
                id="sscr_editor",
                suffixes=[".sscr"],
                factory=create_sscr_editor,
                display_name="Scrolling screen",
            )
        )


plugin_class = SscrEditorPlugin
