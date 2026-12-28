"""New Project wizard — scaffolds Makefile, rozgefac.mk, main.has, screen_main.has, .rozproj."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from rozgefac.services.rozgefac_mk import (
    write_main_has,
    write_rozgefac_mk,
    write_screen_main_has,
    write_stock_makefile,
)
from rozgefac.services.project_screen_mode import (
    DEFAULT_SCREEN_MODE,
    MODE_HIRES,
    MODE_LORES,
)
from rozgefac.services.toolchain import (
    DEFAULT_LIBS,
    ToolchainConfig,
    apply_lib_autodeps,
    load_app_toolchain,
)
from rozgefac.ui.lib_checklist import LibChecklist


class _LocationPage(QWizardPage):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setTitle("Project location")
        self.setSubTitle("Choose a parent folder and project name.")
        form = QFormLayout(self)
        self.parent_dir = QLineEdit(str(Path.home()))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.parent_dir, 1)
        row.addWidget(browse)
        wrap = QVBoxLayout()
        wrap.addLayout(row)
        container = QVBoxLayout()
        # Use form rows
        parent_w = QVBoxLayout()
        parent_row = QHBoxLayout()
        parent_row.addWidget(self.parent_dir, 1)
        parent_row.addWidget(browse)
        form.addRow("Parent folder", self._wrap(parent_row))
        self.name_edit = QLineEdit("mygame")
        form.addRow("Project name", self.name_edit)
        # Non-mandatory registration: pre-filled QLineEdits never emit textChanged,
        # so QWizard's "*" mandatory fields leave Next disabled. Use isComplete().
        self.registerField("parent_dir", self.parent_dir)
        self.registerField("project_name", self.name_edit)
        self.parent_dir.textChanged.connect(self.completeChanged)
        self.name_edit.textChanged.connect(self.completeChanged)

    @staticmethod
    def _wrap(layout: QHBoxLayout):
        from PySide6.QtWidgets import QWidget

        w = QWidget()
        w.setLayout(layout)
        return w

    def isComplete(self) -> bool:  # noqa: N802
        return bool(self.parent_dir.text().strip() and self.name_edit.text().strip())

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Parent folder", self.parent_dir.text())
        if path:
            self.parent_dir.setText(path)

    def validatePage(self) -> bool:  # noqa: N802
        name = self.name_edit.text().strip()
        parent = Path(self.parent_dir.text().strip())
        if not name or any(c in name for c in "/\\"):
            QMessageBox.warning(self, "New Project", "Invalid project name.")
            return False
        if not parent.is_dir():
            QMessageBox.warning(self, "New Project", "Parent folder does not exist.")
            return False
        dest = parent / name
        if dest.exists() and any(dest.iterdir()):
            QMessageBox.warning(self, "New Project", f"Directory not empty: {dest}")
            return False
        return True


class _ToolchainPage(QWizardPage):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setTitle("HAS toolchain")
        self.setSubTitle("Where is the compiler and Amiga lib tree?")
        cfg = load_app_toolchain()
        form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItem("Source tree", "source")
        self.mode.addItem("Wheel + lib root", "wheel")
        self.mode.setCurrentIndex(max(0, self.mode.findData(cfg.mode)))
        self.python = QLineEdit(cfg.python)
        self.has_root = QLineEdit(cfg.has_root)
        browse = QPushButton("…")
        browse.clicked.connect(self._browse_root)
        row = QHBoxLayout()
        row.addWidget(self.has_root, 1)
        row.addWidget(browse)
        from PySide6.QtWidgets import QWidget

        wrap = QWidget()
        wrap.setLayout(row)
        form.addRow("Mode", self.mode)
        form.addRow("Python", self.python)
        form.addRow("HAS root", wrap)
        self.registerField("tc_python", self.python)
        self.registerField("tc_has_root", self.has_root)
        self.python.textChanged.connect(self.completeChanged)
        self.has_root.textChanged.connect(self.completeChanged)

    def isComplete(self) -> bool:  # noqa: N802
        return bool(self.python.text().strip() and self.has_root.text().strip())

    def _browse_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "HAS root", self.has_root.text())
        if path:
            self.has_root.setText(path)

    def validatePage(self) -> bool:  # noqa: N802
        if not self.python.text().strip():
            QMessageBox.warning(self, "New Project", "Python interpreter is required.")
            return False
        root = Path(self.has_root.text().strip()).expanduser()
        if not root.is_dir():
            QMessageBox.warning(self, "New Project", f"HAS root is not a directory:\n{root}")
            return False
        if not (root / "lib").is_dir():
            QMessageBox.warning(
                self,
                "New Project",
                f"HAS root should contain lib/ (needed for vasm -I):\n{root}",
            )
            return False
        return True

    def toolchain_partial(self) -> ToolchainConfig:
        return ToolchainConfig(
            mode=str(self.mode.currentData()),
            python=self.python.text().strip(),
            has_root=self.has_root.text().strip(),
        )


class _LibsPage(QWizardPage):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setTitle("Sources and libraries")
        self.setSubTitle(
            "Main .has file and which lib/*.s to link. "
            "Check tilemap for a maze, and bob when you place BOBs. "
            "You can change these later in File → Project Properties."
        )
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.main_has = QLineEdit("main.has")
        form.addRow("Main HAS file", self.main_has)
        self.screen_mode = QComboBox()
        self.screen_mode.addItem("320x256x32 (lores, 32 colors)", MODE_LORES)
        self.screen_mode.addItem("640x256x16 (hires, 16 colors)", MODE_HIRES)
        self.screen_mode.setCurrentIndex(0)
        self.screen_mode.setToolTip(
            "Locked for this project. A different playfield needs a new project. "
            "Unused HAM6 and dual-playfield buffers are not allocated."
        )
        form.addRow("Screen mode", self.screen_mode)
        layout.addLayout(form)
        layout.addWidget(QLabel("Link libraries:"))
        self._libs = LibChecklist(self, cfg=load_app_toolchain(), selected=list(DEFAULT_LIBS))
        layout.addWidget(self._libs)
        self.registerField("main_has", self.main_has)
        self.main_has.textChanged.connect(self.completeChanged)

    def isComplete(self) -> bool:  # noqa: N802
        return bool(self.main_has.text().strip())

    def validatePage(self) -> bool:  # noqa: N802
        name = self.main_has.text().strip()
        if not name:
            QMessageBox.warning(self, "New Project", "Main HAS file name is required.")
            return False
        return True

    def selected_libs(self) -> list[str]:
        return self._libs.selected_libs()

    def selected_screen_mode(self) -> str:
        return str(self.screen_mode.currentData() or DEFAULT_SCREEN_MODE)


class _SummaryPage(QWizardPage):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setTitle("Create project")
        self.setSubTitle("Review and finish.")
        self._label = QLabel()
        self._label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self._label)

    def initializePage(self) -> None:  # noqa: N802
        wiz = self.wizard()
        parent = wiz.field("parent_dir")
        name = wiz.field("project_name")
        main_has = wiz.field("main_has")
        screen_mode = wiz._libs.selected_screen_mode()
        self._label.setText(
            f"<p>Will create:</p><ul>"
            f"<li><code>{parent}/{name}/</code></li>"
            f"<li><code>{name}.rozproj</code>, <code>Makefile</code>, <code>rozgefac.mk</code></li>"
            f"<li><code>{main_has}</code></li>"
            f"<li>Screen mode <code>{screen_mode}</code> (locked)</li>"
            f"</ul>"
        )


class NewProjectWizard(QWizard):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New RozGEfAC Project")
        self.setMinimumWidth(560)
        self._loc = _LocationPage()
        self._tc = _ToolchainPage()
        self._libs = _LibsPage()
        self._sum = _SummaryPage()
        self.addPage(self._loc)
        self.addPage(self._tc)
        self.addPage(self._libs)
        self.addPage(self._sum)
        self._created_root: Path | None = None
        self._created_main: Path | None = None

    def accept(self) -> None:
        try:
            self._create()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "New Project", str(exc))
            return
        super().accept()

    def _create(self) -> None:
        parent = Path(self.field("parent_dir")).expanduser()
        name = str(self.field("project_name")).strip()
        main_has = str(self.field("main_has")).strip()
        if not main_has.endswith(".has"):
            main_has += ".has"
        root = parent / name
        root.mkdir(parents=True, exist_ok=True)

        tc = self._tc.toolchain_partial()
        tc.main_has = main_has
        tc.libs = apply_lib_autodeps(self._libs.selected_libs())
        screen_mode = self._libs.selected_screen_mode()

        from rozgefac.core.project import ProjectModel
        from rozgefac.services.asset_registry import ensure_assets_scaffold

        project = ProjectModel()
        project.create_new(
            root,
            name,
            settings={"toolchain": tc.to_dict(), "screen_mode": screen_mode},
        )
        write_rozgefac_mk(root, tc, screen_mode=screen_mode)
        write_stock_makefile(root)
        write_main_has(root, main_has, name)
        write_screen_main_has(root)
        ensure_assets_scaffold(root)

        self._created_root = root
        self._created_main = root / main_has

    def created_project_root(self) -> Path | None:
        return self._created_root

    def created_main_has(self) -> Path | None:
        return self._created_main
