"""
gmlan_diag_scanner.py — Scanner de Diagnóstico GMLAN GMW3110 & UDS com ISO-TP Multi-Frame e UUDT.

Funcionalidades:
- Seleção de módulos GMLAN (ECM, TCM, BCM, PSCM, EBCM/ABS, Radio, IPC, HVAC, SDM, VCIM)
- Varredura de módulos online (TesterPresent 0x3E)
- Reassemblador ISO-TP completo (SF, FF + Flow Control 0x30 automático, CF)
- Leitura de DIDs GMW3110 (0x1A) com fallback automático para UDS 2-byte (0x22 0xF190 para VIN)
- Leitura de DTCs GMLAN (0xA9 com recepção UUDT em 0x5E8/0x54x + ISO-TP) E UDS (0x19 0x02)
- Limpeza de falhas GMLAN (0x04) e UDS (0x14 FF FF FF)
- Console livre (0x1A, 0x22, 0x19, 0xA9, 0xAA DPID, 0xAE Atuadores, 0x20, 0x3E) + NRC (0x7F)
- Simulador de bancada com ISO-TP multi-frame e UUDT reais
"""
from __future__ import annotations

import os
import sys
import time
import importlib.util
from collections import deque

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QCheckBox, QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QLineEdit, QPlainTextEdit
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont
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


class GMLANDiagScannerWidget(CustomWidgetBase):
    WIDGET_NAME = "GMLAN Scanner GMW3110 / UDS (DID / VIN / DTC)"
    WIDGET_DESC = "Diagnóstico GMLAN/UDS (0x1A/0x22 VIN/PN, 0xA9 UUDT + 0x19 DTCs, 0xAA DPID, 0x3E) com ISO-TP multi-frame"
    DEFAULT_SIZE = (610, 460)

    def init_ui(self):
        self.reassembler = core.ISOTPReassembler()
        self._did_queue: deque[int] = deque()
        self._scan_queue: deque[dict] = deque()
        self._online_ecus: set[str] = set()
        self._seen_dtcs: set[str] = set()
        self._last_did_requested: int | None = None
        self._sim_pending_cf: dict[int, list[list[int]]] = {}

        self._ecu_by_resp = {e["resp"]: e for e in core.GMLAN_DIAG_ECUS}
        self._ecu_by_uudt = {e["uudt"]: e for e in core.GMLAN_DIAG_ECUS if "uudt" in e}
        self._ecu_by_req = {e["req"]: e for e in core.GMLAN_DIAG_ECUS}

        self.setStyleSheet("""
            QWidget { color: #f4f4f5; font-family: 'Segoe UI', sans-serif; }
            QTabWidget::pane { border: 1px solid #27272a; background-color: #18181b; border-radius: 6px; }
            QTabBar::tab {
                background: #202024; color: #a1a1aa; padding: 5px 12px;
                border-top-left-radius: 4px; border-top-right-radius: 4px;
                font-size: 11px; font-weight: bold; margin-right: 2px;
            }
            QTabBar::tab:selected { background: #27272a; color: #38bdf8; border-bottom: 2px solid #38bdf8; }
            QTableWidget {
                background-color: #121215; border: 1px solid #27272a; color: #e4e4e7;
                font-size: 11px; gridline-color: #27272a;
            }
            QHeaderView::section {
                background-color: #202024; color: #a1a1aa; padding: 4px 6px;
                border: 1px solid #27272a; font-size: 10px; font-weight: bold;
            }
        """)

        main = QVBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)
        main.setSpacing(6)

        # Cabeçalho
        hdr = QHBoxLayout()
        lbl_t = QLabel("🛠️ GMLAN Diagnostics Pro (GMW3110 / UDS)", self)
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        hdr.addWidget(lbl_t)
        hdr.addStretch()

        self.chk_sim = QCheckBox("Simular ECU", self)
        self.chk_sim.setStyleSheet("font-size: 10px; color: #a1a1aa;")
        self.chk_sim.setToolTip("Simula respostas ISO-TP multi-frame (VIN 17 chars, Part Number, DTCs UUDT/GMLAN)")
        hdr.addWidget(self.chk_sim)

        self.btn_tp = QPushButton("💓 TesterPresent (0x3E): OFF", self)
        self.btn_tp.setCheckable(True)
        self.btn_tp.setStyleSheet(
            "QPushButton { background-color: #27272a; color: #a1a1aa; padding: 3px 9px; border-radius: 4px; font-size: 10px; font-weight: bold; }"
            "QPushButton:checked { background-color: #059669; color: white; }"
        )
        self.btn_tp.toggled.connect(self._toggle_tester_present)
        hdr.addWidget(self.btn_tp)
        main.addLayout(hdr)

        # Seleção de ECU
        ecu_bar = QHBoxLayout()
        ecu_bar.setSpacing(6)
        lbl_ecu = QLabel("Módulo:", self)
        lbl_ecu.setStyleSheet("font-size: 11px; color: #a1a1aa; font-weight: bold;")
        ecu_bar.addWidget(lbl_ecu)

        self.cb_ecu = QComboBox(self)
        self.cb_ecu.setStyleSheet(
            "background-color: #27272a; color: white; border: 1px solid #3f3f46; padding: 4px 8px; border-radius: 4px; font-size: 11px;"
        )
        for ecu in core.GMLAN_DIAG_ECUS:
            self.cb_ecu.addItem(
                f"{ecu['name']}  [Req 0x{ecu['req']:03X} / Resp 0x{ecu['resp']:03X} / UUDT 0x{ecu['uudt']:03X}]",
                ecu
            )
        ecu_bar.addWidget(self.cb_ecu, 1)

        btn_scan = QPushButton("🔍 Varrer ECUs", self)
        btn_scan.setToolTip("Envia TesterPresent (0x3E) para todos os módulos listados")
        btn_scan.setStyleSheet("background-color: #1e3a5f; color: white; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold;")
        btn_scan.clicked.connect(self._scan_all_ecus)
        ecu_bar.addWidget(btn_scan)
        main.addLayout(ecu_bar)

        self.lbl_scan_status = QLabel("Módulos detectados: clique em 'Varrer ECUs' ou leia DIDs/DTCs do módulo selecionado.", self)
        self.lbl_scan_status.setStyleSheet("font-size: 10px; color: #a1a1aa;")
        main.addWidget(self.lbl_scan_status)

        # Abas
        self.tabs = QTabWidget(self)
        self.tab_dids = QWidget()
        self.tab_dtcs = QWidget()
        self.tab_console = QWidget()
        self.tabs.addTab(self.tab_dids, "🪪 Identificação & DIDs (0x1A / 0x22)")
        self.tabs.addTab(self.tab_dtcs, "⚠️ Falhas (0xA9 UUDT / 0x19 UDS)")
        self.tabs.addTab(self.tab_console, "⌨️ Console GMW3110")
        main.addWidget(self.tabs, 1)

        self._build_tab_dids()
        self._build_tab_dtcs()
        self._build_tab_console()

        self._queue_timer = QTimer(self)
        self._queue_timer.setInterval(130)
        self._queue_timer.timeout.connect(self._process_queues)

        self._tp_timer = QTimer(self)
        self._tp_timer.setInterval(2000)
        self._tp_timer.timeout.connect(self._send_tester_present)

    def _selected_ecu(self) -> dict:
        return self.cb_ecu.currentData()

    def _build_tab_dids(self):
        l = QVBoxLayout(self.tab_dids)
        l.setContentsMargins(6, 6, 6, 6)
        l.setSpacing(6)

        row = QHBoxLayout()
        btn_read_all = QPushButton("📋 Ler Identificação (VIN, PN, HW, Data, Alpha)", self.tab_dids)
        btn_read_all.setStyleSheet("background-color: #2563eb; color: white; padding: 5px 12px; border-radius: 4px; font-weight: bold; font-size: 11px;")
        btn_read_all.clicked.connect(self._read_standard_dids)
        row.addWidget(btn_read_all, 1)

        btn_vin = QPushButton("🚗 VIN (0x1A 90 / UDS)", self.tab_dids)
        btn_vin.setStyleSheet("background-color: #0f766e; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold; font-size: 11px;")
        btn_vin.clicked.connect(lambda: self._request_did(0x90))
        row.addWidget(btn_vin)
        l.addLayout(row)

        self.tbl_dids = QTableWidget(self.tab_dids)
        self.tbl_dids.setColumnCount(4)
        self.tbl_dids.setHorizontalHeaderLabels(["DID", "Parâmetro GMW3110 / UDS", "Valor Decodificado", "HEX Bruto"])
        self.tbl_dids.verticalHeader().setVisible(False)
        self.tbl_dids.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.tbl_dids.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        l.addWidget(self.tbl_dids, 1)

    def _build_tab_dtcs(self):
        l = QVBoxLayout(self.tab_dtcs)
        l.setContentsMargins(6, 6, 6, 6)
        l.setSpacing(6)

        row = QHBoxLayout()
        btn_read_gm = QPushButton("🔍 Ler DTCs GMLAN (0xA9)", self.tab_dtcs)
        btn_read_gm.setToolTip("Envia 0xA9 0x81 0x12 e escuta resposta UUDT (0x5E8/0x54x) e ISO-TP")
        btn_read_gm.setStyleSheet("background-color: #2563eb; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold; font-size: 11px;")
        btn_read_gm.clicked.connect(self._request_gmlan_dtcs)
        row.addWidget(btn_read_gm)

        btn_read_uds = QPushButton("🔍 Ler DTCs UDS (0x19)", self.tab_dtcs)
        btn_read_uds.setToolTip("Envia UDS ReadDTCInformation (0x19 0x02 0xFF) para módulos compatíveis com UDS")
        btn_read_uds.setStyleSheet("background-color: #0284c7; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold; font-size: 11px;")
        btn_read_uds.clicked.connect(self._request_uds_dtcs)
        row.addWidget(btn_read_uds)

        btn_clear = QPushButton("🧹 Limpar (0x04/0x14)", self.tab_dtcs)
        btn_clear.setStyleSheet("background-color: #b91c1c; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold; font-size: 11px;")
        btn_clear.clicked.connect(self._clear_gmlan_dtcs)
        row.addWidget(btn_clear)

        btn_norm = QPushButton("↩️ Normal (0x20)", self.tab_dtcs)
        btn_norm.setStyleSheet("background-color: #3f3f46; color: white; padding: 5px 8px; border-radius: 4px; font-size: 11px;")
        btn_norm.clicked.connect(self._send_return_to_normal)
        row.addWidget(btn_norm)
        l.addLayout(row)

        self.lbl_dtc_info = QLabel("Pronto para ler falhas do módulo selecionado (GMLAN 0xA9 ou UDS 0x19).", self.tab_dtcs)
        self.lbl_dtc_info.setStyleSheet("font-size: 11px; color: #e4e4e7; font-weight: bold;")
        l.addWidget(self.lbl_dtc_info)

        self.tbl_dtcs = QTableWidget(self.tab_dtcs)
        self.tbl_dtcs.setColumnCount(5)
        self.tbl_dtcs.setHorizontalHeaderLabels(["Código", "Sistema", "FTB", "Status", "Descrição"])
        self.tbl_dtcs.verticalHeader().setVisible(False)
        self.tbl_dtcs.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.tbl_dtcs.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        l.addWidget(self.tbl_dtcs, 1)

    def _build_tab_console(self):
        l = QVBoxLayout(self.tab_console)
        l.setContentsMargins(6, 6, 6, 6)
        l.setSpacing(6)

        row = QHBoxLayout()
        self.cb_service = QComboBox(self.tab_console)
        self.cb_service.setStyleSheet("background-color: #27272a; color: white; border: 1px solid #3f3f46; padding: 4px; border-radius: 4px; font-size: 11px;")
        for sid, desc in (
            (0x1A, "0x1A — ReadDataByID (GMLAN 1-byte)"),
            (0x22, "0x22 — ReadDataByID (UDS 2-byte)"),
            (0xA9, "0xA9 — ReadDiagnosticInfo (GMLAN DTC)"),
            (0x19, "0x19 — ReadDTCInformation (UDS DTC)"),
            (0xAA, "0xAA — ReadDataByPacketID (DPID)"),
            (0xAE, "0xAE — DeviceControl (Atuador)"),
            (0x10, "0x10 — InitiateDiagnosticOperation"),
            (0x20, "0x20 — ReturnToNormalMode"),
            (0x3E, "0x3E — TesterPresent"),
        ):
            self.cb_service.addItem(desc, sid)
        row.addWidget(self.cb_service)

        self.txt_params = QLineEdit("90", self.tab_console)
        self.txt_params.setPlaceholderText("Parâmetros HEX (ex: 90 ou F1 90)")
        self.txt_params.setStyleSheet(
            "background-color: #121215; color: #38bdf8; font-family: monospace; font-weight: bold; "
            "border: 1px solid #3f3f46; padding: 4px 6px; border-radius: 4px; font-size: 11px;"
        )
        row.addWidget(self.txt_params, 1)

        btn_send = QPushButton("Enviar", self.tab_console)
        btn_send.setStyleSheet("background-color: #10b981; color: white; font-weight: bold; padding: 5px 14px; border-radius: 4px;")
        btn_send.clicked.connect(self._send_custom_command)
        row.addWidget(btn_send)
        l.addLayout(row)

        self.txt_log = QPlainTextEdit(self.tab_console)
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet(
            "background-color: #0c0c0f; color: #d4d4d8; font-family: monospace; font-size: 11px; "
            "border: 1px solid #27272a; border-radius: 4px;"
        )
        l.addWidget(self.txt_log, 1)

    def _log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.txt_log.appendPlainText(f"[{ts}] {msg}")

    def _send_isotp_sf(self, req_id: int, service_bytes: list[int]):
        length = min(7, len(service_bytes))
        frame = [length] + service_bytes[:7] + [0x00] * (7 - length)
        self.send_can(req_id, frame)
        self._log(f"TX 0x{req_id:03X} -> {' '.join(f'{b:02X}' for b in frame)}")
        if self.chk_sim.isChecked():
            self._simulate_ecu_response(req_id, service_bytes)

    def _request_did(self, did: int):
        ecu = self._selected_ecu()
        self._last_did_requested = did & 0xFF
        self._send_isotp_sf(ecu["req"], [0x1A, did & 0xFF])

    def _read_standard_dids(self):
        self.tbl_dids.setRowCount(0)
        self._did_queue.clear()
        for did in (0x90, 0x97, 0xCB, 0xD1, 0x99, 0x9A, 0xDB):
            self._did_queue.append(did)
        if not self._queue_timer.isActive():
            self._queue_timer.start()

    def _scan_all_ecus(self):
        self._online_ecus.clear()
        self._scan_queue.clear()
        for ecu in core.GMLAN_DIAG_ECUS:
            self._scan_queue.append(ecu)
        self.lbl_scan_status.setText("Varrendo módulos (enviando 0x3E)...")
        if not self._queue_timer.isActive():
            self._queue_timer.start()

    def _process_queues(self):
        if self._scan_queue:
            ecu = self._scan_queue.popleft()
            self._send_isotp_sf(ecu["req"], [0x3E])
            return
        if self._did_queue:
            did = self._did_queue.popleft()
            self._request_did(did)
            return
        self._queue_timer.stop()

    def _request_gmlan_dtcs(self):
        ecu = self._selected_ecu()
        self.tbl_dtcs.setRowCount(0)
        self._seen_dtcs.clear()
        self.lbl_dtc_info.setText(f"Solicitando DTCs GMLAN de {ecu['short']} (0xA9 0x81 0x12)...")
        self._send_isotp_sf(ecu["req"], [0xA9, 0x81, 0x12])

    def _request_uds_dtcs(self):
        ecu = self._selected_ecu()
        self.tbl_dtcs.setRowCount(0)
        self._seen_dtcs.clear()
        self.lbl_dtc_info.setText(f"Solicitando DTCs UDS de {ecu['short']} (0x19 0x02 0xFF)...")
        self._send_isotp_sf(ecu["req"], [0x19, 0x02, 0xFF])

    def _clear_gmlan_dtcs(self):
        ecu = self._selected_ecu()
        self.tbl_dtcs.setRowCount(0)
        self._seen_dtcs.clear()
        self._send_isotp_sf(ecu["req"], [0x04])
        self._send_isotp_sf(ecu["req"], [0x14, 0xFF, 0xFF, 0xFF])
        self.lbl_dtc_info.setText(f"Comandos de limpeza (0x04 / 0x14) enviados para {ecu['short']}.")

    def _send_return_to_normal(self):
        ecu = self._selected_ecu()
        self._send_isotp_sf(ecu["req"], [0x20])

    def _toggle_tester_present(self, checked: bool):
        if checked:
            self.btn_tp.setText("💓 TesterPresent (0x3E): ON")
            self._send_tester_present()
            self._tp_timer.start()
        else:
            self.btn_tp.setText("💓 TesterPresent (0x3E): OFF")
            self._tp_timer.stop()

    def _send_tester_present(self):
        ecu = self._selected_ecu()
        self._send_isotp_sf(ecu["req"], [0x3E])

    def _send_custom_command(self):
        ecu = self._selected_ecu()
        sid = self.cb_service.currentData()
        raw_txt = self.txt_params.text().strip()
        params = []
        if raw_txt:
            for tok in raw_txt.replace(",", " ").split():
                try:
                    params.append(int(tok, 16) & 0xFF)
                except ValueError:
                    self._log(f"⚠️ Parâmetro HEX inválido ignorado: '{tok}'")
                    return
        self._send_isotp_sf(ecu["req"], [sid] + params)

    def _upsert_did_row(self, did: int, raw: list[int], is_uds_2byte: bool = False):
        if is_uds_2byte:
            name, _ = core.UDS_DIDS_2BYTE.get(did, (f"UDS DID 0x{did:04X}", "hex"))
            did_str = f"0x{did:04X}"
            is_vin = (did == 0xF190)
        else:
            name, _ = core.GMW3110_DIDS.get(did, (f"DID 0x{did:02X}", "hex"))
            did_str = f"0x{did:02X}"
            is_vin = (did == 0x90)

        decoded = core.format_gm_did_value(did, raw, is_uds_2byte=is_uds_2byte)
        hex_str = " ".join(f"{b:02X}" for b in raw)

        target_row = -1
        for r in range(self.tbl_dids.rowCount()):
            it = self.tbl_dids.item(r, 0)
            if it and it.text() == did_str:
                target_row = r
                break
        if target_row < 0:
            target_row = self.tbl_dids.rowCount()
            self.tbl_dids.insertRow(target_row)

        mono = QFont("Monospace", 9)
        for c, txt in enumerate((did_str, name, decoded, hex_str)):
            it = QTableWidgetItem(txt)
            if c in (0, 3):
                it.setFont(mono)
            if c == 2:
                it.setForeground(QColor("#34d399" if is_vin else "#fde68a"))
            self.tbl_dids.setItem(target_row, c, it)

    def _add_dtc_row(self, dtc: dict):
        key = f"{dtc['full_code']}|{dtc['status_hex']}"
        if key in self._seen_dtcs:
            return
        self._seen_dtcs.add(key)
        r = self.tbl_dtcs.rowCount()
        self.tbl_dtcs.insertRow(r)
        vals = (dtc["full_code"], dtc["system"], dtc["ftb"], dtc["status_text"], dtc["description"])
        for c, txt in enumerate(vals):
            it = QTableWidgetItem(txt)
            if c == 0:
                it.setForeground(QColor("#f87171"))
            self.tbl_dtcs.setItem(r, c, it)

    def _mark_ecu_online(self, ecu: dict, rx_id: int):
        self._online_ecus.add(f"{ecu['short']}(0x{rx_id:03X})")
        self.lbl_scan_status.setText(
            f"🟢 Módulos respondendo ({len(self._online_ecus)}): " + ", ".join(sorted(self._online_ecus))
        )
        self.lbl_scan_status.setStyleSheet("font-size: 10px; color: #34d399; font-weight: bold;")

    def on_can_frame(self, can_id: int, freq: float, payload: list[int]):
        if not payload:
            return

        # 1. Resposta UUDT GMW3110 para DTCs (0x5E8, 0x541, 0x543, 0x547, etc.)
        if can_id in self._ecu_by_uudt and len(payload) >= 5 and payload[0] == 0x81:
            ecu = self._ecu_by_uudt[can_id]
            self._mark_ecu_online(ecu, ecu["resp"])
            hi, lo, ftb, st = payload[1], payload[2], payload[3], payload[4]
            self._log(f"RX UUDT 0x{can_id:03X} ({ecu['short']}): {' '.join(f'{b:02X}' for b in payload)}")
            if hi == 0x00 and lo == 0x00:
                total = self.tbl_dtcs.rowCount()
                if total == 0:
                    self.lbl_dtc_info.setText(f"✅ Nenhum DTC ativo encontrado em {ecu['short']} (UUDT).")
                else:
                    self.lbl_dtc_info.setText(f"⚠️ {total} código(s) DTC lido(s) de {ecu['short']} (UUDT).")
                return
            dtc = core.decode_gmlan_dtc(hi, lo, ftb, st)
            self._add_dtc_row(dtc)
            self.lbl_dtc_info.setText(f"⚠️ {self.tbl_dtcs.rowCount()} código(s) DTC lido(s) de {ecu['short']} (UUDT)...")
            return

        # 2. Resposta ISO-TP padrão (0x7E8, 0x641, etc.)
        if can_id not in self._ecu_by_resp:
            return

        ecu = self._ecu_by_resp[can_id]
        self._mark_ecu_online(ecu, can_id)

        complete_msg, need_fc = self.reassembler.feed(can_id, payload)
        if need_fc:
            fc = [0x30, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]
            self.send_can(ecu["req"], fc)
            self._log(f"TX FC 0x{ecu['req']:03X} -> 30 00 00 (continuar multi-frame)")
            if self.chk_sim.isChecked() and can_id in self._sim_pending_cf:
                cfs = self._sim_pending_cf.pop(can_id)
                for cf in cfs:
                    self.on_can_frame(can_id, 20.0, cf)
            return

        if not complete_msg:
            return

        sid = complete_msg[0]
        self._log(f"RX 0x{can_id:03X} ({ecu['short']}) [{len(complete_msg)}B]: {' '.join(f'{b:02X}' for b in complete_msg)}")

        # Resposta Negativa (0x7F) com fallback automático 0x1A 0x90 -> UDS 0x22 0xF190
        if sid == 0x7F and len(complete_msg) >= 3:
            req_sid = complete_msg[1]
            nrc = complete_msg[2]
            nrc_desc = core.GMW3110_NRCS.get(nrc, "Desconhecido")
            self._log(f"  ⚠️ NRC 0x{nrc:02X} ({nrc_desc}) para serviço 0x{req_sid:02X}")
            if req_sid == 0x1A and nrc in (0x11, 0x31) and self._last_did_requested == 0x90:
                self._last_did_requested = None
                self._log("  ↳ Tentando fallback automático UDS para VIN (0x22 0xF1 0x90)...")
                self._send_isotp_sf(ecu["req"], [0x22, 0xF1, 0x90])
            return

        # Resposta Positiva 0x1A -> 0x5A (GMLAN 1-byte DID)
        if sid == 0x5A and len(complete_msg) >= 2:
            did = complete_msg[1]
            data = complete_msg[2:]
            self._upsert_did_row(did, data, is_uds_2byte=False)
            self._log(f"  ✓ DID 0x{did:02X} = {core.format_gm_did_value(did, data)}")
            return

        # Resposta Positiva 0x22 -> 0x62 (UDS 2-byte DID)
        if sid == 0x62 and len(complete_msg) >= 3:
            did16 = (complete_msg[1] << 8) | complete_msg[2]
            data = complete_msg[3:]
            self._upsert_did_row(did16, data, is_uds_2byte=True)
            self._log(f"  ✓ UDS DID 0x{did16:04X} = {core.format_gm_did_value(did16, data, is_uds_2byte=True)}")
            return

        # Resposta Positiva 0x19 -> 0x59 (UDS ReadDTCInformation: [0x59, 0x02, avail_mask, hi, lo, ftb, st, ...])
        if sid == 0x59 and len(complete_msg) >= 3:
            raw_dtcs = complete_msg[3:]
            idx = 0
            while idx + 3 < len(raw_dtcs):
                hi, lo, ftb, st = raw_dtcs[idx:idx + 4]
                idx += 4
                if hi == 0x00 and lo == 0x00:
                    continue
                self._add_dtc_row(core.decode_gmlan_dtc(hi, lo, ftb, st))
            total = self.tbl_dtcs.rowCount()
            self.lbl_dtc_info.setText(
                f"⚠️ {total} código(s) DTC UDS decodificado(s) de {ecu['short']}."
                if total > 0 else f"✅ Nenhum DTC ativo encontrado em {ecu['short']} (UDS)."
            )
            return

        # Resposta Positiva 0xA9 -> 0xE9 ou 0x81 via ISO-TP
        if sid in (0xE9, 0x81):
            raw_dtcs = complete_msg[2:] if (sid == 0xE9 and len(complete_msg) >= 2) else complete_msg[1:]
            idx = 0
            while idx + 3 < len(raw_dtcs):
                hi, lo, ftb, st = raw_dtcs[idx:idx + 4]
                idx += 4
                if hi == 0x00 and lo == 0x00:
                    continue
                self._add_dtc_row(core.decode_gmlan_dtc(hi, lo, ftb, st))
            total = self.tbl_dtcs.rowCount()
            self.lbl_dtc_info.setText(
                f"⚠️ {total} código(s) DTC decodificado(s) de {ecu['short']}."
                if total > 0 else f"✅ Nenhum DTC ativo encontrado em {ecu['short']}."
            )
            return

        if sid == 0x7E:
            self._log(f"  ✓ {ecu['short']} respondeu TesterPresent OK (Online)")

    # ------------------------------------------------------------------
    # Simulador de ECU com ISO-TP Multi-Frame + UUDT Real
    # ------------------------------------------------------------------
    def _simulate_ecu_response(self, req_id: int, service_bytes: list[int]):
        ecu = self._ecu_by_req.get(req_id)
        if not ecu or not service_bytes:
            return
        resp_id = ecu["resp"]
        uudt_id = ecu["uudt"]
        sid = service_bytes[0]

        def send_isotp_reply(payload_bytes: list[int]):
            if len(payload_bytes) <= 7:
                sf = [len(payload_bytes)] + payload_bytes + [0x00] * (7 - len(payload_bytes))
                self.on_can_frame(resp_id, 20.0, sf)
            else:
                total = len(payload_bytes)
                ff = [0x10 | ((total >> 8) & 0x0F), total & 0xFF] + payload_bytes[:6]
                rest = payload_bytes[6:]
                cfs = []
                sn = 1
                for i in range(0, len(rest), 7):
                    chunk = rest[i:i + 7]
                    cfs.append([(0x20 | (sn & 0x0F))] + chunk + [0x00] * (7 - len(chunk)))
                    sn = (sn + 1) & 0x0F
                self._sim_pending_cf[resp_id] = cfs
                self.on_can_frame(resp_id, 20.0, ff)

        if sid == 0x3E:
            if ecu["short"] in ("ECM", "BCM", "EBCM", "IPC", "RADIO", "PSCM"):
                send_isotp_reply([0x7E])
        elif sid == 0x1A and len(service_bytes) >= 2:
            did = service_bytes[1]
            sim_dids = {
                0x90: [ord(c) for c in "1G1XX000000000001"],
                0x97: [ord(c) for c in f"GMLAN-{ecu['short']}-GLOBALA"],
                0xCB: [0x00, 0xC1, 0x9B, 0x42],
                0xD1: [0x00, 0xBF, 0x45, 0x10],
                0x99: [0x20, 0x24, 0x09, 0x18],
                0x9A: [0x00],
                0xDB: [ord("A"), ord("B")],
            }
            if did in sim_dids:
                send_isotp_reply([0x5A, did] + sim_dids[did])
            else:
                send_isotp_reply([0x7F, 0x1A, 0x31])
        elif sid == 0x22 and len(service_bytes) >= 3:
            did16 = (service_bytes[1] << 8) | service_bytes[2]
            if did16 == 0xF190:
                send_isotp_reply([0x62, 0xF1, 0x90] + [ord(c) for c in "1G1XX000000000001"])
            else:
                send_isotp_reply([0x7F, 0x22, 0x31])
        elif sid == 0xA9:
            # Simula resposta UUDT real em 0x5E8 / 0x54x (um frame por DTC + terminador 0x00 0x00)
            for frame in (
                [0x81, 0x03, 0x00, 0x00, 0x89, 0x00, 0x00, 0x00],  # P0300
                [0x81, 0xC1, 0x40, 0x00, 0x28, 0x00, 0x00, 0x00],  # U0140
                [0x81, 0x93, 0x25, 0x03, 0x08, 0x00, 0x00, 0x00],  # B1325-03
                [0x81, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00],  # Fim da lista
            ):
                self.on_can_frame(uudt_id, 20.0, frame)
        elif sid == 0x19:
            send_isotp_reply([
                0x59, 0x02, 0xFF,
                0x03, 0x00, 0x00, 0x89,
                0xC1, 0x40, 0x00, 0x28,
            ])
        elif sid in (0x04, 0x14):
            send_isotp_reply([sid + 0x40])
        elif sid == 0x20:
            send_isotp_reply([0x60])
        else:
            send_isotp_reply([0x7F, sid, 0x11])

    def get_custom_config(self) -> dict:
        return {"ecu_index": self.cb_ecu.currentIndex(), "simulate": self.chk_sim.isChecked()}

    def set_custom_config(self, config: dict):
        if "ecu_index" in config:
            idx = int(config["ecu_index"])
            if 0 <= idx < self.cb_ecu.count():
                self.cb_ecu.setCurrentIndex(idx)
        if config.get("simulate"):
            self.chk_sim.setChecked(True)

    def on_close(self):
        self._queue_timer.stop()
        self._tp_timer.stop()
