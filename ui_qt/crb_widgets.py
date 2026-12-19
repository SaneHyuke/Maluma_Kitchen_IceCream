"""Small CRB-style widgets: badges, switches, collapsible sections and cards.

The widgets paint themselves with the active theme tokens so the CRB Slate
Default, Material and Cyber skins all stay coherent. No external assets are
used (important for the Android packaging, which only ships png/py files).
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme

_TONE_RGB = {
    "blue": (59, 130, 246),
    "green": (16, 185, 129),
    "amber": (245, 158, 11),
    "red": (239, 68, 68),
    "slate": (100, 116, 139),
}


def _tone(tone: str) -> Tuple[int, int, int]:
    return _TONE_RGB.get((tone or "slate").lower(), _TONE_RGB["slate"])


class Badge(QLabel):
    """Compact tinted pill used in the top bar and cards."""

    def __init__(self, text: str = "", tone: str = "slate", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self._tone = "slate"
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        self._tone = (tone or "slate").lower()
        red, green, blue = _tone(self._tone)
        self.setStyleSheet(
            "QLabel {"
            f"background-color: rgba({red}, {green}, {blue}, 0.16);"
            f"color: rgb({red}, {green}, {blue});"
            f"border: 1px solid rgba({red}, {green}, {blue}, 0.38);"
            "border-radius: 9px; padding: 1px 7px;"
            "font-size: 9px; font-weight: 700;"
            "}"
        )

    def set_value(self, text: str, tone: Optional[str] = None) -> None:
        self.setText(text)
        if tone:
            self.set_tone(tone)
        self.setVisible(bool(text))


class ToggleSwitch(QAbstractButton):
    """Painted on/off switch with a label (styled like the CRB panels)."""

    WIDTH = 34
    HEIGHT = 18

    def __init__(self, text: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setText(text)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(24)
        self.toggled.connect(lambda _checked: self.update())

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self.font())
        return QSize(self.WIDTH + 10 + metrics.horizontalAdvance(self.text()) + 4, 24)

    def minimumSizeHint(self) -> QSize:
        return QSize(self.WIDTH + 10, 24)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        tokens = theme.current_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        enabled = self.isEnabled()
        checked = self.isChecked()

        track = QColor(tokens.get("primary", theme.CRB_PRIMARY)) if checked else QColor(
            tokens.get("surface_container_highest", "#232A36")
        )
        if not enabled:
            track.setAlpha(90)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        top = (self.height() - self.HEIGHT) / 2
        painter.drawRoundedRect(0, int(top), self.WIDTH, self.HEIGHT, 9, 9)

        knob = QColor("#F8FAFC")
        if not enabled:
            knob.setAlpha(130)
        knob_x = self.WIDTH - 9 - 6 if checked else 9
        painter.setBrush(knob)
        painter.drawEllipse(knob_x - 6, int(top) + 3, 12, 12)

        text_color = QColor(tokens.get("on_surface", theme.CRB_TEXT))
        if not enabled:
            text_color.setAlpha(120)
        painter.setPen(QPen(text_color))
        font = self.font()
        font.setPointSizeF(9.0)
        painter.setFont(font)
        text_rect = self.rect().adjusted(self.WIDTH + 10, 0, 0, 0)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
        painter.end()


class CollapsibleSection(QFrame):
    """Card section with a clickable title row and a hideable body."""

    toggled = Signal(bool)

    def __init__(
        self,
        title: str,
        expanded: bool = True,
        hint: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("CrbSection")
        self._title = title
        self._expanded = bool(expanded)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 6, 10, 8)
        root.setSpacing(4)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        self.toggle_button = QPushButton()
        self.toggle_button.setObjectName("CrbSectionToggle")
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(self._expanded)
        self.toggle_button.clicked.connect(self._on_clicked)
        header.addWidget(self.toggle_button, 1)
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName("CrbSectionHint")
        self.hint_label.setVisible(bool(hint))
        header.addWidget(self.hint_label, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(header)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 4, 0, 0)
        self.body_layout.setSpacing(8)
        root.addWidget(self.body)
        self._sync()

    def _on_clicked(self) -> None:
        self.set_expanded(self.toggle_button.isChecked())

    def _sync(self) -> None:
        arrow = "▾" if self._expanded else "▸"
        self.toggle_button.setText(f"{arrow}   {self._title}")
        self.body.setVisible(self._expanded)
        self.toggle_button.setChecked(self._expanded)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self._sync()
        self.toggled.emit(self._expanded)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_title(self, title: str) -> None:
        self._title = title
        self._sync()

    def set_hint(self, hint: str) -> None:
        self.hint_label.setText(hint)
        self.hint_label.setVisible(bool(hint))

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.body_layout.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout) -> None:
        self.body_layout.addLayout(layout)


class KeyValueGrid(QWidget):
    """Two-column (default) grid of label/value rows with mono values."""

    def __init__(
        self,
        fields: Optional[Iterable[Tuple[str, str]]] = None,
        columns: int = 2,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.columns = max(1, int(columns))
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(18)
        self._grid.setVerticalSpacing(7)
        self.set_fields(fields or [])

    def set_fields(self, fields: Iterable[Tuple[str, str]]) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        items: List[Tuple[str, str]] = list(fields)
        for index, (key, value) in enumerate(items):
            row = index // self.columns
            pair = index % self.columns
            label = QLabel(str(key).upper())
            label.setObjectName("CrbKey")
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            value_label = QLabel(str(value) if value else "—")
            value_label.setObjectName("CrbValue" if value else "CrbEmpty")
            value_label.setFont(theme.font(9.5, mono=True))
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            value_label.setWordWrap(False)
            if len(str(value)) > 44:
                value_label.setToolTip(str(value))
            self._grid.addWidget(label, row, pair * 2)
            self._grid.addWidget(value_label, row, pair * 2 + 1)
        for pair in range(self.columns):
            self._grid.setColumnStretch(pair * 2, 0)
            self._grid.setColumnStretch(pair * 2 + 1, 1)


class MetricCard(QFrame):
    """Summary card used in the Workspace top row."""

    def __init__(
        self,
        title: str,
        value: str = "—",
        subtitle: str = "",
        tone: str = "blue",
        glyph: str = "▦",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("CrbMetric")
        self.setProperty("tone", tone)
        self.setMinimumHeight(78)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        self.glyph = QLabel(glyph)
        self.glyph.setObjectName("CrbMetricGlyph")
        self.glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.glyph.setFixedSize(30, 30)
        layout.addWidget(self.glyph, 0, Qt.AlignmentFlag.AlignTop)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(1)
        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("CrbMetricTitle")
        column.addWidget(self.title_label)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("CrbMetricValue")
        column.addWidget(self.value_label)
        self.sub_label = QLabel(subtitle)
        self.sub_label.setObjectName("CrbMetricSub")
        self.sub_label.setWordWrap(True)
        column.addWidget(self.sub_label)
        layout.addLayout(column, 1)

    def set_value(self, value: str, subtitle: Optional[str] = None) -> None:
        self.value_label.setText(str(value))
        if subtitle is not None:
            self.sub_label.setText(str(subtitle))
