"""`.scr` screen editor plugin: mode, background, and lores maze paint."""

from __future__ import annotations

from rozgefac.core.plugin_api import EditorContribution, HostAPI, Plugin

from .editor import create_scr_editor


class ScrEditorPlugin(Plugin):
    id = "builtin_scr_editor"
    name = "Screen Editor"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_editor(
            EditorContribution(
                id="scr_editor",
                suffixes=[".scr"],
                factory=create_scr_editor,
                display_name="Screen",
            )
        )


plugin_class = ScrEditorPlugin
