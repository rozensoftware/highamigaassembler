"""Build log plugin registration."""

from __future__ import annotations

from rozgefac.core.plugin_api import HostAPI, PanelContribution, Plugin

from .panel import BuildLogPanel


class BuildLogPlugin(Plugin):
    id = "builtin_build_log"
    name = "Build Log"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_panel(
            PanelContribution(
                id="build_log",
                title="Build Log",
                factory=lambda h: BuildLogPanel(h),
                default_area="bottom",
                visible_by_default=True,
            )
        )
