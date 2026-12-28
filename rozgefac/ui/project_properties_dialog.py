"""Project Properties: main HAS file and linked libraries."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from rozgefac.core.project import ProjectModel
from rozgefac.services.rozgefac_mk import write_rozgefac_mk
from rozgefac.services.toolchain import apply_lib_autodeps
from rozgefac.ui.lib_checklist import LibChecklist


def apply_project_libraries(
    project: ProjectModel,
    libs: list[str],
    *,
    main_has: str | None = None,
) -> None:
    """Save project libs and regenerate IDE-owned ``rozgefac.mk``."""
    if project.root is None:
        raise RuntimeError("No project open")
    cfg = project.toolchain()
    cfg.libs = apply_lib_autodeps(libs)
    if main_has:
        name = main_has.strip()
        if name and not name.endswith(".has"):
            name += ".has"
        if name:
            cfg.main_has = name
    project.set_toolchain(cfg)
    state = project.screen_mode_state()
    write_rozgefac_mk(
        project.root,
        cfg,
        screen_mode=state.mode,
        screen_mode_mixed=state.mixed,
    )


class ProjectPropertiesDialog(QDialog):
    def __init__(self, project: ProjectModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._project = project
        self.setWindowTitle("Project Properties")
        self.resize(420, 560)

        cfg = project.toolchain()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLabel(project.name)
        self._root = QLabel(str(project.root or ""))
        self._root.setWordWrap(True)
        self._main_has = QLineEdit(cfg.main_has or "main.has")
        form.addRow("Name", self._name)
        form.addRow("Folder", self._root)
        form.addRow("Main HAS file", self._main_has)
        state = project.screen_mode_state()
        if state.mixed:
            mode_text = "Mixed 320x256x32 and 640x256x16"
        else:
            mode_text = project.screen_mode()
        self._screen_mode = QLabel(mode_text)
        self._screen_mode.setToolTip(
            "Screen mode is locked. Create a new project to use a different playfield."
        )
        form.addRow("Screen mode", self._screen_mode)
        layout.addLayout(form)

        hint = QLabel(
            "Check the libraries this project links. "
            "Place BOBs with bob (and heap). Paint a maze with tilemap. "
            "Saving writes the project .rozproj and regenerates rozgefac.mk. "
            "The Makefile is left unchanged."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(QLabel("Link libraries:"))
        self._libs = LibChecklist(self, cfg=cfg, selected=list(cfg.libs))
        layout.addWidget(self._libs, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_libs(self) -> list[str]:
        return self._libs.selected_libs()

    def _accept(self) -> None:
        main_has = self._main_has.text().strip()
        if not main_has:
            QMessageBox.warning(self, "Project Properties", "Main HAS file name is required.")
            return
        try:
            apply_project_libraries(
                self._project,
                self._libs.selected_libs(),
                main_has=main_has,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Project Properties", str(exc))
            return
        self.accept()
