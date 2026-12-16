"""
__gmlan_core.py — Núcleo de decodificação e banco de dados do protocolo GMLAN
(GMW3104 29-bit SWCAN/MSCAN, 11-bit HS-CAN Global A / PPEI e GMW3110 / UDS Diagnóstico).

Arquivo prefixado com '__' para ser ignorado na varredura automática de widgets,
servindo como biblioteca compartilhada para todos os widgets da pasta custom_widgets/GMLAN/.
"""
from __future__ import annotations

import time
from dataclasses import dataclass


# ==============================================================================
# 1. DECODIFICAÇÃO DE CABEÇALHO GMLAN 29-BIT (GMW3104)
# ==============================================================================

@dataclass
class GMLAN29Header:
    can_id: int
    priority: int        # Bits 28..26 (3 bits, 0 = maior prioridade, 7 = menor)
    arb_id: int          # Bits 25..13 (13 bits, Arbitration / Parameter ID)
    source_id: int       # Bits 12..0  (13 bits, Source ECU Node ID)
    ecu_name: str
    ecu_short: str
    msg_name: str
    category: str
    is_vnmf: bool = False


# Mapeamento de Source IDs (13-bit, normalmente 0x00..0xFF) no barramento GMLAN SWCAN / MSCAN
GMLAN_ECU_SOURCES: dict[int, tuple[str, str]] = {
    0x00: ("Broadcast / Rede", "NET"),
    0x10: ("Engine Control Module (Legacy)", "ECM"),
    0x11: ("Engine Control Module (ECM)", "ECM"),
    0x18: ("Transmission Control Module (TCM)", "TCM"),
    0x20: ("Chassis Control Module", "CHASSIS"),
    0x28: ("Electronic Brake Control Module (ABS/ESP)", "EBCM"),
    0x30: ("Power Steering Control Module (EPS)", "PSCM"),
    0x40: ("Body Control Module (BCM)", "BCM"),
    0x41: ("Driver Door Module (DDM)", "DDM"),
    0x42: ("Passenger Door Module (PDM)", "PDM"),
    0x43: ("Left Rear Door Module", "LRDM"),
    0x44: ("Right Rear Door Module", "RRDM"),
    0x48: ("Liftgate / Trunk Module", "LGM"),
    0x50: ("Sunroof / Convertible Module", "SRM"),
    0x58: ("HVAC / Climate Control Module", "HVAC"),
    0x60: ("Instrument Panel Cluster (IPC)", "IPC"),
    0x64: ("Driver Information Center (DIC)", "DIC"),
    0x68: ("Head-Up Display (HUD)", "HUD"),
    0x70: ("Memory Seat Module (MSM)", "MSM"),
    0x72: ("Steering Column Lock / CIM", "CIM"),
    0x80: ("Radio / Infotainment Head Unit (EHU)", "RADIO"),
    0x81: ("CD / Media / HMI Module", "HMI"),
    0x82: ("Rear Seat Entertainment", "RSE"),
    0x88: ("Satellite Receiver", "SAT"),
    0x90: ("Telematics / Navigation", "NAV"),
    0x97: ("Telematics / VCIM Module", "VCIM"),
    0x99: ("Audio Amplifier / Chime Module", "AMP"),
    0xA0: ("Remote Control Door Lock Receiver (RCDLR)", "RCDLR"),
    0xA4: ("Tire Pressure Monitor (TPM)", "TPM"),
    0xA8: ("Theft Deterrent / Immobilizer (TDM)", "TDM"),
    0xB0: ("Sensing & Diagnostic Module (Airbag/SDM)", "SDM"),
    0xB8: ("Occupant Presence System (PPS)", "PPS"),
    0xC0: ("Parking Assist Module (PAM)", "PAM"),
    0xC4: ("Side Blind Zone Alert (SBZA)", "SBZA"),
    0xC8: ("Forward Collision / Camera (FCM)", "FCM"),
    0xD0: ("Trailer Brake Control Module", "TBCM"),
    0xE0: ("Battery Energy Control Module (BECM)", "BECM"),
    0xF1: ("Diagnostic Scan Tool (Tester)", "TESTER"),
}


# Catálogo de Arbitration IDs (13-bit: bits 25..13) no GMLAN 29-bit SWCAN (Global A & Legacy)
GMLAN_29BIT_ARBIDS: dict[int, tuple[str, str]] = {
    0x000: ("High Voltage Wake-Up", "Network"),
    0x012: ("System Power Mode Backup", "Power"),
    0x038: ("Vehicle Theft / Security Challenge", "Security"),
    0x068: ("Steering Wheel Controls (SWC)", "Controls"),
    0x074: ("Keyless Entry / Remote Fob Event", "Body"),
    0x080: ("Airbag / SDM Crash Status", "Safety"),
    0x0F0: ("Diagnostic Functional Request", "Diag"),
    0x100: ("Blinker / Turn Signals (Global A LS)", "Lights"),
    0x10A: ("Exterior Lighting & Turn Signals", "Lights"),
    0x110: ("Wiper & Washer Status", "Body"),
    0x116: ("Headlamps & Dimmer Status", "Lights"),
    0x11A: ("Steering Wheel Angle (Global A LS)", "Chassis"),
    0x121: ("System Power Mode & Ignition State", "Power"),
    0x124: ("Door Ajar & Trunk Switches (Combined)", "Body"),
    0x130: ("Door Lock & Security Status", "Body"),
    0x138: ("Window & Mirror Control Status", "Body"),
    0x148: ("Seatbelt & Occupant Status", "Safety"),
    0x154: ("VIN Digits 10–17 Broadcast", "Vehicle ID"),
    0x157: ("VIN Digits 2–9 Broadcast", "Vehicle ID"),
    0x160: ("Odometer / Total Distance", "Cluster"),
    0x165: ("Engine Speed (RPM) Bridged", "Powertrain"),
    0x166: ("Vehicle Speed Bridged", "Powertrain"),
    0x16A: ("Fuel Level & Coolant Temp Bridged", "Powertrain"),
    0x170: ("Transmission Gear / Status Bridged", "Powertrain"),
    0x18B: ("HVAC Climate & Blower Status", "Climate"),
    0x18F: ("Outside Ambient Temperature", "Climate"),
    0x194: ("Battery Voltage & Charging Status", "Power"),
    0x1A0: ("Park Assist Distance Sensors", "Chassis"),
    0x1B0: ("Tire Pressure (TPMS) Broadcast", "Chassis"),
    0x1D0: ("Infotainment / Radio Display Status", "Media"),
    0x1E0: ("Audio Volume & Source Status", "Media"),
    0x200: ("Chime / Acoustic Warning Command", "Cluster"),
    0x208: ("Chime Command (Global A LS)", "Cluster"),
    0x21C: ("Steering Wheel Controls (Global A)", "Controls"),
    0x300: ("Driver Door Status (Global A LS)", "Body"),
    0x301: ("Passenger Door Status (Global A LS)", "Body"),
    0x302: ("Left Rear Door Status (Global A LS)", "Body"),
    0x303: ("Right Rear Door Status (Global A LS)", "Body"),
    0x304: ("Trunk / Liftgate Status (Global A LS)", "Body"),
    0x310: ("VNMF — Virtual Network Management", "Network"),
    0x311: ("VNMF — Virtual Network Management", "Network"),
    0x312: ("VNMF — Virtual Network Management", "Network"),
    0x313: ("VNMF — Virtual Network Management", "Network"),
    0x314: ("VNMF — Virtual Network Management", "Network"),
    0x315: ("VNMF — Virtual Network Management", "Network"),
}


# Catálogo de IDs 11-bit HS-CAN (500 kbps — GMLAN Global A / PPEI Powertrain & Chassis)
GMLAN_11BIT_HSCAN_IDS: dict[int, tuple[str, str, str]] = {
    0x0AA: ("PPEI_Accelerator_Pedal_Status", "ECM", "Powertrain"),
    0x0C1: ("PPEI_Driven_Wheel_Grnd_Velocity_1", "EBCM", "Chassis"),
    0x0C5: ("PPEI_NonDriven_Wheel_Grnd_Velocity_1", "EBCM", "Chassis"),
    0x0C9: ("PPEI_Engine_General_Status_1 (RPM / TPS / Freio)", "ECM", "Powertrain"),
    0x0D1: ("PPEI_Brake_Pedal_Status", "EBCM", "Chassis"),
    0x0F1: ("PPEI_Brake_Apply_Status (Pressão Freio)", "EBCM", "Chassis"),
    0x0F9: ("PPEI_Trans_General_Status_1", "TCM", "Powertrain"),
    0x101: ("GMLAN_Functional_Diag_Broadcast", "TESTER", "Diag"),
    0x120: ("PPEI_Platform_General_Status", "BCM", "Power"),
    0x12A: ("PPEI_Chassis_General_Status_1", "EBCM", "Chassis"),
    0x135: ("PPEI_Gear_and_Clutch_Status", "ECM", "Powertrain"),
    0x140: ("BCM_Door_and_Lighting_Status_HS", "BCM", "Body"),
    0x17D: ("PPEI_Antilock_Brake_and_TC_Status", "EBCM", "Chassis"),
    0x180: ("LKA_Steering_Torque_Cmd", "ASCM", "ADAS"),
    0x184: ("PSCM_Torque_Overlay_Status", "PSCM", "Chassis"),
    0x191: ("PPEI_Engine_Torque_Status_2 (Torque / Embreagem)", "ECM", "Powertrain"),
    0x199: ("PPEI_Trans_General_Status_3", "TCM", "Powertrain"),
    0x1C3: ("PPEI_Engine_Torque_Status_1", "ECM", "Powertrain"),
    0x1E1: ("ASCM_Steering_Cruise_Buttons", "ASCM", "Controls"),
    0x1E5: ("PSCM_Steering_Wheel_Angle (Ângulo Volante)", "PSCM", "Chassis"),
    0x1E9: ("PPEI_Chassis_General_Status_2 (Yaw / Lat Accel)", "EBCM", "Chassis"),
    0x1ED: ("PPEI_Engine_Fuel_Status", "ECM", "Powertrain"),
    0x1F1: ("PPEI_Platform_Eng_Cntrl_Requests (Ignição HS)", "BCM", "Power"),
    0x1F5: ("PPEI_Trans_General_Status_2 (Marcha / PRNDL)", "TCM", "Powertrain"),
    0x214: ("EBCM_Brake_Torque_Status", "EBCM", "Chassis"),
    0x230: ("BCM_Exterior_Lighting_HS", "BCM", "Lights"),
    0x2C3: ("PPEI_Engine_General_Status_2", "ECM", "Powertrain"),
    0x348: ("EBCM_Wheel_Speed_Front (FL / FR)", "EBCM", "Chassis"),
    0x34A: ("EBCM_Wheel_Speed_Rear (RL / RR)", "EBCM", "Chassis"),
    0x3C1: ("PPEI_Engine_General_Status_3", "ECM", "Powertrain"),
    0x3D1: ("PPEI_Engine_Fuel_Injection", "ECM", "Powertrain"),
    0x3E9: ("PPEI_Vehicle_Speed_and_Distance (Velocidade)", "ECM", "Powertrain"),
    0x3F1: ("PPEI_Platform_General_Status_2", "BCM", "Body"),
    0x3F9: ("PPEI_Engine_General_Status_5 (Auxiliar)", "ECM", "Powertrain"),
    0x4C1: ("PPEI_Engine_General_Status_4 (Temp. Água)", "ECM", "Powertrain"),
    0x4D1: ("PPEI_Engine_Oil_and_Fuel_Status (Óleo / Comb.)", "ECM", "Powertrain"),
    0x4E1: ("PPEI_Vehicle_VIN_HS", "BCM", "Vehicle ID"),
    0x500: ("Wheel_Pulses_HS", "EBCM", "Chassis"),
    0x620: ("VNMF_BCM_Network_Management", "BCM", "Network"),
    0x621: ("VNMF_ECM_Network_Management", "ECM", "Network"),
    0x622: ("VNMF_EBCM_Network_Management", "EBCM", "Network"),
    0x623: ("VNMF_IPC_Network_Management", "IPC", "Network"),
    0x7DF: ("OBD-II / UDS Functional Request", "TESTER", "Diag"),
    0x7E0: ("Diag Request -> ECM (Motor)", "TESTER", "Diag"),
    0x7E8: ("Diag Response <- ECM (Motor)", "ECM", "Diag"),
    0x5E8: ("Diag UUDT <- ECM (Motor)", "ECM", "Diag"),
    0x7E2: ("Diag Request -> TCM (Transmissão)", "TESTER", "Diag"),
    0x7EA: ("Diag Response <- TCM (Transmissão)", "TCM", "Diag"),
    0x5EA: ("Diag UUDT <- TCM (Transmissão)", "TCM", "Diag"),
    0x241: ("Diag Request -> BCM (Carroceria)", "TESTER", "Diag"),
    0x641: ("Diag Response <- BCM (Carroceria)", "BCM", "Diag"),
    0x541: ("Diag UUDT <- BCM (Carroceria)", "BCM", "Diag"),
    0x242: ("Diag Request -> PSCM (Direção Elétrica)", "TESTER", "Diag"),
    0x642: ("Diag Response <- PSCM (Direção Elétrica)", "PSCM", "Diag"),
    0x542: ("Diag UUDT <- PSCM (Direção Elétrica)", "PSCM", "Diag"),
    0x243: ("Diag Request -> EBCM (ABS/ESP)", "TESTER", "Diag"),
    0x643: ("Diag Response <- EBCM (ABS/ESP)", "EBCM", "Diag"),
    0x543: ("Diag UUDT <- EBCM (ABS/ESP)", "EBCM", "Diag"),
    0x244: ("Diag Request -> Radio / Infotainment", "TESTER", "Diag"),
    0x644: ("Diag Response <- Radio / Infotainment", "RADIO", "Diag"),
    0x544: ("Diag UUDT <- Radio / Infotainment", "RADIO", "Diag"),
    0x247: ("Diag Request -> IPC (Painel)", "TESTER", "Diag"),
    0x647: ("Diag Response <- IPC (Painel)", "IPC", "Diag"),
    0x547: ("Diag UUDT <- IPC (Painel)", "IPC", "Diag"),
    0x24B: ("Diag Request -> HVAC (Ar-Condicionado)", "TESTER", "Diag"),
    0x64B: ("Diag Response <- HVAC (Ar-Condicionado)", "HVAC", "Diag"),
    0x54B: ("Diag UUDT <- HVAC (Ar-Condicionado)", "HVAC", "Diag"),
    0x24C: ("Diag Request -> SDM (Airbag)", "TESTER", "Diag"),
    0x64C: ("Diag Response <- SDM (Airbag)", "SDM", "Diag"),
    0x54C: ("Diag UUDT <- SDM (Airbag)", "SDM", "Diag"),
    0x24F: ("Diag Request -> Telematics / VCIM", "TESTER", "Diag"),
    0x64F: ("Diag Response <- Telematics / VCIM", "VCIM", "Diag"),
    0x54F: ("Diag UUDT <- Telematics / VCIM", "VCIM", "Diag"),
}


def is_gmlan_29bit(can_id: int) -> bool:
    """Retorna True se o ID CAN for estendido (29-bit, > 0x7FF)."""
    return can_id > 0x7FF


def decode_gmlan_29bit_header(can_id: int) -> GMLAN29Header:
    """
    Decodifica um ID GMLAN 29-bit (GMW3104):
      - Bits 28..26 (3 bits):  Priority (0..7)
      - Bits 25..13 (13 bits): Arbitration ID / Parameter ID
      - Bits 12..0  (13 bits): Source ECU Node ID
    """
    priority = (can_id >> 26) & 0x07
    arb_id = (can_id >> 13) & 0x1FFF
    source_id = can_id & 0x1FFF

    ecu_name, ecu_short = GMLAN_ECU_SOURCES.get(
        source_id, (f"ECU 0x{source_id:03X}", f"0x{source_id:02X}")
    )
    is_vnmf = (0x310 <= arb_id <= 0x31F) or (arb_id == 0x000)

    if arb_id in GMLAN_29BIT_ARBIDS:
        msg_name, category = GMLAN_29BIT_ARBIDS[arb_id]
    elif is_vnmf:
        msg_name, category = ("VNMF — Virtual Network Management", "Network")
    elif 0x320 <= arb_id <= 0x3FF:
        msg_name, category = (f"GMLAN Diag / UUDT (Arb 0x{arb_id:03X})", "Diag")
    else:
        msg_name, category = (f"ArbID 0x{arb_id:03X}", "Proprietary")

    return GMLAN29Header(
        can_id=can_id,
        priority=priority,
        arb_id=arb_id,
        source_id=source_id,
        ecu_name=ecu_name,
        ecu_short=ecu_short,
        msg_name=msg_name,
        category=category,
        is_vnmf=is_vnmf,
    )


def build_gmlan_29bit_id(priority: int, arb_id: int, source_id: int) -> int:
    """Monta um ID CAN estendido GMLAN 29-bit a partir de Priority, ArbID e Source ID."""
    return ((priority & 0x07) << 26) | ((arb_id & 0x1FFF) << 13) | (source_id & 0x1FFF)


def format_29bit_binary_html(can_id: int) -> str:
    """Retorna representação HTML colorida dos 29 bits divididos em Priority | ArbID | Source."""
    bits = f"{can_id & 0x1FFFFFFF:029b}"
    p_bits = bits[0:3]
    a_bits = bits[3:16]
    s_bits = bits[16:29]
    return (
        f"<span style='color:#f59e0b; font-weight:bold;' title='Priority [28:26]'>{p_bits}</span>"
        f"<span style='color:#52525b;'> | </span>"
        f"<span style='color:#38bdf8; font-weight:bold;' title='Arbitration ID [25:13]'>{a_bits}</span>"
        f"<span style='color:#52525b;'> | </span>"
        f"<span style='color:#34d399; font-weight:bold;' title='Source ECU [12:0]'>{s_bits}</span>"
    )


# ==============================================================================
# 2. DECODIFICAÇÃO PRECISA DE SINAIS HS-CAN 11-BIT & SWCAN 29-BIT
# ==============================================================================

POWER_MODES = {
    0: "OFF",
    1: "ACC (Acessórios)",
    2: "RUN (Ignição ON)",
    3: "CRANK (Partida)",
}

# Mapa de PRNDL (alavanca automática — 0x1F5 byte 3 bits 2..0)
AUTO_PRNDL_MAP = {
    0: "P",
    1: "R",
    2: "N",
    3: "D",
    4: "M",
    5: "L",
}

# Mapa de Marcha Engatada (0x1F5 byte 0 bits 3..0 — TransEstGear)
ENGAGED_GEAR_MAP = {
    0: "--",
    1: "1",
    2: "2",
    3: "3",
    4: "4",
    5: "5",
    6: "6",
    7: "7",
    8: "8",
    12: "CVT",
    13: "N",
    14: "R",
    15: "P",
}

SWC_BUTTONS = {
    0x00: "Solto",
    0x01: "VOL +",
    0x02: "VOL -",
    0x03: "SEEK +",
    0x04: "SEEK -",
    0x05: "SOURCE",
    0x06: "VOICE / PHONE",
    0x07: "MUTE / END",
}


def _u16_be(payload: list[int], idx: int) -> int:
    if len(payload) <= idx + 1:
        return 0
    return (payload[idx] << 8) | payload[idx + 1]


def _s16_be(payload: list[int], idx: int) -> int:
    val = _u16_be(payload, idx)
    return val - 0x10000 if val >= 0x8000 else val


def decode_0c9_engine_status(payload: list[int]) -> dict:
    """
    Decodifica 0x0C9 (PPEI_Engine_General_Status_1 / ECMEngineStatus — Global A):
      - Byte 0 bit 7: EngineRunActive | bit 2: Standstill
      - Bytes 1..2 (16-bit BE * 0.25): EngineRPM
      - Byte 3 bit 5: CruiseMainOn
      - Byte 4 (8-bit * 100/255): Accelerator / EngineTPS (%)
      - Byte 5 bit 0: BrakePressed
    """
    n = len(payload)
    rpm = _u16_be(payload, 1) * 0.25 if n >= 3 else 0.0
    accel = (payload[4] * 100.0 / 255.0) if n >= 5 else 0.0
    eng_run = bool(payload[0] & 0x80) if n >= 1 else False
    standstill = bool(payload[0] & 0x04) if n >= 1 else False
    cruise_main = bool(payload[3] & 0x20) if n >= 4 else False
    brake_pressed = bool(payload[5] & 0x01) if n >= 6 else False
    return {
        "rpm": rpm,
        "accel_pct": accel,
        "engine_run": eng_run or rpm > 220.0,
        "standstill": standstill,
        "cruise_main": cruise_main,
        "brake_pressed": brake_pressed,
    }


def decode_3e9_vehicle_speed(payload: list[int]) -> float | None:
    """
    Decodifica 0x3E9 (PPEI_Vehicle_Speed_and_Distance):
      - Bytes 0..1 (15 bits, máscara 0x7FFF para remover bit de validade MSB) * 0.015625 (1/64) km/h.
      - Se driven = 0 e bytes 4..5 (non-driven) > 0, usa fallback dos bytes 4..5.
    """
    if len(payload) < 2:
        return None
    raw_drvn = ((payload[0] & 0x7F) << 8) | payload[1]
    spd = raw_drvn * 0.015625
    if spd == 0.0 and len(payload) >= 6:
        raw_non = ((payload[4] & 0x7F) << 8) | payload[5]
        spd_non = raw_non * 0.015625
        if 0.0 < spd_non < 350.0:
            spd = spd_non
    if spd > 350.0:
        return None
    return spd


def decode_1f5_transmission(payload: list[int]) -> dict:
    """
    Decodifica 0x1F5 (PPEI_Trans_General_Status_2 / ECMPRDNL2):
      - Byte 0 bits 3..0: Marcha engatada (1..8, N=13, R=14, P=15)
      - Byte 3 bits 2..0: Alavanca PRNDL (P=0, R=1, N=2, D=3, M=4) quando automático
    """
    n = len(payload)
    engaged_code = payload[0] & 0x0F if n >= 1 else 0
    engaged = ENGAGED_GEAR_MAP.get(engaged_code, "--")
    prndl = None
    if n >= 4:
        p_code = payload[3] & 0x07
        if p_code in AUTO_PRNDL_MAP:
            prndl = AUTO_PRNDL_MAP[p_code]
    return {"engaged": engaged, "prndl": prndl, "engaged_code": engaged_code}


def decode_4c1_temperatures(payload: list[int]) -> dict:
    """
    Decodifica 0x4C1 (PPEI_Engine_General_Status_4 / ECMEngineCoolantTemp):
      - Byte 2 (23|8@0+): EngineCoolantTemp (raw - 40 °C) — único byte universalmente
        padronizado neste frame na arquitetura Global A.
      - Bytes 3..7 variam entre plataformas (ex: pressão barométrica em vez de IAT/Amb),
        portanto NÃO são interpretados como temperatura para evitar leituras falsas altas.
    """
    coolant = None
    if len(payload) >= 3:
        raw = payload[2]
        if raw not in (0x00, 0xFE, 0xFF):
            val = raw - 40
            if -30 <= val <= 135:
                coolant = val
    return {"coolant": coolant}


def decode_4d1_oil_fuel(payload: list[int]) -> dict:
    """
    Decodifica 0x4D1 (PPEI_Engine_Oil_and_Fuel_Status — Global A):
      - Byte 3: Pressão de Óleo (raw * 4 kPa ≈ raw * 0.58 psi; 0xFF = inválido)
      - Byte 6: Nível de Combustível (raw * 100 / 255 %; 0xFF = inválido)
    """
    oil_kpa = None
    fuel_pct = None
    if len(payload) >= 4 and payload[3] not in (0xFE, 0xFF):
        oil_kpa = payload[3] * 4.0
    if len(payload) >= 7 and payload[6] not in (0xFE, 0xFF):
        fuel_pct = (payload[6] * 100.0) / 255.0
    return {"oil_kpa": oil_kpa, "fuel_pct": fuel_pct}


def decode_obd_mode1_aux(payload: list[int]) -> dict:
    """
    Decodifica respostas OBD-II Modo 01 (0x7E8..0x7EF) para sensores padronizados:
      - PID 0x05: Coolant Temp (A - 40 °C)
      - PID 0x0F: Intake Air Temp IAT (A - 40 °C)
      - PID 0x2F: Fuel Tank Level (A * 100 / 255 %)
      - PID 0x42: Control Module / Battery Voltage (((A << 8) | B) / 1000 V)
      - PID 0x46: Ambient Air Temp (A - 40 °C)
    """
    out: dict = {}
    if len(payload) < 4 or payload[1] != 0x41:
        return out
    pid = payload[2]
    a = payload[3]
    b = payload[4] if len(payload) >= 5 else 0

    if pid == 0x05 and a not in (0x00, 0xFF):
        val = a - 40
        if -30 <= val <= 135:
            out["coolant"] = val
    elif pid == 0x0F and a not in (0x00, 0xFF):
        val = a - 40
        if -30 <= val <= 95:
            out["iat"] = val
    elif pid == 0x46 and a not in (0x00, 0xFF):
        val = a - 40
        if -30 <= val <= 65:
            out["ambient"] = val
    elif pid == 0x2F and a != 0xFF:
        out["fuel_pct"] = (a * 100.0) / 255.0
    elif pid == 0x42 and len(payload) >= 5:
        v = ((a << 8) | b) / 1000.0
        if 7.0 <= v <= 16.5:
            out["battery_v"] = v
    return out


def estimate_manual_gear(rpm: float, speed_kmh: float, num_gears: int = 5) -> str:
    """
    Estima a marcha engatada em veículos com câmbio manual (sem TCM no barramento)
    a partir da razão RPM / Velocidade (km/h).
    Faixas genéricas calibradas para transmissões manuais de 5 ou 6 marchas.
    """
    if speed_kmh < 2.5 or rpm < 450.0:
        return "N"
    ratio = rpm / max(speed_kmh, 0.5)
    # Razões típicas (RPM por km/h) de câmbios manuais 5 ou 6 marchas
    if num_gears >= 6:
        # 1ª ~125, 2ª ~70, 3ª ~47, 4ª ~36, 5ª ~29, 6ª ~23
        thresholds = [(95.0, "1"), (57.0, "2"), (41.0, "3"), (32.0, "4"), (26.0, "5"), (14.0, "6")]
    else:
        # 1ª ~120, 2ª ~65, 3ª ~44, 4ª ~33, 5ª ~26
        thresholds = [(88.0, "1"), (53.0, "2"), (38.0, "3"), (29.5, "4"), (14.0, "5")]
    for limit, gear_lbl in thresholds:
        if ratio >= limit:
            return gear_lbl
    return str(num_gears)


def decode_gmlan_frame_summary(can_id: int, payload: list[int]) -> str:
    """
    Gera um resumo legível do conteúdo de um frame GMLAN conhecido
    (tanto 11-bit HS-CAN quanto 29-bit SWCAN).
    """
    n = len(payload)
    if n == 0:
        return "(sem dados)"

    # --- 11-bit HS-CAN (Global A / PPEI) ---
    if not is_gmlan_29bit(can_id):
        if can_id == 0x0C9 and n >= 3:
            d = decode_0c9_engine_status(payload)
            parts = [f"RPM={d['rpm']:.0f}"]
            if n >= 5:
                parts.append(f"Pedal={d['accel_pct']:.1f}%")
            if n >= 6:
                parts.append(f"Freio={'ON' if d['brake_pressed'] else 'OFF'}")
            parts.append(f"Motor={'ON' if d['engine_run'] else 'OFF'}")
            if d["cruise_main"]:
                parts.append("Cruise=ON")
            return " | ".join(parts)
        if can_id == 0x0F1 and n >= 2:
            brake_pct = (payload[1] * 100.0) / 255.0
            pressed = bool(payload[0] & 0x01) or brake_pct > 2.0
            return f"Freio={'ACIONADO' if pressed else 'Solto'} | Pressão={brake_pct:.1f}%"
        if can_id == 0x1E5 and n >= 3:
            angle = _s16_be(payload, 1) * 0.0625
            rate = _s16_be(payload, 3) * 0.0625 if n >= 5 else 0.0
            return f"Ângulo Volante={angle:+.1f}° | Vel.={rate:+.1f}°/s"
        if can_id == 0x1F1 and n >= 1:
            pm = payload[0] & 0x03
            return f"Ignição (HS): {POWER_MODES.get(pm, str(pm))}"
        if can_id == 0x1F5 and n >= 1:
            tr = decode_1f5_transmission(payload)
            if tr["prndl"]:
                return f"Marcha={tr['engaged']} | Seletor={tr['prndl']}"
            return f"Marcha Engatada: {tr['engaged']}"
        if can_id == 0x3E9 and n >= 2:
            spd = decode_3e9_vehicle_speed(payload)
            if spd is None:
                return "Velocidade inválida"
            return f"Velocidade={spd:.1f} km/h ({spd * 0.621371:.1f} mph)"
        if can_id == 0x348 and n >= 4:
            fl = _u16_be(payload, 0) * 0.0311
            fr = _u16_be(payload, 2) * 0.0311
            return f"Rodas Diant: FL={fl:.1f} km/h | FR={fr:.1f} km/h"
        if can_id == 0x34A and n >= 4:
            rl = _u16_be(payload, 0) * 0.0311
            rr = _u16_be(payload, 2) * 0.0311
            return f"Rodas Tras: RL={rl:.1f} km/h | RR={rr:.1f} km/h"
        if can_id in (0x0C1, 0x0C5) and n >= 4:
            w1 = (((payload[0] & 0x7F) << 8) | payload[1]) * 0.015625
            w2 = (((payload[2] & 0x7F) << 8) | payload[3]) * 0.015625
            lbl = "Diant" if can_id == 0x0C1 else "Tras"
            return f"Vel. Rodas {lbl}: E={w1:.1f} | D={w2:.1f} km/h"
        if can_id == 0x4C1 and n >= 3:
            t = decode_4c1_temperatures(payload)
            if t["coolant"] is not None:
                return f"Temp. Água={t['coolant']}°C"
            return " ".join(f"{b:02X}" for b in payload)
        if can_id == 0x4D1 and n >= 4:
            of = decode_4d1_oil_fuel(payload)
            parts = []
            if of["fuel_pct"] is not None:
                parts.append(f"Combustível={of['fuel_pct']:.0f}%")
            if of["oil_kpa"] is not None:
                parts.append(f"Óleo={of['oil_kpa']:.0f} kPa")
            return " | ".join(parts) if parts else " ".join(f"{b:02X}" for b in payload)
        if can_id == 0x3F9:
            return " ".join(f"{b:02X}" for b in payload)
        if can_id == 0x1C3 and n >= 2:
            trq = (_u16_be(payload, 0) & 0x0FFF) * 0.5 - 848.0
            return f"Torque Motor={trq:+.1f} Nm"
        if can_id == 0x1E1 and n >= 2:
            return f"Botão Volante/Cruise: 0x{payload[1]:02X}"
        if can_id in (0x620, 0x621, 0x622, 0x623):
            return f"VNMF Rede Ativa ({' '.join(f'{b:02X}' for b in payload)})"
        if can_id in GMLAN_11BIT_HSCAN_IDS and GMLAN_11BIT_HSCAN_IDS[can_id][2] == "Diag":
            return decode_gmw3110_single_summary(payload)
        return " ".join(f"{b:02X}" for b in payload)

    # --- 29-bit SWCAN / MSCAN ---
    hdr = decode_gmlan_29bit_header(can_id)
    arb = hdr.arb_id

    if arb in (0x121, 0x012) and n >= 1:
        pm = payload[0] & 0x03
        acc_delay = bool(payload[0] & 0x04)
        return f"Ignição: {POWER_MODES.get(pm, str(pm))} | AccDelay={'ON' if acc_delay else 'OFF'}"
    if arb == 0x124 and n >= 2:
        b0 = payload[0]
        opened = []
        if b0 & 0x01: opened.append("Mot(FL)")
        if b0 & 0x02: opened.append("Pas(FR)")
        if b0 & 0x04: opened.append("TrE(RL)")
        if b0 & 0x08: opened.append("TrD(RR)")
        if b0 & 0x10: opened.append("Porta-Malas")
        if b0 & 0x20: opened.append("Capô")
        locked = bool(payload[1] & 0x01)
        doors_txt = ", ".join(opened) if opened else "Todas Fechadas"
        return f"Portas: {doors_txt} | Travas: {'TRANCADAS' if locked else 'Destrancadas'}"
    if arb in (0x300, 0x301, 0x302, 0x303, 0x304) and n >= 1:
        names = {0x300: "Motorista (FL)", 0x301: "Passageiro (FR)", 0x302: "Tras. Esq (RL)", 0x303: "Tras. Dir (RR)", 0x304: "Porta-Malas"}
        return f"Porta {names[arb]}: {'ABERTA' if (payload[0] & 0x01) else 'Fechada'}"
    if arb == 0x100 and n >= 1:
        l_on = bool(payload[0] & 0x80)
        r_on = bool(payload[0] & 0x40)
        if l_on and r_on:
            return "Setas (Global A LS): Pisca-Alerta"
        if l_on:
            return "Setas (Global A LS): Esquerda"
        if r_on:
            return "Setas (Global A LS): Direita"
        return "Setas (Global A LS): Desligadas"
    if arb == 0x10A and n >= 2:
        b0, b1 = payload[0], payload[1]
        flags = []
        if b0 & 0x01: flags.append("Seta Esq")
        if b0 & 0x02: flags.append("Seta Dir")
        if b0 & 0x04: flags.append("Pisca-Alerta")
        if b1 & 0x01: flags.append("Lanterna")
        if b1 & 0x02: flags.append("Farol Baixo")
        if b1 & 0x04: flags.append("Farol Alto")
        if b1 & 0x08: flags.append("Neblina")
        if b1 & 0x10: flags.append("Freio")
        return "Luzes: " + (", ".join(flags) if flags else "Apagadas")
    if arb == 0x11A and n >= 6:
        angle = _s16_be(payload, 4) * 0.0625
        return f"Ângulo Volante (SWCAN): {angle:+.1f}°"
    if arb in (0x068, 0x21C) and n >= 1:
        code = payload[0]
        return f"Volante SWC: {SWC_BUTTONS.get(code, f'Botão 0x{code:02X}')}"
    if arb == 0x166 and n >= 2:
        spd = (((payload[0] & 0x7F) << 8) | payload[1]) * 0.015625
        return f"Velocidade SWCAN: {spd:.1f} km/h"
    if arb == 0x165 and n >= 2:
        rpm = _u16_be(payload, 0) * 0.25
        return f"RPM SWCAN: {rpm:.0f} rpm"
    if arb == 0x160 and n >= 4:
        odo_raw = (payload[0] << 24) | (payload[1] << 16) | (payload[2] << 8) | payload[3]
        return f"Odômetro: {odo_raw / 64.0:,.1f} km"
    if arb == 0x18B and n >= 3:
        fan = payload[0]
        temp_c = payload[1] / 2.0
        ac = bool(payload[2] & 0x01)
        recirc = bool(payload[2] & 0x02)
        defrost = bool(payload[2] & 0x04)
        return f"HVAC: Fan={fan} | Temp={temp_c:.1f}°C | A/C={'ON' if ac else 'OFF'} | Recirc={'ON' if recirc else 'OFF'} | Desemb={'ON' if defrost else 'OFF'}"
    if arb in (0x200, 0x208) and n >= 3:
        return f"Chime / Alerta Sonoro: Tipo=0x{payload[0]:02X}, Dur=0x{payload[1]:02X}, Rep={payload[2]}"
    if arb in (0x154, 0x157):
        ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in payload)
        return f"VIN Broadcast: '{ascii_part}'"
    if hdr.is_vnmf:
        return f"VNMF Keep-Alive ({hdr.ecu_short}): {' '.join(f'{b:02X}' for b in payload)}"

    return " ".join(f"{b:02X}" for b in payload)


# ==============================================================================
# 3. DIAGNÓSTICO GMW3110 / UDS (ECUs, UUDT, Serviços, DIDs, NRCs, DTCs e ISO-TP)
# ==============================================================================

# Módulos GM para diagnóstico GMW3110 / UDS (HS-CAN 11-bit + canal UUDT para DTCs 0xA9)
GMLAN_DIAG_ECUS: list[dict] = [
    {"short": "ECM",   "name": "ECM — Motor (Engine Control Module)",           "req": 0x7E0, "resp": 0x7E8, "uudt": 0x5E8},
    {"short": "TCM",   "name": "TCM — Transmissão (quando equipado)",           "req": 0x7E2, "resp": 0x7EA, "uudt": 0x5EA},
    {"short": "BCM",   "name": "BCM — Carroceria (Body Control Module)",        "req": 0x241, "resp": 0x641, "uudt": 0x541},
    {"short": "PSCM",  "name": "PSCM — Direção Elétrica (EPS)",                 "req": 0x242, "resp": 0x642, "uudt": 0x542},
    {"short": "EBCM",  "name": "EBCM — Freios ABS / Controle Estabilidade",     "req": 0x243, "resp": 0x643, "uudt": 0x543},
    {"short": "RADIO", "name": "EHU / Radio — Infotainment",                    "req": 0x244, "resp": 0x644, "uudt": 0x544},
    {"short": "IPC",   "name": "IPC — Painel de Instrumentos (Cluster)",        "req": 0x247, "resp": 0x647, "uudt": 0x547},
    {"short": "HVAC",  "name": "HVAC — Ar-Condicionado",                        "req": 0x24B, "resp": 0x64B, "uudt": 0x54B},
    {"short": "SDM",   "name": "SDM — Airbag / Retenção",                       "req": 0x24C, "resp": 0x64C, "uudt": 0x54C},
    {"short": "VCIM",  "name": "VCIM — Telemática",                             "req": 0x24F, "resp": 0x64F, "uudt": 0x54F},
]

# Serviços GMW3110 / UDS comuns na arquitetura GMLAN
GMW3110_SERVICES: dict[int, str] = {
    0x04: "ClearDiagnosticInformation (GMLAN)",
    0x10: "InitiateDiagnosticOperation (Sessão)",
    0x14: "ClearDiagnosticInformation (UDS)",
    0x19: "ReadDTCInformation (UDS)",
    0x1A: "ReadDataByIdentifier (GMLAN 1-byte DID)",
    0x20: "ReturnToNormalMode (Sair do Diagnóstico)",
    0x22: "ReadDataByIdentifier (UDS 2-byte DID)",
    0x23: "ReadMemoryByAddress",
    0x27: "SecurityAccess (Seed/Key)",
    0x28: "DisableNormalCommunication",
    0x3B: "WriteDataByIdentifier (GMLAN)",
    0x3E: "TesterPresent (Keep-Alive)",
    0xA2: "ReportProgrammedState",
    0xA5: "ProgrammingMode",
    0xA9: "ReadDiagnosticInformation (DTCs GMLAN)",
    0xAA: "ReadDataByPacketIdentifier (DPID Live)",
    0xAE: "DeviceControl (Atuadores / Testes)",
}

# Catálogo de DIDs GMW3110 (Serviço 0x1A — 1 byte)
GMW3110_DIDS: dict[int, tuple[str, str]] = {
    0x90: ("VIN (Número do Chassi)", "ascii"),
    0x97: ("System Name / Engine Type", "ascii"),
    0x98: ("Repair Shop Code / Tester Serial", "ascii"),
    0x99: ("Programming Date (YYYYMMDD)", "bcd_date"),
    0x9A: ("MEC — Manufacturers Enable Counter", "int"),
    0xA0: ("Diagnostic Data Identifier / Seed Status", "hex"),
    0xB0: ("ECU Diagnostic Address", "hex"),
    0xB4: ("Manuf. Traceability / Calibration ID", "ascii"),
    0xC1: ("SW Module 1 Part Number", "pn"),
    0xC2: ("SW Module 2 Part Number", "pn"),
    0xCB: ("End Model Part Number (PN)", "pn"),
    0xCC: ("Base Model Part Number", "pn"),
    0xD1: ("Hardware Part Number", "pn"),
    0xDB: ("Alpha Code (2 caracteres)", "ascii"),
    0xDC: ("Software Version / Build", "ascii"),
}

# Catálogo de DIDs UDS 2-byte (Serviço 0x22 — usado como fallback automático em módulos mais recentes)
UDS_DIDS_2BYTE: dict[int, tuple[str, str]] = {
    0xF190: ("VIN (UDS 0xF190)", "ascii"),
    0xF187: ("Spare Part Number (UDS 0xF187)", "ascii"),
    0xF18C: ("ECU Serial Number (UDS 0xF18C)", "ascii"),
    0xF191: ("Hardware Number (UDS 0xF191)", "ascii"),
    0xF195: ("Software Version (UDS 0xF195)", "ascii"),
}

# Códigos de Resposta Negativa GMW3110 / UDS (SID 0x7F)
GMW3110_NRCS: dict[int, str] = {
    0x10: "GeneralReject",
    0x11: "ServiceNotSupported",
    0x12: "SubFunctionNotSupported / InvalidFormat",
    0x13: "IncorrectMessageLength",
    0x21: "BusyRepeatRequest",
    0x22: "ConditionsNotCorrect",
    0x24: "RequestSequenceError",
    0x31: "RequestOutOfRange (DID/PID não suportado)",
    0x33: "SecurityAccessDenied (Requer Seed/Key 0x27)",
    0x35: "InvalidKey",
    0x36: "ExceededNumberOfAttempts",
    0x37: "RequiredTimeDelayNotExpired",
    0x78: "RequestCorrectlyReceived — ResponsePending",
    0x81: "SchedulerFull",
    0x83: "VoltageOutOfRange",
    0x85: "GeneralProgrammingFailure",
    0x89: "DeviceTypeError",
}


def format_gm_did_value(did: int, raw: list[int], is_uds_2byte: bool = False) -> str:
    """Formata os bytes retornados por um DID GMW3110 (0x1A -> 0x5A) ou UDS (0x22 -> 0x62)."""
    if not raw:
        return "(vazio)"
    catalog = UDS_DIDS_2BYTE if is_uds_2byte else GMW3110_DIDS
    _, fmt = catalog.get(did, ("", "hex"))
    if fmt == "ascii":
        txt = "".join(chr(b) for b in raw if 32 <= b <= 126).strip()
        return txt if txt else " ".join(f"{b:02X}" for b in raw)
    if fmt == "pn" and len(raw) == 4:
        pn_int = (raw[0] << 24) | (raw[1] << 16) | (raw[2] << 8) | raw[3]
        return f"{pn_int} (0x{pn_int:08X})"
    if fmt == "int":
        val = 0
        for b in raw:
            val = (val << 8) | b
        return f"{val} (0x{val:X})"
    if fmt == "bcd_date" and len(raw) >= 4:
        return f"{raw[0]:02X}{raw[1]:02X}-{raw[2]:02X}-{raw[3]:02X}"
    return " ".join(f"{b:02X}" for b in raw)


def decode_gmlan_dtc(high_byte: int, low_byte: int, ftb: int = 0, status: int = 0) -> dict:
    """
    Decodifica um código DTC GMLAN / UDS (2 bytes + Failure Type Byte + Status Byte).
    """
    prefixes = {0: "P", 1: "C", 2: "B", 3: "U"}
    sys_names = {
        "P": "Powertrain (Motor/Câmbio)",
        "C": "Chassis (ABS/Direção)",
        "B": "Body (Carroceria/BCM/Airbag)",
        "U": "Network (Rede GMLAN/CAN)",
    }
    prefix = prefixes.get((high_byte >> 6) & 0x03, "P")
    d1 = (high_byte >> 4) & 0x03
    d2 = high_byte & 0x0F
    d3 = (low_byte >> 4) & 0x0F
    d4 = low_byte & 0x0F
    code = f"{prefix}{d1}{d2:X}{d3:X}{d4:X}"

    known_dtcs = {
        "P0101": "Sensor MAF — Faixa/Desempenho",
        "P0113": "Sensor Temp. Ar Admissão (IAT) — Circuito Alto",
        "P0118": "Sensor Temp. Arrefecimento (ECT) — Circuito Alto",
        "P0171": "Sistema Muito Pobre (Banco 1)",
        "P0300": "Falha de Ignição Múltipla / Aleatória (Misfire)",
        "P0420": "Eficiência do Catalisador Abaixo do Limite",
        "P0500": "Sensor de Velocidade do Veículo (VSS)",
        "P0562": "Tensão do Sistema Baixa",
        "C0035": "Sensor de Velocidade Roda Dianteira Esquerda",
        "C0550": "Falha Interna da ECU (EBCM)",
        "B0012": "Circuito Airbag Motorista — Estágio 1",
        "B1325": "Tensão de Alimentação do Módulo BCM Fora da Faixa",
        "B2960": "Chave / Imobilizador (TDM)",
        "U0073": "Barramento CAN Desligado (Bus-Off)",
        "U0100": "Perda de Comunicação com ECM",
        "U0101": "Perda de Comunicação com TCM",
        "U0121": "Perda de Comunicação com EBCM (ABS)",
        "U0140": "Perda de Comunicação com BCM",
        "U0155": "Perda de Comunicação com IPC (Painel)",
        "U2100": "Erro de Comunicação no Barramento CAN",
    }

    flags = []
    if status & 0x01: flags.append("TestFailed")
    if status & 0x04: flags.append("Pending")
    if status & 0x08: flags.append("Confirmed/History")
    if status & 0x20: flags.append("FailedSinceClear")
    if status & 0x80: flags.append("MIL (Luz Injeção)")

    return {
        "code": code,
        "full_code": f"{code}-{ftb:02X}" if ftb else code,
        "system": sys_names.get(prefix, "Outro"),
        "ftb": f"0x{ftb:02X}",
        "status_hex": f"0x{status:02X}",
        "status_text": ", ".join(flags) if flags else "Registrado",
        "description": known_dtcs.get(code, "Código GMLAN — consulte documentação técnica"),
    }


def decode_gmw3110_single_summary(payload: list[int]) -> str:
    """Resumo rápido de um frame ISO-TP / GMW3110 / UUDT."""
    if not payload:
        return ""
    if payload[0] == 0x81 and len(payload) >= 5:
        if payload[1] == 0x00 and payload[2] == 0x00:
            return "UUDT Fim da Lista de DTCs"
        dtc = decode_gmlan_dtc(payload[1], payload[2], payload[3], payload[4])
        return f"UUDT DTC: {dtc['full_code']} ({dtc['status_text']})"

    pci = payload[0]
    ftype = (pci >> 4) & 0x0F
    if ftype == 0x0 and len(payload) >= 2:
        sid = payload[1]
        if sid == 0x7F and len(payload) >= 4:
            req_sid = payload[2]
            nrc = payload[3]
            return f"NRC Negativo (SID 0x{req_sid:02X}): 0x{nrc:02X} {GMW3110_NRCS.get(nrc, '')}"
        if sid >= 0x40 and (sid - 0x40) in GMW3110_SERVICES:
            base = sid - 0x40
            return f"Resp OK [0x{sid:02X}] <- {GMW3110_SERVICES[base]}"
        if sid in GMW3110_SERVICES:
            return f"Req [0x{sid:02X}] {GMW3110_SERVICES[sid]}"
        return f"Diag SF len={pci & 0x0F} SID=0x{sid:02X}"
    if ftype == 0x1 and len(payload) >= 3:
        total_len = ((pci & 0x0F) << 8) | payload[1]
        return f"ISO-TP First Frame (total={total_len} bytes, SID=0x{payload[2]:02X})"
    if ftype == 0x2:
        return f"ISO-TP Consecutive Frame #{pci & 0x0F}"
    if ftype == 0x3:
        return f"ISO-TP Flow Control (FS={pci & 0x0F})"
    return " ".join(f"{b:02X}" for b in payload)


class ISOTPReassembler:
    """
    Reassemblador ISO 15765-2 (ISO-TP) leve para diagnóstico GMW3110 / UDS.
    Suporta Single Frame (SF), First Frame (FF) + pedido de Flow Control (FC) e Consecutive Frames (CF).
    """
    def __init__(self):
        self._sessions: dict[int, dict] = {}

    def feed(self, rx_id: int, payload: list[int]) -> tuple[list[int] | None, bool]:
        if not payload:
            return None, False

        pci = payload[0]
        frame_type = (pci >> 4) & 0x0F

        if frame_type == 0x0:
            length = pci & 0x0F
            if length == 0 or length > 7:
                return None, False
            self._sessions.pop(rx_id, None)
            return list(payload[1:1 + length]), False

        if frame_type == 0x1 and len(payload) >= 2:
            total_len = ((pci & 0x0F) << 8) | payload[1]
            data = list(payload[2:])
            self._sessions[rx_id] = {
                "total": total_len,
                "data": data,
                "next_sn": 1,
                "ts": time.time(),
            }
            return None, True

        if frame_type == 0x2:
            sess = self._sessions.get(rx_id)
            if not sess:
                return None, False
            sn = pci & 0x0F
            if sn != sess["next_sn"]:
                self._sessions.pop(rx_id, None)
                return None, False
            sess["data"].extend(payload[1:])
            sess["next_sn"] = (sess["next_sn"] + 1) & 0x0F
            if len(sess["data"]) >= sess["total"]:
                complete = sess["data"][:sess["total"]]
                self._sessions.pop(rx_id, None)
                return complete, False
            return None, False

        return None, False


# ==============================================================================
# 4. GUIA TÉCNICO HTML EMBUTIDO DO PROTOCOLO GMLAN
# ==============================================================================

GMLAN_DOC_HTML = """
<h3 style="color:#38bdf8;">1. Os Dois Barramentos do Protocolo GMLAN</h3>
<p>Plataformas automotivas baseadas na arquitetura <b>GMLAN</b> (Legacy e Global A) dividem a comunicação em dois barramentos principais:</p>
<ul>
  <li><b>HS-CAN (High-Speed CAN — 500 kbps, 2 fios, IDs 11-bit):</b> Powertrain e Segurança (ECM, TCM quando equipado, EBCM/ABS, PSCM/Direção Elétrica). IDs PPEI comuns: <code>0x0C9</code> (RPM/TPS/Freio), <code>0x3E9</code> (Velocidade), <code>0x1E5</code> (Ângulo Volante), <code>0x1F5</code> (Transmissão), <code>0x1F1</code> (Ignição), <code>0x348/0x34A</code> ou <code>0x0C1/0x0C5</code> (Rodas), <code>0x4C1</code> (Temperaturas).</li>
  <li><b>SW-CAN (Single-Wire CAN / Low-Speed — 33.3 kbps, 1 fio pino 1 OBD, IDs 29-bit):</b> Conforto e Carroceria (BCM, IPC, Infotainment, HVAC, Portas, Telemática, Airbag).</li>
</ul>

<h3 style="color:#38bdf8;">2. Anatomia do Cabeçalho GMLAN 29-bit (GMW3104)</h3>
<p>Todo ID estendido de 29 bits no SWCAN é dividido em 3 campos:</p>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse; border-color:#3f3f46; width:100%;">
  <tr style="background-color:#27272a; color:#38bdf8;">
    <th>Bits 28..26 (3 bits)</th><th>Bits 25..13 (13 bits)</th><th>Bits 12..0 (13 bits)</th>
  </tr>
  <tr>
    <td><b style="color:#f59e0b;">Priority (0–7)</b><br>Menor número = maior prioridade no barramento</td>
    <td><b style="color:#38bdf8;">Arbitration ID (ArbID)</b><br>Define qual mensagem/função está trafegando (ex: <code>0x121</code> = Ignição, <code>0x300</code> = Porta)</td>
    <td><b style="color:#34d399;">Source ECU ID</b><br>Qual módulo enviou (ex: <code>0x40</code> = BCM, <code>0x60</code> = IPC, <code>0x80</code> = Rádio)</td>
  </tr>
</table>
<p><b>Exemplo:</b> <code>0x10242040</code> → Priority = <b>4</b> | ArbID = <b>0x121</b> (Power Mode / Ignição) | Source = <b>0x40</b> (BCM).</p>

<h3 style="color:#38bdf8;">3. Diagnóstico GMW3110 & UDS (DIDs, DTCs UUDT e ISO-TP)</h3>
<ul>
  <li><b>Serviço <code>0x1A</code> (GMLAN 1-byte) e <code>0x22</code> (UDS 2-byte):</b> Lê identificação da ECU — ex: <code>0x90</code> ou <code>0xF190</code> = VIN (17 caracteres em multi-frame ISO-TP), <code>0xCB</code> = Part Number, <code>0x99</code> = Data de Programação, <code>0xDB</code> = Alpha Code.</li>
  <li><b>Serviço <code>0xA9</code> (GMLAN DTC) e <code>0x19</code> (UDS DTC):</b> No GMW3110, <code>0xA9 0x81</code> costuma responder em frames UUDT dedicados (<code>0x5E8</code> para ECM, <code>0x541</code> para BCM, <code>0x543</code> para ABS, etc.).</li>
  <li><b>Serviço <code>0xAA</code> (DPID):</b> Streaming de pacotes de dados em alta frequência.</li>
  <li><b>Serviço <code>0x3E</code> (TesterPresent) e <code>0x20</code> (ReturnToNormal):</b> Controle de sessão diagnóstica.</li>
</ul>
"""
