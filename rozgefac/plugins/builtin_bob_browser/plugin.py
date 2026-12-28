"""BOB prefab browser dock: Empty rectangles, linked `#import bob` assets, atlas frames, and `.anim` clips."""

from __future__ import annotations

from rozgefac.core.plugin_api import HostAPI, PanelContribution, Plugin

from .panel import BobBrowserPanel


class BobBrowserPlugin(Plugin):
    id = "builtin_bob_browser"
    name = "BOB Browser"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        host.register_panel(
            PanelContribution(
                id="bob_browser",
                title="BOBs",
                factory=lambda h: BobBrowserPanel(h),
                default_area="left",
                visible_by_default=True,
            )
        )


plugin_class = BobBrowserPlugin
