"""
gmlan_body_comfort.py — Monitor & Controlador GMLAN (Carroceria, Portas, Luzes, Volante e HVAC).

Compatível com múltiplos perfis GMLAN (Global A Low-Speed SW-CAN, Legacy SW-CAN e sinais HS-CAN):
- Ignição: SWCAN ArbID 0x121 / 0x012 e HS-CAN 0x1F1 (OFF / ACC / RUN / CRANK)
- Portas: Global A LS por porta (ArbID 0x300..0x304) + BCM combinado (ArbID 0x124)
- Luzes & Setas: Global A LS Blinker (ArbID 0x100) + combinado (ArbID 0x10A) + Freio HS-CAN (0x0C9 / 0x0F1)
- Botões do Volante (SWC): ArbID 0x068 / 0x21C e HS-CAN 0x1E1
- HVAC: ArbID 0x18B | Odômetro: ArbID 0x160 | VIN Broadcast: ArbID 0x154 / 0x157
- Permite remapear ArbIDs via botão direito -> Configurar para qualquer variante GMLAN.
"""
from __future__ import annotations

import os
import sys
import importlib.util

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QLabel, QPushButton,
    QFrame, QCheckBox, QProgressBar, QLineEdit
)
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QPen, QBrush, QColor, QFont, QPainterPath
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


class CarBodySchematic(QWidget):
    """Vista superior interativa do veículo desenhada em QPainter (Portas, Travas, Luzes e Setas)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(175, 220)
        self.doors = {"fl": False, "fr": False, "rl": False, "rr": False, "trunk": False, "hood": False}
        self.locked = False
        self.lights = {
            "left": False, "right": False, "hazard": False,
            "parking": False, "low": False, "high": False, "fog": False, "brake": False
        }
        self._blink_on = True

    def set_blink(self, on: bool):
        if self.lights["left"] or self.lights["right"] or self.lights["hazard"]:
            self._blink_on = on
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx = w / 2.0
        car_w = min(w * 0.48, 86.0)
        car_h = min(h * 0.72, 162.0)
        top = (h - car_h) / 2.0 + 4
        left = cx - car_w / 2.0

        if self.lights["low"] or self.lights["high"]:
            beam_h = 34 if self.lights["high"] else 20
            beam_col = QColor(56, 189, 248, 95) if self.lights["high"] else QColor(253, 224, 71, 80)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(beam_col))
            for bx in (left + 12, left + car_w - 12):
                path = QPainterPath()
                path.moveTo(bx - 5, top + 3)
                path.lineTo(bx + 5, top + 3)
                path.lineTo(bx + 15, top - beam_h)
                path.lineTo(bx - 15, top - beam_h)
                path.closeSubpath()
                p.drawPath(path)

        body_rect = QRectF(left, top, car_w, car_h)
        p.setPen(QPen(QColor("#52525b"), 2))
        p.setBrush(QBrush(QColor("#202026")))
        p.drawRoundedRect(body_rect, 18, 22)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#0f172a")))
        p.drawRoundedRect(QRectF(left + 9, top + 34, car_w - 18, 26), 6, 6)
        p.drawRoundedRect(QRectF(left + 11, top + car_h - 46, car_w - 22, 20), 5, 5)

        if self.doors["hood"]:
            p.setPen(QPen(QColor("#f59e0b"), 2))
            p.setBrush(QBrush(QColor(245, 158, 11, 80)))
            p.drawRoundedRect(QRectF(left + 6, top + 4, car_w - 12, 26), 8, 8)

        if self.doors["trunk"]:
            p.setPen(QPen(QColor("#ef4444"), 2))
            p.setBrush(QBrush(QColor(239, 68, 68, 95)))
            p.drawRoundedRect(QRectF(left + 6, top + car_h - 22, car_w - 12, 20), 6, 6)

        door_defs = [
            ("fl", left, top + 44, -1, 34),
            ("fr", left + car_w, top + 44, +1, 34),
            ("rl", left, top + 84, -1, 32),
            ("rr", left + car_w, top + 84, +1, 32),
        ]
        for key, x0, y0, side_sign, dlen in door_defs:
            is_open = self.doors[key]
            p.setPen(QPen(QColor("#ef4444" if is_open else "#52525b"), 4 if is_open else 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if is_open:
                p.drawLine(QPointF(x0, y0), QPointF(x0 + side_sign * 22, y0 + dlen * 0.75))
            else:
                p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + dlen))

        hl_col = QColor("#38bdf8") if self.lights["high"] else (QColor("#fde047") if (self.lights["low"] or self.lights["parking"]) else QColor("#3f3f46"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(hl_col))
        p.drawRoundedRect(QRectF(left + 8, top + 2, 14, 5), 2, 2)
        p.drawRoundedRect(QRectF(left + car_w - 22, top + 2, 14, 5), 2, 2)

        tail_col = QColor("#ef4444") if self.lights["brake"] else (QColor("#991b1b") if self.lights["parking"] else QColor("#3f3f46"))
        p.setBrush(QBrush(tail_col))
        p.drawRoundedRect(QRectF(left + 8, top + car_h - 7, 15, 5), 2, 2)
        p.drawRoundedRect(QRectF(left + car_w - 23, top + car_h - 7, 15, 5), 2, 2)

        left_on = (self.lights["left"] or self.lights["hazard"]) and self._blink_on
        right_on = (self.lights["right"] or self.lights["hazard"]) and self._blink_on
        if left_on:
            p.setBrush(QBrush(QColor("#f59e0b")))
            p.drawEllipse(QPointF(left + 4, top + 9), 4, 4)
            p.drawEllipse(QPointF(left + 4, top + car_h - 9), 4, 4)
        if right_on:
            p.setBrush(QBrush(QColor("#f59e0b")))
            p.drawEllipse(QPointF(left + car_w - 4, top + 9), 4, 4)
            p.drawEllipse(QPointF(left + car_w - 4, top + car_h - 9), 4, 4)

        p.setPen(QColor("#34d399" if self.locked else "#f59e0b"))
        p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        p.drawText(QRectF(left, top + 62, car_w, 26), Qt.AlignmentFlag.AlignCenter, "🔒" if self.locked else "🔓")

        any_open = any(self.doors.values())
        p.setPen(QColor("#f87171" if any_open else "#6ee7b7"))
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        status_txt = "PORTA ABERTA" if any_open else ("TRANCADO" if self.locked else "FECHADO")
        p.drawText(QRectF(0, h - 18, w, 16), Qt.AlignmentFlag.AlignCenter, status_txt)


class GMLANBodyComfortWidget(CustomWidgetBase):
    WIDGET_NAME = "GMLAN Body, Portas, Luzes & Volante (SWCAN/HS)"
    WIDGET_DESC = "Monitora Ignição (SW/HS), Portas (Global A LS e combinado), Luzes, Volante SWC, HVAC, Odômetro e VIN"
    DEFAULT_SIZE = (560, 415)

    def init_ui(self):
        self._sim_t = 0
        self._vin_p1 = ""
        self._vin_p2 = ""
        self._blink_state = True

        # ArbIDs configuráveis (caso algum veículo utilize variante específica)
        self.custom_arbs = {
            "ignition": 0x121,
            "doors": 0x124,
            "lights": 0x10A,
            "swc": 0x068,
            "hvac": 0x18B,
        }

        self.setStyleSheet("QWidget { color: #f4f4f5; font-family: 'Segoe UI', sans-serif; }")

        main = QVBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)
        main.setSpacing(6)

        hdr = QHBoxLayout()
        lbl_t = QLabel("🚗 GMLAN Body & Comfort (SWCAN / HS-CAN)", self)
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        hdr.addWidget(lbl_t)
        hdr.addStretch()

        self.chk_sim = QCheckBox("Simular SWCAN", self)
        self.chk_sim.setStyleSheet("font-size: 10px; color: #a1a1aa;")
        self.chk_sim.toggled.connect(self._toggle_sim)
        hdr.addWidget(self.chk_sim)
        main.addLayout(hdr)

        # Barra de Ignição (OFF | ACC | RUN | CRANK)
        ign_frame = QFrame(self)
        ign_frame.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; }")
        ign_l = QHBoxLayout(ign_frame)
        ign_l.setContentsMargins(8, 5, 8, 5)
        ign_l.setSpacing(6)
        lbl_ig = QLabel("IGNIÇÃO (0x121 / 0x1F1):", ign_frame)
        lbl_ig.setStyleSheet("font-size: 10px; color: #a1a1aa; font-weight: bold;")
        ign_l.addWidget(lbl_ig)

        self.ign_pills: dict[int, QLabel] = {}
        for code, name in ((0, "OFF"), (1, "ACC"), (2, "RUN"), (3, "CRANK")):
            pill = QLabel(name, ign_frame)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pill.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 3px 10px; font-size: 10px; font-weight: bold;")
            self.ign_pills[code] = pill
            ign_l.addWidget(pill, 1)
        main.addWidget(ign_frame)

        # Corpo Principal
        body = QHBoxLayout()
        body.setSpacing(8)

        car_card = QFrame(self)
        car_card.setStyleSheet("QFrame { background-color: #141418; border: 1px solid #27272a; border-radius: 8px; }")
        car_l = QVBoxLayout(car_card)
        car_l.setContentsMargins(4, 4, 4, 4)
        self.car_view = CarBodySchematic(car_card)
        car_l.addWidget(self.car_view)
        body.addWidget(car_card, 1)

        right_col = QVBoxLayout()
        right_col.setSpacing(6)

        # Botões do Volante (SWC)
        swc_frame = QFrame(self)
        swc_frame.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; }")
        swc_vl = QVBoxLayout(swc_frame)
        swc_vl.setContentsMargins(8, 6, 8, 6)
        swc_vl.setSpacing(4)
        lbl_swc_t = QLabel("🎮 BOTÕES DO VOLANTE — SWC (0x068 / 0x21C / 0x1E1)", swc_frame)
        lbl_swc_t.setStyleSheet("font-size: 9px; color: #a1a1aa; font-weight: bold;")
        swc_vl.addWidget(lbl_swc_t)

        swc_grid = QGridLayout()
        swc_grid.setSpacing(4)
        self.swc_pills: dict[int, QLabel] = {}
        swc_items = [
            (0x01, "VOL +", 0, 0), (0x02, "VOL -", 0, 1), (0x07, "MUTE", 0, 2),
            (0x03, "SEEK +", 1, 0), (0x04, "SEEK -", 1, 1), (0x05, "SRC", 1, 2),
            (0x06, "VOICE / PHONE", 2, 0),
        ]
        for code, label, r, c in swc_items:
            p = QLabel(label, swc_frame)
            p.setAlignment(Qt.AlignmentFlag.AlignCenter)
            p.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 4px; font-size: 10px; font-weight: bold;")
            self.swc_pills[code] = p
            if code == 0x06:
                swc_grid.addWidget(p, r, c, 1, 3)
            else:
                swc_grid.addWidget(p, r, c)
        swc_vl.addLayout(swc_grid)
        right_col.addWidget(swc_frame)

        # HVAC
        hvac_frame = QFrame(self)
        hvac_frame.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; }")
        hvac_vl = QVBoxLayout(hvac_frame)
        hvac_vl.setContentsMargins(8, 6, 8, 6)
        hvac_vl.setSpacing(4)
        lbl_hv_t = QLabel("❄️ CLIMATIZAÇÃO — HVAC (ArbID 0x18B)", hvac_frame)
        lbl_hv_t.setStyleSheet("font-size: 9px; color: #a1a1aa; font-weight: bold;")
        hvac_vl.addWidget(lbl_hv_t)

        hv_row = QHBoxLayout()
        self.lbl_hvac_temp = QLabel("--.- °C", hvac_frame)
        self.lbl_hvac_temp.setStyleSheet("font-size: 16px; font-weight: bold; color: #38bdf8;")
        hv_row.addWidget(self.lbl_hvac_temp)

        self.bar_fan = QProgressBar(hvac_frame)
        self.bar_fan.setRange(0, 7)
        self.bar_fan.setValue(0)
        self.bar_fan.setFormat("Fan %v/7")
        self.bar_fan.setStyleSheet(
            "QProgressBar { background-color: #121215; border: 1px solid #27272a; border-radius: 4px; text-align: center; font-size: 10px; height: 18px; }"
            "QProgressBar::chunk { background-color: #38bdf8; border-radius: 3px; }"
        )
        hv_row.addWidget(self.bar_fan, 1)
        hvac_vl.addLayout(hv_row)

        hv_pills = QHBoxLayout()
        self.lbl_ac = self._mini_pill("A/C: OFF")
        self.lbl_recirc = self._mini_pill("RECIRC: OFF")
        self.lbl_defrost = self._mini_pill("DESEMB: OFF")
        hv_pills.addWidget(self.lbl_ac)
        hv_pills.addWidget(self.lbl_recirc)
        hv_pills.addWidget(self.lbl_defrost)
        hvac_vl.addLayout(hv_pills)
        right_col.addWidget(hvac_frame)

        # VIN / Odômetro + Ações
        info_frame = QFrame(self)
        info_frame.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; }")
        info_vl = QVBoxLayout(info_frame)
        info_vl.setContentsMargins(8, 6, 8, 6)
        info_vl.setSpacing(4)

        self.lbl_odo = QLabel("Odômetro (0x160): -- km", info_frame)
        self.lbl_odo.setStyleSheet("font-size: 11px; color: #e4e4e7; font-weight: bold;")
        info_vl.addWidget(self.lbl_odo)

        self.lbl_vin = QLabel("VIN SWCAN: Aguardando broadcast...", info_frame)
        self.lbl_vin.setStyleSheet("font-family: monospace; font-size: 10px; color: #a78bfa;")
        info_vl.addWidget(self.lbl_vin)

        act_row = QHBoxLayout()
        btn_wake = QPushButton("⚡ Wake-Up / VNMF", info_frame)
        btn_wake.setToolTip("Envia frame VNMF de despertar/manter rede ativa (0x10620040 + 0x101)")
        btn_wake.setStyleSheet("background-color: #1e3a5f; color: white; padding: 4px 8px; border-radius: 4px; font-size: 10px; font-weight: bold;")
        btn_wake.clicked.connect(self._send_wakeup)

        btn_chime = QPushButton("🔔 Testar Chime", info_frame)
        btn_chime.setToolTip("Envia comando de aviso sonoro (Global A LS 0x10410040 + IPC 0x10400060)")
        btn_chime.setStyleSheet("background-color: #3f3f46; color: white; padding: 4px 8px; border-radius: 4px; font-size: 10px; font-weight: bold;")
        btn_chime.clicked.connect(self._send_chime)

        act_row.addWidget(btn_wake)
        act_row.addWidget(btn_chime)
        info_vl.addLayout(act_row)
        right_col.addWidget(info_frame)

        body.addLayout(right_col, 2)
        main.addLayout(body, 1)

        self._blink_timer = QTimer(self)
        self._blink_timer.setInterval(420)
        self._blink_timer.timeout.connect(self._on_blink)
        self._blink_timer.start()

        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(600)
        self._sim_timer.timeout.connect(self._sim_tick)

    def _mini_pill(self, text: str) -> QLabel:
        l = QLabel(text, self)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 2px 6px; font-size: 9px; font-weight: bold;")
        return l

    def _set_mini_pill(self, lbl: QLabel, text: str, active: bool, color="#0284c7"):
        lbl.setText(text)
        if active:
            lbl.setStyleSheet(f"background-color: {color}; color: white; border-radius: 4px; padding: 2px 6px; font-size: 9px; font-weight: bold;")
        else:
            lbl.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 2px 6px; font-size: 9px; font-weight: bold;")

    def _set_ignition_ui(self, mode: int):
        colors = {0: "#52525b", 1: "#d97706", 2: "#059669", 3: "#dc2626"}
        for code, pill in self.ign_pills.items():
            if code == mode:
                pill.setStyleSheet(f"background-color: {colors.get(code, '#3b82f6')}; color: white; border-radius: 4px; padding: 3px 10px; font-size: 10px; font-weight: bold;")
            else:
                pill.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 3px 10px; font-size: 10px; font-weight: bold;")

    def _set_swc_ui(self, btn_code: int):
        for code, pill in self.swc_pills.items():
            if code == btn_code:
                pill.setStyleSheet("background-color: #3b82f6; color: white; border-radius: 4px; padding: 4px; font-size: 10px; font-weight: bold;")
            else:
                pill.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; padding: 4px; font-size: 10px; font-weight: bold;")

    def _on_blink(self):
        self._blink_state = not self._blink_state
        self.car_view.set_blink(self._blink_state)

    def _send_wakeup(self):
        self.send_can(0x10620040, [0x01, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        self.send_can(0x101, [0x01, 0x3E, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])

    def _send_chime(self):
        self.send_can(0x10410040, [0x80, 0x3C, 0x02, 0x00, 0x00])
        self.send_can(0x10400060, [0x80, 0x3C, 0x02, 0x00, 0x00])

    def on_can_frame(self, can_id: int, freq: float, payload: list[int]):
        n = len(payload)
        if n == 0:
            return

        # --- Sinais 11-bit HS-CAN úteis para carroceria ---
        if not core.is_gmlan_29bit(can_id):
            if can_id == 0x1F1 and n >= 1:
                self._set_ignition_ui(payload[0] & 0x03)
            elif can_id == 0x0C9 and n >= 6:
                self.car_view.lights["brake"] = bool(payload[5] & 0x01)
                self.car_view.update()
            elif can_id == 0x0F1 and n >= 2:
                self.car_view.lights["brake"] = bool(payload[0] & 0x01) or payload[1] > 5
                self.car_view.update()
            elif can_id == 0x1E1 and n >= 2:
                self._set_swc_ui(payload[1] & 0x07)
            return

        # --- Sinais 29-bit SWCAN (Global A LS + Legacy) ---
        hdr = core.decode_gmlan_29bit_header(can_id)
        arb = hdr.arb_id

        if arb in (self.custom_arbs["ignition"], 0x121, 0x012) and n >= 1:
            self._set_ignition_ui(payload[0] & 0x03)
        elif arb in (self.custom_arbs["doors"], 0x124) and n >= 2:
            b0, b1 = payload[0], payload[1]
            self.car_view.doors["fl"] = bool(b0 & 0x01)
            self.car_view.doors["fr"] = bool(b0 & 0x02)
            self.car_view.doors["rl"] = bool(b0 & 0x04)
            self.car_view.doors["rr"] = bool(b0 & 0x08)
            self.car_view.doors["trunk"] = bool(b0 & 0x10)
            self.car_view.doors["hood"] = bool(b0 & 0x20)
            self.car_view.locked = bool(b1 & 0x01)
            self.car_view.update()
        # Global A Low-Speed portas individuais (ArbID 0x300..0x304)
        elif arb == 0x300 and n >= 1:
            self.car_view.doors["fl"] = bool(payload[0] & 0x01)
            self.car_view.update()
        elif arb == 0x301 and n >= 1:
            self.car_view.doors["fr"] = bool(payload[0] & 0x01)
            self.car_view.update()
        elif arb == 0x302 and n >= 1:
            self.car_view.doors["rl"] = bool(payload[0] & 0x01)
            self.car_view.update()
        elif arb == 0x303 and n >= 1:
            self.car_view.doors["rr"] = bool(payload[0] & 0x01)
            self.car_view.update()
        elif arb == 0x304 and n >= 1:
            self.car_view.doors["trunk"] = bool(payload[0] & 0x01)
            self.car_view.update()
        # Global A Low-Speed Blinkers (ArbID 0x100)
        elif arb == 0x100 and n >= 1:
            self.car_view.lights["left"] = bool(payload[0] & 0x80)
            self.car_view.lights["right"] = bool(payload[0] & 0x40)
            self.car_view.lights["hazard"] = self.car_view.lights["left"] and self.car_view.lights["right"]
            self.car_view.update()
        # Luzes combinadas (ArbID 0x10A)
        elif arb in (self.custom_arbs["lights"], 0x10A) and n >= 2:
            b0, b1 = payload[0], payload[1]
            self.car_view.lights["left"] = bool(b0 & 0x01)
            self.car_view.lights["right"] = bool(b0 & 0x02)
            self.car_view.lights["hazard"] = bool(b0 & 0x04)
            self.car_view.lights["parking"] = bool(b1 & 0x01)
            self.car_view.lights["low"] = bool(b1 & 0x02)
            self.car_view.lights["high"] = bool(b1 & 0x04)
            self.car_view.lights["fog"] = bool(b1 & 0x08)
            self.car_view.lights["brake"] = bool(b1 & 0x10)
            self.car_view.update()
        elif arb in (self.custom_arbs["swc"], 0x068, 0x21C) and n >= 1:
            self._set_swc_ui(payload[0])
        elif arb in (self.custom_arbs["hvac"], 0x18B) and n >= 3:
            fan = max(0, min(7, payload[0]))
            temp_c = payload[1] / 2.0
            flags = payload[2]
            self.bar_fan.setValue(fan)
            if 10.0 <= temp_c <= 40.0:
                self.lbl_hvac_temp.setText(f"{temp_c:.1f} °C")
            self._set_mini_pill(self.lbl_ac, "A/C: ON" if (flags & 0x01) else "A/C: OFF", bool(flags & 0x01), "#0284c7")
            self._set_mini_pill(self.lbl_recirc, "RECIRC: ON" if (flags & 0x02) else "RECIRC: OFF", bool(flags & 0x02), "#059669")
            self._set_mini_pill(self.lbl_defrost, "DESEMB: ON" if (flags & 0x04) else "DESEMB: OFF", bool(flags & 0x04), "#d97706")
        elif arb == 0x160 and n >= 4:
            odo = ((payload[0] << 24) | (payload[1] << 16) | (payload[2] << 8) | payload[3]) / 64.0
            self.lbl_odo.setText(f"Odômetro (0x160): {odo:,.1f} km")
        elif arb == 0x157:
            self._vin_p1 = "".join(chr(b) for b in payload if 32 <= b <= 126)
            self.lbl_vin.setText(f"VIN SWCAN: {self._vin_p1}{self._vin_p2}")
        elif arb == 0x154:
            self._vin_p2 = "".join(chr(b) for b in payload if 32 <= b <= 126)
            self.lbl_vin.setText(f"VIN SWCAN: {self._vin_p1}{self._vin_p2}")

    def _toggle_sim(self, checked: bool):
        if checked:
            self._sim_timer.start()
        else:
            self._sim_timer.stop()

    def _sim_tick(self):
        self._sim_t += 1
        step = self._sim_t % 12
        self.on_can_frame(0x10242040, 5.0, [2 if step >= 2 else step, 0, 0, 0])
        door_b = 0x01 if step in (3, 4) else (0x10 if step == 5 else (0x02 if step == 6 else 0x00))
        lock_b = 0x01 if step >= 8 else 0x00
        self.on_can_frame(0x10248040, 5.0, [door_b, lock_b, 0, 0])
        turn_b = 0x01 if step in (4, 5) else (0x02 if step in (6, 7) else (0x04 if step == 10 else 0x00))
        beam_b = 0x02 | (0x04 if step == 9 else 0) | (0x10 if step in (7, 8) else 0)
        self.on_can_frame(0x10214040, 5.0, [turn_b, beam_b, 0, 0])
        swc_seq = [0x00, 0x01, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x00, 0x00, 0x00]
        self.on_can_frame(0x100D0060, 5.0, [swc_seq[step], 0])
        self.on_can_frame(0x10316058, 2.0, [3 + (step % 4), 42 + (step % 4), 0x03 if step < 8 else 0x05, 0])
        odo_raw = int((64820.5 + self._sim_t * 0.2) * 64)
        self.on_can_frame(0x102C0040, 1.0, [(odo_raw >> 24) & 0xFF, (odo_raw >> 16) & 0xFF, (odo_raw >> 8) & 0xFF, odo_raw & 0xFF])
        self.on_can_frame(0x102AE040, 0.5, [ord(c) for c in "1G1XX000"])
        self.on_can_frame(0x102A8040, 0.5, [ord(c) for c in "00000001"])

    def create_config_widget(self, parent=None) -> QWidget:
        w = QWidget(parent)
        form = QFormLayout(w)
        self._cfg_arbs = {}
        labels = [
            ("ignition", "ArbID Ignição (HEX):"),
            ("doors",    "ArbID Portas (HEX):"),
            ("lights",   "ArbID Luzes (HEX):"),
            ("swc",      "ArbID Volante SWC (HEX):"),
            ("hvac",     "ArbID HVAC (HEX):"),
        ]
        for key, lbl in labels:
            le = QLineEdit(f"0x{self.custom_arbs[key]:03X}", w)
            self._cfg_arbs[key] = le
            form.addRow(lbl, le)
        return w

    def apply_config(self):
        if hasattr(self, "_cfg_arbs"):
            for key, le in self._cfg_arbs.items():
                try:
                    self.custom_arbs[key] = int(le.text().strip(), 16)
                except ValueError:
                    pass

    def get_custom_config(self) -> dict:
        return {"simulate": self.chk_sim.isChecked(), "custom_arbs": dict(self.custom_arbs)}

    def set_custom_config(self, config: dict):
        if isinstance(config.get("custom_arbs"), dict):
            for k, v in config["custom_arbs"].items():
                if k in self.custom_arbs:
                    self.custom_arbs[k] = int(v)
        if config.get("simulate"):
            self.chk_sim.setChecked(True)

    def on_close(self):
        self._blink_timer.stop()
        self._sim_timer.stop()
