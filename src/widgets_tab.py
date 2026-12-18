"""
widgets_tab.py — Widget da Aba de Painéis / Gauges
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QSize
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QMenu, QProgressBar, QSlider, QSpinBox, QLineEdit, QPlainTextEdit,
    QRubberBand, QComboBox, QSizePolicy, QFileDialog, QMessageBox
)
from PyQt6.QtGui import QAction, QColor, QPainter, QPen, QBrush, QFont, QTextCursor, QCursor
from PyQt6 import sip
import math
import os
import sys
import traceback

from src.widget_dialogs import (
    LabelDialog, IndicatorDialog, ControllerDialog, GaugeDialog, MultiIndicatorDialog,
    IncrementalControllerDialog, TerminalDialog, ShapeDialog, CustomPythonDialog,
    extract_can_signal, parse_factor_str
)
from src.custom_widget_api import (
    CustomWidgetBase,
    load_custom_widget_class_from_file,
    list_available_custom_widgets,
    list_available_custom_widgets_grouped,
    get_custom_widgets_directory,
    add_custom_widget_directory,
    remove_custom_widget_directory,
    resolve_custom_widget_path,
    open_path_in_system
)
from src.theme import theme_manager



def is_widget_alive(w) -> bool:
    """Verifica com segurança se o QWidget ainda é válido no C++/Qt."""
    if w is None:
        return False
    try:
        return not sip.isdeleted(w)
    except Exception:
        return False


def get_event_global_pos(event=None) -> QPoint:
    """Retorna a posição global do cursor de forma segura e compatível com PyQt5, PyQt6 e qualquer tipo de evento."""
    if event is not None:
        if hasattr(event, "globalPosition"):
            try:
                return event.globalPosition().toPoint()
            except Exception:
                pass
        if hasattr(event, "globalPos"):
            try:
                gp = event.globalPos
                res = gp() if callable(gp) else gp
                if isinstance(res, QPoint):
                    return res
            except Exception:
                pass
    try:
        return QCursor.pos()
    except Exception:
        return QPoint(0, 0)


class CanvasWidget(QFrame):
    """Canvas com opção de grade, snap magnético, multi-seleção e caixa de seleção (rubberband)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_grid = False
        self.snap_to_grid = True
        self.grid_size = 20
        self.selected_widgets: set[DashboardWidget] = set()
        self.overlay: SelectionOverlay | None = None
        self._rubber_band: QRubberBand | None = None
        self._rubber_origin = QPoint()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "overlay", None):
            self.overlay.setGeometry(self.rect())

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.show_grid:
            return
        painter = QPainter(self)
        painter.setPen(QPen(QColor(theme_manager.color("grid_line")), 1, Qt.PenStyle.DotLine))
        grid_size = self.grid_size
        for x in range(0, self.width(), grid_size):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), grid_size):
            painter.drawLine(0, y, self.width(), y)

    def _clean_selected_widgets(self):
        """Remove referências a widgets destruídos pelo Qt do conjunto de seleção."""
        dead = [w for w in list(self.selected_widgets) if not is_widget_alive(w)]
        for w in dead:
            self.selected_widgets.discard(w)

    def select_widget(self, w: DashboardWidget, add: bool = False):
        if not is_widget_alive(w):
            return
        if not add:
            self.clear_selection()
        self._clean_selected_widgets()
        self.selected_widgets.add(w)
        try:
            w.set_selected(True)
        except (RuntimeError, ReferenceError):
            self.selected_widgets.discard(w)
        if getattr(self, "overlay", None):
            self.overlay.update()

    def deselect_widget(self, w: DashboardWidget):
        self.selected_widgets.discard(w)
        if is_widget_alive(w):
            try:
                w.set_selected(False)
            except (RuntimeError, ReferenceError):
                pass
        if getattr(self, "overlay", None):
            self.overlay.update()

    def clear_selection(self):
        self._clean_selected_widgets()
        current = list(self.selected_widgets)
        self.selected_widgets.clear()
        for w in current:
            if is_widget_alive(w):
                try:
                    w.set_selected(False)
                except (RuntimeError, ReferenceError):
                    pass
        if getattr(self, "overlay", None):
            self.overlay.update()

    def select_all(self):
        self.clear_selection()
        for w in self.findChildren(DashboardWidget):
            if is_widget_alive(w):
                self.select_widget(w, add=True)

    def delete_selected(self):
        self._clean_selected_widgets()
        to_delete = list(self.selected_widgets)
        self.selected_widgets.clear()
        for w in to_delete:
            if is_widget_alive(w):
                try:
                    w.setParent(None)
                    w.deleteLater()
                except (RuntimeError, ReferenceError):
                    pass
        if getattr(self, "overlay", None):
            self.overlay.update()

    def bring_selected_to_front(self):
        """Traz todos os widgets selecionados para frente no canvas."""
        self._clean_selected_widgets()
        if not self.selected_widgets:
            return
        children = [c for c in self.children() if c in self.selected_widgets and is_widget_alive(c)]
        for w in children:
            w.raise_()
        if getattr(self, "overlay", None):
            self.overlay.raise_()
            self.overlay.update()

    def send_selected_to_back(self):
        """Envia todos os widgets selecionados para trás no canvas."""
        self._clean_selected_widgets()
        if not self.selected_widgets:
            return
        children = [c for c in self.children() if c in self.selected_widgets and is_widget_alive(c)]
        for w in reversed(children):
            w.lower()
        if getattr(self, "overlay", None):
            self.overlay.raise_()
            self.overlay.update()

    def keyPressEvent(self, event):
        parent_tab = self.parent()
        while parent_tab and not hasattr(parent_tab, "edit_mode"):
            parent_tab = parent_tab.parent()
        is_edit = parent_tab.edit_mode if parent_tab else False

        if is_edit:
            if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.delete_selected()
                return
            elif event.key() == Qt.Key.Key_PageUp:
                self.bring_selected_to_front()
                return
            elif event.key() == Qt.Key.Key_PageDown:
                self.send_selected_to_back()
                return
            elif event.key() == Qt.Key.Key_A and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self.select_all()
                return
            elif event.key() == Qt.Key.Key_Escape:
                self.clear_selection()
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        parent_tab = self.parent()
        while parent_tab and not hasattr(parent_tab, "edit_mode"):
            parent_tab = parent_tab.parent()
        is_edit = parent_tab.edit_mode if parent_tab else False

        if is_edit and event.button() == Qt.MouseButton.LeftButton:
            if not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self.clear_selection()
            self._rubber_origin = event.pos()
            if not self._rubber_band:
                self._rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self)
            self._rubber_band.setGeometry(QRect(self._rubber_origin, QSize()))
            self._rubber_band.show()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._rubber_band and self._rubber_band.isVisible():
            rect = QRect(self._rubber_origin, event.pos()).normalized()
            self._rubber_band.setGeometry(rect)
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            self._clean_selected_widgets()
            for w in self.findChildren(DashboardWidget):
                if not is_widget_alive(w):
                    continue
                intersects = w.geometry().intersects(rect)
                if intersects:
                    try:
                        w.set_selected(True)
                    except (RuntimeError, ReferenceError):
                        pass
                elif not is_ctrl and w not in self.selected_widgets:
                    try:
                        w.set_selected(False)
                    except (RuntimeError, ReferenceError):
                        pass
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._rubber_band and self._rubber_band.isVisible():
            rect = self._rubber_band.geometry()
            self._rubber_band.hide()
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if not is_ctrl and rect.width() > 4 and rect.height() > 4:
                self.clear_selection()
            self._clean_selected_widgets()
            for w in self.findChildren(DashboardWidget):
                if not is_widget_alive(w):
                    continue
                if w.geometry().intersects(rect) and rect.width() > 4 and rect.height() > 4:
                    self.selected_widgets.add(w)
                    try:
                        w.set_selected(True)
                    except (RuntimeError, ReferenceError):
                        self.selected_widgets.discard(w)
                elif w in self.selected_widgets:
                    try:
                        w.set_selected(True)
                    except (RuntimeError, ReferenceError):
                        self.selected_widgets.discard(w)
                else:
                    try:
                        w.set_selected(False)
                    except (RuntimeError, ReferenceError):
                        pass
        super().mouseReleaseEvent(event)


class DashboardWidget(QWidget):
    """Classe base para widgets arrastáveis no Canvas com suporte a multi-seleção."""
    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.config = config
        self.edit_mode = False
        self.selected = False
        self._drag_start_mouse = None
        self._drag_start_pos = None
        self.edit_callback = None       # Definido por WidgetsTab ao posicionar o widget
        self.duplicate_callback = None  # Definido por WidgetsTab ao posicionar o widget

    def deleteLater(self):
        try:
            canvas = self.parent()
            if canvas and hasattr(canvas, "selected_widgets"):
                canvas.selected_widgets.discard(self)
        except Exception:
            pass
        super().deleteLater()

    def set_selected(self, selected: bool):
        if not is_widget_alive(self):
            return
        self.selected = selected
        self._update_style()

    def set_edit_mode(self, enabled: bool):
        if not is_widget_alive(self):
            return
        try:
            self.edit_mode = enabled
            if not enabled:
                self.selected = False
            self._update_style()
            for child in self.findChildren(QWidget):
                if is_widget_alive(child):
                    try:
                        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, enabled)
                    except (RuntimeError, ReferenceError):
                        pass
        except (RuntimeError, ReferenceError):
            pass

    def _update_style(self):
        if not is_widget_alive(self):
            return
        try:
            if not self.edit_mode:
                self.setStyleSheet("")
                return
            if self.selected:
                self.setStyleSheet(
                    "DashboardWidget { border: 2px solid #3b82f6; background-color: rgba(59, 130, 246, 0.15); border-radius: 4px; }"
                )
            else:
                self.setStyleSheet(
                    "DashboardWidget { border: 1px dashed #71717a; background-color: rgba(255, 255, 255, 0.03); border-radius: 4px; }"
                )
        except (RuntimeError, ReferenceError):
            pass

    def mousePressEvent(self, event):
        if self.edit_mode and event.button() == Qt.MouseButton.LeftButton:
            canvas = self.parent()
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if hasattr(canvas, "selected_widgets"):
                if hasattr(canvas, "_clean_selected_widgets"):
                    canvas._clean_selected_widgets()
                if is_ctrl:
                    if self in canvas.selected_widgets:
                        canvas.deselect_widget(self)
                    else:
                        canvas.select_widget(self, add=True)
                else:
                    if self not in canvas.selected_widgets:
                        canvas.clear_selection()
                        canvas.select_widget(self, add=False)
            
            # Salva posições iniciais de todos os widgets selecionados para arrasto em conjunto
            self._drag_start_mouse = get_event_global_pos(event)
            target_set = getattr(canvas, "selected_widgets", {self})
            if not target_set:
                target_set = {self}
            for w in list(target_set):
                if is_widget_alive(w):
                    w._drag_start_pos = w.pos()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.edit_mode and self._drag_start_mouse is not None:
            delta = get_event_global_pos(event) - self._drag_start_mouse
            canvas = self.parent()
            snap = getattr(canvas, "snap_to_grid", False) if canvas else False
            grid_size = getattr(canvas, "grid_size", 20) if canvas else 20
            target_set = getattr(canvas, "selected_widgets", {self})
            if not target_set:
                target_set = {self}

            for w in list(target_set):
                if not is_widget_alive(w) or w._drag_start_pos is None:
                    continue
                new_pos = w._drag_start_pos + delta
                if snap:
                    snapped_x = round(new_pos.x() / grid_size) * grid_size
                    snapped_y = round(new_pos.y() / grid_size) * grid_size
                else:
                    snapped_x = new_pos.x()
                    snapped_y = new_pos.y()

                if canvas:
                    if canvas.width() > w.width():
                        snapped_x = max(0, min(snapped_x, canvas.width() - w.width()))
                    else:
                        snapped_x = max(0, snapped_x)
                    if canvas.height() > w.height():
                        snapped_y = max(0, min(snapped_y, canvas.height() - w.height()))
                    else:
                        snapped_y = max(0, snapped_y)
                w.move(snapped_x, snapped_y)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.edit_mode and event.button() == Qt.MouseButton.LeftButton:
            canvas = self.parent()
            grid_size = getattr(canvas, "grid_size", 20) if canvas else 20
            target_set = getattr(canvas, "selected_widgets", {self})
            if not target_set:
                target_set = {self}
            for w in list(target_set):
                if is_widget_alive(w):
                    w._drag_start_pos = None
                    if getattr(canvas, "snap_to_grid", False) and hasattr(w, "snap_to_grid"):
                        w.snap_to_grid(grid_size)
            self._drag_start_mouse = None
        else:
            super().mouseReleaseEvent(event)

    def center_horizontally(self):
        """Centraliza o widget na horizontal do canvas."""
        if not is_widget_alive(self):
            return
        parent = self.parent()
        if parent:
            new_x = max(0, (parent.width() - self.width()) // 2)
            if hasattr(parent, "snap_to_grid") and parent.snap_to_grid:
                grid_size = getattr(parent, "grid_size", 20)
                new_x = round(new_x / grid_size) * grid_size
            self.move(new_x, self.y())

    def fit_to_width(self, margin=20):
        """Ajusta a largura do widget para ocupar toda a largura da tela/canvas com margens."""
        if not is_widget_alive(self):
            return
        parent = self.parent()
        if parent:
            target_w = max(200, parent.width() - (margin * 2))
            self.setFixedWidth(target_w)
            self.move(margin, self.y())
            if isinstance(self.config, dict):
                self.config["width"] = target_w

    def snap_to_grid(self, grid_size=20):
        """Alinha a posição atual do widget para o múltiplo mais próximo da grade."""
        if not is_widget_alive(self):
            return
        new_x = max(0, round(self.x() / grid_size) * grid_size)
        new_y = max(0, round(self.y() / grid_size) * grid_size)
        parent = self.parent()
        if parent:
            if parent.width() > self.width():
                new_x = min(new_x, parent.width() - self.width())
            if parent.height() > self.height():
                new_y = min(new_y, parent.height() - self.height())
        self.move(new_x, new_y)

        # Se snap_size estiver ativo na config, trava também largura e altura em múltiplos do snap
        if isinstance(self.config, dict) and self.config.get("snap_size"):
            if self.config.get("type") == "gauge" or "gauge_size" in self.config:
                style = self.config.get("style", "Arco")
                target_w = max(grid_size, round(self.width() / grid_size) * grid_size)
                target_h = max(grid_size, round(self.height() / grid_size) * grid_size)
                self.setFixedSize(target_w, target_h)
                self.config["width"] = target_w
                self.config["height"] = target_h
                self.config["gauge_size"] = max(target_w, target_h)
            elif self.config.get("led_size"):
                size = max(12, round(int(self.config["led_size"]) / grid_size) * grid_size)
                self.config["led_size"] = size
                if hasattr(self, "btn_val"):
                    self.btn_val.setFixedSize(size, size)
            elif self.config.get("width") and self.config.get("height"):
                target_w = max(grid_size, round(self.width() / grid_size) * grid_size)
                target_h = max(grid_size, round(self.height() / grid_size) * grid_size)
                self.setFixedSize(target_w, target_h)
            elif self.config.get("width"):
                target_w = max(grid_size, round(self.width() / grid_size) * grid_size)
                self.setFixedWidth(target_w)

    def apply_resized_geometry(self, new_geom: QRect):
        """Aplica nova geometria (tamanho e posição) ao widget e atualiza suas configurações."""
        if not is_widget_alive(self):
            return
        w = max(8, new_geom.width())
        h = max(8, new_geom.height())
        self.setFixedSize(w, h)
        self.move(new_geom.topLeft())
        if isinstance(self.config, dict):
            self.config["width"] = w
            self.config["height"] = h

    def _delete_self(self):
        canvas = self.parent()
        if canvas and hasattr(canvas, "selected_widgets"):
            canvas.selected_widgets.discard(self)
        try:
            self.setParent(None)
            self.deleteLater()
        except (RuntimeError, ReferenceError):
            pass

    def _delete_group(self, group):
        canvas = self.parent()
        for w in list(group):
            if canvas and hasattr(canvas, "selected_widgets"):
                canvas.selected_widgets.discard(w)
            if is_widget_alive(w):
                try:
                    w.setParent(None)
                    w.deleteLater()
                except (RuntimeError, ReferenceError):
                    pass

    def _duplicate_group(self, group):
        for w in list(group):
            if is_widget_alive(w) and hasattr(w, "duplicate_callback") and w.duplicate_callback:
                w.duplicate_callback(w)

    def bring_to_front(self):
        """Traz o widget para frente de todos os outros widgets no canvas."""
        if not is_widget_alive(self):
            return
        canvas = self.parent()
        self.raise_()
        if canvas and hasattr(canvas, "overlay") and canvas.overlay is not None:
            canvas.overlay.raise_()
            canvas.overlay.update()
        self.update()

    def send_to_back(self):
        """Envia o widget para trás de todos os outros widgets no canvas."""
        if not is_widget_alive(self):
            return
        self.lower()
        canvas = self.parent()
        if canvas and hasattr(canvas, "overlay") and canvas.overlay is not None:
            canvas.overlay.raise_()
            canvas.overlay.update()
        self.update()

    def _bring_group_to_front(self, group):
        """Traz todos os widgets do grupo para frente, preservando a ordem relativa entre eles."""
        canvas = self.parent()
        if not canvas:
            return
        children = [c for c in canvas.children() if c in group and is_widget_alive(c)]
        for w in children:
            w.raise_()
        if hasattr(canvas, "overlay") and canvas.overlay is not None:
            canvas.overlay.raise_()
            canvas.overlay.update()

    def _send_group_to_back(self, group):
        """Envia todos os widgets do grupo para trás, preservando a ordem relativa entre eles."""
        canvas = self.parent()
        if not canvas:
            return
        children = [c for c in canvas.children() if c in group and is_widget_alive(c)]
        for w in reversed(children):
            w.lower()
        if hasattr(canvas, "overlay") and canvas.overlay is not None:
            canvas.overlay.raise_()
            canvas.overlay.update()

    def show_context_menu(self, global_pos: QPoint | None = None):
        if global_pos is None:
            global_pos = get_event_global_pos()
        canvas = self.parent()
        if hasattr(canvas, "_clean_selected_widgets"):
            canvas._clean_selected_widgets()
        selected = [w for w in list(getattr(canvas, "selected_widgets", [])) if is_widget_alive(w)]
        menu = QMenu(self)

        if len(selected) > 1 and self in selected:
            # Ações em lote para múltiplos widgets selecionados
            action_front_all = QAction(f"Trazer Selecionados para Frente ({len(selected)} itens)", self)
            action_front_all.triggered.connect(lambda: self._bring_group_to_front(selected))

            action_back_all = QAction(f"Enviar Selecionados para Trás ({len(selected)} itens)", self)
            action_back_all.triggered.connect(lambda: self._send_group_to_back(selected))

            grid_size = getattr(canvas, "grid_size", 20)
            action_snap_all = QAction(f"Alinhar Selecionados à Grade ({len(selected)} itens)", self)
            action_snap_all.triggered.connect(lambda: [w.snap_to_grid(grid_size) for w in selected if is_widget_alive(w)])

            action_center_all = QAction(f"Centralizar Selecionados ({len(selected)} itens)", self)
            action_center_all.triggered.connect(lambda: [w.center_horizontally() for w in selected if is_widget_alive(w)])

            action_dup_all = QAction(f"Duplicar Selecionados ({len(selected)} itens)", self)
            action_dup_all.triggered.connect(lambda: self._duplicate_group(selected))

            action_del_all = QAction(f"Excluir Selecionados ({len(selected)} itens)", self)
            action_del_all.triggered.connect(lambda: self._delete_group(selected))

            menu.addAction(action_front_all)
            menu.addAction(action_back_all)
            menu.addSeparator()
            menu.addAction(action_snap_all)
            menu.addAction(action_center_all)
            menu.addSeparator()
            menu.addAction(action_dup_all)
            menu.addAction(action_del_all)
        else:
            # Ações individuais
            action_edit = QAction("Editar Widget", self)
            action_edit.triggered.connect(lambda: self.edit_callback(self) if callable(getattr(self, "edit_callback", None)) else None)

            action_front = QAction("Trazer para Frente", self)
            action_front.triggered.connect(self.bring_to_front)

            action_back = QAction("Enviar para Trás", self)
            action_back.triggered.connect(self.send_to_back)

            action_center = QAction("Centralizar na Horizontal", self)
            action_center.triggered.connect(self.center_horizontally)

            action_full_width = QAction("Ajustar à Largura da Tela (100%)", self)
            action_full_width.triggered.connect(lambda: self.fit_to_width(20))

            grid_size = getattr(canvas, "grid_size", 20)
            action_snap = QAction("Alinhar à Grade", self)
            action_snap.triggered.connect(lambda: self.snap_to_grid(grid_size))

            action_dup = QAction("Duplicar Widget", self)
            action_dup.triggered.connect(lambda: self.duplicate_callback(self) if callable(getattr(self, "duplicate_callback", None)) else None)

            action_del = QAction("Excluir Widget", self)
            action_del.triggered.connect(self._delete_self)

            menu.addAction(action_edit)
            menu.addSeparator()
            menu.addAction(action_front)
            menu.addAction(action_back)
            menu.addSeparator()
            menu.addAction(action_center)
            menu.addAction(action_full_width)
            menu.addAction(action_snap)
            menu.addSeparator()
            menu.addAction(action_dup)
            menu.addAction(action_del)

        menu.exec(global_pos)

    def contextMenuEvent(self, event):
        self.show_context_menu(get_event_global_pos(event))


HANDLE_SIZE = 8

HANDLE_CURSORS = {
    "TL": Qt.CursorShape.SizeFDiagCursor,
    "BR": Qt.CursorShape.SizeFDiagCursor,
    "TR": Qt.CursorShape.SizeBDiagCursor,
    "BL": Qt.CursorShape.SizeBDiagCursor,
    "TM": Qt.CursorShape.SizeVerCursor,
    "BM": Qt.CursorShape.SizeVerCursor,
    "ML": Qt.CursorShape.SizeHorCursor,
    "MR": Qt.CursorShape.SizeHorCursor,
}


def get_handles_for_rect(r: QRect, h_size: int = HANDLE_SIZE) -> dict[str, QRect]:
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    half = h_size // 2
    return {
        "TL": QRect(x - half, y - half, h_size, h_size),
        "TM": QRect(x + w // 2 - half, y - half, h_size, h_size),
        "TR": QRect(x + w - half, y - half, h_size, h_size),
        "ML": QRect(x - half, y + h // 2 - half, h_size, h_size),
        "MR": QRect(x + w - half, y + h // 2 - half, h_size, h_size),
        "BL": QRect(x - half, y + h - half, h_size, h_size),
        "BM": QRect(x + w // 2 - half, y + h - half, h_size, h_size),
        "BR": QRect(x + w - half, y + h - half, h_size, h_size),
    }


def compute_resized_geometry(
    orig_rect: QRect,
    handle: str,
    delta_x: int,
    delta_y: int,
    snap: bool = False,
    grid_size: int = 20,
    min_w: int = 16,
    min_h: int = 16,
    is_shift: bool = False,
) -> QRect:
    x1 = orig_rect.x()
    y1 = orig_rect.y()
    x2 = x1 + orig_rect.width()
    y2 = y1 + orig_rect.height()

    if "L" in handle:
        new_x1 = x1 + delta_x
        if snap:
            new_x1 = round(new_x1 / grid_size) * grid_size
        x1 = min(new_x1, x2 - min_w)
    elif "R" in handle:
        new_x2 = x2 + delta_x
        if snap:
            new_x2 = round(new_x2 / grid_size) * grid_size
        x2 = max(new_x2, x1 + min_w)

    if "T" in handle:
        new_y1 = y1 + delta_y
        if snap:
            new_y1 = round(new_y1 / grid_size) * grid_size
        y1 = min(new_y1, y2 - min_h)
    elif "B" in handle:
        new_y2 = y2 + delta_y
        if snap:
            new_y2 = round(new_y2 / grid_size) * grid_size
        y2 = max(new_y2, y1 + min_h)

    if is_shift and handle in ("TL", "TR", "BL", "BR"):
        w = x2 - x1
        h = y2 - y1
        side = max(w, h)
        if "L" in handle:
            x1 = x2 - side
        else:
            x2 = x1 + side
        if "T" in handle:
            y1 = y2 - side
        else:
            y2 = y1 + side

    return QRect(int(x1), int(y1), int(max(min_w, x2 - x1)), int(max(min_h, y2 - y1)))


class SelectionOverlay(QWidget):
    """
    Camada transparente superior no Canvas para renderização de feedback visual de seleção,
    caixa delimitadora vibrante e 8 alças interativas de redimensionamento idênticas ao MS Paint.
    """
    def __init__(self, parent_canvas: CanvasWidget):
        super().__init__(parent_canvas)
        self.canvas = parent_canvas
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._resizing_widget: DashboardWidget | None = None
        self._resizing_handle: str | None = None
        self._orig_rect: QRect | None = None
        self._drag_start_mouse: QPoint | None = None

        self._moving_widgets = False
        self._drag_start_positions: dict[DashboardWidget, QPoint] = {}

        self._rubber_origin: QPoint | None = None
        self._rubber_current: QPoint | None = None
        self._initial_selection: set[DashboardWidget] = set()

    def _get_active_widget_for_handles(self) -> DashboardWidget | None:
        if hasattr(self.canvas, "_clean_selected_widgets"):
            self.canvas._clean_selected_widgets()
        selected = [w for w in self.canvas.selected_widgets if is_widget_alive(w)]
        if len(selected) == 1:
            return selected[0]
        return None

    def _hit_test_handle(self, pos: QPoint) -> tuple[DashboardWidget | None, str | None]:
        w = self._get_active_widget_for_handles()
        if not w:
            return None, None
        handles = get_handles_for_rect(w.geometry(), HANDLE_SIZE)
        for handle_id, rect in handles.items():
            if rect.adjusted(-4, -4, 4, 4).contains(pos):
                return w, handle_id
        return None, None

    def get_widget_at(self, pos: QPoint) -> DashboardWidget | None:
        children = [
            c for c in self.canvas.children()
            if isinstance(c, DashboardWidget) and is_widget_alive(c) and c.isVisible()
        ]
        for c in reversed(children):
            if c.geometry().contains(pos):
                return c
        return None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if hasattr(self.canvas, "_clean_selected_widgets"):
            self.canvas._clean_selected_widgets()
        selected_widgets = [w for w in self.canvas.selected_widgets if is_widget_alive(w)]

        # 1. Caixa de seleção rubber-band (seleção por retângulo)
        if self._rubber_origin and self._rubber_current:
            rb_rect = QRect(self._rubber_origin, self._rubber_current).normalized()
            painter.save()
            painter.setPen(QPen(QColor("#38bdf8"), 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(QBrush(QColor(56, 189, 248, 35)))
            painter.drawRect(rb_rect)
            painter.restore()

        if not selected_widgets:
            return

        # 2. Destaque vibrante e borda para todos os widgets selecionados
        for w in selected_widgets:
            geom = w.geometry()
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(59, 130, 246, 35)))
            painter.drawRoundedRect(geom, 4, 4)

            pen = QPen(QColor("#3b82f6"), 2, Qt.PenStyle.SolidLine)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(geom, 4, 4)
            painter.restore()

        # 3. 8 Alças de redimensionamento estilo Paint para o widget ativo
        active_widget = self._get_active_widget_for_handles()
        if active_widget:
            handles = get_handles_for_rect(active_widget.geometry(), HANDLE_SIZE)
            painter.save()
            for handle_id, h_rect in handles.items():
                painter.setBrush(QBrush(QColor("#ffffff")))
                painter.setPen(QPen(QColor("#2563eb"), 1.5))
                painter.drawRect(h_rect)
            painter.restore()

    def mousePressEvent(self, event):
        pos = event.pos()
        if event.button() == Qt.MouseButton.LeftButton:
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

            # A. Clicou em uma das 8 alças de redimensionamento?
            w, handle = self._hit_test_handle(pos)
            if w and handle:
                self._resizing_widget = w
                self._resizing_handle = handle
                self._orig_rect = w.geometry()
                self._drag_start_mouse = pos
                return

            # B. Clicou em algum widget no Canvas?
            clicked_widget = self.get_widget_at(pos)
            if clicked_widget:
                if is_ctrl:
                    if clicked_widget in self.canvas.selected_widgets:
                        self.canvas.deselect_widget(clicked_widget)
                    else:
                        self.canvas.select_widget(clicked_widget, add=True)
                else:
                    if clicked_widget not in self.canvas.selected_widgets:
                        self.canvas.clear_selection()
                        self.canvas.select_widget(clicked_widget, add=False)

                # Inicia arrasto em bloco de todos os selecionados
                self._moving_widgets = True
                self._drag_start_mouse = pos
                self._drag_start_positions = {
                    item: item.pos() for item in self.canvas.selected_widgets if is_widget_alive(item)
                }
                self.raise_()
                self.update()
                return

            # C. Clicou no espaço vazio do Canvas -> inicia seleção rubber-band
            if not is_ctrl:
                self.canvas.clear_selection()
            self._rubber_origin = pos
            self._rubber_current = pos
            self._initial_selection = set(self.canvas.selected_widgets)
            self.update()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.pos()

        # 1. Redimensionamento em andamento
        if self._resizing_widget and self._resizing_handle and self._orig_rect and self._drag_start_mouse:
            if not is_widget_alive(self._resizing_widget):
                self._resizing_widget = None
                self._resizing_handle = None
                return
            delta = pos - self._drag_start_mouse
            snap = getattr(self.canvas, "snap_to_grid", False)
            grid_size = getattr(self.canvas, "grid_size", 20)
            is_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            min_w = 8 if getattr(self._resizing_widget, "shape_type", None) == "line" else 16
            min_h = 8 if getattr(self._resizing_widget, "shape_type", None) == "line" else 16

            new_rect = compute_resized_geometry(
                self._orig_rect, self._resizing_handle, delta.x(), delta.y(),
                snap=snap, grid_size=grid_size, min_w=min_w, min_h=min_h, is_shift=is_shift
            )
            self._resizing_widget.apply_resized_geometry(new_rect)
            self.update()
            return

        # 2. Movimentação de widgets selecionados em andamento
        if self._moving_widgets and self._drag_start_mouse:
            delta = pos - self._drag_start_mouse
            snap = getattr(self.canvas, "snap_to_grid", False)
            grid_size = getattr(self.canvas, "grid_size", 20)

            for w, start_pos in self._drag_start_positions.items():
                if not is_widget_alive(w):
                    continue
                new_pos = start_pos + delta
                if snap:
                    snapped_x = round(new_pos.x() / grid_size) * grid_size
                    snapped_y = round(new_pos.y() / grid_size) * grid_size
                else:
                    snapped_x = new_pos.x()
                    snapped_y = new_pos.y()
                if self.canvas.width() > w.width():
                    snapped_x = max(0, min(snapped_x, self.canvas.width() - w.width()))
                else:
                    snapped_x = max(0, snapped_x)
                if self.canvas.height() > w.height():
                    snapped_y = max(0, min(snapped_y, self.canvas.height() - w.height()))
                else:
                    snapped_y = max(0, snapped_y)
                w.move(snapped_x, snapped_y)
            self.update()
            return

        # 3. Rubber-band (seleção por arrasto) em andamento
        if self._rubber_origin:
            self._rubber_current = pos
            rect = QRect(self._rubber_origin, pos).normalized()
            is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if hasattr(self.canvas, "_clean_selected_widgets"):
                self.canvas._clean_selected_widgets()
            for w in self.canvas.findChildren(DashboardWidget):
                if not is_widget_alive(w):
                    continue
                if w.geometry().intersects(rect):
                    w.set_selected(True)
                    self.canvas.selected_widgets.add(w)
                elif not is_ctrl and w not in self._initial_selection:
                    w.set_selected(False)
                    self.canvas.selected_widgets.discard(w)
            self.update()
            return

        # 4. Estado de hover e alteração de cursores do mouse
        w, handle = self._hit_test_handle(pos)
        if handle and handle in HANDLE_CURSORS:
            self.setCursor(HANDLE_CURSORS[handle])
            return

        widget_under_mouse = self.get_widget_at(pos)
        if widget_under_mouse:
            if widget_under_mouse in self.canvas.selected_widgets:
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            return

        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._resizing_widget:
                if is_widget_alive(self._resizing_widget):
                    grid_size = getattr(self.canvas, "grid_size", 20)
                    if getattr(self.canvas, "snap_to_grid", False) and hasattr(self._resizing_widget, "snap_to_grid"):
                        self._resizing_widget.snap_to_grid(grid_size)
                self._resizing_widget = None
                self._resizing_handle = None
                self._orig_rect = None
                self._drag_start_mouse = None
                self.update()
                return

            if self._moving_widgets:
                grid_size = getattr(self.canvas, "grid_size", 20)
                snap = getattr(self.canvas, "snap_to_grid", False)
                for item in list(self._drag_start_positions.keys()):
                    if is_widget_alive(item) and snap and hasattr(item, "snap_to_grid"):
                        item.snap_to_grid(grid_size)
                self._moving_widgets = False
                self._drag_start_positions.clear()
                self._drag_start_mouse = None
                self.update()
                return

            if self._rubber_origin:
                if self._rubber_current:
                    rect = QRect(self._rubber_origin, self._rubber_current).normalized()
                    if rect.width() > 4 and rect.height() > 4:
                        is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                        if not is_ctrl:
                            self.canvas.clear_selection()
                        for w in self.canvas.findChildren(DashboardWidget):
                            if is_widget_alive(w) and w.geometry().intersects(rect):
                                self.canvas.select_widget(w, add=True)
                self._rubber_origin = None
                self._rubber_current = None
                self._initial_selection.clear()
                self.update()
                return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            clicked_widget = self.get_widget_at(event.pos())
            if clicked_widget and hasattr(clicked_widget, "edit_callback") and clicked_widget.edit_callback:
                clicked_widget.edit_callback(clicked_widget)
                return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        pos = event.pos()
        clicked_widget = self.get_widget_at(pos)
        global_pos = get_event_global_pos(event)
        if clicked_widget:
            if clicked_widget not in self.canvas.selected_widgets:
                self.canvas.clear_selection()
                self.canvas.select_widget(clicked_widget, add=False)
                self.update()
            if hasattr(clicked_widget, "show_context_menu"):
                clicked_widget.show_context_menu(global_pos)
            else:
                clicked_widget.contextMenuEvent(event)
        else:
            self.canvas.customContextMenuRequested.emit(pos)

    def keyPressEvent(self, event):
        self.canvas.keyPressEvent(event)


def normalize_can_id(val) -> int:
    """Converte ID CAN (int, hex str com ou sem 0x, decimal) para int de forma segura."""
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return -1
        try:
            return int(val, 16)
        except ValueError:
            try:
                return int(val, 10)
            except ValueError:
                return -1
    return -1


class LabelWidget(DashboardWidget):
    def __init__(self, parent, config):
        super().__init__(parent, config)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        self.lbl = QLabel(str(config.get("text", "")))
        try:
            size = int(config.get("size", 14))
        except (ValueError, TypeError):
            size = 14
        bold = "font-weight: bold;" if config.get("bold", False) else ""
        italic = "font-style: italic;" if config.get("italic", False) else ""
        strike = "text-decoration: line-through;" if config.get("strikethrough", False) else ""
        color = config.get("color", "#ffffff")
        self.lbl.setStyleSheet(f"color: {color}; font-size: {size}px; {bold} {italic} {strike}")
        layout.addWidget(self.lbl)


class IndicatorWidget(DashboardWidget):
    def __init__(self, parent, config):
        super().__init__(parent, config)
        self.target_can_id = normalize_can_id(self.config.get("can_id"))
        try:
            self.config["byte"] = int(self.config.get("byte", 0))
        except (ValueError, TypeError):
            self.config["byte"] = 0
        try:
            self.config["bit"] = int(self.config.get("bit", 0))
        except (ValueError, TypeError):
            self.config["bit"] = 0
        self.config["visual_type"] = self.config.get("visual_type", "LED")
        self.config["val_off"] = str(self.config.get("val_off", "#52525b"))
        self.config["val_on"] = str(self.config.get("val_on", "#10b981"))
        try:
            self.config["led_size"] = int(self.config.get("led_size", 32))
        except (ValueError, TypeError):
            self.config["led_size"] = 32

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        self.lbl_title = QLabel(str(self.config.get("name", "")))
        self.lbl_title.setStyleSheet(f"color: {theme_manager.color('text_secondary')}; font-size: 11px;")
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.lbl_display = QLabel()
        self.lbl_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_display)
        
        self.state = False
        self.update_visuals()

    def process_can_frame(self, can_id: int, freq: float, payload: list):
        if can_id != self.target_can_id:
            return
            
        byte_idx = self.config.get("byte", 0)
        if byte_idx < len(payload):
            bit_idx = self.config.get("bit", 0)
            val = payload[byte_idx]
            new_state = (val & (1 << bit_idx)) != 0
            if new_state != self.state:
                self.state = new_state
                self.update_visuals()

    def update_visuals(self):
        is_on = self.state
        val = self.config.get("val_on", "#10b981") if is_on else self.config.get("val_off", "#52525b")
        
        if self.config.get("visual_type") == "LED":
            color = val if isinstance(val, str) and val.startswith("#") else ("#10b981" if is_on else "#52525b")
            led_size = self.config.get("led_size", 32)
            self.lbl_display.setText("●")
            self.lbl_display.setStyleSheet(f"color: {color}; font-size: {led_size}px;")
        else:
            self.lbl_display.setText(str(val))
            self.lbl_display.setStyleSheet(f"color: {theme_manager.color('text_strong')}; font-size: 14px; font-weight: bold;")




class MultiIndicatorWidget(DashboardWidget):
    def __init__(self, parent, config):
        super().__init__(parent, config)
        self.target_can_id = normalize_can_id(self.config.get("can_id"))
        self.config["visual_type"] = self.config.get("visual_type", "LED")
        try:
            self.config["led_size"] = int(self.config.get("led_size", 32))
        except (ValueError, TypeError):
            self.config["led_size"] = 32

        # Normaliza padrões de estados
        raw_states = self.config.get("states", [])
        normalized_states = []
        for st in raw_states:
            pat = []
            for p in st.get("pattern", []):
                if p is None or p == "" or str(p).lower() in ("xx", "x", "?", "-", "none", "null"):
                    pat.append(None)
                else:
                    try:
                        if isinstance(p, int):
                            pat.append(p)
                        else:
                            p_str = str(p).strip()
                            pat.append(int(p_str, 16 if "0x" in p_str or any(c in 'abcdefABCDEF' for c in p_str) else 10))
                    except Exception:
                        pat.append(None)
            st_dict = dict(st)
            st_dict["pattern"] = pat
            normalized_states.append(st_dict)
        self.config["states"] = normalized_states

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)
        
        self.lbl_title = QLabel(str(self.config.get("name", "")))
        self.lbl_title.setStyleSheet(f"color: {theme_manager.color('text_secondary')}; font-size: 11px;")
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.lbl_display = QLabel()
        self.lbl_display.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_aux = QLabel()
        self.lbl_aux.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_aux.setStyleSheet(f"color: {theme_manager.color('text_secondary')}; font-size: 11px;")
        self.lbl_aux.setWordWrap(True)
        
        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_display)
        layout.addWidget(self.lbl_aux)
        
        self.current_state_idx = -1
        self.update_visuals()

    def process_can_frame(self, can_id: int, freq: float, payload: list):
        if can_id != self.target_can_id:
            return
            
        matched_idx = -1
        states = self.config.get("states", [])
        
        for i, st in enumerate(states):
            pattern = st.get("pattern", [])
            match = True
            for j, p_val in enumerate(pattern):
                if p_val is not None and j < len(payload):
                    if payload[j] != p_val:
                        match = False
                        break
            if match:
                matched_idx = i
                break
                
        if matched_idx != self.current_state_idx:
            self.current_state_idx = matched_idx
            self.update_visuals()

    def update_visuals(self):
        if self.current_state_idx >= 0:
            states = self.config.get("states", [])
            st = states[self.current_state_idx]
            val = st.get("label", "")
            aux = st.get("aux_text", "")
            color = st.get("color", "#ffffff")
        else:
            val = self.config.get("default_label", "??")
            aux = self.config.get("default_aux_text", "")
            color = self.config.get("default_color", "#52525b")
            
        if self.config.get("visual_type") == "LED":
            if not isinstance(color, str) or not color.startswith("#"):
                color = "#52525b"
            led_size = self.config.get("led_size", 32)
            self.lbl_display.setText("●")
            self.lbl_display.setStyleSheet(f"color: {color}; font-size: {led_size}px;")

            if val and aux:
                self.lbl_aux.setText(f"{val} — {aux}")
                self.lbl_aux.setVisible(True)
            elif val or aux:
                self.lbl_aux.setText(str(val or aux))
                self.lbl_aux.setVisible(True)
            else:
                self.lbl_aux.setText("")
                self.lbl_aux.setVisible(False)
        else:
            self.lbl_display.setText(str(val))
            self.lbl_display.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: bold;")
            if aux:
                self.lbl_aux.setText(str(aux))
                self.lbl_aux.setVisible(True)
            else:
                self.lbl_aux.setText("")
                self.lbl_aux.setVisible(False)

        tip_parts = [f"Widget: {self.config.get('name', 'Multi-Estado')}"]
        if self.target_can_id is not None:
            tip_parts.append(f"ID CAN: 0x{self.target_can_id:03X}")
        if val:
            tip_parts.append(f"Estado: {val}")
        if aux:
            tip_parts.append(f"Info: {aux}")
        self.setToolTip("\n".join(tip_parts))


class GaugeWidget(DashboardWidget):
    """Indicador analógico tipo gauge com arco de progresso ou barras."""

    def __init__(self, parent, config):
        super().__init__(parent, config)
        self.target_can_id = normalize_can_id(self.config.get("can_id"))

        # Determinar modo de conversão (factor_offset ou two_point)
        mode = self.config.get("conversion_mode")
        if not mode:
            if "factor" in self.config or "factor_str" in self.config:
                mode = "factor_offset"
            else:
                mode = "two_point"
        self.config["conversion_mode"] = mode

        # Extração de bits e bytes
        try:
            self.config["start_byte"] = int(self.config.get("start_byte", self.config.get("byte", 0)))
        except (ValueError, TypeError):
            self.config["start_byte"] = 0
        self.config["byte"] = self.config["start_byte"]

        try:
            self.config["start_bit"] = int(self.config.get("start_bit", 0))
        except (ValueError, TypeError):
            self.config["start_bit"] = 0

        try:
            legacy_bytes = int(self.config.get("byte_len", 1))
        except (ValueError, TypeError):
            legacy_bytes = 1
        try:
            self.config["bit_length"] = int(self.config.get("bit_length", legacy_bytes * 8))
        except (ValueError, TypeError):
            self.config["bit_length"] = 16
        self.config["byte_len"] = max(1, (self.config["bit_length"] + 7) // 8)

        self.config["endianness"] = str(self.config.get("endianness", "little" if mode == "factor_offset" else "big")).lower()
        self.config["is_signed"] = bool(self.config.get("is_signed", False))

        # Fórmula direta
        factor_val = parse_factor_str(self.config.get("factor", 1.0))
        self.config["factor"] = factor_val
        try:
            self.config["offset"] = float(self.config.get("offset", 0.0))
        except (ValueError, TypeError):
            self.config["offset"] = 0.0

        # Escala por 2 pontos (legado)
        try:
            self.config["val_min_raw"] = float(self.config.get("val_min_raw", 0))
        except (ValueError, TypeError):
            self.config["val_min_raw"] = 0.0
        try:
            self.config["val_max_raw"] = float(self.config.get("val_max_raw", 255))
        except (ValueError, TypeError):
            self.config["val_max_raw"] = 255.0
        try:
            self.config["val_min_conv"] = float(self.config.get("val_min_conv", 0.0))
        except (ValueError, TypeError):
            self.config["val_min_conv"] = 0.0
        try:
            self.config["val_max_conv"] = float(self.config.get("val_max_conv", 100.0))
        except (ValueError, TypeError):
            self.config["val_max_conv"] = 100.0

        # Faixa do mostrador
        try:
            self.config["display_min"] = float(self.config.get("display_min", self.config["val_min_conv"]))
        except (ValueError, TypeError):
            self.config["display_min"] = self.config["val_min_conv"]
        try:
            self.config["display_max"] = float(self.config.get("display_max", self.config["val_max_conv"]))
        except (ValueError, TypeError):
            self.config["display_max"] = self.config["val_max_conv"]

        has_explicit_size = ("gauge_size" in self.config)
        try:
            self.config["gauge_size"] = int(self.config.get("gauge_size", 160))
        except (ValueError, TypeError):
            self.config["gauge_size"] = 160
        self.config["show_float"] = bool(self.config.get("show_float", False))
        self.config["invert_direction"] = bool(self.config.get("invert_direction", False))

        self._has_frame = False
        if mode == "factor_offset":
            if factor_val != 0.0:
                self._raw_value = (self.config["display_min"] - self.config["offset"]) / factor_val
            else:
                self._raw_value = 0.0
        else:
            self._raw_value = self.config["val_min_raw"]

        style = self.config.get("style", "Arco")
        cfg_w = self.config.get("width")
        cfg_h = self.config.get("height")
        gauge_size = self.config["gauge_size"]

        if cfg_w is not None and cfg_h is not None and int(cfg_w) > 0 and int(cfg_h) > 0:
            w = int(cfg_w)
            h = int(cfg_h)
        elif has_explicit_size:
            if style == "Barra Horizontal":
                w = int(gauge_size)
                h = int(cfg_h) if cfg_h and int(cfg_h) > 0 else 60
            elif style == "Barra Vertical":
                w = int(cfg_w) if cfg_w and int(cfg_w) > 0 else 70
                h = int(gauge_size) if int(gauge_size) > 60 else 220
            elif style == "Texto Apenas":
                w = int(gauge_size)
                h = int(cfg_h) if cfg_h and int(cfg_h) > 0 else 60
            else:  # Arco
                w = int(gauge_size)
                h = int(gauge_size) + 30
        else:
            # Padrões dedicados por estilo quando nenhuma dimensão foi especificada
            if style == "Barra Horizontal":
                w = 240
                h = 60
            elif style == "Barra Vertical":
                w = 70
                h = 220
            elif style == "Texto Apenas":
                w = 160
                h = 60
            else:  # Arco
                w = 160
                h = 190

        w = max(24, w)
        h = max(24, h)
        self.setFixedSize(w, h)
        self.config["width"] = w
        self.config["height"] = h
        self.config["gauge_size"] = max(w, h)

        self._update_tooltip()

    def _update_tooltip(self):
        name = self.config.get("name", "Gauge")
        cid = self.config.get("can_id", "")
        unit = self.config.get("unit", "")
        mode = self.config.get("conversion_mode", "factor_offset")
        val = self._get_conv_value()
        val_str = f"{val:.2f} {unit}".strip() if self.config.get("show_float") else f"{int(round(val))} {unit}".strip()
        lines = [f"<b>{name}</b> (ID: 0x{cid})", f"Valor: <b>{val_str}</b> (Raw: {int(round(self._raw_value))})"]
        if mode == "factor_offset":
            factor = self.config.get("factor", 1.0)
            offset = self.config.get("offset", 0.0)
            endian = "Intel (Little-Endian)" if self.config.get("endianness") == "little" else "Motorola (Big-Endian)"
            sb = self.config.get("start_byte", 0)
            nbits = self.config.get("bit_length", 16)
            lines.append(f"Decodificação: {endian} | Byte {sb} ({nbits}b)")
            sign_str = f"+ {offset:g}" if offset >= 0 else f"- {abs(offset):g}"
            lines.append(f"Fórmula: (Raw × {factor:g}) {sign_str}")
        else:
            lines.append(f"Modo: 2 Pontos ({self.config.get('val_min_raw', 0)}➔{self.config.get('val_min_conv', 0)})")
        self.setToolTip("<br>".join(lines))

    def apply_resized_geometry(self, new_geom: QRect):
        super().apply_resized_geometry(new_geom)
        style = self.config.get("style", "Arco")
        if style == "Arco":
            self.config["gauge_size"] = max(40, min(self.width(), self.height()))
        else:
            self.config["gauge_size"] = max(self.width(), self.height())
        self.update()

    def _get_conv_value(self) -> float:
        mode = self.config.get("conversion_mode", "factor_offset")
        if mode == "factor_offset":
            factor = parse_factor_str(self.config.get("factor", 1.0))
            offset = float(self.config.get("offset", 0.0))
            return (self._raw_value * factor) + offset
        else:
            v_min = self.config["val_min_raw"]
            v_max = self.config["val_max_raw"]
            c_min = self.config["val_min_conv"]
            c_max = self.config["val_max_conv"]

            if v_max == v_min:
                return c_min
            
            ratio = (self._raw_value - v_min) / (v_max - v_min)
            return c_min + ratio * (c_max - c_min)

    def process_can_frame(self, can_id: int, freq: float, payload: list):
        if can_id != self.target_can_id:
            return

        mode = self.config.get("conversion_mode", "factor_offset")
        if mode == "factor_offset":
            raw = extract_can_signal(
                payload,
                start_byte=self.config.get("start_byte", self.config.get("byte", 0)),
                start_bit=self.config.get("start_bit", 0),
                bit_len=self.config.get("bit_length", 16),
                endianness=self.config.get("endianness", "little"),
                signed=self.config.get("is_signed", False)
            )
            if raw != self._raw_value or not self._has_frame:
                self._has_frame = True
                self._raw_value = raw
                self._update_tooltip()
                self.update()
        else:
            byte_idx = self.config.get("byte", self.config.get("start_byte", 0))
            bit_len = self.config.get("bit_length", self.config.get("byte_len", 1) * 8)
            start_bit = self.config.get("start_bit", 0)
            endianness = self.config.get("endianness", "big")
            signed = self.config.get("is_signed", False)

            raw = extract_can_signal(
                payload,
                start_byte=byte_idx,
                start_bit=start_bit,
                bit_len=bit_len,
                endianness=endianness,
                signed=signed
            )

            # Clamp raw value se aplicável no modo 2 pontos
            v_min = self.config["val_min_raw"]
            v_max = self.config["val_max_raw"]
            real_min = min(v_min, v_max)
            real_max = max(v_min, v_max)
            raw = max(real_min, min(real_max, float(raw)))

            if raw != self._raw_value or not self._has_frame:
                self._has_frame = True
                self._raw_value = raw
                self._update_tooltip()
                self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        W = self.width()
        H = self.height()
        if W <= 0 or H <= 0:
            return

        style = self.config.get("style", "Arco")
        name = self.config.get("name", "")
        unit = self.config.get("unit", "")
        show_float = self.config.get("show_float", False)
        invert = self.config.get("invert_direction", False)
        
        mode = self.config.get("conversion_mode", "factor_offset")
        if mode == "factor_offset":
            c_min = float(self.config.get("display_min", self.config.get("val_min_conv", 0.0)))
            c_max = float(self.config.get("display_max", self.config.get("val_max_conv", 100.0)))
        else:
            c_min = float(self.config.get("val_min_conv", 0.0))
            c_max = float(self.config.get("val_max_conv", 100.0))
        
        val_conv = self._get_conv_value()

        # Format number
        if show_float:
            val_text = f"{val_conv:.2f}{' ' + unit if unit else ''}"
        else:
            val_text = f"{int(round(val_conv))}{' ' + unit if unit else ''}"

        # Calculate ratio (0 to 1) for coloring and bars
        c_real_min, c_real_max = min(c_min, c_max), max(c_min, c_max)
        if c_real_max == c_real_min:
            ratio = 0.0
        else:
            ratio = (val_conv - c_min) / (c_max - c_min)
            ratio = max(0.0, min(1.0, ratio))

        # Color interpolation (green -> yellow -> red)
        if ratio < 0.5:
            r = int(255 * (ratio * 2))
            g = 220
        else:
            r = 255
            g = int(220 * (1 - (ratio - 0.5) * 2))
        bar_color = QColor(r, g, 60)

        if style == "Barra Horizontal":
            t = theme_manager.tokens
            pad_x = max(6, min(14, int(W * 0.03)))
            avail_w = max(10, W - (pad_x * 2))

            if H >= 42:
                # Linha de cabeçalho: Nome (esquerda) e Valor (direita)
                hdr_h = min(22, max(14, int(H * 0.32)))
                y_hdr = 2
                
                painter.setPen(QColor(t["text_secondary"]))
                font_name = QFont()
                font_name.setPixelSize(min(13, max(8, int(hdr_h * 0.75))))
                painter.setFont(font_name)
                name_w = int(avail_w * 0.58)
                painter.drawText(pad_x, y_hdr, name_w, hdr_h,
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

                painter.setPen(QColor(t["text_strong"]))
                font_val = QFont()
                font_val.setPixelSize(min(14, max(9, int(hdr_h * 0.85))))
                font_val.setBold(True)
                painter.setFont(font_val)
                val_w = avail_w - name_w
                painter.drawText(pad_x + name_w, y_hdr, val_w, hdr_h,
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, val_text)

                # Barra horizontal inferior
                y_bar = y_hdr + hdr_h + 3
                h_bar = max(6, H - y_bar - 4)
                radius = min(4, max(2, h_bar // 2))

                painter.setBrush(QBrush(QColor(t["gauge_track_bg"])))
                painter.setPen(QPen(QColor(t["gauge_track_border"]), 1))
                painter.drawRoundedRect(pad_x, y_bar, avail_w, h_bar, radius, radius)

                w_fill = int(avail_w * ratio)
                if w_fill > 0:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(bar_color))
                    if invert:
                        painter.drawRoundedRect(pad_x + avail_w - w_fill, y_bar, w_fill, h_bar, radius, radius)
                    else:
                        painter.drawRoundedRect(pad_x, y_bar, w_fill, h_bar, radius, radius)
            else:
                # Barra compacta (H < 42) com texto sobreposto
                pad_y = 2
                h_bar = max(6, H - (pad_y * 2))
                radius = min(4, max(2, h_bar // 2))

                painter.setBrush(QBrush(QColor(t["gauge_track_bg"])))
                painter.setPen(QPen(QColor(t["gauge_track_border"]), 1))
                painter.drawRoundedRect(pad_x, pad_y, avail_w, h_bar, radius, radius)

                w_fill = int(avail_w * ratio)
                if w_fill > 0:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(bar_color))
                    if invert:
                        painter.drawRoundedRect(pad_x + avail_w - w_fill, pad_y, w_fill, h_bar, radius, radius)
                    else:
                        painter.drawRoundedRect(pad_x, pad_y, w_fill, h_bar, radius, radius)

                label_txt = f"{name}: {val_text}" if name else val_text
                painter.setPen(QColor(t["text_strong"]))
                font_val = QFont()
                font_val.setPixelSize(min(13, max(8, h_bar - 4)))
                font_val.setBold(True)
                painter.setFont(font_val)
                painter.drawText(pad_x, pad_y, avail_w, h_bar,
                                 Qt.AlignmentFlag.AlignCenter, label_txt)

        elif style == "Barra Vertical":
            t = theme_manager.tokens
            if H >= 60:
                # Topo: Nome
                if name:
                    hdr_h = min(20, max(12, int(H * 0.08)))
                    y_hdr = 2
                    painter.setPen(QColor(t["text_secondary"]))
                    font_name = QFont()
                    font_name.setPixelSize(min(12, max(8, int(W / 5), int(hdr_h * 0.8))))
                    painter.setFont(font_name)
                    painter.drawText(2, y_hdr, W - 4, hdr_h,
                                     Qt.AlignmentFlag.AlignCenter, name)
                    y_bar_top = y_hdr + hdr_h + 3
                else:
                    y_bar_top = 4

                # Base: Valor numérico
                val_h = min(24, max(14, int(H * 0.10)))
                y_val = H - val_h - 2
                painter.setPen(QColor(t["text_strong"]))
                font_val = QFont()
                font_val.setPixelSize(min(14, max(9, int(W / 4.5), int(val_h * 0.85))))
                font_val.setBold(True)
                painter.setFont(font_val)
                painter.drawText(2, y_val, W - 4, val_h,
                                 Qt.AlignmentFlag.AlignCenter, val_text)

                # Trilho vertical central
                y_bar = y_bar_top
                h_bar = max(10, y_val - 3 - y_bar)

                if W <= 40:
                    w_bar = max(8, W - 8)
                elif W <= 100:
                    w_bar = max(16, min(W - 12, int(W * 0.70)))
                else:
                    w_bar = max(24, min(W - 20, int(W * 0.55)))

                x_bar = (W - w_bar) // 2
                radius = min(4, max(2, w_bar // 2))

                painter.setBrush(QBrush(QColor(t["gauge_track_bg"])))
                painter.setPen(QPen(QColor(t["gauge_track_border"]), 1))
                painter.drawRoundedRect(x_bar, y_bar, w_bar, h_bar, radius, radius)

                h_fill = int(h_bar * ratio)
                if h_fill > 0:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(bar_color))
                    if invert:
                        painter.drawRoundedRect(x_bar, y_bar, w_bar, h_fill, radius, radius)
                    else:
                        painter.drawRoundedRect(x_bar, y_bar + h_bar - h_fill, w_bar, h_fill, radius, radius)
            else:
                # Barra vertical curta (H < 60)
                pad_y = 2
                h_bar = max(6, H - (pad_y * 2))
                w_bar = max(8, W - 8)
                x_bar = (W - w_bar) // 2
                radius = min(4, max(2, w_bar // 2))

                painter.setBrush(QBrush(QColor(t["gauge_track_bg"])))
                painter.setPen(QPen(QColor(t["gauge_track_border"]), 1))
                painter.drawRoundedRect(x_bar, pad_y, w_bar, h_bar, radius, radius)

                h_fill = int(h_bar * ratio)
                if h_fill > 0:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(bar_color))
                    if invert:
                        painter.drawRoundedRect(x_bar, pad_y, w_bar, h_fill, radius, radius)
                    else:
                        painter.drawRoundedRect(x_bar, pad_y + h_bar - h_fill, w_bar, h_fill, radius, radius)

                painter.setPen(QColor(t["text_strong"]))
                font_val = QFont()
                font_val.setPixelSize(min(12, max(8, h_bar // 2)))
                font_val.setBold(True)
                painter.setFont(font_val)
                painter.drawText(0, pad_y, W, h_bar,
                                 Qt.AlignmentFlag.AlignCenter, val_text)

        elif style == "Arco":
            t = theme_manager.tokens
            hdr_h = min(22, max(14, int(H * 0.14)))
            y_title = H - hdr_h - 2
            painter.setPen(QColor(t["text_secondary"]))
            font_name = QFont()
            font_name.setPixelSize(min(13, max(8, int(hdr_h * 0.8))))
            painter.setFont(font_name)
            painter.drawText(0, y_title, W, hdr_h,
                             Qt.AlignmentFlag.AlignCenter, name)

            avail_h = max(20, y_title - 2)
            avail_w = W
            arc_size = min(avail_w, avail_h)
            cx = W // 2
            cy = avail_h // 2
            margin = max(6, arc_size // 15)
            radius = (arc_size // 2) - margin
            pen_width = max(4, arc_size // 12)

            pen_bg = QPen(QColor(t["gauge_arc_bg"]), pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_bg)
            start_angle = 225 * 16
            span_angle  = -270 * 16
            painter.drawArc(cx - radius, cy - radius, radius * 2, radius * 2, start_angle, span_angle)

            pen_val = QPen(bar_color, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_val)
            if invert:
                painter.drawArc(cx - radius, cy - radius, radius * 2, radius * 2,
                                start_angle + span_angle, -int(span_angle * ratio))
                angle_deg = 225 - 270 + ratio * 270
            else:
                painter.drawArc(cx - radius, cy - radius, radius * 2, radius * 2,
                                start_angle, int(span_angle * ratio))
                angle_deg = 225 - ratio * 270

            angle_rad = math.radians(angle_deg)
            needle_len = max(4, radius - pen_width - (arc_size // 20))
            nx = cx + needle_len * math.cos(angle_rad)
            ny = cy - needle_len * math.sin(angle_rad)
            painter.setPen(QPen(QColor(t["gauge_needle"]), max(2, arc_size // 50), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(int(cx), int(cy), int(nx), int(ny))

            painter.setBrush(QBrush(QColor(t["gauge_hub"])))
            painter.setPen(Qt.PenStyle.NoPen)
            center_dot = max(4, arc_size // 15)
            painter.drawEllipse(cx - center_dot // 2, cy - center_dot // 2, center_dot, center_dot)

            painter.setPen(QColor(t["text_strong"]))
            font_val = QFont()
            font_val.setPixelSize(min(26, max(10, arc_size // 7)))
            font_val.setBold(True)
            painter.setFont(font_val)
            painter.drawText(cx - arc_size // 2, cy + radius // 4, arc_size, 26,
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, val_text)

            painter.setPen(QColor(t["text_muted"]))
            font_mm = QFont()
            font_mm.setPixelSize(min(11, max(7, arc_size // 16)))
            painter.setFont(font_mm)
            txt_min = f"{c_min:.1f}" if show_float else f"{int(c_min)}"
            txt_max = f"{c_max:.1f}" if show_float else f"{int(c_max)}"
            lbl_w = max(40, arc_size // 3)
            painter.drawText(cx - radius, cy + radius // 2 + 4, lbl_w, 16,
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt_min)
            painter.drawText(cx + radius - lbl_w, cy + radius // 2 + 4, lbl_w, 16,
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt_max)

        elif style == "Texto Apenas":
            if name and H >= 36:
                hdr_h = min(20, max(12, int(H * 0.28)))
                painter.setPen(QColor(theme_manager.color("text_secondary")))
                font_name = QFont()
                font_name.setPixelSize(min(13, max(8, int(hdr_h * 0.8))))
                painter.setFont(font_name)
                painter.drawText(4, 2, W - 8, hdr_h,
                                 Qt.AlignmentFlag.AlignCenter, name)

                val_y = 2 + hdr_h + 2
                val_h = H - val_y - 2
                painter.setPen(bar_color)
                font_val = QFont()
                font_val.setPixelSize(min(42, max(12, int(val_h * 0.7), int(W / 6))))
                font_val.setBold(True)
                painter.setFont(font_val)
                painter.drawText(4, val_y, W - 8, val_h,
                                 Qt.AlignmentFlag.AlignCenter, val_text)
            else:
                painter.setPen(bar_color)
                font_val = QFont()
                font_val.setPixelSize(min(48, max(12, int(H * 0.6), int(W / 6))))
                font_val.setBold(True)
                painter.setFont(font_val)
                label_txt = f"{name}: {val_text}" if (name and H < 36) else val_text
                painter.drawText(0, 0, W, H,
                                 Qt.AlignmentFlag.AlignCenter, label_txt)


class ControllerWidget(DashboardWidget):
    def __init__(self, parent, config, can_thread=None):
        super().__init__(parent, config)
        self._can_thread = can_thread
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        self.btn = QPushButton(str(config.get("name", "Botão")))
        self.btn.setStyleSheet("background-color: #4e44dd; color: white; padding: 10px; border-radius: 4px; font-weight: bold;")
        self.btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.btn)

        w = config.get("width")
        h = config.get("height")
        if w and h:
            self.setFixedSize(int(w), int(h))
        elif w:
            self.setFixedWidth(int(w))
        
        b = str(config.get("behavior", ""))
        if "Pulso (Apenas Click" in b:
            self.btn.clicked.connect(self._send_on)
        elif "Segurar (Ao apertar" in b:
            self.btn.pressed.connect(self._send_on)
            self.btn.released.connect(self._send_off)
        elif "Segurar Contínuo" in b:
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._send_on)
            self.btn.pressed.connect(self._start_continuous)
            self.btn.released.connect(self._stop_continuous)
        elif "Toggle Chave" in b:
            self.btn.setCheckable(True)
            self.btn.toggled.connect(self._on_toggle_single)
        elif "Toggle Contínuo" in b:
            self.btn.setCheckable(True)
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._send_on)
            self.btn.toggled.connect(self._on_toggle_continuous)

    @property
    def can_thread(self):
        parent = self.parent()
        while parent is not None:
            if hasattr(parent, "can_thread") and parent.can_thread is not None:
                return parent.can_thread
            parent = parent.parent()
        return self._can_thread

    def _parse_payload(self, text):
        fmt = self.config.get("format", "HEX")
        parts = str(text).strip().split()
        return [int(p, 16) if fmt == "HEX" else int(p, 2) for p in parts]

    def _send(self, payload_str):
        worker = self.can_thread
        if not worker or worker.mode == "IDLE":
            return
        try:
            can_id = normalize_can_id(self.config.get("can_id"))
            if can_id < 0:
                return
            data = self._parse_payload(payload_str)
            worker.send_message(can_id, data)
        except Exception:
            pass

    def _send_on(self):
        self._send(self.config.get("payload_on", ""))

    def _send_off(self):
        self._send(self.config.get("payload_off", ""))

    def _start_continuous(self):
        self._send_on()
        hz = self.config.get("hz", 10)
        try:
            hz = max(1, int(hz))
        except Exception:
            hz = 10
        if hasattr(self, 'timer'):
            self.timer.start(int(1000 / hz))

    def _stop_continuous(self):
        if hasattr(self, 'timer'):
            self.timer.stop()
        self._send_off()

    def _on_toggle_single(self, checked):
        if checked:
            self.btn.setStyleSheet("background-color: #10b981; color: white; padding: 10px; border-radius: 4px; font-weight: bold;")
            self._send_on()
        else:
            self.btn.setStyleSheet("background-color: #4e44dd; color: white; padding: 10px; border-radius: 4px; font-weight: bold;")
            self._send_off()

    def _on_toggle_continuous(self, checked):
        if checked:
            self.btn.setStyleSheet("background-color: #10b981; color: white; padding: 10px; border-radius: 4px; font-weight: bold;")
            self._start_continuous()
        else:
            self.btn.setStyleSheet("background-color: #4e44dd; color: white; padding: 10px; border-radius: 4px; font-weight: bold;")
            self._stop_continuous()


class IncrementalControllerWidget(DashboardWidget):
    """
    Widget de controle multicanal / incremental de variáveis CAN.
    Envia frames com dados de múltiplos bytes, suportando envio periódico (Hz),
    intertravamento (exclusão mútua), barras gráficas, sliders e botões de passo/mín/máx.
    """
    def __init__(self, parent, config, can_thread=None):
        super().__init__(parent, config)
        self._can_thread = can_thread
        self.target_can_id = normalize_can_id(self.config.get("can_id", "480"))
        self.hz = max(1, int(self.config.get("hz", 20)))
        self.is_transmitting = self.config.get("periodic", True)
        self.mutual_exclusion = self.config.get("mutual_exclusion", True)
        
        # Payload base de 8 bytes
        self.current_payload = self._parse_base_payload(self.config.get("base_payload", "00 00 00 00 00 00 00 00"))
        
        self.channel_uis = []
        self._is_updating = False
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._send_periodic_frame)
        
        self._build_ui()
        
        # Aplica os valores iniciais dos canais ao payload
        for info in self.channel_uis:
            byte_idx = info["byte"]
            val = info["slider"].value()
            if 0 <= byte_idx < len(self.current_payload):
                self.current_payload[byte_idx] = val
        
        if self.is_transmitting:
            self.timer.start(max(1, int(1000 / self.hz)))

    @property
    def can_thread(self):
        parent = self.parent()
        while parent is not None:
            if hasattr(parent, "can_thread") and parent.can_thread is not None:
                return parent.can_thread
            parent = parent.parent()
        return self._can_thread

    def _parse_base_payload(self, text: str) -> list[int]:
        try:
            parts = str(text).strip().split()
            bytes_list = [int(p, 16) for p in parts]
            while len(bytes_list) < 8:
                bytes_list.append(0)
            return bytes_list[:8]
        except Exception:
            return [0] * 8

    def _build_ui(self):
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            IncrementalControllerWidget {
                background-color: #202024;
                border: 1px solid #323238;
                border-radius: 8px;
            }
            IncrementalControllerWidget QLabel {
                color: #e4e4e7;
            }
        """)
        self.setMinimumWidth(380)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # ── Header ──────────────────────────────────────────
        header = QHBoxLayout()
        header.setSpacing(8)

        title_lbl = QLabel(str(self.config.get("name", "Controlador Incremental")))
        title_lbl.setStyleSheet("color: white; font-weight: bold; font-size: 13px;")
        
        id_str = f"0x{self.target_can_id:03X}" if self.target_can_id >= 0 else "N/A"
        id_badge = QLabel(f"ID: {id_str}")
        id_badge.setStyleSheet(
            "background-color: #1e293b; color: #38bdf8; font-weight: bold; font-size: 11px;"
            " padding: 2px 6px; border-radius: 4px; border: 1px solid #0284c7;"
        )

        header.addWidget(title_lbl)
        header.addWidget(id_badge)
        header.addStretch()

        # Botão de disparo único
        btn_pulse = QPushButton("Pulso")
        btn_pulse.setToolTip("Envia 1 frame com os valores atuais")
        btn_pulse.setStyleSheet(
            "QPushButton { background-color: #2e3035; color: white; border: 1px solid #444;"
            "  border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background-color: #3b82f6; border-color: #3b82f6; }"
        )
        btn_pulse.clicked.connect(self._send_frame_now)
        header.addWidget(btn_pulse)

        # Botão de Toggle de Transmissão Cíclica
        self.btn_toggle_tx = QPushButton("⏸ Tx ON" if self.is_transmitting else "▶ Tx OFF")
        self.btn_toggle_tx.setToolTip(f"Transmissão cíclica a {self.hz} Hz")
        self._update_tx_btn_style()
        self.btn_toggle_tx.clicked.connect(self._toggle_tx)
        header.addWidget(self.btn_toggle_tx)

        layout.addLayout(header)

        # ── Canais ──────────────────────────────────────────
        channels = self.config.get("channels", [])
        if not channels:
            channels = [
                {"name": "Canal A", "byte": 0, "min": 0, "max": 255, "step": 10, "default": 0, "color": "#3b82f6"},
                {"name": "Canal B", "byte": 1, "min": 0, "max": 255, "step": 10, "default": 0, "color": "#ef4444"}
            ]

        for i, ch in enumerate(channels):
            ch_frame = QFrame()
            ch_frame.setStyleSheet("""
                QFrame {
                    background-color: #18181b;
                    border: 1px solid #27272a;
                    border-radius: 6px;
                }
            """)
            ch_layout = QVBoxLayout(ch_frame)
            ch_layout.setContentsMargins(8, 6, 8, 6)
            ch_layout.setSpacing(4)

            ch_name = str(ch.get("name", f"Canal {i+1}"))
            byte_idx = int(ch.get("byte", i))
            min_val = int(ch.get("min", 0))
            max_val = int(ch.get("max", 255))
            step_val = int(ch.get("step", 10))
            def_val = int(ch.get("default", min_val))
            color_hex = str(ch.get("color", "#3b82f6"))

            # Linha de Identificação: Nome Destacado + Byte + Leitura Numérica
            info_row = QHBoxLayout()
            name_lbl = QLabel(ch_name)
            name_lbl.setStyleSheet(f"color: {color_hex}; font-weight: bold; font-size: 12px;")
            
            byte_lbl = QLabel(f"[Byte {byte_idx}]")
            byte_lbl.setStyleSheet("color: #71717a; font-size: 11px;")

            val_lbl = QLabel()
            val_lbl.setStyleSheet("color: #e4e4e7; font-weight: bold; font-size: 11px;")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            info_row.addWidget(name_lbl)
            info_row.addWidget(byte_lbl)
            info_row.addStretch()
            info_row.addWidget(val_lbl)
            ch_layout.addLayout(info_row)

            # Barra Gráfica de Nível (Visual Progress Bar)
            pbar = QProgressBar()
            pbar.setRange(min_val, max_val)
            pbar.setValue(def_val)
            pbar.setTextVisible(False)
            pbar.setFixedHeight(8)
            pbar.setStyleSheet(f"""
                QProgressBar {{
                    background-color: #27272a;
                    border: none;
                    border-radius: 4px;
                }}
                QProgressBar::chunk {{
                    background-color: {color_hex};
                    border-radius: 4px;
                }}
            """)
            ch_layout.addWidget(pbar)

            # Slider para controle contínuo e suave
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(min_val, max_val)
            slider.setValue(def_val)
            slider.setStyleSheet(f"""
                QSlider::groove:horizontal {{
                    border: none;
                    height: 4px;
                    background: #3f3f46;
                    border-radius: 2px;
                }}
                QSlider::sub-page:horizontal {{
                    background: {color_hex};
                    border-radius: 2px;
                }}
                QSlider::handle:horizontal {{
                    background: white;
                    border: 1px solid #52525b;
                    width: 14px;
                    margin-top: -5px;
                    margin-bottom: -5px;
                    border-radius: 7px;
                }}
            """)
            ch_layout.addWidget(slider)

            # Botões de Ação Rápida: [Min] [-Passo] [+Passo] [Max] + Ajuste de Passo + Valor Atual
            btn_row = QHBoxLayout()
            btn_row.setSpacing(4)

            btn_min = QPushButton(f"Min ({min_val})")
            btn_min.setStyleSheet("QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px solid #3f3f46; border-radius: 3px; font-size: 10px; padding: 2px 4px; } QPushButton:hover { background-color: #3f3f46; color: white; }")
            
            btn_dec = QPushButton(f"-{step_val}")
            btn_dec.setStyleSheet(f"QPushButton {{ background-color: #27272a; color: white; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; font-weight: bold; padding: 2px 8px; }} QPushButton:hover {{ background-color: {color_hex}; color: white; }}")

            btn_inc = QPushButton(f"+{step_val}")
            btn_inc.setStyleSheet(f"QPushButton {{ background-color: #27272a; color: white; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; font-weight: bold; padding: 2px 8px; }} QPushButton:hover {{ background-color: {color_hex}; color: white; }}")

            btn_max = QPushButton(f"Max ({max_val})")
            btn_max.setStyleSheet("QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px solid #3f3f46; border-radius: 3px; font-size: 10px; padding: 2px 4px; } QPushButton:hover { background-color: #3f3f46; color: white; }")

            lbl_step = QLabel("Passo:")
            lbl_step.setStyleSheet("color: #71717a; font-size: 10px;")

            sp_step = QSpinBox()
            sp_step.setRange(1, max(1, max_val - min_val))
            sp_step.setValue(step_val)
            sp_step.setFixedWidth(50)
            sp_step.setStyleSheet("QSpinBox { background-color: #1e1e24; color: white; border: 1px solid #3f3f46; border-radius: 3px; font-size: 10px; }")

            lbl_val = QLabel("Valor:")
            lbl_val.setStyleSheet("color: #a1a1aa; font-size: 10px; font-weight: bold;")

            sp_val = QSpinBox()
            sp_val.setRange(min_val, max_val)
            sp_val.setValue(def_val)
            sp_val.setKeyboardTracking(False)
            sp_val.setFixedWidth(62)
            sp_val.setToolTip(f"Valor do canal ({min_val} a {max_val}). Digite e pressione Enter para transmitir.")
            sp_val.setStyleSheet(f"""
                QSpinBox {{
                    background-color: #1e1e24;
                    color: #ffffff;
                    border: 1px solid {color_hex};
                    border-radius: 3px;
                    font-size: 10px;
                    font-weight: bold;
                }}
                QSpinBox:focus {{
                    border: 1px solid #38bdf8;
                    background-color: #27272a;
                }}
            """)

            btn_row.addWidget(btn_min)
            btn_row.addWidget(btn_dec)
            btn_row.addWidget(btn_inc)
            btn_row.addWidget(btn_max)
            btn_row.addStretch()
            btn_row.addWidget(lbl_step)
            btn_row.addWidget(sp_step)
            btn_row.addSpacing(6)
            btn_row.addWidget(lbl_val)
            btn_row.addWidget(sp_val)

            ch_layout.addLayout(btn_row)
            layout.addWidget(ch_frame)

            ui_dict = {
                "index": i,
                "name": ch_name,
                "byte": byte_idx,
                "min": min_val,
                "max": max_val,
                "color": color_hex,
                "val_lbl": val_lbl,
                "pbar": pbar,
                "slider": slider,
                "btn_dec": btn_dec,
                "btn_inc": btn_inc,
                "sp_step": sp_step,
                "sp_val": sp_val
            }
            self.channel_uis.append(ui_dict)

            idx = i
            slider.valueChanged.connect(lambda v, ch_i=idx: self._on_channel_value_changed(ch_i, v))
            btn_min.clicked.connect(lambda _, ch_i=idx: self._on_min_max_clicked(ch_i, self.channel_uis[ch_i]["min"]))
            btn_max.clicked.connect(lambda _, ch_i=idx: self._on_min_max_clicked(ch_i, self.channel_uis[ch_i]["max"]))
            btn_dec.clicked.connect(lambda _, ch_i=idx: self._step_channel(ch_i, -self.channel_uis[ch_i]["sp_step"].value()))
            btn_inc.clicked.connect(lambda _, ch_i=idx: self._step_channel(ch_i, +self.channel_uis[ch_i]["sp_step"].value()))
            sp_step.valueChanged.connect(lambda s, ch_i=idx: self._on_step_spin_changed(ch_i, s))
            sp_val.valueChanged.connect(lambda v, ch_i=idx: self._on_val_spin_changed(ch_i, v))
            sp_val.lineEdit().returnPressed.connect(lambda ch_i=idx: self._on_val_spin_enter(ch_i))

            self._update_channel_display(idx, def_val)

    def _update_tx_btn_style(self):
        if self.is_transmitting:
            self.btn_toggle_tx.setText(f"⏸ Tx {self.hz}Hz")
            self.btn_toggle_tx.setStyleSheet(
                "QPushButton { background-color: #10b981; color: white; border: 1px solid #059669;"
                "  border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: bold; }"
                "QPushButton:hover { background-color: #059669; }"
            )
        else:
            self.btn_toggle_tx.setText("▶ Tx OFF")
            self.btn_toggle_tx.setStyleSheet(
                "QPushButton { background-color: #2e3035; color: #a1a1aa; border: 1px solid #444;"
                "  border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: bold; }"
                "QPushButton:hover { background-color: #3b82f6; color: white; }"
            )

    def _toggle_tx(self):
        self.is_transmitting = not self.is_transmitting
        self._update_tx_btn_style()
        if self.is_transmitting:
            self.timer.start(max(1, int(1000 / self.hz)))
        else:
            self.timer.stop()

    def _on_step_spin_changed(self, ch_idx: int, new_step: int):
        ui = self.channel_uis[ch_idx]
        ui["btn_dec"].setText(f"-{new_step}")
        ui["btn_inc"].setText(f"+{new_step}")

    def _on_min_max_clicked(self, ch_idx: int, val: int):
        self._set_channel_value(ch_idx, val)
        self._send_frame_now()

    def _on_val_spin_changed(self, ch_idx: int, val: int):
        if self._is_updating:
            return
        self._set_channel_value(ch_idx, val)
        self._send_frame_now()

    def _on_val_spin_enter(self, ch_idx: int):
        ui = self.channel_uis[ch_idx]
        sp = ui["sp_val"]
        sp.interpretText()
        val = sp.value()
        self._set_channel_value(ch_idx, val)
        self._send_frame_now()

    def _step_channel(self, ch_idx: int, delta: int):
        ui = self.channel_uis[ch_idx]
        cur = ui["slider"].value()
        new_val = max(ui["min"], min(ui["max"], cur + delta))
        self._set_channel_value(ch_idx, new_val)
        self._send_frame_now()

    def _set_channel_value(self, ch_idx: int, val: int):
        ui = self.channel_uis[ch_idx]
        ui["slider"].setValue(val)

    def _on_channel_value_changed(self, ch_idx: int, val: int):
        if self._is_updating:
            return
        self._is_updating = True
        try:
            ui = self.channel_uis[ch_idx]
            byte_idx = ui["byte"]
            
            # Intertravamento / Exclusão Mútua: zerar os outros canais ao atuar em um
            if self.mutual_exclusion and val > ui["min"]:
                for other_idx, other_ui in enumerate(self.channel_uis):
                    if other_idx != ch_idx:
                        other_min = other_ui["min"]
                        if other_ui["slider"].value() != other_min:
                            other_ui["slider"].blockSignals(True)
                            other_ui["slider"].setValue(other_min)
                            other_ui["slider"].blockSignals(False)
                            self._update_channel_display(other_idx, other_min)
                            other_byte = other_ui["byte"]
                            if 0 <= other_byte < len(self.current_payload):
                                self.current_payload[other_byte] = other_min
            
            if 0 <= byte_idx < len(self.current_payload):
                self.current_payload[byte_idx] = val
                
            self._update_channel_display(ch_idx, val)
            self._send_frame_now()
        finally:
            self._is_updating = False

    def _update_channel_display(self, ch_idx: int, val: int):
        ui = self.channel_uis[ch_idx]
        ui["pbar"].setValue(val)
        if "sp_val" in ui:
            ui["sp_val"].blockSignals(True)
            ui["sp_val"].setValue(val)
            ui["sp_val"].blockSignals(False)
        span = max(1, ui["max"] - ui["min"])
        pct = ((val - ui["min"]) / span) * 100.0
        ui["val_lbl"].setText(f"{val} / {ui['max']} ({pct:.1f}%) [0x{val:02X}]")

    def _send_periodic_frame(self):
        self._send_frame_now()

    def _send_frame_now(self):
        worker = self.can_thread
        if not worker or worker.mode == "IDLE":
            return
        try:
            if self.target_can_id < 0:
                return
            worker.send_message(self.target_can_id, list(self.current_payload))
        except Exception:
            pass


class TerminalWidget(DashboardWidget):
    """
    Widget de Terminal CAN (Somente Leitura).
    Permite monitorar frames CAN em tempo real com filtro dinâmico de IDs,
    controle de buffer, limpeza, pausa e auto-scroll.
    """
    def __init__(self, parent, config):
        super().__init__(parent, config)
        self.target_filter_raw = str(self.config.get("filter_ids", ""))
        self.max_lines = int(self.config.get("max_lines", 200))
        self.show_timestamp = self.config.get("show_timestamp", True)
        self.show_ascii = self.config.get("show_ascii", True)
        self.show_freq = self.config.get("show_freq", True)
        
        self.is_paused = False
        self.auto_scroll = True
        self._allowed_ids = self._parse_filter_ids(self.target_filter_raw)
        
        self._build_ui()

    def _parse_filter_ids(self, text: str) -> set[int]:
        result = set()
        for token in text.replace(";", ",").split(","):
            token = token.strip()
            if not token:
                continue
            try:
                if token.lower().startswith("0x"):
                    result.add(int(token, 16))
                else:
                    try:
                        result.add(int(token, 16))
                    except ValueError:
                        result.add(int(token, 10))
            except Exception:
                pass
        return result

    def _build_ui(self):
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w = self.config.get("width")
        h = self.config.get("height")
        if w and h:
            self.setFixedSize(max(160, int(w)), max(100, int(h)))
        elif w:
            self.setFixedWidth(max(160, int(w)))
        else:
            self.setMinimumSize(440, 240)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            TerminalWidget {
                background-color: #1a1a1e;
                border: 1px solid #323238;
                border-radius: 8px;
            }
            TerminalWidget QLabel {
                color: #e4e4e7;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        title_lbl = QLabel(str(self.config.get("name", "Terminal CAN")))
        title_lbl.setStyleSheet("color: white; font-weight: bold; font-size: 12px;")
        toolbar.addWidget(title_lbl)

        # Campo de filtro rápido
        toolbar.addWidget(QLabel("Filtro ID:"))
        self.txt_filter_quick = QLineEdit(self.target_filter_raw)
        self.txt_filter_quick.setPlaceholderText("Todos ou 405, 180...")
        self.txt_filter_quick.setToolTip("Filtre IDs em tempo real (separados por vírgula)")
        self.txt_filter_quick.setFixedWidth(130)
        self.txt_filter_quick.setStyleSheet(
            "QLineEdit { background-color: #27272a; color: #38bdf8; border: 1px solid #3f3f46; border-radius: 3px; padding: 2px 4px; font-size: 11px; }"
        )
        self.txt_filter_quick.textChanged.connect(self._on_quick_filter_changed)
        toolbar.addWidget(self.txt_filter_quick)

        toolbar.addStretch()

        self.btn_clear = QPushButton("Limpar")
        self.btn_clear.setStyleSheet(
            "QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; padding: 2px 6px; }"
            "QPushButton:hover { background-color: #3f3f46; color: white; }"
        )
        self.btn_clear.clicked.connect(self._clear_terminal)
        toolbar.addWidget(self.btn_clear)

        self.btn_pause = QPushButton("⏸ Pausar")
        self.btn_pause.setStyleSheet(
            "QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; padding: 2px 6px; }"
            "QPushButton:hover { background-color: #3f3f46; color: white; }"
        )
        self.btn_pause.clicked.connect(self._toggle_pause)
        toolbar.addWidget(self.btn_pause)

        self.btn_autoscroll = QPushButton("⬇ Scroll ON")
        self.btn_autoscroll.setStyleSheet(
            "QPushButton { background-color: #1e3a5f; color: #93c5fd; border: 1px solid #1d4ed8; border-radius: 3px; font-size: 11px; padding: 2px 6px; font-weight: bold; }"
        )
        self.btn_autoscroll.clicked.connect(self._toggle_autoscroll)
        toolbar.addWidget(self.btn_autoscroll)

        layout.addLayout(toolbar)

        # Console de texto
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(self.max_lines)
        font = QFont("Consolas", 10)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.txt_log.setFont(font)
        self.txt_log.setStyleSheet("""
            QPlainTextEdit {
                background-color: #101014;
                color: #34d399;
                border: 1px solid #27272a;
                border-radius: 4px;
                padding: 4px;
            }
        """)
        layout.addWidget(self.txt_log, 1)

    def _on_quick_filter_changed(self, text: str):
        self.target_filter_raw = text
        self.config["filter_ids"] = text
        self._allowed_ids = self._parse_filter_ids(text)

    def _clear_terminal(self):
        self.txt_log.clear()

    def _toggle_pause(self):
        self.is_paused = not self.is_paused
        if self.is_paused:
            self.btn_pause.setText("▶ Retomar")
            self.btn_pause.setStyleSheet(
                "QPushButton { background-color: #7f1d1d; color: #fca5a5; border: 1px solid #ef4444; border-radius: 3px; font-size: 11px; padding: 2px 6px; font-weight: bold; }"
            )
        else:
            self.btn_pause.setText("⏸ Pausar")
            self.btn_pause.setStyleSheet(
                "QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; padding: 2px 6px; }"
                "QPushButton:hover { background-color: #3f3f46; color: white; }"
            )

    def _toggle_autoscroll(self):
        self.auto_scroll = not self.auto_scroll
        if self.auto_scroll:
            self.btn_autoscroll.setText("⬇ Scroll ON")
            self.btn_autoscroll.setStyleSheet(
                "QPushButton { background-color: #1e3a5f; color: #93c5fd; border: 1px solid #1d4ed8; border-radius: 3px; font-size: 11px; padding: 2px 6px; font-weight: bold; }"
            )
        else:
            self.btn_autoscroll.setText("⬇ Scroll OFF")
            self.btn_autoscroll.setStyleSheet(
                "QPushButton { background-color: #27272a; color: #71717a; border: 1px solid #3f3f46; border-radius: 3px; font-size: 11px; padding: 2px 6px; }"
            )

    def process_can_frame(self, can_id: int, freq: float, payload: list):
        if self.is_paused:
            return
        if self._allowed_ids and (can_id not in self._allowed_ids):
            return

        parts = []
        if self.show_timestamp:
            import time
            now = time.time()
            t_str = time.strftime("%H:%M:%S", time.localtime(now)) + f".{int((now % 1)*1000):03d}"
            parts.append(f"[{t_str}]")

        id_str = f"0x{can_id:08X}" if can_id > 0x7FF else f"0x{can_id:03X}"
        parts.append(f"ID: {id_str}")
        parts.append(f"DLC: {len(payload)}")

        data_hex = " ".join(f"{b:02X}" for b in payload)
        parts.append(f"DATA: {data_hex:<23}")

        if self.show_freq:
            parts.append(f"({freq:5.1f} Hz)")

        if self.show_ascii:
            ascii_str = "".join(chr(b) if 32 <= b <= 126 else "." for b in payload)
            parts.append(f"| {ascii_str} |")

        line = "  ".join(parts)
        self.txt_log.appendPlainText(line)

        if self.auto_scroll:
            self.txt_log.moveCursor(QTextCursor.MoveOperation.End)


class ShapeWidget(DashboardWidget):
    """Widget de forma geométrica livre (Linha, Retângulo / Quadrado, Círculo / Elipse, Quadrado Arredondado)."""

    def __init__(self, parent, config):
        super().__init__(parent, config)
        self.shape_type = str(config.get("shape_type", "rectangle"))
        self.orientation = str(config.get("orientation", "horizontal"))
        self.stroke_color = str(config.get("stroke_color", "#3b82f6"))
        self.stroke_width = int(config.get("stroke_width", 2))
        self.stroke_style = str(config.get("stroke_style", "solid"))
        self.fill_color = str(config.get("fill_color", "transparent"))
        self.corner_radius = int(config.get("corner_radius", 16 if self.shape_type == "rounded_rectangle" else 0))
        if self.shape_type == "rounded_rectangle" and self.corner_radius <= 0:
            self.corner_radius = 16

        w = int(config.get("width", 160))
        h = int(config.get("height", 160 if self.shape_type != "line" else 20))
        self.setFixedSize(max(4, w), max(4, h))

    def apply_resized_geometry(self, new_geom: QRect):
        min_dim = 4 if self.shape_type == "line" else 8
        w = max(min_dim, new_geom.width())
        h = max(min_dim, new_geom.height())
        self.setFixedSize(w, h)
        self.move(new_geom.topLeft())
        if isinstance(self.config, dict):
            self.config["width"] = w
            self.config["height"] = h
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Configura caneta de contorno/linha
        pen_color = QColor(self.stroke_color) if self.stroke_color else QColor("#3b82f6")
        pen = QPen(pen_color, max(1, self.stroke_width))
        if self.stroke_style == "dash":
            pen.setStyle(Qt.PenStyle.DashLine)
        elif self.stroke_style == "dot":
            pen.setStyle(Qt.PenStyle.DotLine)
        else:
            pen.setStyle(Qt.PenStyle.SolidLine)
        painter.setPen(pen)

        # Configura preenchimento (cor do centro ou sem cor)
        if self.fill_color and self.fill_color.lower() not in ("transparent", "none", ""):
            painter.setBrush(QBrush(QColor(self.fill_color)))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)

        w = self.width()
        h = self.height()
        half_pen = self.stroke_width / 2.0

        if self.shape_type == "line":
            if self.orientation == "horizontal":
                y = h / 2.0
                painter.drawLine(int(half_pen), int(y), int(w - half_pen), int(y))
            elif self.orientation == "vertical":
                x = w / 2.0
                painter.drawLine(int(x), int(half_pen), int(x), int(h - half_pen))
            elif self.orientation == "diagonal_up":
                painter.drawLine(int(half_pen), int(h - half_pen), int(w - half_pen), int(half_pen))
            else:  # diagonal_down
                painter.drawLine(int(half_pen), int(half_pen), int(w - half_pen), int(h - half_pen))

        elif self.shape_type == "circle":
            rect = QRect(
                int(half_pen), int(half_pen),
                max(2, int(w - self.stroke_width)), max(2, int(h - self.stroke_width))
            )
            painter.drawEllipse(rect)

        elif self.shape_type == "rounded_rectangle":
            rect = QRect(
                int(half_pen), int(half_pen),
                max(2, int(w - self.stroke_width)), max(2, int(h - self.stroke_width))
            )
            rad = self.corner_radius if self.corner_radius > 0 else 16
            max_rad = int(min(rect.width(), rect.height()) / 2.0)
            rad = min(rad, max_rad)
            painter.drawRoundedRect(rect, rad, rad)

        else:  # rectangle / quadrado
            rect = QRect(
                int(half_pen), int(half_pen),
                max(2, int(w - self.stroke_width)), max(2, int(h - self.stroke_width))
            )
            if self.corner_radius > 0:
                max_rad = int(min(rect.width(), rect.height()) / 2.0)
                rad = min(self.corner_radius, max_rad)
                painter.drawRoundedRect(rect, rad, rad)
            else:
                painter.drawRect(rect)

        super().paintEvent(event)
 
 
class CustomPythonDashboardWidget(DashboardWidget):
    """
    DashboardWidget especializado que incorpora e executa um CustomWidgetBase escrito em Python.
    Fornece barramento CAN (envio e recebimento), redimensionamento, persistência e isolamento de erros.
    """
    def __init__(self, parent, config, can_thread=None):
        super().__init__(parent, config)
        self._can_thread = can_thread
        self.script_path = resolve_custom_widget_path(self.config.get("script_path", ""))
        self.custom_widget: CustomWidgetBase | None = None
        self._error_msg: str | None = None

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        self.load_script()

    @property
    def can_thread(self):
        parent = self.parent()
        while parent is not None:
            if hasattr(parent, "can_thread") and parent.can_thread is not None:
                return parent.can_thread
            parent = parent.parent()
        return self._can_thread

    def send_can_from_child(self, can_id: int, payload: list[int] | bytes) -> bool:
        """Chamado pelo widget customizado via self.send_can()."""
        worker = self.can_thread
        if not worker or getattr(worker, "mode", "IDLE") == "IDLE":
            return False
        try:
            worker.send_message(int(can_id), list(payload))
            return True
        except Exception:
            return False

    def load_script(self):
        """Carrega ou recarrega o arquivo Python do widget."""
        if self.custom_widget is not None:
            try:
                self.custom_widget.on_close()
            except Exception:
                pass
            try:
                self._layout.removeWidget(self.custom_widget)
                self.custom_widget.deleteLater()
            except Exception:
                pass
            self.custom_widget = None

        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        self.script_path = resolve_custom_widget_path(self.script_path)
        if not self.script_path or not os.path.exists(self.script_path):
            self._error_msg = f"Arquivo do script não encontrado:\n{self.script_path}"
            self._build_error_ui()
            return

        widget_cls, err = load_custom_widget_class_from_file(self.script_path)
        if err or widget_cls is None:
            self._error_msg = err or "Erro ao carregar classe do widget."
            self._build_error_ui()
            return

        try:
            self.custom_widget = widget_cls(self)
            self.custom_widget.set_wrapper(self)
            self._layout.addWidget(self.custom_widget)
            self._error_msg = None

            # Dimensões salvas ou padrão da classe
            default_w, default_h = getattr(widget_cls, "DEFAULT_SIZE", (280, 200))
            w = int(self.config.get("width", default_w))
            h = int(self.config.get("height", default_h))
            self.config["width"] = w
            self.config["height"] = h
            self.setFixedSize(w, h)

            # Restaura configurações personalizadas
            custom_cfg = self.config.get("custom_config")
            if custom_cfg and isinstance(custom_cfg, dict):
                try:
                    self.custom_widget.set_custom_config(custom_cfg)
                except Exception:
                    pass

        except Exception:
            self._error_msg = f"Exceção ao instanciar widget:\n{traceback.format_exc()}"
            self._build_error_ui()

    def _build_error_ui(self):
        err_frame = QFrame(self)
        err_frame.setStyleSheet(
            "QFrame { background-color: #27272a; border: 2px solid #ef4444; border-radius: 6px; padding: 8px; }"
        )
        l = QVBoxLayout(err_frame)
        l.setSpacing(6)

        lbl_err = QLabel("⚠️ Erro no Widget Python", err_frame)
        lbl_err.setStyleSheet("color: #ef4444; font-weight: bold; font-size: 12px;")
        l.addWidget(lbl_err)

        lbl_desc = QLabel(self._error_msg or "Erro ao carregar script", err_frame)
        lbl_desc.setStyleSheet("color: #d4d4d8; font-size: 10px; font-family: monospace;")
        lbl_desc.setWordWrap(True)
        l.addWidget(lbl_desc)

        btn_retry = QPushButton("Tentar Novamente (Recarregar)", err_frame)
        btn_retry.setStyleSheet("background-color: #3b82f6; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold;")
        btn_retry.clicked.connect(self.load_script)
        l.addWidget(btn_retry)

        self._layout.addWidget(err_frame)
        self.resize(max(self.width(), 260), max(self.height(), 160))

    def process_can_frame(self, can_id: int, freq: float, payload: list):
        """Encaminha o frame CAN para o método on_can_frame do widget do usuário com proteção contra exceções."""
        if self.custom_widget is not None and hasattr(self.custom_widget, "on_can_frame"):
            try:
                self.custom_widget.on_can_frame(can_id, freq, payload)
            except Exception:
                pass

    def deleteLater(self):
        if self.custom_widget is not None and hasattr(self.custom_widget, "on_close"):
            try:
                self.custom_widget.on_close()
            except Exception:
                pass
        super().deleteLater()


class WidgetsTab(QWidget):
    """Aba de painéis visuais (Dashboard)."""

    def __init__(self, can_thread_ref, parent=None):
        super().__init__(parent)
        self._can_thread = can_thread_ref
        self.edit_mode = False
        self.widgets_list = []
        
        # Conecta o frame_received ao método global de broadcast
        if self._can_thread:
            self._can_thread.frame_received.connect(self._broadcast_can_frame)
        self._build_ui()
        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme(theme_manager.current_theme)

    @property
    def can_thread(self):
        return self._can_thread

    @can_thread.setter
    def can_thread(self, new_worker):
        self._can_thread = new_worker

    def _build_ui(self):
        main_layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        
        self.btn_edit = QPushButton("Layout Travado")
        self.btn_edit.setCheckable(True)
        self.btn_edit.toggled.connect(self.toggle_edit_mode)
        
        self.btn_grid = QPushButton("Grade Visível")
        self.btn_grid.setCheckable(True)
        self.btn_grid.toggled.connect(self.toggle_grid)
        self.btn_grid.hide()

        self.btn_snap = QPushButton("Snap Ativado")
        self.btn_snap.setCheckable(True)
        self.btn_snap.setChecked(True)
        self.btn_snap.toggled.connect(self.toggle_snap)
        self.btn_snap.hide()

        # Seletor com 3 opções de Snap (10px, 20px, 40px)
        self.cb_snap_size = QComboBox()
        self.cb_snap_size.addItem("Snap: 10 px (Fino)", 10)
        self.cb_snap_size.addItem("Snap: 20 px (Médio)", 20)
        self.cb_snap_size.addItem("Snap: 40 px (Largo)", 40)
        self.cb_snap_size.setCurrentIndex(1)  # 20 px default
        self.cb_snap_size.currentIndexChanged.connect(self._on_snap_size_changed)
        self.cb_snap_size.hide()

        self.btn_center_all = QPushButton("Centralizar Todos")
        self.btn_center_all.setToolTip("Centraliza todos os widgets horizontalmente na tela")
        self.btn_center_all.clicked.connect(self.center_all_widgets)
        self.btn_center_all.hide()

        self.btn_snap_all = QPushButton("Alinhar Todos à Grade")
        self.btn_snap_all.setToolTip("Alinha todos os widgets aos pontos da grade mais próximos")
        self.btn_snap_all.clicked.connect(self.snap_all_widgets)
        self.btn_snap_all.hide()
        
        toolbar.addWidget(self.btn_edit)
        toolbar.addWidget(self.btn_grid)
        toolbar.addWidget(self.btn_snap)
        toolbar.addWidget(self.cb_snap_size)
        toolbar.addWidget(self.btn_center_all)
        toolbar.addWidget(self.btn_snap_all)
        toolbar.addStretch()
        
        main_layout.addLayout(toolbar)

        # Canvas
        self.canvas = CanvasWidget()
        self.canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.canvas.customContextMenuRequested.connect(self.show_canvas_context_menu)
        self.canvas.overlay = SelectionOverlay(self.canvas)
        self.canvas.overlay.hide()
        
        main_layout.addWidget(self.canvas, 1)

    def _neutral_toolbar_btn_style(self) -> str:
        t = theme_manager.tokens
        return (
            f"QPushButton {{ background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; "
            f"border: 1px solid {t['border_strong']}; padding: 6px 12px; border-radius: 4px; }}"
            f"QPushButton:hover {{ background-color: {t['bg_btn_neutral_hover']}; color: {t['text_strong']}; }}"
        )

    def _apply_theme(self, mode: str):
        t = theme_manager.tokens
        neutral = self._neutral_toolbar_btn_style()
        if self.btn_edit.isChecked():
            self.btn_edit.setStyleSheet(f"background-color: {t['success']}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_edit.setStyleSheet(neutral)

        if self.btn_grid.isChecked():
            self.btn_grid.setStyleSheet(f"background-color: {t['accent']}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_grid.setStyleSheet(neutral)

        if self.btn_snap.isChecked():
            self.btn_snap.setStyleSheet(f"background-color: {t['accent']}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_snap.setStyleSheet(neutral)

        self.cb_snap_size.setStyleSheet(
            f"QComboBox {{ background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; "
            f"padding: 5px 10px; border-radius: 4px; font-weight: bold; border: 1px solid {t['border_strong']}; }}"
            f"QComboBox::drop-down {{ border: none; width: 18px; }}"
            f"QComboBox QAbstractItemView {{ background-color: {t['bg_surface']}; color: {t['text_primary']}; "
            f"selection-background-color: {t['accent']}; selection-color: white; }}"
        )
        self.btn_center_all.setStyleSheet(neutral)
        self.btn_snap_all.setStyleSheet(neutral)
        self.canvas.setStyleSheet(
            f"background-color: {t['canvas_bg']}; border: 1px solid {t['border_subtle']}; border-radius: 8px;"
        )
        self.canvas.update()
        for child in self.canvas.findChildren(DashboardWidget):
            if is_widget_alive(child):
                if isinstance(child, (IndicatorWidget, MultiIndicatorWidget)):
                    child.lbl_title.setStyleSheet(f"color: {t['text_secondary']}; font-size: 11px;")
                    if hasattr(child, "lbl_aux"):
                        child.lbl_aux.setStyleSheet(f"color: {t['text_secondary']}; font-size: 11px;")
                    child.update_visuals()
                child.update()

    def _on_snap_size_changed(self, index: int):
        size = self.cb_snap_size.currentData()
        if size:
            self.canvas.grid_size = size
            self.canvas.update()

    def show_canvas_context_menu(self, pos):
        if not self.edit_mode:
            return
            
        menu = QMenu(self)
        
        action_label = QAction("Inserir Texto", self)
        action_label.triggered.connect(lambda: self.add_label(pos))
        
        action_ind = QAction("Inserir Indicador", self)
        action_ind.triggered.connect(lambda: self.add_indicator(pos))

        action_multi = QAction("Inserir Ind. Multi-Estado", self)
        action_multi.triggered.connect(lambda: self.add_multi_indicator(pos))
        
        action_ctrl = QAction("Inserir Controlador", self)
        action_ctrl.triggered.connect(lambda: self.add_controller(pos))

        action_inc_ctrl = QAction("Inserir Controlador Incremental", self)
        action_inc_ctrl.triggered.connect(lambda: self.add_incremental_controller(pos))

        action_gauge = QAction("Inserir Gauge", self)
        action_gauge.triggered.connect(lambda: self.add_gauge(pos))

        action_terminal = QAction("Inserir Terminal CAN", self)
        action_terminal.triggered.connect(lambda: self.add_terminal(pos))

        # Submenu de Formas Livres
        menu_shapes = menu.addMenu("Inserir Forma Livre")
        action_shape_line = QAction("Linha", self)
        action_shape_line.triggered.connect(lambda: self.add_shape(pos, "line"))

        action_shape_rect = QAction("Retângulo / Quadrado", self)
        action_shape_rect.triggered.connect(lambda: self.add_shape(pos, "rectangle"))

        action_shape_rounded = QAction("Quadrado / Retângulo Arredondado", self)
        action_shape_rounded.triggered.connect(lambda: self.add_shape(pos, "rounded_rectangle"))

        action_shape_circ = QAction("Círculo / Elipse", self)
        action_shape_circ.triggered.connect(lambda: self.add_shape(pos, "circle"))

        menu_shapes.addAction(action_shape_line)
        menu_shapes.addAction(action_shape_rect)
        menu_shapes.addAction(action_shape_rounded)
        menu_shapes.addAction(action_shape_circ)

        # Submenu de Widgets Customizados em Python
        menu_python = menu.addMenu("🐍 Inserir Widget Python (.py)")

        grouped_sections = list_available_custom_widgets_grouped()

        # 1. Widgets da pasta Padrão (custom_widgets/ raiz)
        default_sec = grouped_sections.get("custom_widgets", {})
        default_widgets = default_sec.get("widgets", [])
        for w_info in default_widgets:
            if w_info.get("class"):
                act = QAction(f"{w_info['name']} ({w_info['file_name']})", self)
                fpath = w_info["file_path"]
                act.triggered.connect(lambda checked, p=pos, f=fpath: self.add_custom_python_widget(p, f))
                menu_python.addAction(act)
            else:
                act = QAction(f"{w_info['name']} (⚠️ Erro no script)", self)
                act.setEnabled(False)
                menu_python.addAction(act)

        # 2. Submenus para cada pasta / subseção adicional (subpastas e pastas vinculadas)
        for sec_id, sec_data in grouped_sections.items():
            if sec_id == "custom_widgets":
                continue
            sec_name = sec_data["name"]
            sec_path = sec_data["path"]
            is_user = sec_data.get("is_user", False)
            widgets = sec_data.get("widgets", [])

            submenu_label = f"📁 {sec_name}"
            sub_menu = menu_python.addMenu(submenu_label)

            if not widgets:
                empty_act = QAction("(Nenhum widget .py nesta pasta)", self)
                empty_act.setEnabled(False)
                sub_menu.addAction(empty_act)
            else:
                for w_info in widgets:
                    if w_info.get("class"):
                        act = QAction(f"{w_info['name']} ({w_info['file_name']})", self)
                        fpath = w_info["file_path"]
                        act.triggered.connect(lambda checked, p=pos, f=fpath: self.add_custom_python_widget(p, f))
                        sub_menu.addAction(act)
                    else:
                        act = QAction(f"{w_info['name']} (⚠️ Erro no script)", self)
                        act.setEnabled(False)
                        sub_menu.addAction(act)

            sub_menu.addSeparator()
            act_open_sec = QAction(f"Abrir Pasta '{sec_name}'...", self)
            act_open_sec.triggered.connect(lambda checked, d=sec_path: open_path_in_system(d))
            sub_menu.addAction(act_open_sec)

            if is_user:
                act_rm_sec = QAction("Desvincular esta Pasta do Menu...", self)
                act_rm_sec.triggered.connect(lambda checked, d=sec_path: self._remove_custom_widget_folder(d))
                sub_menu.addAction(act_rm_sec)

        menu_python.addSeparator()

        # Ações de carregamento e gerenciamento de pastas
        action_load_folder = QAction("➕ Carregar / Vincular Pasta de Widgets...", self)
        action_load_folder.triggered.connect(self._add_custom_widget_folder)
        menu_python.addAction(action_load_folder)

        action_load_external = QAction("📂 Carregar Arquivo .py Externo...", self)
        action_load_external.triggered.connect(lambda: self.add_custom_python_widget(pos, None))
        menu_python.addAction(action_load_external)

        action_open_folder = QAction("📁 Abrir Pasta 'custom_widgets'...", self)
        action_open_folder.triggered.connect(self._open_custom_widgets_folder)
        menu_python.addAction(action_open_folder)
        
        menu.addAction(action_label)
        menu.addAction(action_ind)
        menu.addAction(action_multi)
        menu.addAction(action_ctrl)
        menu.addAction(action_inc_ctrl)
        menu.addAction(action_gauge)
        menu.addAction(action_terminal)
        menu.addMenu(menu_shapes)
        menu.addMenu(menu_python)
        
        menu.exec(self.canvas.mapToGlobal(pos))

    def _broadcast_can_frame(self, can_id: int, freq: float, payload: list):
        for w in self.canvas.findChildren(DashboardWidget):
            if is_widget_alive(w) and hasattr(w, "process_can_frame"):
                try:
                    w.process_can_frame(can_id, freq, payload)
                except Exception:
                    pass

    def toggle_edit_mode(self, checked):
        self.edit_mode = checked
        t = theme_manager.tokens
        if checked:
            self.btn_edit.setText("Layout Destravado (Edição)")
            self.btn_edit.setStyleSheet(f"background-color: {t['success']}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
            self.btn_grid.show()
            self.btn_snap.show()
            self.cb_snap_size.show()
            self.btn_center_all.show()
            self.btn_snap_all.show()
            if getattr(self.canvas, "overlay", None):
                self.canvas.overlay.setGeometry(self.canvas.rect())
                self.canvas.overlay.show()
                self.canvas.overlay.raise_()
                self.canvas.overlay.update()
        else:
            self.btn_edit.setText("Layout Travado")
            self.btn_edit.setStyleSheet(self._neutral_toolbar_btn_style())
            self.btn_grid.hide()
            self.btn_grid.setChecked(False)
            self.btn_snap.hide()
            self.cb_snap_size.hide()
            self.btn_center_all.hide()
            self.btn_snap_all.hide()
            self.canvas.clear_selection()
            if getattr(self.canvas, "overlay", None):
                self.canvas.overlay.hide()
            
        for child in self.canvas.findChildren(DashboardWidget):
            if is_widget_alive(child):
                child.set_edit_mode(checked)

    def toggle_grid(self, checked):
        self.canvas.show_grid = checked
        if checked:
            self.btn_grid.setText("Grade Visível")
            self.btn_grid.setStyleSheet(f"background-color: {theme_manager.color('accent')}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_grid.setText("Grade Oculta")
            self.btn_grid.setStyleSheet(self._neutral_toolbar_btn_style())
        self.canvas.update()

    def toggle_snap(self, checked):
        self.canvas.snap_to_grid = checked
        if checked:
            self.btn_snap.setText("Snap Ativado")
            self.btn_snap.setStyleSheet(f"background-color: {theme_manager.color('accent')}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        else:
            self.btn_snap.setText("Snap Desativado")
            self.btn_snap.setStyleSheet(self._neutral_toolbar_btn_style())

    def center_all_widgets(self):
        """Centraliza todos os widgets horizontalmente no canvas."""
        for w in self.canvas.findChildren(DashboardWidget):
            if is_widget_alive(w) and hasattr(w, "center_horizontally"):
                w.center_horizontally()

    def snap_all_widgets(self):
        """Alinha todos os widgets para a grade."""
        for w in self.canvas.findChildren(DashboardWidget):
            if is_widget_alive(w) and hasattr(w, "snap_to_grid"):
                w.snap_to_grid(getattr(self.canvas, "grid_size", 20))

    def add_label(self, pos):
        dlg = LabelDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = LabelWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_indicator(self, pos):
        dlg = IndicatorDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = IndicatorWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_multi_indicator(self, pos):
        dlg = MultiIndicatorDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = MultiIndicatorWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_controller(self, pos):
        dlg = ControllerDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = ControllerWidget(self.canvas, cfg, self.can_thread)
            self._place_widget(w, pos)

    def add_incremental_controller(self, pos):
        dlg = IncrementalControllerDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = IncrementalControllerWidget(self.canvas, cfg, self.can_thread)
            self._place_widget(w, pos)

    def add_gauge(self, pos):
        dlg = GaugeDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = GaugeWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_terminal(self, pos):
        dlg = TerminalDialog(self, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = TerminalWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_shape(self, pos, default_shape="rectangle"):
        dlg = ShapeDialog(self, default_shape=default_shape, grid_size=self.canvas.grid_size)
        if dlg.exec():
            cfg = dlg.get_config()
            w = ShapeWidget(self.canvas, cfg)
            self._place_widget(w, pos)

    def add_custom_python_widget(self, pos, script_path=None):
        """Instancia um widget customizado desenvolvido em Python."""
        if not script_path:
            start_dir = get_custom_widgets_directory()
            fn, _ = QFileDialog.getOpenFileName(
                self, "Selecionar Widget Python", start_dir, "Arquivos Python (*.py)"
            )
            if not fn:
                return
            script_path = fn

        cfg = {
            "type": "custom_python",
            "script_path": script_path,
            "snap_size": True
        }
        w = CustomPythonDashboardWidget(self.canvas, cfg, self.can_thread)
        self._place_widget(w, pos)

    def _open_custom_widgets_folder(self):
        """Abre a pasta custom_widgets no gerenciador de arquivos do sistema."""
        folder = get_custom_widgets_directory()
        if os.path.exists(folder):
            open_path_in_system(folder)

    def _add_custom_widget_folder(self):
        """Abre seletor de diretório para vincular uma nova pasta de widgets ao CANweaver."""
        start_dir = get_custom_widgets_directory()
        chosen_dir = QFileDialog.getExistingDirectory(self, "Selecionar Pasta de Widgets Python (.py)", start_dir)
        if chosen_dir:
            if add_custom_widget_directory(chosen_dir):
                bname = os.path.basename(chosen_dir)
                QMessageBox.information(
                    self,
                    "Pasta Vinculada com Sucesso",
                    f"A pasta foi vinculada com sucesso!\n\n"
                    f"📁 {bname}\n({chosen_dir})\n\n"
                    f"Uma nova subseção com os widgets desta pasta já está disponível no menu 'Inserir Widget Python'."
                )
            else:
                QMessageBox.warning(self, "Aviso", f"Não foi possível vincular a pasta:\n{chosen_dir}")

    def _remove_custom_widget_folder(self, folder_path: str):
        """Remove uma pasta personalizada da lista vinculada pelo usuário."""
        bname = os.path.basename(folder_path)
        ret = QMessageBox.question(
            self,
            "Remover Pasta de Widgets",
            f"Deseja remover a pasta '{bname}' do menu do CANweaver?\n\n"
            f"Caminho: {folder_path}\n\n"
            f"(Nenhum arquivo ou script do seu computador será excluído).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ret == QMessageBox.StandardButton.Yes:
            remove_custom_widget_directory(folder_path)
            QMessageBox.information(self, "Pasta Removida", f"A pasta '{bname}' foi desvinculada do menu.")

    def _place_widget(self, w: DashboardWidget, pos, snap: bool = True):
        w.edit_callback = self._edit_widget
        w.duplicate_callback = self._duplicate_widget
        if w.config:
            if w.config.get("width") and w.config.get("height"):
                w.setFixedSize(int(w.config["width"]), int(w.config["height"]))
            elif w.config.get("width"):
                w.setFixedWidth(int(w.config["width"]))
        w.show()
        w.move(pos)
        w.set_edit_mode(self.edit_mode)
        if snap and w.config and w.config.get("snap_size") and self.canvas.snap_to_grid:
            w.snap_to_grid(self.canvas.grid_size)
        if getattr(self.canvas, "overlay", None) and self.edit_mode:
            self.canvas.overlay.raise_()
            self.canvas.select_widget(w, add=False)
            self.canvas.overlay.update()
        
    def clear_all(self):
        """Remove todos os widgets do canvas — usado pelo 'Novo Projeto'."""
        self.canvas.clear_selection()
        for w in list(self.canvas.findChildren(DashboardWidget)):
            if hasattr(self.canvas, "selected_widgets"):
                self.canvas.selected_widgets.discard(w)
            if is_widget_alive(w):
                try:
                    w.setParent(None)
                    w.deleteLater()
                except (RuntimeError, ReferenceError):
                    pass
        if self.edit_mode:
            self.btn_edit.setChecked(False)

    def _edit_widget(self, widget: DashboardWidget):
        """Abre o diálogo de edição para o widget selecionado."""
        from src.widget_dialogs import (
            LabelDialog, IndicatorDialog, ControllerDialog, GaugeDialog, MultiIndicatorDialog,
            IncrementalControllerDialog, TerminalDialog, ShapeDialog
        )
        wtype = widget.config.get("type", "")
        pos = widget.pos()
        saved_width = widget.config.get("width")
        saved_height = widget.config.get("height")

        if wtype == "label":
            dlg = LabelDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "indicator":
            dlg = IndicatorDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "multi_indicator":
            dlg = MultiIndicatorDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "controller":
            dlg = ControllerDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "incremental_controller":
            dlg = IncrementalControllerDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "gauge":
            dlg = GaugeDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "terminal":
            dlg = TerminalDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "shape":
            dlg = ShapeDialog(self, config=widget.config, grid_size=self.canvas.grid_size)
        elif wtype == "custom_python":
            dlg = CustomPythonDialog(
                self,
                config=widget.config,
                grid_size=self.canvas.grid_size,
                custom_widget=getattr(widget, "custom_widget", None)
            )
        else:
            return

        if dlg.exec():
            new_cfg = dlg.get_config()
            if wtype == "custom_python" and getattr(dlg, "reload_requested", False):
                widget.script_path = new_cfg.get("script_path", widget.script_path)
                widget.config.update(new_cfg)
                widget.load_script()
                return

            if saved_width and "width" not in new_cfg:
                new_cfg["width"] = saved_width
            if saved_height and "height" not in new_cfg:
                new_cfg["height"] = saved_height
            if hasattr(self.canvas, "selected_widgets"):
                self.canvas.selected_widgets.discard(widget)
            if is_widget_alive(widget):
                try:
                    widget.setParent(None)
                    widget.deleteLater()
                except (RuntimeError, ReferenceError):
                    pass
            if wtype == "label":
                new_w = LabelWidget(self.canvas, new_cfg)
            elif wtype == "indicator":
                new_w = IndicatorWidget(self.canvas, new_cfg)
            elif wtype == "multi_indicator":
                new_w = MultiIndicatorWidget(self.canvas, new_cfg)
            elif wtype == "controller":
                new_w = ControllerWidget(self.canvas, new_cfg, self.can_thread)
            elif wtype == "incremental_controller":
                new_w = IncrementalControllerWidget(self.canvas, new_cfg, self.can_thread)
            elif wtype == "gauge":
                new_w = GaugeWidget(self.canvas, new_cfg)
            elif wtype == "terminal":
                new_w = TerminalWidget(self.canvas, new_cfg)
            elif wtype == "shape":
                new_w = ShapeWidget(self.canvas, new_cfg)
            elif wtype == "custom_python":
                new_w = CustomPythonDashboardWidget(self.canvas, new_cfg, self.can_thread)
            else:
                return
            self._place_widget(new_w, pos)

    def _duplicate_widget(self, widget: DashboardWidget):
        """Cria uma cópia do widget com as mesmas configurações, deslocada 20 px."""
        import copy
        new_cfg = copy.deepcopy(widget.config)
        wtype = new_cfg.get("type", "")

        # Acrescenta ' (1)' no campo de texto/nome visível
        for key in ("text", "name"):
            if key in new_cfg:
                new_cfg[key] = new_cfg[key] + " (1)"
                break

        new_pos = QPoint(widget.pos().x() + 20, widget.pos().y() + 20)

        if wtype == "label":
            new_w = LabelWidget(self.canvas, new_cfg)
        elif wtype == "indicator":
            new_w = IndicatorWidget(self.canvas, new_cfg)
        elif wtype == "multi_indicator":
            new_w = MultiIndicatorWidget(self.canvas, new_cfg)
        elif wtype == "controller":
            new_w = ControllerWidget(self.canvas, new_cfg, self.can_thread)
        elif wtype == "incremental_controller":
            new_w = IncrementalControllerWidget(self.canvas, new_cfg, self.can_thread)
        elif wtype == "gauge":
            new_w = GaugeWidget(self.canvas, new_cfg)
        elif wtype == "terminal":
            new_w = TerminalWidget(self.canvas, new_cfg)
        elif wtype == "shape":
            new_w = ShapeWidget(self.canvas, new_cfg)
        elif wtype == "custom_python":
            new_w = CustomPythonDashboardWidget(self.canvas, new_cfg, self.can_thread)
        else:
            return

        self._place_widget(new_w, new_pos)

    def export_data(self):
        widgets_data = []
        children_widgets = [
            c for c in self.canvas.children()
            if isinstance(c, DashboardWidget) and is_widget_alive(c)
        ]
        for w in children_widgets:
            if hasattr(w, "config") and isinstance(w.config, dict):
                cfg = w.config.copy()
                cfg["pos_x"] = w.pos().x()
                cfg["pos_y"] = w.pos().y()
                cfg["width"] = w.width()
                cfg["height"] = w.height()
                if isinstance(w, CustomPythonDashboardWidget) and w.custom_widget:
                    try:
                        cfg["custom_config"] = w.custom_widget.get_custom_config()
                    except Exception:
                        pass
                widgets_data.append(cfg)
        return widgets_data

    def import_data(self, widgets_data: list):
        """Restaura widgets no canvas a partir de uma lista de dicts exportados."""
        self.canvas.clear_selection()
        for w in list(self.canvas.findChildren(DashboardWidget)):
            if hasattr(self.canvas, "selected_widgets"):
                self.canvas.selected_widgets.discard(w)
            if is_widget_alive(w):
                try:
                    w.setParent(None)
                    w.deleteLater()
                except (RuntimeError, ReferenceError):
                    pass
        for cfg in widgets_data:
            pos = QPoint(int(cfg.get("pos_x", 20)), int(cfg.get("pos_y", 20)))
            wtype = cfg.get("type", "")
            if wtype == "label":
                widget = LabelWidget(self.canvas, cfg)
            elif wtype == "indicator":
                widget = IndicatorWidget(self.canvas, cfg)
            elif wtype == "multi_indicator":
                widget = MultiIndicatorWidget(self.canvas, cfg)
            elif wtype == "controller":
                widget = ControllerWidget(self.canvas, cfg, self.can_thread)
            elif wtype == "incremental_controller":
                widget = IncrementalControllerWidget(self.canvas, cfg, self.can_thread)
            elif wtype == "gauge":
                widget = GaugeWidget(self.canvas, cfg)
            elif wtype == "terminal":
                widget = TerminalWidget(self.canvas, cfg)
            elif wtype == "shape":
                widget = ShapeWidget(self.canvas, cfg)
            elif wtype == "custom_python":
                widget = CustomPythonDashboardWidget(self.canvas, cfg, self.can_thread)
            else:
                continue
            self._place_widget(widget, pos, snap=False)

    def add_widget_from_config(self, cfg: dict):
        """Insere um novo widget no Canvas a partir de um dicionário de configuração (usado pelo CAN Copilot)."""
        wtype = cfg.get("type", "gauge")
        existing = self.canvas.findChildren(DashboardWidget)
        pos = QPoint(min(600, 40 + len(existing) * 20), min(400, 40 + len(existing) * 20))

        if wtype == "label":
            widget = LabelWidget(self.canvas, cfg)
        elif wtype == "indicator":
            widget = IndicatorWidget(self.canvas, cfg)
        elif wtype == "multi_indicator":
            widget = MultiIndicatorWidget(self.canvas, cfg)
        elif wtype == "controller":
            widget = ControllerWidget(self.canvas, cfg, self.can_thread)
        elif wtype == "incremental_controller":
            widget = IncrementalControllerWidget(self.canvas, cfg, self.can_thread)
        elif wtype == "gauge":
            widget = GaugeWidget(self.canvas, cfg)
        elif wtype == "terminal":
            widget = TerminalWidget(self.canvas, cfg)
        elif wtype == "shape":
            widget = ShapeWidget(self.canvas, cfg)
        elif wtype == "custom_python":
            widget = CustomPythonDashboardWidget(self.canvas, cfg, self.can_thread)
        else:
            return None

        has_pos = ("pos_x" in cfg and "pos_y" in cfg)
        self._place_widget(widget, pos, snap=not has_pos)
        return widget




