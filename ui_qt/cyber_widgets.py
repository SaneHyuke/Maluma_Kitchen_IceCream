"""Widgets HUD: medidores circulares e matriz visual do super.img.

``CircularHudGauge`` desenha um anel via QPainter.
``SuperMatrixVisualizer`` desenha a barra segmentada proporcional das partições
dinâmicas — alimentada com dados reais via :meth:`SuperMatrixVisualizer.set_data`
(ex.: saída de ``SuperManager.inspect()``), sem valores fixos de exemplo.

As cores se adaptam ao tema ativo (Tactical Aerospace usa âmbar/verde/vermelho).
"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


def _active_theme_mode() -> str:
    try:
        from . import theme as _theme
        return _theme.theme_mode()
    except Exception:
        return "tactical_aerospace"


def _is_tactical() -> bool:
    return _active_theme_mode() == "tactical_aerospace"


# Paletas por tema
_CYBER_PARTITION_COLORS = {
    "system": "#00F0FF",
    "vendor": "#0EA5E9",
    "product": "#A855F7",
    "system_ext": "#10B981",
    "odm": "#F59E0B",
    "userdata": "#F472B6",
    "boot": "#FBBF24",
    "vendor_boot": "#FDE68A",
    "dtbo": "#2DD4BF",
}
_TACTICAL_PARTITION_COLORS = {
    "system": "#FFB800",
    "vendor": "#22C55E",
    "product": "#38BDF8",
    "system_ext": "#F59E0B",
    "odm": "#EF4444",
    "odm_dlkm": "#EF4444",
    "system_dlkm": "#D97706",
    "vendor_dlkm": "#16A34A",
    "userdata": "#9CA3AF",
    "boot": "#FFB800",
    "vendor_boot": "#FCD34D",
    "dtbo": "#38BDF8",
}

# Cores padrão (compatibilidade): usam tactical quando ativo.
PARTITION_COLORS = _TACTICAL_PARTITION_COLORS
FREE_SPACE_COLOR = "#1B2B3C"
DEFAULT_COLOR = "#FFB800"


def _free_space_color() -> str:
    return "#232933" if _is_tactical() else "#1B2B3C"


def partition_color(name: str) -> str:
    key = re.sub(r"_[ab]$", "", name.strip().lower())
    if _is_tactical():
        return _TACTICAL_PARTITION_COLORS.get(key, "#FFB800")
    return _CYBER_PARTITION_COLORS.get(key, "#38BDF8")


def partition_color(name: str) -> str:
    key = re.sub(r"_[ab]$", "", name.strip().lower())
    return PARTITION_COLORS.get(key, DEFAULT_COLOR)


def _human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.2f} TB"


class CircularHudGauge(QWidget):
    """Medidor circular estilo HUD (ex.: 68% Super Capacity / 24/24 Binaries)."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        center_text: str,
        percent: int,
        accent_hex: str = "#00F0FF",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.title = title
        self.subtitle = subtitle
        self.center_text = center_text
        self.percent = max(0, min(100, int(percent)))
        self._accent_hex = accent_hex
        self.accent = QColor(self._resolve_accent())
        self.setMinimumHeight(82)
        self.setMaximumHeight(160)
        self._refresh_min_width()
        self.setMinimumWidth(320)

    def _resolve_accent(self) -> str:
        if _is_tactical():
            # Tactical Aerospace: verde (ok) / âmbar (atenção) / vermelho (alerta)
            if self.percent >= 80:
                return "#22C55E"
            if self.percent >= 40:
                return "#FFB800"
            return "#EF4444"
        return self._accent_hex

    def _refresh_min_width(self) -> None:
        """Garante largura suficiente para título/subtítulo na fonte atual."""
        base_pt = self.font().pointSize() or 10
        scale = base_pt / 10.0
        ring = max(40, round(62 * scale))
        title_font = QFont("JetBrains Mono", max(7, base_pt))
        title_font.setWeight(QFont.Weight.Bold)
        sub_font = QFont("JetBrains Mono", max(6, base_pt - 1))
        need = ring + 20 + max(
            QFontMetrics(title_font).horizontalAdvance(self.title),
            QFontMetrics(sub_font).horizontalAdvance(self.subtitle),
        ) + 16
        self.setMinimumWidth(int(need))
        self.setMinimumHeight(max(82, round(82 * scale)))

    def set_value(self, percent: int, center_text: str, subtitle: Optional[str] = None) -> None:
        self.percent = max(0, min(100, int(percent)))
        self.center_text = center_text
        if subtitle is not None:
            self.subtitle = subtitle
        self.accent = QColor(self._resolve_accent())
        self._refresh_min_width()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        tactical = _is_tactical()
        bg_ring = "#2A2F38" if tactical else "#162C40"
        text_color = "#F3F4F6" if tactical else "#E6F4FF"
        sub_color = "#9CA3AF" if tactical else "#7A94B0"

        # Escala com o zoom/fonte do app (self.font() herda a fonte global).
        base_pt = self.font().pointSize() or 10
        scale = base_pt / 10.0
        ring_size = max(40, round(62 * scale))
        left_margin = 12
        ring_rect = QRectF(left_margin, (self.height() - ring_size) / 2, ring_size, ring_size)

        pen_width = max(3, round(6 * scale))
        bg_pen = QPen(QColor(bg_ring), pen_width)
        bg_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bg_pen)
        painter.drawArc(ring_rect, 0, 360 * 16)

        fg_pen = QPen(self.accent, pen_width)
        fg_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(fg_pen)
        span = int(-360 * (self.percent / 100.0) * 16)
        painter.drawArc(ring_rect, 90 * 16, span)

        painter.setPen(QColor(text_color))
        font = QFont("JetBrains Mono", max(7, base_pt))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(ring_rect, Qt.AlignmentFlag.AlignCenter, self.center_text)

        text_x = left_margin + ring_size + 16
        cy = self.height() / 2
        avail = max(10, self.width() - text_x - 12)
        painter.setPen(self.accent)
        title_font = QFont("JetBrains Mono", max(7, base_pt))
        title_font.setWeight(QFont.Weight.Bold)
        painter.setFont(title_font)
        title_text = QFontMetrics(title_font).elidedText(
            self.title, Qt.TextElideMode.ElideRight, avail
        )
        painter.drawText(text_x, cy - round(6 * scale), title_text)

        painter.setPen(QColor(sub_color))
        sub_font = QFont("JetBrains Mono", max(6, base_pt - 1))
        painter.setFont(sub_font)
        sub_text = QFontMetrics(sub_font).elidedText(
            self.subtitle, Qt.TextElideMode.ElideRight, avail
        )
        painter.drawText(text_x, cy + round(18 * scale), sub_text)


class _MatrixBarCanvas(QWidget):
    """Barra segmentada proporcional; blocos = [(rotulo_curto, tamanho_bytes, cor_hex)]."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.blocks: List[Tuple[str, int, str]] = []

    def set_blocks(self, blocks: Sequence[Tuple[str, int, str]]) -> None:
        self.blocks = list(blocks)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        total = sum(size for _label, size, _color in self.blocks)
        base_pt = self.font().pointSize() or 10
        tactical = _is_tactical()
        if total <= 0:
            painter.setPen(QColor("#9CA3AF" if tactical else "#6B88A6"))
            painter.setFont(QFont("JetBrains Mono", max(7, base_pt)))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter,
                "SEM DADOS // INSPECIONE UM SUPER.IMG",
            )
            return

        total_w = max(self.width() - 4, 1)
        h = self.height() - 4
        x = 2.0
        free_color = _free_space_color()
        for label, size, color_hex in self.blocks:
            w = max(10.0, total_w * (size / total))
            if x + w > self.width() - 2:
                w = max(8.0, (self.width() - 2) - x)
            rect = QRectF(x, 2, max(w - 3, 2), h)
            fill = QColor(color_hex)
            fill.setAlpha(60 if color_hex != free_color else 110)
            painter.setBrush(fill)
            painter.setPen(QPen(QColor(color_hex), 1.3))
            painter.drawRoundedRect(rect, 4, 4)
            if w > 72 * (base_pt / 10.0):
                painter.setPen(QColor("#F3F4F6" if tactical else "#E6F4FF"))
                font = QFont("JetBrains Mono", max(6, base_pt - 2))
                font.setWeight(QFont.Weight.Bold)
                painter.setFont(font)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
            x += w


class SuperMatrixVisualizer(QFrame):
    """Visualizador grafico em blocos das particoes dentro do super.img.

    Alimente com :meth:`set_data` a partir de ``SuperManager.inspect()``:
    ``partitions=[(nome, tamanho_bytes), ...]`` e ``total_bytes`` = tamanho
    do dispositivo ``super`` (lpdump). O restante vira FREE SPACE.
    """

    def __init__(
        self,
        title: str = "DYNAMIC PARTITION VISUALIZER // SUPER.IMG MATRIX",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("Card")
        self._title = title
        self._blocks: List[Tuple[str, int, str]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel(self._title)
        title.setObjectName("SectionTitle")
        self.meta_lbl = QLabel("")
        self.meta_lbl.setObjectName("Muted")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.meta_lbl)
        layout.addLayout(header)

        self.bar_canvas = _MatrixBarCanvas()
        self.bar_canvas.setFixedHeight(46)
        layout.addWidget(self.bar_canvas)

    def set_data(
        self,
        partitions: Sequence[Tuple[str, int]],
        total_bytes: Optional[int] = None,
        meta_text: str = "",
    ) -> None:
        """Atualiza a matriz com particoes reais (nome, tamanho) e total do super."""
        blocks: List[Tuple[str, int, str]] = []
        used = 0
        for name, size in partitions:
            size = int(size or 0)
            if size <= 0 or not str(name).strip():
                continue
            used += size
            blocks.append((str(name).upper(), size, partition_color(str(name))))
        total = int(total_bytes) if total_bytes else used
        free = max(total - used, 0)
        if total > 0 and free > 0:
            blocks.append(("FREE SPACE", free, _free_space_color()))
        self._blocks = blocks
        self.bar_canvas.set_blocks(blocks)
        if meta_text:
            self.meta_lbl.setText(meta_text)
        elif total > 0:
            self.meta_lbl.setText(f"ALLOCATED: {_human(used)} / {_human(total)}")
        else:
            self.meta_lbl.setText("")

    def clear_data(self) -> None:
        self.set_data([], None, meta_text="")
