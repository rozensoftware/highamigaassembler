"""Compatibility re-exports — Project and Properties are separate docks."""

from .project_panel import ProjectPanel
from .properties_panel import PropertiesPanel

# Historical name used by older docs/tests
AssetBrowserPanel = ProjectPanel

__all__ = ["ProjectPanel", "PropertiesPanel", "AssetBrowserPanel"]
