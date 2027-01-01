"""Theme engine: load QSS + JSON token packs from ``rozgefac/themes/<name>/``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PySide6.QtWidgets import QApplication


def themes_root() -> Path:
    return Path(__file__).resolve().parent.parent / "themes"


class ThemeEngine:
    def __init__(self) -> None:
        self._current: Optional[str] = None
        self._tokens: dict[str, Any] = {}

    @property
    def current(self) -> Optional[str]:
        return self._current

    @property
    def tokens(self) -> dict[str, Any]:
        return dict(self._tokens)

    def list_themes(self) -> list[str]:
        root = themes_root()
        if not root.is_dir():
            return []
        names = []
        for child in sorted(root.iterdir()):
            if child.is_dir() and (child / "theme.json").is_file():
                names.append(child.name)
        return names

    def apply(self, name: str, app: Optional[QApplication] = None) -> None:
        pack = themes_root() / name
        theme_json = pack / "theme.json"
        style_qss = pack / "style.qss"
        if not theme_json.is_file():
            raise FileNotFoundError(f"Theme not found: {name} ({theme_json})")

        data = json.loads(theme_json.read_text(encoding="utf-8"))
        self._tokens = dict(data.get("tokens") or data)
        self._current = name

        qss = ""
        if style_qss.is_file():
            qss = style_qss.read_text(encoding="utf-8")
            for key, value in self._tokens.items():
                if isinstance(value, str):
                    qss = qss.replace(f"{{{{{key}}}}}", value)
                    qss = qss.replace(f"${{{key}}}", value)

        application = app or QApplication.instance()
        if application is not None:
            application.setStyleSheet(qss)

    def color(self, token: str, fallback: str = "#ffffff") -> str:
        value = self._tokens.get(token, fallback)
        return str(value) if value is not None else fallback


def token_str(tokens: dict[str, Any] | None, key: str, fallback: str) -> str:
    """Return a theme token as text, or ``fallback`` when the token is missing."""
    if not tokens:
        return fallback
    value = tokens.get(key, fallback)
    return str(value) if value is not None else fallback
