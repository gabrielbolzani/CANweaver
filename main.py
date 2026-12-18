#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
main.py — Ponto de entrada do CANweaver

Responsabilidade: criar a janela principal, montar a toolbar global
(Conectar / Gravar) e as três abas. Toda a lógica pesada está nos módulos:

  src/worker.py        → CANWorker (thread de captura/envio)
  src/dialogs.py       → ConnectionDialog, CommentDialog
  src/annotations.py   → AnnotationManager (leitura/escrita .md)
  src/delegate.py      → CANItemDelegate (renderização de bits)
  src/analysis_tab.py  → AnalysisTab (aba sniffer)
  src/transmit_tab.py  → TransmitTab (aba de transmissão)
  src/widgets_tab.py   → WidgetsTab (aba de painéis - em dev)

Assets (ícone, stylesheet):
  assets/ico.ico
  assets/style.qss
"""
from __future__ import annotations

import sys
import os
import subprocess

def _check_dependencies():
    missing = []
    try:
        import PyQt6
    except ImportError:
        missing.append("PyQt6")
    try:
        import can
    except ImportError:
        missing.append("python-can")
    try:
        import serial
    except ImportError:
        missing.append("pyserial")

    if missing:
        print("=" * 60)
        print("          CANweaver - Pré-requisitos ausentes!          ")
        print("=" * 60)
        print("Os seguintes pacotes necessários não foram encontrados:")
        for pkg in missing:
            print(f"  - {pkg}")
        print("\nPara instalar todas as dependências:")
        print("  pip install -r requirements.txt")
        print("Ou utilize os launchers automáticos:")
        print("  Linux / macOS:  ./run.sh")
        print("  Windows:        run.bat")
        print("=" * 60)

        # Se for um terminal interativo, oferece instalação imediata
        if sys.stdin and hasattr(sys.stdin, "isatty") and sys.stdin.isatty():
            try:
                ans = input("\nDeseja que o CANweaver tente instalar as dependências agora? [S/n]: ").strip().lower()
                if ans in ("", "s", "sim", "y", "yes"):
                    print("Instalando dependências via pip...")
                    req_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt")
                    if os.path.exists(req_path):
                        cmd = [sys.executable, "-m", "pip", "install", "-r", req_path]
                    else:
                        cmd = [sys.executable, "-m", "pip", "install", "PyQt6>=6.4.0", "python-can>=4.2.0", "pyserial>=3.5"]
                    ret = subprocess.call(cmd)
                    if ret == 0:
                        print("Dependências instaladas com sucesso! Reiniciando aplicativo...")
                        os.execv(sys.executable, [sys.executable] + sys.argv)
                    else:
                        print("[ERRO] Falha ao instalar dependências.")
            except Exception:
                pass
        sys.exit(1)

_check_dependencies()

import re
import csv
import time
import ctypes

import can

from PyQt6.QtCore import Qt, QTimer, QDateTime, QPoint, QSize
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QPushButton, QLabel,
    QMessageBox, QInputDialog, QLineEdit, QWidget, QHBoxLayout, QSlider,
    QVBoxLayout, QTabWidget, QDockWidget, QComboBox, QMenu
)
from PyQt6.QtGui import QIcon, QAction

from src.worker import CANWorker
from src.dialogs import (
    ConnectionDialog, AboutDialog, BusDiscoveryDialog, SocketCANConfigDialog,
    bring_up_socketcan, take_down_socketcan,
    get_can_interface_status, get_available_can_interfaces
)
from src.annotations import AnnotationManager
from src.analysis_tab import AnalysisTab
from src.transmit_tab import TransmitTab
from src.widgets_tab import WidgetsTab
from src.error_tab import ErrorTab
from src.import_dialog import ImportDialog
from src.docs_tab import DocsTab
from src.ai_assistant.ai_panel import CANCopilotPanel
from src.version import __version__
from src.theme import theme_manager, create_theme_icon, apply_windows_titlebar_theme

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


_libusb_backend_initialized = False


def setup_libusb_backend():
    """
    Configura o backend nativo libusb para o pyusb no Windows via libusb_package.
    Garante que pyusb encontre a DLL do libusb-1.0 sem intervenção manual,
    eliminando o erro 'ValueError: No backend available'.
    """
    global _libusb_backend_initialized
    if _libusb_backend_initialized:
        return
    try:
        import libusb_package
        import usb.backend.libusb1
        import usb.core

        lib_path = libusb_package.get_library_path()
        if lib_path and os.path.exists(str(lib_path)):
            lib_dir = str(lib_path.parent)
            if lib_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = lib_dir + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(lib_dir)
                except Exception:
                    pass

        orig_get_backend = usb.backend.libusb1.get_backend
        def patched_get_backend(find_library=None):
            if find_library is None:
                find_library = libusb_package.find_library
            be = orig_get_backend(find_library=find_library)
            if be is None:
                be = libusb_package.get_libusb1_backend()
            return be
        usb.backend.libusb1.get_backend = patched_get_backend

        orig_find = usb.core.find
        def patched_find(*args, **kwargs):
            if kwargs.get("backend") is None:
                be = usb.backend.libusb1.get_backend()
                if be is not None:
                    kwargs["backend"] = be
            return orig_find(*args, **kwargs)
        usb.core.find = patched_find

        _libusb_backend_initialized = True
    except Exception:
        pass


setup_libusb_backend()


class ClickableSlider(QSlider):
    """QSlider aprimorado com suporte a salto direto com clique do mouse em qualquer ponto da barra."""
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            width = self.width()
            if width > 0:
                x = event.position().x() if hasattr(event, "position") else event.x()
                val = int(self.minimum() + (self.maximum() - self.minimum()) * (x / width))
                val = max(self.minimum(), min(self.maximum(), val))
                self.setValue(val)
                self.sliderMoved.emit(val)
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"CANweaver v{__version__} - AI Assisted CAN Reverse Engineering")
        icon_path = os.path.join(BASE_DIR, "assets", "ico.ico")
        self.setWindowIcon(QIcon(icon_path))
        self.resize(1280, 720)

        # Gravação
        self.is_recording = False
        self.record_file = None
        self.record_writer = None
        self.record_start_time = 0
        self.temp_record_filename = os.path.join(BASE_DIR, "temp_gravacao.csv")

        # Workspace de Documentos do Projeto (armazenado isoladamente em ~/.canweaver/project_docs)
        self.project_docs_dir = os.path.join(os.path.expanduser("~"), ".canweaver", "project_docs")
        os.makedirs(self.project_docs_dir, exist_ok=True)

        # Migração única se houver anotações legadas na pasta do repositório
        old_main_md = os.path.join(BASE_DIR, "CANweaver_Projeto.md")
        new_main_md = os.path.join(self.project_docs_dir, "CANweaver_Projeto.md")
        if not os.path.exists(new_main_md) and os.path.exists(old_main_md):
            try:
                import shutil
                shutil.copy2(old_main_md, new_main_md)
            except Exception:
                pass

        # Anotações
        self.annotation_manager = AnnotationManager(self.project_docs_dir)
        self.annotation_manager.load()

        # Thread CAN (começa ociosa)
        self.can_thread = CANWorker()
        self.can_thread.mode = "IDLE"

        # Abas
        self.analysis_tab = AnalysisTab(self.annotation_manager, self.can_thread)
        self.transmit_tab = TransmitTab(self.can_thread)
        self.widgets_tab = WidgetsTab(self.can_thread)
        self.error_tab = ErrorTab()
        self.docs_tab = DocsTab(self.project_docs_dir, self.annotation_manager, parent=self)

        # CAN Copilot (Assistente IA)
        self.copilot_panel = CANCopilotPanel(self.can_thread, self.annotation_manager, self)
        self.copilot_panel.create_widget_requested.connect(self._on_ai_create_widget)
        self.copilot_panel.apply_filter_requested.connect(self._on_ai_apply_filter)
        self.copilot_panel.update_doc_requested.connect(self._on_ai_update_doc)

        # Conectar sinal CAN → análise
        self.can_thread.frame_received.connect(self.analysis_tab.process_can_frame)
        self.can_thread.error_occurred.connect(self._handle_worker_error)
        self.can_thread.start()

        self._build_ui()
        self._load_stylesheet()
        theme_manager.theme_changed.connect(self._apply_theme)
        self._apply_theme(theme_manager.current_theme)

        # Timer de gravação
        self.record_timer = QTimer()
        self.record_timer.timeout.connect(self._update_record_time)

        # Caminho do projeto aberto (None = nenhum projeto)
        self.current_project_path = None

        # Autosave
        self.autosave_path = os.path.join(BASE_DIR, "autosave.cwp")
        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._do_autosave)
        self.autosave_timer.start(30000)  # 30 segundos
        
        QTimer.singleShot(0, self._check_autosave)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        from PyQt6.QtWidgets import QTabWidget
        from PyQt6.QtGui import QAction

        menubar = self.menuBar()

        # ── Menu Arquivo ───────────────────────────────────────────────────────
        menu_file = menubar.addMenu("Arquivo")

        action_new = QAction("Novo", self)
        action_new.setShortcut("Ctrl+N")
        action_new.triggered.connect(self._new_project)
        menu_file.addAction(action_new)

        menu_file.addSeparator()

        action_open = QAction("Abrir Projeto (.cwp)...", self)
        action_open.triggered.connect(self._open_project)
        menu_file.addAction(action_open)

        action_import = QAction("Importar Logs...", self)
        action_import.triggered.connect(self._import_logs)
        menu_file.addAction(action_import)

        menu_file.addSeparator()

        self.action_save = QAction("Salvar Projeto", self)
        self.action_save.setShortcut("Ctrl+S")
        self.action_save.setEnabled(False)
        self.action_save.triggered.connect(self._save_project)
        menu_file.addAction(self.action_save)

        action_save_as = QAction("Salvar Como...", self)
        action_save_as.setShortcut("Ctrl+Shift+S")
        action_save_as.triggered.connect(self._save_project_as)
        menu_file.addAction(action_save_as)

        # ── Menu Conexão ─────────────────────────────────────────────
        menu_conn = menubar.addMenu("Conexão")

        action_connect = QAction("Conectar ao Barramento...", self)
        action_connect.triggered.connect(self._open_connection_dialog)
        menu_conn.addAction(action_connect)

        action_disconnect = QAction("Desconectar Barramento", self)
        action_disconnect.triggered.connect(lambda: self._disconnect_can(take_down_iface=False))
        menu_conn.addAction(action_disconnect)

        action_autodetect = QAction("Descobrir Barramento (Auto-Baudrate)...", self)
        action_autodetect.triggered.connect(self._open_bus_discovery_dialog)
        menu_conn.addAction(action_autodetect)

        menu_conn.addSeparator()

        action_clear_stale = QAction("Limpar IDs Inativos...", self)
        action_clear_stale.setToolTip("Remove da tabela os IDs que não estão mais sendo transmitidos (sem frames há mais de 5 s)")
        action_clear_stale.triggered.connect(self._clear_stale_ids)
        menu_conn.addAction(action_clear_stale)

        # ── Menu CAN Copilot (IA) ────────────────────────────────────
        menu_ai = menubar.addMenu("CAN Copilot")

        self.copilot_dock = QDockWidget("CAN Copilot (Assistente IA)", self)
        self.copilot_dock.setObjectName("CANCopilotDock")
        self.copilot_dock.setWidget(self.copilot_panel)
        self.copilot_dock.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.copilot_dock)
        self.copilot_dock.hide()

        action_toggle_copilot = self.copilot_dock.toggleViewAction()
        action_toggle_copilot.setText("Exibir / Ocultar Painel do Copilot")
        action_toggle_copilot.setShortcut("Ctrl+I")
        menu_ai.addAction(action_toggle_copilot)

        menu_ai.addSeparator()

        action_ai_config = QAction("Configurar Chave de API & Modelo...", self)
        action_ai_config.triggered.connect(self._open_ai_config_dialog)
        menu_ai.addAction(action_ai_config)

        action_clear_ai = QAction("Limpar Contexto da Conversa", self)
        action_clear_ai.triggered.connect(self.copilot_panel.clear_context)
        menu_ai.addAction(action_clear_ai)


        # ── Corner widget: Gravar | Status | Tomada CAN | Tema | Sobre ─────────
        self.corner_widget = QWidget()
        corner_layout = QHBoxLayout(self.corner_widget)
        corner_layout.setContentsMargins(0, 0, 8, 0)
        corner_layout.setSpacing(6)

        self.btn_record = QPushButton("Gravar")
        self.btn_record.setCheckable(True)
        self.btn_record.clicked.connect(self._toggle_recording)
        self.btn_record.setMinimumWidth(90)

        self.lbl_status = QLabel("Desconectado")

        # Botão com ícone de tomada para gerenciar conexão CAN rapidamente
        self.btn_conn_toggle = QPushButton("🔌 Conectar")
        self.btn_conn_toggle.setToolTip("Conectar ao barramento CAN...")
        self.btn_conn_toggle.clicked.connect(self._on_conn_toggle_clicked)
        self.is_connected = False

        # Botão compacto para inverter o tema (Claro / Escuro) ao lado do botão Conectar
        self.btn_theme_toggle = QPushButton()
        self.btn_theme_toggle.setObjectName("btn_theme_toggle")
        self.btn_theme_toggle.setFixedSize(26, 24)
        self.btn_theme_toggle.setIconSize(QSize(14, 14))
        self.btn_theme_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_toggle.clicked.connect(self._toggle_theme)

        self.btn_about = QPushButton("Sobre")
        self.btn_about.setToolTip("Sobre o CANweaver")
        self.btn_about.clicked.connect(self._show_about)

        corner_layout.addWidget(self.btn_record)
        corner_layout.addWidget(self.lbl_status)
        corner_layout.addWidget(self.btn_conn_toggle)
        corner_layout.addWidget(self.btn_theme_toggle)
        corner_layout.addWidget(self.btn_about)

        menubar.setCornerWidget(self.corner_widget, Qt.Corner.TopRightCorner)

        # ── Abas e Player Bar ────────────────────────────────────────────────
        tab_widget = QTabWidget()
        tab_widget.addTab(self.analysis_tab, "Análise (Sniffer)")
        tab_widget.addTab(self.transmit_tab, "Transmitir")
        tab_widget.addTab(self.widgets_tab, "Widgets")
        tab_widget.addTab(self.error_tab, "Erros CAN")
        tab_widget.addTab(self.docs_tab, "Documentação")
        
        central_master = QWidget()
        central_layout = QVBoxLayout(central_master)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(tab_widget, 1)
        
        # ── Player Bar (Controles de Playback) ────────────────────────────────
        self.player_bar = QWidget()
        self.player_bar.setObjectName("PlayerBar")
        player_layout = QHBoxLayout(self.player_bar)
        player_layout.setContentsMargins(16, 8, 16, 8)
        player_layout.setSpacing(10)

        # Botão Play / Pause
        self.btn_play_pause = QPushButton("⏸ Pausar")
        self.btn_play_pause.setToolTip("Pausar / Retomar reprodução")
        self.btn_play_pause.setFixedWidth(105)
        self.btn_play_pause.setStyleSheet(self._play_button_style(playing=True))
        self.btn_play_pause.clicked.connect(self._toggle_play_pause)

        # Botão Parar (Stop)
        self.btn_player_stop = QPushButton("⏹ Parar")
        self.btn_player_stop.setToolTip("Parar reprodução e voltar ao início")
        self.btn_player_stop.setFixedWidth(80)
        self.btn_player_stop.clicked.connect(self._stop_playback)

        # Botão Loop
        self.btn_player_loop = QPushButton("🔁 Loop")
        self.btn_player_loop.setToolTip("Repetir reprodução continuamente")
        self.btn_player_loop.setCheckable(True)
        self.btn_player_loop.setFixedWidth(75)
        self.btn_player_loop.toggled.connect(self._toggle_playback_loop)

        # Seletor de Velocidade
        self.lbl_player_speed = QLabel("Vel:")

        self.cb_player_speed = QComboBox()
        self.cb_player_speed.addItems(["0.25x", "0.5x", "1.0x", "2.0x", "5.0x", "10.0x"])
        self.cb_player_speed.setCurrentText("1.0x")
        self.cb_player_speed.setToolTip("Velocidade de reprodução")
        self.cb_player_speed.currentTextChanged.connect(self._on_speed_changed)

        # Status
        self.lbl_player_status = QLabel("▶ Reproduzindo")
        self.lbl_player_status.setStyleSheet("color: #10b981; font-weight: bold; font-size: 11px; min-width: 95px;")

        # Nome do arquivo
        self.lbl_player_info = QLabel("Arquivo:")

        # Slider da agulha de tempo
        self.playback_slider = ClickableSlider(Qt.Orientation.Horizontal)
        self.playback_slider.setRange(0, 1000)
        self.playback_slider.setToolTip("Arraste ou clique para navegar na linha do tempo do Playback")
        self.playback_slider.sliderMoved.connect(self._on_seek)

        # Contadores de frames e porcentagem
        self.lbl_player_frame = QLabel("0 / 0 frames")

        self.lbl_player_progress = QLabel("0%")
        self.lbl_player_progress.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        player_layout.addWidget(self.btn_play_pause)
        player_layout.addWidget(self.btn_player_stop)
        player_layout.addWidget(self.btn_player_loop)
        player_layout.addWidget(self.lbl_player_speed)
        player_layout.addWidget(self.cb_player_speed)
        player_layout.addWidget(self.lbl_player_status)
        player_layout.addWidget(self.lbl_player_info)
        player_layout.addWidget(self.playback_slider, 1)
        player_layout.addWidget(self.lbl_player_frame)
        player_layout.addWidget(self.lbl_player_progress)

        self.player_bar.hide()
        central_layout.addWidget(self.player_bar)

        self.setCentralWidget(central_master)

    def _show_about(self):
        from src.dialogs import AboutDialog
        dlg = AboutDialog(self)
        dlg.exec()

    # ------------------------------------------------------------------
    # CAN Copilot (Ações de IA)
    # ------------------------------------------------------------------
    def _open_ai_config_dialog(self):
        from src.ai_assistant.ai_dialogs import AIConfigDialog
        dlg = AIConfigDialog(self)
        if dlg.exec():
            if hasattr(self.copilot_panel, "_update_model_badge"):
                self.copilot_panel._update_model_badge()

    def _on_ai_create_widget(self, widget_cfg: dict):
        self.widgets_tab.add_widget_from_config(widget_cfg)
        self.statusBar().showMessage(f"CAN Copilot: Widget '{widget_cfg.get('name', '')}' adicionado ao Dashboard.", 4000)

    def _on_ai_apply_filter(self, filter_ids: str):
        self.analysis_tab.apply_id_filter(filter_ids)
        self.statusBar().showMessage(f"CAN Copilot: Filtro '{filter_ids}' aplicado.", 4000)

    def _on_ai_update_doc(self, new_content: str):
        self.annotation_manager.append_raw_markdown(new_content)
        if hasattr(self, "docs_tab"):
            self.docs_tab.reload_file_if_open("CANweaver_Projeto.md")
        if hasattr(self, "analysis_tab") and hasattr(self.analysis_tab, "refresh_annotations"):
            self.analysis_tab.refresh_annotations()
        self.statusBar().showMessage("CAN Copilot: Documentação do projeto atualizada.", 4000)


    # ------------------------------------------------------------------
    # Novo Projeto
    # ------------------------------------------------------------------
    def _new_project(self):
        """Limpa toda a sessão atual após confirmação do usuário."""
        reply = QMessageBox.question(
            self, "Novo Projeto",
            "Isso vai apagar todas as abas, widgets, tarefas e anotações da sessão atual.\n"
            "Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Limpa cada aba
        self.analysis_tab.clear_data()
        self.transmit_tab.clear_all()
        self.widgets_tab.clear_all()

        # Limpa documentos extras do projeto anterior no workspace
        if os.path.isdir(self.project_docs_dir):
            for fname in os.listdir(self.project_docs_dir):
                if fname.lower().endswith(".md") and fname != "CANweaver_Projeto.md":
                    try:
                        os.remove(os.path.join(self.project_docs_dir, fname))
                    except Exception:
                        pass

        # Apaga anotações da memória e do arquivo
        self.annotation_manager.clear()
        if hasattr(self, "docs_tab"):
            self.docs_tab.refresh_files()
            self.docs_tab.reload_file_if_open("CANweaver_Projeto.md")

        # Reseta o estado do projeto
        self.current_project_path = None
        self.action_save.setEnabled(False)
        self.setWindowTitle(f"CANweaver v{__version__} - AI Assisted CAN Reverse Engineering")
        self.statusBar().showMessage("Novo projeto criado.", 3000)

        # Reiniciar autosave
        if os.path.exists(self.autosave_path):
            try:
                os.remove(self.autosave_path)
            except Exception:
                pass
        self.autosave_timer.start(30000)

    # ------------------------------------------------------------------
    # Projeto: Salvar / Abrir
    # ------------------------------------------------------------------
    def _set_project_path(self, path: str):
        """Atualiza o caminho e habilita o menu Salvar."""
        self.current_project_path = path
        self.action_save.setEnabled(True)
        name = os.path.basename(path)
        self.setWindowTitle(f"CANweaver v{__version__} — {name}")

        # Parar autosave e remover temporário se houver um local oficial
        self.autosave_timer.stop()
        if os.path.exists(self.autosave_path):
            try:
                os.remove(self.autosave_path)
            except Exception:
                pass

    def _check_autosave(self):
        if os.path.exists(self.autosave_path):
            mtime = os.path.getmtime(self.autosave_path)
            dt = QDateTime.fromSecsSinceEpoch(int(mtime)).toString("dd/MM/yyyy hh:mm")
            reply = QMessageBox.question(
                self, "Recuperação Automática",
                f"Foi detectado um projeto não salvo com modificações de {dt}.\n\nDeseja continuar de onde parou?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._load_project_file(self.autosave_path, is_autosave=True)
            else:
                try:
                    os.remove(self.autosave_path)
                except Exception:
                    pass

    def _do_autosave(self):
        if not self.current_project_path:
            sel = {"annotations": True, "transmit": True, "dashboard": True}
            try:
                self._write_project(self.autosave_path, sel)
            except Exception:
                pass

    def _collect_project_data(self):
        """Coleta os dados de todas as abas para montar o pacote."""
        import json
        data = {}
        if hasattr(self, "annotation_manager") and os.path.exists(self.annotation_manager.filename):
            with open(self.annotation_manager.filename, "r", encoding="utf-8") as f:
                data["annotations_md"] = f.read()

        # Coleta documentos adicionais (.md) pertencentes a este projeto
        extra_docs = {}
        if hasattr(self, "project_docs_dir") and os.path.isdir(self.project_docs_dir):
            for fname in os.listdir(self.project_docs_dir):
                if fname.lower().endswith(".md") and fname != "CANweaver_Projeto.md":
                    fpath = os.path.join(self.project_docs_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            with open(fpath, "r", encoding="utf-8") as f:
                                extra_docs[fname] = f.read()
                        except Exception:
                            pass
        data["extra_docs"] = extra_docs

        data["transmit_tasks"] = self.transmit_tab.export_data()
        data["dashboard_layout"] = self.widgets_tab.export_data()
        return data

    def _write_project(self, file_path: str, selection: dict):
        """Empacota os dados selecionados e salva no caminho dado."""
        import json, zipfile

        checked = [k for k, v in selection.items() if v]
        full_data = self._collect_project_data()

        # Caso especial: só 1 item — salva diretamente sem ZIP
        if len(checked) == 1:
            key = checked[0]
            if key == "annotations":
                content = full_data.get("annotations_md", "")
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(content)
            elif key == "transmit":
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(full_data["transmit_tasks"], f, indent=4)
            elif key == "dashboard":
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(full_data["dashboard_layout"], f, indent=4)
            return

        # Múltiplos itens — ZIP
        with zipfile.ZipFile(file_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            if selection.get("annotations"):
                if "annotations_md" in full_data:
                    zipf.writestr("CANweaver_Projeto.md", full_data["annotations_md"])
                if "extra_docs" in full_data:
                    for doc_name, doc_content in full_data["extra_docs"].items():
                        zipf.writestr(f"docs/{doc_name}", doc_content)
            if selection.get("transmit"):
                zipf.writestr("transmit_tasks.json",
                              json.dumps(full_data["transmit_tasks"], indent=4))
            if selection.get("dashboard"):
                zipf.writestr("dashboard_layout.json",
                              json.dumps(full_data["dashboard_layout"], indent=4))

    def _save_project(self):
        """Salva no caminho já conhecido (sem abrir dialog)."""
        if not self.current_project_path:
            self._save_project_as()
            return
        try:
            # Garantir extensão se porventura estiver sem
            if not os.path.splitext(self.current_project_path)[1]:
                self.current_project_path += ".cwp"
            sel = {"annotations": True, "transmit": True, "dashboard": True}
            self._write_project(self.current_project_path, sel)
            self.statusBar().showMessage("Projeto salvo.", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro ao salvar:\n{e}")

    def _save_project_as(self):
        """Abre o diálogo completo de exportação."""
        from src.dialogs import ExportDialog
        from PyQt6.QtWidgets import QFileDialog

        default = os.path.splitext(os.path.basename(self.current_project_path))[0] \
            if self.current_project_path else "MeuProjeto"

        dlg = ExportDialog(self, default_name=default)
        if not dlg.exec():
            return

        selection = dlg.get_selection()
        if not any(selection.values()):
            QMessageBox.warning(self, "Aviso", "Nenhuma opção selecionada.")
            return

        checked = [k for k, v in selection.items() if v]
        if len(checked) == 1:
            ext_map = {"annotations": "Markdown (*.md)",
                       "transmit": "JSON (*.json)",
                       "dashboard": "JSON (*.json)"}
            filter_str = ext_map[checked[0]]
            default_ext = ".md" if checked[0] == "annotations" else ".json"
        else:
            filter_str = "CANweaver Project (*.cwp);;Arquivos ZIP (*.zip)"
            default_ext = ".cwp"

        default_name = dlg.get_name()
        if not os.path.splitext(default_name)[1]:
            default_name += default_ext

        file_path, selected_filter = QFileDialog.getSaveFileName(
            self, "Salvar Projeto", default_name, filter_str
        )
        if not file_path:
            return

        # Garantir extensão mesmo em sistemas Linux/GTK onde o QFileDialog pode omitir
        ext = os.path.splitext(file_path)[1].lower()
        if not ext:
            if "zip" in selected_filter.lower():
                file_path += ".zip"
            else:
                file_path += default_ext

        try:
            self._write_project(file_path, selection)
            # Atualiza o projeto "ativo" se salvou como .cwp ou .zip completo
            if file_path.endswith((".cwp", ".zip")):
                self._set_project_path(file_path)
            QMessageBox.information(self, "Sucesso",
                                    f"Arquivo salvo em:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro ao salvar:\n{e}")

    def _load_project_file(self, file_path: str, is_autosave=False):
        import json, zipfile
        try:
            # Se o arquivo não existir diretamente mas existir com .cwp ou .zip
            if not os.path.exists(file_path):
                if os.path.exists(file_path + ".cwp"):
                    file_path = file_path + ".cwp"
                elif os.path.exists(file_path + ".zip"):
                    file_path = file_path + ".zip"

            if not os.path.isfile(file_path):
                QMessageBox.critical(self, "Erro", f"Arquivo não encontrado:\n{file_path}")
                return

            if not zipfile.is_zipfile(file_path):
                QMessageBox.critical(self, "Erro", "O arquivo selecionado não é um arquivo compactado (ZIP/CWP) válido.")
                return

            with zipfile.ZipFile(file_path, 'r') as zipf:
                def _find_zip_entry(target_basename: str) -> str | None:
                    target_lower = target_basename.lower()
                    for name in zipf.namelist():
                        clean = name.replace('\\', '/')
                        if os.path.basename(clean).lower() == target_lower:
                            return name
                    return None

                valid_project_basenames = {"canweaver_projeto.md", "transmit_tasks.json", "dashboard_layout.json"}
                found = [name for name in zipf.namelist() if os.path.basename(name.replace('\\', '/')).lower() in valid_project_basenames]
                if not found:
                    QMessageBox.warning(
                        self, "Projeto Não Reconhecido",
                        "O arquivo ZIP selecionado não contém dados de projeto do CANweaver reconhecidos "
                        "(não foram encontrados 'CANweaver_Projeto.md', 'transmit_tasks.json' ou 'dashboard_layout.json')."
                    )
                    return

                # Limpa documentos extras de projetos anteriores do workspace
                if os.path.isdir(self.project_docs_dir):
                    for fname in os.listdir(self.project_docs_dir):
                        if fname.lower().endswith(".md") and fname != "CANweaver_Projeto.md":
                            try:
                                os.remove(os.path.join(self.project_docs_dir, fname))
                            except Exception:
                                pass

                md_entry = _find_zip_entry("CANweaver_Projeto.md")
                if md_entry:
                    md_content = zipf.read(md_entry).decode("utf-8-sig")
                    with open(self.annotation_manager.filename, "w", encoding="utf-8") as f:
                        f.write(md_content)
                    self.annotation_manager.load()
                    if hasattr(self, "docs_tab"):
                        self.docs_tab.reload_file_if_open("CANweaver_Projeto.md")

                # Extrai outros documentos .md do projeto contidos no pacote ZIP
                for name in zipf.namelist():
                    clean = name.replace('\\', '/')
                    bname = os.path.basename(clean)
                    if bname.lower().endswith(".md") and bname.lower() != "canweaver_projeto.md":
                        doc_content = zipf.read(name).decode("utf-8-sig")
                        target_path = os.path.join(self.project_docs_dir, bname)
                        with open(target_path, "w", encoding="utf-8") as f:
                            f.write(doc_content)
                if hasattr(self, "docs_tab"):
                    self.docs_tab.refresh_files()

                transmit_entry = _find_zip_entry("transmit_tasks.json")
                if transmit_entry:
                    tasks = json.loads(zipf.read(transmit_entry).decode("utf-8-sig"))
                    self.transmit_tab.import_data(tasks)

                dashboard_entry = _find_zip_entry("dashboard_layout.json")
                if dashboard_entry:
                    layout = json.loads(zipf.read(dashboard_entry).decode("utf-8-sig"))
                    self.widgets_tab.import_data(layout)

            # Notifica a aba de análise para atualizar bordas amarelas, tooltips e marcações em tempo real
            if hasattr(self, "analysis_tab") and hasattr(self.analysis_tab, "refresh_annotations"):
                self.analysis_tab.refresh_annotations()

            if not is_autosave:
                self._set_project_path(file_path)
                QMessageBox.information(self, "Projeto Aberto", f"Projeto carregado com sucesso:\n{os.path.basename(file_path)}")
            else:
                self.statusBar().showMessage("Projeto recuperado com sucesso.", 5000)
        except Exception as e:
            QMessageBox.critical(self, "Erro", f"Erro ao carregar projeto:\n{e}")

    def _open_project(self):
        """Abre um .cwp ou .zip e restaura o estado de todas as abas."""
        from PyQt6.QtWidgets import QFileDialog

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Abrir Projeto", "",
            "Projetos CANweaver (*.cwp *.zip);;CANweaver Project (*.cwp);;Arquivos ZIP (*.zip);;Todos os Arquivos (*)"
        )
        if not file_path:
            return

        self._load_project_file(file_path, is_autosave=False)

    # Manter compatibilidade com chamada antiga (se houver)
    def _export_project(self):
        self._save_project_as()

    def _import_logs(self):
        """Abre o diálogo de importação de logs."""
        dlg = ImportDialog(self)
        if dlg.exec():
            # Auto-preparar para simulação diretamente!
            if hasattr(dlg, 'output_csv') and dlg.output_csv:
                config = {
                    "mode": "PLAYBACK",
                    "interface": "",
                    "channel": "",
                    "bitrate": 500000,
                    "playback_file": dlg.output_csv,
                    "playback_transmit": False,
                    "playback_loop": True
                }
                self._start_worker(config)

    def _load_stylesheet(self):
        app = QApplication.instance()
        if not theme_manager._connected_to_system:
            theme_manager.initialize(app)
        else:
            apply_windows_titlebar_theme(self, is_dark=theme_manager.is_dark)

    def _toggle_theme(self):
        """Inverte o tema atual do programa (Claro <-> Escuro)."""
        theme_manager.toggle_theme(QApplication.instance())

    def _apply_theme(self, mode: str):
        """Atualiza os estilos dinâmicos da janela principal conforme o tema ativo."""
        t = theme_manager.tokens
        apply_windows_titlebar_theme(self, is_dark=(mode == "dark"))

        if hasattr(self, "corner_widget"):
            self.corner_widget.setStyleSheet(f"background-color: {t['bg_elevated']};")

        if hasattr(self, "btn_record"):
            self.btn_record.setStyleSheet(
                f"QPushButton {{ background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; "
                f"border: 1px solid {t['border']}; padding: 4px 10px; border-radius: 4px; font-size: 12px; min-width: 90px; }}"
                f"QPushButton:hover {{ background-color: {t['bg_btn_neutral_hover']}; color: {t['text_strong']}; }}"
                f"QPushButton:checked {{ background-color: {t['danger']}; color: white; border-color: {t['danger']}; }}"
            )

        if hasattr(self, "lbl_status"):
            self.lbl_status.setStyleSheet(
                f"color: {t['text_secondary']}; font-weight: bold; font-size: 11px; padding: 0 4px;"
            )

        if hasattr(self, "btn_conn_toggle"):
            self._update_connection_button_ui(connected=getattr(self, "is_connected", False))

        if hasattr(self, "btn_theme_toggle"):
            self.btn_theme_toggle.setIcon(create_theme_icon(mode, size=14))
            next_label = "claro" if mode == "dark" else "escuro"
            self.btn_theme_toggle.setToolTip(f"Inverter tema do programa (alternar para tema {next_label})")
            self.btn_theme_toggle.setStyleSheet(
                f"QPushButton {{ background-color: {t['bg_btn_neutral']}; border: 1px solid {t['border_strong']}; "
                f"border-radius: 4px; padding: 2px; }}"
                f"QPushButton:hover {{ background-color: {t['bg_btn_neutral_hover']}; border-color: {t['accent']}; }}"
            )

        if hasattr(self, "btn_about"):
            self.btn_about.setStyleSheet(
                f"QPushButton {{ background-color: {t['bg_btn_neutral']}; color: {t['accent_soft']}; font-size: 11px; font-weight: bold;"
                f" border: 1px solid {t['accent']}; border-radius: 4px; padding: 4px 8px; }}"
                f"QPushButton:hover {{ background-color: {t['accent_hover']}; color: white; }}"
            )

        if hasattr(self, "player_bar"):
            self.player_bar.setStyleSheet(f"""
                QWidget#PlayerBar {{
                    background-color: {t['bg_panel']};
                    border-top: 1px solid {t['border_subtle']};
                }}
            """)
            self.btn_player_stop.setStyleSheet(
                f"QPushButton {{ background-color: {t['bg_subtle']}; color: {t['danger_text']}; "
                f"border: 1px solid {t['danger_border']}; border-radius: 4px; padding: 5px 12px; font-weight: bold; font-size: 11px; }}"
                f"QPushButton:hover {{ background-color: {t['danger_bg']}; color: {t['danger_text_soft']}; }}"
            )
            self.btn_player_loop.setStyleSheet(f"""
                QPushButton {{
                    background-color: {t['bg_elevated']};
                    color: {t['text_secondary']};
                    border: 1px solid {t['border_subtle']};
                    border-radius: 4px;
                    padding: 5px 10px;
                    font-weight: bold;
                    font-size: 11px;
                }}
                QPushButton:hover {{
                    background-color: {t['bg_btn_neutral_hover']};
                    color: {t['text_strong']};
                }}
                QPushButton:checked {{
                    background-color: {t['accent_bg']};
                    color: {t['accent_soft']};
                    border-color: {t['accent']};
                }}
            """)
            self.lbl_player_speed.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: bold;")
            self.cb_player_speed.setStyleSheet(f"""
                QComboBox {{
                    background-color: {t['bg_input']};
                    color: {t['text_primary']};
                    border: 1px solid {t['border_subtle']};
                    border-radius: 4px;
                    padding: 3px 8px;
                    font-size: 11px;
                    font-weight: bold;
                }}
                QComboBox QAbstractItemView {{
                    background-color: {t['bg_surface']};
                    color: {t['text_primary']};
                    selection-background-color: {t['accent']};
                    selection-color: white;
                    border: 1px solid {t['border_strong']};
                }}
            """)
            self.lbl_player_info.setStyleSheet(f"color: {t['text_primary']}; font-size: 11px; font-weight: 500;")
            self.playback_slider.setStyleSheet(f"""
                QSlider::groove:horizontal {{ border: 1px solid {t['border_subtle']}; height: 8px; background: {t['bg_elevated']}; border-radius: 4px; }}
                QSlider::sub-page:horizontal {{ background: {t['accent']}; border-radius: 4px; }}
                QSlider::handle:horizontal {{ background: #ffffff; border: 2px solid {t['accent']}; width: 16px; margin-top: -4px; margin-bottom: -4px; border-radius: 8px; }}
                QSlider::handle:horizontal:hover {{ background: {t['accent_bg']}; border-color: {t['accent_hover']}; }}
            """)
            self.lbl_player_frame.setStyleSheet(f"color: {t['text_secondary']}; font-size: 11px; min-width: 100px;")
            self.lbl_player_progress.setStyleSheet(f"color: {t['text_strong']}; font-weight: bold; font-size: 11px; min-width: 40px;")

    # ------------------------------------------------------------------
    # Conexão
    # ------------------------------------------------------------------
    def _open_connection_dialog(self):
        dialog = ConnectionDialog(self)
        if dialog.exec():
            self._start_worker(dialog.get_config())

    def _open_bus_discovery_dialog(self):
        dialog = BusDiscoveryDialog(self)
        if dialog.exec():
            cfg = dialog.get_config()
            if cfg:
                self._start_worker(cfg)

    def _clear_stale_ids(self):
        """Remove os IDs sem atividade recente da aba de análise."""
        removed = self.analysis_tab.clear_stale_ids(timeout_s=5.0)
        if removed == 0:
            self.statusBar().showMessage("Nenhum ID inativo encontrado (timeout: 5 s).", 4000)
        else:
            self.statusBar().showMessage(f"{removed} ID(s) inativo(s) removido(s) da tabela.", 4000)

    def _maybe_redirect_linux_gs_usb(self, config: dict) -> bool:
        """
        No Linux, alerta caso o usuário selecione 'gs_usb' (pyusb) em vez de 'socketcan'.
        Permite redirecionar automaticamente para socketcan (can0) sem derrubar nada,
        continuar com gs_usb, ou cancelar. Retorna False se o usuário cancelar.
        """
        if sys.platform == "win32" or config.get("interface") != "gs_usb":
            return True

        detected = get_available_can_interfaces()
        target_can = detected[0] if detected else "can0"
        target_br = config.get("bitrate", 500000)
        for iface_name in detected:
            st = get_can_interface_status(iface_name)
            if st.get("state") == "UP":
                target_can = iface_name
                if st.get("bitrate"):
                    target_br = st["bitrate"]
                break

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("gs_usb no Linux — Recomendado usar SocketCAN")
        box.setText(
            "No Linux, o driver <b>gs_usb</b> do kernel já gerencia adaptadores candleLight/CANable "
            f"automaticamente pela interface <b>socketcan ({target_can})</b>.\n\n"
            "Tentar usar <b>gs_usb</b> diretamente no Linux costuma dar erro de permissão ou "
            "derrubar outros programas que estejam usando a interface CAN.\n\n"
            "Como deseja prosseguir?"
        )
        btn_use_sock = box.addButton(f"Usar socketcan ({target_can}) [Recomendado]", QMessageBox.ButtonRole.AcceptRole)
        btn_force_gs = box.addButton("Continuar com gs_usb", QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_use_sock)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_cancel:
            return False
        if clicked == btn_use_sock:
            config["interface"] = "socketcan"
            config["channel"] = target_can
            config["bitrate"] = target_br
        return True

    def _prepare_socketcan_interface(self, channel: str, requested_bitrate: int) -> tuple[bool, int]:
        """
        Verifica se a interface SocketCAN já está UP antes de tentar subir/derrubar.
        - Se já estiver UP no mesmo bitrate (ou vcan): conecta direto sem derrubar nada.
        - Se já estiver UP em outro bitrate: pergunta ao usuário se quer manter ou reiniciar.
        - Se estiver DOWN: sobe com bring_up_socketcan() e trata eventual erro.
        Retorna (pode_continuar: bool, bitrate_efetivo: int).
        """
        if sys.platform == "win32":
            return True, requested_bitrate

        ch = (channel or "can0").strip() or "can0"
        status = get_can_interface_status(ch)
        state = status.get("state", "UNKNOWN")
        active_br = status.get("bitrate")

        if state == "UP":
            if active_br is None or active_br == requested_bitrate:
                self.statusBar().showMessage(
                    f"Conectando diretamente na interface '{ch}' já ativa ({active_br or requested_bitrate} bps).",
                    4000
                )
                return True, (active_br or requested_bitrate)

            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("Interface CAN já está ativa")
            box.setText(
                f"A interface <b>{ch}</b> já está ativa em <b>{active_br} bps</b> "
                "(pode estar em uso por outros programas).\n\n"
                f"Você selecionou <b>{requested_bitrate} bps</b>. O que deseja fazer?"
            )
            btn_keep = box.addButton(f"Conectar sem derrubar ({active_br} bps)", QMessageBox.ButtonRole.AcceptRole)
            btn_restart = box.addButton(f"Derrubar e reiniciar ({requested_bitrate} bps)", QMessageBox.ButtonRole.DestructiveRole)
            btn_cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(btn_keep)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_cancel:
                return False, requested_bitrate
            if clicked == btn_keep:
                return True, active_br

            ok, msg = bring_up_socketcan(ch, requested_bitrate, listen_only=False, restart_ms=0)
            if not ok:
                QMessageBox.critical(
                    self, "Erro ao Reiniciar Interface CAN",
                    f"{msg}\n\nVerifique se o dispositivo está conectado ou tente configurar manualmente."
                )
                return False, requested_bitrate
            return True, requested_bitrate

        # Interface está DOWN ou desconhecida: tenta subir agora
        ok, msg = bring_up_socketcan(ch, requested_bitrate, listen_only=False, restart_ms=0)
        if not ok:
            QMessageBox.critical(
                self, "Erro ao Iniciar Interface CAN",
                f"{msg}\n\n"
                "Verifique se o adaptador USB CAN está conectado e se a interface existe (ex: can0)."
            )
            return False, requested_bitrate
        return True, requested_bitrate

    def _start_worker(self, config: dict):
        config = dict(config)
        needs_hw = (
            config["mode"] == "HARDWARE"
            or (config["mode"] == "PLAYBACK" and config.get("playback_transmit", False))
        )

        # Validações e preparação de SocketCAN ANTES de encerrar uma conexão existente
        if needs_hw:
            if not self._maybe_redirect_linux_gs_usb(config):
                return

            if config.get("interface") == "socketcan":
                ok_sock, effective_br = self._prepare_socketcan_interface(
                    config.get("channel", "can0"),
                    config.get("bitrate", 500000)
                )
                if not ok_sock:
                    if config["mode"] == "HARDWARE":
                        return
                    # Em Playback com Tx: avisa e segue apenas em visualização
                    config["playback_transmit"] = False
                else:
                    config["bitrate"] = effective_br

        if self.can_thread and self.can_thread.isRunning():
            self.can_thread.stop()
            self.can_thread.wait(500)

        self.analysis_tab.current_bitrate = config.get("bitrate", 500000)

        self.can_thread = CANWorker()
        self.can_thread.mode = config["mode"]

        if config["mode"] == "HARDWARE":
            if config.get("interface") == "gs_usb":
                missing_pkgs = []
                try:
                    import gs_usb
                except ImportError:
                    missing_pkgs.append("gs-usb>=0.3.1")
                try:
                    import usb.core
                except ImportError:
                    missing_pkgs.append("pyusb>=1.2.1")
                try:
                    import libusb_package
                except ImportError:
                    missing_pkgs.append("libusb-package>=1.0.26.0")

                if missing_pkgs:
                    reply = QMessageBox.question(
                        self,
                        "Instalar Dependências candleLight",
                        "O suporte para adaptadores candleLight (gs_usb) requer os seguintes pacotes:\n"
                        f"{', '.join(missing_pkgs)}\n\n"
                        "Deseja que o CANweaver instale-os automaticamente agora via pip?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes
                    )
                    if reply == QMessageBox.StandardButton.Yes:
                        self.statusBar().showMessage("Instalando dependências via pip...", 6000)
                        QApplication.processEvents()
                        cmd = [sys.executable, "-m", "pip", "install"] + missing_pkgs
                        ret = subprocess.call(cmd)
                        if ret == 0:
                            self.statusBar().showMessage("Dependências instaladas com sucesso!", 4000)
                            setup_libusb_backend()
                        else:
                            QMessageBox.warning(
                                self, "Aviso",
                                "Não foi possível instalar automaticamente.\n"
                                f"Tente executar no terminal:\npip install {' '.join(missing_pkgs)}"
                            )
                            return
                    else:
                        return
                setup_libusb_backend()
            try:
                chan = config["channel"]
                if config.get("interface") == "gs_usb":
                    try:
                        chan = int(chan)
                    except (ValueError, TypeError):
                        chan = 0
                self.can_thread.bus = can.Bus(
                    interface=config["interface"],
                    channel=chan,
                    bitrate=config["bitrate"]
                )
                self.lbl_status.setText(
                    f"{config['interface']} | {config['channel']} @ {config['bitrate']}"
                )
            except Exception as e:
                err_str = str(e)
                if config.get("interface") == "gs_usb" or "gs_usb" in err_str:
                    if "No backend available" in err_str:
                        msg = (
                            f"Não foi possível conectar ao hardware candleLight (gs_usb):\n{e}\n\n"
                            "💡 O PyUSB não localizou o backend nativo libusb.\n"
                            "O pacote 'libusb-package' resolve isso automaticamente.\n"
                            "Tente reiniciar pelo run.bat ou executar no terminal:\n"
                            "     pip install libusb-package gs-usb pyusb"
                        )
                    elif "Cannot find device" in err_str or "Devices found: 0" in err_str or "not found" in err_str.lower():
                        msg = (
                            f"Não foi possível conectar ao hardware candleLight (gs_usb):\n{e}\n\n"
                            "💡 Dispositivo candleLight / CANable não detectado:\n"
                            "1. Verifique se o cabo USB está conectado firmemente.\n"
                            "2. No Windows, verifique se o driver WinUSB está ativo para o dispositivo (VID 1D50 / PID 606F).\n"
                            "   (Se aparecer com exclamação no Gerenciador de Dispositivos, use o Zadig para associar o WinUSB)."
                        )
                    else:
                        msg = (
                            f"Não foi possível conectar ao hardware candleLight (gs_usb):\n{e}\n\n"
                            "💡 Dicas:\n"
                            "1. No Linux, use a interface 'socketcan' (ex: can0) — não use 'gs_usb'.\n"
                            "2. No Windows, certifique-se de que o driver WinUSB está ativo (VID 1D50 / PID 606F) e feche outros apps."
                        )
                else:
                    msg = f"Não foi possível conectar ao hardware:\n{e}"
                QMessageBox.critical(self, "Erro de Conexão", msg)
                self.lbl_status.setText("Erro de Conexão")
                self.current_connection_config = None
                self._update_connection_button_ui(connected=False)
                return
        elif config["mode"] == "PLAYBACK":
            if not config["playback_file"]:
                QMessageBox.warning(self, "Aviso", "Nenhum arquivo selecionado.")
                self.current_connection_config = None
                self._update_connection_button_ui(connected=False)
                return
            self.can_thread.playback_file = config["playback_file"]
            self.can_thread.playback_transmit = config.get("playback_transmit", False)
            self.can_thread.playback_loop = self.btn_player_loop.isChecked() if hasattr(self, "btn_player_loop") else False
            self.can_thread.playback_speed = 1.0
            self.can_thread.playback_byte_format_config = config.get("playback_byte_format", "AUTO")

            if self.can_thread.playback_transmit:
                if config.get("interface") == "gs_usb":
                    missing_pkgs = []
                    try:
                        import gs_usb
                    except ImportError:
                        missing_pkgs.append("gs-usb>=0.3.1")
                    try:
                        import usb.core
                    except ImportError:
                        missing_pkgs.append("pyusb>=1.2.1")
                    try:
                        import libusb_package
                    except ImportError:
                        missing_pkgs.append("libusb-package>=1.0.26.0")
                    if missing_pkgs:
                        cmd = [sys.executable, "-m", "pip", "install"] + missing_pkgs
                        subprocess.call(cmd)
                    setup_libusb_backend()
                try:
                    chan = config["channel"]
                    if config.get("interface") == "gs_usb":
                        try:
                            chan = int(chan)
                        except (ValueError, TypeError):
                            chan = 0
                    self.can_thread.bus = can.Bus(
                        interface=config["interface"],
                        channel=chan,
                        bitrate=config["bitrate"]
                    )
                    self.lbl_status.setText(f"Playback (Tx {config['channel']}): {os.path.basename(config['playback_file'])}")
                except Exception as e:
                    QMessageBox.warning(
                        self, "Aviso de Transmissão",
                        f"Não foi possível abrir a interface {config.get('channel')} para transmissão:\n{e}\n\nO playback continuará apenas em modo visualização."
                    )
                    self.can_thread.playback_transmit = False
                    self.can_thread.bus = None
                    self.lbl_status.setText(f"Playback: {os.path.basename(config['playback_file'])}")
            else:
                self.lbl_status.setText(f"Playback: {os.path.basename(config['playback_file'])}")
        else:
            self.lbl_status.setText("Simulado")

        # Atualizar referência da thread nas abas e painéis
        self.analysis_tab.can_thread = self.can_thread
        self.transmit_tab.can_thread = self.can_thread
        self.widgets_tab.can_thread = self.can_thread
        self.copilot_panel.set_worker(self.can_thread)

        self.can_thread.frame_received.connect(self.analysis_tab.process_can_frame)
        self.can_thread.frame_received.connect(self.widgets_tab._broadcast_can_frame)
        self.can_thread.error_occurred.connect(self._handle_worker_error)
        self.can_thread.error_frame_received.connect(self.error_tab.add_error_frame)
        self.can_thread.error_frame_received.connect(self.analysis_tab.on_error_frame)
        
        if getattr(self, "is_recording", False):
            self.can_thread.frame_received.connect(self._record_frame)

        if config["mode"] == "PLAYBACK":
            self.player_bar.show()
            self.lbl_player_info.setText(f"Arquivo: {os.path.basename(config['playback_file'])}")
            self.lbl_player_status.setText("▶ Reproduzindo")
            self.lbl_player_status.setStyleSheet("color: #10b981; font-weight: bold; font-size: 11px;")
            self.btn_play_pause.setText("⏸ Pausar")
            self.btn_play_pause.setStyleSheet(self._play_button_style(playing=True))

            self.cb_player_speed.blockSignals(True)
            self.cb_player_speed.setCurrentText("1.0x")
            self.cb_player_speed.blockSignals(False)

            self.playback_slider.blockSignals(True)
            self.playback_slider.setValue(0)
            self.playback_slider.blockSignals(False)
            self.lbl_player_progress.setText("0%")
            self.lbl_player_frame.setText("0 frames")

            try:
                self.can_thread.playback_progress.disconnect()
            except Exception:
                pass
            self.can_thread.playback_progress.connect(self._update_slider)
        else:
            self.player_bar.hide()

        self.analysis_tab.clear_data()
        self.can_thread.start()
        self.current_connection_config = config
        self._update_connection_button_ui(connected=True)

    def _update_connection_button_ui(self, connected: bool):
        self.is_connected = connected
        t = theme_manager.tokens
        if connected:
            self.btn_conn_toggle.setText("🔌 Conectado ▼")
            self.btn_conn_toggle.setToolTip("Barramento conectado. Clique para desconectar, derrubar interface ou trocar dispositivo.")
            self.btn_conn_toggle.setStyleSheet(
                f"QPushButton {{ background-color: {t['success_bg']}; color: {t['success_text']}; font-size: 11px; font-weight: bold;"
                f" border: 1px solid {t['success']}; border-radius: 4px; padding: 4px 8px; }}"
                f"QPushButton:hover {{ background-color: {t['success_hover']}; color: white; }}"
            )
        else:
            self.btn_conn_toggle.setText("🔌 Conectar")
            self.btn_conn_toggle.setToolTip("Conectar ao barramento CAN...")
            self.btn_conn_toggle.setStyleSheet(
                f"QPushButton {{ background-color: {t['conn_off_bg']}; color: {t['conn_off_text']}; font-size: 11px; font-weight: bold;"
                f" border: 1px solid {t['conn_off_border']}; border-radius: 4px; padding: 4px 8px; }}"
                f"QPushButton:hover {{ background-color: {t['accent']}; color: white; border-color: {t['accent']}; }}"
            )

    def _on_conn_toggle_clicked(self):
        if not getattr(self, "is_connected", False):
            self._open_connection_dialog()
            return

        menu = QMenu(self)

        act_disconnect = menu.addAction("🔌 Desconectar Barramento")
        act_disconnect.setToolTip("Para a captura de frames e libera a porta.")
        act_disconnect.triggered.connect(lambda: self._disconnect_can(take_down_iface=False))

        is_socketcan = (
            hasattr(self, "current_connection_config")
            and bool(self.current_connection_config)
            and self.current_connection_config.get("interface") == "socketcan"
        )
        if is_socketcan:
            ch = self.current_connection_config.get("channel", "can0")
            act_kill = menu.addAction(f"⛔ Derrubar / Matar Interface ({ch} DOWN)")
            act_kill.setToolTip(f"Desconecta e desliga a interface {ch} no sistema operacional.")
            act_kill.triggered.connect(lambda: self._disconnect_can(take_down_iface=True))

        menu.addSeparator()
        act_change = menu.addAction("🔄 Trocar Conexão / Reconectar...")
        act_change.triggered.connect(self._open_connection_dialog)

        menu.exec(self.btn_conn_toggle.mapToGlobal(QPoint(0, self.btn_conn_toggle.height())))

    def _disconnect_can(self, take_down_iface: bool = False):
        ch_to_down = None
        if hasattr(self, "current_connection_config") and self.current_connection_config:
            if self.current_connection_config.get("interface") == "socketcan":
                ch_to_down = self.current_connection_config.get("channel", "can0")

        if self.can_thread and self.can_thread.isRunning():
            self.can_thread.stop()
            self.can_thread.wait(500)

        self.current_connection_config = None
        self.lbl_status.setText("Desconectado")
        self._update_connection_button_ui(connected=False)

        if hasattr(self, "player_bar"):
            self.player_bar.hide()

        # Recriar worker IDLE para manter abas operantes
        self.can_thread = CANWorker()
        self.can_thread.mode = "IDLE"
        self.analysis_tab.can_thread = self.can_thread
        self.transmit_tab.can_thread = self.can_thread
        self.widgets_tab.can_thread = self.can_thread
        self.copilot_panel.set_worker(self.can_thread)
        self.can_thread.frame_received.connect(self.analysis_tab.process_can_frame)
        self.can_thread.frame_received.connect(self.widgets_tab._broadcast_can_frame)
        self.can_thread.error_occurred.connect(self._handle_worker_error)
        self.can_thread.error_frame_received.connect(self.error_tab.add_error_frame)
        self.can_thread.error_frame_received.connect(self.analysis_tab.on_error_frame)
        if getattr(self, "is_recording", False):
            self.can_thread.frame_received.connect(self._record_frame)
        self.can_thread.start()

        if take_down_iface and ch_to_down:
            ok, msg = take_down_socketcan(ch_to_down)
            if ok:
                self.statusBar().showMessage(f"Interface {ch_to_down} parada (DOWN) com sucesso.", 4000)
            else:
                self.statusBar().showMessage(f"Aviso ao parar {ch_to_down}: {msg}", 4000)
        else:
            self.statusBar().showMessage("Barramento desconectado com sucesso.", 3000)

    def _play_button_style(self, playing: bool) -> str:
        if playing:
            return """
                QPushButton {
                    background-color: #2563eb;
                    color: white;
                    border: none;
                    border-radius: 4px;
                    padding: 5px 12px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #1d4ed8;
                }
            """
        else:
            return """
                QPushButton {
                    background-color: #10b981;
                    color: white;
                    border: none;
                    border-radius: 4px;
                    padding: 5px 12px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #059669;
                }
            """

    def _toggle_play_pause(self):
        if not self.can_thread:
            return
        is_paused = self.can_thread.toggle_pause_playback()
        if is_paused:
            self.btn_play_pause.setText("▶ Reproduzir")
            self.btn_play_pause.setStyleSheet(self._play_button_style(playing=False))
            self.lbl_player_status.setText("⏸ Pausado")
            self.lbl_player_status.setStyleSheet("color: #f59e0b; font-weight: bold; font-size: 11px;")
        else:
            self.btn_play_pause.setText("⏸ Pausar")
            self.btn_play_pause.setStyleSheet(self._play_button_style(playing=True))
            self.lbl_player_status.setText("▶ Reproduzindo")
            self.lbl_player_status.setStyleSheet("color: #10b981; font-weight: bold; font-size: 11px;")

    def _stop_playback(self):
        if not self.can_thread:
            return
        self.can_thread.stop_playback()
        self.btn_play_pause.setText("▶ Reproduzir")
        self.btn_play_pause.setStyleSheet(self._play_button_style(playing=False))
        self.lbl_player_status.setText("⏹ Parado")
        self.lbl_player_status.setStyleSheet("color: #ef4444; font-weight: bold; font-size: 11px;")
        self.playback_slider.blockSignals(True)
        self.playback_slider.setValue(0)
        self.playback_slider.blockSignals(False)
        self.lbl_player_progress.setText("0%")
        self.lbl_player_frame.setText("0 frames")

    def _toggle_playback_loop(self, checked: bool):
        if self.can_thread:
            self.can_thread.set_playback_loop(checked)

    def _on_speed_changed(self, text: str):
        try:
            val = float(text.replace("x", "").strip())
            if self.can_thread:
                self.can_thread.set_playback_speed(val)
        except ValueError:
            pass

    def _on_seek(self, value):
        if self.can_thread:
            self.can_thread.seek_playback(value)
            pct = int((value / 1000.0) * 100)
            self.lbl_player_progress.setText(f"{pct}%")

    def _update_slider(self, current, total):
        if total > 0 and not self.playback_slider.isSliderDown():
            val = int((current / float(total)) * 1000)
            self.playback_slider.blockSignals(True)
            self.playback_slider.setValue(val)
            self.playback_slider.blockSignals(False)
            
            pct = int((current / float(total)) * 100)
            self.lbl_player_progress.setText(f"{pct}%")
            self.lbl_player_frame.setText(f"{current + 1} / {total} frames")

    def _handle_worker_error(self, err_msg: str):
        if "Reprodução concluída" in err_msg:
            self.lbl_status.setText("Reprodução Finalizada")
            if hasattr(self, "btn_play_pause"):
                self.btn_play_pause.setText("▶ Reproduzir")
                self.btn_play_pause.setStyleSheet(self._play_button_style(playing=False))
            if hasattr(self, "lbl_player_status"):
                self.lbl_player_status.setText("✔ Concluído")
                self.lbl_player_status.setStyleSheet("color: #3b82f6; font-weight: bold; font-size: 11px;")
        else:
            QMessageBox.warning(self, "Aviso da Thread", err_msg)

    # ------------------------------------------------------------------
    # Gravação
    # ------------------------------------------------------------------
    def _toggle_recording(self, checked: bool):
        if checked:
            try:
                self.record_file = open(self.temp_record_filename, "w", newline="", encoding="utf-8")
                self.record_writer = csv.writer(self.record_file)
                self.record_writer.writerow(["Timestamp", "ID", "DLC", "B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7"])
                self.record_start_time = time.time()
                self.is_recording = True

                # Conectar gravação ao processamento de frames
                self.can_thread.frame_received.connect(self._record_frame)

                old_txt = self.lbl_status.text().replace(" [REC]", "")
                self.lbl_status.setText(old_txt + " [REC]")
                self.record_timer.start(1000)
                self.btn_record.setText("Parar REC")
            except Exception as e:
                QMessageBox.critical(self, "Erro", f"Falha ao criar cache de gravação:\n{e}")
                self.btn_record.setChecked(False)
        else:
            self.is_recording = False
            self.record_timer.stop()

            try:
                self.can_thread.frame_received.disconnect(self._record_frame)
            except Exception:
                pass

            if self.record_file:
                self.record_file.close()
                self.record_file = None
                self.record_writer = None

            timestamp_str = QDateTime.currentDateTime().toString("yyyyMMdd_HHmmss")
            default_name = f"gravacao_can_{timestamp_str}.csv"
            text, ok = QInputDialog.getText(
                self, "Salvar Gravação", "Dê um nome para a sessão (CSV):",
                QLineEdit.EchoMode.Normal, default_name
            )

            if ok and text:
                if not text.endswith(".csv"):
                    text += ".csv"
                try:
                    if os.path.exists(text):
                        os.remove(text)
                    os.rename(self.temp_record_filename, text)
                    QMessageBox.information(self, "Salvo", f"Gravação salva como:\n{text}")
                except Exception as e:
                    QMessageBox.critical(self, "Erro", f"Não foi possível salvar o arquivo:\n{e}")
            else:
                try:
                    os.remove(self.temp_record_filename)
                except Exception:
                    pass

            self.btn_record.setText("⏺  Gravar")
            self.lbl_status.setText(self.lbl_status.text().replace(" ⏹ 00:00 [REC]", "").replace(" [REC]", ""))

    def _record_frame(self, can_id: int, frequency: float, payload: list):
        if self.is_recording and self.record_writer:
            self.record_writer.writerow([time.time(), f"{can_id:03X}", len(payload)] + [f"{b & 0xFF:02X}" for b in payload])

    def _update_record_time(self):
        if self.is_recording:
            elapsed = int(time.time() - self.record_start_time)
            mins, secs = divmod(elapsed, 60)
            # Remove tempo anterior e atualiza status
            base = re.sub(r' ⏹ \d+:\d+', '', self.lbl_status.text()).replace(" [REC]", "")
            self.lbl_status.setText(f"{base} ⏹ {mins:02d}:{secs:02d} [REC]")

    def closeEvent(self, event):
        if hasattr(self, "can_thread") and self.can_thread and self.can_thread.isRunning():
            self.can_thread.stop()
            self.can_thread.wait(500)
        super().closeEvent(event)


if __name__ == "__main__":
    try:
        myappid = "canweaver.v2.ai.reverseengineering"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

    app = QApplication(sys.argv)
    theme_manager.initialize(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
