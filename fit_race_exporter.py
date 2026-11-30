"""
fit_race_exporter.py — Generador nativo de archivos binarios Garmin .FIT (Protocolo 2.0)
en Python puro (sin dependencias externas) para AlphaX Race Planner (Ciclismo y Running).

Genera dos archivos complementarios estilo Best Bike Split para Garmin Edge / Forerunner / Fenix / Wahoo / Coros:
  1. FIT Course (`file_id.type = 6`):
     - Trazado GPS completo (`record` #20) con altimetría, velocidad, potencia objetivo y
       timestamps simulados del motor físico AlphaX -> activa el **Virtual Partner / Corredor Virtual**
       en tiempo real (muestra si vas adelantado o atrasado respecto al plan).
     - Alertas GPS emergentes (`course_point` #32) en cada cambio de segmento táctico
       (ej. "245-265W SUB", "4:10-4:20 SUB") + recordatorios opcionales de nutrición/geles.
  2. FIT Workout (`file_id.type = 5`):
     - Entrenamiento estructurado por **distancia** (`workout` #26 + `workout_step` #27),
       comprimido inteligentemente a <= 50 pasos (límite oficial de Garmin).
     - Alertas activas de rango en pantalla con pitido/vibración:
         * Ciclismo o Running Potencia (Stryd/Garmin): `target_type = power` (Vatios absolutos, offset +1000).
         * Running Ritmo (Pace): `target_type = speed` (m/s * 1000, rango rápido/lento).
"""

from __future__ import annotations

import hashlib
import math
import struct
import unicodedata
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


# ═════════════════════════════════════════════════════════════════════
#  CONSTANTES DEL PROTOCOLO GARMIN FIT (SDK Profile 21.133)
# ═════════════════════════════════════════════════════════════════════

FIT_EPOCH = datetime(1989, 12, 31, 0, 0, 0, tzinfo=timezone.utc)
DEG_TO_SEMICIRCLES = (2 ** 31) / 180.0
SEMICIRCLES_TO_DEG = 180.0 / (2 ** 31)

# Base types FIT (Little Endian: bit 0x80 para tipos multibyte)
BT_ENUM = 0x00       # 1B unsigned enum, invalid 0xFF
BT_UINT8 = 0x02      # 1B uint8, invalid 0xFF
BT_STRING = 0x07     # NB null-terminated UTF-8 string
BT_UINT16 = 0x84     # 2B uint16 LE, invalid 0xFFFF
BT_SINT32 = 0x85     # 4B sint32 LE, invalid 0x7FFFFFFF
BT_UINT32 = 0x86     # 4B uint32 LE, invalid 0xFFFFFFFF
BT_UINT32Z = 0x8C    # 4B uint32z LE, invalid 0x00000000

# Global Message Numbers
MESG_FILE_ID = 0
MESG_LAP = 19
MESG_RECORD = 20
MESG_EVENT = 21
MESG_WORKOUT = 26
MESG_WORKOUT_STEP = 27
MESG_COURSE = 31
MESG_COURSE_POINT = 32

# Enums FIT
FILE_TYPE_WORKOUT = 5
FILE_TYPE_COURSE = 6

MANUFACTURER_GARMIN = 1
GARMIN_PRODUCT_CONNECT = 65534

SPORT_RUNNING = 1
SPORT_CYCLING = 2

EVENT_TIMER = 0
EVENT_TYPE_START = 0
EVENT_TYPE_STOP_ALL = 4

# course_point enum (Garmin FIT SDK)
CP_GENERIC = 0
CP_SUMMIT = 1
CP_VALLEY = 2
CP_WATER = 3
CP_FOOD = 4
CP_DANGER = 5
CP_FOURTH_CAT = 10
CP_THIRD_CAT = 11
CP_SECOND_CAT = 12
CP_FIRST_CAT = 13
CP_HORS_CAT = 14

# workout_step enums
WKT_DUR_TIME = 0
WKT_DUR_DISTANCE = 1
WKT_TARGET_SPEED = 0
WKT_TARGET_OPEN = 2
WKT_TARGET_POWER = 4
INTENSITY_ACTIVE = 0
INTENSITY_RECOVERY = 4

# course_capabilities bitmask (processed|valid|time|distance|position|power|navigation)
COURSE_CAP_CYCLING = 0x00000001 | 0x00000002 | 0x00000004 | 0x00000008 | 0x00000010 | 0x00000040 | 0x00000400
COURSE_CAP_RUNNING = 0x00000001 | 0x00000002 | 0x00000004 | 0x00000008 | 0x00000010 | 0x00000400
WORKOUT_CAP_FITNESS = 0x00000020

# Tabla CRC-16 oficial Garmin FIT SDK
_FIT_CRC_TABLE = (
    0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
    0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400,
)


def fit_crc16(data: bytes) -> int:
    """Calcula el CRC-16 oficial del protocolo Garmin FIT."""
    crc = 0
    for byte in data:
        tmp = _FIT_CRC_TABLE[crc & 0x0F]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _FIT_CRC_TABLE[byte & 0x0F]
        tmp = _FIT_CRC_TABLE[crc & 0x0F]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _FIT_CRC_TABLE[(byte >> 4) & 0x0F]
    return crc & 0xFFFF


def _clean_ascii(text: str, max_len: int) -> str:
    """
    Convierte texto a ASCII limpio compatible con pantallas Garmin/Wahoo/Coros
    (elimina tildes/emojis para evitar símbolos rotos en el reloj).
    """
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", str(text))
    cleaned = "".join(ch for ch in norm if 32 <= ord(ch) <= 126)
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len].strip()


def _pack_fixed_string(text: str, byte_len: int) -> bytes:
    """Empaqueta un string ASCII de longitud fija terminado en NUL (byte_len incluye el NUL)."""
    clean = _clean_ascii(text, max(1, byte_len - 1)).encode("ascii", errors="ignore")
    if len(clean) >= byte_len:
        clean = clean[: byte_len - 1]
    return clean + b"\x00" * (byte_len - len(clean))


def _to_semicircles(deg: float) -> int:
    val = int(round(float(deg) * DEG_TO_SEMICIRCLES))
    return max(-2147483647, min(2147483647, val))


def _to_fit_timestamp(dt: Optional[datetime] = None) -> int:
    if dt is None:
        dt = datetime.now(timezone.utc)
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    secs = int(round((dt - FIT_EPOCH).total_seconds()))
    return max(1, min(0xFFFFFFFE, secs))


def _deterministic_serial(seed_text: str) -> int:
    digest = hashlib.sha256(seed_text.encode("utf-8", errors="ignore")).digest()
    val = struct.unpack("<I", digest[:4])[0]
    return max(1, val & 0x7FFFFFFF)


def _format_pace_mmss(sec_per_km: float) -> str:
    sec = max(120, min(1500, int(round(sec_per_km))))
    return f"{sec // 60}:{sec % 60:02d}"


def _format_hms_short(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


# ═════════════════════════════════════════════════════════════════════
#  ESCRITOR BINARIO FIT 2.0 LIGERO
# ═════════════════════════════════════════════════════════════════════

class _FitBinaryWriter:
    """Ensamblador binario FIT 2.0 (Little Endian) con definición de mensajes y CRC-16."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self._defs: Dict[int, List[Tuple[int, int, int]]] = {}

    def define(self, local_num: int, global_num: int, fields: List[Tuple[int, int, int]]) -> None:
        """
        Emite un Definition Message para `local_num` (0..15).
        `fields`: lista de tuplas (field_def_num, byte_size, base_type).
        """
        local_num &= 0x0F
        self._buf.append(0x40 | local_num)  # Normal Header: Definition bit = 1
        self._buf.append(0x00)              # Reserved
        self._buf.append(0x00)              # Architecture: 0 = Little Endian
        self._buf.extend(struct.pack("<H", global_num))
        self._buf.append(len(fields))
        for f_num, f_size, f_type in fields:
            self._buf.append(f_num & 0xFF)
            self._buf.append(f_size & 0xFF)
            self._buf.append(f_type & 0xFF)
        self._defs[local_num] = fields

    def write_data(self, local_num: int, values: List[object]) -> None:
        """Emite un Data Message con los valores exactos en el orden de su definición."""
        local_num &= 0x0F
        fields = self._defs[local_num]
        if len(values) != len(fields):
            raise ValueError(f"Número de valores ({len(values)}) != campos definidos ({len(fields)})")
        self._buf.append(local_num)  # Normal Header: Data message
        for (_, f_size, f_type), val in zip(fields, values):
            if f_type in (BT_ENUM, BT_UINT8):
                v = 0xFF if val is None else max(0, min(0xFF, int(val)))
                self._buf.append(v)
            elif f_type == BT_UINT16:
                v = 0xFFFF if val is None else max(0, min(0xFFFF, int(val)))
                self._buf.extend(struct.pack("<H", v))
            elif f_type == BT_SINT32:
                v = 0x7FFFFFFF if val is None else max(-2147483648, min(2147483647, int(val)))
                self._buf.extend(struct.pack("<i", v))
            elif f_type == BT_UINT32:
                v = 0xFFFFFFFF if val is None else max(0, min(0xFFFFFFFF, int(val)))
                self._buf.extend(struct.pack("<I", v))
            elif f_type == BT_UINT32Z:
                v = 0x00000000 if val is None else max(0, min(0xFFFFFFFF, int(val)))
                self._buf.extend(struct.pack("<I", v))
            elif f_type == BT_STRING:
                self._buf.extend(_pack_fixed_string(str(val or ""), f_size))
            else:
                raise ValueError(f"Base type FIT no soportado: {hex(f_type)}")

    def build(self) -> bytes:
        """Construye el archivo .FIT completo con cabecera de 14 bytes + header CRC + file CRC."""
        data_bytes = bytes(self._buf)
        header_no_crc = struct.pack(
            "<BBHI4s",
            14,             # header_size
            0x20,           # protocol_version 2.0
            2133,           # profile_version 21.33
            len(data_bytes),
            b".FIT",
        )
        header_crc = fit_crc16(header_no_crc)
        header = header_no_crc + struct.pack("<H", header_crc)
        body = header + data_bytes
        file_crc = fit_crc16(body)
        return body + struct.pack("<H", file_crc)


# ═════════════════════════════════════════════════════════════════════
#  NORMALIZACIÓN Y SEGMENTACIÓN TÁCTICA INTELIGENTE (ESTILO BBS)
# ═════════════════════════════════════════════════════════════════════

def _normalize_sim_segments(sim_segments: List[Dict]) -> List[Dict]:
    """
    Unifica el formato de segmentos provenientes de `race_strategy_engine` (ciclismo)
    y `running_strategy_engine` (running) en una estructura estándar.
    """
    norm: List[Dict] = []
    prev_dist_m = 0.0
    prev_cum_t = 0.0

    for sg in sim_segments or []:
        dist_end_m = float(sg.get("dist_end_km", 0.0)) * 1000.0
        if dist_end_m <= prev_dist_m + 0.5:
            continue
        length_m = dist_end_m - prev_dist_m
        cum_t = float(sg.get("cum_time_s", prev_cum_t))
        dt_s = float(sg.get("time_seg_s", sg.get("dt_s", max(0.1, cum_t - prev_cum_t))))
        if dt_s <= 0.05:
            dt_s = max(0.1, cum_t - prev_cum_t)
        speed_ms = float(sg.get("speed_ms", 0.0))
        if speed_ms <= 0.1:
            spd_kmh = float(sg.get("speed_kmh", 0.0))
            speed_ms = (spd_kmh / 3.6) if spd_kmh > 0.2 else (length_m / max(0.1, dt_s))

        norm.append({
            "dist_start_m": prev_dist_m,
            "dist_end_m": dist_end_m,
            "length_m": length_m,
            "lat": float(sg.get("lat", 0.0)),
            "lon": float(sg.get("lon", 0.0)),
            "ele_m": float(sg.get("ele_m", 0.0)),
            "grade_pct": float(sg.get("grade_pct", 0.0)),
            "power_w": float(sg.get("power_w", 0.0)),
            "speed_ms": max(0.5, speed_ms),
            "dt_s": dt_s,
            "cum_time_s": max(prev_cum_t + 0.05, cum_t),
            "headwind_kmh": float(sg.get("headwind_kmh", 0.0)),
        })
        prev_dist_m = dist_end_m
        prev_cum_t = norm[-1]["cum_time_s"]

    return norm


def _terrain_bucket(grade_pct: float, sport: str) -> str:
    if sport == "cycling":
        if grade_pct >= 4.5:
            return "climb_steep"
        if grade_pct >= 1.8:
            return "climb"
        if grade_pct <= -4.0:
            return "descent_steep"
        if grade_pct <= -1.8:
            return "descent"
        return "flat"
    else:
        if grade_pct >= 3.5:
            return "climb_steep"
        if grade_pct >= 1.3:
            return "climb"
        if grade_pct <= -3.5:
            return "descent_steep"
        if grade_pct <= -1.3:
            return "descent"
        return "flat"


def _terrain_short_es(bucket: str) -> Tuple[str, str, int]:
    """Retorna (etiqueta_corta_garmin, etiqueta_ui, course_point_type)."""
    mapping = {
        "climb_hc": ("HC", "🏔️ Puerto HC", CP_HORS_CAT),
        "climb_cat1": ("CAT1", "⛰️ Puerto 1ª Cat", CP_FIRST_CAT),
        "climb_cat2": ("CAT2", "⛰️ Puerto 2ª Cat", CP_SECOND_CAT),
        "climb_cat3": ("CAT3", "⛰️ Puerto 3ª Cat", CP_THIRD_CAT),
        "climb_cat4": ("CAT4", "⛰️ Puerto 4ª Cat", CP_FOURTH_CAT),
        "climb_steep": ("SUB+", "⛰️ Subida Larga", CP_FIRST_CAT),
        "climb": ("SUB", "↗️ Subida Sostenida", CP_SUMMIT),
        "flat": ("LLANO", "➡️ Llano / Rodador", CP_GENERIC),
        "descent": ("BAJ", "↘️ Bajada", CP_VALLEY),
        "descent_steep": ("DESC", "⬇️ Descenso Largo", CP_VALLEY),
    }
    return mapping.get(bucket, ("LLANO", "➡️ Llano / Rodador", CP_GENERIC))


def _auto_max_power_alerts(total_m: float, sport: str) -> int:
    """
    Calcula el tope inteligente de alertas de potencia/ritmo según la distancia:
      - Ciclismo (~90–115 km): máximo 10 alertas de potencia (escala suave en rutas >115 km).
      - Running: 5K->2, 10K->3, 21K->5, 42K->10 alertas de ritmo/potencia.
    Las alertas de nutrición/geles NO se ven afectadas por este límite (se mantienen todas).
    """
    total_km = max(1.0, total_m / 1000.0)
    if sport == "cycling":
        if total_km <= 115.0:
            return max(4, min(10, int(math.floor(total_km / 10.0)) + 1))
        return max(10, min(18, int(round(total_km / 10.0))))
    return max(2, min(10, int(math.ceil(total_km / 4.5))))


def _smooth_grades(norm: List[Dict], window_m: float) -> List[float]:
    """Calcula la pendiente suavizada en una ventana centrada de `window_m` metros."""
    n = len(norm)
    half_w = window_m * 0.5
    smoothed: List[float] = []
    left = 0
    right = 0
    for i in range(n):
        mid_m = 0.5 * (norm[i]["dist_start_m"] + norm[i]["dist_end_m"])
        while left < i and norm[left]["dist_end_m"] < mid_m - half_w:
            left += 1
        while right < n and norm[right]["dist_start_m"] <= mid_m + half_w:
            right += 1
        span_end = max(left + 1, right)
        tot_l = sum(norm[k]["length_m"] for k in range(left, span_end))
        if tot_l > 0.1:
            g_avg = sum(norm[k]["grade_pct"] * norm[k]["length_m"] for k in range(left, span_end)) / tot_l
        else:
            g_avg = norm[i]["grade_pct"]
        smoothed.append(g_avg)
    return smoothed


def _classify_cycling_climb(length_m: float, net_gain_m: float, avg_grade_pct: float) -> Optional[Tuple[str, int]]:
    """
    Clasifica un puerto de ciclismo según criterios estándar (Cat 4, Cat 3, Cat 2, Cat 1, HC).
    Retorna `(bucket, prioridad)` o `None` si es un repecho corto que debe absorberse en el llano.
    """
    if length_m < 1200.0 or net_gain_m < 80.0 or avg_grade_pct < 3.0:
        return None
    score = length_m * avg_grade_pct  # equivalente a ~100 * net_gain_m
    if score >= 80000.0 and avg_grade_pct >= 5.0:
        return ("climb_hc", 100)
    if score >= 64000.0 and avg_grade_pct >= 4.0:
        return ("climb_cat1", 90)
    if score >= 32000.0 and avg_grade_pct >= 3.5:
        return ("climb_cat2", 80)
    if score >= 16000.0 and avg_grade_pct >= 3.0:
        return ("climb_cat3", 70)
    if score >= 8000.0 and avg_grade_pct >= 3.0:
        return ("climb_cat4", 60)
    return None


def _detect_macro_blocks(
    norm: List[Dict],
    sport: str,
    target_metric: str,
    max_alerts: int,
) -> List[Tuple[List[Dict], str, int]]:
    """
    Segmentación macro minimalista estilo director deportivo:
      1. Detecta únicamente puertos categorizados (4ª, 3ª, 2ª, 1ª, HC en ciclismo; subidas largas en running)
         y descensos sostenidos largos.
      2. Ignora repechos cortos (quedan integrados en el tramo llano/rodador con potencia objetivo estable).
      3. Divide un tramo llano muy largo SOLO si existe un cambio sostenido real de potencia/viento (>= 6.5% en bici).
      4. Comprime por prioridad a <= `max_alerts` (ej. <= 10 alertas en ~100 km), protegiendo siempre los puertos grandes.
    Retorna lista de tuplas `(items, forced_bucket, priority)`.
    """
    n = len(norm)
    if n == 0:
        return []

    total_m = norm[-1]["dist_end_m"]
    is_cyc = sport == "cycling"
    smooth_w = 450.0 if is_cyc else 220.0
    sm_grade = _smooth_grades(norm, smooth_w)

    # Elevación estimada al inicio de cada segmento
    def _seg_start_ele(idx: int) -> float:
        if idx > 0:
            return norm[idx - 1]["ele_m"]
        return norm[0]["ele_m"] - (norm[0]["grade_pct"] / 100.0) * norm[0]["length_m"]

    claimed = [False] * n
    features: List[Tuple[int, int, str, int]] = []  # (start_idx, end_idx_inclusive, bucket, priority)

    # ── PASO 1: Detectar puertos sostenidos (Cat 4 / 3 / 2 / 1 / HC en bici; subidas largas en running) ──
    c_start_grade = 2.4 if is_cyc else 2.8
    c_min_len = 1200.0 if is_cyc else 500.0
    c_min_gain = 80.0 if is_cyc else (35.0 if total_m >= 30000.0 else 25.0)
    c_min_avg_g = 3.0
    c_max_gap_m = 650.0 if is_cyc else 250.0
    c_max_drop_m = 18.0 if is_cyc else 8.0

    i = 0
    while i < n:
        if sm_grade[i] < c_start_grade:
            i += 1
            continue

        # Extender la subida tolerando pequeños descansos internos
        j = i
        foot_ele = _seg_start_ele(i)
        peak_ele = norm[i]["ele_m"]
        peak_j = i
        gap_m = 0.0

        while j < n:
            e_cur = norm[j]["ele_m"]
            if e_cur > peak_ele:
                peak_ele = e_cur
                peak_j = j
                gap_m = 0.0
            elif sm_grade[j] >= 1.5:
                gap_m = 0.0
            else:
                gap_m += norm[j]["length_m"]
                if gap_m > c_max_gap_m or (peak_ele - e_cur) > c_max_drop_m:
                    break
            j += 1

        # Recortar inicio hacia el pie real del puerto (punto más bajo antes de empezar a subir)
        start_i = i
        min_e = _seg_start_ele(i)
        for k in range(i, peak_j + 1):
            ek = _seg_start_ele(k)
            if ek < min_e:
                min_e = ek
                start_i = k
            elif norm[k]["ele_m"] > min_e + 12.0:
                break

        end_j = peak_j
        foot_ele = _seg_start_ele(start_i)
        climb_len = norm[end_j]["dist_end_m"] - norm[start_i]["dist_start_m"]
        net_gain = max(0.0, norm[end_j]["ele_m"] - foot_ele)
        avg_g = (net_gain / max(1.0, climb_len)) * 100.0

        classified = None
        if is_cyc:
            classified = _classify_cycling_climb(climb_len, net_gain, avg_g)
        else:
            if climb_len >= c_min_len and net_gain >= c_min_gain and avg_g >= c_min_avg_g:
                if net_gain >= 60.0 and avg_g >= 4.0:
                    classified = ("climb_steep", 85)
                else:
                    classified = ("climb", 70)

        if classified is not None:
            bkt, prio = classified
            features.append((start_i, end_j, bkt, prio))
            for k in range(start_i, end_j + 1):
                claimed[k] = True
            i = end_j + 1
        else:
            # Repecho corto: ignorar para que se absorba en el tramo llano/rodador
            i = max(i + 1, end_j + 1)

    # ── PASO 2: Detectar descensos sostenidos largos (fuera de los puertos) ──
    d_start_grade = -2.8
    d_min_len = 2500.0 if is_cyc else 800.0
    d_min_drop = 100.0 if is_cyc else 35.0
    d_max_avg_g = -3.5
    d_max_gap_m = 600.0 if is_cyc else 250.0
    d_max_rise_m = 18.0 if is_cyc else 8.0

    i = 0
    while i < n:
        if claimed[i] or sm_grade[i] > d_start_grade:
            i += 1
            continue

        j = i
        valley_ele = norm[i]["ele_m"]
        valley_j = i
        gap_m = 0.0

        while j < n and not claimed[j]:
            e_cur = norm[j]["ele_m"]
            if e_cur < valley_ele:
                valley_ele = e_cur
                valley_j = j
                gap_m = 0.0
            elif sm_grade[j] <= -1.5:
                gap_m = 0.0
            else:
                gap_m += norm[j]["length_m"]
                if gap_m > d_max_gap_m or (e_cur - valley_ele) > d_max_rise_m:
                    break
            j += 1

        start_i = i
        top_ele = _seg_start_ele(start_i)
        end_j = valley_j
        desc_len = norm[end_j]["dist_end_m"] - norm[start_i]["dist_start_m"]
        net_drop = max(0.0, top_ele - norm[end_j]["ele_m"])
        avg_g = -(net_drop / max(1.0, desc_len)) * 100.0

        if desc_len >= d_min_len and net_drop >= d_min_drop and avg_g <= d_max_avg_g:
            features.append((start_i, end_j, "descent_steep", 40))
            for k in range(start_i, end_j + 1):
                claimed[k] = True
            i = end_j + 1
        else:
            i = max(i + 1, end_j + 1)

    features.sort(key=lambda x: x[0])

    # ── PASO 3: Rellenar los tramos restantes como macro-bloques LLANO / RODADOR ──
    raw_blocks: List[Tuple[List[Dict], str, int]] = []
    cursor = 0
    for s_idx, e_idx, bkt, prio in features:
        if s_idx > cursor:
            raw_blocks.append((norm[cursor:s_idx], "flat", 10))
        raw_blocks.append((norm[s_idx : e_idx + 1], bkt, prio))
        cursor = e_idx + 1
    if cursor < n:
        raw_blocks.append((norm[cursor:n], "flat", 10))

    # Absorber micro-brechas llanas demasiado cortas entre dos eventos grandes (ej. <1.5 km en bici)
    min_flat_gap_m = 1500.0 if is_cyc else 400.0
    i = 0
    while i < len(raw_blocks) and len(raw_blocks) > 1:
        items_i, bkt_i, prio_i = raw_blocks[i]
        len_i = items_i[-1]["dist_end_m"] - items_i[0]["dist_start_m"]
        if bkt_i == "flat" and len_i < min_flat_gap_m:
            if i == 0:
                nxt_it, nxt_b, nxt_p = raw_blocks[1]
                raw_blocks[1] = (items_i + nxt_it, nxt_b, nxt_p)
                raw_blocks.pop(0)
                continue
            elif i == len(raw_blocks) - 1:
                prv_it, prv_b, prv_p = raw_blocks[-2]
                raw_blocks[-2] = (prv_it + items_i, prv_b, prv_p)
                raw_blocks.pop()
                continue
            else:
                # Absorber en el vecino de menor prioridad (ej. descenso antes que puerto Cat 1)
                _, lb, lp = raw_blocks[i - 1]
                _, rb, rp = raw_blocks[i + 1]
                if lp <= rp:
                    raw_blocks[i - 1] = (raw_blocks[i - 1][0] + items_i, lb, lp)
                else:
                    raw_blocks[i + 1] = (items_i + raw_blocks[i + 1][0], rb, rp)
                raw_blocks.pop(i)
                continue
        i += 1

    # ── PASO 4: Dividir un tramo LLANO muy largo SOLO si hay un cambio sostenido real de intensidad/viento ──
    def _metric_val(g: List[Dict]) -> float:
        t_s = max(0.1, sum(x["dt_s"] for x in g))
        if target_metric == "power":
            return sum(x["power_w"] * x["dt_s"] for x in g) / t_s
        return (g[-1]["dist_end_m"] - g[0]["dist_start_m"]) / t_s

    min_subflat_m = 12000.0 if is_cyc else 4000.0
    min_split_flat_m = min_subflat_m * 2.0
    rel_shift_thr = 0.065 if target_metric == "power" else 0.045

    def _maybe_split_flat(items: List[Dict], depth: int = 0) -> List[List[Dict]]:
        span_m = items[-1]["dist_end_m"] - items[0]["dist_start_m"]
        if depth >= 2 or span_m < min_split_flat_m or len(items) < 6:
            return [items]

        # Precomputar sumas acumuladas ponderadas por tiempo para evaluar cada posible punto de corte
        m = len(items)
        cum_t = [0.0] * (m + 1)
        cum_v = [0.0] * (m + 1)
        for k, sg in enumerate(items):
            dt = sg["dt_s"]
            cum_t[k + 1] = cum_t[k] + dt
            val_k = sg["power_w"] * dt if target_metric == "power" else sg["length_m"]
            cum_v[k + 1] = cum_v[k] + val_k

        d0 = items[0]["dist_start_m"]
        d_end = items[-1]["dist_end_m"]
        best_k = -1
        best_rel = 0.0

        for k in range(2, m - 2):
            cut_m = items[k - 1]["dist_end_m"]
            if (cut_m - d0) < min_subflat_m or (d_end - cut_m) < min_subflat_m:
                continue
            m_left = cum_v[k] / max(0.1, cum_t[k])
            m_right = (cum_v[m] - cum_v[k]) / max(0.1, cum_t[m] - cum_t[k])
            rel = abs(m_left - m_right) / max(1.0 if target_metric == "power" else 0.5, 0.5 * (m_left + m_right))
            if rel > best_rel:
                best_rel = rel
                best_k = k

        if best_k > 0 and best_rel >= rel_shift_thr:
            left_parts = _maybe_split_flat(items[:best_k], depth + 1)
            right_parts = _maybe_split_flat(items[best_k:], depth + 1)
            return left_parts + right_parts
        return [items]

    macro_blocks: List[Tuple[List[Dict], str, int]] = []
    for items_b, bkt_b, prio_b in raw_blocks:
        if bkt_b == "flat":
            for sub_it in _maybe_split_flat(items_b, 0):
                macro_blocks.append((sub_it, "flat", 10))
        else:
            macro_blocks.append((items_b, bkt_b, prio_b))

    # ── PASO 5: Garantizar tope de alertas (<= max_alerts) priorizando puertos categorizados ──
    while len(macro_blocks) > max_alerts:
        best_i = 0
        best_cost = float("inf")
        metrics = [_metric_val(b[0]) for b in macro_blocks]
        for k in range(len(macro_blocks) - 1):
            it1, b1, p1 = macro_blocks[k]
            it2, b2, p2 = macro_blocks[k + 1]
            rel_diff = abs(metrics[k] - metrics[k + 1]) / max(1.0 if target_metric == "power" else 0.5, 0.5 * (metrics[k] + metrics[k + 1]))
            # Proteger fuertemente los puertos categorizados (Cat 4..HC) frente a tramos llanos
            if b1 == "flat" and b2 == "flat":
                prio_pen = 0.5
            else:
                prio_pen = 1.0 + (min(p1, p2) / 20.0) + (max(p1, p2) / 80.0)
            len_pen = 1.0 + ((it1[-1]["dist_end_m"] - it1[0]["dist_start_m"] + it2[-1]["dist_end_m"] - it2[0]["dist_start_m"]) / max(1000.0, total_m)) * 0.25
            cost = (rel_diff + 0.03) * prio_pen * len_pen
            if cost < best_cost:
                best_cost = cost
                best_i = k

        it1, b1, p1 = macro_blocks[best_i]
        it2, b2, p2 = macro_blocks[best_i + 1]
        merged_items = it1 + it2
        # Conservar la etiqueta del bloque dominante (si uno es puerto grande, o flat si ambos son flat)
        if p1 >= p2:
            dom_b, dom_p = b1, p1
        else:
            dom_b, dom_p = b2, p2
        # Si se absorbió un bloque pequeño de baja categoría dentro de un llano mucho más largo, dejar como LLANO
        len1 = it1[-1]["dist_end_m"] - it1[0]["dist_start_m"]
        len2 = it2[-1]["dist_end_m"] - it2[0]["dist_start_m"]
        if b1 == "flat" and p2 <= 60 and len1 > len2 * 2.2:
            dom_b, dom_p = "flat", 10
        elif b2 == "flat" and p1 <= 60 and len2 > len1 * 2.2:
            dom_b, dom_p = "flat", 10
        macro_blocks[best_i] = (merged_items, dom_b, dom_p)
        macro_blocks.pop(best_i + 1)

    return macro_blocks


def _summarize_block(
    items: List[Dict],
    sport: str,
    target_metric: str,
    ref_threshold_w: float,
    tolerance_pct: float,
    pace_tol_sec: float,
    idx: int,
    forced_bucket: Optional[str] = None,
) -> Dict:
    """Agrega una lista de micro-segmentos en un bloque táctico completo para el dispositivo."""
    d_start_m = items[0]["dist_start_m"]
    d_end_m = items[-1]["dist_end_m"]
    length_m = max(10.0, d_end_m - d_start_m)
    tot_t = max(0.1, sum(x["dt_s"] for x in items))
    cum_t_start = max(0.0, items[0]["cum_time_s"] - items[0]["dt_s"])
    cum_t_end = items[-1]["cum_time_s"]

    avg_power_w = sum(x["power_w"] * x["dt_s"] for x in items) / tot_t
    avg_speed_ms = length_m / tot_t
    avg_grade_pct = sum(x["grade_pct"] * x["length_m"] for x in items) / length_m
    avg_hw_kmh = sum(x["headwind_kmh"] * x["length_m"] for x in items) / length_m
    pace_sec_km = 1000.0 / max(0.5, avg_speed_ms)

    bucket = forced_bucket if forced_bucket else _terrain_bucket(avg_grade_pct, sport)
    short_tag, ui_terrain, cp_type = _terrain_short_es(bucket)

    # Detectar si es bajada muy pronunciada de ahorro energético en ciclismo
    is_coast_descent = (
        sport == "cycling"
        and avg_grade_pct <= -3.5
        and ref_threshold_w > 0
        and avg_power_w < ref_threshold_w * 0.55
    )

    # Calcular bandas de alerta para Workout
    tol_frac = max(0.02, min(0.15, float(tolerance_pct) / 100.0))
    if is_coast_descent:
        p_low = 0
        p_high = max(80, int(round(avg_power_w * 1.25)))
        intensity = INTENSITY_RECOVERY
    else:
        min_band_w = 10.0 if sport == "cycling" else 6.0
        half_w = max(min_band_w, avg_power_w * tol_frac)
        p_low = max(10, int(round(avg_power_w - half_w)))
        p_high = max(p_low + 5, int(round(avg_power_w + half_w)))
        intensity = INTENSITY_ACTIVE

    # Rango de ritmo / velocidad (nota: ritmo más LENTO = velocidad MÁS BAJA = speed_low)
    half_pace_s = max(3.0, min(25.0, float(pace_tol_sec)))
    pace_fast_s = max(120.0, pace_sec_km - half_pace_s)
    pace_slow_s = min(1200.0, pace_sec_km + half_pace_s)
    speed_low_ms = 1000.0 / pace_slow_s
    speed_high_ms = 1000.0 / pace_fast_s

    pct_thr = (avg_power_w / max(50.0, ref_threshold_w)) * 100.0 if ref_threshold_w > 0 else 0.0

    # Textos concisos optimizados para pantallas Garmin Edge / Forerunner / Fenix
    if target_metric == "power":
        if is_coast_descent:
            cp_label = _clean_ascii(f"AERO <{p_high}W {short_tag}", 15)
            target_ui = f"0–{p_high} W (Ahorro)"
        else:
            cp_label = _clean_ascii(f"{p_low}-{p_high}W {short_tag}", 15)
            target_ui = f"{p_low}–{p_high} W ({int(round(avg_power_w))}W)"
        step_name = _clean_ascii(f"S{idx} {short_tag} {int(round(avg_power_w))}W", 22)
        notes = _clean_ascii(
            f"Km {d_start_m/1000:.1f}-{d_end_m/1000:.1f} | {short_tag} {avg_grade_pct:+.1f}% | "
            f"Obj {p_low}-{p_high}W ({pct_thr:.0f}%) | {avg_speed_ms*3.6:.1f} km/h",
            78,
        )
    else:
        p_fast_str = _format_pace_mmss(pace_fast_s)
        p_slow_str = _format_pace_mmss(pace_slow_s)
        p_mid_str = _format_pace_mmss(pace_sec_km)
        cp_label = _clean_ascii(f"{p_mid_str} {short_tag}", 15)
        target_ui = f"{p_fast_str}–{p_slow_str} /km ({p_mid_str})"
        step_name = _clean_ascii(f"S{idx} {short_tag} {p_mid_str}/k", 22)
        notes = _clean_ascii(
            f"Km {d_start_m/1000:.1f}-{d_end_m/1000:.1f} | {short_tag} {avg_grade_pct:+.1f}% | "
            f"Ritmo {p_fast_str}-{p_slow_str}/km | {int(round(avg_power_w))}W",
            78,
        )

    return {
        "index": idx,
        "dist_start_m": d_start_m,
        "dist_end_m": d_end_m,
        "length_m": length_m,
        "start_lat": items[0]["lat"],
        "start_lon": items[0]["lon"],
        "start_ele_m": items[0]["ele_m"],
        "cum_time_start_s": cum_t_start,
        "cum_time_end_s": cum_t_end,
        "duration_s": tot_t,
        "avg_grade_pct": round(avg_grade_pct, 1),
        "avg_headwind_kmh": round(avg_hw_kmh, 1),
        "avg_power_w": round(avg_power_w, 1),
        "pct_threshold": round(pct_thr, 1),
        "power_low_w": p_low,
        "power_high_w": p_high,
        "avg_speed_ms": avg_speed_ms,
        "speed_low_ms": speed_low_ms,
        "speed_high_ms": speed_high_ms,
        "pace_sec_km": pace_sec_km,
        "pace_fast_str": _format_pace_mmss(pace_fast_s),
        "pace_slow_str": _format_pace_mmss(pace_slow_s),
        "bucket": bucket,
        "short_tag": short_tag,
        "ui_terrain": ui_terrain,
        "cp_type": cp_type,
        "cp_label": cp_label,
        "step_name": step_name,
        "notes": notes,
        "target_ui": target_ui,
        "intensity": intensity,
    }


def build_device_segments(
    sim_segments: List[Dict],
    sport: str = "cycling",
    target_metric: str = "power",
    ref_threshold_w: float = 250.0,
    mode: str = "terrain",
    fixed_split_km: float = 10.0,
    max_steps: Optional[int] = None,
    tolerance_pct: float = 5.0,
    pace_tol_sec: float = 5.0,
) -> List[Dict]:
    """
    Construye bloques tácticos de carrera optimizados para relojes y ciclocomputadores Garmin:
      - `mode="terrain"`: Mínimas alertas inteligentes — segmenta únicamente puertos categorizados
        (4ª, 3ª, 2ª, 1ª, HC en ciclismo; subidas largas en running), descensos largos y grandes tramos
        llanos/rodadores, absorbiendo repechos cortos (<= 10 alertas de potencia en ~100 km).
      - `mode="splits"`: Agrupa por distancia fija (`fixed_split_km`), ajustando el paso si supera `max_steps`.
    """
    norm = _normalize_sim_segments(sim_segments)
    if not norm:
        return []

    total_m = norm[-1]["dist_end_m"]
    if max_steps is None:
        eff_max = _auto_max_power_alerts(total_m, sport) if mode == "terrain" else 45
    else:
        eff_max = max(2, min(64, int(max_steps)))

    if mode == "splits":
        groups: List[List[Dict]] = []
        step_m = max(500.0, float(fixed_split_km) * 1000.0)
        if total_m / step_m > eff_max:
            step_m = math.ceil((total_m / eff_max) / 100.0) * 100.0
        cur: List[Dict] = []
        next_mark = step_m
        for sg in norm:
            cur.append(sg)
            if sg["dist_end_m"] >= next_mark - 15.0:
                groups.append(cur)
                cur = []
                next_mark += step_m
        if cur:
            if groups and (cur[-1]["dist_end_m"] - cur[0]["dist_start_m"]) < max(150.0, step_m * 0.2):
                groups[-1].extend(cur)
            else:
                groups.append(cur)

        return [
            _summarize_block(
                items=grp,
                sport=sport,
                target_metric=target_metric,
                ref_threshold_w=ref_threshold_w,
                tolerance_pct=tolerance_pct,
                pace_tol_sec=pace_tol_sec,
                idx=i + 1,
            )
            for i, grp in enumerate(groups)
        ]

    # Modo Inteligente Minimalista: Solo puertos categorizados + descensos sostenidos + macro llanos
    macro_blocks = _detect_macro_blocks(
        norm=norm,
        sport=sport,
        target_metric=target_metric,
        max_alerts=eff_max,
    )
    return [
        _summarize_block(
            items=grp,
            sport=sport,
            target_metric=target_metric,
            ref_threshold_w=ref_threshold_w,
            tolerance_pct=tolerance_pct,
            pace_tol_sec=pace_tol_sec,
            idx=i + 1,
            forced_bucket=forced_bkt,
        )
        for i, (grp, forced_bkt, _prio) in enumerate(macro_blocks)
    ]


# ═════════════════════════════════════════════════════════════════════
#  1) GENERADOR FIT COURSE (TRAYECTO GPS + VIRTUAL PARTNER + ALERTAS)
# ═════════════════════════════════════════════════════════════════════

def _build_nutrition_course_points(
    norm_segs: List[Dict],
    sport: str,
    nutrition: Optional[Dict],
    start_ts: int,
) -> List[Dict]:
    """Construye Course Points de nutrición/geles posicionados en las coordenadas GPS exactas."""
    pts: List[Dict] = []
    if not norm_segs or not nutrition:
        return pts

    def _find_seg_at_km(target_km: float) -> Optional[Dict]:
        target_m = target_km * 1000.0
        for sg in norm_segs:
            if sg["dist_end_m"] >= target_m:
                return sg
        return norm_segs[-1]

    def _find_seg_at_time(target_s: float) -> Optional[Dict]:
        for sg in norm_segs:
            if sg["cum_time_s"] >= target_s:
                return sg
        return None

    if sport == "running" and nutrition.get("gel_schedule"):
        # Mantener TODAS las alertas de geles/nutrición del plan (sin recorte)
        for g in nutrition["gel_schedule"]:
            km = float(g.get("km", 0.0))
            sg = _find_seg_at_km(km)
            if not sg:
                continue
            cho_g = int(round(float(g.get("cho_g", 25))))
            pts.append({
                "timestamp": start_ts + int(round(sg["cum_time_s"])),
                "lat": sg["lat"],
                "lon": sg["lon"],
                "distance_m": sg["dist_end_m"],
                "cp_type": CP_FOOD,
                "name": _clean_ascii(f"GEL #{g.get('gel_num', 1)} {cho_g}g", 15),
            })
    elif sport == "cycling":
        total_s = norm_segs[-1]["cum_time_s"]
        cho_h = int(round(float(nutrition.get("cho_g_per_h", 70))))
        if total_s >= 2700.0:  # >= 45 min
            interval_s = 1800.0 if total_s <= 18000.0 else 2400.0  # cada 30 min (o 40 min en >5h)
            cho_dose = int(round(cho_h * (interval_s / 3600.0)))
            t_mark = interval_s
            n_idx = 1
            # Mantener TODAS las alertas de alimentación de la ruta (hasta 30 tomas en ultra distancia)
            while t_mark <= total_s - 600.0 and n_idx <= 30:
                sg = _find_seg_at_time(t_mark)
                if sg:
                    pts.append({
                        "timestamp": start_ts + int(round(sg["cum_time_s"])),
                        "lat": sg["lat"],
                        "lon": sg["lon"],
                        "distance_m": sg["dist_end_m"],
                        "cp_type": CP_FOOD,
                        "name": _clean_ascii(f"NUTRI {cho_dose}g #{n_idx}", 15),
                    })
                t_mark += interval_s
                n_idx += 1

    return pts


def generate_fit_course_bytes(
    course_name: str,
    sim_segments: List[Dict],
    device_blocks: List[Dict],
    sport: str = "cycling",
    nutrition: Optional[Dict] = None,
    include_nutrition_alerts: bool = True,
    start_dt: Optional[datetime] = None,
) -> bytes:
    """
    Genera un archivo binario `.FIT` tipo **Course** (`file_id.type = 6`) compatible con
    Garmin Edge, Forerunner, Fenix, Epix, Wahoo ELEMNT y Coros:
      - Trazado GPS + elevación + velocidad + potencia + timestamps simulados (**Virtual Partner**).
      - **Course Points** en cada bloque táctico de intensidad y puntos de nutrición/geles.
    """
    norm = _normalize_sim_segments(sim_segments)
    if len(norm) < 2:
        raise ValueError("Se requieren al menos 2 segmentos GPS para generar un archivo FIT Course.")

    sport_enum = SPORT_CYCLING if sport == "cycling" else SPORT_RUNNING
    caps = COURSE_CAP_CYCLING if sport == "cycling" else COURSE_CAP_RUNNING
    start_ts = _to_fit_timestamp(start_dt)

    # Remuestreo suave solo si hubiera excesivos puntos (>2500) para mantener el archivo ágil en relojes
    track_pts = norm
    if len(track_pts) > 2500:
        stride = max(1, int(math.ceil(len(track_pts) / 2500.0)))
        sampled = track_pts[::stride]
        if sampled[-1] is not track_pts[-1]:
            sampled.append(track_pts[-1])
        track_pts = sampled

    total_dist_m = track_pts[-1]["dist_end_m"]
    total_time_s = max(1.0, track_pts[-1]["cum_time_s"])
    avg_speed_ms = total_dist_m / total_time_s

    total_ascent = 0.0
    total_descent = 0.0
    for i in range(1, len(track_pts)):
        de = track_pts[i]["ele_m"] - track_pts[i - 1]["ele_m"]
        if de > 0:
            total_ascent += de
        else:
            total_descent += abs(de)

    end_ts = start_ts + int(round(total_time_s))
    clean_name = _clean_ascii(course_name or "AlphaX Race Plan", 31) or "AlphaX Race Plan"

    w = _FitBinaryWriter()

    # 1. file_id (local 0, global 0)
    w.define(0, MESG_FILE_ID, [
        (0, 1, BT_ENUM),      # type = 6 (course)
        (1, 2, BT_UINT16),    # manufacturer
        (2, 2, BT_UINT16),    # product
        (3, 4, BT_UINT32Z),   # serial_number
        (4, 4, BT_UINT32),    # time_created
    ])
    w.write_data(0, [
        FILE_TYPE_COURSE,
        MANUFACTURER_GARMIN,
        GARMIN_PRODUCT_CONNECT,
        _deterministic_serial(f"course:{clean_name}:{total_dist_m:.0f}"),
        start_ts,
    ])

    # 2. course (local 1, global 31)
    w.define(1, MESG_COURSE, [
        (4, 1, BT_ENUM),      # sport
        (5, 32, BT_STRING),   # name (fixed 32 bytes)
        (6, 4, BT_UINT32Z),   # capabilities
    ])
    w.write_data(1, [sport_enum, clean_name, caps])

    # 3. lap (local 2, global 19)
    w.define(2, MESG_LAP, [
        (253, 4, BT_UINT32),  # timestamp (end)
        (2, 4, BT_UINT32),    # start_time
        (3, 4, BT_SINT32),    # start_position_lat
        (4, 4, BT_SINT32),    # start_position_long
        (5, 4, BT_SINT32),    # end_position_lat
        (6, 4, BT_SINT32),    # end_position_long
        (7, 4, BT_UINT32),    # total_elapsed_time (ms)
        (8, 4, BT_UINT32),    # total_timer_time (ms)
        (9, 4, BT_UINT32),    # total_distance (cm)
        (13, 2, BT_UINT16),   # avg_speed (mm/s)
        (21, 2, BT_UINT16),   # total_ascent (m)
        (22, 2, BT_UINT16),   # total_descent (m)
    ])
    w.write_data(2, [
        end_ts,
        start_ts,
        _to_semicircles(track_pts[0]["lat"]),
        _to_semicircles(track_pts[0]["lon"]),
        _to_semicircles(track_pts[-1]["lat"]),
        _to_semicircles(track_pts[-1]["lon"]),
        int(round(total_time_s * 1000.0)),
        int(round(total_time_s * 1000.0)),
        int(round(total_dist_m * 100.0)),
        min(65534, int(round(avg_speed_ms * 1000.0))),
        min(65534, int(round(total_ascent))),
        min(65534, int(round(total_descent))),
    ])

    # 4. event (local 3, global 21) — Timer Start
    w.define(3, MESG_EVENT, [
        (253, 4, BT_UINT32),  # timestamp
        (0, 1, BT_ENUM),      # event = timer (0)
        (1, 1, BT_ENUM),      # event_type = start (0) / stop_all (4)
        (4, 1, BT_UINT8),     # event_group = 0
    ])
    w.write_data(3, [start_ts, EVENT_TIMER, EVENT_TYPE_START, 0])

    # 5. record (local 4, global 20) — Track points con Virtual Partner timestamps
    w.define(4, MESG_RECORD, [
        (253, 4, BT_UINT32),  # timestamp
        (0, 4, BT_SINT32),    # position_lat
        (1, 4, BT_SINT32),    # position_long
        (2, 2, BT_UINT16),    # altitude ((ele + 500) * 5)
        (5, 4, BT_UINT32),    # distance (m * 100)
        (6, 2, BT_UINT16),    # speed (m/s * 1000)
        (7, 2, BT_UINT16),    # power (W)
        (73, 4, BT_UINT32),   # enhanced_speed (m/s * 1000)
        (78, 4, BT_UINT32),   # enhanced_altitude ((ele + 500) * 5)
    ])

    # Emitir punto inicial en distancia 0 y tiempo start_ts
    first = track_pts[0]
    ele0_raw = max(0, int(round((first["ele_m"] + 500.0) * 5.0)))
    spd0_raw = max(0, int(round(first["speed_ms"] * 1000.0)))
    pwr0_raw = max(0, min(65534, int(round(first["power_w"]))))
    w.write_data(4, [
        start_ts,
        _to_semicircles(first["lat"]),
        _to_semicircles(first["lon"]),
        min(65534, ele0_raw),
        0,
        min(65534, spd0_raw),
        pwr0_raw,
        spd0_raw,
        ele0_raw,
    ])

    last_ts = start_ts
    for idx_pt, sg in enumerate(track_pts):
        ts = start_ts + int(round(sg["cum_time_s"]))
        if ts < last_ts:
            ts = last_ts
        if idx_pt == len(track_pts) - 1 and ts < end_ts:
            ts = end_ts
        last_ts = ts
        ele_raw = max(0, int(round((sg["ele_m"] + 500.0) * 5.0)))
        spd_raw = max(0, int(round(sg["speed_ms"] * 1000.0)))
        pwr_raw = max(0, min(65534, int(round(sg["power_w"]))))
        w.write_data(4, [
            ts,
            _to_semicircles(sg["lat"]),
            _to_semicircles(sg["lon"]),
            min(65534, ele_raw),
            int(round(sg["dist_end_m"] * 100.0)),
            min(65534, spd_raw),
            pwr_raw,
            spd_raw,
            ele_raw,
        ])

    # 6. event — Timer Stop (inmediatamente tras el último record para orden cronológico estricto)
    w.write_data(3, [max(end_ts, last_ts), EVENT_TIMER, EVENT_TYPE_STOP_ALL, 0])

    # 7. course_point (local 5, global 32) — Alertas GPS por segmento + Nutrición (pantalla Up Ahead)
    cp_list: List[Dict] = []
    for blk in device_blocks:
        cp_list.append({
            "timestamp": start_ts + int(round(blk["cum_time_start_s"])),
            "lat": blk["start_lat"],
            "lon": blk["start_lon"],
            "distance_m": blk["dist_start_m"],
            "cp_type": blk["cp_type"],
            "name": blk["cp_label"],
        })

    if include_nutrition_alerts:
        cp_list.extend(_build_nutrition_course_points(norm, sport, nutrition, start_ts))

    # Ordenar course_points por distancia ascendente (requisito estricto de Garmin Edge/Forerunner)
    cp_list.sort(key=lambda c: (c["distance_m"], c["timestamp"]))
    # Garmin tolera hasta ~200 course points; con <=10-18 alertas de potencia + todas las de nutrición nunca se recorta nutrición
    cp_list = cp_list[:150]

    if cp_list:
        w.define(5, MESG_COURSE_POINT, [
            (254, 2, BT_UINT16),  # message_index
            (1, 4, BT_UINT32),    # timestamp
            (2, 4, BT_SINT32),    # position_lat
            (3, 4, BT_SINT32),    # position_long
            (4, 4, BT_UINT32),    # distance (m * 100)
            (5, 1, BT_ENUM),      # type (course_point enum)
            (6, 16, BT_STRING),   # name (15 chars + NUL, tamaño óptimo pantalla Garmin)
        ])
        for idx_cp, cp in enumerate(cp_list):
            w.write_data(5, [
                idx_cp,
                cp["timestamp"],
                _to_semicircles(cp["lat"]),
                _to_semicircles(cp["lon"]),
                int(round(max(0.0, cp["distance_m"]) * 100.0)),
                cp["cp_type"],
                cp["name"],
            ])

    return w.build()


# ═════════════════════════════════════════════════════════════════════
#  2) GENERADOR FIT WORKOUT (PLAN ESTRUCTURADO POR DISTANCIA - BBS)
# ═════════════════════════════════════════════════════════════════════

def generate_fit_workout_bytes(
    workout_name: str,
    device_blocks: List[Dict],
    sport: str = "cycling",
    target_metric: str = "power",
    start_dt: Optional[datetime] = None,
) -> bytes:
    """
    Genera un archivo binario `.FIT` tipo **Workout** (`file_id.type = 5`) estructurado por
    **distancia** con alertas activas de rango de Potencia (W) o Ritmo (min/km -> m/s),
    idéntico al formato que exporta Best Bike Split para Garmin (`GARMIN/NewFiles`).
    """
    if not device_blocks:
        raise ValueError("No hay segmentos para generar el archivo FIT Workout.")

    steps = device_blocks[:50]  # Límite estricto de Garmin: máx. 50 pasos
    sport_enum = SPORT_CYCLING if sport == "cycling" else SPORT_RUNNING
    created_ts = _to_fit_timestamp(start_dt)
    clean_name = _clean_ascii(workout_name or "AlphaX Pacing Plan", 31) or "AlphaX Pacing Plan"

    w = _FitBinaryWriter()

    # 1. file_id (local 0, global 0)
    w.define(0, MESG_FILE_ID, [
        (0, 1, BT_ENUM),      # type = 5 (workout)
        (1, 2, BT_UINT16),    # manufacturer
        (2, 2, BT_UINT16),    # product
        (3, 4, BT_UINT32Z),   # serial_number
        (4, 4, BT_UINT32),    # time_created
    ])
    w.write_data(0, [
        FILE_TYPE_WORKOUT,
        MANUFACTURER_GARMIN,
        GARMIN_PRODUCT_CONNECT,
        _deterministic_serial(f"workout:{clean_name}:{len(steps)}"),
        created_ts,
    ])

    # 2. workout (local 1, global 26)
    w.define(1, MESG_WORKOUT, [
        (4, 1, BT_ENUM),      # sport
        (5, 4, BT_UINT32Z),   # capabilities
        (6, 2, BT_UINT16),    # num_valid_steps
        (8, 32, BT_STRING),   # wkt_name
    ])
    w.write_data(1, [
        sport_enum,
        WORKOUT_CAP_FITNESS,
        len(steps),
        clean_name,
    ])

    # 3. workout_step (local 2, global 27)
    w.define(2, MESG_WORKOUT_STEP, [
        (254, 2, BT_UINT16),  # message_index
        (0, 24, BT_STRING),   # wkt_step_name
        (1, 1, BT_ENUM),      # duration_type = 1 (distance)
        (2, 4, BT_UINT32),    # duration_value (cm = m * 100)
        (3, 1, BT_ENUM),      # target_type = 4 (power) | 0 (speed)
        (4, 4, BT_UINT32),    # target_value = 0 (custom range)
        (5, 4, BT_UINT32),    # custom_target_value_low
        (6, 4, BT_UINT32),    # custom_target_value_high
        (7, 1, BT_ENUM),      # intensity = active (0) / recovery (4)
        (8, 80, BT_STRING),   # notes
    ])

    for i, blk in enumerate(steps):
        dist_cm = max(1000, int(round(blk["length_m"] * 100.0)))  # mínimo 10 m (1000 cm)
        if target_metric == "power":
            t_type = WKT_TARGET_POWER
            # Garmin FIT SDK: Vatios absolutos llevan offset +1000 (0..1000 es %FTP)
            t_low = int(round(max(0, blk["power_low_w"]))) + 1000
            t_high = int(round(max(blk["power_low_w"] + 5, blk["power_high_w"]))) + 1000
        else:
            t_type = WKT_TARGET_SPEED
            # Garmin FIT SDK: velocidad en m/s * 1000 (low = ritmo más lento, high = ritmo más rápido)
            t_low = max(500, int(round(blk["speed_low_ms"] * 1000.0)))
            t_high = max(t_low + 50, int(round(blk["speed_high_ms"] * 1000.0)))

        w.write_data(2, [
            i,
            blk["step_name"],
            WKT_DUR_DISTANCE,
            dist_cm,
            t_type,
            0,  # custom target
            t_low,
            t_high,
            blk["intensity"],
            blk["notes"],
        ])

    return w.build()


# ═════════════════════════════════════════════════════════════════════
#  API DE ALTO NIVEL PARA UI (PAQUETE LISTO PARA DESCARGA + TABLA)
# ═════════════════════════════════════════════════════════════════════

def build_fit_export_bundle(
    plan_name: str,
    sim_segments: List[Dict],
    sport: str = "cycling",
    target_metric: str = "power",
    ref_threshold_w: float = 250.0,
    nutrition: Optional[Dict] = None,
    segmentation_mode: str = "terrain",
    fixed_split_km: float = 10.0,
    max_steps: Optional[int] = None,
    tolerance_pct: float = 5.0,
    pace_tol_sec: float = 5.0,
    include_nutrition_alerts: bool = True,
    start_dt: Optional[datetime] = None,
) -> Dict:
    """
    Construye el paquete Garmin `.FIT` Course (Trayecto GPS + Virtual Partner + Alertas por Segmento)
    anclado 100% a coordenadas GPS del recorrido:
      - `course_fit_bytes`: Archivo binario `.FIT` Course (`file_id.type = 6`)
      - `blocks`: Segmentos tácticos del recorrido
      - `preview_rows`: Filas de previsualización de todas las alertas GPS (segmentos + nutrición)
      - `course_filename`, `num_steps`, `num_nutrition_points`, `course_size_kb`
    """
    blocks = build_device_segments(
        sim_segments=sim_segments,
        sport=sport,
        target_metric=target_metric,
        ref_threshold_w=ref_threshold_w,
        mode=segmentation_mode,
        fixed_split_km=fixed_split_km,
        max_steps=max_steps,
        tolerance_pct=tolerance_pct,
        pace_tol_sec=pace_tol_sec,
    )

    course_bytes = generate_fit_course_bytes(
        course_name=plan_name,
        sim_segments=sim_segments,
        device_blocks=blocks,
        sport=sport,
        nutrition=nutrition,
        include_nutrition_alerts=include_nutrition_alerts,
        start_dt=start_dt,
    )

    slug = _clean_ascii(plan_name, 36).replace(" ", "_")
    slug = "".join(c if (c.isalnum() or c in ("_", "-")) else "_" for c in slug).strip("_") or "AlphaX_Plan"
    sport_tag = "Bici" if sport == "cycling" else "Run"

    # Construir previsualización combinada y ordenada por km de todas las alertas GPS (segmentos + nutrición)
    norm_segs = _normalize_sim_segments(sim_segments)
    nut_pts = (
        _build_nutrition_course_points(norm_segs, sport, nutrition, _to_fit_timestamp(start_dt))
        if include_nutrition_alerts
        else []
    )
    start_ts_ref = _to_fit_timestamp(start_dt)

    combined_events: List[Tuple[float, Dict]] = []
    for blk in blocks:
        combined_events.append((
            blk["dist_start_m"],
            {
                "Km GPS": f"Km {blk['dist_start_m']/1000:.1f}",
                "Tramo": f"{blk['dist_start_m']/1000:.1f}–{blk['dist_end_m']/1000:.1f} km",
                "Tipo": f"{blk['ui_terrain']} ({blk['avg_grade_pct']:+.1f}%)",
                "Banner en Reloj (GPS)": blk["cp_label"],
                "Intensidad Objetivo": blk["target_ui"],
                "Tiempo Acum.": _format_hms_short(blk["cum_time_start_s"]),
            },
        ))
    for np_item in nut_pts:
        rel_s = max(0, int(np_item["timestamp"]) - start_ts_ref)
        combined_events.append((
            float(np_item["distance_m"]),
            {
                "Km GPS": f"Km {np_item['distance_m']/1000:.1f}",
                "Tramo": "Punto puntual",
                "Tipo": "🥤 Nutrición / Gel",
                "Banner en Reloj (GPS)": np_item["name"],
                "Intensidad Objetivo": "Tomar CHO + agua",
                "Tiempo Acum.": _format_hms_short(rel_s),
            },
        ))

    combined_events.sort(key=lambda item: item[0])
    preview_rows = []
    for idx_ev, (_, row) in enumerate(combined_events[:150], start=1):
        preview_rows.append({"#": idx_ev, **row})

    return {
        "course_fit_bytes": course_bytes,
        "course_filename": f"AlphaX_Trayecto_{sport_tag}_{slug}.fit",
        "blocks": blocks,
        "preview_rows": preview_rows,
        "num_steps": len(blocks),
        "num_nutrition_points": len(nut_pts),
        "num_total_alerts": len(preview_rows),
        "course_size_kb": round(len(course_bytes) / 1024.0, 1),
    }
