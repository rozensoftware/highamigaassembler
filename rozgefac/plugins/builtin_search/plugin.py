"""Find plugin: Ctrl+F dialog, F3 next, Search Results dock."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QDockWidget, QMessageBox, QWidget

from rozgefac.core.plugin_api import (
    ActionContribution,
    HostAPI,
    PanelContribution,
    Plugin,
)
from rozgefac.services.find import (
    collect_matches,
    iter_project_text_files,
    order_project_documents,
    phrase_from_selection,
    read_text_file,
)
from rozgefac.ui.find_dialog import FindDialog

from .panel import SearchResultsPanel


def is_text_editor(widget: QWidget | None) -> bool:
    return widget is not None and callable(getattr(widget, "text_edit", None))


def _widget_path(widget: QWidget) -> str:
    path = getattr(widget, "path", None)
    if path is None and hasattr(widget, "source_path"):
        path = widget.source_path()
    if path is None:
        return ""
    path = Path(path)
    try:
        if path.exists():
            return str(path.resolve())
    except OSError:
        pass
    return str(path)


class SearchPlugin(Plugin):
    id = "builtin_search"
    name = "Find"
    version = "0.1.0"

    def activate(self, host: HostAPI) -> None:
        self._host = host
        self._dialog: FindDialog | None = None
        host._search_plugin = self  # type: ignore[attr-defined]
        host.register_panel(
            PanelContribution(
                id="search_results",
                title="Search Results",
                factory=lambda h: SearchResultsPanel(h),
                default_area="bottom",
                visible_by_default=True,
            )
        )
        host.register_action(
            ActionContribution(
                id="edit.find",
                text="Find…",
                callback=self.show_find,
                menu="Edit",
                shortcut="Ctrl+F",
            )
        )
        host.register_action(
            ActionContribution(
                id="edit.find_next",
                text="Find Next",
                callback=self.find_next,
                menu="Edit",
                shortcut="F3",
            )
        )
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus_changed)
        self._on_focus_changed(None, app.focusWidget() if app is not None else None)

    def show_find(self) -> None:
        win = self._host.main_window
        editor = win.current_document()
        if not is_text_editor(editor):
            QMessageBox.information(win, "Find", "Open a text editor to search.")
            return
        if self._dialog is None:
            self._dialog = FindDialog(win)
            self._dialog.find_requested.connect(self.find_from_dialog)
            self._dialog.next_requested.connect(self.find_next)
        selected = phrase_from_selection(editor.selected_text())
        if selected:
            self._dialog.set_phrase(selected, select=True)
        else:
            self._dialog.focus_phrase()
        self._dialog.show()
        self._dialog.raise_()
        self._dialog.activateWindow()

    def find_from_dialog(self) -> None:
        if self._dialog is None:
            return
        phrase = self._dialog.phrase()
        project_wide = self._dialog.project_wide()
        self.run_find(phrase, project_wide)

    def find_next(self) -> None:
        if self._terminal_has_focus():
            return
        find = self._host.services.get("find")
        if self._dialog is not None and self._dialog.isVisible():
            phrase = self._dialog.phrase()
            project_wide = self._dialog.project_wide()
            if not find.session_matches(phrase, project_wide) or not find.matches:
                self.run_find(phrase, project_wide)
                return
        if not find.matches:
            if find.phrase:
                self.run_find(find.phrase, find.project_wide)
            return
        match = find.next_match()
        if match is not None:
            self.jump_to_match(match)

    def run_find(self, phrase: str, project_wide: bool) -> None:
        win = self._host.main_window
        find = self._host.services.get("find")
        phrase = phrase or ""
        if not phrase:
            find.set_results("", project_wide, [])
            win.set_status("Find: enter a phrase")
            return
        documents = self._documents_for_search(project_wide)
        if documents is None:
            return
        matches = collect_matches(documents, phrase)
        find.set_results(phrase, project_wide, matches, index=0 if matches else -1)
        self._show_results_dock()
        if not matches:
            win.set_status(f'Find: no matches for "{phrase}"')
            return
        match = find.current_match()
        if match is not None:
            self.jump_to_match(match)
        win.set_status(f"Find: {len(matches)} match{'es' if len(matches) != 1 else ''}")

    def jump_to_index(self, index: int) -> None:
        find = self._host.services.get("find")
        match = find.select_index(index)
        if match is not None:
            self.jump_to_match(match)

    def jump_to_match(self, match) -> None:
        win = self._host.main_window
        widget = win.widget_for_path(match.path)
        if widget is None:
            path = Path(match.path)
            if path.is_file():
                self._host.open_document(str(path))
                widget = win.widget_for_path(match.path)
            else:
                widget = win.current_document()
        if widget is None or not is_text_editor(widget):
            return
        win.activate_document(widget)
        widget.select_match(match.start, match.length)

    def _documents_for_search(self, project_wide: bool):
        win = self._host.main_window
        editor = win.current_document()
        if not project_wide:
            if not is_text_editor(editor):
                QMessageBox.information(win, "Find", "Open a text editor to search.")
                return None
            return [(_widget_path(editor) or str(getattr(editor, "path", "")), editor.document_text())]

        open_buffers: dict[str, tuple[str, str]] = {}
        for widget in win.iter_document_widgets():
            if not is_text_editor(widget):
                continue
            key = _widget_path(widget)
            open_buffers[key] = (key, widget.document_text())

        documents: list[tuple[str, str]] = []
        seen: set[str] = set()
        root = self._host.project.root
        if root is not None:
            for path in iter_project_text_files(Path(root)):
                key = str(path.resolve())
                if key in open_buffers:
                    documents.append(open_buffers[key])
                else:
                    text = read_text_file(path)
                    if text is None:
                        continue
                    documents.append((key, text))
                seen.add(key)
            # Keep an unsaved current buffer even when it is not yet on disk.
            if is_text_editor(editor):
                key = _widget_path(editor)
                if key and key not in seen:
                    documents.insert(0, (key, editor.document_text()))
        else:
            documents = list(open_buffers.values())

        current = _widget_path(editor) if is_text_editor(editor) else None
        return order_project_documents(documents, current)

    def _show_results_dock(self) -> None:
        dock = self._host.main_window.findChild(QDockWidget, "search_results")
        if dock is not None:
            dock.show()
            dock.raise_()

    def _terminal_has_focus(self) -> bool:
        dock = self._host.main_window.findChild(QDockWidget, "terminal")
        focused = QApplication.focusWidget()
        if dock is None or focused is None:
            return False
        widget: QWidget | None = focused
        while widget is not None:
            if widget is dock or widget is dock.widget():
                return True
            widget = widget.parentWidget()
        return False

    def _on_focus_changed(self, _old, _new) -> None:
        action = None
        if hasattr(self._host.main_window, "plugin_action"):
            action = self._host.main_window.plugin_action("edit.find_next")
        if action is None:
            return
        action.setEnabled(not self._terminal_has_focus())


plugin_class = SearchPlugin
