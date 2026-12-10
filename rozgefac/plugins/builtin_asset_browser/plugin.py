"""Project + Properties docks (formerly combined Assets panel)."""

from __future__ import annotations

from PySide6.QtWidgets import QDockWidget

from rozgefac.core.plugin_api import ActionContribution, HostAPI, PanelContribution, Plugin
from rozgefac.ui.add_asset_dialog import run_add_asset
from rozgefac.ui.remove_asset_dialog import run_remove_asset

from .project_panel import ProjectPanel
from .properties_panel import PropertiesPanel


class AssetBrowserPlugin(Plugin):
    id = "builtin_asset_browser"
    name = "Project & Properties"
    version = "0.4.0"

    def activate(self, host: HostAPI) -> None:
        self._host = host
        host.register_panel(
            PanelContribution(
                id="project",
                title="Project",
                factory=lambda h: ProjectPanel(h),
                default_area="left",
                visible_by_default=True,
            )
        )
        host.register_panel(
            PanelContribution(
                id="properties",
                title="Properties",
                factory=lambda h: PropertiesPanel(h),
                default_area="right",
                visible_by_default=True,
            )
        )

        def _project_panel():
            dock_w = host.main_window.findChild(QDockWidget, "project")
            return dock_w.widget() if dock_w is not None else None

        def _refresh() -> None:
            panel = _project_panel()
            if panel is not None and hasattr(panel, "refresh"):
                panel.refresh()
            sel = host.services.get("selection")
            if sel is not None:
                sel.notify_project_changed()

        def _add() -> None:
            panel = _project_panel()
            initial = getattr(panel, "_selected", None) if panel else None
            if initial is not None and not getattr(initial, "is_file", lambda: False)():
                initial = None
            if run_add_asset(host, initial=initial):
                _refresh()

        def _remove() -> None:
            panel = _project_panel()
            selected = getattr(panel, "_selected", None) if panel else None
            if run_remove_asset(host, selected):
                _refresh()

        host.register_action(
            ActionContribution(
                id="project.refresh",
                text="Refresh Project",
                callback=_refresh,
                menu="View",
            )
        )
        host.register_action(
            ActionContribution(
                id="assets.add",
                text="Add Asset…",
                callback=_add,
                menu="Edit",
            )
        )
        host.register_action(
            ActionContribution(
                id="assets.remove",
                text="Remove Asset…",
                callback=_remove,
                menu="Edit",
            )
        )
