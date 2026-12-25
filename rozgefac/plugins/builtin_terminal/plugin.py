"""Terminal plugin registration."""

from __future__ import annotations

from rozgefac.core.plugin_api import HostAPI, PanelContribution, Plugin

from .panel import TerminalPanel


class TerminalPlugin(Plugin):
    id = "builtin_terminal"
    name = "Terminal"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_panel(
            PanelContribution(
                id="terminal",
                title="Terminal",
                factory=lambda h: TerminalPanel(h),
                default_area="bottom",
                visible_by_default=True,
            )
        )


plugin_class = TerminalPlugin
