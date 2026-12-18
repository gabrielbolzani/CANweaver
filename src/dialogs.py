"""
dialogs.py — Diálogos modais da aplicação

Contém:
  - AboutDialog: diálogo de créditos e verificação de atualizações.
  - ExportDialog: diálogo de exportação seletiva (.cwp, .md, .json).
  - BusDiscoveryDialog & BusScannerThread: auto-descoberta de velocidade CAN (Auto-Baudrate) e subida de interface.
  - ConnectionDialog: configuração de modo (Hardware Real / Simulado / Playback),
    interface, canal, bitrate e arquivo de playback.
  - CommentDialog: caixa de texto multilinhas para anotações.
    Enter confirma, Shift+Enter insere nova linha.
"""
from __future__ import annotations

import os
import sys
import re
import time
import subprocess
import urllib.request
import json
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QPoint
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QComboBox, QLineEdit, QPushButton,
    QLabel, QCheckBox, QFileDialog, QHBoxLayout, QVBoxLayout, QTextEdit,
    QProgressBar, QFrame, QMessageBox, QApplication, QSpinBox,
    QMenu, QWidget
)
from src.version import __version__
from src.theme import theme_manager


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sobre o CANweaver")
        self.resize(450, 250)
        
        layout = QVBoxLayout(self)
        
        lbl_title = QLabel(f"<h2>CANweaver v{__version__}</h2>")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        lbl_credits = QLabel(
            "<b>Autores:</b> Gabriel Bolzani & Gemini e Companhia<br><br>"
            "<b>Repositório:</b> <a href='https://github.com/gabrielbolzani/CANweaver' style='color: #3b82f6;'>https://github.com/gabrielbolzani/CANweaver</a>"
        )
        lbl_credits.setOpenExternalLinks(True)
        lbl_credits.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        lbl_license = QLabel(
            "<b>Licença:</b><br>"
            "É estritamente proibida a venda ou uso comercial deste software.<br>"
            "Qualquer modificação ou fork do código-fonte deve obrigatoriamente "
            "creditar os autores originais do projeto."
        )
        t = theme_manager.tokens
        lbl_license.setWordWrap(True)
        lbl_license.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_license.setStyleSheet(
            f"color: {t['text_secondary']}; font-size: 13px; margin-top: 15px; border-top: 1px solid {t['border']}; padding-top: 10px;"
        )
        
        self.btn_update = QPushButton("Verificar Atualizações")
        self.btn_update.clicked.connect(self._check_updates)
        self.btn_update.setStyleSheet(f"background-color: {t['accent']}; color: white; padding: 6px; border-radius: 4px;")
        
        btn_ok = QPushButton("Fechar")
        btn_ok.clicked.connect(self.accept)
        btn_ok.setStyleSheet(
            f"background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; padding: 6px; border-radius: 4px; min-width: 80px;"
        )
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_update)
        btn_layout.addWidget(btn_ok)
        btn_layout.addStretch()
        
        layout.addWidget(lbl_title)
        layout.addWidget(lbl_credits)
        layout.addWidget(lbl_license)
        layout.addLayout(btn_layout)

    def _check_updates(self):
        self.btn_update.setText("Verificando...")
        self.btn_update.setEnabled(False)
        QApplication.processEvents()

        try:
            req = urllib.request.Request(
                "https://api.github.com/repos/gabrielbolzani/CANweaver/releases/latest",
                headers={"User-Agent": "CANweaver-App"}
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode())
                latest_tag = data.get("tag_name", "")
                
                def parse_ver(v):
                    return [int(x) for x in v.replace('v', '').split('.') if x.isdigit()]
                
                cur_v = parse_ver(f"v{__version__}")
                lat_v = parse_ver(latest_tag)
                
                while len(cur_v) < len(lat_v): cur_v.append(0)
                while len(lat_v) < len(cur_v): lat_v.append(0)
                
                if lat_v > cur_v:
                    url = data.get("html_url", "https://github.com/gabrielbolzani/CANweaver/releases")
                    msg = QMessageBox(self)
                    msg.setWindowTitle("Nova Versão Disponível!")
                    msg.setText(f"A versão <b>{latest_tag}</b> está disponível no GitHub.<br><br><a href='{url}'>Clique aqui para baixar</a>")
                    msg.setTextFormat(Qt.TextFormat.RichText)
                    msg.setOpenExternalLinks(True)
                    msg.exec()
                else:
                    QMessageBox.information(self, "Atualizado", f"Você já está na versão mais recente (v{__version__}).")
                    
        except urllib.error.HTTPError as e:
            if e.code == 404:
                QMessageBox.information(self, "Aviso", "Nenhuma release foi publicada neste repositório ainda.")
            else:
                QMessageBox.warning(self, "Erro", f"Erro de rede ao verificar atualizações:\n{e}")
        except Exception as e:
            QMessageBox.warning(self, "Erro", f"Não foi possível verificar atualizações:\n{e}")
        finally:
            self.btn_update.setText("Verificar Atualizações")
            self.btn_update.setEnabled(True)


class ExportDialog(QDialog):
    def __init__(self, parent=None, default_name="MeuProjeto"):
        super().__init__(parent)
        self.setWindowTitle("Salvar Projeto Como...")
        self.resize(380, 260)

        layout = QVBoxLayout(self)

        name_layout = QHBoxLayout()
        name_layout.addWidget(QLabel("Nome do arquivo:"))
        self.txt_name = QLineEdit(default_name)
        name_layout.addWidget(self.txt_name)
        layout.addLayout(name_layout)

        layout.addWidget(QLabel("Selecione o que incluir:"))

        self.chk_annotations = QCheckBox("Anotações e Documentação (.md)")
        self.chk_annotations.setChecked(True)

        self.chk_transmit = QCheckBox("Tarefas Cíclicas de Transmissão (.json)")
        self.chk_transmit.setChecked(True)

        self.chk_dashboard = QCheckBox("Layout do Dashboard/Widgets (.json)")
        self.chk_dashboard.setChecked(True)

        for chk in (self.chk_annotations, self.chk_transmit, self.chk_dashboard):
            chk.stateChanged.connect(self._update_btn_label)

        layout.addWidget(self.chk_annotations)
        layout.addWidget(self.chk_transmit)
        layout.addWidget(self.chk_dashboard)

        self.lbl_hint = QLabel()
        self.lbl_hint.setStyleSheet(f"color: {theme_manager.color('text_secondary')}; font-size: 11px;")
        layout.addWidget(self.lbl_hint)

        btn_layout = QHBoxLayout()
        self.btn_ok = QPushButton("Salvar Como...")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_ok)
        btn_layout.addWidget(btn_cancel)

        layout.addStretch()
        layout.addLayout(btn_layout)

        self._update_btn_label()

    def _update_btn_label(self):
        sel = self.get_selection()
        checked = [k for k, v in sel.items() if v]
        ext_map = {"annotations": ".md", "transmit": ".json", "dashboard": ".json"}
        if len(checked) == 1:
            ext = ext_map[checked[0]]
            self.lbl_hint.setText(f"Apenas 1 item selecionado — será salvo diretamente como {ext}")
        else:
            self.lbl_hint.setText("Múltiplos itens — serão compactados em .cwp")

    def get_selection(self):
        return {
            "annotations": self.chk_annotations.isChecked(),
            "transmit": self.chk_transmit.isChecked(),
            "dashboard": self.chk_dashboard.isChecked()
        }

    def get_name(self):
        return self.txt_name.text().strip() or "MeuProjeto"


def get_available_can_interfaces() -> list[str]:
    """Detecta interfaces CAN físicas e virtuais no Linux (via /sys/class/net)."""
    if sys.platform == "win32":
        return []
    interfaces = []
    try:
        import glob
        for p in sorted(glob.glob("/sys/class/net/*")):
            name = os.path.basename(p)
            type_path = os.path.join(p, "type")
            try:
                if os.path.exists(type_path):
                    with open(type_path, "r") as f:
                        # 280 = ARPHRD_CAN
                        if f.read().strip() == "280":
                            interfaces.append(name)
                elif name.startswith("can") or name.startswith("vcan"):
                    interfaces.append(name)
            except Exception:
                if name.startswith("can") or name.startswith("vcan"):
                    interfaces.append(name)
    except Exception:
        pass
    if not interfaces:
        interfaces = ["can0"]
    return interfaces


def get_can_interface_status(iface: str) -> dict:
    """Obtém status detalhado da interface (UP/DOWN, bitrate atual, etc.)."""
    result = {"name": iface, "state": "UNKNOWN", "bitrate": None, "details": ""}
    if sys.platform == "win32":
        return result
    iface = iface.strip()
    if not iface:
        return result
    try:
        res = subprocess.run(["ip", "-details", "link", "show", iface], capture_output=True, text=True, timeout=2)
        if res.returncode == 0:
            out = res.stdout
            result["details"] = out
            if "state UP" in out:
                result["state"] = "UP"
            elif "state DOWN" in out:
                result["state"] = "DOWN"
            m = re.search(r"bitrate\s+(\d+)", out)
            if m:
                result["bitrate"] = int(m.group(1))
        else:
            result["details"] = res.stderr.strip()
    except Exception as e:
        result["details"] = str(e)
    return result


def run_privileged_command(cmd: list[str]) -> tuple[bool, str]:
    """
    Executa comando com privilégios administrativos no Linux.
    Tenta diretamente -> com sudo -n -> com pkexec (interface gráfica de senha polkit).
    Retorna (sucesso: bool, mensagem_ou_erro: str).
    """
    if sys.platform == "win32":
        return True, "Ambiente Windows"

    # 1. Tentar diretamente (caso o usuário tenha CAP_NET_ADMIN ou já seja root)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            return True, res.stdout.strip()
    except Exception:
        pass

    # 2. Tentar com sudo -n (se configurado sem senha no sudoers)
    try:
        res = subprocess.run(["sudo", "-n"] + cmd, capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            return True, res.stdout.strip()
    except Exception:
        pass

    # 3. Tentar com pkexec (interface gráfica nativa do Polkit no Linux para pedir senha de root)
    pkexec_path = "/usr/bin/pkexec"
    if os.path.exists(pkexec_path) and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        try:
            res = subprocess.run([pkexec_path] + cmd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                return True, res.stdout.strip()
            err_msg = res.stderr.strip() or res.stdout.strip()
            return False, f"pkexec falhou (código {res.returncode}): {err_msg}"
        except subprocess.TimeoutExpired:
            return False, "Tempo limite excedido na autenticação do sistema."
        except Exception as e:
            return False, f"Erro ao executar via pkexec: {e}"

    return False, "Permissão negada. É necessário privilégios de root (sudo)."


def build_socketcan_shell_command(
    channel: str,
    bitrate: int,
    listen_only: bool = False,
    restart_ms: int = 100,
    loopback: bool = False,
    sample_point: float | None = None
) -> str:
    """Monta a string do comando shell para iniciar a interface no terminal."""
    ch = channel.strip() or "can0"
    parts = [f"sudo ip link set {ch} down &&", f"sudo ip link set {ch} up type can bitrate {bitrate}"]
    if restart_ms > 0:
        parts.append(f"restart-ms {restart_ms}")
    if listen_only:
        parts.append("listen-only on")
    if loopback:
        parts.append("loopback on")
    if sample_point and 0.0 < sample_point < 1.0:
        parts.append(f"sample-point {sample_point}")
    return " ".join(parts)


def bring_up_socketcan(
    channel: str,
    bitrate: int,
    listen_only: bool = False,
    restart_ms: int = 0,
    loopback: bool = False,
    sample_point: float | None = None
) -> tuple[bool, str]:
    """
    Configura e sobe a interface SocketCAN no Linux (ip link set ...).
    Executa a sequência em uma única invocação para solicitar autorização administrativa
    (pkexec/polkit) apenas UMA vez, em vez de disparar múltiplos pop-ups de senha.
    Faz fallback automático sem 'restart-ms' para drivers que não o suportam (ex: gs_usb / candleLight).
    Retorna (sucesso: bool, mensagem: str).
    """
    if sys.platform == "win32":
        return True, "Ambiente Windows (configuração via driver nativo)"

    channel = channel.strip() or "can0"

    # Interfaces virtuais (vcan) não aceitam bitrate/type can — basta subir
    if channel.startswith("vcan"):
        ok, out = run_privileged_command(["ip", "link", "set", channel, "up"])
        if ok:
            return True, f"Interface virtual {channel} iniciada com sucesso!"
        return False, f"Não foi possível subir {channel}: {out}"

    # Montar parâmetros de configuração CAN (sem e com restart-ms)
    base_opts = ["type can", f"bitrate {bitrate}"]
    if listen_only:
        base_opts.append("listen-only on")
    if loopback:
        base_opts.append("loopback on")
    if sample_point and 0.0 < sample_point < 1.0:
        base_opts.append(f"sample-point {sample_point}")

    base_opts_str = " ".join(base_opts)

    if restart_ms > 0:
        opts_with_restart = " ".join(base_opts + [f"restart-ms {restart_ms}"])
        # Tenta com restart-ms; se o driver não suportar (ex: gs_usb/candleLight), aplica sem restart-ms
        cfg_cmd = f"(ip link set {channel} {opts_with_restart} 2>/dev/null || ip link set {channel} {base_opts_str})"
    else:
        cfg_cmd = f"ip link set {channel} {base_opts_str}"

    # 1 comando subshell combinado: derruba interface (caso ativa) -> aplica bitrate/opções -> sobe
    combined_cmd = f"ip link set {channel} down 2>/dev/null; {cfg_cmd} && ip link set {channel} up"
    ok, out = run_privileged_command(["sh", "-c", combined_cmd])

    if ok:
        return True, f"Interface {channel} iniciada com sucesso a {bitrate} bps!"
    return False, f"Não foi possível subir {channel}: {out}"


def take_down_socketcan(channel: str) -> tuple[bool, str]:
    """Derruba a interface SocketCAN (ip link set <channel> down)."""
    if sys.platform == "win32":
        return True, "Ambiente Windows"
    channel = channel.strip() or "can0"
    ok, out = run_privileged_command(["ip", "link", "set", channel, "down"])
    if ok:
        return True, f"Interface {channel} parada com sucesso (DOWN)."
    return False, f"Falha ao parar {channel}: {out}"


def create_vcan_interface(channel: str = "vcan0") -> tuple[bool, str]:
    """Cria e sobe uma interface virtual CAN (vcan) no Linux para testes."""
    if sys.platform == "win32":
        return False, "Interfaces vcan só existem no Linux"
    channel = channel.strip() or "vcan0"
    # Executa modprobe, add e up em uma única chamada
    combined_cmd = f"modprobe vcan 2>/dev/null; ip link add dev {channel} type vcan 2>/dev/null; ip link set {channel} up"
    ok, out = run_privileged_command(["sh", "-c", combined_cmd])
    if ok:
        return True, f"Interface virtual {channel} criada e ativa com sucesso!"
    return False, f"Erro ao criar {channel}: {out}"


class BusScannerThread(QThread):
    progress_updated = pyqtSignal(int, int, int, str)
    log_message = pyqtSignal(str)
    baudrate_found = pyqtSignal(int, int, list)
    scan_finished = pyqtSignal(bool, int, str)

    CANDIDATE_BITRATES = [
        500000, 250000, 125000, 1000000, 100000, 50000, 20000, 33333, 83333, 10000
    ]

    def __init__(self, interface="socketcan", channel="can0", auto_up=True, listen_only=True, timeout_per_rate=1.5):
        super().__init__()
        self.interface = interface
        self.channel = channel
        self.auto_up = auto_up
        self.listen_only = listen_only
        self.timeout_per_rate = timeout_per_rate
        self.running = True

    def stop(self):
        self.running = False

    def run(self):
        total = len(self.CANDIDATE_BITRATES)
        self.log_message.emit(f"Iniciando varredura na interface '{self.interface}' (canal: {self.channel})...")

        for idx, rate in enumerate(self.CANDIDATE_BITRATES):
            if not self.running:
                self.scan_finished.emit(False, 0, "Varredura interrompida pelo usuário.")
                return

            rate_kbps = rate / 1000.0
            self.progress_updated.emit(idx + 1, total, rate, f"Testando {rate_kbps:.1f} kbps ({rate} bps)...")
            self.log_message.emit(f"\n[{idx+1}/{total}] Testando {rate_kbps:.1f} kbps ({rate} bps)...")

            if self.interface == "socketcan" and self.auto_up:
                ok, up_msg = bring_up_socketcan(self.channel, rate, self.listen_only)
                self.log_message.emit(f"   ↳ {up_msg}")

            bus = None
            try:
                import can
                bus = can.Bus(
                    interface=self.interface,
                    channel=self.channel,
                    bitrate=rate,
                    receive_own_messages=False
                )
            except Exception as e:
                self.log_message.emit(f"   [FALHA] Falha ao inicializar can.Bus: {e}")
                continue

            frames_count = 0
            unique_ids = set()
            start_t = time.time()

            try:
                while (time.time() - start_t < self.timeout_per_rate) and self.running:
                    msg = bus.recv(timeout=0.1)
                    if msg is not None:
                        if getattr(msg, "is_error_frame", False):
                            continue
                        if msg.arbitration_id is not None:
                            frames_count += 1
                            unique_ids.add(f"0x{msg.arbitration_id:03X}")
                            if frames_count >= 2:
                                break
            except Exception as e:
                self.log_message.emit(f"   [AVISO] Erro ao receber frames: {e}")
            finally:
                try:
                    bus.shutdown()
                except Exception:
                    pass

            if frames_count > 0:
                id_sample = list(unique_ids)[:6]
                self.log_message.emit(
                    f"   [OK] SUCESSO! {frames_count} frame(s) válido(s) capturado(s) a {rate_kbps:.1f} kbps!"
                )
                self.log_message.emit(f"   ↳ IDs detectados: {', '.join(id_sample)}")
                self.baudrate_found.emit(rate, frames_count, id_sample)
                self.scan_finished.emit(True, rate, f"Barramento encontrado: {rate_kbps:.1f} kbps ({rate} bps)")
                return
            else:
                self.log_message.emit(f"   ↳ Nenhum frame detectado nesta velocidade.")

        if self.running:
            self.scan_finished.emit(False, 0, "Varredura concluída. Nenhum frame CAN detectado nas velocidades testadas.")


class BusDiscoveryDialog(QDialog):
    """Diálogo para auto-descoberta de velocidade (Auto-Baudrate) e subida de barramento."""

    def __init__(self, parent=None, initial_interface="socketcan", initial_channel="can0"):
        super().__init__(parent)
        self.setWindowTitle("Descobrir Barramento CAN (Auto-Baudrate)")
        self.resize(520, 500)

        self.scanner_thread = None
        self.detected_bitrate = None

        layout = QVBoxLayout(self)

        t = theme_manager.tokens
        # Form de configuração
        form_frame = QFrame()
        form_frame.setStyleSheet(f"background-color: {t['bg_elevated']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 6px;")
        form = QFormLayout(form_frame)

        self.cb_interface = QComboBox()
        self.cb_interface.addItems(["socketcan", "slcan", "vector", "virtual", "ixxat", "pcan"])
        idx_iface = self.cb_interface.findText(initial_interface)
        if idx_iface >= 0:
            self.cb_interface.setCurrentIndex(idx_iface)

        self.txt_channel = QLineEdit(initial_channel or "can0")
        self.txt_channel.setPlaceholderText("ex: can0, COM3, /dev/ttyUSB0")

        self.chk_auto_up = QCheckBox("Subir interface automaticamente no Linux (ip link set up)")
        self.chk_auto_up.setChecked(True)

        self.chk_listen_only = QCheckBox("Modo Somente Escuta / Listen-Only (seguro para veículos)")
        self.chk_listen_only.setChecked(True)

        form.addRow("Interface:", self.cb_interface)
        form.addRow("Canal/Porta:", self.txt_channel)
        form.addRow("", self.chk_auto_up)
        form.addRow("", self.chk_listen_only)
        layout.addWidget(form_frame)

        # Painel de Status e Progresso
        status_frame = QFrame()
        status_frame.setStyleSheet(f"background-color: {t['bg_panel']}; border: 1px solid {t['border']}; border-radius: 6px; padding: 8px;")
        status_layout = QVBoxLayout(status_frame)
        status_layout.setSpacing(6)

        self.lbl_status = QLabel("Pronto para iniciar a descoberta de velocidade.")
        self.lbl_status.setStyleSheet(f"font-weight: bold; color: {t['text_primary']};")

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {t['accent']}; border-radius: 4px; }}")

        status_layout.addWidget(self.lbl_status)
        status_layout.addWidget(self.progress_bar)
        layout.addWidget(status_frame)

        # Console de Logs
        layout.addWidget(QLabel("Log de Varredura:"))
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet(
            f"QTextEdit {{ background-color: {t['bg_surface']}; color: {t['text_secondary']}; border: 1px solid {t['border']};"
            f" font-family: monospace; font-size: 11px; border-radius: 4px; }}"
        )
        layout.addWidget(self.txt_log, 1)

        # Botões de Ação
        btn_layout = QHBoxLayout()
        self.btn_start = QPushButton("Iniciar Busca")
        self.btn_start.setStyleSheet(f"background-color: {t['accent']}; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        self.btn_start.clicked.connect(self._start_scan)

        self.btn_stop = QPushButton("Parar")
        self.btn_stop.setEnabled(False)
        self.btn_stop.setStyleSheet("background-color: #ef4444; color: white; padding: 8px 16px; border-radius: 4px;")
        self.btn_stop.clicked.connect(self._stop_scan)

        self.btn_apply = QPushButton("Conectar nesta Velocidade")
        self.btn_apply.setEnabled(False)
        self.btn_apply.setStyleSheet(f"background-color: {t['success']}; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold;")
        self.btn_apply.clicked.connect(self.accept)

        self.btn_close = QPushButton("Fechar")
        self.btn_close.setStyleSheet(
            f"background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; padding: 8px 16px; border-radius: 4px;"
        )
        self.btn_close.clicked.connect(self.reject)

        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_stop)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_apply)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

    def _start_scan(self):
        self.detected_bitrate = None
        self.txt_log.clear()
        self.progress_bar.setValue(0)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.btn_apply.setEnabled(False)
        self.lbl_status.setText("Iniciando varredura...")
        self.lbl_status.setStyleSheet("font-weight: bold; color: #3b82f6;")

        iface = self.cb_interface.currentText()
        chan = self.txt_channel.text().strip() or "can0"
        auto_up = self.chk_auto_up.isChecked()
        listen_only = self.chk_listen_only.isChecked()

        self.scanner_thread = BusScannerThread(
            interface=iface,
            channel=chan,
            auto_up=auto_up,
            listen_only=listen_only,
            timeout_per_rate=1.5
        )
        self.scanner_thread.progress_updated.connect(self._on_progress)
        self.scanner_thread.log_message.connect(self._on_log)
        self.scanner_thread.baudrate_found.connect(self._on_baudrate_found)
        self.scanner_thread.scan_finished.connect(self._on_finished)
        self.scanner_thread.start()

    def _stop_scan(self):
        if self.scanner_thread and self.scanner_thread.isRunning():
            self.scanner_thread.stop()
            self._on_log("\n[AVISO] Solicitada interrupção da busca...")

    def _on_progress(self, current, total, bitrate, msg):
        pct = int((current / total) * 100)
        self.progress_bar.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_log(self, text):
        self.txt_log.append(text)
        self.txt_log.verticalScrollBar().setValue(self.txt_log.verticalScrollBar().maximum())

    def _on_baudrate_found(self, bitrate, count, sample_ids):
        self.detected_bitrate = bitrate
        rate_kbps = bitrate / 1000.0
        self.lbl_status.setText(f"Sucesso! {rate_kbps:.1f} kbps detectado ({count} frames)")
        self.lbl_status.setStyleSheet("font-weight: bold; color: #10b981;")
        self.progress_bar.setValue(100)
        self.btn_apply.setEnabled(True)

    def _on_finished(self, success, bitrate, msg):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        if not success and not self.detected_bitrate:
            self.lbl_status.setText(msg)
            self.lbl_status.setStyleSheet("font-weight: bold; color: #f59e0b;")

    def closeEvent(self, event):
        self._stop_scan()
        if self.scanner_thread:
            self.scanner_thread.wait(1000)
        super().closeEvent(event)

    def reject(self):
        self._stop_scan()
        if self.scanner_thread:
            self.scanner_thread.wait(1000)
        super().reject()

    def get_config(self):
        if not self.detected_bitrate:
            return None
        return {
            "mode": "HARDWARE",
            "interface": self.cb_interface.currentText(),
            "channel": self.txt_channel.text().strip() or "can0",
            "bitrate": self.detected_bitrate,
            "playback_file": "",
            "playback_transmit": False,
            "playback_loop": False
        }


class SocketCANConfigDialog(QDialog):
    """
    Diálogo para configurar e iniciar interfaces CAN nativas no Linux (SocketCAN),
    como can0, can1, vcan0, etc. Permite definir bitrate, recuperação de bus-off,
    listen-only, loopback, derrubar e subir a interface diretamente da GUI.
    """
    def __init__(self, parent=None, initial_channel: str = "can0", initial_bitrate: int = 500000):
        super().__init__(parent)
        self.setWindowTitle("⚡ Iniciar e Configurar Interface SocketCAN (Linux)")
        self.resize(540, 500)

        self.current_channel = initial_channel.strip() or "can0"
        self.current_bitrate = initial_bitrate

        self._build_ui()
        self._refresh_interface_list()
        self._update_command_preview()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        t = theme_manager.tokens
        # Cabeçalho explicativo
        lbl_info = QLabel(
            "<b>Gerenciador de Interfaces SocketCAN (Linux)</b><br>"
            f"<span style='color: {t['text_secondary']}; font-size: 11px;'>"
            "Configure e inicie a interface de rede CAN no sistema operacional (equivalente ao "
            "<code>sudo ip link set canX up type can bitrate ...</code>).</span>"
        )
        lbl_info.setWordWrap(True)
        layout.addWidget(lbl_info)

        form = QFormLayout()
        form.setSpacing(10)

        # 1. Interface
        iface_layout = QHBoxLayout()
        self.cb_iface = QComboBox()
        self.cb_iface.setEditable(True)
        self.cb_iface.setToolTip("Nome da interface CAN no Linux (ex: can0, can1, vcan0)")
        self.cb_iface.currentTextChanged.connect(self._on_iface_changed)

        self.btn_refresh = QPushButton("🔄 Atualizar")
        self.btn_refresh.setToolTip("Re-escanear interfaces CAN conectadas no sistema (/sys/class/net)")
        self.btn_refresh.clicked.connect(self._refresh_interface_list)

        self.lbl_status_badge = QLabel("⚪ Verificando...")
        self.lbl_status_badge.setStyleSheet(
            f"font-weight: bold; padding: 3px 8px; border-radius: 4px; background-color: {t['bg_subtle']}; color: {t['text_secondary']}; font-size: 11px;"
        )

        iface_layout.addWidget(self.cb_iface, 1)
        iface_layout.addWidget(self.btn_refresh)
        iface_layout.addWidget(self.lbl_status_badge)
        form.addRow("Interface CAN:", iface_layout)

        # 2. Bitrate
        self.cb_bitrate = QComboBox()
        self.cb_bitrate.setEditable(True)
        self.cb_bitrate.addItems(["500000", "250000", "125000", "1000000", "100000", "50000", "20000", "33333", "83333", "10000"])
        self.cb_bitrate.setCurrentText(str(self.current_bitrate))
        self.cb_bitrate.currentTextChanged.connect(self._update_command_preview)
        form.addRow("Velocidade (bps):", self.cb_bitrate)

        # 3. Restart-ms
        self.sb_restart_ms = QSpinBox()
        self.sb_restart_ms.setRange(0, 10000)
        self.sb_restart_ms.setValue(0)
        self.sb_restart_ms.setSuffix(" ms")
        self.sb_restart_ms.setToolTip(
            "Recuperação automática de Bus-Off. 0 = desativado (recomendado para candleLight / gs_usb, que não suporta restart-ms). "
            "Outros drivers costumam usar 100 ms."
        )
        self.sb_restart_ms.valueChanged.connect(self._update_command_preview)
        form.addRow("Auto Restart (Bus-Off):", self.sb_restart_ms)

        # 4. Opções Adicionais
        opts_layout = QHBoxLayout()
        self.chk_listen_only = QCheckBox("Somente Escuta (Listen-Only)")
        self.chk_listen_only.setToolTip("Modo passivo: não envia ACK nem transmite frames")
        self.chk_listen_only.stateChanged.connect(self._update_command_preview)

        self.chk_loopback = QCheckBox("Loopback Interno")
        self.chk_loopback.setToolTip("Recebe de volta localmente os frames que transmitir")
        self.chk_loopback.stateChanged.connect(self._update_command_preview)

        opts_layout.addWidget(self.chk_listen_only)
        opts_layout.addWidget(self.chk_loopback)
        form.addRow("Modos:", opts_layout)

        # 5. Sample-point (opcional)
        self.txt_sample_point = QLineEdit()
        self.txt_sample_point.setPlaceholderText("ex: 0.875 (opcional)")
        self.txt_sample_point.textChanged.connect(self._update_command_preview)
        form.addRow("Sample Point:", self.txt_sample_point)

        layout.addLayout(form)

        # 6. Prévia do comando
        lbl_cmd_title = QLabel("Comando Shell Gerado:")
        lbl_cmd_title.setStyleSheet(f"font-weight: bold; color: {t['text_secondary']}; font-size: 11px; margin-top: 6px;")
        layout.addWidget(lbl_cmd_title)

        cmd_box = QHBoxLayout()
        self.txt_cmd_preview = QLineEdit()
        self.txt_cmd_preview.setReadOnly(True)
        self.txt_cmd_preview.setStyleSheet(
            f"QLineEdit {{ background-color: {t['bg_input']}; color: {t['accent_text']}; font-family: monospace; "
            f"border: 1px solid {t['border_strong']}; border-radius: 4px; padding: 6px; font-size: 11px; }}"
        )
        self.btn_copy_cmd = QPushButton("📋 Copiar")
        self.btn_copy_cmd.setToolTip("Copiar comando para executar manualmente no terminal")
        self.btn_copy_cmd.setStyleSheet(
            f"background-color: {t['bg_subtle']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; padding: 6px 12px; border-radius: 4px; font-weight: bold;"
        )
        self.btn_copy_cmd.clicked.connect(self._copy_command)

        cmd_box.addWidget(self.txt_cmd_preview, 1)
        cmd_box.addWidget(self.btn_copy_cmd)
        layout.addLayout(cmd_box)

        # 7. Botões de ação direta
        actions_layout = QHBoxLayout()
        self.btn_up = QPushButton("🟢 Iniciar Interface (UP)")
        self.btn_up.setStyleSheet(
            "QPushButton { background-color: #059669; color: white; padding: 8px 16px; border-radius: 4px; font-weight: bold; font-size: 12px; } "
            "QPushButton:hover { background-color: #10b981; } QPushButton:pressed { background-color: #047857; }"
        )
        self.btn_up.clicked.connect(self._bring_up_interface)

        self.btn_down = QPushButton("🔴 Parar Interface (DOWN)")
        self.btn_down.setStyleSheet(
            "QPushButton { background-color: #dc2626; color: white; padding: 8px 14px; border-radius: 4px; font-weight: bold; font-size: 12px; } "
            "QPushButton:hover { background-color: #ef4444; } QPushButton:pressed { background-color: #b91c1c; }"
        )
        self.btn_down.clicked.connect(self._take_down_interface)

        self.btn_vcan = QPushButton("➕ Criar vcan0 Virtual")
        self.btn_vcan.setToolTip("Cria e inicia uma interface virtual (vcan0) para testes no Linux")
        self.btn_vcan.setStyleSheet(
            f"background-color: {t['bg_subtle']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; padding: 8px 12px; border-radius: 4px;"
        )
        self.btn_vcan.clicked.connect(self._create_vcan)

        actions_layout.addWidget(self.btn_up, 2)
        actions_layout.addWidget(self.btn_down, 1)
        actions_layout.addWidget(self.btn_vcan, 1)
        layout.addLayout(actions_layout)

        # 8. Feedback de execução
        self.lbl_exec_result = QLabel("")
        self.lbl_exec_result.setWordWrap(True)
        self.lbl_exec_result.setStyleSheet("font-size: 11px; margin-top: 4px;")
        layout.addWidget(self.lbl_exec_result)

        layout.addStretch()

        # 9. Botões de Diálogo
        bottom_box = QHBoxLayout()
        bottom_box.addStretch()
        self.btn_apply = QPushButton("Aplicar e Usar na Conexão")
        self.btn_apply.setStyleSheet("background-color: #2563eb; color: white; padding: 8px 18px; border-radius: 4px; font-weight: bold;")
        self.btn_apply.clicked.connect(self.accept)

        self.btn_close = QPushButton("Fechar")
        self.btn_close.clicked.connect(self.reject)

        bottom_box.addWidget(self.btn_apply)
        bottom_box.addWidget(self.btn_close)
        layout.addLayout(bottom_box)

    def _refresh_interface_list(self):
        detected = get_available_can_interfaces()
        current = self.cb_iface.currentText().strip() or self.current_channel
        self.cb_iface.blockSignals(True)
        self.cb_iface.clear()
        for iface in detected:
            self.cb_iface.addItem(iface)
        if current and self.cb_iface.findText(current) < 0:
            self.cb_iface.addItem(current)
        self.cb_iface.setCurrentText(current if current else (detected[0] if detected else "can0"))
        self.cb_iface.blockSignals(False)
        self._on_iface_changed()

    def _on_iface_changed(self):
        iface = self.cb_iface.currentText().strip()
        status = get_can_interface_status(iface)
        t = theme_manager.tokens
        if status.get("state") == "UP":
            br_str = f" @ {status['bitrate']} bps" if status.get("bitrate") else ""
            self.lbl_status_badge.setText(f"🟢 ATIVA (UP){br_str}")
            self.lbl_status_badge.setStyleSheet(
                f"font-weight: bold; padding: 3px 8px; border-radius: 4px; background-color: {t['success_bg']}; color: {t['success_text']}; font-size: 11px;"
            )
            if status.get("bitrate"):
                idx = self.cb_bitrate.findText(str(status["bitrate"]))
                if idx >= 0:
                    self.cb_bitrate.blockSignals(True)
                    self.cb_bitrate.setCurrentIndex(idx)
                    self.cb_bitrate.blockSignals(False)
        elif status.get("state") == "DOWN":
            self.lbl_status_badge.setText("⚪ INATIVA (DOWN)")
            self.lbl_status_badge.setStyleSheet(
                f"font-weight: bold; padding: 3px 8px; border-radius: 4px; background-color: {t['warning_bg']}; color: {t['warning_text']}; font-size: 11px;"
            )
        else:
            self.lbl_status_badge.setText("⚪ NÃO ENCONTRADA")
            self.lbl_status_badge.setStyleSheet(
                f"font-weight: bold; padding: 3px 8px; border-radius: 4px; background-color: {t['bg_subtle']}; color: {t['text_secondary']}; font-size: 11px;"
            )
        self._update_command_preview()

    def _get_current_params(self):
        ch = self.cb_iface.currentText().strip() or "can0"
        try:
            br = int(self.cb_bitrate.currentText().strip())
        except ValueError:
            br = 500000
        restart_ms = self.sb_restart_ms.value()
        listen_only = self.chk_listen_only.isChecked()
        loopback = self.chk_loopback.isChecked()
        sample_point = None
        sp_text = self.txt_sample_point.text().strip()
        if sp_text:
            try:
                sample_point = float(sp_text)
            except ValueError:
                pass
        return ch, br, listen_only, restart_ms, loopback, sample_point

    def _update_command_preview(self):
        ch, br, listen_only, restart_ms, loopback, sample_point = self._get_current_params()
        cmd = build_socketcan_shell_command(ch, br, listen_only, restart_ms, loopback, sample_point)
        self.txt_cmd_preview.setText(cmd)

    def _copy_command(self):
        cmd = self.txt_cmd_preview.text().strip()
        QApplication.clipboard().setText(cmd)
        self.btn_copy_cmd.setText("✓ Copiado!")
        QTimer.singleShot(1500, lambda: self.btn_copy_cmd.setText("📋 Copiar"))

    def _bring_up_interface(self):
        ch, br, listen_only, restart_ms, loopback, sample_point = self._get_current_params()
        self.lbl_exec_result.setText("Configurando e iniciando interface...")
        self.lbl_exec_result.setStyleSheet("color: #38bdf8;")
        QApplication.processEvents()

        ok, msg = bring_up_socketcan(ch, br, listen_only, restart_ms, loopback, sample_point)
        if ok:
            self.lbl_exec_result.setText(f"✓ {msg}")
            self.lbl_exec_result.setStyleSheet("color: #10b981; font-weight: bold;")
        else:
            self.lbl_exec_result.setText(f"⚠ {msg}\nSe preferir, clique em 'Copiar' e execute o comando no terminal com sudo.")
            self.lbl_exec_result.setStyleSheet("color: #f87171;")

        self._on_iface_changed()

    def _take_down_interface(self):
        ch = self.cb_iface.currentText().strip() or "can0"
        self.lbl_exec_result.setText(f"Derrubando interface {ch}...")
        self.lbl_exec_result.setStyleSheet("color: #38bdf8;")
        QApplication.processEvents()

        ok, msg = take_down_socketcan(ch)
        if ok:
            self.lbl_exec_result.setText(f"✓ {msg}")
            self.lbl_exec_result.setStyleSheet("color: #10b981; font-weight: bold;")
        else:
            self.lbl_exec_result.setText(f"⚠ {msg}")
            self.lbl_exec_result.setStyleSheet("color: #f87171;")

        self._on_iface_changed()

    def _create_vcan(self):
        self.lbl_exec_result.setText("Criando interface virtual vcan0...")
        self.lbl_exec_result.setStyleSheet("color: #38bdf8;")
        QApplication.processEvents()

        ok, msg = create_vcan_interface("vcan0")
        if ok:
            self.lbl_exec_result.setText(f"✓ {msg}")
            self.lbl_exec_result.setStyleSheet("color: #10b981; font-weight: bold;")
            self._refresh_interface_list()
            self.cb_iface.setCurrentText("vcan0")
        else:
            self.lbl_exec_result.setText(f"⚠ {msg}")
            self.lbl_exec_result.setStyleSheet("color: #f87171;")

    def get_config(self) -> dict:
        ch, br, _, _, _, _ = self._get_current_params()
        return {"channel": ch, "bitrate": br}


class InterfaceComboBox(QComboBox):
    """QComboBox com rótulos amigáveis que também aceita chaves técnicas ('socketcan', 'slcan', etc.)."""

    def current_key(self) -> str:
        data = self.currentData()
        return str(data) if data else self.currentText()

    def findText(self, text: str, flags=Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchCaseSensitive) -> int:
        idx = super().findText(text, flags)
        if idx >= 0:
            return idx
        return self.findData(text)

    def setCurrentText(self, text: str) -> None:
        idx = self.findData(text)
        if idx >= 0:
            self.setCurrentIndex(idx)
            return
        super().setCurrentText(text)


class ConnectionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Conectar Dispositivo CAN")
        self.resize(520, 440)

        is_win = (sys.platform == "win32")
        self.mode = "HARDWARE"
        self.interface = "gs_usb" if is_win else "socketcan"
        self.channel = "0" if is_win else "can0"
        self.bitrate = 500000
        self.playback_file = ""
        self.playback_transmit = False

        # No Linux, detecta automaticamente a interface CAN já ativa (UP) se existir
        initial_active_bitrate = None
        if not is_win:
            detected_cans = get_available_can_interfaces()
            chosen_can = detected_cans[0] if detected_cans else "can0"
            for iface_name in detected_cans:
                st = get_can_interface_status(iface_name)
                if st.get("state") == "UP":
                    chosen_can = iface_name
                    initial_active_bitrate = st.get("bitrate")
                    break
            self.channel = chosen_can
            if initial_active_bitrate:
                self.bitrate = initial_active_bitrate

        self.layout = QFormLayout(self)
        self.layout.setSpacing(8)

        self.cb_mode = QComboBox()
        self.cb_mode.addItems(["Hardware Real", "Simulado", "Playback"])
        self.cb_mode.currentIndexChanged.connect(self.on_mode_change)

        self.cb_interface = InterfaceComboBox()
        if is_win:
            iface_entries = [
                ("gs_usb", "⭐ gs_usb — Principal no Windows (candleLight / CANable USB)"),
                ("slcan", "slcan — Makerbase CANable (Serial / Porta COM)"),
                ("pcan", "pcan — PEAK-System (PCAN-USB)"),
                ("vector", "vector — Vector (VN16xx / Profissional)"),
                ("ixxat", "ixxat — HMS / IXXAT (Industrial)"),
                ("virtual", "virtual — Barramento virtual em memória (Testes)"),
                ("socketcan", "socketcan — Somente Linux (can0 / vcan0)"),
            ]
        else:
            iface_entries = [
                ("socketcan", "⭐ socketcan — Principal no Linux (candleLight / CANable / can0)"),
                ("slcan", "slcan — Makerbase CANable (Serial / ttyACM)"),
                ("gs_usb", "gs_usb — Windows / USB direto (candleLight 1D50:606F)"),
                ("pcan", "pcan — PEAK-System (PCAN-USB)"),
                ("vector", "vector — Vector (VN16xx / Profissional)"),
                ("ixxat", "ixxat — HMS / IXXAT (Industrial)"),
                ("virtual", "virtual — Barramento virtual em memória (Testes)"),
            ]
        for key, label in iface_entries:
            self.cb_interface.addItem(label, key)
        self.cb_interface.currentIndexChanged.connect(self._on_interface_changed)

        self.lbl_interface_hint = QLabel()
        self.lbl_interface_hint.setWordWrap(True)

        # Canal / Porta com botões de detecção (Interfaces CAN no Linux ou Portas Seriais no SLCAN)
        self.chan_widget = QWidget()
        chan_layout = QHBoxLayout(self.chan_widget)
        chan_layout.setContentsMargins(0, 0, 0, 0)
        chan_layout.setSpacing(6)

        self.txt_channel = QLineEdit(self.channel)
        self.txt_channel.setPlaceholderText("ex: COM3 (Win/Makerbase) ou can0 (Linux)")
        self.txt_channel.textChanged.connect(self._update_socketcan_status_banner)

        self.btn_detect_can = QPushButton("🔍 Interfaces CAN")
        self.btn_detect_can.setToolTip("Escolher entre as interfaces CAN detectadas no Linux (ex: can0, can1, vcan0)")
        self.btn_detect_can.setStyleSheet("padding: 4px 8px; font-size: 11px;")
        self.btn_detect_can.clicked.connect(self._detect_socketcan_interfaces)

        self.btn_detect_ports = QPushButton("🔍 Portas COM/ACM")
        self.btn_detect_ports.setToolTip("Detectar portas seriais disponíveis para adaptadores SLCAN (Makerbase CANable)")
        self.btn_detect_ports.setStyleSheet("padding: 4px 8px; font-size: 11px;")
        self.btn_detect_ports.clicked.connect(self._detect_serial_ports)

        chan_layout.addWidget(self.txt_channel, 1)
        chan_layout.addWidget(self.btn_detect_can)
        chan_layout.addWidget(self.btn_detect_ports)

        self.lbl_can_status = QLabel()
        self.lbl_can_status.setWordWrap(True)

        self.cb_bitrate = QComboBox()
        self.cb_bitrate.addItems(["500000", "250000", "125000", "1000000", "100000", "50000", "20000"])
        if initial_active_bitrate and self.cb_bitrate.findText(str(initial_active_bitrate)) < 0:
            self.cb_bitrate.addItem(str(initial_active_bitrate))
        self.cb_bitrate.setCurrentText(str(self.bitrate))
        self.cb_bitrate.currentTextChanged.connect(self._update_socketcan_status_banner)

        self.btn_manage_can = QPushButton("⚡ Iniciar / Configurar Interface CAN (Linux)...")
        self.btn_manage_can.setStyleSheet("background-color: #0f766e; color: white; padding: 6px; border-radius: 4px; font-weight: bold;")
        self.btn_manage_can.clicked.connect(self._open_can_manager)

        self.btn_kill_can = QPushButton("⛔ Derrubar / Matar Interface (DOWN)")
        self.btn_kill_can.setStyleSheet("background-color: #7f1d1d; color: #fecaca; padding: 6px; border-radius: 4px; font-weight: bold;")
        self.btn_kill_can.setToolTip("Derruba a interface SocketCAN no Linux (ip link set <canal> down)")
        self.btn_kill_can.clicked.connect(self._take_down_current_can)

        self.btn_autodetect = QPushButton("Descobrir Barramento (Auto-Baudrate)...")
        self.btn_autodetect.setStyleSheet("background-color: #1e3a5f; color: white; padding: 6px; border-radius: 4px;")
        self.btn_autodetect.clicked.connect(self._open_autodetect)

        self.btn_file = QPushButton("Selecionar Arquivo...")
        self.btn_file.clicked.connect(self.select_file)
        self.lbl_file = QLabel("Nenhum arquivo selecionado")

        self.cb_playback_format = QComboBox()
        self.cb_playback_format.addItems([
            "Auto-detectar formato do CSV",
            "Decimal (valores 0 a 255)",
            "Hexadecimal (valores 00 a FF)"
        ])
        self.cb_playback_format.setToolTip(
            "Define como os bytes B0..B7 gravados no arquivo CSV serão lidos.\n"
            "Nota: A transmissão no barramento físico é sempre feita nos bytes reais (00 a FF)."
        )

        self.chk_transmit = QCheckBox("Transmitir no Hardware Real")
        self.chk_transmit.stateChanged.connect(self.on_transmit_change)

        self.btn_connect = QPushButton("Conectar")
        self.btn_connect.setStyleSheet("background-color: #10b981; color: white; padding: 8px; border-radius: 4px; font-weight: bold;")
        self.btn_connect.clicked.connect(self.accept)

        self.layout.addRow("Modo:", self.cb_mode)
        self.layout.addRow("Interface:", self.cb_interface)
        self.layout.addRow("", self.lbl_interface_hint)
        self.layout.addRow("Canal/Porta:", self.chan_widget)
        self.layout.addRow("", self.lbl_can_status)
        self.layout.addRow("Velocidade:", self.cb_bitrate)
        self.layout.addRow("", self.btn_manage_can)
        self.layout.addRow("", self.btn_kill_can)
        self.layout.addRow("", self.btn_autodetect)
        self.layout.addRow("Arquivo Playback:", self.btn_file)
        self.layout.addRow("", self.lbl_file)
        self.layout.addRow("Leitura do CSV (Bytes):", self.cb_playback_format)
        self.layout.addRow("", self.chk_transmit)
        self.layout.addRow(self.btn_connect)

        self.on_mode_change(0)
        self._on_interface_changed()

    def _current_interface_key(self) -> str:
        return self.cb_interface.current_key()

    def _select_socketcan_channel(self, iface_name: str, active_bitrate: int | None = None):
        self.txt_channel.setText(iface_name)
        if active_bitrate:
            br_str = str(active_bitrate)
            if self.cb_bitrate.findText(br_str) < 0:
                self.cb_bitrate.addItem(br_str)
            self.cb_bitrate.setCurrentText(br_str)
        self._update_socketcan_status_banner()

    def _detect_socketcan_interfaces(self):
        if sys.platform == "win32":
            QMessageBox.information(self, "Interfaces CAN", "SocketCAN está disponível apenas no Linux.")
            return

        detected = get_available_can_interfaces()
        menu = QMenu(self)
        for iface in detected:
            st = get_can_interface_status(iface)
            state = st.get("state", "UNKNOWN")
            br = st.get("bitrate")
            if state == "UP":
                badge = f"🟢 ATIVA @ {br} bps" if br else "🟢 ATIVA (UP)"
            elif state == "DOWN":
                badge = "🟡 INATIVA (DOWN)"
            else:
                badge = "⚪ NÃO ENCONTRADA"
            act = menu.addAction(f"{iface}  —  {badge}")
            act.triggered.connect(lambda checked, name=iface, rate=br: self._select_socketcan_channel(name, rate))

        menu.exec(self.btn_detect_can.mapToGlobal(QPoint(0, self.btn_detect_can.height())))

    def _update_socketcan_status_banner(self):
        is_hw_controls = (
            self.cb_mode.currentIndex() == 0
            or (self.cb_mode.currentIndex() == 2 and self.chk_transmit.isChecked())
        )
        is_sock = (self._current_interface_key() == "socketcan")
        show_banner = is_hw_controls and is_sock and (sys.platform != "win32")
        self.set_row_visible(self.lbl_can_status, show_banner)
        if not show_banner:
            return

        ch = self.txt_channel.text().strip() or "can0"
        st = get_can_interface_status(ch)
        state = st.get("state", "UNKNOWN")
        active_br = st.get("bitrate")
        try:
            selected_br = int(self.cb_bitrate.currentText().strip())
        except ValueError:
            selected_br = 500000

        t = theme_manager.tokens
        if state == "UP":
            if active_br is None or active_br == selected_br:
                br_txt = f" ({active_br} bps)" if active_br else ""
                self.lbl_can_status.setText(
                    f"🟢 <b>{ch} já está ATIVA{br_txt}</b> — conectará direto sem derrubar outros programas."
                )
                self.lbl_can_status.setStyleSheet(
                    f"background-color: {t['success_bg_soft']}; color: {t['success_text']}; border-left: 3px solid {t['success']}; "
                    "padding: 5px 8px; border-radius: 3px; font-size: 11px;"
                )
            else:
                self.lbl_can_status.setText(
                    f"⚠️ <b>{ch} já está ATIVA em {active_br} bps</b> (velocidade selecionada: {selected_br} bps). "
                    "Ao conectar, o programa perguntará se deseja manter ou reiniciar."
                )
                self.lbl_can_status.setStyleSheet(
                    f"background-color: {t['warning_bg']}; color: {t['warning_text']}; border-left: 3px solid {t['warning']}; "
                    "padding: 5px 8px; border-radius: 3px; font-size: 11px;"
                )
        elif state == "DOWN":
            self.lbl_can_status.setText(
                f"🟡 <b>{ch} encontrada (INATIVA / DOWN)</b> — o CANweaver iniciará a interface ao conectar."
            )
            self.lbl_can_status.setStyleSheet(
                f"background-color: {t['warning_bg_alt']}; color: {t['warning_text_alt']}; border-left: 3px solid {t['warning']}; "
                "padding: 5px 8px; border-radius: 3px; font-size: 11px;"
            )
        else:
            self.lbl_can_status.setText(
                f"⚪ <b>Interface '{ch}' não encontrada</b> — conecte o adaptador USB ou use 'Configurar Interface'."
            )
            self.lbl_can_status.setStyleSheet(
                f"background-color: {t['bg_elevated']}; color: {t['text_secondary']}; border-left: 3px solid {t['border_strong']}; "
                "padding: 5px 8px; border-radius: 3px; font-size: 11px;"
            )

    def _open_can_manager(self):
        cur_chan = self.txt_channel.text().strip() or "can0"
        try:
            cur_br = int(self.cb_bitrate.currentText())
        except ValueError:
            cur_br = 500000

        dlg = SocketCANConfigDialog(self, initial_channel=cur_chan, initial_bitrate=cur_br)
        if dlg.exec():
            cfg = dlg.get_config()
            if cfg.get("channel"):
                self.txt_channel.setText(cfg["channel"])
            if cfg.get("bitrate"):
                br_str = str(cfg["bitrate"])
                idx = self.cb_bitrate.findText(br_str)
                if idx >= 0:
                    self.cb_bitrate.setCurrentIndex(idx)
                else:
                    self.cb_bitrate.addItem(br_str)
                    self.cb_bitrate.setCurrentText(br_str)
        self._update_socketcan_status_banner()

    def _take_down_current_can(self):
        ch = self.txt_channel.text().strip() or "can0"
        ok, msg = take_down_socketcan(ch)
        if ok:
            QMessageBox.information(self, "Interface Parada", f"✓ {msg}")
        else:
            QMessageBox.warning(self, "Aviso", f"⚠ {msg}")
        self._update_socketcan_status_banner()

    def _detect_serial_ports(self):
        try:
            import serial.tools.list_ports
            comports = list(serial.tools.list_ports.comports())
            if not comports:
                QMessageBox.information(self, "Portas Seriais", "Nenhuma porta serial detectada no sistema.")
                return

            menu = QMenu(self)
            for p in comports:
                device = p.device
                desc = p.description or ""
                label = f"{device} - {desc}" if desc and desc != "n/a" and device not in desc else device
                act = menu.addAction(label)
                act.triggered.connect(lambda checked, dev=device: self.txt_channel.setText(dev))

            if len(comports) == 1:
                self.txt_channel.setText(comports[0].device)
            else:
                menu.exec(self.btn_detect_ports.mapToGlobal(QPoint(0, self.btn_detect_ports.height())))
        except Exception as e:
            QMessageBox.warning(self, "Aviso", f"Não foi possível listar portas seriais: {e}")

    def _on_interface_changed(self):
        """Exibe ajuda contextual de cada interface e adapta controles de porta/canal."""
        iface = self._current_interface_key()
        is_win = (sys.platform == "win32")
        is_socketcan = (iface == "socketcan")
        is_slcan = (iface == "slcan")

        t = theme_manager.tokens
        style_primary = (
            f"background-color: {t['success_bg_soft']}; color: {t['success_text']}; border-left: 3px solid {t['success']}; "
            "padding: 6px 8px; border-radius: 3px; font-size: 11px;"
        )
        style_info = (
            f"background-color: {t['accent_bg_soft']}; color: {t['accent_bg_text']}; border-left: 3px solid {t['accent_text']}; "
            "padding: 6px 8px; border-radius: 3px; font-size: 11px;"
        )
        style_warn = (
            f"background-color: {t['warning_bg']}; color: {t['warning_text']}; border-left: 3px solid {t['warning']}; "
            "padding: 6px 8px; border-radius: 3px; font-size: 11px;"
        )

        if is_socketcan:
            if is_win:
                self.lbl_interface_hint.setText(
                    "⚠️ <b>SocketCAN (somente Linux):</b> Esta opção existe apenas no Linux. "
                    "No Windows, use <b>gs_usb</b> (candleLight) ou <b>slcan</b> (Makerbase serial)."
                )
                self.lbl_interface_hint.setStyleSheet(style_warn)
            else:
                self.lbl_interface_hint.setText(
                    "⭐ <b>SocketCAN (Recomendado no Linux):</b> Usa o driver nativo do kernel (<code>can0</code>, <code>vcan0</code>) "
                    "para <b>candleLight</b> e <b>Makerbase CANable (firmware candleLight)</b>. "
                    "Permite vários programas lendo a mesma <code>can0</code> ao mesmo tempo."
                )
                self.lbl_interface_hint.setStyleSheet(style_primary)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(not is_win)
            self.txt_channel.setPlaceholderText("ex: can0, can1, vcan0")
            cur = self.txt_channel.text().strip()
            if not cur or cur.startswith("COM") or cur.startswith("/dev") or cur.isdigit():
                detected = get_available_can_interfaces() if not is_win else ["can0"]
                self.txt_channel.setText(detected[0] if detected else "can0")
        elif is_slcan:
            self.lbl_interface_hint.setText(
                "💡 <b>Makerbase CANable (SLCAN / Serial):</b> Use quando o adaptador estiver com firmware serial SLCAN "
                "(aparece como <code>COM3</code> no Windows ou <code>/dev/ttyACM0</code> no Linux). Não precisa de root."
            )
            self.lbl_interface_hint.setStyleSheet(style_info)
            self.btn_detect_ports.setVisible(True)
            self.btn_detect_can.setVisible(False)
            try:
                import serial.tools.list_ports
                ports = [p.device for p in serial.tools.list_ports.comports()]
                if ports:
                    cur = self.txt_channel.text().strip()
                    if not cur or cur == "can0" or cur.startswith("can") or cur.startswith("vcan") or cur.isdigit():
                        self.txt_channel.setText(ports[0])
                    self.txt_channel.setPlaceholderText(f"Portas detectadas: {', '.join(ports)}")
                else:
                    self.txt_channel.setPlaceholderText("ex: COM3 (Win) ou /dev/ttyACM0 (Linux)")
            except Exception:
                self.txt_channel.setPlaceholderText("ex: COM3 ou /dev/ttyACM0")
        elif iface == "gs_usb":
            if is_win:
                self.lbl_interface_hint.setText(
                    "⭐ <b>candleLight / Makerbase (gs_usb — Recomendado no Windows):</b> Acesso USB nativo (VID 1D50:606F) "
                    "via WinUSB/libusb. Informe o índice do adaptador (normalmente <code>0</code>)."
                )
                self.lbl_interface_hint.setStyleSheet(style_primary)
            else:
                self.lbl_interface_hint.setText(
                    "⚠️ <b>gs_usb (para Windows):</b> No Linux, prefira <b>socketcan</b>! "
                    "O kernel Linux já carrega o driver <code>gs_usb</code> como <code>can0</code>. "
                    "Usar esta opção no Linux pode dar erro de permissão ou derrubar outros programas em <code>can0</code>."
                )
                self.lbl_interface_hint.setStyleSheet(style_warn)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            cur = self.txt_channel.text().strip()
            if not cur.isdigit():
                self.txt_channel.setText("0")
            self.txt_channel.setPlaceholderText("ex: 0 (Índice do dispositivo USB)")
        elif iface == "pcan":
            self.lbl_interface_hint.setText(
                "💡 <b>PEAK-System (pcan):</b> Exclusivo para adaptadores da marca PEAK (PCAN-USB). "
                "No Windows exige o driver PCAN instalado; no Linux normalmente já funciona via <b>socketcan</b>."
            )
            self.lbl_interface_hint.setStyleSheet(style_info)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            self.txt_channel.setPlaceholderText("ex: PCAN_USBBUS1")
        elif iface == "vector":
            self.lbl_interface_hint.setText(
                "💡 <b>Vector (vector):</b> Para interfaces profissionais da Vector (VN1610, VN1630, etc.). "
                "Requer o Vector XL Driver instalado no sistema."
            )
            self.lbl_interface_hint.setStyleSheet(style_info)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            self.txt_channel.setPlaceholderText("ex: 0 (Canal da interface Vector)")
        elif iface == "ixxat":
            self.lbl_interface_hint.setText(
                "💡 <b>HMS / IXXAT (ixxat):</b> Para interfaces industriais IXXAT (USB-to-CAN V2, etc.). "
                "Requer o driver VCI da IXXAT instalado."
            )
            self.lbl_interface_hint.setStyleSheet(style_info)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            self.txt_channel.setPlaceholderText("ex: 0 (Canal IXXAT)")
        elif iface == "virtual":
            self.lbl_interface_hint.setText(
                "💡 <b>Virtual (python-can):</b> Barramento interno em memória para testes de código sem hardware. "
                "Para simular frames automotivos no CANweaver, prefira mudar o <b>Modo</b> acima para <b>Simulado</b>."
            )
            self.lbl_interface_hint.setStyleSheet(style_info)
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            self.txt_channel.setPlaceholderText("ex: test_bus")
        else:
            self.lbl_interface_hint.setText("")
            self.btn_detect_ports.setVisible(False)
            self.btn_detect_can.setVisible(False)
            self.txt_channel.setPlaceholderText("ex: 0, PCAN_USBBUS1")

        show_hw_controls = (self.cb_mode.currentIndex() == 0 or (self.cb_mode.currentIndex() == 2 and self.chk_transmit.isChecked()))
        self.set_row_visible(self.lbl_interface_hint, show_hw_controls and bool(self.lbl_interface_hint.text()))
        self.set_row_visible(self.btn_manage_can, is_socketcan and show_hw_controls)
        self.set_row_visible(self.btn_kill_can, is_socketcan and show_hw_controls)
        self._update_socketcan_status_banner()

    def _open_autodetect(self):
        dlg = BusDiscoveryDialog(
            parent=self,
            initial_interface=self._current_interface_key(),
            initial_channel=self.txt_channel.text().strip() or "can0"
        )
        if dlg.exec():
            cfg = dlg.get_config()
            if cfg:
                idx_iface = self.cb_interface.findText(cfg["interface"])
                if idx_iface >= 0:
                    self.cb_interface.setCurrentIndex(idx_iface)
                self.txt_channel.setText(cfg["channel"])
                idx_rate = self.cb_bitrate.findText(str(cfg["bitrate"]))
                if idx_rate >= 0:
                    self.cb_bitrate.setCurrentIndex(idx_rate)
                else:
                    self.cb_bitrate.addItem(str(cfg["bitrate"]))
                    self.cb_bitrate.setCurrentText(str(cfg["bitrate"]))
                self._update_socketcan_status_banner()

    def set_row_visible(self, widget, visible):
        if widget is self.txt_channel:
            widget = self.chan_widget
        pos = self.layout.getWidgetPosition(widget)
        if pos:
            row = pos[0]
            label_item = self.layout.itemAt(row, QFormLayout.ItemRole.LabelRole)
            if label_item and label_item.widget():
                label_item.widget().setVisible(visible)
            field_item = self.layout.itemAt(row, QFormLayout.ItemRole.FieldRole)
            if field_item and field_item.widget():
                field_item.widget().setVisible(visible)

    def on_mode_change(self, index):
        is_hw = (index == 0)
        is_sim = (index == 1)
        is_pb = (index == 2)
        is_sock = (self._current_interface_key() == "socketcan")

        self.set_row_visible(self.cb_interface, is_hw)
        self.set_row_visible(self.chan_widget, is_hw)
        self.set_row_visible(self.lbl_interface_hint, is_hw and bool(self.lbl_interface_hint.text()))
        self.set_row_visible(self.lbl_can_status, is_hw and is_sock and sys.platform != "win32")
        self.set_row_visible(self.cb_bitrate, is_hw)
        self.set_row_visible(self.btn_autodetect, is_hw)
        self.set_row_visible(self.btn_manage_can, is_hw and is_sock)
        self.set_row_visible(self.btn_kill_can, is_hw and is_sock)
        self.set_row_visible(self.btn_file, is_pb)
        self.set_row_visible(self.lbl_file, is_pb)
        self.set_row_visible(self.cb_playback_format, is_pb)
        self.set_row_visible(self.chk_transmit, is_pb)
        if is_pb:
            self.on_transmit_change(self.chk_transmit.checkState().value)
        elif is_hw:
            self._update_socketcan_status_banner()

    def on_transmit_change(self, state):
        if state == 2 and self.cb_mode.currentIndex() == 2:
            is_sock = (self._current_interface_key() == "socketcan")
            self.set_row_visible(self.cb_interface, True)
            self.set_row_visible(self.chan_widget, True)
            self.set_row_visible(self.lbl_interface_hint, bool(self.lbl_interface_hint.text()))
            self.set_row_visible(self.lbl_can_status, is_sock and sys.platform != "win32")
            self.set_row_visible(self.cb_bitrate, True)
            self.set_row_visible(self.btn_autodetect, True)
            self.set_row_visible(self.btn_manage_can, is_sock)
            self.set_row_visible(self.btn_kill_can, is_sock)
            self._update_socketcan_status_banner()
        else:
            if self.cb_mode.currentIndex() == 2:
                self.set_row_visible(self.cb_interface, False)
                self.set_row_visible(self.chan_widget, False)
                self.set_row_visible(self.lbl_interface_hint, False)
                self.set_row_visible(self.lbl_can_status, False)
                self.set_row_visible(self.cb_bitrate, False)
                self.set_row_visible(self.btn_autodetect, False)
                self.set_row_visible(self.btn_manage_can, False)
                self.set_row_visible(self.btn_kill_can, False)

    def select_file(self):
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Selecionar Arquivo de Playback", "", "CSV Files (*.csv);;All Files (*)"
        )
        if file_name:
            self.playback_file = file_name
            self.lbl_file.setText(file_name.split("/")[-1])

    def get_config(self):
        mode_str = self.cb_mode.currentText()
        if mode_str == "Hardware Real":
            self.mode = "HARDWARE"
        elif mode_str == "Simulado":
            self.mode = "SIMULATED"
        else:
            self.mode = "PLAYBACK"

        self.interface = self._current_interface_key()
        self.channel = self.txt_channel.text().strip() or "can0"
        self.bitrate = int(self.cb_bitrate.currentText())
        self.playback_transmit = self.chk_transmit.isChecked()
        fmt_idx = self.cb_playback_format.currentIndex()
        fmt_str = "AUTO" if fmt_idx == 0 else ("DEC" if fmt_idx == 1 else "HEX")
        return {
            "mode": self.mode,
            "interface": self.interface,
            "channel": self.channel,
            "bitrate": self.bitrate,
            "playback_file": self.playback_file,
            "playback_transmit": self.playback_transmit,
            "playback_byte_format": fmt_str
        }


class CommentDialog(QDialog):
    """Diálogo de anotação. Enter confirma, Shift+Enter pula linha."""

    def __init__(self, parent, target):
        super().__init__(parent)
        self.setWindowTitle("Adicionar Comentário")
        self.resize(400, 200)

        self.layout = QVBoxLayout(self)
        lbl = QLabel(
            f"Comentário para {target}:<br>"
            f"<small style='color:{theme_manager.color('text_secondary')}'>(Shift+Enter para pular linha, Enter para Salvar)</small>"
        )
        self.layout.addWidget(lbl)

        self.text_edit = QTextEdit()
        self.text_edit.installEventFilter(self)
        self.layout.addWidget(self.text_edit)

        btn_layout = QHBoxLayout()
        self.btn_ok = QPushButton("OK (Enter)")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_ok)
        btn_layout.addWidget(self.btn_cancel)
        self.layout.addLayout(btn_layout)

    def eventFilter(self, obj, event):
        if obj is self.text_edit and event.type() == event.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    return False
                else:
                    self.accept()
                    return True
        return super().eventFilter(obj, event)

    def get_text(self):
        return self.text_edit.toPlainText().strip()
