"""
delegate.py — Renderizador customizado de células da tabela (CANItemDelegate)

Responsabilidade: pintar os bytes da grelha CAN.
  - Modo HEX: exibe o valor em hexadecimal com borda amarela se anotado.
  - Modo BIN: desenha 8 quadradinhos por byte com a label "76543210",
              destaca bits alterados em verde, bits anotados com borda amarela,
              e aplica fade baseado na cor de fundo da célula.

Roles usados nos QStandardItem:
  UserRole      → string binária do valor ANTERIOR (para detectar mudança)
  UserRole+1    → bool: célula/byte tem alguma anotação
  UserRole+3    → int bitmask: quais bits específicos têm anotação
  UserRole+4    → bool: o BYTE inteiro (não só bits) tem anotação
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem, QStyle
from PyQt6.QtGui import QPainter, QColor, QFont, QPen

from src.theme import theme_manager


class CANItemDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlight_changes = True

    def set_highlight_changes(self, enabled: bool):
        self.highlight_changes = bool(enabled)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        is_annotated = index.data(Qt.ItemDataRole.UserRole + 1)
        annotated_mask = index.data(Qt.ItemDataRole.UserRole + 3) or 0
        has_byte_annot = index.data(Qt.ItemDataRole.UserRole + 4)
        if has_byte_annot is None:
            has_byte_annot = is_annotated

        text = index.data(Qt.ItemDataRole.DisplayRole)
        is_binary = text and len(text) == 8 and all(c in '01' for c in text) and index.column() >= 2

        t = theme_manager.tokens

        if is_binary:
            painter.save()

            bg_brush = index.data(Qt.ItemDataRole.BackgroundRole)
            if bg_brush:
                painter.fillRect(option.rect, bg_brush)
            else:
                if option.state & QStyle.StateFlag.State_Selected:
                    painter.fillRect(option.rect, option.palette.highlight())

            old_bin = index.data(Qt.ItemDataRole.UserRole)
            if not old_bin or len(old_bin) != 8:
                old_bin = text

            rect = option.rect
            header_str = "76543210"

            painter.setPen(QColor(t["bit_header"]))
            header_font = QFont("Courier New", 7)
            painter.setFont(header_font)
            painter.drawText(rect.adjusted(0, 2, 0, 0),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, header_str)

            margin_x = 4
            available_width = rect.width() - (margin_x * 2)
            square_size = min(available_width // 8, rect.height() - 16)
            if square_size > 14:
                square_size = 14

            spacing = (available_width - (square_size * 8)) / 7 if available_width > (square_size * 8) else 1
            if spacing > 4:
                spacing = 4

            total_draw_width = (square_size * 8) + (spacing * 7)
            start_x = rect.x() + (rect.width() - total_draw_width) // 2
            start_y = rect.y() + 14

            bg_color_name = bg_brush.color().name().lower() if bg_brush else ""
            fade_old = t["fade_old_bg"].lower()
            fade_mid = t["fade_mid_bg"].lower()

            for i in range(8):
                bit_rect = QRect(int(start_x + i * (square_size + spacing)),
                                 int(start_y), int(square_size), int(square_size))

                bit_val = text[i]
                changed = (bit_val != old_bin[i]) and getattr(self, "highlight_changes", True)

                if changed:
                    fill_color = QColor(t["bit_changed"])
                    pen_color = QColor(t["bit_changed"])
                else:
                    if bg_color_name == fade_old:
                        fill_color = QColor(t["bit_old_on_fill"] if bit_val == '1' else t["bit_old_off_fill"])
                        pen_color = QColor(t["bit_old_on_pen"] if bit_val == '1' else t["bit_old_off_pen"])
                    elif bg_color_name == fade_mid:
                        fill_color = QColor(t["bit_mid_on_fill"] if bit_val == '1' else t["bit_mid_off_fill"])
                        pen_color = QColor(t["bit_mid_on_pen"] if bit_val == '1' else t["bit_mid_off_pen"])
                    else:
                        fill_color = QColor(t["bit_on_fill"] if bit_val == '1' else t["bit_off_fill"])
                        pen_color = QColor(t["bit_on_pen"] if bit_val == '1' else t["bit_off_pen"])

                painter.setBrush(fill_color)

                bit_annotated = (annotated_mask & (1 << (7 - i))) != 0
                if bit_annotated:
                    painter.setPen(QPen(QColor(t["annot_border"]), 2))
                else:
                    painter.setPen(pen_color)

                painter.drawRect(bit_rect)

            if has_byte_annot:
                pen = QPen(QColor(t["annot_border"]))
                pen.setWidth(2)
                painter.setPen(pen)
                painter.drawRect(option.rect.adjusted(1, 1, -2, -2))

            painter.restore()
        else:
            super().paint(painter, option, index)
            if is_annotated:
                painter.save()
                pen = QPen(QColor(t["annot_border"]))
                pen.setWidth(2)
                painter.setPen(pen)
                painter.drawRect(option.rect.adjusted(1, 1, -2, -2))
                painter.restore()
