"""
gmlan_header_decoder.py — Decodificador de Cabeçalhos GMLAN 29-bit / 11-bit e Monitor de ECUs.

Funcionalidades:
- Inspetor interativo de bits 29-bit (Priority [28:26] | Arbitration ID [25:13] | Source ECU [12:0])
- Decodificação ao vivo de frames GMLAN SWCAN (29-bit) e HS-CAN (11-bit Global A / PPEI)
- Mapa de Topologia de ECUs descobertas automaticamente no barramento (BCM, ECM, IPC, Radio, HVAC, etc.)
- Filtros por tipo de barramento e busca instantânea
- Guia Técnico GMLAN integrado e simulador de bancada
"""
from __future__ import annotations

import os
import sys
import time
import math
import importlib.util

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QComboBox, QCheckBox, QTabWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QFrame, QDialog, QTextBrowser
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


class GMLANDocDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Guia Técnico — Protocolo GMLAN (GMW3104 / GMW3110)")
        self.resize(740, 560)
        self.setStyleSheet("QDialog { background-color: #18181b; color: #e4e4e7; font-family: 'Segoe UI', sans-serif; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)

        title = QLabel("📖 Referência Técnica GMLAN — SWCAN 29-bit, HS-CAN 11-bit & GMW3110", self)
        title.setStyleSheet("font-size: 14px; font-weight: bold; color: #38bdf8;")
        layout.addWidget(title)

        browser = QTextBrowser(self)
        browser.setStyleSheet(
            "QTextBrowser { background-color: #202024; color: #d4d4d8; border: 1px solid #3f3f46; "
            "border-radius: 6px; padding: 12px; font-size: 12px; }"
        )
        browser.setHtml(core.GMLAN_DOC_HTML)
        layout.addWidget(browser, 1)

        btn = QPushButton("Fechar", self)
        btn.setStyleSheet("background-color: #3b82f6; color: white; font-weight: bold; padding: 6px 16px; border-radius: 4px;")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignRight)


class GMLANHeaderDecoderWidget(CustomWidgetBase):
    WIDGET_NAME = "GMLAN 29-bit Decoder & Mapa de ECUs"
    WIDGET_DESC = "Decodifica cabeçalhos GMLAN 29-bit (Priority/ArbID/ECU), frames HS-CAN e descobre módulos na rede"
    DEFAULT_SIZE = (640, 460)

    def init_ui(self):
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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # --- Cabeçalho ---
        hdr = QHBoxLayout()
        lbl_title = QLabel("🧬 GMLAN 29-bit Header & ECU Monitor", self)
        lbl_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        hdr.addWidget(lbl_title)
        hdr.addStretch()

        self.chk_sim = QCheckBox("Simular GMLAN", self)
        self.chk_sim.setStyleSheet("font-size: 11px; color: #a1a1aa;")
        self.chk_sim.toggled.connect(self._toggle_sim)
        hdr.addWidget(self.chk_sim)

        self.btn_pause = QPushButton("⏸ Pausar", self)
        self.btn_pause.setCheckable(True)
        self.btn_pause.setStyleSheet(
            "QPushButton { background-color: #27272a; color: #e4e4e7; padding: 3px 10px; border-radius: 4px; font-size: 11px; }"
            "QPushButton:checked { background-color: #d97706; color: white; font-weight: bold; }"
        )
        self.btn_pause.toggled.connect(lambda c: self.btn_pause.setText("▶ Retomar" if c else "⏸ Pausar"))
        hdr.addWidget(self.btn_pause)

        btn_clear = QPushButton("Limpar", self)
        btn_clear.setStyleSheet("background-color: #27272a; color: #e4e4e7; padding: 3px 10px; border-radius: 4px; font-size: 11px;")
        btn_clear.clicked.connect(self._clear_all)
        hdr.addWidget(btn_clear)

        btn_doc = QPushButton("📖 Guia GMLAN", self)
        btn_doc.setStyleSheet(
            "background-color: #1e293b; color: #38bdf8; border: 1px solid #38bdf8; "
            "padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold;"
        )
        btn_doc.clicked.connect(lambda: GMLANDocDialog(self).exec())
        hdr.addWidget(btn_doc)
        layout.addLayout(hdr)

        # --- Card Inspetor Interativo de 29-bit ---
        insp_frame = QFrame(self)
        insp_frame.setStyleSheet(
            "QFrame { background-color: #18181b; border: 1px solid #2e323c; border-radius: 6px; padding: 6px; }"
        )
        insp_l = QVBoxLayout(insp_frame)
        insp_l.setContentsMargins(8, 6, 8, 6)
        insp_l.setSpacing(4)

        top_insp = QHBoxLayout()
        lbl_id_cap = QLabel("Inspetor de ID (clique numa linha ou digite HEX):", insp_frame)
        lbl_id_cap.setStyleSheet("font-size: 10px; color: #a1a1aa; font-weight: bold;")
        top_insp.addWidget(lbl_id_cap)

        self.txt_inspect_id = QLineEdit("10242040", insp_frame)
        self.txt_inspect_id.setFixedWidth(105)
        self.txt_inspect_id.setStyleSheet(
            "background-color: #09090b; color: #38bdf8; font-family: monospace; font-weight: bold; "
            "border: 1px solid #3f3f46; border-radius: 4px; padding: 2px 6px; font-size: 11px;"
        )
        self.txt_inspect_id.textChanged.connect(self._inspect_manual_id)
        top_insp.addWidget(self.txt_inspect_id)
        top_insp.addStretch()

        self.lbl_bit_legend = QLabel(
            "<span style='color:#f59e0b;'>■ Prio(3b)</span>  "
            "<span style='color:#38bdf8;'>■ ArbID(13b)</span>  "
            "<span style='color:#34d399;'>■ ECU(13b)</span>",
            insp_frame
        )
        self.lbl_bit_legend.setStyleSheet("font-size: 10px;")
        top_insp.addWidget(self.lbl_bit_legend)
        insp_l.addLayout(top_insp)

        self.lbl_bits = QLabel("", insp_frame)
        self.lbl_bits.setStyleSheet("font-family: monospace; font-size: 12px; background-color: #09090b; padding: 4px 8px; border-radius: 4px;")
        insp_l.addWidget(self.lbl_bits)

        self.lbl_inspect_summary = QLabel("", insp_frame)
        self.lbl_inspect_summary.setStyleSheet("font-size: 11px; color: #e4e4e7;")
        self.lbl_inspect_summary.setWordWrap(True)
        insp_l.addWidget(self.lbl_inspect_summary)

        layout.addWidget(insp_frame)

        # --- Abas ---
        self.tabs = QTabWidget(self)
        self.tab_stream = QWidget()
        self.tab_ecus = QWidget()
        self.tabs.addTab(self.tab_stream, "📡 Frames Decodificados")
        self.tabs.addTab(self.tab_ecus, "🗺️ Mapa de ECUs na Rede")
        layout.addWidget(self.tabs, 1)

        self._build_stream_tab()
        self._build_ecu_tab()

        # Estado interno
        self._frames_by_id: dict[int, dict] = {}
        self._ecus_seen: dict[str, dict] = {}
        self._row_for_id: dict[int, int] = {}
        self._sim_t = 0.0

        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(250)
        self._ui_timer.timeout.connect(self._refresh_tables)
        self._ui_timer.start()

        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(120)
        self._sim_timer.timeout.connect(self._sim_tick)

        self._inspect_manual_id("10242040")

    def _build_stream_tab(self):
        l = QVBoxLayout(self.tab_stream)
        l.setContentsMargins(6, 6, 6, 6)
        l.setSpacing(6)

        flt_row = QHBoxLayout()
        self.cb_bus_filter = QComboBox(self.tab_stream)
        self.cb_bus_filter.addItems(["Todos os Frames", "Somente 29-bit (SWCAN)", "Somente 11-bit (HS-CAN)", "Somente Conhecidos"])
        self.cb_bus_filter.setStyleSheet("background-color: #27272a; color: white; border: 1px solid #3f3f46; padding: 3px 6px; border-radius: 4px; font-size: 11px;")
        self.cb_bus_filter.currentIndexChanged.connect(self._rebuild_stream_table)
        flt_row.addWidget(self.cb_bus_filter)

        self.txt_search = QLineEdit(self.tab_stream)
        self.txt_search.setPlaceholderText("Filtrar por ID, ECU (BCM, ECM, IPC...) ou mensagem...")
        self.txt_search.setStyleSheet("background-color: #202024; color: white; border: 1px solid #3f3f46; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
        self.txt_search.textChanged.connect(self._rebuild_stream_table)
        flt_row.addWidget(self.txt_search, 1)

        self.lbl_count = QLabel("0 IDs", self.tab_stream)
        self.lbl_count.setStyleSheet("font-size: 10px; color: #a1a1aa; font-weight: bold;")
        flt_row.addWidget(self.lbl_count)
        l.addLayout(flt_row)

        self.tbl_stream = QTableWidget(self.tab_stream)
        self.tbl_stream.setColumnCount(7)
        self.tbl_stream.setHorizontalHeaderLabels(["ID CAN", "Prio / ArbID", "ECU", "Mensagem", "Decodificação ao Vivo", "HEX", "Hz"])
        self.tbl_stream.verticalHeader().setVisible(False)
        self.tbl_stream.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_stream.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.tbl_stream.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_stream.cellClicked.connect(self._on_stream_row_clicked)
        l.addWidget(self.tbl_stream, 1)

    def _build_ecu_tab(self):
        l = QVBoxLayout(self.tab_ecus)
        l.setContentsMargins(6, 6, 6, 6)
        l.setSpacing(6)

        lbl_info = QLabel(
            "Módulos GM detectados automaticamente a partir do Source ID (29-bit SWCAN) e dos broadcasts PPEI (11-bit HS-CAN):",
            self.tab_ecus
        )
        lbl_info.setStyleSheet("font-size: 11px; color: #a1a1aa;")
        lbl_info.setWordWrap(True)
        l.addWidget(lbl_info)

        self.tbl_ecus = QTableWidget(self.tab_ecus)
        self.tbl_ecus.setColumnCount(6)
        self.tbl_ecus.setHorizontalHeaderLabels(["Status", "Sigla", "Módulo / ECU", "Barramento", "IDs Únicos", "Frames"])
        self.tbl_ecus.verticalHeader().setVisible(False)
        self.tbl_ecus.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.tbl_ecus.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        l.addWidget(self.tbl_ecus, 1)

    def _inspect_manual_id(self, text: str):
        clean = text.strip().lower().replace("0x", "")
        if not clean:
            return
        try:
            can_id = int(clean, 16)
        except ValueError:
            self.lbl_bits.setText("<span style='color:#f87171;'>Hex inválido</span>")
            return

        if core.is_gmlan_29bit(can_id):
            h = core.decode_gmlan_29bit_header(can_id)
            self.lbl_bits.setText(core.format_29bit_binary_html(can_id))
            vnmf_tag = "  <b style='color:#f59e0b;'>[VNMF / Rede]</b>" if h.is_vnmf else ""
            self.lbl_inspect_summary.setText(
                f"<b>29-bit GMLAN</b> • Prio: <b style='color:#f59e0b;'>{h.priority}</b> • "
                f"ArbID: <b style='color:#38bdf8;'>0x{h.arb_id:03X}</b> ({h.msg_name}) • "
                f"Origem: <b style='color:#34d399;'>0x{h.source_id:02X} — {h.ecu_name}</b>{vnmf_tag}"
            )
        else:
            bits11 = f"{can_id & 0x7FF:011b}"
            self.lbl_bits.setText(f"<span style='color:#60a5fa; font-weight:bold;'>11-bit STD: {bits11}</span>  (0x{can_id:03X})")
            if can_id in core.GMLAN_11BIT_HSCAN_IDS:
                mname, ecu, cat = core.GMLAN_11BIT_HSCAN_IDS[can_id]
                self.lbl_inspect_summary.setText(
                    f"<b>11-bit HS-CAN</b> • Origem: <b style='color:#34d399;'>{ecu}</b> • "
                    f"Mensagem: <b style='color:#38bdf8;'>{mname}</b> [{cat}]"
                )
            else:
                self.lbl_inspect_summary.setText(f"<b>11-bit Padrão</b> • ID <code>0x{can_id:03X}</code> (não catalogado no perfil PPEI)")

    def _on_stream_row_clicked(self, row: int, _col: int):
        item = self.tbl_stream.item(row, 0)
        if item:
            self.txt_inspect_id.setText(item.text().replace("0x", ""))

    def on_can_frame(self, can_id: int, freq: float, payload: list[int]):
        if getattr(self, "btn_pause", None) and self.btn_pause.isChecked():
            return
        now = time.time()
        is_ext = core.is_gmlan_29bit(can_id)

        if is_ext:
            h = core.decode_gmlan_29bit_header(can_id)
            bus_type = "29-bit SWCAN"
            prio_arb = f"P{h.priority} | 0x{h.arb_id:03X}"
            ecu_short = h.ecu_short
            ecu_full = h.ecu_name
            msg_name = h.msg_name
            known = (h.arb_id in core.GMLAN_29BIT_ARBIDS) or h.is_vnmf
        else:
            bus_type = "11-bit HS-CAN"
            prio_arb = "STD 11-bit"
            if can_id in core.GMLAN_11BIT_HSCAN_IDS:
                msg_name, ecu_short, _cat = core.GMLAN_11BIT_HSCAN_IDS[can_id]
                ecu_full = f"{ecu_short} (HS-CAN)"
                known = True
            else:
                msg_name, ecu_short, ecu_full = "Desconhecido", "?", "Módulo HS-CAN Desconhecido"
                known = False

        summary = core.decode_gmlan_frame_summary(can_id, payload)
        hex_str = " ".join(f"{b:02X}" for b in payload)

        rec = self._frames_by_id.get(can_id)
        if rec is None:
            rec = {"count": 0}
            self._frames_by_id[can_id] = rec
        rec.update({
            "can_id": can_id,
            "is_ext": is_ext,
            "known": known,
            "prio_arb": prio_arb,
            "ecu": ecu_short,
            "msg_name": msg_name,
            "summary": summary,
            "hex": hex_str,
            "freq": freq,
            "ts": now,
            "count": rec["count"] + 1,
        })

        # Atualizar mapa de ECUs
        ecu_key = f"{ecu_short}|{bus_type}"
        ecu_rec = self._ecus_seen.get(ecu_key)
        if ecu_rec is None:
            ecu_rec = {"short": ecu_short, "name": ecu_full, "bus": bus_type, "ids": set(), "count": 0, "ts": now}
            self._ecus_seen[ecu_key] = ecu_rec
        ecu_rec["ids"].add(can_id)
        ecu_rec["count"] += 1
        ecu_rec["ts"] = now

    def _matches_filter(self, rec: dict) -> bool:
        mode = self.cb_bus_filter.currentIndex()
        if mode == 1 and not rec["is_ext"]:
            return False
        if mode == 2 and rec["is_ext"]:
            return False
        if mode == 3 and not rec["known"]:
            return False

        q = self.txt_search.text().strip().lower()
        if q:
            id_txt = f"0x{rec['can_id']:08x}" if rec["is_ext"] else f"0x{rec['can_id']:03x}"
            hay = f"{id_txt} {rec['prio_arb']} {rec['ecu']} {rec['msg_name']} {rec['summary']}".lower()
            if q not in hay:
                return False
        return True

    def _rebuild_stream_table(self):
        self.tbl_stream.setRowCount(0)
        self._row_for_id.clear()
        self._refresh_tables()

    def _refresh_tables(self):
        # 1. Stream
        visible_ids = [cid for cid, rec in sorted(self._frames_by_id.items()) if self._matches_filter(rec)]
        self.lbl_count.setText(f"{len(visible_ids)} / {len(self._frames_by_id)} IDs")

        if set(visible_ids) != set(self._row_for_id.keys()):
            self.tbl_stream.setRowCount(len(visible_ids))
            self._row_for_id = {cid: row for row, cid in enumerate(visible_ids)}

        mono = QFont("Monospace", 9)
        for cid in visible_ids:
            row = self._row_for_id[cid]
            rec = self._frames_by_id[cid]
            id_str = f"0x{cid:08X}" if rec["is_ext"] else f"0x{cid:03X}"
            vals = [id_str, rec["prio_arb"], rec["ecu"], rec["msg_name"], rec["summary"], rec["hex"], f"{rec['freq']:.1f}"]
            for col, text in enumerate(vals):
                item = self.tbl_stream.item(row, col)
                if item is None:
                    item = QTableWidgetItem(text)
                    if col in (0, 1, 5):
                        item.setFont(mono)
                    if col == 0:
                        item.setForeground(QColor("#38bdf8" if rec["is_ext"] else "#60a5fa"))
                    elif col == 2:
                        item.setForeground(QColor("#34d399"))
                    elif col == 4 and rec["known"]:
                        item.setForeground(QColor("#fde68a"))
                    self.tbl_stream.setItem(row, col, item)
                elif item.text() != text:
                    item.setText(text)

        # 2. Mapa de ECUs
        now = time.time()
        ecus_sorted = sorted(self._ecus_seen.values(), key=lambda e: (-e["count"], e["short"]))
        self.tbl_ecus.setRowCount(len(ecus_sorted))
        for r, e in enumerate(ecus_sorted):
            active = (now - e["ts"]) < 2.5
            st_txt = "🟢 Online" if active else "⚪ Idle"
            vals = [st_txt, e["short"], e["name"], e["bus"], str(len(e["ids"])), str(e["count"])]
            for c, txt in enumerate(vals):
                it = self.tbl_ecus.item(r, c)
                if it is None:
                    it = QTableWidgetItem(txt)
                    self.tbl_ecus.setItem(r, c, it)
                elif it.text() != txt:
                    it.setText(txt)

    def _clear_all(self):
        self._frames_by_id.clear()
        self._ecus_seen.clear()
        self._row_for_id.clear()
        self.tbl_stream.setRowCount(0)
        self.tbl_ecus.setRowCount(0)
        self.lbl_count.setText("0 IDs")

    def _toggle_sim(self, checked: bool):
        if checked:
            self._sim_timer.start()
        else:
            self._sim_timer.stop()

    def _sim_tick(self):
        self._sim_t += 0.12
        rpm = int(900 + 2600 * (0.5 + 0.5 * math.sin(self._sim_t * 0.7)))
        spd_kmh = max(0.0, 45.0 + 40.0 * math.sin(self._sim_t * 0.45))
        rpm_raw = rpm * 4
        spd_raw = int(spd_kmh * 64)
        angle_raw = int(math.sin(self._sim_t * 0.9) * 180 * 16) & 0xFFFF

        # Frames 29-bit SWCAN realistas
        self.on_can_frame(0x10242040, 10.0, [0x02, 0x00, 0x00, 0x00])  # BCM Ignition RUN
        door_mask = 0x01 if int(self._sim_t) % 10 < 3 else 0x00
        self.on_can_frame(0x10248040, 5.0, [door_mask, 0x00, 0x00, 0x00])  # BCM Doors
        self.on_can_frame(0x102CC040, 10.0, [(spd_raw >> 8) & 0xFF, spd_raw & 0xFF, 0x00, 0x00])  # Speed bridged
        self.on_can_frame(0x102CA040, 10.0, [(rpm_raw >> 8) & 0xFF, rpm_raw & 0xFF, 0x00, 0x00])  # RPM bridged
        self.on_can_frame(0x10316058, 2.0, [3, 44, 0x01, 0x00])  # HVAC 22.0°C Fan 3 A/C ON
        swc = 0x01 if int(self._sim_t * 2) % 9 == 0 else 0x00
        self.on_can_frame(0x100D0060, 5.0, [swc, 0x00])  # IPC Steering Wheel Control
        self.on_can_frame(0x10620040, 1.0, [0x01, 0x40, 0x00, 0x00])  # VNMF BCM

        # Frames 11-bit HS-CAN Global A
        self.on_can_frame(0x0C9, 50.0, [0x80, (rpm_raw >> 8) & 0xFF, rpm_raw & 0xFF, 0x00, int(rpm / 60) & 0xFF, 0x00, 0x00, 0x00])
        self.on_can_frame(0x3E9, 25.0, [(spd_raw >> 8) & 0x7F, spd_raw & 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        self.on_can_frame(0x1E5, 50.0, [0x00, (angle_raw >> 8) & 0xFF, angle_raw & 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00])
        self.on_can_frame(0x1F1, 10.0, [0x02, 0x00, 0x00, 0x00])  # Ignição RUN HS-CAN
        self.on_can_frame(0x4C1, 2.0, [0x00, 0x00, 90 + 40, 32 + 40, 26 + 40, 0x00, 0x00, 0x00])

    def get_custom_config(self) -> dict:
        return {
            "bus_filter": self.cb_bus_filter.currentIndex(),
            "inspect_id": self.txt_inspect_id.text().strip(),
            "simulate": self.chk_sim.isChecked(),
        }

    def set_custom_config(self, config: dict):
        if "bus_filter" in config:
            self.cb_bus_filter.setCurrentIndex(int(config["bus_filter"]))
        if "inspect_id" in config:
            self.txt_inspect_id.setText(str(config["inspect_id"]))
        if config.get("simulate"):
            self.chk_sim.setChecked(True)

    def on_close(self):
        self._ui_timer.stop()
        self._sim_timer.stop()
