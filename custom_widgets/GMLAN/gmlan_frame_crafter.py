"""
gmlan_frame_crafter.py — Construtor e Injetor de Frames GMLAN 29-bit (GMW3104).

Permite montar qualquer ID estendido GMLAN escolhendo Priority (3 bits), Arbitration ID (13 bits)
e Source ECU (13 bits), com pré-visualização binária em tempo real, presets prontos de SWCAN
e envio único ou cíclico no barramento.
"""
from __future__ import annotations

import os
import sys
import importlib.util

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QLineEdit, QFrame
)
from PyQt6.QtCore import Qt, QTimer
from src.custom_widget_api import CustomWidgetBase


def _load_gmlan_core():
    mod_name = "canweaver_gmlan_core"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    core_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "__gmlan_core.py")
    spec = importlib.util.spec_from_file_location(mod_name, core_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


core = _load_gmlan_core()


PRESETS = [
    ("⚡ VNMF Wake-Up / Rede Ativa (BCM)",       4, 0x310, 0x40, "01 40 00 00 00 00 00 00"),
    ("🔑 Ignição RUN (BCM 0x121)",               4, 0x121, 0x40, "02 00 00 00"),
    ("🔑 Ignição ACC (BCM 0x121)",               4, 0x121, 0x40, "01 00 00 00"),
    ("🚪 Porta Motorista (Global A LS 0x300)",   4, 0x300, 0x40, "01 00 00 00"),
    ("🚪 Porta Motorista (Combinado 0x124)",     4, 0x124, 0x40, "01 00 00 00"),
    ("🔒 Trancar Todas Portas (0x124)",          4, 0x124, 0x40, "00 01 00 00"),
    ("💡 Seta Esquerda (Global A LS 0x100)",     4, 0x100, 0x40, "80 00 00 00"),
    ("💡 Pisca-Alerta + Farol Alto (0x10A)",     4, 0x10A, 0x40, "04 06 00 00"),
    ("🎮 Volante SWC: VOL + (IPC)",              4, 0x068, 0x60, "01 00"),
    ("🔔 Chime Sonoro (Global A LS 0x208)",      4, 0x208, 0x40, "80 3C 02 00 00"),
    ("🔔 Chime Sonoro (IPC 0x200)",              4, 0x200, 0x60, "80 3C 02 00 00"),
    ("❄️ HVAC: 21.0°C Fan 4 A/C ON",             4, 0x18B, 0x58, "04 2A 01 00"),
]


class GMLANFrameCrafterWidget(CustomWidgetBase):
    WIDGET_NAME = "GMLAN 29-bit Builder & Injetor"
    WIDGET_DESC = "Monta IDs GMLAN 29-bit (Priority + ArbID + ECU) com presets SWCAN e transmissão única/cíclica"
    DEFAULT_SIZE = (450, 350)

    def init_ui(self):
        self.setStyleSheet("""
            QWidget { color: #f4f4f5; font-family: 'Segoe UI', sans-serif; }
            QComboBox, QLineEdit, QSpinBox {
                background-color: #202024; color: #f4f4f5;
                border: 1px solid #3f3f46; border-radius: 4px; padding: 3px 6px; font-size: 11px;
            }
        """)

        main = QVBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)
        main.setSpacing(6)

        lbl_t = QLabel("🧪 GMLAN 29-bit Frame Builder & Injetor", self)
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        main.addWidget(lbl_t)

        # Presets rápidos
        pre_row = QHBoxLayout()
        lbl_pre = QLabel("Preset:", self)
        lbl_pre.setStyleSheet("font-size: 11px; color: #a1a1aa; font-weight: bold;")
        self.cb_preset = QComboBox(self)
        self.cb_preset.addItem("— Escolher preset GMLAN —", None)
        for item in PRESETS:
            self.cb_preset.addItem(item[0], item)
        self.cb_preset.currentIndexChanged.connect(self._apply_preset)
        pre_row.addWidget(lbl_pre)
        pre_row.addWidget(self.cb_preset, 1)
        main.addLayout(pre_row)

        # Formulário dos 3 campos 29-bit
        form = QFormLayout()
        form.setSpacing(6)

        self.sb_prio = QSpinBox(self)
        self.sb_prio.setRange(0, 7)
        self.sb_prio.setValue(4)
        self.sb_prio.setToolTip("Priority (3 bits): 0 = máxima, 4 = padrão SWCAN, 7 = mínima")
        self.sb_prio.valueChanged.connect(self._update_preview)

        self.cb_arb = QComboBox(self)
        self.cb_arb.setEditable(True)
        for arb_id, (mname, _cat) in sorted(core.GMLAN_29BIT_ARBIDS.items()):
            self.cb_arb.addItem(f"0x{arb_id:03X} — {mname}", arb_id)
        self.cb_arb.setCurrentIndex(self.cb_arb.findData(0x121))
        self.cb_arb.currentTextChanged.connect(self._update_preview)

        self.cb_src = QComboBox(self)
        self.cb_src.setEditable(True)
        for src_id, (ename, eshort) in sorted(core.GMLAN_ECU_SOURCES.items()):
            self.cb_src.addItem(f"0x{src_id:02X} — {eshort} ({ename})", src_id)
        self.cb_src.setCurrentIndex(self.cb_src.findData(0x40))
        self.cb_src.currentTextChanged.connect(self._update_preview)

        self.txt_payload = QLineEdit("02 00 00 00", self)
        self.txt_payload.setStyleSheet(
            "background-color: #121215; color: #34d399; font-family: monospace; font-weight: bold; "
            "border: 1px solid #3f3f46; border-radius: 4px; padding: 4px 6px; font-size: 11px;"
        )
        self.txt_payload.setPlaceholderText("Bytes HEX separados por espaço (até 8 bytes)")
        self.txt_payload.textChanged.connect(self._update_preview)

        form.addRow("Priority (0–7):", self.sb_prio)
        form.addRow("ArbID (13-bit):", self.cb_arb)
        form.addRow("ECU Origem:", self.cb_src)
        form.addRow("Payload HEX:", self.txt_payload)
        main.addLayout(form)

        # Prévia do ID 29-bit gerado
        prev_card = QFrame(self)
        prev_card.setStyleSheet("QFrame { background-color: #121215; border: 1px solid #2e323c; border-radius: 6px; padding: 6px; }")
        pv = QVBoxLayout(prev_card)
        pv.setContentsMargins(6, 4, 6, 4)
        pv.setSpacing(3)

        self.lbl_hex_id = QLabel("ID 29-bit: 0x10242040", prev_card)
        self.lbl_hex_id.setStyleSheet("font-family: monospace; font-size: 13px; font-weight: bold; color: #38bdf8;")
        pv.addWidget(self.lbl_hex_id)

        self.lbl_bin = QLabel("", prev_card)
        self.lbl_bin.setStyleSheet("font-family: monospace; font-size: 11px;")
        pv.addWidget(self.lbl_bin)

        self.lbl_decoded = QLabel("", prev_card)
        self.lbl_decoded.setStyleSheet("font-size: 10px; color: #fde68a;")
        self.lbl_decoded.setWordWrap(True)
        pv.addWidget(self.lbl_decoded)
        main.addWidget(prev_card)

        # Controles de Envio
        tx_row = QHBoxLayout()
        tx_row.setSpacing(6)

        self.btn_send_once = QPushButton("🚀 Enviar 1x", self)
        self.btn_send_once.setStyleSheet("background-color: #2563eb; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;")
        self.btn_send_once.clicked.connect(self._send_once)

        self.sb_period = QSpinBox(self)
        self.sb_period.setRange(20, 5000)
        self.sb_period.setValue(250)
        self.sb_period.setSuffix(" ms")
        self.sb_period.valueChanged.connect(lambda v: self._tx_timer.setInterval(v))

        self.btn_cyclic = QPushButton("🔁 Cíclico: OFF", self)
        self.btn_cyclic.setCheckable(True)
        self.btn_cyclic.setStyleSheet(
            "QPushButton { background-color: #3f3f46; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px; }"
            "QPushButton:checked { background-color: #059669; }"
        )
        self.btn_cyclic.toggled.connect(self._toggle_cyclic)

        tx_row.addWidget(self.btn_send_once)
        tx_row.addWidget(self.sb_period)
        tx_row.addWidget(self.btn_cyclic, 1)
        main.addLayout(tx_row)

        self.lbl_tx_status = QLabel("Pronto para transmitir.", self)
        self.lbl_tx_status.setStyleSheet("font-size: 10px; color: #a1a1aa;")
        main.addWidget(self.lbl_tx_status)

        self._tx_count = 0
        self._tx_timer = QTimer(self)
        self._tx_timer.setInterval(250)
        self._tx_timer.timeout.connect(self._send_once)

        self._update_preview()

    @staticmethod
    def _parse_hex_prefix(text: str, default: int = 0) -> int:
        tok = text.strip().split("—")[0].split()[0] if text.strip() else ""
        try:
            return int(tok, 16) if not tok.lower().startswith("0x") else int(tok, 0)
        except ValueError:
            return default

    def _get_current_frame(self) -> tuple[int, list[int]]:
        prio = self.sb_prio.value()
        arb = self._parse_hex_prefix(self.cb_arb.currentText(), 0x121)
        src = self._parse_hex_prefix(self.cb_src.currentText(), 0x40)
        can_id = core.build_gmlan_29bit_id(prio, arb, src)

        payload = []
        for tok in self.txt_payload.text().replace(",", " ").split()[:8]:
            try:
                payload.append(int(tok, 16) & 0xFF)
            except ValueError:
                pass
        return can_id, payload

    def _apply_preset(self, idx: int):
        data = self.cb_preset.itemData(idx)
        if not data:
            return
        _name, prio, arb, src, payload_hex = data
        self.sb_prio.setValue(prio)
        ai = self.cb_arb.findData(arb)
        if ai >= 0:
            self.cb_arb.setCurrentIndex(ai)
        else:
            self.cb_arb.setCurrentText(f"0x{arb:03X}")
        si = self.cb_src.findData(src)
        if si >= 0:
            self.cb_src.setCurrentIndex(si)
        else:
            self.cb_src.setCurrentText(f"0x{src:02X}")
        self.txt_payload.setText(payload_hex)
        self._update_preview()

    def _update_preview(self):
        can_id, payload = self._get_current_frame()
        self.lbl_hex_id.setText(f"ID 29-bit: 0x{can_id:08X}  ({len(payload)} bytes)")
        self.lbl_bin.setText(core.format_29bit_binary_html(can_id))
        self.lbl_decoded.setText("Prévia: " + core.decode_gmlan_frame_summary(can_id, payload))

    def _send_once(self):
        can_id, payload = self._get_current_frame()
        ok = self.send_can(can_id, payload)
        self._tx_count += 1
        hex_p = " ".join(f"{b:02X}" for b in payload)
        if ok:
            self.lbl_tx_status.setText(f"✓ TX #{self._tx_count}: 0x{can_id:08X} [{hex_p}]")
            self.lbl_tx_status.setStyleSheet("font-size: 10px; color: #34d399; font-weight: bold;")
        else:
            self.lbl_tx_status.setText(f"⚠️ Barramento desconectado — 0x{can_id:08X} [{hex_p}] não enviado.")
            self.lbl_tx_status.setStyleSheet("font-size: 10px; color: #f59e0b;")

    def _toggle_cyclic(self, checked: bool):
        if checked:
            self.btn_cyclic.setText("🔁 Cíclico: ON")
            self._tx_timer.start()
        else:
            self.btn_cyclic.setText("🔁 Cíclico: OFF")
            self._tx_timer.stop()

    def get_custom_config(self) -> dict:
        return {
            "prio": self.sb_prio.value(),
            "arb": self.cb_arb.currentText(),
            "src": self.cb_src.currentText(),
            "payload": self.txt_payload.text(),
            "period_ms": self.sb_period.value(),
        }

    def set_custom_config(self, config: dict):
        if "prio" in config:
            self.sb_prio.setValue(int(config["prio"]))
        if "arb" in config:
            self.cb_arb.setCurrentText(str(config["arb"]))
        if "src" in config:
            self.cb_src.setCurrentText(str(config["src"]))
        if "payload" in config:
            self.txt_payload.setText(str(config["payload"]))
        if "period_ms" in config:
            self.sb_period.setValue(int(config["period_ms"]))
        self._update_preview()

    def on_close(self):
        self._tx_timer.stop()
