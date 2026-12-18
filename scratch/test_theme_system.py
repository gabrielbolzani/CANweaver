"""
test_theme_system.py — Testes automatizados para o sistema de temas (Claro / Escuro),
detecção automática no Windows/Linux e botão compacto de inversão de tema.
"""
from __future__ import annotations

import os
import sys
import tempfile
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPalette, QColor
from PyQt6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from src import theme as theme_mod
from src.theme import (
    theme_manager,
    detect_system_theme,
    build_palette,
    build_global_stylesheet,
    create_theme_icon,
    DARK_TOKENS,
    LIGHT_TOKENS,
)
from main import MainWindow
from src.dialogs import ConnectionDialog, AboutDialog, BusDiscoveryDialog


def test_1_windows_and_linux_detection():
    print("[1] Testando detecção de tema do sistema (Qt colorScheme, Windows e Linux)...")

    # 1.1 Qt 6.5+ colorScheme = Light
    fake_sh_light = mock.MagicMock()
    fake_sh_light.colorScheme.return_value = Qt.ColorScheme.Light
    fake_app = mock.MagicMock()
    fake_app.styleHints.return_value = fake_sh_light
    assert detect_system_theme(fake_app) == "light"

    # 1.2 Qt 6.5+ colorScheme = Dark
    fake_sh_dark = mock.MagicMock()
    fake_sh_dark.colorScheme.return_value = Qt.ColorScheme.Dark
    fake_app.styleHints.return_value = fake_sh_dark
    assert detect_system_theme(fake_app) == "dark"

    # 1.3 Fallback Windows (colorScheme = Unknown)
    fake_sh_unk = mock.MagicMock()
    fake_sh_unk.colorScheme.return_value = Qt.ColorScheme.Unknown
    fake_app.styleHints.return_value = fake_sh_unk
    with mock.patch.object(sys, "platform", "win32"):
        with mock.patch.object(theme_mod, "_detect_windows_theme", return_value="light"):
            assert detect_system_theme(fake_app) == "light"
        with mock.patch.object(theme_mod, "_detect_windows_theme", return_value="dark"):
            assert detect_system_theme(fake_app) == "dark"

    # 1.4 Fallback Linux: GTK_THEME, gsettings, KDE kdeglobals
    with mock.patch.object(sys, "platform", "linux"):
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:dark"}, clear=False):
            assert theme_mod._detect_linux_theme() == "dark"
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:light"}, clear=False):
            assert theme_mod._detect_linux_theme() == "light"

        # Sem GTK_THEME, usando gsettings prefer-dark / prefer-light
        with mock.patch.dict(os.environ, {"GTK_THEME": ""}, clear=False):
            fake_res = mock.MagicMock(returncode=0, stdout="'prefer-dark'\n")
            with mock.patch.object(theme_mod.subprocess, "run", return_value=fake_res):
                assert theme_mod._detect_linux_theme() == "dark"

            fake_res_light = mock.MagicMock(returncode=0, stdout="'prefer-light'\n")
            with mock.patch.object(theme_mod.subprocess, "run", return_value=fake_res_light):
                assert theme_mod._detect_linux_theme() == "light"

            # KDE kdeglobals com fundo claro (239,240,241)
            with tempfile.TemporaryDirectory() as tmpdir:
                kde_dir = os.path.join(tmpdir, ".config")
                os.makedirs(kde_dir, exist_ok=True)
                kde_file = os.path.join(kde_dir, "kdeglobals")
                with open(kde_file, "w", encoding="utf-8") as f:
                    f.write("[Colors:Window]\nBackgroundNormal=239,240,241\n")
                with mock.patch.object(theme_mod.subprocess, "run", side_effect=FileNotFoundError):
                    with mock.patch.object(os.path, "expanduser", return_value=kde_file):
                        assert theme_mod._detect_linux_theme() == "light"

                # KDE kdeglobals com fundo escuro (35,38,41)
                with open(kde_file, "w", encoding="utf-8") as f:
                    f.write("[Colors:Window]\nBackgroundNormal=35,38,41\n")
                with mock.patch.object(theme_mod.subprocess, "run", side_effect=FileNotFoundError):
                    with mock.patch.object(os.path, "expanduser", return_value=kde_file):
                        assert theme_mod._detect_linux_theme() == "dark"

    print("    [OK] Detecção multiplataforma (Qt, Windows, GNOME/GTK, KDE) validada!")


def test_2_palette_contrast_and_qss():
    print("[2] Testando contraste de QPalette e QSS para Light e Dark...")

    for mode, expected_window_dark in (("dark", True), ("light", False)):
        pal = build_palette(mode)
        win_col = pal.color(QPalette.ColorRole.Window)
        txt_col = pal.color(QPalette.ColorRole.WindowText)
        base_col = pal.color(QPalette.ColorRole.Base)
        base_txt = pal.color(QPalette.ColorRole.Text)

        assert (win_col.lightness() < 128) == expected_window_dark
        assert abs(win_col.lightness() - txt_col.lightness()) >= 120, (
            f"Baixo contraste Window vs WindowText no modo {mode}"
        )
        assert abs(base_col.lightness() - base_txt.lightness()) >= 120, (
            f"Baixo contraste Base vs Text no modo {mode}"
        )

        qss = build_global_stylesheet(mode)
        assert "QTabBar::tab:selected" in qss
        assert "QTableView" in qss
        assert "QComboBox" in qss
        assert "QLineEdit" in qss
        assert "QDialog" in qss

        icon = create_theme_icon(mode, size=16)
        assert not icon.isNull()

    print("    [OK] Paletas e folhas de estilo possuem contraste adequado em ambos os temas!")


def test_3_main_window_button_and_live_toggle():
    print("[3] Testando botão compacto ao lado de Conectar e alternância dinâmica na MainWindow...")

    theme_manager.initialize(app)
    theme_manager.apply_theme("light", app=app, manual=False)
    assert theme_manager.current_theme == "light"

    with mock.patch.object(MainWindow, "_check_autosave", lambda self: None):
        win = MainWindow()
    try:
        # Verifica existência e tamanho compacto do botão
        assert hasattr(win, "btn_theme_toggle"), "btn_theme_toggle deve existir na MainWindow!"
        assert win.btn_theme_toggle.width() <= 32 and win.btn_theme_toggle.height() <= 30

        # Verifica posicionamento imediatamente ao lado do botão Conectar
        corner_layout = win.corner_widget.layout()
        idx_conn = corner_layout.indexOf(win.btn_conn_toggle)
        idx_theme = corner_layout.indexOf(win.btn_theme_toggle)
        assert idx_conn >= 0 and idx_theme >= 0
        assert abs(idx_theme - idx_conn) == 1, (
            f"Botão de tema deve ficar ao lado do botão Conectar (conn={idx_conn}, theme={idx_theme})"
        )

        # Popula dados nas abas para testar atualização dinâmica ao vivo
        win.analysis_tab.process_can_frame(0x120, 20.0, [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88])
        win.analysis_tab.process_can_frame(0x120, 20.0, [0xAA, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88])
        win.error_tab.add_error_frame(0x004, "Bus-Off", "Controller Bus-Off")
        app.processEvents()

        # No tema claro: célula alterada deve usar destaque claro (alto contraste)
        changed_item = win.analysis_tab.table_model.item(0, 2)
        assert changed_item.background().color().name().lower() == LIGHT_TOKENS["highlight_change_bg"].lower()
        assert changed_item.foreground().color().name().lower() == LIGHT_TOKENS["highlight_change_text"].lower()
        assert LIGHT_TOKENS["canvas_bg"] in win.widgets_tab.canvas.styleSheet()
        assert "escuro" in win.btn_theme_toggle.toolTip().lower()

        # Simula clique no botão para inverter o tema (Light -> Dark)
        win.btn_theme_toggle.click()
        app.processEvents()
        assert theme_manager.current_theme == "dark"
        assert "claro" in win.btn_theme_toggle.toolTip().lower()
        assert changed_item.background().color().name().lower() == DARK_TOKENS["highlight_change_bg"].lower()
        assert changed_item.foreground().color().name().lower() == DARK_TOKENS["highlight_change_text"].lower()
        assert DARK_TOKENS["canvas_bg"] in win.widgets_tab.canvas.styleSheet()
        assert win.error_tab.table.item(0, 0).foreground().color().name().lower() == DARK_TOKENS["error_row_text"].lower()

        # Inverte novamente (Dark -> Light)
        win.btn_theme_toggle.click()
        app.processEvents()
        assert theme_manager.current_theme == "light"
        assert changed_item.background().color().name().lower() == LIGHT_TOKENS["highlight_change_bg"].lower()
        assert win.error_tab.table.item(0, 0).foreground().color().name().lower() == LIGHT_TOKENS["error_row_text"].lower()

        # Verifica diálogos abrindo sem erros nos dois temas
        for mode in ("light", "dark"):
            theme_manager.apply_theme(mode, app=app, manual=True)
            dlg_conn = ConnectionDialog(win)
            dlg_about = AboutDialog(win)
            dlg_disc = BusDiscoveryDialog(win)
            dlg_conn.close()
            dlg_about.close()
            dlg_disc.close()
    finally:
        win.autosave_timer.stop()
        win.close()
        app.processEvents()

    print("    [OK] Botão de inversão e atualização em tempo real em todas as abas funcionando!")


def test_4_system_scheme_signal_respects_manual_override():
    print("[4] Testando acompanhamento de mudança do SO e respeito à inversão manual...")

    theme_manager._manual_override = False
    theme_manager.apply_theme("light", app=app, manual=False)
    theme_manager._on_system_color_scheme_changed(Qt.ColorScheme.Dark)
    assert theme_manager.current_theme == "dark"

    # Após inversão manual, mudança automática do SO não deve sobrescrever
    theme_manager.toggle_theme(app=app)
    assert theme_manager.current_theme == "light"
    theme_manager._on_system_color_scheme_changed(Qt.ColorScheme.Dark)
    assert theme_manager.current_theme == "light"

    print("    [OK] Acompanhamento automático e override manual comportam-se como esperado!")


if __name__ == "__main__":
    test_1_windows_and_linux_detection()
    test_2_palette_contrast_and_qss()
    test_3_main_window_button_and_live_toggle()
    test_4_system_scheme_signal_respects_manual_override()
    print("\n=== TODOS OS TESTES DO SISTEMA DE TEMAS PASSARAM! ===")
