"""
widget_dialogs.py — Diálogos de configuração para os Widgets do Dashboard.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QPushButton, QComboBox,
    QSpinBox, QDoubleSpinBox, QHBoxLayout, QVBoxLayout, QLabel, QMessageBox, QCheckBox,
    QColorDialog, QFrame, QSizePolicy, QWidget, QScrollArea, QGroupBox, QTabWidget
)
from PyQt6.QtGui import QColor, QPainter, QPen, QBrush
from src.theme import theme_manager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_toggle_btn(label: str, checked: bool = False, tooltip: str = "") -> QPushButton:
    """Cria um QPushButton checkável estilizado para formatação de texto."""
    btn = QPushButton(label)
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setFixedSize(30, 30)
    btn.setToolTip(tooltip)
    t = theme_manager.tokens
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']};"
        "  border-radius: 4px; font-weight: bold; }"
        f"QPushButton:checked {{ background-color: {t['accent']}; color: white; border-color: {t['accent']}; }}"
        f"QPushButton:hover {{ background-color: {t['bg_btn_neutral_hover']}; }}"
    )
    return btn


def _color_preview_btn(color_hex: str, label: str) -> QPushButton:
    """Botão que exibe uma cor e abre QColorDialog ao clicar."""
    btn = QPushButton(label)
    btn.setFixedHeight(30)
    btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    btn._color = color_hex
    _apply_color_style(btn, color_hex)
    return btn


def _apply_color_style(btn: QPushButton, color_hex: str):
    """Atualiza o estilo do botão de cor com o hex fornecido."""
    try:
        c = QColor(color_hex)
        text_color = "#000000" if c.lightness() > 128 else "#ffffff"
    except Exception:
        text_color = "#ffffff"
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {color_hex}; color: {text_color};"
        f"  border: 1px solid #444; border-radius: 4px; padding: 0 8px; }}"
        f"QPushButton:hover {{ border-color: #3b82f6; }}"
    )
    btn._color = color_hex


def _open_color_picker(btn: QPushButton, parent=None):
    """Abre QColorDialog e atualiza o botão com a cor escolhida."""
    initial = QColor(btn._color) if hasattr(btn, "_color") else QColor("#ffffff")
    color = QColorDialog.getColor(initial, parent, "Escolher Cor")
    if color.isValid():
        _apply_color_style(btn, color.name())


def _get_grid_size(parent, explicit_grid_size=None) -> int:
    if explicit_grid_size is not None and isinstance(explicit_grid_size, int) and explicit_grid_size > 0:
        return explicit_grid_size
    g = getattr(parent, "grid_size", None)
    if g and isinstance(g, int) and g > 0:
        return g
    c = getattr(parent, "canvas", None)
    if c and hasattr(c, "grid_size") and isinstance(c.grid_size, int) and c.grid_size > 0:
        return c.grid_size
    return 20


# ---------------------------------------------------------------------------
# LabelDialog
# ---------------------------------------------------------------------------

class LabelDialog(QDialog):
    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Label")
        self.resize(360, 240)

        layout = QVBoxLayout(self)

        # Texto
        self.txt_text = QLineEdit(config.get("text", "Novo Label") if config else "Novo Label")
        layout.addWidget(QLabel("Texto da Label:"))
        layout.addWidget(self.txt_text)

        # Tamanho + botões de formatação
        opts_layout = QHBoxLayout()
        opts_layout.addWidget(QLabel("Tamanho:"))
        self.sp_size = QSpinBox()
        self.sp_size.setRange(8, 72)
        self.sp_size.setValue(config.get("size", 14) if config else 14)
        opts_layout.addWidget(self.sp_size)

        opts_layout.addSpacing(12)
        opts_layout.addWidget(QLabel("Formatação:"))

        self.btn_bold = _make_toggle_btn("N", config.get("bold", False) if config else False, "Negrito")
        self.btn_bold.setStyleSheet(
            self.btn_bold.styleSheet().replace("font-weight: bold;", "") +
            " font-weight: bold;"
        )
        self.btn_italic = _make_toggle_btn("I", config.get("italic", False) if config else False, "Itálico")
        self.btn_italic.setStyleSheet(
            self.btn_italic.styleSheet() + " font-style: italic;"
        )
        self.btn_strike = _make_toggle_btn("S̶", config.get("strikethrough", False) if config else False, "Tachado")

        opts_layout.addWidget(self.btn_bold)
        opts_layout.addWidget(self.btn_italic)
        opts_layout.addWidget(self.btn_strike)
        opts_layout.addStretch()
        layout.addLayout(opts_layout)

        # Largura opcional com snap
        dim_layout = QHBoxLayout()
        dim_layout.addWidget(QLabel("Largura Fixa (0 = Auto):"))
        self.sp_width = QSpinBox()
        self.sp_width.setRange(0, 3000)
        self.sp_width.setValue(int(config.get("width", 0)) if config and config.get("width") else 0)
        self.sp_width.setSpecialValueText("Automático")
        self.sp_width.setSuffix(" px")
        dim_layout.addWidget(self.sp_width)
        layout.addLayout(dim_layout)

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)
        layout.addWidget(self.chk_snap_size)

        # Cor do texto
        color_layout = QHBoxLayout()
        color_layout.addWidget(QLabel("Cor do texto:"))
        default_color = theme_manager.color("text_strong")
        init_color = config.get("color", default_color) if config else default_color
        self.btn_color = _color_preview_btn(init_color, init_color)
        self.btn_color.clicked.connect(lambda: self._pick_color())
        color_layout.addWidget(self.btn_color)
        layout.addLayout(color_layout)

        # Botões OK/Cancelar
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

    def _on_snap_toggled(self, checked: bool):
        if checked and self.sp_width.value() > 0:
            val = round(self.sp_width.value() / self.grid_size) * self.grid_size
            self.sp_width.setValue(max(self.grid_size, val))
            self.sp_width.setSingleStep(self.grid_size)
        else:
            self.sp_width.setSingleStep(10)

    def _pick_color(self):
        _open_color_picker(self.btn_color, self)
        self.btn_color.setText(self.btn_color._color)

    def get_config(self):
        cfg = {
            "type": "label",
            "text": self.txt_text.text().strip(),
            "size": self.sp_size.value(),
            "bold": self.btn_bold.isChecked(),
            "italic": self.btn_italic.isChecked(),
            "strikethrough": self.btn_strike.isChecked(),
            "color": self.btn_color._color,
            "snap_size": self.chk_snap_size.isChecked(),
        }
        if self.sp_width.value() > 0:
            cfg["width"] = self.sp_width.value()
        return cfg


# ---------------------------------------------------------------------------
# IndicatorDialog
# ---------------------------------------------------------------------------

class IndicatorDialog(QDialog):
    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Indicador")
        self.resize(380, 340)

        layout = QFormLayout(self)

        self.txt_name = QLineEdit(config.get("name", "Meu Indicador") if config else "Meu Indicador")
        self.txt_can_id = QLineEdit(config.get("can_id", "111") if config else "111")
        self.txt_can_id.setPlaceholderText("ID em HEX (ex: 111)")

        self.sp_byte = QSpinBox()
        self.sp_byte.setRange(0, 7)
        self.sp_byte.setValue(config.get("byte", 0) if config else 0)

        self.sp_bit = QSpinBox()
        self.sp_bit.setRange(0, 7)
        self.sp_bit.setValue(config.get("bit", 1) if config else 1)

        self.cb_type = QComboBox()
        self.cb_type.addItems(["LED", "Texto"])
        if config and config.get("visual_type") == "Texto":
            self.cb_type.setCurrentText("Texto")

        layout.addRow("Nome:", self.txt_name)
        layout.addRow("ID (HEX):", self.txt_can_id)
        layout.addRow("Byte Index:", self.sp_byte)
        layout.addRow("Bit Index:", self.sp_bit)
        layout.addRow("Tipo Visual:", self.cb_type)

        # --- Controles de cor (LED) ---
        init_is_led = not config or config.get("visual_type", "LED") == "LED"
        init_off_color = (config.get("val_off", "#52525b") if config else "#52525b") if not init_is_led or (config and config.get("val_off", "").startswith("#")) else (config.get("val_off", "#52525b") if config else "#52525b")
        init_on_color  = (config.get("val_on",  "#10b981") if config else "#10b981") if not init_is_led or (config and config.get("val_on",  "").startswith("#")) else (config.get("val_on",  "#10b981") if config else "#10b981")

        # Garante valores de cor válidos para o botão de cor
        if not init_off_color.startswith("#"):
            init_off_color = "#52525b"
        if not init_on_color.startswith("#"):
            init_on_color = "#10b981"

        self.btn_color_off = _color_preview_btn(init_off_color, init_off_color)
        self.btn_color_off.clicked.connect(lambda: self._pick(self.btn_color_off))

        self.btn_color_on = _color_preview_btn(init_on_color, init_on_color)
        self.btn_color_on.clicked.connect(lambda: self._pick(self.btn_color_on))

        # Tamanho do LED
        self.sp_led_size = QSpinBox()
        self.sp_led_size.setRange(12, 96)
        self.sp_led_size.setValue(config.get("led_size", 32) if config else 32)
        self.sp_led_size.setSuffix(" px")

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)

        # --- Controles de texto ---
        # Usa textos padrão quando o tipo é Texto (evita hexadecimais de cor)
        if config and config.get("visual_type") == "Texto":
            default_off = config.get("val_off", "DESLIGADO")
            default_on  = config.get("val_on",  "LIGADO")
        else:
            default_off = "DESLIGADO"
            default_on  = "LIGADO"

        self.txt_off = QLineEdit(default_off)
        self.txt_off.setPlaceholderText("Texto quando DESLIGADO")
        self.txt_on  = QLineEdit(default_on)
        self.txt_on.setPlaceholderText("Texto quando LIGADO")

        # Guarda referências às labels de formulário para mostrar/ocultar
        layout.addRow("Cor DESLIGADO:", self.btn_color_off)
        layout.addRow("Cor LIGADO:", self.btn_color_on)
        layout.addRow("Tamanho LED:", self.sp_led_size)
        layout.addRow("Snap de Tamanho:", self.chk_snap_size)
        layout.addRow("Texto DESLIGADO:", self.txt_off)
        layout.addRow("Texto LIGADO:", self.txt_on)

        # Botões OK/Cancelar
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addRow(btn_layout)

        # Conectar mudança de tipo
        self.cb_type.currentTextChanged.connect(self._update_color_mode)
        self._update_color_mode(self.cb_type.currentText())

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

    def _on_snap_toggled(self, checked: bool):
        if checked:
            val = round(self.sp_led_size.value() / self.grid_size) * self.grid_size
            self.sp_led_size.setValue(max(self.grid_size, val))
            self.sp_led_size.setSingleStep(self.grid_size)
        else:
            self.sp_led_size.setSingleStep(4)

    def _pick(self, btn: QPushButton):
        _open_color_picker(btn, self)
        btn.setText(btn._color)

    def _update_color_mode(self, mode: str):
        is_led = (mode == "LED")
        form = self.layout()

        def _set_row_visible(widget, visible):
            lbl = form.labelForField(widget)
            widget.setVisible(visible)
            if lbl:
                lbl.setVisible(visible)

        _set_row_visible(self.btn_color_off, is_led)
        _set_row_visible(self.btn_color_on,  is_led)
        _set_row_visible(self.sp_led_size,   is_led)
        _set_row_visible(self.chk_snap_size, is_led)
        _set_row_visible(self.txt_off, not is_led)
        _set_row_visible(self.txt_on,  not is_led)

    def get_config(self):
        is_led = self.cb_type.currentText() == "LED"
        can_id_text = self.txt_can_id.text().strip()
        try:
            can_id_str = f"{int(can_id_text, 16):03X}"
        except ValueError:
            can_id_str = can_id_text.upper().replace("0X", "")
            
        return {
            "type": "indicator",
            "name": self.txt_name.text().strip(),
            "can_id": can_id_str,
            "byte": self.sp_byte.value(),
            "bit": self.sp_bit.value(),
            "visual_type": self.cb_type.currentText(),
            "led_size": self.sp_led_size.value(),
            "snap_size": self.chk_snap_size.isChecked(),
            "val_off": self.btn_color_off._color if is_led else self.txt_off.text().strip(),
            "val_on":  self.btn_color_on._color  if is_led else self.txt_on.text().strip(),
        }


# ---------------------------------------------------------------------------
# ControllerDialog
# ---------------------------------------------------------------------------

class ControllerDialog(QDialog):
    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Controlador / Botão")
        self.resize(420, 420)

        layout = QFormLayout(self)

        self.txt_name = QLineEdit(config.get("name", "Botão 1") if config else "Botão 1")
        self.txt_can_id = QLineEdit(config.get("can_id", "0C0") if config else "0C0")

        self.cb_format = QComboBox()
        self.cb_format.addItems(["HEX", "BIN"])
        if config and config.get("format"):
            self.cb_format.setCurrentText(config["format"])

        self.txt_payload_on  = QLineEdit(config.get("payload_on",  "01 00 00 00 00 00 00 00") if config else "01 00 00 00 00 00 00 00")
        self.txt_payload_off = QLineEdit(config.get("payload_off", "00 00 00 00 00 00 00 00") if config else "00 00 00 00 00 00 00 00")

        self.cb_behavior = QComboBox()
        self.cb_behavior.addItems([
            "Pulso (Apenas Click - envia ON)",
            "Segurar (Ao apertar ON, Ao soltar OFF)",
            "Segurar Contínuo (Envia ON a X Hz, soltar OFF)",
            "Toggle Chave (Liga ON, Desliga OFF)",
            "Toggle Contínuo (Liga ON a X Hz, Desliga OFF)"
        ])
        if config and "behavior" in config:
            idx = self.cb_behavior.findText(config["behavior"])
            if idx >= 0:
                self.cb_behavior.setCurrentIndex(idx)

        self.sp_hz = QSpinBox()
        self.sp_hz.setRange(1, 1000)
        self.sp_hz.setValue(config.get("hz", 10) if config else 10)

        # Dimensões e Snap do botão
        self.sp_width = QSpinBox()
        self.sp_width.setRange(40, 1500)
        self.sp_width.setValue(int(config.get("width", 140)) if config and config.get("width") else 140)
        self.sp_width.setSuffix(" px")

        self.sp_height = QSpinBox()
        self.sp_height.setRange(20, 800)
        self.sp_height.setValue(int(config.get("height", 45)) if config and config.get("height") else 45)
        self.sp_height.setSuffix(" px")

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)

        layout.addRow("Nome do Botão:", self.txt_name)
        layout.addRow("ID (HEX):", self.txt_can_id)
        layout.addRow("Formato dos Dados:", self.cb_format)
        layout.addRow("Payload Ligado (ON):", self.txt_payload_on)
        layout.addRow("Payload Desligado (OFF):", self.txt_payload_off)
        layout.addRow("Comportamento:", self.cb_behavior)
        layout.addRow("Frequência (Hz):", self.sp_hz)
        layout.addRow("Largura do Botão:", self.sp_width)
        layout.addRow("Altura do Botão:", self.sp_height)
        layout.addRow("Snap de Tamanho:", self.chk_snap_size)

        self.cb_behavior.currentIndexChanged.connect(self.update_visibility)
        self.update_visibility()

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.clicked.connect(self.validate_and_accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addRow(btn_layout)

    def _on_snap_toggled(self, checked: bool):
        if checked:
            w = round(self.sp_width.value() / self.grid_size) * self.grid_size
            h = round(self.sp_height.value() / self.grid_size) * self.grid_size
            self.sp_width.setValue(max(self.grid_size, w))
            self.sp_height.setValue(max(self.grid_size, h))
            self.sp_width.setSingleStep(self.grid_size)
            self.sp_height.setSingleStep(self.grid_size)
        else:
            self.sp_width.setSingleStep(10)
            self.sp_height.setSingleStep(5)

    def update_visibility(self):
        txt = self.cb_behavior.currentText()
        show_hz  = "Contínuo" in txt
        show_off = "Pulso (Apenas" not in txt

        self.sp_hz.setVisible(show_hz)
        self.layout().labelForField(self.sp_hz).setVisible(show_hz)

        self.txt_payload_off.setVisible(show_off)
        self.layout().labelForField(self.txt_payload_off).setVisible(show_off)

    def validate_and_accept(self):
        try:
            int(self.txt_can_id.text().strip(), 16)
        except ValueError:
            QMessageBox.warning(self, "Erro", "ID CAN deve ser hexadecimal.")
            return
        self.accept()

    def get_config(self):
        can_id_text = self.txt_can_id.text().strip()
        try:
            can_id_str = f"{int(can_id_text, 16):03X}"
        except ValueError:
            can_id_str = can_id_text.upper().replace("0X", "")

        return {
            "type": "controller",
            "name": self.txt_name.text().strip(),
            "can_id": can_id_str,
            "format": self.cb_format.currentText(),
            "payload_on": self.txt_payload_on.text().strip(),
            "payload_off": self.txt_payload_off.text().strip(),
            "behavior": self.cb_behavior.currentText(),
            "hz": self.sp_hz.value(),
            "width": self.sp_width.value(),
            "height": self.sp_height.value(),
            "snap_size": self.chk_snap_size.isChecked(),
        }


# ---------------------------------------------------------------------------
# GaugeDialog & CAN Signal Helpers
# ---------------------------------------------------------------------------

def parse_factor_str(s: str | float | int) -> float:
    """Converte string de fator (ex: '0.125', '1/256', '/256', '0,05', 'x0.125') para float com segurança."""
    if isinstance(s, (int, float)):
        return float(s)
    s_str = str(s).strip().replace(",", ".")
    s_str = s_str.lstrip("*xX· ").strip()
    if not s_str:
        return 1.0
    if "/" in s_str:
        parts = s_str.split("/", 1)
        try:
            num_s = parts[0].strip()
            num = float(num_s) if num_s else 1.0
            den = float(parts[1].strip())
            if den != 0.0:
                return num / den
        except ValueError:
            pass
    try:
        return float(s_str)
    except ValueError:
        return 1.0


def extract_can_signal(
    payload: list[int],
    start_byte: int = 0,
    start_bit: int = 0,
    bit_len: int = 8,
    endianness: str = "little",
    signed: bool = False
) -> int:
    """
    Extrai sinal de até 64 bits de um payload CAN (0..8 bytes).
    
    start_byte: 0..7 (Byte inicial)
    start_bit:  0..7 (bit inicial dentro do start_byte, 0 = LSB)
    bit_len:    1..64 bits
    endianness: 'little' (Intel / J1939) ou 'big' (Motorola)
    signed:     se True, interpreta complemento de 2 (valores negativos)
    """
    if not payload:
        return 0

    data = [b & 0xFF for b in payload]
    if len(data) < 8:
        data = data + [0] * (8 - len(data))

    bit_len = max(1, min(64, int(bit_len)))
    start_byte = max(0, min(7, int(start_byte)))
    start_bit = max(0, min(7, int(start_bit)))
    endianness = str(endianness).lower()

    if endianness == "little":
        # Little-Endian (Intel / J1939): Byte 0 é LSB
        global_bit = start_byte * 8 + start_bit
        raw_64 = 0
        for i, b in enumerate(data):
            raw_64 |= b << (8 * i)
        val = (raw_64 >> global_bit) & ((1 << bit_len) - 1)
    else:
        # Big-Endian (Motorola): Byte 0 é MSB
        raw_64 = 0
        for b in data:
            raw_64 = (raw_64 << 8) | b
        shift = 64 - (start_byte * 8 + start_bit + bit_len)
        if shift >= 0:
            val = (raw_64 >> shift) & ((1 << bit_len) - 1)
        else:
            val = (raw_64 << (-shift)) & ((1 << bit_len) - 1)

    if signed:
        sign_bit = 1 << (bit_len - 1)
        if val & sign_bit:
            val -= (1 << bit_len)

    return val


class GaugeDialog(QDialog):
    """Diálogo de configuração para o Gauge (indicador analógico / numérico)."""

    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Gauge")
        self.resize(590, 610)

        main_layout = QVBoxLayout(self)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, 1)

        # ==========================================================
        # ABA 1: Mostrador & Visual
        # ==========================================================
        tab_visual = QWidget()
        form_visual = QFormLayout(tab_visual)

        self.txt_name = QLineEdit(config.get("name", "Meu Gauge") if config else "Meu Gauge")

        self.cb_style = QComboBox()
        self.cb_style.addItems(["Arco", "Barra Horizontal", "Barra Vertical", "Texto Apenas"])
        self.cb_style.setCurrentText(config.get("style", "Arco") if config else "Arco")

        can_id_def = config.get("can_id", "0CF00400" if not config else "111") if config else "111"
        self.txt_can_id = QLineEdit(str(can_id_def))
        self.txt_can_id.setPlaceholderText("ID em HEX (ex: 0CF00400 ou 111)")

        self.txt_unit = QLineEdit(config.get("unit", "") if config else "")
        self.txt_unit.setPlaceholderText("Unidade (ex: rpm, km/h, °C, %)")
        self.txt_unit.textChanged.connect(self._update_all_previews)

        # Faixa do mostrador
        self.sp_display_min = QDoubleSpinBox()
        self.sp_display_min.setRange(-9999999.0, 9999999.0)
        self.sp_display_min.setDecimals(2)
        disp_min_val = config.get("display_min", config.get("val_min_conv", 0.0)) if config else 0.0
        self.sp_display_min.setValue(disp_min_val)

        self.sp_display_max = QDoubleSpinBox()
        self.sp_display_max.setRange(-9999999.0, 9999999.0)
        self.sp_display_max.setDecimals(2)
        disp_max_val = config.get("display_max", config.get("val_max_conv", 3000.0 if not config else 100.0)) if config else 100.0
        self.sp_display_max.setValue(disp_max_val)

        range_layout = QHBoxLayout()
        range_layout.addWidget(QLabel("Mínimo:"))
        range_layout.addWidget(self.sp_display_min)
        range_layout.addWidget(QLabel("Máximo:"))
        range_layout.addWidget(self.sp_display_max)

        self.chk_float = QCheckBox("Exibir casas decimais na tela")
        self.chk_float.setChecked(config.get("show_float", False) if config else False)

        self.chk_invert = QCheckBox("Inverter direção de crescimento gráfico")
        self.chk_invert.setChecked(config.get("invert_direction", False) if config else False)

        self._is_editing = bool(config)

        # Determina dimensões iniciais (largura e altura)
        init_style = config.get("style", "Arco") if config else "Arco"
        cfg_w = config.get("width") if config else None
        cfg_h = config.get("height") if config else None
        cfg_size = config.get("gauge_size", 160) if config else 160

        if cfg_w is not None and cfg_h is not None and int(cfg_w) > 0 and int(cfg_h) > 0:
            init_w = int(cfg_w)
            init_h = int(cfg_h)
        elif init_style == "Barra Horizontal":
            init_w = int(cfg_size) if int(cfg_size) > 40 else 240
            init_h = int(cfg_h) if cfg_h and int(cfg_h) > 0 else 60
        elif init_style == "Barra Vertical":
            init_w = int(cfg_w) if cfg_w and int(cfg_w) > 0 else 70
            init_h = int(cfg_size) if int(cfg_size) > 60 else 220
        elif init_style == "Texto Apenas":
            init_w = int(cfg_size) if int(cfg_size) > 40 else 160
            init_h = int(cfg_h) if cfg_h and int(cfg_h) > 0 else 60
        else:  # Arco
            init_w = int(cfg_size)
            init_h = int(cfg_size) + 30

        self.sp_width = QSpinBox()
        self.sp_width.setRange(24, 2000)
        self.sp_width.setValue(init_w)
        self.sp_width.setSuffix(" px")
        self.sp_width.setSingleStep(self.grid_size)

        self.sp_height = QSpinBox()
        self.sp_height.setRange(24, 2000)
        self.sp_height.setValue(init_h)
        self.sp_height.setSuffix(" px")
        self.sp_height.setSingleStep(self.grid_size)

        self.sp_size = self.sp_width

        dim_layout = QHBoxLayout()
        dim_layout.addWidget(QLabel("Largura:"))
        dim_layout.addWidget(self.sp_width)
        dim_layout.addWidget(QLabel("Altura:"))
        dim_layout.addWidget(self.sp_height)

        self.cb_style.currentIndexChanged.connect(self._on_style_changed)

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)

        # Cartão de resumo da decodificação ativa
        t = theme_manager.tokens
        self.lbl_signal_summary = QLabel()
        self.lbl_signal_summary.setStyleSheet(
            f"QLabel {{ background-color: {t['bg_subtle']}; color: {t['accent_text']}; border: 1px solid {t['border_strong']}; "
            "border-radius: 6px; padding: 8px 12px; font-size: 11px; font-weight: bold; }"
        )
        self.lbl_signal_summary.setWordWrap(True)

        form_visual.addRow("Nome do Widget:", self.txt_name)
        form_visual.addRow("Estilo Visual:", self.cb_style)
        form_visual.addRow("ID CAN (HEX):", self.txt_can_id)
        form_visual.addRow("Unidade de Medida:", self.txt_unit)
        form_visual.addRow("Faixa no Mostrador:", range_layout)
        form_visual.addRow("", self.chk_float)
        form_visual.addRow("", self.chk_invert)
        form_visual.addRow("Dimensões (L × A):", dim_layout)
        form_visual.addRow("Snap de Grade:", self.chk_snap_size)
        form_visual.addRow("Decodificação Ativa:", self.lbl_signal_summary)

        self.tabs.addTab(tab_visual, "📊 Mostrador & Visual")

        # ==========================================================
        # ABA 2: Decodificação Avançada (J1939 / DBC / Bits)
        # ==========================================================
        tab_advanced = QWidget()
        vbox_adv = QVBoxLayout(tab_advanced)
        vbox_adv.setSpacing(10)

        # 1. Modo de conversão
        top_mode_box = QGroupBox("Modo de Conversão / Cálculo")
        top_mode_layout = QVBoxLayout(top_mode_box)
        self.cb_mode = QComboBox()
        self.cb_mode.addItems([
            "Fórmula Direta: (Raw × Fator) + Offset  [Padrão J1939 / DBC]",
            "Escala por 2 Pontos (Min/Max Raw ➔ Min/Max Conv)  [Legado]"
        ])
        if config:
            if "conversion_mode" in config:
                is_two_point_init = (config.get("conversion_mode") == "two_point")
            elif "factor" in config or "factor_str" in config:
                is_two_point_init = False
            else:
                is_two_point_init = ("val_min_raw" in config)
        else:
            is_two_point_init = False
        self.cb_mode.setCurrentIndex(1 if is_two_point_init else 0)
        self.cb_mode.currentIndexChanged.connect(self._on_mode_changed)
        top_mode_layout.addWidget(self.cb_mode)
        vbox_adv.addWidget(top_mode_box)

        # 2. Grupo Extração de Bits
        bits_box = QGroupBox("Extração de Bits do Barramento CAN")
        form_bits = QFormLayout(bits_box)

        self.cb_endianness = QComboBox()
        self.cb_endianness.addItems([
            "Little-Endian (Intel / J1939 — LSB no Byte Inicial)",
            "Big-Endian (Motorola — MSB no Byte Inicial)"
        ])
        default_endian = config.get("endianness", "big" if is_two_point_init else "little") if config else "little"
        self.cb_endianness.setCurrentIndex(0 if default_endian == "little" else 1)
        self.cb_endianness.currentIndexChanged.connect(self._update_all_previews)

        self.sp_byte = QSpinBox()
        self.sp_byte.setRange(0, 7)
        self.sp_byte.setValue(config.get("start_byte", config.get("byte", 0)) if config else 0)
        self.sp_byte.valueChanged.connect(self._update_all_previews)

        self.sp_start_bit = QSpinBox()
        self.sp_start_bit.setRange(0, 7)
        self.sp_start_bit.setValue(config.get("start_bit", 0) if config else 0)
        self.sp_start_bit.valueChanged.connect(self._update_all_previews)

        self.lbl_global_bit = QLabel("Bit global: 0 (B0.0)")
        self.lbl_global_bit.setStyleSheet("color: #a1a1aa; font-size: 11px;")

        byte_bit_layout = QHBoxLayout()
        byte_bit_layout.addWidget(QLabel("Byte (0–7):"))
        byte_bit_layout.addWidget(self.sp_byte)
        byte_bit_layout.addWidget(QLabel("Bit inicial (0–7):"))
        byte_bit_layout.addWidget(self.sp_start_bit)
        byte_bit_layout.addWidget(self.lbl_global_bit)
        byte_bit_layout.addStretch()

        self.sp_bit_length = QSpinBox()
        self.sp_bit_length.setRange(1, 64)
        def_bits = config.get("bit_length", config.get("byte_len", 1) * 8) if config else 16
        self.sp_bit_length.setValue(def_bits)
        self.sp_bit_length.valueChanged.connect(self._update_all_previews)

        btn_8b = QPushButton("8 bits (1B)")
        btn_8b.clicked.connect(lambda: self.sp_bit_length.setValue(8))
        btn_16b = QPushButton("16 bits (2B)")
        btn_16b.clicked.connect(lambda: self.sp_bit_length.setValue(16))
        btn_24b = QPushButton("24 bits (3B)")
        btn_24b.clicked.connect(lambda: self.sp_bit_length.setValue(24))
        btn_32b = QPushButton("32 bits (4B)")
        btn_32b.clicked.connect(lambda: self.sp_bit_length.setValue(32))

        for btn in (btn_8b, btn_16b, btn_24b, btn_32b):
            btn.setStyleSheet("background-color: #3f3f46; color: white; padding: 3px 8px; border-radius: 3px; font-size: 11px;")

        bit_len_layout = QHBoxLayout()
        bit_len_layout.addWidget(self.sp_bit_length)
        bit_len_layout.addWidget(btn_8b)
        bit_len_layout.addWidget(btn_16b)
        bit_len_layout.addWidget(btn_24b)
        bit_len_layout.addWidget(btn_32b)
        bit_len_layout.addStretch()

        self.cb_signed = QComboBox()
        self.cb_signed.addItems(["Sem Sinal (Unsigned — positivo)", "Com Sinal (Signed — Complemento de 2)"])
        self.cb_signed.setCurrentIndex(1 if (config and config.get("is_signed", False)) else 0)
        self.cb_signed.currentIndexChanged.connect(self._update_all_previews)

        form_bits.addRow("Ordem dos Bytes (Endianness):", self.cb_endianness)
        form_bits.addRow("Posição Inicial:", byte_bit_layout)
        form_bits.addRow("Quantidade de Bits:", bit_len_layout)
        form_bits.addRow("Tipo Numérico:", self.cb_signed)
        vbox_adv.addWidget(bits_box)

        # 3. Grupo Fórmula Direta
        self.formula_box = QGroupBox("Fórmula de Conversão Direta")
        form_formula = QFormLayout(self.formula_box)

        # Atalhos rápidos para sinais clássicos J1939
        btn_preset_rpm = QPushButton("RPM (×0.125)")
        btn_preset_speed = QPushButton("Velocidade (1/256)")
        btn_preset_temp = QPushButton("Temp (°C, -40)")
        btn_preset_torque = QPushButton("Torque (% -125)")

        def _apply_preset(factor_s, offset_v, unit_s, min_d, max_d):
            self.txt_factor.setText(factor_s)
            self.sp_offset.setValue(offset_v)
            if not self.txt_unit.text().strip():
                self.txt_unit.setText(unit_s)
            if self.sp_display_max.value() == 100.0 and self.sp_display_min.value() == 0.0:
                self.sp_display_min.setValue(min_d)
                self.sp_display_max.setValue(max_d)
            self._update_all_previews()

        btn_preset_rpm.clicked.connect(lambda: _apply_preset("0.125", 0.0, "rpm", 0.0, 3000.0))
        btn_preset_speed.clicked.connect(lambda: _apply_preset("1/256", 0.0, "km/h", 0.0, 50.0))
        btn_preset_temp.clicked.connect(lambda: _apply_preset("1.0", -40.0, "°C", 0.0, 120.0))
        btn_preset_torque.clicked.connect(lambda: _apply_preset("1.0", -125.0, "%", -125.0, 125.0))

        presets_layout = QHBoxLayout()
        for b in (btn_preset_rpm, btn_preset_speed, btn_preset_temp, btn_preset_torque):
            b.setStyleSheet("background-color: #27272a; color: #38bdf8; border: 1px solid #3f3f46; border-radius: 3px; padding: 3px 6px; font-size: 10px; font-weight: bold;")
            presets_layout.addWidget(b)
        presets_layout.addStretch()
        form_formula.addRow("Atalhos J1939:", presets_layout)

        factor_init = str(config.get("factor_str", config.get("factor", "0.125" if not config else "1.0"))) if config else "0.125"
        self.txt_factor = QLineEdit(factor_init)
        self.txt_factor.setPlaceholderText("ex: 0.125 ou 1/256")
        self.txt_factor.textChanged.connect(self._update_all_previews)

        self.sp_offset = QDoubleSpinBox()
        self.sp_offset.setRange(-9999999.0, 9999999.0)
        self.sp_offset.setDecimals(4)
        self.sp_offset.setValue(config.get("offset", 0.0) if config else 0.0)
        self.sp_offset.valueChanged.connect(self._update_all_previews)

        self.lbl_formula_display = QLabel("Fórmula: Valor = (Raw × 1.0) + 0.0")
        self.lbl_formula_display.setStyleSheet("color: #10b981; font-weight: bold; font-size: 12px;")

        # Simulador de teste interativo
        sim_layout = QHBoxLayout()
        self.sp_sim_raw = QSpinBox()
        self.sp_sim_raw.setRange(-2147483648, 2147483647)
        self.sp_sim_raw.setValue(7200)
        self.sp_sim_raw.valueChanged.connect(self._update_all_previews)
        self.lbl_sim_result = QLabel("➔ 900.00")
        self.lbl_sim_result.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 12px;")
        sim_layout.addWidget(QLabel("Teste com Raw:"))
        sim_layout.addWidget(self.sp_sim_raw)
        sim_layout.addWidget(self.lbl_sim_result)
        sim_layout.addStretch()

        form_formula.addRow("Fator (Multiplicador):", self.txt_factor)
        form_formula.addRow("Offset (Deslocamento):", self.sp_offset)
        form_formula.addRow("Fórmula Resultante:", self.lbl_formula_display)
        form_formula.addRow("Simulador Rápido:", sim_layout)
        vbox_adv.addWidget(self.formula_box)

        # 4. Grupo Escala por 2 Pontos (Legado)
        self.two_point_box = QGroupBox("Escala por Dois Pontos (Modo Legado)")
        form_two_point = QFormLayout(self.two_point_box)

        self.sp_min_raw = QSpinBox()
        self.sp_min_raw.setRange(-2147483648, 2147483647)
        self.sp_min_raw.setValue(config.get("val_min_raw", 0) if config else 0)
        self.sp_min_raw.valueChanged.connect(self._update_all_previews)

        self.sp_max_raw = QSpinBox()
        self.sp_max_raw.setRange(-2147483648, 2147483647)
        self.sp_max_raw.setValue(config.get("val_max_raw", 255) if config else 255)
        self.sp_max_raw.valueChanged.connect(self._update_all_previews)

        self.sp_min_conv = QDoubleSpinBox()
        self.sp_min_conv.setRange(-9999999.0, 9999999.0)
        self.sp_min_conv.setDecimals(4)
        self.sp_min_conv.setValue(config.get("val_min_conv", 0.0) if config else 0.0)
        self.sp_min_conv.valueChanged.connect(self._update_all_previews)

        self.sp_max_conv = QDoubleSpinBox()
        self.sp_max_conv.setRange(-9999999.0, 9999999.0)
        self.sp_max_conv.setDecimals(4)
        self.sp_max_conv.setValue(config.get("val_max_conv", 100.0) if config else 100.0)
        self.sp_max_conv.valueChanged.connect(self._update_all_previews)

        self.lbl_two_point_factor = QLabel("Fator calculado: --")
        self.lbl_two_point_factor.setStyleSheet("color: #a1a1aa; font-style: italic;")

        form_two_point.addRow("Valor Inicial Raw:", self.sp_min_raw)
        form_two_point.addRow("Valor Final Raw:", self.sp_max_raw)
        form_two_point.addRow("Valor Inicial Convertido:", self.sp_min_conv)
        form_two_point.addRow("Valor Final Convertido:", self.sp_max_conv)
        form_two_point.addRow("", self.lbl_two_point_factor)
        vbox_adv.addWidget(self.two_point_box)

        self.tabs.addTab(tab_advanced, "⚙️ Decodificação Avançada (J1939 / Bits)")

        # Botões inferiores
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Salvar Configurações")
        btn_ok.setStyleSheet("QPushButton { background-color: #10b981; color: white; padding: 6px 16px; border-radius: 4px; font-weight: bold; } QPushButton:hover { background-color: #059669; }")
        btn_ok.clicked.connect(self._validate_and_accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        main_layout.addLayout(btn_layout)

        self._on_mode_changed(self.cb_mode.currentIndex())
        self._update_all_previews()

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

    def _on_style_changed(self, idx: int):
        if not getattr(self, "_is_editing", False):
            style = self.cb_style.currentText()
            if style == "Barra Horizontal":
                self.sp_width.setValue(240)
                self.sp_height.setValue(60)
            elif style == "Barra Vertical":
                self.sp_width.setValue(70)
                self.sp_height.setValue(220)
            elif style == "Texto Apenas":
                self.sp_width.setValue(160)
                self.sp_height.setValue(60)
            else:  # Arco
                self.sp_width.setValue(160)
                self.sp_height.setValue(190)

    def _on_snap_toggled(self, checked: bool):
        if checked:
            w = round(self.sp_width.value() / self.grid_size) * self.grid_size
            h = round(self.sp_height.value() / self.grid_size) * self.grid_size
            self.sp_width.setValue(max(self.grid_size, w))
            self.sp_height.setValue(max(self.grid_size, h))
            self.sp_width.setSingleStep(self.grid_size)
            self.sp_height.setSingleStep(self.grid_size)
        else:
            self.sp_width.setSingleStep(10)
            self.sp_height.setSingleStep(10)

    def _on_mode_changed(self, idx: int):
        is_factor = (idx == 0)
        self.formula_box.setVisible(is_factor)
        self.two_point_box.setVisible(not is_factor)
        self._update_all_previews()

    def _update_all_previews(self):
        s_byte = self.sp_byte.value()
        s_bit = self.sp_start_bit.value()
        global_bit = s_byte * 8 + s_bit
        self.lbl_global_bit.setText(f"Bit global: {global_bit} (B{s_byte}.{s_bit})")

        unit = self.txt_unit.text().strip()
        unit_str = f" {unit}" if unit else ""

        is_factor = (self.cb_mode.currentIndex() == 0)
        if is_factor:
            factor = parse_factor_str(self.txt_factor.text())
            offset = self.sp_offset.value()
            sign_str = f"+ {offset:g}" if offset >= 0 else f"- {abs(offset):g}"
            self.lbl_formula_display.setText(f"Fórmula: Valor = (Raw × {factor:g}) {sign_str}{unit_str}")

            sim_raw = self.sp_sim_raw.value()
            sim_val = (sim_raw * factor) + offset
            self.lbl_sim_result.setText(f"➔ {sim_val:.2f}{unit_str}")
        else:
            d_raw = self.sp_max_raw.value() - self.sp_min_raw.value()
            d_conv = self.sp_max_conv.value() - self.sp_min_conv.value()
            if d_raw == 0:
                self.lbl_two_point_factor.setText("Fator: N/A (delta zero)")
            else:
                self.lbl_two_point_factor.setText(f"Fator de conversão: {d_conv / d_raw:.4f}")

        # Resumo da configuração
        endian_str = "Intel (Little-Endian)" if self.cb_endianness.currentIndex() == 0 else "Motorola (Big-Endian)"
        bits_str = f"{self.sp_bit_length.value()} bits"
        byte_str = f"B{s_byte}" if s_bit == 0 else f"B{s_byte}.{s_bit}"
        if is_factor:
            factor = parse_factor_str(self.txt_factor.text())
            offset = self.sp_offset.value()
            sign_text = f"+{offset:g}" if offset >= 0 else f"{offset:g}"
            self.lbl_signal_summary.setText(
                f"📌 {endian_str} | {byte_str} ({bits_str}) | Fator: {factor:g} | Offset: {sign_text}{unit_str}"
            )
        else:
            self.lbl_signal_summary.setText(
                f"📌 {endian_str} | {byte_str} ({bits_str}) | 2 Pontos ({self.sp_min_raw.value()}➔{self.sp_min_conv.value()})"
            )

    def _validate_and_accept(self):
        try:
            int(self.txt_can_id.text().strip(), 16)
        except ValueError:
            QMessageBox.warning(self, "Erro", "ID CAN deve ser um valor hexadecimal válido (ex: 0CF00400 ou 18FEF147).")
            return
        if self.cb_mode.currentIndex() == 1:
            if self.sp_min_raw.value() == self.sp_max_raw.value():
                QMessageBox.warning(self, "Erro", "No modo 2 pontos, o valor inicial e final raw não podem ser iguais.")
                return
        self.accept()

    def get_config(self):
        can_id_text = self.txt_can_id.text().strip()
        try:
            can_id_int = int(can_id_text, 16) if not can_id_text.lower().startswith("0x") else int(can_id_text, 0)
            if can_id_int <= 0x7FF:
                can_id_str = f"{can_id_int:03X}"
            else:
                can_id_str = f"{can_id_int:08X}"
        except ValueError:
            can_id_str = can_id_text.upper().replace("0X", "")

        is_factor_mode = (self.cb_mode.currentIndex() == 0)
        factor_val = parse_factor_str(self.txt_factor.text())
        offset_val = self.sp_offset.value()

        endianness_val = "little" if self.cb_endianness.currentIndex() == 0 else "big"
        start_byte_val = self.sp_byte.value()
        start_bit_val = self.sp_start_bit.value()
        bit_len_val = self.sp_bit_length.value()
        is_signed_val = (self.cb_signed.currentIndex() == 1)

        disp_min = self.sp_display_min.value()
        disp_max = self.sp_display_max.value()

        raw_min = self.sp_min_raw.value()
        raw_max = self.sp_max_raw.value()
        conv_min = self.sp_min_conv.value()
        conv_max = self.sp_max_conv.value()

        return {
            "type": "gauge",
            "name": self.txt_name.text().strip(),
            "style": self.cb_style.currentText(),
            "can_id": can_id_str,
            "unit": self.txt_unit.text().strip(),
            "width": self.sp_width.value(),
            "height": self.sp_height.value(),
            "gauge_size": max(self.sp_width.value(), self.sp_height.value()),
            "snap_size": self.chk_snap_size.isChecked(),
            "invert_direction": self.chk_invert.isChecked(),
            "show_float": self.chk_float.isChecked(),

            # Modo de conversão
            "conversion_mode": "factor_offset" if is_factor_mode else "two_point",

            # Decodificação avançada de bits
            "endianness": endianness_val,
            "start_byte": start_byte_val,
            "start_bit": start_bit_val,
            "bit_length": bit_len_val,
            "is_signed": is_signed_val,

            # Fórmula direta
            "factor": factor_val,
            "factor_str": self.txt_factor.text().strip(),
            "offset": offset_val,

            # Faixa do mostrador
            "display_min": disp_min,
            "display_max": disp_max,

            # Retrocompatibilidade (modo legado 2 pontos e byte/byte_len)
            "byte": start_byte_val,
            "byte_len": max(1, (bit_len_val + 7) // 8),
            "val_min_raw": raw_min,
            "val_max_raw": raw_max,
            "val_min_conv": disp_min if is_factor_mode else conv_min,
            "val_max_conv": disp_max if is_factor_mode else conv_max,
        }



# ---------------------------------------------------------------------------
# MultiIndicatorDialog  (Beta)
# ---------------------------------------------------------------------------

def _parse_pattern(pattern_str: str, fmt: str) -> list:
    """
    Converte string de padrao em lista de 8 itens (int ou None = don't care).
    Exemplo HEX: '01 xx FF xx xx xx xx xx'  -> [1, None, 255, None, None, None, None, None]
    Exemplo BIN: '00000001 xxxxxxxx ...'    -> [1, None, ...]
    """
    parts = pattern_str.strip().split()
    result = []
    for p in parts[:8]:
        if all(c in ('x', 'X', '?', '-') for c in p) and len(p) > 0:
            result.append(None)
        else:
            try:
                result.append(int(p, 16 if fmt == 'HEX' else 2))
            except ValueError:
                result.append(None)
    while len(result) < 8:
        result.append(None)
    return result


def _format_pattern(pattern: list, fmt: str) -> str:
    """Converte lista interna -> string legivel para o campo de texto."""
    parts = []
    for v in pattern:
        if v is None:
            parts.append('xx' if fmt == 'HEX' else 'xxxxxxxx')
        else:
            parts.append(f'{v:02X}' if fmt == 'HEX' else f'{v:08b}')
    return ' '.join(parts)


class _StateRow:
    """Agrupa os widgets de uma linha de estado no MultiIndicatorDialog."""

    def __init__(self, parent_layout, label: str, color: str,
                 pattern: list, fmt: str, aux_text: str = ''):
        self.fmt = fmt
        self.destroyed = False

        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 2, 0, 2)
        row_layout.setSpacing(6)

        self.txt_label = QLineEdit(label)
        self.txt_label.setPlaceholderText('Nome do estado')
        self.txt_label.setFixedWidth(110)

        self.txt_aux = QLineEdit(aux_text)
        self.txt_aux.setPlaceholderText('Texto auxiliar (opcional)')
        self.txt_aux.setMinimumWidth(130)

        self.btn_color = _color_preview_btn(color, color)
        self.btn_color.setFixedWidth(75)
        self.btn_color.clicked.connect(lambda: self._pick_color())

        self.txt_pattern = QLineEdit(_format_pattern(pattern, fmt))
        self.txt_pattern.setPlaceholderText('ex: 01 xx xx xx xx xx xx xx')
        self.txt_pattern.setToolTip(
            "Define quais bytes devem ser verificados.\n"
            "'xx' = qualquer valor (don't care).\n"
            "Exemplo HEX: 01 xx FF xx xx xx xx xx\n"
            "Exemplo BIN: 00000001 xxxxxxxx xxxxxxxx ...\n"
            "O primeiro estado que casar com o payload recebido é exibido."
        )

        btn_del = QPushButton('✕')
        btn_del.setFixedSize(26, 26)
        btn_del.setStyleSheet(
            'QPushButton { background-color: #7f1d1d; color: white; border-radius: 4px; font-weight: bold; }'
            'QPushButton:hover { background-color: #b91c1c; }'
        )
        btn_del.clicked.connect(lambda: self._remove(row_widget, parent_layout))

        row_layout.addWidget(self.txt_label)
        row_layout.addWidget(self.txt_aux, 1)
        row_layout.addWidget(self.btn_color)
        row_layout.addWidget(self.txt_pattern, 2)
        row_layout.addWidget(btn_del)

        self.row_widget = row_widget
        parent_layout.addWidget(row_widget)

    def _pick_color(self):
        _open_color_picker(self.btn_color)
        self.btn_color.setText(self.btn_color._color)

    def _remove(self, widget, layout):
        self.destroyed = True
        layout.removeWidget(widget)
        widget.deleteLater()

    def update_format(self, new_fmt: str):
        if self.destroyed:
            return
        old_pattern = _parse_pattern(self.txt_pattern.text(), self.fmt)
        self.fmt = new_fmt
        self.txt_pattern.setText(_format_pattern(old_pattern, new_fmt))

    def get_state(self) -> dict:
        return {
            'label': self.txt_label.text().strip(),
            'aux_text': self.txt_aux.text().strip(),
            'color': self.btn_color._color,
            'pattern': _parse_pattern(self.txt_pattern.text(), self.fmt),
        }

    def is_alive_and_valid(self) -> bool:
        return (not self.destroyed) and bool(self.txt_label.text().strip() or self.txt_aux.text().strip())


class MultiIndicatorDialog(QDialog):
    """
    Diálogo para o Indicador Multi-Estado.

    Permite criar N estados com nome, texto auxiliar, cor e padrão de bytes.
    Suporta HEX e BIN. 'xx' / 'xxxxxxxx' = don't care (byte ignorado na comparação).
    O primeiro estado cujo padrão casar com o payload recebido é exibido.
    """

    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle('Configurar Indicador Multi-Estado')
        self.resize(760, 560)
        self._state_rows = []
        self._fmt = config.get('pattern_format', 'HEX') if config else 'HEX'

        outer = QVBoxLayout(self)
        form = QFormLayout()

        self.txt_name = QLineEdit(config.get('name', 'Indicador') if config else 'Indicador')
        self.txt_can_id = QLineEdit(config.get('can_id', '100') if config else '100')
        self.txt_can_id.setPlaceholderText('ID em HEX (ex: 100)')

        self.cb_visual = QComboBox()
        self.cb_visual.addItems(['LED', 'Texto'])
        if config and config.get('visual_type') == 'Texto':
            self.cb_visual.setCurrentText('Texto')

        self.sp_led_size = QSpinBox()
        self.sp_led_size.setRange(12, 96)
        self.sp_led_size.setValue(config.get('led_size', 32) if config else 32)
        self.sp_led_size.setSuffix(' px')

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)

        self.cb_fmt = QComboBox()
        self.cb_fmt.addItems(['HEX', 'BIN'])
        self.cb_fmt.setCurrentText(self._fmt)
        self.cb_fmt.currentTextChanged.connect(self._on_fmt_changed)

        default_lbl   = config.get('default_label', '??') if config else '??'
        default_aux   = config.get('default_aux_text', '') if config else ''
        default_color = config.get('default_color', '#52525b') if config else '#52525b'
        self.txt_default_label = QLineEdit(default_lbl)
        self.txt_default_label.setPlaceholderText('Nome padrão')
        self.txt_default_label.setFixedWidth(110)

        self.txt_default_aux = QLineEdit(default_aux)
        self.txt_default_aux.setPlaceholderText('Texto auxiliar padrão (opcional)')

        self.btn_default_color = _color_preview_btn(default_color, default_color)
        self.btn_default_color.setFixedWidth(75)
        self.btn_default_color.clicked.connect(lambda: self._pick_default_color())

        default_row_layout = QHBoxLayout()
        default_row_layout.addWidget(self.txt_default_label)
        default_row_layout.addWidget(self.txt_default_aux, 1)
        default_row_layout.addWidget(self.btn_default_color)

        form.addRow('Nome:', self.txt_name)
        form.addRow('ID CAN (HEX):', self.txt_can_id)
        form.addRow('Tipo Visual:', self.cb_visual)
        form.addRow('Tamanho LED:', self.sp_led_size)
        form.addRow('Snap de Tamanho:', self.chk_snap_size)
        form.addRow('Formato do padrão:', self.cb_fmt)
        form.addRow('Estado padrão (nome + aux + cor):', default_row_layout)
        outer.addLayout(form)

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

        hdr_layout = QHBoxLayout()
        lbl_h = QLabel('Estados  (ordem importa: primeiro que casar é exibido)')
        lbl_h.setStyleSheet('font-weight: bold; margin-top: 6px;')
        tip = QLabel("  xx = don't care")
        tip.setStyleSheet('color: #a1a1aa; font-size: 11px;')
        hdr_layout.addWidget(lbl_h)
        hdr_layout.addWidget(tip)
        hdr_layout.addStretch()
        outer.addLayout(hdr_layout)

        col_hdr = QHBoxLayout()
        for txt, stretch, fixed in [
            ('Nome do Estado', 0, 110),
            ('Texto Auxiliar (Subtítulo)', 1, -1),
            ('Cor', 0, 75),
            ('Padrão de bytes (B0 B1 B2 B3 B4 B5 B6 B7)', 2, -1),
            ('', 0, 26)
        ]:
            lbl = QLabel(txt)
            lbl.setStyleSheet('color: #71717a; font-size: 10px;')
            if fixed > 0:
                lbl.setFixedWidth(fixed)
            col_hdr.addWidget(lbl, stretch)
        outer.addLayout(col_hdr)

        # Área de estados com barra de rolagem (ScrollArea)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background-color: transparent; }")

        states_container = QWidget()
        states_container.setStyleSheet("background-color: transparent;")
        self.states_area = QVBoxLayout(states_container)
        self.states_area.setSpacing(4)
        self.states_area.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(states_container)
        outer.addWidget(scroll, 1)

        if config and config.get('states'):
            for st in config['states']:
                self._add_state_row(
                    st.get('label', ''),
                    st.get('color', '#10b981'),
                    st.get('pattern', [None]*8),
                    st.get('aux_text', '')
                )
        else:
            self._add_state_row('Estado 0', '#52525b', [0] + [None]*7, 'Desligado')
            self._add_state_row('Estado 1', '#10b981', [1] + [None]*7, 'Ligado')

        btn_add = QPushButton('+ Adicionar Estado')
        btn_add.setStyleSheet(
            'QPushButton { background-color: #1e3a5f; color: white; padding: 6px 14px;'
            ' border-radius: 4px; font-weight: bold; }'
            'QPushButton:hover { background-color: #1d4ed8; }'
        )
        btn_add.clicked.connect(lambda: self._add_state_row('Novo Estado', '#3b82f6', [None]*8, ''))
        outer.addWidget(btn_add)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet('color: #323238;')
        outer.addWidget(sep)

        btn_row = QHBoxLayout()
        btn_ok = QPushButton('Salvar')
        btn_ok.setStyleSheet('QPushButton { background-color: #10b981; color: white; padding: 6px 16px; border-radius: 4px; font-weight: bold; } QPushButton:hover { background-color: #059669; }')
        btn_ok.clicked.connect(self._validate_and_accept)
        btn_cancel = QPushButton('Cancelar')
        btn_cancel.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        outer.addLayout(btn_row)

        self.cb_visual.currentTextChanged.connect(self._update_led_visibility)
        self._update_led_visibility(self.cb_visual.currentText())

    def _on_snap_toggled(self, checked: bool):
        if checked:
            val = round(self.sp_led_size.value() / self.grid_size) * self.grid_size
            self.sp_led_size.setValue(max(self.grid_size, val))
            self.sp_led_size.setSingleStep(self.grid_size)
        else:
            self.sp_led_size.setSingleStep(4)

    def _add_state_row(self, label: str, color: str, pattern: list, aux_text: str = ''):
        row = _StateRow(self.states_area, label, color, pattern, self._fmt, aux_text)
        self._state_rows.append(row)

    def _pick_default_color(self):
        _open_color_picker(self.btn_default_color, self)
        self.btn_default_color.setText(self.btn_default_color._color)

    def _on_fmt_changed(self, new_fmt: str):
        self._fmt = new_fmt
        for row in self._state_rows:
            row.update_format(new_fmt)

    def _update_led_visibility(self, visual_type: str):
        self.sp_led_size.setVisible(visual_type == 'LED')

    def _validate_and_accept(self):
        try:
            int(self.txt_can_id.text().strip(), 16)
        except ValueError:
            QMessageBox.warning(self, 'Erro', 'ID CAN deve ser hexadecimal.')
            return
        valid = [r for r in self._state_rows if r.is_alive_and_valid()]
        if not valid:
            QMessageBox.warning(self, 'Erro',
                                'Adicione pelo menos um estado com nome preenchido.')
            return
        self.accept()

    def get_config(self) -> dict:
        can_id_text = self.txt_can_id.text().strip()
        try:
            can_id_str = f'{int(can_id_text, 16):03X}'
        except ValueError:
            can_id_str = can_id_text.upper().replace('0X', '')

        valid = [r for r in self._state_rows if r.is_alive_and_valid()]
        return {
            'type': 'multi_indicator',
            'name': self.txt_name.text().strip(),
            'can_id': can_id_str,
            'visual_type': self.cb_visual.currentText(),
            'led_size': self.sp_led_size.value(),
            'snap_size': self.chk_snap_size.isChecked(),
            'pattern_format': self._fmt,
            'states': [r.get_state() for r in valid],
            'default_label': self.txt_default_label.text().strip(),
            'default_aux_text': self.txt_default_aux.text().strip(),
            'default_color': self.btn_default_color._color,
        }


# ---------------------------------------------------------------------------
# IncrementalControllerDialog
# ---------------------------------------------------------------------------

class _ChannelRow:
    def __init__(self, parent_layout, name: str, byte_idx: int, min_val: int, max_val: int, step_val: int, def_val: int, color_hex: str, on_delete=None):
        self.parent_layout = parent_layout
        self.on_delete = on_delete
        self.widget = QWidget()
        layout = QHBoxLayout(self.widget)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(6)

        self.txt_name = QLineEdit(name)
        self.txt_name.setPlaceholderText("Nome do Canal")
        self.txt_name.setMinimumWidth(120)

        self.sp_byte = QSpinBox()
        self.sp_byte.setRange(0, 7)
        self.sp_byte.setValue(byte_idx)
        self.sp_byte.setFixedWidth(50)

        self.sp_min = QSpinBox()
        self.sp_min.setRange(0, 255)
        self.sp_min.setValue(min_val)
        self.sp_min.setFixedWidth(60)

        self.sp_max = QSpinBox()
        self.sp_max.setRange(0, 255)
        self.sp_max.setValue(max_val)
        self.sp_max.setFixedWidth(60)

        self.sp_step = QSpinBox()
        self.sp_step.setRange(1, 255)
        self.sp_step.setValue(step_val)
        self.sp_step.setFixedWidth(55)

        self.sp_def = QSpinBox()
        self.sp_def.setRange(0, 255)
        self.sp_def.setValue(def_val)
        self.sp_def.setFixedWidth(55)

        self.btn_color = _color_preview_btn(color_hex, color_hex)
        self.btn_color.setFixedWidth(75)
        self.btn_color.clicked.connect(self._pick_color)

        self.btn_del = QPushButton("✕")
        self.btn_del.setFixedSize(26, 26)
        self.btn_del.setStyleSheet(
            "QPushButton { background-color: #3f1d24; color: #ef4444; border: 1px solid #7f1d1d; border-radius: 3px; font-weight: bold; }"
            "QPushButton:hover { background-color: #7f1d1d; color: white; }"
        )
        self.btn_del.clicked.connect(self._delete_self)

        layout.addWidget(self.txt_name, 2)
        layout.addWidget(self.sp_byte, 1)
        layout.addWidget(self.sp_min, 1)
        layout.addWidget(self.sp_max, 1)
        layout.addWidget(self.sp_step, 1)
        layout.addWidget(self.sp_def, 1)
        layout.addWidget(self.btn_color, 1)
        layout.addWidget(self.btn_del)

        parent_layout.addWidget(self.widget)
        self._alive = True

    def _pick_color(self):
        _open_color_picker(self.btn_color, self.widget)
        self.btn_color.setText(self.btn_color._color)

    def _delete_self(self):
        self._alive = False
        self.widget.deleteLater()
        if self.on_delete:
            self.on_delete(self)

    def is_alive_and_valid(self) -> bool:
        return self._alive and bool(self.txt_name.text().strip())

    def get_channel_config(self) -> dict:
        return {
            "name": self.txt_name.text().strip(),
            "byte": self.sp_byte.value(),
            "min": self.sp_min.value(),
            "max": self.sp_max.value(),
            "step": self.sp_step.value(),
            "default": self.sp_def.value(),
            "color": self.btn_color._color
        }


class IncrementalControllerDialog(QDialog):
    """Diálogo de configuração para o Controlador Incremental (Multi-Canais / Variáveis)."""

    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Controlador Incremental")
        self.resize(680, 520)

        self._channel_rows: list[_ChannelRow] = []

        outer = QVBoxLayout(self)
        outer.setSpacing(10)

        # Dados Básicos
        form = QFormLayout()
        self.txt_name = QLineEdit(config.get("name", "Controlador Incremental") if config else "Controlador Incremental")
        self.txt_can_id = QLineEdit(config.get("can_id", "480") if config else "480")
        
        self.txt_base_payload = QLineEdit(config.get("base_payload", "00 00 00 00 00 00 00 00") if config else "00 00 00 00 00 00 00 00")
        self.txt_base_payload.setPlaceholderText("8 bytes em HEX (ex: 00 00 00 00 00 00 00 00)")

        # Periodicidade e Intertravamento
        timing_layout = QHBoxLayout()
        self.chk_periodic = QCheckBox("Transmissão Cíclica (Periódica)")
        self.chk_periodic.setChecked(config.get("periodic", True) if config else True)
        
        self.sp_hz = QSpinBox()
        self.sp_hz.setRange(1, 500)
        self.sp_hz.setValue(config.get("hz", 20) if config else 20)
        self.sp_hz.setSuffix(" Hz")
        
        timing_layout.addWidget(self.chk_periodic)
        timing_layout.addWidget(QLabel("Frequência:"))
        timing_layout.addWidget(self.sp_hz)
        timing_layout.addStretch()

        self.chk_mutual_exclusion = QCheckBox("Exclusão Mútua / Intertravamento (Zerar os demais canais ao alterar um canal)")
        self.chk_mutual_exclusion.setToolTip("Garante que somente um canal tenha valor ativo (> mín) por vez, zerando os outros.")
        self.chk_mutual_exclusion.setChecked(config.get("mutual_exclusion", True) if config else True)

        form.addRow("Nome do Widget:", self.txt_name)
        form.addRow("ID CAN (HEX):", self.txt_can_id)
        form.addRow("Payload Base:", self.txt_base_payload)
        form.addRow("Transmissão:", timing_layout)
        form.addRow("Intertravamento:", self.chk_mutual_exclusion)

        outer.addLayout(form)

        # Divisor
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.HLine)
        sep1.setStyleSheet("color: #323238;")
        outer.addWidget(sep1)

        # Cabeçalho dos Canais
        t = theme_manager.tokens
        lbl_channels = QLabel("Canais de Controle / Bytes:")
        lbl_channels.setStyleSheet(f"font-weight: bold; color: {t['text_strong']}; font-size: 13px;")
        outer.addWidget(lbl_channels)

        col_hdr = QHBoxLayout()
        col_hdr.setSpacing(6)
        headers = [
            ("Nome do Canal", 2),
            ("Byte (0-7)", 1),
            ("Mín", 1),
            ("Máx", 1),
            ("Passo", 1),
            ("Inicial", 1),
            ("Cor", 1),
            ("", 26)
        ]
        for txt, stretch in headers:
            lbl = QLabel(txt)
            lbl.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: bold;")
            if txt == "":
                lbl.setFixedWidth(26)
                col_hdr.addWidget(lbl)
            else:
                col_hdr.addWidget(lbl, stretch)
        outer.addLayout(col_hdr)

        # Área de Canais
        self.channels_area = QVBoxLayout()
        self.channels_area.setSpacing(4)
        channels_container = QWidget()
        channels_container.setLayout(self.channels_area)
        outer.addWidget(channels_container, 1)

        # Inicialização dos canais
        if config and config.get("channels"):
            for ch in config["channels"]:
                self._add_channel_row(
                    ch.get("name", "Canal"),
                    ch.get("byte", 0),
                    ch.get("min", 0),
                    ch.get("max", 255),
                    ch.get("step", 10),
                    ch.get("default", 0),
                    ch.get("color", "#3b82f6")
                )
        else:
            # Padrão: 2 canais (ex: Canal A no Byte 0 e Canal B no Byte 1)
            self._add_channel_row("Canal A", 0, 0, 255, 10, 0, "#3b82f6")
            self._add_channel_row("Canal B", 1, 0, 255, 10, 0, "#ef4444")

        btn_add = QPushButton("+ Adicionar Canal")
        btn_add.setStyleSheet(
            "QPushButton { background-color: #1e3a5f; color: white; padding: 5px 14px; border-radius: 4px; }"
            "QPushButton:hover { background-color: #1d4ed8; }"
        )
        btn_add.clicked.connect(self._add_new_channel_auto)
        outer.addWidget(btn_add)

        # Divisor
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("color: #323238;")
        outer.addWidget(sep2)

        # Botões Rodapé
        btn_row = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.clicked.connect(self._validate_and_accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        outer.addLayout(btn_row)

    def _add_channel_row(self, name: str, byte_idx: int, min_val: int, max_val: int, step_val: int, def_val: int, color_hex: str):
        row = _ChannelRow(
            self.channels_area, name, byte_idx, min_val, max_val, step_val, def_val, color_hex,
            on_delete=lambda r: self._channel_rows.remove(r) if r in self._channel_rows else None
        )
        self._channel_rows.append(row)

    def _add_new_channel_auto(self):
        existing_bytes = [r.sp_byte.value() for r in self._channel_rows if r._alive]
        next_byte = 0
        for b in range(8):
            if b not in existing_bytes:
                next_byte = b
                break
        colors = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4", "#84cc16"]
        next_color = colors[len(self._channel_rows) % len(colors)]
        self._add_channel_row(f"Canal {chr(65 + len(self._channel_rows))}", next_byte, 0, 255, 10, 0, next_color)

    def _validate_and_accept(self):
        try:
            int(self.txt_can_id.text().strip(), 16)
        except ValueError:
            QMessageBox.warning(self, "Erro", "ID CAN deve ser hexadecimal válido (ex: 480 ou 0C0).")
            return

        valid = [r for r in self._channel_rows if r.is_alive_and_valid()]
        if not valid:
            QMessageBox.warning(self, "Erro", "Adicione pelo menos um canal com nome preenchido.")
            return

        for r in valid:
            if r.sp_min.value() >= r.sp_max.value():
                QMessageBox.warning(self, "Erro", f"No canal '{r.txt_name.text()}', o valor mínimo deve ser menor que o máximo.")
                return

        self.accept()

    def get_config(self) -> dict:
        can_id_text = self.txt_can_id.text().strip()
        try:
            can_id_str = f"{int(can_id_text, 16):03X}"
        except ValueError:
            can_id_str = can_id_text.upper().replace("0X", "")

        valid = [r for r in self._channel_rows if r.is_alive_and_valid()]
        return {
            "type": "incremental_controller",
            "name": self.txt_name.text().strip(),
            "can_id": can_id_str,
            "base_payload": self.txt_base_payload.text().strip(),
            "periodic": self.chk_periodic.isChecked(),
            "hz": self.sp_hz.value(),
            "mutual_exclusion": self.chk_mutual_exclusion.isChecked(),
            "channels": [r.get_channel_config() for r in valid]
        }


# ---------------------------------------------------------------------------
# TerminalDialog
# ---------------------------------------------------------------------------

class TerminalDialog(QDialog):
    """Diálogo de configuração para o Terminal CAN (somente leitura com filtros)."""

    def __init__(self, parent=None, config=None, grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.grid_size = _get_grid_size(parent, grid_size)
        self.setWindowTitle("Configurar Terminal CAN")
        self.resize(440, 280)

        outer = QVBoxLayout(self)
        form = QFormLayout()

        self.txt_name = QLineEdit(config.get("name", "Terminal CAN") if config else "Terminal CAN")
        self.txt_filter = QLineEdit(config.get("filter_ids", "") if config else "")
        self.txt_filter.setPlaceholderText("Ex: 405, 180 (ou deixe vazio para exibir todos)")

        self.sp_max_lines = QSpinBox()
        self.sp_max_lines.setRange(50, 5000)
        self.sp_max_lines.setValue(config.get("max_lines", 200) if config else 200)

        self.sp_width = QSpinBox()
        self.sp_width.setRange(160, 3000)
        self.sp_width.setValue(int(config.get("width", 400)) if config and config.get("width") else 400)
        self.sp_width.setSuffix(" px")

        self.sp_height = QSpinBox()
        self.sp_height.setRange(100, 2000)
        self.sp_height.setValue(int(config.get("height", 250)) if config and config.get("height") else 250)
        self.sp_height.setSuffix(" px")

        self.chk_snap_size = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap_size.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap_size.toggled.connect(self._on_snap_toggled)

        self.chk_timestamp = QCheckBox("Exibir Timestamp (Hora:Min:Seg.ms)")
        self.chk_timestamp.setChecked(config.get("show_timestamp", True) if config else True)

        self.chk_ascii = QCheckBox("Exibir Decodificação ASCII do Payload")
        self.chk_ascii.setChecked(config.get("show_ascii", True) if config else True)

        self.chk_freq = QCheckBox("Exibir Frequência (Hz) Calculada")
        self.chk_freq.setChecked(config.get("show_freq", True) if config else True)

        form.addRow("Nome do Widget:", self.txt_name)
        form.addRow("Filtro de IDs CAN:", self.txt_filter)
        form.addRow("Limite de Linhas (Buffer):", self.sp_max_lines)
        form.addRow("Largura:", self.sp_width)
        form.addRow("Altura:", self.sp_height)
        form.addRow("Snap de Tamanho:", self.chk_snap_size)
        form.addRow("Opções Visuais:", self.chk_timestamp)
        form.addRow("", self.chk_ascii)
        form.addRow("", self.chk_freq)

        outer.addLayout(form)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #323238;")
        outer.addWidget(sep)

        btn_row = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        outer.addLayout(btn_row)

        if self.chk_snap_size.isChecked():
            self._on_snap_toggled(True)

    def _on_snap_toggled(self, checked: bool):
        if checked:
            w = round(self.sp_width.value() / self.grid_size) * self.grid_size
            h = round(self.sp_height.value() / self.grid_size) * self.grid_size
            self.sp_width.setValue(max(self.grid_size, w))
            self.sp_height.setValue(max(self.grid_size, h))
            self.sp_width.setSingleStep(self.grid_size)
            self.sp_height.setSingleStep(self.grid_size)
        else:
            self.sp_width.setSingleStep(20)
            self.sp_height.setSingleStep(20)

    def get_config(self) -> dict:
        return {
            "type": "terminal",
            "name": self.txt_name.text().strip(),
            "filter_ids": self.txt_filter.text().strip(),
            "max_lines": self.sp_max_lines.value(),
            "width": self.sp_width.value(),
            "height": self.sp_height.value(),
            "snap_size": self.chk_snap_size.isChecked(),
            "show_timestamp": self.chk_timestamp.isChecked(),
            "show_ascii": self.chk_ascii.isChecked(),
            "show_freq": self.chk_freq.isChecked()
        }


# ---------------------------------------------------------------------------
# ShapeDialog
# ---------------------------------------------------------------------------

class ShapePreviewWidget(QWidget):
    """Widget de pré-visualização ao vivo da forma geométrica no diálogo de configuração."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(120)
        self.shape_type = "rectangle"
        self.stroke_color = "#3b82f6"
        self.stroke_width = 2
        self.stroke_style = "solid"
        self.fill_color = "transparent"
        self.corner_radius = 0
        self.orientation = "horizontal"
        t = theme_manager.tokens
        self.setStyleSheet(f"background-color: {t['canvas_bg']}; border: 1px solid {t['border']}; border-radius: 6px;")

    def update_params(self, shape_type, stroke_color, stroke_width, stroke_style, fill_color, corner_radius, orientation):
        self.shape_type = shape_type
        self.stroke_color = stroke_color
        self.stroke_width = stroke_width
        self.stroke_style = stroke_style
        self.fill_color = fill_color
        self.corner_radius = corner_radius
        self.orientation = orientation
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Fundo do preview idêntico ao canvas do CANweaver
        painter.fillRect(self.rect(), QColor(theme_manager.color("canvas_bg")))

        pen_color = QColor(self.stroke_color) if self.stroke_color else QColor("#3b82f6")
        pen = QPen(pen_color, max(1, min(12, self.stroke_width)))
        if self.stroke_style == "dash":
            pen.setStyle(Qt.PenStyle.DashLine)
        elif self.stroke_style == "dot":
            pen.setStyle(Qt.PenStyle.DotLine)
        else:
            pen.setStyle(Qt.PenStyle.SolidLine)
        painter.setPen(pen)

        if self.fill_color and self.fill_color.lower() not in ("transparent", "none", ""):
            painter.setBrush(QBrush(QColor(self.fill_color)))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)

        w = self.width()
        h = self.height()
        margin = max(16, int(self.stroke_width / 2.0) + 10)
        rect = QRect(margin, margin, max(10, w - 2 * margin), max(10, h - 2 * margin))

        if self.shape_type == "line":
            if self.orientation == "horizontal":
                y = h / 2.0
                painter.drawLine(margin, int(y), w - margin, int(y))
            elif self.orientation == "vertical":
                x = w / 2.0
                painter.drawLine(int(x), margin, int(x), h - margin)
            elif self.orientation == "diagonal_up":
                painter.drawLine(margin, h - margin, w - margin, margin)
            else:
                painter.drawLine(margin, margin, w - margin, h - margin)

        elif self.shape_type == "circle":
            painter.drawEllipse(rect)

        else:  # rectangle ou rounded_rectangle
            rad = self.corner_radius if self.shape_type == "rounded_rectangle" else (self.corner_radius or 0)
            if self.shape_type == "rounded_rectangle" and rad <= 0:
                rad = 16
            if rad > 0:
                scaled_rad = min(rad, int(min(rect.width(), rect.height()) / 2.0))
                painter.drawRoundedRect(rect, scaled_rad, scaled_rad)
            else:
                painter.drawRect(rect)


class ShapeDialog(QDialog):
    """Diálogo para criação e edição de formas geométricas livres (Linha, Retângulo, Quadrado Arredondado, Círculo)."""

    def __init__(self, parent=None, config=None, default_shape="rectangle", grid_size=None, *args, **kwargs):
        super().__init__(parent)
        self.setWindowTitle("Configurar Forma Livre")
        self.resize(460, 560)

        self.grid_size = _get_grid_size(parent, grid_size)

        outer = QVBoxLayout(self)
        self.form = QFormLayout()

        # Tipo da Forma
        self.cb_shape_type = QComboBox()
        self.cb_shape_type.addItem("Retângulo / Quadrado", "rectangle")
        self.cb_shape_type.addItem("Quadrado / Retângulo Arredondado", "rounded_rectangle")
        self.cb_shape_type.addItem("Círculo / Elipse", "circle")
        self.cb_shape_type.addItem("Linha", "line")

        init_shape = config.get("shape_type", default_shape) if config else default_shape
        if init_shape == "rectangle" and config and int(config.get("corner_radius", 0)) > 0:
            init_shape = "rounded_rectangle"

        idx = self.cb_shape_type.findData(init_shape)
        if idx >= 0:
            self.cb_shape_type.setCurrentIndex(idx)

        # Orientação da Linha
        self.cb_orientation = QComboBox()
        self.cb_orientation.addItem("Horizontal", "horizontal")
        self.cb_orientation.addItem("Vertical", "vertical")
        self.cb_orientation.addItem("Diagonal (Descendente)", "diagonal_down")
        self.cb_orientation.addItem("Diagonal (Ascendente)", "diagonal_up")
        if config and config.get("orientation"):
            idx_o = self.cb_orientation.findData(config["orientation"])
            if idx_o >= 0:
                self.cb_orientation.setCurrentIndex(idx_o)

        # Dimensões
        init_w = int(config.get("width", 200 if init_shape == "line" else 160)) if config else (200 if init_shape == "line" else 160)
        init_h = int(config.get("height", 20 if init_shape == "line" else 160)) if config else (20 if init_shape == "line" else 160)

        self.sp_width = QSpinBox()
        self.sp_width.setRange(4, 3000)
        self.sp_width.setValue(init_w)
        self.sp_width.setSuffix(" px")

        self.sp_height = QSpinBox()
        self.sp_height.setRange(4, 3000)
        self.sp_height.setValue(init_h)
        self.sp_height.setSuffix(" px")

        # Snap
        self.chk_snap = QCheckBox(f"Ajustar tamanho ao snap da grade ({self.grid_size} px)")
        self.chk_snap.setChecked(bool(config.get("snap_size", False)) if config else False)
        self.chk_snap.toggled.connect(self._on_snap_toggled)

        # Cor do traço e espessura da borda
        init_stroke = config.get("stroke_color", "#3b82f6") if config else "#3b82f6"
        self.btn_stroke_color = _color_preview_btn(init_stroke, init_stroke)
        self.btn_stroke_color.clicked.connect(self._pick_stroke_color)

        self.sp_stroke_width = QSpinBox()
        self.sp_stroke_width.setRange(1, 40)
        self.sp_stroke_width.setValue(int(config.get("stroke_width", 2)) if config else 2)
        self.sp_stroke_width.setSuffix(" px")

        self.cb_stroke_style = QComboBox()
        self.cb_stroke_style.addItem("Sólido", "solid")
        self.cb_stroke_style.addItem("Tracejado", "dash")
        self.cb_stroke_style.addItem("Pontilhado", "dot")
        if config and config.get("stroke_style"):
            idx_s = self.cb_stroke_style.findData(config["stroke_style"])
            if idx_s >= 0:
                self.cb_stroke_style.setCurrentIndex(idx_s)

        # Preenchimento do Centro (Cor de dentro da forma)
        self.cb_fill_type = QComboBox()
        self.cb_fill_type.addItem("Padrão: Sem Cor (Apenas Borda Vazada)", "transparent")
        self.cb_fill_type.addItem("Cor Sólida (Preencher Centro da Forma)", "solid")

        init_fill = config.get("fill_color", "transparent") if config else "transparent"
        self._current_fill_color = init_fill if (init_fill and init_fill != "transparent") else "#1e293b"
        if init_fill and init_fill != "transparent":
            self.cb_fill_type.setCurrentIndex(1)
        else:
            self.cb_fill_type.setCurrentIndex(0)

        self.fill_container = QWidget()
        fill_box = QHBoxLayout(self.fill_container)
        fill_box.setContentsMargins(0, 0, 0, 0)
        fill_box.setSpacing(6)

        self.btn_fill_color = _color_preview_btn(self._current_fill_color, self._current_fill_color)
        self.btn_fill_color.clicked.connect(self._pick_fill_color)
        fill_box.addWidget(self.btn_fill_color, 1)

        self.btn_clear_fill = QPushButton("❌ Sem Cor")
        self.btn_clear_fill.setToolTip("Deixar o centro sem cor (apenas borda vazada)")
        self.btn_clear_fill.setStyleSheet("background-color: #27272a; color: #ef4444; border: 1px solid #444; border-radius: 4px; padding: 4px 8px; font-size: 11px;")
        self.btn_clear_fill.clicked.connect(self._clear_fill_color)
        fill_box.addWidget(self.btn_clear_fill)

        # Arredondamento (Raio dos cantos)
        init_radius = int(config.get("corner_radius", 16 if init_shape == "rounded_rectangle" else 0)) if config else (16 if init_shape == "rounded_rectangle" else 0)
        self.sp_radius = QSpinBox()
        self.sp_radius.setRange(0, 100)
        self.sp_radius.setValue(init_radius)
        self.sp_radius.setSuffix(" px")

        self.form.addRow("Tipo de Forma:", self.cb_shape_type)
        self.form.addRow("Orientação da Linha:", self.cb_orientation)
        self.form.addRow("Largura:", self.sp_width)
        self.form.addRow("Altura:", self.sp_height)
        self.form.addRow("Snap de Tamanho:", self.chk_snap)
        self.form.addRow("Cor da Borda:", self.btn_stroke_color)
        self.form.addRow("Espessura da Borda:", self.sp_stroke_width)
        self.form.addRow("Estilo do Traço:", self.cb_stroke_style)
        self.form.addRow("Preenchimento:", self.cb_fill_type)
        self.form.addRow("Cor do Centro:", self.fill_container)
        self.form.addRow("Raio dos Cantos:", self.sp_radius)

        outer.addLayout(self.form)

        # Caixa de Pré-visualização ao vivo
        preview_group = QGroupBox("Pré-visualização da Forma")
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setContentsMargins(6, 6, 6, 6)
        self.preview_widget = ShapePreviewWidget(self)
        preview_layout.addWidget(self.preview_widget)
        outer.addWidget(preview_group)

        # Botões
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #323238;")
        outer.addWidget(sep)

        btn_row = QHBoxLayout()
        btn_ok = QPushButton("Salvar")
        btn_ok.setStyleSheet("background-color: #3b82f6; color: white; padding: 6px 16px; border-radius: 4px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.setStyleSheet("background-color: #27272a; color: white; padding: 6px 14px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        outer.addLayout(btn_row)

        self.cb_shape_type.currentIndexChanged.connect(self._on_shape_type_changed)
        self.cb_fill_type.currentIndexChanged.connect(self._update_visibility)
        self.sp_stroke_width.valueChanged.connect(self._update_preview)
        self.cb_stroke_style.currentIndexChanged.connect(self._update_preview)
        self.sp_radius.valueChanged.connect(self._update_preview)
        self.cb_orientation.currentIndexChanged.connect(self._update_preview)

        self._update_visibility()

        if self.chk_snap.isChecked():
            self._on_snap_toggled(True)

    def _on_shape_type_changed(self):
        shape = self.cb_shape_type.currentData()
        if shape == "rounded_rectangle" and self.sp_radius.value() <= 0:
            self.sp_radius.setValue(16)
        self._update_visibility()

    def _pick_stroke_color(self):
        _open_color_picker(self.btn_stroke_color, self)
        self.btn_stroke_color.setText(self.btn_stroke_color._color)
        self._update_preview()

    def _pick_fill_color(self):
        _open_color_picker(self.btn_fill_color, self)
        self.btn_fill_color.setText(self.btn_fill_color._color)
        self._current_fill_color = self.btn_fill_color._color
        self.cb_fill_type.setCurrentIndex(1)  # muda para sólido
        self._update_visibility()

    def _clear_fill_color(self):
        self.cb_fill_type.setCurrentIndex(0)  # transparente
        self._update_visibility()

    def _on_snap_toggled(self, checked: bool):
        if checked:
            w = round(self.sp_width.value() / self.grid_size) * self.grid_size
            h = round(self.sp_height.value() / self.grid_size) * self.grid_size
            self.sp_width.setValue(max(self.grid_size, w))
            self.sp_height.setValue(max(self.grid_size, h))
            self.sp_width.setSingleStep(self.grid_size)
            self.sp_height.setSingleStep(self.grid_size)
        else:
            self.sp_width.setSingleStep(10)
            self.sp_height.setSingleStep(10)

    def _update_visibility(self):
        shape = self.cb_shape_type.currentData()
        is_line = (shape == "line")
        is_rect = (shape in ("rectangle", "rounded_rectangle"))
        is_solid = (self.cb_fill_type.currentData() == "solid")

        def _set_row_visible(widget, visible):
            lbl = self.form.labelForField(widget)
            widget.setVisible(visible)
            if lbl:
                lbl.setVisible(visible)

        _set_row_visible(self.cb_orientation, is_line)
        _set_row_visible(self.cb_fill_type, not is_line)
        _set_row_visible(self.fill_container, not is_line)
        _set_row_visible(self.sp_radius, is_rect)

        if is_solid:
            _apply_color_style(self.btn_fill_color, self._current_fill_color)
            self.btn_clear_fill.setVisible(True)
        else:
            self.btn_fill_color.setText("Sem Cor (Transparente)")
            self.btn_fill_color.setStyleSheet(
                "QPushButton { background-color: #27272a; color: #a1a1aa; border: 1px dashed #52525b; border-radius: 4px; padding: 0 8px; }"
            )
            self.btn_clear_fill.setVisible(False)

        self._update_preview()

    def _update_preview(self):
        shape = self.cb_shape_type.currentData()
        is_solid = (self.cb_fill_type.currentData() == "solid")
        fill_col = self.btn_fill_color._color if (shape != "line" and is_solid) else "transparent"
        rad = self.sp_radius.value() if shape in ("rectangle", "rounded_rectangle") else 0
        if shape == "rounded_rectangle" and rad <= 0:
            rad = 16
        self.preview_widget.update_params(
            shape_type=shape,
            stroke_color=self.btn_stroke_color._color,
            stroke_width=self.sp_stroke_width.value(),
            stroke_style=self.cb_stroke_style.currentData(),
            fill_color=fill_col,
            corner_radius=rad,
            orientation=self.cb_orientation.currentData()
        )

    def get_config(self) -> dict:
        shape_type = self.cb_shape_type.currentData()
        is_solid = (self.cb_fill_type.currentData() == "solid")
        fill_color = self.btn_fill_color._color if (shape_type != "line" and is_solid) else "transparent"
        corner_radius = self.sp_radius.value() if shape_type in ("rectangle", "rounded_rectangle") else 0
        if shape_type == "rounded_rectangle" and corner_radius <= 0:
            corner_radius = 16
        return {
            "type": "shape",
            "shape_type": shape_type,
            "orientation": self.cb_orientation.currentData(),
            "width": self.sp_width.value(),
            "height": self.sp_height.value(),
            "snap_size": self.chk_snap.isChecked(),
            "stroke_color": self.btn_stroke_color._color,
            "stroke_width": self.sp_stroke_width.value(),
            "stroke_style": self.cb_stroke_style.currentData(),
            "fill_color": fill_color,
            "corner_radius": corner_radius
        }


class CustomPythonDialog(QDialog):
    """Diálogo de configuração e hot-reload para widgets desenvolvidos em Python."""
    def __init__(self, parent=None, config=None, grid_size: int = 20, custom_widget=None):
        super().__init__(parent)
        self.config = config or {}
        self.grid_size = grid_size
        self.custom_widget = custom_widget

        from src.custom_widget_api import resolve_custom_widget_path
        self._script_path = resolve_custom_widget_path(self.config.get("script_path", ""))
        self.reload_requested = False
        self._custom_config_widget = None

        widget_name = getattr(self.custom_widget, "WIDGET_NAME", "Widget Python")
        self.setWindowTitle(f"Configuração do Widget: {widget_name}")
        self.setMinimumWidth(480)
        self.resize(500, 620)
        t = theme_manager.tokens
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {t['bg_app']};
                color: {t['text_primary']};
                font-family: 'Segoe UI', sans-serif;
            }}
            QGroupBox {{
                border: 1px solid {t['border_strong']};
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 14px;
                font-weight: bold;
                color: {t['accent_text']};
                font-size: 11px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }}
            QCheckBox {{
                color: {t['text_primary']};
                font-size: 11px;
                spacing: 6px;
            }}
            QLabel {{
                color: {t['text_primary']};
                font-size: 11px;
            }}
            QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
                background-color: {t['bg_input']};
                color: {t['text_primary']};
                border: 1px solid {t['border_strong']};
                border-radius: 4px;
                padding: 4px 6px;
                font-size: 11px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {t['bg_surface']};
                color: {t['text_primary']};
                selection-background-color: {t['accent']};
                selection-color: #ffffff;
            }}
        """)
        self._build_ui()

    def _build_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(12, 12, 12, 12)
        outer_layout.setSpacing(10)

        # Scroll area para conteúdo do diálogo
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background-color: transparent; border: none; }")

        scroll_content = QWidget()
        scroll_content.setStyleSheet("background-color: transparent;")
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(12)

        # Cabeçalho
        widget_title = getattr(self.custom_widget, "WIDGET_NAME", "Widget Customizado em Python")
        lbl_header = QLabel(f"🐍 {widget_title}", scroll_content)
        lbl_header.setStyleSheet("font-size: 14px; font-weight: bold; color: #38bdf8;")
        layout.addWidget(lbl_header)

        # 1. Configurações Específicas do Widget Customizado (incorporadas diretamente no modal!)
        if self.custom_widget is not None and hasattr(self.custom_widget, "create_config_widget"):
            try:
                self._custom_config_widget = self.custom_widget.create_config_widget(scroll_content)
            except Exception as e:
                print(f"Erro ao instanciar create_config_widget: {e}")

            if self._custom_config_widget is not None:
                title = getattr(self.custom_widget, "CONFIG_TITLE", "⚙️ Configurações Específicas do Widget")
                grp_custom = QGroupBox(title, scroll_content)
                l_custom = QVBoxLayout(grp_custom)
                l_custom.setContentsMargins(10, 10, 10, 10)
                l_custom.setSpacing(8)
                l_custom.addWidget(self._custom_config_widget)

                if hasattr(self.custom_widget, "reset_default_config"):
                    btn_reset = QPushButton("↺ Restaurar Padrões do Widget", grp_custom)
                    btn_reset.setStyleSheet("""
                        QPushButton {
                            background-color: #27272a;
                            color: #a1a1aa;
                            padding: 5px 10px;
                            border-radius: 4px;
                            font-size: 11px;
                            border: 1px solid #3f3f46;
                        }
                        QPushButton:hover {
                            background-color: #3f3f46;
                            color: #ffffff;
                        }
                    """)
                    btn_reset.clicked.connect(self.custom_widget.reset_default_config)
                    l_custom.addWidget(btn_reset, 0, Qt.AlignmentFlag.AlignRight)

                layout.addWidget(grp_custom)
        elif self.custom_widget is not None and hasattr(self.custom_widget, "open_config_dialog"):
            custom_cfg_layout = QHBoxLayout()
            btn_custom_cfg = QPushButton("⚙️ Configurações Específicas do Widget...", scroll_content)
            btn_custom_cfg.setStyleSheet("""
                QPushButton {
                    background-color: #0284c7;
                    color: white;
                    padding: 7px 12px;
                    border-radius: 4px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover { background-color: #0369a1; }
            """)
            btn_custom_cfg.clicked.connect(lambda: self.custom_widget.open_config_dialog(self))
            custom_cfg_layout.addWidget(btn_custom_cfg)
            layout.addLayout(custom_cfg_layout)

        # 2. Arquivo de Script e Ações de Código
        grp_script = QGroupBox("Arquivo do Script & Hot-Reload", scroll_content)
        l_script = QVBoxLayout(grp_script)
        l_script.setContentsMargins(10, 8, 10, 8)
        l_script.setSpacing(8)

        t = theme_manager.tokens
        path_layout = QHBoxLayout()
        self.txt_path = QLineEdit(self._script_path)
        self.txt_path.setReadOnly(True)
        self.txt_path.setStyleSheet(
            f"background-color: {t['bg_elevated']}; color: {t['text_secondary']}; border: 1px solid {t['border_strong']}; border-radius: 4px; padding: 4px;"
        )
        path_layout.addWidget(self.txt_path)

        btn_browse = QPushButton("Procurar...")
        btn_browse.setStyleSheet(f"background-color: {t['accent']}; color: white; padding: 5px 10px; border-radius: 4px; font-weight: bold;")
        btn_browse.clicked.connect(self._browse_script)
        path_layout.addWidget(btn_browse)
        l_script.addLayout(path_layout)

        action_layout = QHBoxLayout()
        btn_reload = QPushButton("🔄 Recarregar Código (Hot-reload)")
        btn_reload.setStyleSheet(f"background-color: {t['success']}; color: white; padding: 6px 12px; border-radius: 4px; font-weight: bold;")
        btn_reload.clicked.connect(self._on_reload)
        action_layout.addWidget(btn_reload)

        btn_open_file = QPushButton("📝 Abrir no Editor")
        btn_open_file.setStyleSheet(
            f"background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; padding: 6px 12px; border-radius: 4px; border: 1px solid {t['border_strong']};"
        )
        btn_open_file.clicked.connect(self._open_in_editor)
        action_layout.addWidget(btn_open_file)
        l_script.addLayout(action_layout)

        layout.addWidget(grp_script)

        # 3. Dimensões
        grp_dim = QGroupBox("Dimensões do Widget", scroll_content)
        form_dim = QFormLayout(grp_dim)
        form_dim.setContentsMargins(10, 8, 10, 8)
        form_dim.setSpacing(8)

        self.sp_width = QSpinBox(grp_dim)
        self.sp_width.setRange(50, 2000)
        self.sp_width.setValue(int(self.config.get("width", 280)))
        self.sp_width.setSingleStep(self.grid_size)
        form_dim.addRow("Largura (px):", self.sp_width)

        self.sp_height = QSpinBox(grp_dim)
        self.sp_height.setRange(50, 2000)
        self.sp_height.setValue(int(self.config.get("height", 200)))
        self.sp_height.setSingleStep(self.grid_size)
        form_dim.addRow("Altura (px):", self.sp_height)

        self.chk_snap = QCheckBox("Ajustar tamanho aos passos da grade", grp_dim)
        self.chk_snap.setChecked(self.config.get("snap_size", True))
        form_dim.addRow("", self.chk_snap)

        layout.addWidget(grp_dim)

        scroll.setWidget(scroll_content)
        outer_layout.addWidget(scroll, 1)

        # 4. Botões Inferiores Fixos (Cancelar / Aplicar)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(8)

        btn_cancel = QPushButton("Cancelar", self)
        btn_cancel.setStyleSheet(
            f"background-color: {t['bg_btn_neutral']}; color: {t['text_primary']}; border: 1px solid {t['border_strong']}; padding: 8px 16px; border-radius: 4px;"
        )
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_cancel)

        btn_box.addStretch()

        btn_ok = QPushButton("Aplicar", self)
        btn_ok.setStyleSheet("background-color: #3b82f6; color: white; padding: 8px 20px; border-radius: 4px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_box.addWidget(btn_ok)

        outer_layout.addLayout(btn_box)

    def _browse_script(self):
        from PyQt6.QtWidgets import QFileDialog
        from src.custom_widget_api import get_custom_widgets_directory
        start_dir = get_custom_widgets_directory()
        fn, _ = QFileDialog.getOpenFileName(self, "Selecionar Widget Python", start_dir, "Arquivos Python (*.py)")
        if fn:
            self._script_path = fn
            self.txt_path.setText(fn)

    def _on_reload(self):
        self.reload_requested = True
        self.accept()

    def _open_in_editor(self):
        if self._script_path:
            from src.custom_widget_api import open_path_in_system
            open_path_in_system(self._script_path)

    def accept(self):
        if self.custom_widget is not None:
            if hasattr(self.custom_widget, "apply_config"):
                try:
                    self.custom_widget.apply_config()
                except Exception as e:
                    print(f"Erro ao aplicar configurações do widget: {e}")
            elif self._custom_config_widget is not None and hasattr(self._custom_config_widget, "apply_config"):
                try:
                    self._custom_config_widget.apply_config()
                except Exception as e:
                    print(f"Erro ao aplicar configurações do painel: {e}")
        super().accept()

    def get_config(self) -> dict:
        cfg = dict(self.config)
        cfg["type"] = "custom_python"
        cfg["script_path"] = self._script_path
        cfg["width"] = self.sp_width.value()
        cfg["height"] = self.sp_height.value()
        cfg["snap_size"] = self.chk_snap.isChecked()
        if self.custom_widget is not None and hasattr(self.custom_widget, "get_custom_config"):
            try:
                cfg["custom_config"] = self.custom_widget.get_custom_config()
            except Exception:
                pass
        return cfg

