"""68000/68020 assembly editor plugin for ``.s`` (vasm Mot)."""

from __future__ import annotations

from rozgefac.core.plugin_api import EditorContribution, HostAPI, Plugin

from .editor import create_asm_editor


class AsmEditorPlugin(Plugin):
    id = "builtin_asm_editor"
    name = "68000 Assembly Editor"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_editor(
            EditorContribution(
                id="asm_editor",
                suffixes=[".s"],
                factory=create_asm_editor,
                display_name="68000 Assembly",
            )
        )


plugin_class = AsmEditorPlugin
