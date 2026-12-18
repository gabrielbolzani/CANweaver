"""
theme.py — Gerenciador central de temas (Claro / Escuro) do CANweaver.

Responsabilidades:
  - Detectar automaticamente o tema do sistema operacional no Windows e no Linux
    (Qt 6.5+ QStyleHints.colorScheme, Registro do Windows, GNOME/gsettings,
    KDE kdeglobals, GTK_THEME e fallback pela paleta nativa inicial).
  - Fornecer tokens semânticos de cores para os modos 'dark' e 'light'.
  - Gerar e aplicar globalmente QPalette + QSS completo na QApplication para que
    janelas, abas, diálogos, menus, tooltips e inputs mantenham alto contraste.
  - Permitir inversão/alternância manual instantânea em tempo de execução e
    notificar widgets customizados via sinal `theme_changed(str)`.
"""
from __future__ import annotations

import os
import re
import sys
import math
import subprocess
from typing import Optional

from PyQt6.QtCore import Qt, QObject, pyqtSignal, QPointF
from PyQt6.QtGui import QColor, QPalette, QPixmap, QPainter, QPen, QBrush, QIcon, QPainterPath
from PyQt6.QtWidgets import QApplication, QWidget


DARK_TOKENS: dict[str, str] = {
    "mode": "dark",
    "bg_app": "#121214",
    "bg_surface": "#1a1a1e",
    "bg_elevated": "#202024",
    "bg_panel": "#18181b",
    "bg_input": "#16161a",
    "bg_hover": "#29292e",
    "bg_subtle": "#27272a",
    "bg_subtle_hover": "#3f3f46",
    "bg_btn_neutral": "#2e3035",
    "bg_btn_neutral_hover": "#3f424a",
    "border": "#29292e",
    "border_strong": "#3f3f46",
    "border_subtle": "#323238",
    "text_primary": "#e4e4e7",
    "text_strong": "#ffffff",
    "text_secondary": "#a1a1aa",
    "text_muted": "#71717a",
    "text_disabled": "#52525b",
    "accent": "#3b82f6",
    "accent_hover": "#2563eb",
    "accent_text": "#38bdf8",
    "accent_soft": "#93c5fd",
    "accent_bg": "#1e3a8a",
    "accent_bg_soft": "#142230",
    "accent_bg_text": "#bae6fd",
    "primary_btn": "#4e44dd",
    "primary_btn_hover": "#6259ef",
    "primary_btn_pressed": "#3b33b3",
    "success": "#10b981",
    "success_hover": "#059669",
    "success_bg": "#064e3b",
    "success_bg_soft": "#062c22",
    "success_text": "#6ee7b7",
    "warning": "#f59e0b",
    "warning_bg": "#2e2006",
    "warning_bg_alt": "#272212",
    "warning_text": "#fcd34d",
    "warning_text_alt": "#fde68a",
    "danger": "#e83f5b",
    "danger_btn": "#dc2626",
    "danger_btn_hover": "#ef4444",
    "danger_bg": "#451a1a",
    "danger_bg_soft": "#201416",
    "danger_border": "#7f1d1d",
    "danger_text": "#f87171",
    "danger_text_soft": "#fecaca",
    "selection_bg": "#04d361",
    "selection_text": "#0d0d0f",
    "highlight_change_bg": "#1e3a8a",
    "highlight_change_text": "#ffffff",
    "fade_mid_bg": "#1f2937",
    "fade_mid_text": "#a1a1aa",
    "fade_old_bg": "#1a1a1e",
    "fade_old_text": "#69697a",
    "annot_border": "#facc15",
    "annot_list_text": "#facc15",
    "bit_header": "#69697a",
    "bit_on_fill": "#000000",
    "bit_on_pen": "#000000",
    "bit_off_fill": "#ffffff",
    "bit_off_pen": "#323238",
    "bit_mid_on_fill": "#323238",
    "bit_mid_on_pen": "#404040",
    "bit_mid_off_fill": "#1f2937",
    "bit_mid_off_pen": "#29292e",
    "bit_old_on_fill": "#202024",
    "bit_old_on_pen": "#29292e",
    "bit_old_off_fill": "#1a1a1e",
    "bit_old_off_pen": "#202024",
    "bit_changed": "#04d361",
    "canvas_bg": "#1a1a1e",
    "grid_line": "#404040",
    "gauge_track_bg": "#27272a",
    "gauge_track_border": "#3f3f46",
    "gauge_arc_bg": "#3f3f46",
    "gauge_needle": "#ffffff",
    "gauge_hub": "#a1a1aa",
    "chat_bg": "#121214",
    "ai_bubble_bg": "#27272a",
    "ai_bubble_border": "#3f3f46",
    "ai_bubble_text": "#f4f4f5",
    "code_bg": "#1f1f23",
    "code_text": "#38bdf8",
    "pre_bg": "#18181b",
    "pre_text": "#f4f4f5",
    "terminal_bg": "#0c0c0e",
    "terminal_text": "#e4e4e7",
    "conn_off_bg": "#1e293b",
    "conn_off_text": "#94a3b8",
    "conn_off_border": "#475569",
    "theme_btn_icon": "#fbbf24",
    "error_row_text": "#f4f4f5",
}

LIGHT_TOKENS: dict[str, str] = {
    "mode": "light",
    "bg_app": "#f3f4f6",
    "bg_surface": "#ffffff",
    "bg_elevated": "#e5e7eb",
    "bg_panel": "#f8fafc",
    "bg_input": "#ffffff",
    "bg_hover": "#e2e8f0",
    "bg_subtle": "#e5e7eb",
    "bg_subtle_hover": "#d1d5db",
    "bg_btn_neutral": "#e2e8f0",
    "bg_btn_neutral_hover": "#cbd5e1",
    "border": "#d1d5db",
    "border_strong": "#9ca3af",
    "border_subtle": "#cbd5e1",
    "text_primary": "#18181b",
    "text_strong": "#09090b",
    "text_secondary": "#4b5563",
    "text_muted": "#6b7280",
    "text_disabled": "#9ca3af",
    "accent": "#2563eb",
    "accent_hover": "#1d4ed8",
    "accent_text": "#0284c7",
    "accent_soft": "#1d4ed8",
    "accent_bg": "#dbeafe",
    "accent_bg_soft": "#e0f2fe",
    "accent_bg_text": "#075985",
    "primary_btn": "#4f46e5",
    "primary_btn_hover": "#4338ca",
    "primary_btn_pressed": "#3730a3",
    "success": "#059669",
    "success_hover": "#047857",
    "success_bg": "#d1fae5",
    "success_bg_soft": "#ecfdf5",
    "success_text": "#065f46",
    "warning": "#d97706",
    "warning_bg": "#fef3c7",
    "warning_bg_alt": "#fffbeb",
    "warning_text": "#92400e",
    "warning_text_alt": "#92400e",
    "danger": "#dc2626",
    "danger_btn": "#dc2626",
    "danger_btn_hover": "#b91c1c",
    "danger_bg": "#fee2e2",
    "danger_bg_soft": "#fef2f2",
    "danger_border": "#fca5a5",
    "danger_text": "#b91c1c",
    "danger_text_soft": "#991b1b",
    "selection_bg": "#059669",
    "selection_text": "#ffffff",
    "highlight_change_bg": "#bfdbfe",
    "highlight_change_text": "#1e3a8a",
    "fade_mid_bg": "#e2e8f0",
    "fade_mid_text": "#475569",
    "fade_old_bg": "#f8fafc",
    "fade_old_text": "#94a3b8",
    "annot_border": "#d97706",
    "annot_list_text": "#b45309",
    "bit_header": "#64748b",
    "bit_on_fill": "#18181b",
    "bit_on_pen": "#18181b",
    "bit_off_fill": "#ffffff",
    "bit_off_pen": "#94a3b8",
    "bit_mid_on_fill": "#64748b",
    "bit_mid_on_pen": "#475569",
    "bit_mid_off_fill": "#e2e8f0",
    "bit_mid_off_pen": "#cbd5e1",
    "bit_old_on_fill": "#cbd5e1",
    "bit_old_on_pen": "#94a3b8",
    "bit_old_off_fill": "#f8fafc",
    "bit_old_off_pen": "#e2e8f0",
    "bit_changed": "#059669",
    "canvas_bg": "#f8fafc",
    "grid_line": "#cbd5e1",
    "gauge_track_bg": "#e2e8f0",
    "gauge_track_border": "#cbd5e1",
    "gauge_arc_bg": "#cbd5e1",
    "gauge_needle": "#18181b",
    "gauge_hub": "#64748b",
    "chat_bg": "#f1f5f9",
    "ai_bubble_bg": "#ffffff",
    "ai_bubble_border": "#cbd5e1",
    "ai_bubble_text": "#18181b",
    "code_bg": "#e2e8f0",
    "code_text": "#0369a1",
    "pre_bg": "#f1f5f9",
    "pre_text": "#1e293b",
    "terminal_bg": "#f8fafc",
    "terminal_text": "#18181b",
    "conn_off_bg": "#e2e8f0",
    "conn_off_text": "#334155",
    "conn_off_border": "#94a3b8",
    "theme_btn_icon": "#334155",
    "error_row_text": "#18181b",
}

ERROR_ROW_COLORS_DARK: dict[str, str] = {
    "Bus-Off": "#7f1d1d",
    "No ACK": "#7c2d12",
    "TX Timeout": "#78350f",
    "Lost Arbitration": "#1e3a5f",
    "Controller Error": "#4a1d96",
    "Protocol Violation": "#6b21a8",
    "Transceiver Error": "#14532d",
    "Bus Error": "#7f1d1d",
    "Bus Restarted": "#1e3a8a",
    "_default": "#3f3f46",
}

ERROR_ROW_COLORS_LIGHT: dict[str, str] = {
    "Bus-Off": "#fecaca",
    "No ACK": "#fed7aa",
    "TX Timeout": "#fde68a",
    "Lost Arbitration": "#bfdbfe",
    "Controller Error": "#ddd6fe",
    "Protocol Violation": "#e9d5ff",
    "Transceiver Error": "#bbf7d0",
    "Bus Error": "#fecaca",
    "Bus Restarted": "#dbeafe",
    "_default": "#e4e4e7",
}


# Guarda o brilho da paleta nativa original antes de aplicarmos qualquer tema
_INITIAL_PALETTE_THEME: Optional[str] = None


def capture_initial_system_palette(app: Optional[QApplication] = None) -> Optional[str]:
    """Captura se a paleta nativa original do sistema operacional é clara ou escura."""
    global _INITIAL_PALETTE_THEME
    if _INITIAL_PALETTE_THEME is not None:
        return _INITIAL_PALETTE_THEME
    app_inst = app or QApplication.instance()
    if app_inst is None:
        return None
    try:
        win_color = app_inst.palette().color(QPalette.ColorRole.Window)
        _INITIAL_PALETTE_THEME = "dark" if win_color.lightness() < 128 else "light"
    except Exception:
        _INITIAL_PALETTE_THEME = None
    return _INITIAL_PALETTE_THEME


def _detect_windows_theme() -> Optional[str]:
    """Lê AppsUseLightTheme no Registro do Windows (0 = escuro, 1 = claro)."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(val) != 0 else "dark"
    except Exception:
        return None


def _detect_linux_theme() -> Optional[str]:
    """Detecta tema claro/escuro no Linux (GTK_THEME, GNOME gsettings, KDE kdeglobals)."""
    if sys.platform == "win32" or sys.platform == "darwin":
        return None

    # 1. Variável de ambiente GTK_THEME
    gtk_env = os.environ.get("GTK_THEME", "").strip().lower()
    if gtk_env:
        if "dark" in gtk_env:
            return "dark"
        if "light" in gtk_env:
            return "light"

    # 2. GNOME / Cinnamon / Budgie / XDG portal via gsettings
    try:
        res = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True, text=True, timeout=0.6
        )
        if res.returncode == 0:
            out = res.stdout.strip().lower()
            if "prefer-dark" in out or "'dark'" in out:
                return "dark"
            if "prefer-light" in out or "'default'" in out or "'light'" in out:
                # Se 'default', ainda conferimos gtk-theme antes de assumir light
                if "prefer-light" in out or "'light'" in out:
                    return "light"
    except Exception:
        pass

    try:
        res = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
            capture_output=True, text=True, timeout=0.6
        )
        if res.returncode == 0:
            out = res.stdout.strip().lower()
            if "dark" in out:
                return "dark"
            if out and out != "''":
                return "light"
    except Exception:
        pass

    # 3. KDE Plasma (~/.config/kdeglobals)
    kde_path = os.path.expanduser("~/.config/kdeglobals")
    if os.path.isfile(kde_path):
        try:
            with open(kde_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            # Verifica [Colors:Window] -> BackgroundNormal=R,G,B
            in_win_section = False
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith("["):
                    in_win_section = (stripped == "[Colors:Window]")
                elif in_win_section and stripped.startswith("BackgroundNormal="):
                    rgb_str = stripped.split("=", 1)[1].strip()
                    parts = [int(p.strip()) for p in rgb_str.split(",")[:3]]
                    if len(parts) == 3:
                        lum = 0.299 * parts[0] + 0.587 * parts[1] + 0.114 * parts[2]
                        return "dark" if lum < 128 else "light"
            # Fallback pelo nome do ColorScheme no KDE
            m = re.search(r"^\s*ColorScheme\s*=\s*(.+)$", content, re.MULTILINE)
            if m:
                scheme_name = m.group(1).strip().lower()
                if "dark" in scheme_name or "noir" in scheme_name:
                    return "dark"
                if "light" in scheme_name or "breeze" in scheme_name:
                    return "light"
        except Exception:
            pass

    return None


def detect_system_theme(app: Optional[QApplication] = None) -> str:
    """
    Detecta o tema ativo do computador ('dark' ou 'light') no Windows, Linux e macOS.
    Prioriza Qt 6.5+ QStyleHints.colorScheme() quando conhecido, com fallbacks nativos.
    """
    app_inst = app or QApplication.instance()
    capture_initial_system_palette(app_inst)

    # 1. Qt 6.5+ styleHints().colorScheme()
    if app_inst is not None:
        try:
            sh = app_inst.styleHints()
            if hasattr(sh, "colorScheme"):
                scheme = sh.colorScheme()
                if hasattr(Qt, "ColorScheme"):
                    if scheme == Qt.ColorScheme.Dark:
                        return "dark"
                    if scheme == Qt.ColorScheme.Light:
                        return "light"
        except Exception:
            pass

    # 2. Detecção nativa por SO
    if sys.platform == "win32":
        win_theme = _detect_windows_theme()
        if win_theme in ("dark", "light"):
            return win_theme
    elif sys.platform.startswith("linux"):
        linux_theme = _detect_linux_theme()
        if linux_theme in ("dark", "light"):
            return linux_theme

    # 3. Fallback pela paleta nativa capturada na inicialização
    if _INITIAL_PALETTE_THEME in ("dark", "light"):
        return _INITIAL_PALETTE_THEME

    return "dark"


def get_tokens(mode: str) -> dict[str, str]:
    """Retorna o dicionário de tokens semânticos para o modo solicitado."""
    return LIGHT_TOKENS if mode == "light" else DARK_TOKENS


def get_error_row_color(error_type: str, mode: Optional[str] = None) -> QColor:
    """Retorna a cor de fundo adequada para uma linha da aba Erros CAN."""
    m = mode or theme_manager.current_theme
    table = ERROR_ROW_COLORS_LIGHT if m == "light" else ERROR_ROW_COLORS_DARK
    return QColor(table.get(error_type, table["_default"]))


def build_palette(mode: str) -> QPalette:
    """Constrói uma QPalette completa coerente com o tema ('dark' ou 'light')."""
    t = get_tokens(mode)
    pal = QPalette()

    pal.setColor(QPalette.ColorRole.Window, QColor(t["bg_app"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(t["text_primary"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(t["bg_surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(t["bg_panel"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(t["bg_elevated"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(t["text_primary"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(t["text_primary"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(t["bg_subtle"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(t["text_primary"]))
    pal.setColor(QPalette.ColorRole.BrightText, QColor(t["text_strong"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(t["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(t["text_muted"]))

    # Estados desabilitados
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(t["text_disabled"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t["text_disabled"]))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t["text_disabled"]))

    return pal


def build_global_stylesheet(mode: str) -> str:
    """Gera o QSS global completo para toda a aplicação (Dark ou Light)."""
    t = get_tokens(mode)
    return f"""
/* CANweaver Global Theme ({mode.upper()}) */
QMainWindow, QDialog, QMessageBox, QInputDialog {{
    background-color: {t['bg_app']};
    color: {t['text_primary']};
}}

QWidget {{
    color: {t['text_primary']};
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, 'Noto Sans', sans-serif;
}}

/* MenuBar e Menus */
QMenuBar {{
    background-color: {t['bg_elevated']};
    color: {t['text_primary']};
    border-bottom: 1px solid {t['border']};
    padding: 0px 4px;
}}

QMenuBar::item {{
    background: transparent;
    color: {t['text_primary']};
    padding: 5px 14px;
    border-radius: 4px;
}}

QMenuBar::item:selected {{
    background-color: {t['bg_hover']};
    color: {t['text_strong']};
}}

QMenu {{
    background-color: {t['bg_surface']};
    color: {t['text_primary']};
    border: 1px solid {t['border_strong']};
    min-width: 200px;
    padding: 4px 0px;
}}

QMenu::item {{
    padding: 6px 20px;
    color: {t['text_primary']};
}}

QMenu::item:selected {{
    background-color: {t['accent']};
    color: #ffffff;
}}

QMenu::item:disabled {{
    color: {t['text_disabled']};
}}

QMenu::separator {{
    height: 1px;
    background: {t['border']};
    margin: 4px 8px;
}}

/* Tabs */
QTabWidget::pane {{
    background-color: {t['bg_app']};
    border-top: 1px solid {t['border']};
}}

QTabBar::tab {{
    background-color: {t['bg_elevated']};
    color: {t['text_secondary']};
    padding: 7px 16px;
    border: 1px solid {t['border']};
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
    font-weight: 500;
}}

QTabBar::tab:hover {{
    background-color: {t['bg_hover']};
    color: {t['text_strong']};
}}

QTabBar::tab:selected {{
    background-color: {t['bg_app']};
    color: {t['text_strong']};
    border-bottom: 2px solid {t['accent']};
    font-weight: bold;
}}

/* Tabelas */
QTableView, QTableWidget {{
    background-color: {t['bg_surface']};
    alternate-background-color: {t['bg_panel']};
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    gridline-color: {t['border']};
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 13px;
    border-radius: 6px;
    selection-background-color: {t['selection_bg']};
    selection-color: {t['selection_text']};
}}

QTableView::item, QTableWidget::item {{
    padding: 6px;
}}

QTableView::item:hover, QTableWidget::item:hover {{
    background-color: {t['bg_hover']};
    color: {t['text_strong']};
}}

QTableView::item:selected, QTableWidget::item:selected {{
    background-color: {t['selection_bg']};
    color: {t['selection_text']};
    font-weight: bold;
}}

QHeaderView::section {{
    background-color: {t['bg_elevated']};
    color: {t['text_secondary']};
    padding: 8px;
    border: none;
    border-right: 1px solid {t['border']};
    border-bottom: 2px solid {t['border']};
    font-weight: bold;
}}

QTableCornerButton::section {{
    background-color: {t['bg_elevated']};
    border: none;
    border-bottom: 2px solid {t['border']};
}}

/* Listas e Editores */
QListWidget, QTextEdit, QPlainTextEdit, QTextBrowser {{
    background-color: {t['bg_surface']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    padding: 6px;
    color: {t['text_primary']};
}}

QListWidget::item {{
    padding: 4px 6px;
    border-radius: 3px;
}}

QListWidget::item:hover {{
    background-color: {t['bg_hover']};
}}

QListWidget::item:selected {{
    background-color: {t['accent']};
    color: #ffffff;
}}

/* Inputs e Combos */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {t['bg_input']};
    color: {t['text_primary']};
    border: 1px solid {t['border_strong']};
    border-radius: 4px;
    padding: 4px 8px;
    selection-background-color: {t['accent']};
    selection-color: #ffffff;
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {t['accent']};
}}

QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    background-color: {t['bg_elevated']};
    color: {t['text_disabled']};
    border-color: {t['border']};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {t['bg_surface']};
    color: {t['text_primary']};
    border: 1px solid {t['border_strong']};
    selection-background-color: {t['accent']};
    selection-color: #ffffff;
    outline: 0;
}}

/* CheckBoxes e RadioButtons */
QCheckBox, QRadioButton {{
    color: {t['text_primary']};
    spacing: 6px;
}}

QCheckBox:disabled, QRadioButton:disabled {{
    color: {t['text_disabled']};
}}

/* GroupBox */
QGroupBox {{
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 8px;
    font-weight: bold;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {t['text_secondary']};
}}

/* Botões padrão */
QPushButton {{
    background-color: {t['primary_btn']};
    color: #ffffff;
    border: none;
    padding: 7px 14px;
    border-radius: 4px;
    font-weight: bold;
    font-size: 13px;
}}

QPushButton:hover {{
    background-color: {t['primary_btn_hover']};
}}

QPushButton:pressed {{
    background-color: {t['primary_btn_pressed']};
}}

QPushButton:disabled {{
    background-color: {t['bg_subtle']};
    color: {t['text_disabled']};
}}

QPushButton#btn_hide {{
    background-color: {t['bg_elevated']};
    border: 1px solid {t['border']};
    color: {t['text_secondary']};
}}

QPushButton#btn_hide:hover {{
    background-color: {t['bg_hover']};
    color: {t['text_strong']};
}}

QLabel {{
    color: {t['text_primary']};
    font-size: 13px;
    font-weight: 500;
}}

/* Dock Widget */
QDockWidget {{
    color: {t['text_primary']};
    font-weight: bold;
}}

QDockWidget::title {{
    background-color: {t['bg_elevated']};
    color: {t['text_primary']};
    padding: 6px;
    border: 1px solid {t['border']};
    border-bottom: 2px solid {t['accent_text']};
    text-align: left;
}}

/* StatusBar e ToolTip */
QStatusBar {{
    background-color: {t['bg_elevated']};
    color: {t['text_secondary']};
    border-top: 1px solid {t['border']};
}}

QToolTip {{
    background-color: {t['bg_surface']};
    color: {t['text_primary']};
    border: 1px solid {t['border_strong']};
    padding: 5px 8px;
    border-radius: 4px;
}}

/* Splitter */
QSplitter::handle {{
    background-color: {t['border']};
}}

QSplitter::handle:hover {{
    background-color: {t['accent']};
}}

/* ProgressBar */
QProgressBar {{
    background-color: {t['bg_subtle']};
    color: {t['text_primary']};
    border: 1px solid {t['border']};
    border-radius: 4px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {t['accent']};
    border-radius: 3px;
}}

/* ScrollBars */
QScrollBar:vertical {{
    background: {t['bg_panel']};
    width: 10px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background: {t['border_strong']};
    min-height: 24px;
    border-radius: 5px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t['text_muted']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: {t['bg_panel']};
    height: 10px;
    margin: 0px;
}}

QScrollBar::handle:horizontal {{
    background: {t['border_strong']};
    min-width: 24px;
    border-radius: 5px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {t['text_muted']};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
"""


def create_theme_icon(active_mode: str, size: int = 16) -> QIcon:
    """
    Desenha um ícone vetorial nítido para o botão de inversão de tema:
      - No modo 'dark'  -> ícone de Sol (indica alternar para tema claro)
      - No modo 'light' -> ícone de Lua crescente (indica alternar para tema escuro)
    Não depende de fontes de emoji do SO (funciona igualmente bem em Windows e Linux).
    """
    dpr = 2
    px_size = size * dpr
    pm = QPixmap(px_size, px_size)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx = size / 2.0
    cy = size / 2.0

    if active_mode == "dark":
        # Sol dourado (alternar para modo claro)
        color = QColor("#fbbf24")
        painter.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(QBrush(color))
        r_core = size * 0.22
        painter.drawEllipse(QPointF(cx, cy), r_core, r_core)

        r_in = size * 0.34
        r_out = size * 0.45
        for i in range(8):
            angle = i * (math.pi / 4.0)
            x1 = cx + math.cos(angle) * r_in
            y1 = cy + math.sin(angle) * r_in
            x2 = cx + math.cos(angle) * r_out
            y2 = cy + math.sin(angle) * r_out
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    else:
        # Lua crescente escura (alternar para modo escuro)
        color = QColor("#334155")
        outer = QPainterPath()
        r = size * 0.38
        outer.addEllipse(QPointF(cx, cy), r, r)

        cutout = QPainterPath()
        cutout.addEllipse(QPointF(cx + r * 0.45, cy - r * 0.25), r * 0.85, r * 0.85)

        crescent = outer.subtracted(cutout)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPath(crescent)

    painter.end()
    return QIcon(pm)


def apply_windows_titlebar_theme(window: QWidget, is_dark: bool) -> None:
    """Atualiza a barra de título nativa do Windows 10/11 (DWM) para acompanhar o tema."""
    if sys.platform != "win32" or window is None:
        return
    try:
        import ctypes
        hwnd = int(window.winId())
        value = ctypes.c_int(1 if is_dark else 0)
        dwmapi = ctypes.windll.dwmapi
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE (Win10 20H1+ / Win11), 19 = builds anteriores
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


class ThemeManager(QObject):
    """Gerenciador global singleton do tema ativo na aplicação."""

    theme_changed = pyqtSignal(str)  # emite "dark" ou "light"

    def __init__(self):
        super().__init__()
        self._current_theme: str = "dark"
        self._manual_override: bool = False
        self._connected_to_system: bool = False

    @property
    def current_theme(self) -> str:
        return self._current_theme

    @property
    def is_dark(self) -> bool:
        return self._current_theme == "dark"

    @property
    def is_light(self) -> bool:
        return self._current_theme == "light"

    @property
    def tokens(self) -> dict[str, str]:
        return get_tokens(self._current_theme)

    def color(self, key: str) -> str:
        return self.tokens[key]

    def initialize(self, app: Optional[QApplication] = None) -> str:
        """Detecta o tema do sistema operacional, aplica globalmente e escuta alterações do SO."""
        app_inst = app or QApplication.instance()
        capture_initial_system_palette(app_inst)

        # Usa estilo Fusion para garantir fidelidade total de QPalette e QSS no Windows e Linux
        if app_inst is not None:
            try:
                app_inst.setStyle("Fusion")
            except Exception:
                pass

        detected = detect_system_theme(app_inst)
        self._manual_override = False
        self.apply_theme(detected, app=app_inst, manual=False)

        # Escuta mudanças de tema do sistema em tempo real (Qt 6.5+)
        if app_inst is not None and not self._connected_to_system:
            try:
                sh = app_inst.styleHints()
                if hasattr(sh, "colorSchemeChanged"):
                    sh.colorSchemeChanged.connect(self._on_system_color_scheme_changed)
                    self._connected_to_system = True
            except Exception:
                pass

        return self._current_theme

    def _on_system_color_scheme_changed(self, scheme) -> None:
        if self._manual_override:
            return
        try:
            if hasattr(Qt, "ColorScheme"):
                if scheme == Qt.ColorScheme.Dark:
                    self.apply_theme("dark", manual=False)
                elif scheme == Qt.ColorScheme.Light:
                    self.apply_theme("light", manual=False)
        except Exception:
            pass

    def apply_theme(self, mode: str, app: Optional[QApplication] = None, manual: bool = False) -> str:
        """Aplica o tema ('dark' ou 'light') na QApplication e notifica todos os ouvintes."""
        normalized = "light" if str(mode).lower() == "light" else "dark"
        self._current_theme = normalized
        if manual:
            self._manual_override = True

        app_inst = app or QApplication.instance()
        if app_inst is not None:
            app_inst.setPalette(build_palette(normalized))
            app_inst.setStyleSheet(build_global_stylesheet(normalized))
            for top_win in app_inst.topLevelWidgets():
                apply_windows_titlebar_theme(top_win, is_dark=(normalized == "dark"))

        self.theme_changed.emit(normalized)
        return self._current_theme

    def toggle_theme(self, app: Optional[QApplication] = None) -> str:
        """Inverte o tema atual ('dark' <-> 'light')."""
        next_mode = "light" if self._current_theme == "dark" else "dark"
        return self.apply_theme(next_mode, app=app, manual=True)


# Instância global compartilhada por toda a aplicação
theme_manager = ThemeManager()
