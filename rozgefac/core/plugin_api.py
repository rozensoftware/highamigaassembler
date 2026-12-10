"""Plugin API contracts for RozGEfAC extensions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Optional, Sequence

if TYPE_CHECKING:
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMainWindow, QWidget

    from .project import ProjectModel
    from .services import ServiceLocator
    from .theme import ThemeEngine


@dataclass
class PanelContribution:
    """A dockable panel registered by a plugin."""

    id: str
    title: str
    factory: Callable[["HostAPI"], "QWidget"]
    default_area: str = "left"  # left | right | bottom | top
    visible_by_default: bool = True


@dataclass
class EditorContribution:
    """Document editor for one or more file suffixes."""

    id: str
    suffixes: Sequence[str]
    factory: Callable[["HostAPI", str], "QWidget"]
    display_name: str = "Editor"


@dataclass
class ActionContribution:
    """Menu / toolbar action."""

    id: str
    text: str
    callback: Callable[[], None]
    menu: str = "Tools"  # File | Edit | View | Build | Run | Tools | Help
    shortcut: Optional[str] = None
    toolbar: bool = False


class HostAPI:
    """Facade plugins use to talk to the IDE shell."""

    def __init__(
        self,
        *,
        main_window: "QMainWindow",
        services: "ServiceLocator",
        theme: "ThemeEngine",
        project: "ProjectModel",
        app_core: Any,
    ) -> None:
        self._main_window = main_window
        self._services = services
        self._theme = theme
        self._project = project
        self._app_core = app_core
        self._panels: list[PanelContribution] = []
        self._editors: list[EditorContribution] = []
        self._actions: list[ActionContribution] = []

    @property
    def main_window(self) -> "QMainWindow":
        return self._main_window

    @property
    def services(self) -> "ServiceLocator":
        return self._services

    @property
    def theme(self) -> "ThemeEngine":
        return self._theme

    @property
    def project(self) -> "ProjectModel":
        return self._project

    def register_panel(self, contribution: PanelContribution) -> None:
        self._panels.append(contribution)
        self._app_core.install_panel(contribution)

    def register_editor(self, contribution: EditorContribution) -> None:
        self._editors.append(contribution)
        self._app_core.install_editor(contribution)

    def register_action(self, contribution: ActionContribution) -> None:
        self._actions.append(contribution)
        self._app_core.install_action(contribution)

    def open_document(self, path: str) -> None:
        self._app_core.open_document(path)


class Plugin(ABC):
    """Base class for RozGEfAC plugins."""

    id: str = "unnamed"
    name: str = "Unnamed Plugin"
    version: str = "0.0.0"

    @abstractmethod
    def activate(self, host: HostAPI) -> None:
        """Register contributions with the host."""

    def deactivate(self) -> None:
        """Optional cleanup when the plugin is unloaded."""
