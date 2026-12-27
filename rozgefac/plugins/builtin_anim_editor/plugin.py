"""`.anim` animation editor plugin: frame strip, delay, loop or one shot."""

from __future__ import annotations

from rozgefac.core.plugin_api import EditorContribution, HostAPI, Plugin

from .editor import create_anim_editor


class AnimEditorPlugin(Plugin):
    id = "builtin_anim_editor"
    name = "Animation Editor"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_editor(
            EditorContribution(
                id="anim_editor",
                suffixes=[".anim"],
                factory=create_anim_editor,
                display_name="Animation",
            )
        )


plugin_class = AnimEditorPlugin
