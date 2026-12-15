"""
gmlan_powertrain_cockpit.py — Cockpit de Telemetria GMLAN HS-CAN (Global A / PPEI) + SWCAN Bridged.

Decodifica em tempo real:
- 0x0C9: RPM do Motor, Pedal do Acelerador (%), Motor Ligado, Cruise Control
- 0x3E9: Velocidade do Veículo (km/h ou mph) + fallback SWCAN 0x102CC040 / 0x102CA040
- 0x1E5: Ângulo do Volante (°) com desenho giratório ao vivo + velocidade angular (°/s)
- 0x1F5: Posição da Marcha (P / R / N / D / M)
- 0x0F1: Pedal e Pressão de Freio (%)
- 0x1C3: Torque do Motor (Nm)
- 0x348 / 0x34A: Velocidade individual das 4 rodas (FL, FR, RL, RR) com detector de patinagem
- 0x4C1: Temperaturas (Água/Coolant, Admissão IAT, Ambiente)
- 0x3F9: Nível de Combustível (%) e Tensão da Bateria (V)
"""
from __future__ import annotations

import os
import sys
import math
import importlib.util

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame,
    QCheckBox, QProgressBar, QFormLayout, QComboBox, QSpinBox
)
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QPen, QBrush, QColor, QFont, QConicalGradient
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


class ArcDialWidget(QWidget):
    """Mostrador circular esportivo desenhado em QPainter (RPM ou Velocidade)."""
    def __init__(self, title: str, unit: str, max_val: float, accent: str, redline: float | None = None, parent=None):
        super().__init__(parent)
        self.title = title
        self.unit = unit
        self.max_val = max_val
        self.accent = QColor(accent)
        self.redline = redline
        self.value = 0.0
        self.setMinimumSize(130, 125)

    def set_value(self, val: float):
        clamped = max(0.0, min(self.max_val, float(val)))
        if abs(clamped - self.value) > 0.05:
            self.value = clamped
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        side = min(w, h) - 14
        cx, cy = w / 2.0, h / 2.0 + 4
        rect = QRectF(cx - side / 2.0, cy - side / 2.0, side, side)

        start_deg = 225.0
        span_deg = -270.0

        # Trilha de fundo
        pen_bg = QPen(QColor("#27272a"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_bg)
        p.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

        # Zona de Redline (se houver)
        if self.redline is not None and self.redline < self.max_val:
            rl_ratio = self.redline / self.max_val
            rl_start = start_deg + span_deg * rl_ratio
            rl_span = span_deg * (1.0 - rl_ratio)
            pen_rl = QPen(QColor("#7f1d1d"), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_rl)
            p.drawArc(rect, int(rl_start * 16), int(rl_span * 16))

        # Arco do valor atual
        ratio = self.value / self.max_val if self.max_val > 0 else 0.0
        arc_color = QColor("#ef4444") if (self.redline and self.value >= self.redline) else self.accent
        pen_val = QPen(arc_color, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen_val)
        p.drawArc(rect, int(start_deg * 16), int(span_deg * ratio * 16))

        # Valor numérico central
        p.setPen(QColor("#f4f4f5"))
        f_val = QFont("Segoe UI", max(12, int(side * 0.16)), QFont.Weight.Bold)
        p.setFont(f_val)
        val_str = f"{int(round(self.value)):,}" if self.max_val >= 1000 else f"{int(round(self.value))}"
        p.drawText(QRectF(cx - side / 2, cy - 16, side, 26), Qt.AlignmentFlag.AlignCenter, val_str)

        # Unidade
        p.setPen(QColor("#a1a1aa"))
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.drawText(QRectF(cx - side / 2, cy + 10, side, 16), Qt.AlignmentFlag.AlignCenter, self.unit)

        # Título inferior
        p.setPen(arc_color)
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.drawText(QRectF(cx - side / 2, cy + side * 0.28, side, 18), Qt.AlignmentFlag.AlignCenter, self.title)


class SteeringWheelIndicator(QWidget):
    """Volante animado em QPainter mostrando o ângulo real da direção elétrica (0x1E5)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.angle_deg = 0.0
        self.rate_dps = 0.0
        self.setMinimumSize(115, 125)

    def set_steering(self, angle_deg: float, rate_dps: float = 0.0):
        self.angle_deg = angle_deg
        self.rate_dps = rate_dps
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        r = min(w, h - 26) * 0.40
        cx, cy = w / 2.0, (h - 20) / 2.0 + 4

        p.save()
        p.translate(cx, cy)
        p.rotate(self.angle_deg)

        # Aro externo do volante
        p.setPen(QPen(QColor("#52525b"), 6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0, 0), r, r)

        # Marcação de centro (topo vermelho estilo motorsport)
        p.setPen(QPen(QColor("#ef4444"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), 80 * 16, 20 * 16)

        # Raios do volante (3 raios)
        p.setPen(QPen(QColor("#71717a"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(-r + 3, 2), QPointF(-6, 2))
        p.drawLine(QPointF(6, 2), QPointF(r - 3, 2))
        p.drawLine(QPointF(0, 6), QPointF(0, r - 3))

        # Cubo central
        p.setPen(QPen(QColor("#38bdf8"), 2))
        p.setBrush(QBrush(QColor("#202024")))
        p.drawEllipse(QPointF(0, 0), 10, 10)
        p.restore()

        # Texto do ângulo abaixo
        p.setPen(QColor("#38bdf8"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.drawText(QRectF(0, h - 24, w, 14), Qt.AlignmentFlag.AlignCenter, f"VOLANTE {self.angle_deg:+.1f}°")
        p.setPen(QColor("#71717a"))
        p.setFont(QFont("Segoe UI", 7))
        p.drawText(QRectF(0, h - 12, w, 12), Qt.AlignmentFlag.AlignCenter, f"{self.rate_dps:+.0f} °/s")


class GMLANPowertrainCockpitWidget(CustomWidgetBase):
    WIDGET_NAME = "GMLAN Cockpit Powertrain (HS-CAN)"
    WIDGET_DESC = "RPM, Velocidade, Volante 0x1E5, Marcha PRNDL 0x1F5, 4 Rodas 0x348/34A, Freio, Torque e Temperaturas"
    DEFAULT_SIZE = (560, 420)

    def init_ui(self):
        self.use_mph = False
        self.redline_rpm = 6000
        self._sim_t = 0.0

        self.setStyleSheet("""
            QWidget { color: #f4f4f5; font-family: 'Segoe UI', sans-serif; }
            QProgressBar {
                background-color: #121215; border: 1px solid #27272a;
                border-radius: 4px; text-align: center; font-size: 10px; font-weight: bold;
                height: 16px;
            }
        """)

        main = QVBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)
        main.setSpacing(6)

        # Cabeçalho
        hdr = QHBoxLayout()
        lbl_t = QLabel("🏎️ GMLAN Powertrain & Chassis Cockpit", self)
        lbl_t.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        hdr.addWidget(lbl_t)

        self.lbl_bus_badge = QLabel("Aguardando HS-CAN / SWCAN...", self)
        self.lbl_bus_badge.setStyleSheet(
            "font-size: 10px; color: #a1a1aa; background-color: #202024; padding: 2px 8px; border-radius: 4px;"
        )
        hdr.addWidget(self.lbl_bus_badge)
        hdr.addStretch()

        self.chk_sim = QCheckBox("Simular", self)
        self.chk_sim.setStyleSheet("font-size: 10px; color: #a1a1aa;")
        self.chk_sim.toggled.connect(self._toggle_sim)
        hdr.addWidget(self.chk_sim)
        main.addLayout(hdr)

        # Linha 1: RPM | Velocidade | Volante
        dials_frame = QFrame(self)
        dials_frame.setStyleSheet("QFrame { background-color: #141418; border: 1px solid #27272a; border-radius: 8px; }")
        dials_l = QHBoxLayout(dials_frame)
        dials_l.setContentsMargins(6, 4, 6, 4)
        dials_l.setSpacing(6)

        self.dial_rpm = ArcDialWidget("RPM (0x0C9)", "rpm", 7000.0, "#4ade80", redline=float(self.redline_rpm), parent=dials_frame)
        self.dial_speed = ArcDialWidget("VELOCIDADE (0x3E9)", "km/h", 240.0, "#38bdf8", parent=dials_frame)
        self.steering_widget = SteeringWheelIndicator(dials_frame)

        dials_l.addWidget(self.dial_rpm, 1)
        dials_l.addWidget(self.dial_speed, 1)
        dials_l.addWidget(self.steering_widget, 1)
        main.addWidget(dials_frame)

        # Linha 2: Barra de Marchas PRNDL + Status Motor/Cruise/Freio
        gear_row = QHBoxLayout()
        gear_row.setSpacing(4)
        self.gear_labels: dict[str, QLabel] = {}
        for g in ("P", "R", "N", "D", "M"):
            lbl = QLabel(g, self)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setFixedSize(30, 24)
            lbl.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; font-weight: bold; font-size: 12px;")
            self.gear_labels[g] = lbl
            gear_row.addWidget(lbl)

        gear_row.addSpacing(8)
        self.lbl_eng_flag = self._pill("MOTOR: OFF", "#27272a", "#71717a")
        self.lbl_cruise_flag = self._pill("CRUISE: OFF", "#27272a", "#71717a")
        self.lbl_brake_flag = self._pill("FREIO: OFF", "#27272a", "#71717a")
        self.lbl_torque = self._pill("TORQUE: -- Nm", "#1e293b", "#93c5fd")
        gear_row.addWidget(self.lbl_eng_flag)
        gear_row.addWidget(self.lbl_cruise_flag)
        gear_row.addWidget(self.lbl_brake_flag)
        gear_row.addWidget(self.lbl_torque, 1)
        main.addLayout(gear_row)

        # Linha 3: Barras de Pedais (Acelerador e Freio)
        pedals_l = QGridLayout()
        pedals_l.setSpacing(6)
        lbl_acc = QLabel("Acelerador (0x0C9):", self)
        lbl_acc.setStyleSheet("font-size: 10px; color: #a1a1aa; font-weight: bold;")
        self.bar_accel = QProgressBar(self)
        self.bar_accel.setRange(0, 100)
        self.bar_accel.setFormat("%p%")
        self.bar_accel.setStyleSheet("QProgressBar::chunk { background-color: #10b981; border-radius: 3px; }")

        lbl_brk = QLabel("Freio (0x0F1):", self)
        lbl_brk.setStyleSheet("font-size: 10px; color: #a1a1aa; font-weight: bold;")
        self.bar_brake = QProgressBar(self)
        self.bar_brake.setRange(0, 100)
        self.bar_brake.setFormat("%p%")
        self.bar_brake.setStyleSheet("QProgressBar::chunk { background-color: #ef4444; border-radius: 3px; }")

        pedals_l.addWidget(lbl_acc, 0, 0)
        pedals_l.addWidget(self.bar_accel, 0, 1)
        pedals_l.addWidget(lbl_brk, 0, 2)
        pedals_l.addWidget(self.bar_brake, 0, 3)
        main.addLayout(pedals_l)

        # Linha 4: 4 Rodas (0x348 / 0x34A) + Sensores Térmicos/Elétricos (0x4C1 / 0x3F9)
        bottom_l = QHBoxLayout()
        bottom_l.setSpacing(6)

        # Card 4 Rodas
        wheels_frame = QFrame(self)
        wheels_frame.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; padding: 4px; }")
        wg = QGridLayout(wheels_frame)
        wg.setContentsMargins(6, 4, 6, 4)
        wg.setSpacing(4)
        w_hdr = QLabel("RODAS (0x348 / 0x34A)", wheels_frame)
        w_hdr.setStyleSheet("font-size: 9px; color: #a1a1aa; font-weight: bold;")
        wg.addWidget(w_hdr, 0, 0, 1, 2)

        self.lbl_fl = self._wheel_lbl("FL: --")
        self.lbl_fr = self._wheel_lbl("FR: --")
        self.lbl_rl = self._wheel_lbl("RL: --")
        self.lbl_rr = self._wheel_lbl("RR: --")
        wg.addWidget(self.lbl_fl, 1, 0)
        wg.addWidget(self.lbl_fr, 1, 1)
        wg.addWidget(self.lbl_rl, 2, 0)
        wg.addWidget(self.lbl_rr, 2, 1)

        self.lbl_slip = QLabel("Delta: 0.0 km/h", wheels_frame)
        self.lbl_slip.setStyleSheet("font-size: 9px; color: #34d399; font-weight: bold;")
        wg.addWidget(self.lbl_slip, 3, 0, 1, 2)
        bottom_l.addWidget(wheels_frame, 1)

        # Cards de Temperaturas, Combustível e Bateria
        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(5)
        self.lbl_coolant = self._mini_card(metrics_grid, 0, 0, "ÁGUA (0x4C1)", "-- °C", "#f87171")
        self.lbl_iat = self._mini_card(metrics_grid, 0, 1, "ADMISSÃO IAT", "-- °C", "#fb923c")
        self.lbl_amb = self._mini_card(metrics_grid, 0, 2, "AMBIENTE", "-- °C", "#38bdf8")
        self.lbl_fuel = self._mini_card(metrics_grid, 1, 0, "COMBUSTÍVEL", "-- %", "#a78bfa")
        self.lbl_volt = self._mini_card(metrics_grid, 1, 1, "BATERIA", "-- V", "#fbbf24")
        self.lbl_gear_txt = self._mini_card(metrics_grid, 1, 2, "MARCHA", "--", "#34d399")
        bottom_l.addLayout(metrics_grid, 2)

        main.addLayout(bottom_l)

        # Valores de rodas para cálculo de delta/slip
        self._w_spd = {"fl": 0.0, "fr": 0.0, "rl": 0.0, "rr": 0.0}

        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(60)
        self._sim_timer.timeout.connect(self._sim_tick)

    def _pill(self, text: str, bg: str, fg: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet(f"background-color: {bg}; color: {fg}; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;")
        return lbl

    def _wheel_lbl(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setStyleSheet("font-family: monospace; font-size: 11px; color: #e4e4e7; background-color: #121215; padding: 2px 5px; border-radius: 3px;")
        return lbl

    def _mini_card(self, grid: QGridLayout, r: int, c: int, title: str, default_val: str, color: str) -> QLabel:
        f = QFrame(self)
        f.setStyleSheet("QFrame { background-color: #18181b; border: 1px solid #27272a; border-radius: 6px; }")
        vl = QVBoxLayout(f)
        vl.setContentsMargins(6, 4, 6, 4)
        vl.setSpacing(1)
        lt = QLabel(title, f)
        lt.setStyleSheet("font-size: 8px; color: #a1a1aa; font-weight: bold;")
        lv = QLabel(default_val, f)
        lv.setStyleSheet(f"font-size: 13px; color: {color}; font-weight: bold;")
        lv.setAlignment(Qt.AlignmentFlag.AlignRight)
        vl.addWidget(lt)
        vl.addWidget(lv)
        grid.addWidget(f, r, c)
        return lv

    def _set_gear_ui(self, gear: str):
        self.lbl_gear_txt.setText(gear)
        highlight = gear if gear in self.gear_labels else ("M" if gear.isdigit() else "")
        for g, lbl in self.gear_labels.items():
            if g == highlight:
                color = "#ef4444" if g == "R" else "#10b981"
                lbl.setStyleSheet(f"background-color: {color}; color: white; border-radius: 4px; font-weight: bold; font-size: 12px;")
            else:
                lbl.setStyleSheet("background-color: #202024; color: #71717a; border-radius: 4px; font-weight: bold; font-size: 12px;")

    def _update_wheels_ui(self):
        factor = 0.621371 if self.use_mph else 1.0
        unit = "mph" if self.use_mph else "km/h"
        fl, fr, rl, rr = [self._w_spd[k] * factor for k in ("fl", "fr", "rl", "rr")]
        self.lbl_fl.setText(f"FL: {fl:5.1f}")
        self.lbl_fr.setText(f"FR: {fr:5.1f}")
        self.lbl_rl.setText(f"RL: {rl:5.1f}")
        self.lbl_rr.setText(f"RR: {rr:5.1f}")
        delta = max(fl, fr, rl, rr) - min(fl, fr, rl, rr)
        if delta > (2.5 if self.use_mph else 4.0):
            self.lbl_slip.setText(f"⚠️ SLIP Delta: {delta:.1f} {unit}")
            self.lbl_slip.setStyleSheet("font-size: 9px; color: #f59e0b; font-weight: bold;")
        else:
            self.lbl_slip.setText(f"Delta: {delta:.1f} {unit}")
            self.lbl_slip.setStyleSheet("font-size: 9px; color: #34d399; font-weight: bold;")

    def on_can_frame(self, can_id: int, freq: float, payload: list[int]):
        n = len(payload)
        if n == 0:
            return

        # 0x0C9: PPEI_Engine_General_Status_1
        if can_id == 0x0C9 and n >= 5:
            self.lbl_bus_badge.setText("🟢 HS-CAN Online")
            self.lbl_bus_badge.setStyleSheet("font-size: 10px; color: #34d399; background-color: #062c22; padding: 2px 8px; border-radius: 4px; font-weight: bold;")
            rpm = ((payload[1] << 8) | payload[2]) / 4.0
            accel = int((payload[4] * 100.0) / 255.0)
            eng_on = bool(payload[0] & 0x80) or rpm > 250
            cruise_on = bool(payload[0] & 0x10)
            self.dial_rpm.set_value(rpm)
            self.bar_accel.setValue(max(0, min(100, accel)))
            self.lbl_eng_flag.setText("MOTOR: ON" if eng_on else "MOTOR: OFF")
            self.lbl_eng_flag.setStyleSheet(
                "background-color: #064e3b; color: #6ee7b7; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
                if eng_on else
                "background-color: #27272a; color: #71717a; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
            )
            self.lbl_cruise_flag.setText("CRUISE: ON" if cruise_on else "CRUISE: OFF")
            self.lbl_cruise_flag.setStyleSheet(
                "background-color: #1e3a8a; color: #93c5fd; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
                if cruise_on else
                "background-color: #27272a; color: #71717a; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
            )

        # 0x3E9: PPEI_Vehicle_Speed_and_Distance
        elif can_id == 0x3E9 and n >= 2:
            spd_kmh = ((payload[0] << 8) | payload[1]) / 64.0
            self.dial_speed.set_value(spd_kmh * 0.621371 if self.use_mph else spd_kmh)

        # 0x1E5: PSCM_Steering_Wheel_Angle
        elif can_id == 0x1E5 and n >= 4:
            raw_a = (payload[1] << 8) | payload[2]
            if raw_a >= 0x8000:
                raw_a -= 0x10000
            angle = raw_a / 16.0
            rate = 0.0
            if n >= 5:
                raw_r = (payload[3] << 8) | payload[4]
                if raw_r >= 0x8000:
                    raw_r -= 0x10000
                rate = raw_r / 16.0
            self.steering_widget.set_steering(angle, rate)

        # 0x1F5: PPEI_Trans_General_Status_2 (Marcha PRNDL)
        elif can_id == 0x1F5 and n >= 1:
            gear = core.GEAR_MAP.get(payload[0] & 0x0F, "--")
            self._set_gear_ui(gear)

        # 0x0F1: PPEI_Brake_Apply_Status
        elif can_id == 0x0F1 and n >= 2:
            brk_pct = int((payload[1] * 100.0) / 255.0)
            pressed = bool(payload[0] & 0x01) or brk_pct > 2
            self.bar_brake.setValue(max(0, min(100, brk_pct)))
            self.lbl_brake_flag.setText("FREIO: ON" if pressed else "FREIO: OFF")
            self.lbl_brake_flag.setStyleSheet(
                "background-color: #7f1d1d; color: #fecaca; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
                if pressed else
                "background-color: #27272a; color: #71717a; border-radius: 4px; padding: 3px 7px; font-size: 10px; font-weight: bold;"
            )

        # 0x1C3: Torque Motor
        elif can_id == 0x1C3 and n >= 2:
            trq = (((payload[0] << 8) | payload[1]) & 0x0FFF) * 0.5 - 848.0
            self.lbl_torque.setText(f"TORQUE: {trq:+.0f} Nm")

        # 0x348 / 0x34A: 4 Rodas
        elif can_id == 0x348 and n >= 4:
            self._w_spd["fl"] = ((payload[0] << 8) | payload[1]) / 64.0
            self._w_spd["fr"] = ((payload[2] << 8) | payload[3]) / 64.0
            self._update_wheels_ui()
        elif can_id == 0x34A and n >= 4:
            self._w_spd["rl"] = ((payload[0] << 8) | payload[1]) / 64.0
            self._w_spd["rr"] = ((payload[2] << 8) | payload[3]) / 64.0
            self._update_wheels_ui()

        # 0x4C1: Temperaturas
        elif can_id == 0x4C1 and n >= 5:
            cool = payload[2] - 40
            iat = payload[3] - 40
            amb = payload[4] - 40
            self.lbl_coolant.setText(f"{cool} °C")
            self.lbl_iat.setText(f"{iat} °C")
            self.lbl_amb.setText(f"{amb} °C")

        # 0x3F9: Combustível e Bateria
        elif can_id == 0x3F9 and n >= 3:
            fuel = (payload[1] * 100.0) / 255.0
            volt = payload[2] / 10.0
            self.lbl_fuel.setText(f"{fuel:.0f} %")
            self.lbl_volt.setText(f"{volt:.1f} V")

        # Suporte automático a Speed / RPM bridged no SWCAN 29-bit
        elif core.is_gmlan_29bit(can_id) and n >= 2:
            hdr = core.decode_gmlan_29bit_header(can_id)
            if hdr.arb_id == 0x166:
                self.lbl_bus_badge.setText("🟢 SWCAN Bridged")
                spd_kmh = ((payload[0] << 8) | payload[1]) / 64.0
                self.dial_speed.set_value(spd_kmh * 0.621371 if self.use_mph else spd_kmh)
            elif hdr.arb_id == 0x165:
                rpm = ((payload[0] << 8) | payload[1]) / 4.0
                self.dial_rpm.set_value(rpm)

    def _toggle_sim(self, checked: bool):
        if checked:
            self._sim_timer.start()
        else:
            self._sim_timer.stop()

    def _sim_tick(self):
        self._sim_t += 0.06
        wave = 0.5 + 0.5 * math.sin(self._sim_t * 0.6)
        rpm = 850 + wave * 4800
        spd = wave * 142.0
        accel = int(wave * 88)
        brk = int(max(0.0, -math.cos(self._sim_t * 0.6)) * 75)
        angle = math.sin(self._sim_t * 0.85) * 210.0
        rate = math.cos(self._sim_t * 0.85) * 180.0
        torque = 35.0 + wave * 245.0

        rpm_r = int(rpm * 4)
        spd_r = int(spd * 64)
        fl_r = int((spd + 0.3) * 64)
        fr_r = int((spd - 0.2) * 64)
        rl_r = int((spd + (4.5 if wave > 0.85 else 0.1)) * 64)
        rr_r = int(spd * 64)
        ang_r = int(angle * 16) & 0xFFFF
        rat_r = int(rate * 16) & 0xFFFF
        trq_r = int((torque + 848.0) / 0.5) & 0x0FFF

        self.on_can_frame(0x0C9, 50.0, [0x90 if spd > 80 else 0x80, (rpm_r >> 8) & 0xFF, rpm_r & 0xFF, 0, int(accel * 2.55), 0, 0, 0])
        self.on_can_frame(0x3E9, 25.0, [(spd_r >> 8) & 0xFF, spd_r & 0xFF, 0, 0, 0, 0, 0, 0])
        self.on_can_frame(0x1E5, 50.0, [0, (ang_r >> 8) & 0xFF, ang_r & 0xFF, (rat_r >> 8) & 0xFF, rat_r & 0xFF, 0, 0, 0])
        self.on_can_frame(0x1F5, 20.0, [0x03 if spd > 2 else 0x00, 0, 0, 0])
        self.on_can_frame(0x0F1, 25.0, [0x01 if brk > 5 else 0x00, int(brk * 2.55), 0, 0])
        self.on_can_frame(0x1C3, 25.0, [(trq_r >> 8) & 0xFF, trq_r & 0xFF, 0, 0])
        self.on_can_frame(0x348, 25.0, [(fl_r >> 8) & 0xFF, fl_r & 0xFF, (fr_r >> 8) & 0xFF, fr_r & 0xFF])
        self.on_can_frame(0x34A, 25.0, [(rl_r >> 8) & 0xFF, rl_r & 0xFF, (rr_r >> 8) & 0xFF, rr_r & 0xFF])
        self.on_can_frame(0x4C1, 2.0, [0, 0, 91 + 40, 34 + 40, 27 + 40])
        self.on_can_frame(0x3F9, 2.0, [0, int(68 * 2.55), 142, 0])

    # Configuração via botão direito
    def create_config_widget(self, parent=None) -> QWidget:
        w = QWidget(parent)
        form = QFormLayout(w)
        self._cfg_unit = QComboBox(w)
        self._cfg_unit.addItems(["km/h (Métrico)", "mph (Imperial)"])
        self._cfg_unit.setCurrentIndex(1 if self.use_mph else 0)

        self._cfg_redline = QSpinBox(w)
        self._cfg_redline.setRange(3000, 8000)
        self._cfg_redline.setSingleStep(250)
        self._cfg_redline.setValue(self.redline_rpm)
        self._cfg_redline.setSuffix(" rpm")

        form.addRow("Unidade Velocidade:", self._cfg_unit)
        form.addRow("Redline RPM:", self._cfg_redline)
        return w

    def apply_config(self):
        if hasattr(self, "_cfg_unit"):
            self.use_mph = (self._cfg_unit.currentIndex() == 1)
            self.dial_speed.unit = "mph" if self.use_mph else "km/h"
            self.dial_speed.max_val = 150.0 if self.use_mph else 240.0
            self.dial_speed.update()
        if hasattr(self, "_cfg_redline"):
            self.redline_rpm = self._cfg_redline.value()
            self.dial_rpm.redline = float(self.redline_rpm)
            self.dial_rpm.update()

    def get_custom_config(self) -> dict:
        return {"use_mph": self.use_mph, "redline_rpm": self.redline_rpm, "simulate": self.chk_sim.isChecked()}

    def set_custom_config(self, config: dict):
        self.use_mph = bool(config.get("use_mph", False))
        self.redline_rpm = int(config.get("redline_rpm", 6000))
        self.dial_speed.unit = "mph" if self.use_mph else "km/h"
        self.dial_speed.max_val = 150.0 if self.use_mph else 240.0
        self.dial_rpm.redline = float(self.redline_rpm)
        if config.get("simulate"):
            self.chk_sim.setChecked(True)

    def on_close(self):
        self._sim_timer.stop()
