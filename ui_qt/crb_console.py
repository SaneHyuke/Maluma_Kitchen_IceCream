"""CRB-style bottom output console.

A resizable console anchored below the workspace: a compact header with the
entry counter, level filters (ALL/OK/INF/WRN/ERR), COPY and CLEAR actions, plus
a monospaced log view where each line carries its timestamp and a coloured
level badge. The widget listens to :class:`QtAppState` so every core/ log line
shows up live.
"""
from __future__ import annotations

import html
import re
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import theme

HEADER_HEIGHT = 28
COLLAPSED_HEIGHT = HEADER_HEIGHT
_MIN_EXPANDED = 96

_LINE = re.compile(r"^(\d{2}:\d{2}:\d{2})\s*\|\s*([A-Za-z]+)\s*\|\s?(.*)$")

_LEVEL_MAP = {
    "DEBUG": "INF",
    "INFO": "INF",
    "WARN": "WRN",
    "WARNING": "WRN",
    "ERROR": "ERR",
    "CRITICAL": "ERR",
}

_LEVEL_COLORS = {
    "OK": theme.CRB_OK,
    "INF": theme.CRB_INF,
    "WRN": theme.CRB_WRN,
    "ERR": theme.CRB_ERR,
}

_TAG_COLORS = {
    "OK": "green",
    "INF": "slate",
    "WRN": "amber",
    "ERR": "red",
}

FILTERS: Tuple[Tuple[str, str], ...] = (
    ("ALL", "Tudo"),
    ("OK", "OK"),
    ("INF", "INF"),
    ("WRN", "WRN"),
    ("ERR", "ERR"),
)

ENTRY_LABEL = "entries"


def classify_line(line: str) -> Tuple[str, str, str, str]:
    """Return ``(timestamp, level, message, raw)`` for a formatted log line.

    ``level`` is one of ``OK``/``INF``/``WRN``/``ERR``; free-form lines get a
    best-effort classification based on their content.
    """
    raw = line.rstrip("\n")
    match = _LINE.match(raw)
    if match:
        stamp, word, message = match.groups()
        level = _LEVEL_MAP.get(word.upper(), "INF")
        return stamp, level, message, raw
    upper = raw.upper()
    level = "INF"
    if any(token in upper for token in ("ERROR", "ERRO", "FAILED", "TRACEBACK", "EXCEPTION", "✗")):
        level = "ERR"
    elif any(token in upper for token in ("WARN", "AVISO", "WARNING", "⚠")):
        level = "WRN"
    elif any(token in upper for token in ("CONCLUÍD", "CONCLUID", "SUCESSO", "OK ", "DONE", "✓")):
        level = "OK"
    return "", level, raw, raw


class CrbConsole(QFrame):
    """Resizable CRB output console with level filters."""

    collapsed_changed = Signal(bool)

    def __init__(self, state, expanded: bool = True, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.state = state
        self.entries: List[Tuple[str, str, str, str]] = []
        self.filter = "ALL"
        self.expanded = bool(expanded)
        self.setObjectName("OutputConsole")
        self.setMinimumHeight(COLLAPSED_HEIGHT)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("ConsoleHeader")
        header.setFixedHeight(HEADER_HEIGHT)
        head = QHBoxLayout(header)
        head.setContentsMargins(10, 0, 8, 0)
        head.setSpacing(4)

        self.toggle_button = QPushButton("▾")
        self.toggle_button.setObjectName("ConsoleFilter")
        self.toggle_button.setFixedSize(22, 18)
        self.toggle_button.setToolTip("Recolher console")
        self.toggle_button.clicked.connect(self.toggle)
        head.addWidget(self.toggle_button)

        title = QLabel("OUTPUT")
        title.setObjectName("ConsoleTitle")
        head.addWidget(title)

        self.counter = QLabel(f"0 {ENTRY_LABEL}")
        self.counter.setObjectName("ConsoleCount")
        head.addWidget(self.counter)
        head.addStretch(1)

        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons = {}
        all_button = None
        for key, fallback in FILTERS:
            button = QPushButton(key)
            button.setObjectName("ConsoleFilter")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(f"Mostrar linhas {key}")
            if key == "ALL":
                button.setChecked(True)
                all_button = button
            button.clicked.connect(lambda _=False, name=key: self.set_filter(name))
            self.filter_group.addButton(button)
            self.filter_buttons[key] = button
            head.addWidget(button)
        self._all_button = all_button

        head.addSpacing(6)
        self.copy_button = QPushButton("COPY")
        self.copy_button.setObjectName("ConsoleFilter")
        self.copy_button.clicked.connect(self.copy)
        head.addWidget(self.copy_button)

        self.clear_button = QPushButton("CLEAR")
        self.clear_button.setObjectName("ConsoleFilter")
        self.clear_button.clicked.connect(self.clear)
        head.addWidget(self.clear_button)
        root.addWidget(header)

        self.view = QTextEdit()
        self.view.setObjectName("ConsoleView")
        self.view.setReadOnly(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.view.setFont(theme.font(8.5, mono=True))
        root.addWidget(self.view, 1)

        self._log_slot = self.append_line
        self.state.log_added.connect(self._log_slot)
        for line in list(self.state.logs):
            self._remember(line)
        self._rerender()
        self._apply_expanded()

    # ---------------- rendering ----------------
    def _remember(self, line: str) -> None:
        if len(self.entries) >= 5000:
            del self.entries[:1000]
        self.entries.append(classify_line(line))

    def append_line(self, line: str) -> None:
        self._remember(line)
        stamp, level, message, _raw = self.entries[-1]
        if self._visible(level):
            self._append_html(stamp, level, message)
        self._update_counter()
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    @staticmethod
    def _visible_for(entry: Tuple[str, str, str, str], active: str) -> bool:
        return active == "ALL" or entry[1] == active

    def _visible(self, level: str) -> bool:
        return self.filter == "ALL" or level == self.filter

    def _append_html(self, stamp: str, level: str, message: str) -> None:
        color = _LEVEL_COLORS.get(level, theme.CRB_TEXT_MUTED)
        stamp_html = (
            f'<span style="color:#64748B;">{html.escape(stamp)}</span>' if stamp else ""
        )
        badge = (
            f'<span style="color:{color}; font-weight:700;">[{level}]</span>'
        )
        body = html.escape(message) or "&nbsp;"
        prefix = f"{stamp_html} " if stamp_html else ""
        self.view.append(f"{prefix}{badge} {body}")

    def _rerender(self) -> None:
        self.view.clear()
        for entry in self.entries:
            if self._visible_for(entry, self.filter):
                self._append_html(entry[0], entry[1], entry[2])
        self._update_counter()
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _update_counter(self) -> None:
        total = len(self.entries)
        shown = total if self.filter == "ALL" else sum(
            1 for entry in self.entries if entry[1] == self.filter
        )
        if self.filter == "ALL":
            self.counter.setText(f"{total} {ENTRY_LABEL}")
        else:
            self.counter.setText(f"{shown}/{total} {ENTRY_LABEL}")

    # ---------------- actions ----------------
    def set_filter(self, name: str) -> None:
        self.filter = name if name in _LEVEL_COLORS or name == "ALL" else "ALL"
        button = self.filter_buttons.get(self.filter)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        self._rerender()

    def copy(self) -> None:
        selection = self.view.textCursor().selectedText()
        if selection:
            text = selection.replace("\u2029", "\n")
        else:
            text = "\n".join(entry[3] for entry in self.entries if self._visible_for(entry, self.filter))
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        try:
            self.state.toast("Log copiado para a área de transferência")
        except Exception:
            pass

    def clear(self) -> None:
        self.entries.clear()
        self.view.clear()
        self._update_counter()

    def toggle(self) -> None:
        self.set_expanded(not self.expanded)

    def set_expanded(self, expanded: bool) -> None:
        self.expanded = bool(expanded)
        self._apply_expanded()
        self.collapsed_changed.emit(not self.expanded)

    def _apply_expanded(self) -> None:
        self.view.setVisible(self.expanded)
        self.toggle_button.setText("▾" if self.expanded else "▸")
        self.toggle_button.setToolTip("Recolher console" if self.expanded else "Expandir console")
        if not self.expanded:
            self.setMaximumHeight(COLLAPSED_HEIGHT)
            self.setMinimumHeight(COLLAPSED_HEIGHT)
        else:
            self.setMaximumHeight(16777215)
            self.setMinimumHeight(_MIN_EXPANDED)

    # ---------------- lifecycle ----------------
    def dispose(self) -> None:
        try:
            self.state.log_added.disconnect(self._log_slot)
        except Exception:
            pass


#: Backwards-compatible alias for the old console name.
LogConsole = CrbConsole
