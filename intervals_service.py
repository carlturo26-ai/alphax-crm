"""
intervals_service.py — Integración completa con Intervals.icu REST API v1
para AlphaX CRM & App de Atletas:
  - Salud y Recuperación diaria: Sueño (duración + score), HRV (RMSSD), RHR/FCR, Estrés, Peso, SpO2.
  - Carga de Entrenamiento (PMC): CTL (Fitness), ATL (Fatiga), TSB (Forma), Ramp Rate.
  - Fisiología y Potencia: mFTP / eFTP, FTP, W' (FRC), Pmax, Curva de Potencia (MMP 42d y 1 año),
    Zonas de Potencia (Z1–Z7) y Zonas de Frecuencia Cardíaca (Ciclismo y Running).
  - Persistencia en Neon PostgreSQL (`intervals_wellness`, `intervals_athlete_snapshots`),
    emparejamiento automático (incluyendo `Alphax team` -> Carlos Zuluaga) y motor de alertas.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
import json
import os
import re
import statistics
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

from database import (
    IntervalsAthleteSnapshot,
    IntervalsWellness,
    Member,
    SessionLocal,
    ensure_intervals_schema,
    get_club_setting,
    set_club_setting,
)

SERVICE_VERSION = "2026-12-24-auto3h"
INTERVALS_BASE_URL = "https://intervals.icu/api/v1"
DEFAULT_AUTO_SYNC_HOURS = 3
VALID_AUTO_SYNC_HOURS = [1, 2, 3, 6, 12, 24]
_MEMBER_RETRY_COOLDOWN_SECS = 900  # 15 min si un atleta falla (ej. 403) para no frenar clics

_AUTO_SYNC_TEAM_LOCK = threading.Lock()
_MEMBER_LOCKS_GUARD = threading.Lock()
_MEMBER_SYNC_LOCKS: Dict[int, threading.Lock] = {}
_MEMBER_LAST_ATTEMPT_MONO: Dict[int, float] = {}
_SCHEDULER_START_LOCK = threading.Lock()
_SCHEDULER_WAKE_EVENT = threading.Event()
_AUTO_SYNC_RUNTIME: Dict[str, Any] = {
    "thread": None,
    "running": False,
    "started_at": None,
}

# Duraciones estándar para remuestreo limpio de Curva de Potencia (MMP)
MMP_CURVE_SECS = [
    1, 2, 3, 5, 10, 15, 20, 30, 45,
    60, 90, 120, 180, 240, 300, 360, 480, 600,
    720, 900, 1200, 1500, 1800, 2400, 2700, 3600,
    5400, 7200, 10800, 14400,
]

MMP_BENCHMARK_LABELS = [
    (5, "5s (Sprint)"),
    (15, "15s"),
    (30, "30s (Anaeróbico)"),
    (60, "1m"),
    (300, "5m (VO2max)"),
    (600, "10m"),
    (1200, "20m (Umbral)"),
    (3600, "60m (FTP)"),
]

DEFAULT_COGGAN_POWER_ZONES = [
    ("Z1", "Recuperación Activa", 0, 55),
    ("Z2", "Resistencia Aeróbica", 56, 75),
    ("Z3", "Tempo", 76, 90),
    ("Z4", "Umbral (FTP)", 91, 105),
    ("Z5", "VO2max", 106, 120),
    ("Z6", "Capacidad Anaeróbica", 121, 150),
    ("Z7", "Potencia Neuromuscular", 151, 999),
]

DEFAULT_HR_ZONE_NAMES = [
    "Z1 Recuperación",
    "Z2 Aeróbico Base",
    "Z3 Tempo",
    "Z4 Umbral",
    "Z5 VO2max",
    "Z6 Anaeróbico",
    "Z7 Máximo",
]

DEFAULT_POWER_ZONE_NAMES = [
    "Recuperación Activa",
    "Resistencia Aeróbica",
    "Tempo",
    "Umbral (FTP)",
    "VO2max",
    "Capacidad Anaeróbica",
    "Neuromuscular",
]


def _colombia_today() -> date:
    return datetime.now(timezone(timedelta(hours=-5))).date()


def _colombia_now() -> datetime:
    return datetime.now(timezone(timedelta(hours=-5))).replace(tzinfo=None)


def _norm_name(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())
    return " ".join(s.split())


def _safe_float(val: Any, ndigits: Optional[int] = None) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        v = float(val)
        return round(v, ndigits) if ndigits is not None else v
    except Exception:
        return None


def _safe_int(val: Any) -> Optional[int]:
    f = _safe_float(val)
    return int(round(f)) if f is not None else None


def format_sleep_hms(sleep_secs: Any) -> str:
    if sleep_secs is None:
        return "—"
    try:
        secs = int(round(float(sleep_secs)))
        if secs <= 0:
            return "—"
        h = secs // 3600
        m = (secs % 3600) // 60
        return f"{h}h {m:02d}m"
    except Exception:
        return "—"


def format_dur_label(sec: int) -> str:
    s = int(sec)
    if s < 60:
        return f"{s}s"
    if s < 3600:
        m = s // 60
        rem = s % 60
        return f"{m}m" if rem == 0 else f"{m}m{rem:02d}s"
    h = s // 3600
    m = (s % 3600) // 60
    return f"{h}h" if m == 0 else f"{h}h{m:02d}m"


# ═════════════════════════════════════════════════════════════════════
#  CONFIGURACIÓN GLOBAL DEL CLUB (ClubSetting / st.secrets)
# ═════════════════════════════════════════════════════════════════════

def get_intervals_config() -> Dict[str, Any]:
    """Lee la configuración del Coach de Intervals.icu desde ClubSetting, st.secrets o entorno."""
    def _pick(club_key: str, secret_key: str, default: str = "") -> str:
        val = get_club_setting(club_key, "")
        if val:
            return val.strip()
        try:
            if secret_key in st.secrets and st.secrets[secret_key]:
                return str(st.secrets[secret_key]).strip()
        except Exception:
            pass
        env_v = os.environ.get(secret_key, "").strip()
        return env_v if env_v else default

    coach_id = _pick("intervals_coach_id", "INTERVALS_COACH_ID", "0") or "0"
    api_key = _pick("intervals_api_key", "INTERVALS_API_KEY", "")
    return {
        "coach_id": coach_id,
        "api_key": api_key,
        "is_configured": bool(api_key),
    }


def save_intervals_config(coach_id: str, api_key: str = "") -> bool:
    """Guarda el Athlete ID del Coach (o '0') y la API Key de Intervals.icu en ClubSetting."""
    clean_id = (coach_id or "0").strip() or "0"
    ok = set_club_setting("intervals_coach_id", clean_id)
    if api_key and api_key.strip():
        ok &= set_club_setting("intervals_api_key", api_key.strip())
    return bool(ok)


def clear_intervals_api_key() -> bool:
    """Elimina la API Key guardada en ClubSetting."""
    return bool(set_club_setting("intervals_api_key", ""))


# ═════════════════════════════════════════════════════════════════════
#  CLIENTE HTTP BASIC AUTH (`API_KEY:<key>`)
# ═════════════════════════════════════════════════════════════════════

def _intervals_get(
    path: str,
    api_key: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: int = 18,
) -> Tuple[bool, int, Any, str]:
    """
    Ejecuta un GET autenticado contra Intervals.icu API v1.
    Retorna `(ok, status_code, parsed_json_or_none, error_message)`.
    """
    key_clean = (api_key or "").strip()
    if not key_clean:
        return False, 0, None, "Falta ingresar la API Key de Intervals.icu."

    url = f"{INTERVALS_BASE_URL}{path}"
    if params:
        qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
        if qs:
            url = f"{url}?{qs}"

    token = base64.b64encode(f"API_KEY:{key_clean}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Basic {token}",
            "Accept": "application/json",
            "User-Agent": "AlphaX-CRM/2.36",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return True, status, {}, ""
            try:
                return True, status, json.loads(raw), ""
            except json.JSONDecodeError:
                return True, status, raw, ""
    except urllib.error.HTTPError as he:
        code = int(getattr(he, "code", 0) or 0)
        try:
            body_err = he.read().decode("utf-8", errors="replace")[:220]
        except Exception:
            body_err = ""
        if code == 401:
            msg = "401 No autorizado: verifica que la API Key esté copiada completa y sin espacios."
        elif code == 403:
            msg = "403 Sin permiso: pide al atleta habilitar 'Tus entrenadores' en Ajustes → Aplicaciones de Intervals.icu."
        elif code == 404:
            msg = "404 No encontrado: revisa el Athlete ID (ej. i248201 o 0)."
        else:
            msg = f"HTTP {code}: {body_err or he.reason}"
        return False, code, None, msg
    except urllib.error.URLError as ue:
        return False, 0, None, f"Error de conexión con intervals.icu: {ue.reason}"
    except Exception as exc:
        return False, 0, None, f"Error inesperado consultando Intervals.icu: {exc}"


# ═════════════════════════════════════════════════════════════════════
#  PERFIL COACH Y LISTA DE ATLETAS ENTRENADOS
# ═════════════════════════════════════════════════════════════════════

def fetch_coach_profile(api_key: str, coach_id: str = "0") -> Dict[str, Any]:
    """Valida la API Key y obtiene el perfil principal de la cuenta Coach."""
    cid = (coach_id or "0").strip() or "0"
    ok, code, data, err = _intervals_get(f"/athlete/{urllib.parse.quote(cid)}", api_key)
    if not ok or not isinstance(data, dict):
        return {"ok": False, "status": code, "error": err or "No se pudo leer el perfil.", "profile": None}
    return {
        "ok": True,
        "status": code,
        "error": "",
        "profile": {
            "id": str(data.get("id") or cid),
            "name": str(data.get("name") or data.get("firstname") or "Coach").strip(),
            "email": str(data.get("email") or "").strip(),
            "city": str(data.get("city") or "").strip(),
            "sex": str(data.get("sex") or "").strip(),
        },
    }


def fetch_coached_athletes(api_key: str, coach_id: str = "0") -> Dict[str, Any]:
    """Lista todos los atletas vinculados a la cuenta Coach de Intervals.icu."""
    cid = (coach_id or "0").strip() or "0"
    today = _colombia_today()
    start_s = (today - timedelta(days=7)).isoformat()
    end_s = today.isoformat()

    athletes_by_id: Dict[str, Dict[str, Any]] = {}
    used_endpoint = ""
    errors: List[str] = []

    ok_s, code_s, data_s, err_s = _intervals_get(
        f"/athlete/{urllib.parse.quote(cid)}/athlete-summary.json",
        api_key,
        params={"start": start_s, "end": end_s},
    )
    if ok_s and isinstance(data_s, list):
        used_endpoint = "athlete-summary.json"
        for item in data_s:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("athlete_id") or item.get("id") or "").strip()
            if not aid:
                continue
            ctl_v = item.get("fitness") if item.get("fitness") is not None else item.get("ctl")
            atl_v = item.get("fatigue") if item.get("fatigue") is not None else item.get("atl")
            tsb_v = item.get("form")
            if tsb_v is None and ctl_v is not None and atl_v is not None:
                try:
                    tsb_v = round(float(ctl_v) - float(atl_v), 1)
                except Exception:
                    tsb_v = None
            athletes_by_id[aid] = {
                "id": aid,
                "name": str(item.get("athlete_name") or item.get("name") or aid).strip(),
                "email": str(item.get("email") or "").strip(),
                "summary_ctl": _safe_float(ctl_v, 1),
                "summary_atl": _safe_float(atl_v, 1),
                "summary_tsb": _safe_float(tsb_v, 1),
                "eftp": _safe_float(item.get("eftp"), 0),
                "date": str(item.get("date") or ""),
            }
    elif err_s:
        errors.append(f"athlete-summary: {err_s}")

    ok_a, code_a, data_a, err_a = _intervals_get("/athletes", api_key)
    if ok_a and isinstance(data_a, list):
        if not used_endpoint:
            used_endpoint = "/athletes"
        for item in data_a:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("id") or item.get("athlete_id") or "").strip()
            if not aid:
                continue
            nm = str(item.get("name") or f"{item.get('firstname', '')} {item.get('lastname', '')}".strip() or aid).strip()
            if aid not in athletes_by_id:
                athletes_by_id[aid] = {
                    "id": aid,
                    "name": nm,
                    "email": str(item.get("email") or "").strip(),
                    "summary_ctl": None,
                    "summary_atl": None,
                    "summary_tsb": None,
                    "eftp": None,
                    "date": "",
                }
            elif not athletes_by_id[aid].get("email") and item.get("email"):
                athletes_by_id[aid]["email"] = str(item.get("email")).strip()
    elif err_a:
        errors.append(f"/athletes: {err_a}")

    athletes_list = sorted(athletes_by_id.values(), key=lambda x: x["name"].lower())
    return {
        "ok": len(athletes_list) > 0 or ok_s or ok_a,
        "endpoint": used_endpoint,
        "athletes": athletes_list,
        "errors": errors,
    }


def suggest_crm_member_match(
    icu_name: str,
    icu_id: str,
    crm_members: List[Dict[str, Any]],
) -> Optional[int]:
    """
    Sugiere el `member_id` del CRM que corresponde a un atleta de Intervals.icu.
    Incluye regla directa: `Alphax team` (o cuenta Coach `i248201`) -> Carlos Zuluaga.
    """
    n_icu = _norm_name(icu_name)
    n_icu_compact = n_icu.replace(" ", "")

    # Regla especial solicitada por el entrenador: "Alphax team" es Carlos Zuluaga
    if n_icu in ("alphax team", "alphax", "alphax coaching") or str(icu_id).strip() == "i248201":
        for m in crm_members:
            nm = _norm_name(m["name"])
            if "carlos" in nm and "zuluaga" in nm:
                return m["id"]
        for m in crm_members:
            nm = _norm_name(m["name"])
            if "zuluaga" in nm:
                return m["id"]

    # 1. Coincidencia exacta normalizada o sin espacios (ej. "Carlosmendoza" == "CARLOS MENDOZA")
    for m in crm_members:
        nm = _norm_name(m["name"])
        if nm == n_icu or nm.replace(" ", "") == n_icu_compact:
            return m["id"]

    # 2. Coincidencia por tokens compartidos (>= 2 palabras o apellido + nombre)
    icu_tokens = set(n_icu.split())
    best_id = None
    best_score = 0.0
    for m in crm_members:
        nm = _norm_name(m["name"])
        m_tokens = set(nm.split())
        if not m_tokens:
            continue
        overlap = icu_tokens & m_tokens
        if len(overlap) >= 2:
            score = len(overlap) / max(len(icu_tokens), len(m_tokens))
            if score > best_score:
                best_score = score
                best_id = m["id"]
        elif len(icu_tokens) == 1 and len(n_icu_compact) >= 5:
            # Alias pegado (ej. "Miriamlop" -> "MIRIAM LOPEZ", "ASandoval" -> "ANDRES SANDOVAL")
            nm_comp = nm.replace(" ", "")
            if n_icu_compact in nm_comp or any(n_icu_compact.endswith(tok) and len(tok) >= 5 for tok in m_tokens):
                score = 0.65
                if score > best_score:
                    best_score = score
                    best_id = m["id"]

    return best_id


# ═════════════════════════════════════════════════════════════════════
#  EXTRACCIÓN DE WELLNESS (SUEÑO, HRV, RHR, CTL, ATL, TSB)
# ═════════════════════════════════════════════════════════════════════

def fetch_athlete_wellness(
    api_key: str,
    athlete_id: str = "0",
    days: int = 14,
) -> Dict[str, Any]:
    """Descarga los registros diarios de Wellness de un atleta en Intervals.icu."""
    aid = (athlete_id or "0").strip() or "0"
    days_clean = max(1, min(180, int(days or 14)))
    today = _colombia_today()
    oldest_s = (today - timedelta(days=days_clean - 1)).isoformat()
    newest_s = today.isoformat()

    ok, code, data, err = _intervals_get(
        f"/athlete/{urllib.parse.quote(aid)}/wellness",
        api_key,
        params={"oldest": oldest_s, "newest": newest_s},
    )
    if not ok or not isinstance(data, list):
        return {
            "ok": False,
            "status": code,
            "error": err or "Respuesta inesperada del endpoint wellness.",
            "rows": [],
            "latest": {},
            "availability": {k: False for k in ("sleep", "hrv", "rhr", "ctl", "atl", "tsb")},
            "raw_keys_seen": [],
        }

    rows: List[Dict[str, Any]] = []
    raw_keys_seen = set()

    for rec in data:
        if not isinstance(rec, dict):
            continue
        for k, v in rec.items():
            if v is not None and v != "":
                raw_keys_seen.add(k)

        ctl = _safe_float(rec.get("ctl"), 1)
        atl = _safe_float(rec.get("atl"), 1)
        tsb = round(ctl - atl, 1) if (ctl is not None and atl is not None) else None
        ramp = _safe_float(rec.get("rampRate"), 1)
        hrv = _safe_float(rec.get("hrv"), 1)
        hrv_sdnn = _safe_float(rec.get("hrvSDNN"), 1)
        rhr = _safe_int(rec.get("restingHR"))
        sleep_secs = _safe_int(rec.get("sleepSecs"))
        sleep_score = _safe_int(rec.get("sleepScore"))
        sleep_quality = _safe_int(rec.get("sleepQuality"))
        readiness = _safe_int(rec.get("readiness"))
        weight = _safe_float(rec.get("weight"), 1)
        stress = _safe_int(rec.get("stress"))
        fatigue = _safe_int(rec.get("fatigue"))
        soreness = _safe_int(rec.get("soreness"))
        mood = _safe_int(rec.get("mood"))
        spo2 = _safe_float(rec.get("spO2"), 1)
        vo2max = _safe_float(rec.get("vo2max"), 1)
        steps = _safe_int(rec.get("steps"))

        rows.append({
            "Fecha": str(rec.get("id") or ""),
            "CTL": ctl,
            "ATL": atl,
            "TSB": tsb,
            "Ramp": ramp,
            "HRV (ms)": hrv,
            "HRV SDNN": hrv_sdnn,
            "RHR (lpm)": rhr,
            "Sueño": format_sleep_hms(sleep_secs),
            "sleep_secs": sleep_secs,
            "Score Sueño": sleep_score,
            "Calidad Sueño": sleep_quality,
            "Readiness": readiness,
            "Peso (kg)": weight,
            "Estrés": stress,
            "Fatiga": fatigue,
            "Dolor": soreness,
            "Ánimo": mood,
            "SpO2 (%)": spo2,
            "VO2max": vo2max,
            "Pasos": steps,
        })

    rows.sort(key=lambda r: r["Fecha"], reverse=True)

    def _first_non_null(field_name: str):
        for r in rows:
            val = r.get(field_name)
            if val is not None and val != "" and val != "—":
                return val, r["Fecha"]
        return None, ""

    lat_ctl, d_ctl = _first_non_null("CTL")
    lat_atl, _ = _first_non_null("ATL")
    lat_tsb, _ = _first_non_null("TSB")
    lat_hrv, d_hrv = _first_non_null("HRV (ms)")
    lat_rhr, d_rhr = _first_non_null("RHR (lpm)")
    lat_sleep, d_sleep = _first_non_null("Sueño")
    lat_sleep_score, _ = _first_non_null("Score Sueño")
    lat_readiness, _ = _first_non_null("Readiness")

    availability = {
        "sleep": (lat_sleep is not None) or (lat_sleep_score is not None),
        "hrv": lat_hrv is not None,
        "rhr": lat_rhr is not None,
        "ctl": lat_ctl is not None,
        "atl": lat_atl is not None,
        "tsb": lat_tsb is not None,
    }

    return {
        "ok": True,
        "status": code,
        "error": "",
        "rows": rows,
        "latest": {
            "ctl": lat_ctl,
            "atl": lat_atl,
            "tsb": lat_tsb,
            "load_date": d_ctl,
            "hrv": lat_hrv,
            "hrv_date": d_hrv,
            "rhr": lat_rhr,
            "rhr_date": d_rhr,
            "sleep": lat_sleep,
            "sleep_score": lat_sleep_score,
            "sleep_date": d_sleep,
            "readiness": lat_readiness,
        },
        "availability": availability,
        "raw_keys_seen": sorted(raw_keys_seen),
    }


def audit_coached_athletes_wellness(
    api_key: str,
    athletes: List[Dict[str, Any]],
    days: int = 7,
    max_athletes: int = 30,
) -> List[Dict[str, Any]]:
    """Audita los atletas entrenados usando la API Key del Coach."""
    results: List[Dict[str, Any]] = []
    for ath in (athletes or [])[:max_athletes]:
        aid = ath["id"]
        w = fetch_athlete_wellness(api_key=api_key, athlete_id=aid, days=days)
        lat = w.get("latest") or {}
        av = w.get("availability") or {}
        if not w["ok"]:
            status_lbl = f"🔒 HTTP {w['status']}" if w["status"] else "❌ Error"
        elif av.get("sleep") or av.get("hrv") or av.get("rhr"):
            status_lbl = "✅ Salud + Carga OK"
        elif av.get("ctl") or av.get("atl"):
            status_lbl = "🟡 Solo Carga (CTL/ATL/TSB)"
        else:
            status_lbl = "⚪ Sin datos recientes"

        sleep_disp = lat.get("sleep") or "—"
        if lat.get("sleep_score") is not None:
            sleep_disp = f"{sleep_disp} ({lat['sleep_score']})" if sleep_disp != "—" else f"Score {lat['sleep_score']}"

        results.append({
            "Atleta (Intervals.icu)": ath["name"],
            "ID": aid,
            "Estado API Coach": status_lbl,
            "CTL": lat.get("ctl") if lat.get("ctl") is not None else ath.get("summary_ctl"),
            "ATL": lat.get("atl") if lat.get("atl") is not None else ath.get("summary_atl"),
            "TSB": lat.get("tsb") if lat.get("tsb") is not None else ath.get("summary_tsb"),
            "HRV (ms)": lat.get("hrv"),
            "RHR (lpm)": lat.get("rhr"),
            "Sueño": sleep_disp,
            "Detalle": w["error"] if not w["ok"] else (lat.get("load_date") or lat.get("hrv_date") or ""),
        })
    return results


# ═════════════════════════════════════════════════════════════════════
#  EXTRACCIÓN DE FISIOLOGÍA: mFTP, CURVA DE POTENCIA Y ZONAS (W y FC)
# ═════════════════════════════════════════════════════════════════════

def _build_power_zones_list(
    ftp_w: Optional[float],
    weight_kg: Optional[float],
    raw_pcts: Optional[List[Any]] = None,
    raw_names: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Convierte las zonas de potencia (%FTP) de Intervals.icu (o Coggan estándar) a rangos en W y W/kg."""
    if not ftp_w or ftp_w <= 20:
        return []
    ftp = float(ftp_w)
    w_kg = float(weight_kg) if (weight_kg and weight_kg > 25) else None

    zones: List[Dict[str, Any]] = []
    if raw_pcts and isinstance(raw_pcts, list) and len(raw_pcts) >= 3:
        prev_pct = 0
        for idx, hi_raw in enumerate(raw_pcts):
            hi_p = _safe_int(hi_raw)
            if hi_p is None:
                continue
            z_name = (
                str(raw_names[idx]).strip()
                if (raw_names and idx < len(raw_names) and raw_names[idx])
                else (DEFAULT_POWER_ZONE_NAMES[idx] if idx < len(DEFAULT_POWER_ZONE_NAMES) else f"Zona {idx + 1}")
            )
            lo_p = 0 if idx == 0 else prev_pct + 1
            lo_w = int(round(ftp * lo_p / 100.0)) if idx > 0 else 0
            is_open = hi_p >= 300 or idx == len(raw_pcts) - 1
            hi_w = None if is_open else int(round(ftp * hi_p / 100.0))
            pct_str = f">{lo_p}%" if is_open else f"{lo_p}–{hi_p}%"
            w_str = f">{lo_w} W" if is_open else f"{lo_w}–{hi_w} W"
            wkg_str = (
                (f">{lo_w / w_kg:.2f}" if is_open else f"{lo_w / w_kg:.2f}–{hi_w / w_kg:.2f}")
                if w_kg
                else "—"
            )
            zones.append({
                "Zona": f"Z{idx + 1}",
                "Nombre": z_name,
                "% FTP": pct_str,
                "Rango (W)": w_str,
                "W/kg": wkg_str,
                "low_w": lo_w,
                "high_w": hi_w,
            })
            prev_pct = hi_p
    else:
        for z_code, z_name, lo_p, hi_p in DEFAULT_COGGAN_POWER_ZONES:
            lo_w = int(round(ftp * lo_p / 100.0)) if lo_p > 0 else 0
            is_open = hi_p >= 300
            hi_w = None if is_open else int(round(ftp * hi_p / 100.0))
            zones.append({
                "Zona": z_code,
                "Nombre": z_name,
                "% FTP": f">{lo_p}%" if is_open else f"{lo_p}–{hi_p}%",
                "Rango (W)": f">{lo_w} W" if is_open else f"{lo_w}–{hi_w} W",
                "W/kg": (
                    (f">{lo_w / w_kg:.2f}" if is_open else f"{lo_w / w_kg:.2f}–{hi_w / w_kg:.2f}")
                    if w_kg
                    else "—"
                ),
                "low_w": lo_w,
                "high_w": hi_w,
            })
    return zones


def _build_hr_zones_list(
    lthr: Optional[int],
    max_hr: Optional[int],
    raw_hr_zones: Optional[List[Any]] = None,
    raw_names: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Convierte las zonas de FC (lpm) de Intervals.icu (o Friel estándar desde LTHR) a tabla clara."""
    zones: List[Dict[str, Any]] = []
    if raw_hr_zones and isinstance(raw_hr_zones, list) and len(raw_hr_zones) >= 3:
        prev_bpm = 0
        for idx, hi_raw in enumerate(raw_hr_zones):
            hi_b = _safe_int(hi_raw)
            if hi_b is None:
                continue
            z_name = (
                str(raw_names[idx]).strip()
                if (raw_names and idx < len(raw_names) and raw_names[idx])
                else (DEFAULT_HR_ZONE_NAMES[idx] if idx < len(DEFAULT_HR_ZONE_NAMES) else f"Z{idx + 1}")
            )
            lo_b = 0 if idx == 0 else prev_bpm + 1
            is_last = idx == len(raw_hr_zones) - 1
            eff_hi = max_hr if (is_last and max_hr and max_hr > hi_b) else hi_b
            bpm_str = f"≤ {hi_b} lpm" if idx == 0 else (f"≥ {lo_b} lpm" if (is_last and eff_hi <= lo_b) else f"{lo_b}–{eff_hi} lpm")
            pct_str = "—"
            if lthr and lthr > 80:
                if idx == 0:
                    pct_str = f"≤ {int(round(hi_b * 100.0 / lthr))}%"
                elif is_last and eff_hi <= lo_b:
                    pct_str = f"≥ {int(round(lo_b * 100.0 / lthr))}%"
                else:
                    pct_str = f"{int(round(lo_b * 100.0 / lthr))}–{int(round(eff_hi * 100.0 / lthr))}%"
            zones.append({
                "Zona": f"Z{idx + 1}",
                "Nombre": z_name,
                "% LTHR": pct_str,
                "Rango (lpm)": bpm_str,
                "low_bpm": lo_b,
                "high_bpm": eff_hi,
            })
            prev_bpm = hi_b
    elif lthr and lthr > 90:
        # Friel 5 zonas estándar desde LTHR
        friel = [
            ("Z1", "Recuperación", 0, 81),
            ("Z2", "Aeróbico Base", 82, 89),
            ("Z3", "Tempo", 90, 93),
            ("Z4", "Sub-Umbral / Umbral", 94, 99),
            ("Z5", "VO2max / Máximo", 100, 115),
        ]
        for z_code, z_name, lp, hp in friel:
            lo_b = int(round(lthr * lp / 100.0)) if lp > 0 else 0
            hi_b = min(max_hr or 220, int(round(lthr * hp / 100.0)))
            zones.append({
                "Zona": z_code,
                "Nombre": z_name,
                "% LTHR": f"≤ {hp}%" if lp == 0 else (f"≥ {lp}%" if z_code == "Z5" else f"{lp}–{hp}%"),
                "Rango (lpm)": f"≤ {hi_b} lpm" if lp == 0 else f"{lo_b}–{hi_b} lpm",
                "low_bpm": lo_b,
                "high_bpm": hi_b,
            })
    return zones


def _extract_power_curves(api_key: str, athlete_id: str, sport_type: str = "Ride") -> Dict[str, Any]:
    """
    Descarga las curvas de potencia (42 días y 1 año) desde `/athlete/{id}/power-curves`
    y extrae:
      - `curves`: dict `{label: {secs: [...], watts: [...], wkg: [...], benchmarks: [...]}}`
      - `mftp`, `w_prime`, `pmax` del modelo de potencia (preferencia: 42d o 1y).
    """
    ok, code, data, err = _intervals_get(
        f"/athlete/{urllib.parse.quote(athlete_id)}/power-curves",
        api_key,
        params={"curves": "42d,1y", "type": sport_type},
    )
    if not ok or data is None:
        return {"ok": False, "error": err, "curves": {}, "mftp": None, "w_prime": None, "pmax": None}

    raw_list = data.get("list") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(raw_list, list) or not raw_list:
        return {"ok": False, "error": "Sin curvas de potencia registradas.", "curves": {}, "mftp": None, "w_prime": None, "pmax": None}

    parsed_curves: Dict[str, Any] = {}
    best_mftp = None
    best_w_prime = None
    best_pmax = None
    best_weight = None

    for idx_c, c_obj in enumerate(raw_list):
        if not isinstance(c_obj, dict):
            continue
        c_id = str(c_obj.get("id") or f"c{idx_c}")
        c_label = "Últimos 42 días" if "42" in c_id else ("Último Año (1y)" if "1y" in c_id or "365" in c_id else c_id)
        secs_raw = c_obj.get("secs") or []
        watts_raw = c_obj.get("watts") or c_obj.get("values") or []
        c_weight = _safe_float(c_obj.get("weight"), 1)
        if c_weight and best_weight is None:
            best_weight = c_weight

        # Extraer modelos (mFTP / eFTP, W', Pmax)
        models = c_obj.get("powerModels") or []
        if isinstance(models, list):
            for pm in models:
                if not isinstance(pm, dict):
                    continue
                m_ftp = _safe_float(pm.get("ftp") or pm.get("criticalPower"), 0)
                m_wp = _safe_float(pm.get("wPrime"), 0)
                m_pmax = _safe_float(pm.get("pMax"), 0)
                if m_ftp and best_mftp is None:
                    best_mftp = m_ftp
                if m_wp and best_w_prime is None:
                    best_w_prime = m_wp
                if m_pmax and best_pmax is None:
                    best_pmax = m_pmax

        if not secs_raw or not watts_raw:
            continue

        # Mapear segundos -> vatios
        sec_to_w: Dict[int, float] = {}
        for s_v, w_v in zip(secs_raw, watts_raw):
            si = _safe_int(s_v)
            wf = _safe_float(w_v, 1)
            if si is not None and si > 0 and wf is not None and wf > 0:
                sec_to_w[si] = wf

        if not sec_to_w:
            continue

        sorted_secs = sorted(sec_to_w.keys())

        def _interp_at(target_s: int) -> Optional[float]:
            if target_s in sec_to_w:
                return sec_to_w[target_s]
            if target_s < sorted_secs[0] or target_s > sorted_secs[-1]:
                return None
            # Encontrar vecinos más cercanos
            lo_s = max((s for s in sorted_secs if s <= target_s), default=None)
            hi_s = min((s for s in sorted_secs if s >= target_s), default=None)
            if lo_s is None or hi_s is None or lo_s == hi_s:
                return sec_to_w.get(lo_s or hi_s)
            frac = (target_s - lo_s) / float(hi_s - lo_s)
            return round(sec_to_w[lo_s] + frac * (sec_to_w[hi_s] - sec_to_w[lo_s]), 1)

        pts_s: List[int] = []
        pts_w: List[float] = []
        pts_wkg: List[Optional[float]] = []
        for s_mark in MMP_CURVE_SECS:
            w_val = _interp_at(s_mark)
            if w_val is not None:
                pts_s.append(s_mark)
                pts_w.append(round(w_val, 0))
                pts_wkg.append(round(w_val / c_weight, 2) if (c_weight and c_weight > 25) else None)

        benchmarks: List[Dict[str, Any]] = []
        for s_bm, lbl_bm in MMP_BENCHMARK_LABELS:
            w_val = _interp_at(s_bm)
            if w_val is not None:
                benchmarks.append({
                    "Duración": lbl_bm,
                    "secs": s_bm,
                    "Vatios (W)": int(round(w_val)),
                    "W/kg": round(w_val / c_weight, 2) if (c_weight and c_weight > 25) else None,
                })

        parsed_curves[c_label] = {
            "id": c_id,
            "weight_kg": c_weight,
            "secs": pts_s,
            "watts": pts_w,
            "wkg": pts_wkg,
            "benchmarks": benchmarks,
        }

    return {
        "ok": bool(parsed_curves),
        "error": "",
        "curves": parsed_curves,
        "mftp": best_mftp,
        "w_prime": best_w_prime,
        "pmax": best_pmax,
        "weight_kg": best_weight,
    }


def fetch_athlete_physiology(api_key: str, athlete_id: str) -> Dict[str, Any]:
    """
    Descarga el perfil fisiológico completo del atleta en Intervals.icu:
      - `sportSettings` (FTP, eFTP, mFTP, W', Pmax, LTHR, Max HR, Zonas de Potencia, Zonas de FC)
      - Curvas de Potencia (Ciclismo 42d/1y y Running si existe).
    """
    aid = (athlete_id or "0").strip() or "0"
    ok, code, ath_data, err = _intervals_get(f"/athlete/{urllib.parse.quote(aid)}", api_key)
    if not ok or not isinstance(ath_data, dict):
        return {"ok": False, "status": code, "error": err or "No se pudo leer la fisiología del atleta."}

    weight_kg = _safe_float(ath_data.get("icu_weight") or ath_data.get("weight"), 1)
    ath_name = str(ath_data.get("name") or aid).strip()

    sport_settings = ath_data.get("sportSettings") or []
    ride_cfg: Dict[str, Any] = {}
    run_cfg: Dict[str, Any] = {}

    if isinstance(sport_settings, list):
        for ss in sport_settings:
            if not isinstance(ss, dict):
                continue
            types_list = [str(t) for t in (ss.get("types") or [])]
            if not ride_cfg and any(t in ("Ride", "VirtualRide", "GravelRide", "MountainBikeRide") for t in types_list):
                ride_cfg = ss
            if not run_cfg and any(t in ("Run", "VirtualRun", "TrailRun") for t in types_list):
                run_cfg = ss

    # Extraer métricas de Ciclismo
    ride_ftp = _safe_float(ride_cfg.get("ftp") or ath_data.get("icu_ftp"), 0)
    ride_mftp = _safe_float(ride_cfg.get("mmp_model", {}).get("ftp") if isinstance(ride_cfg.get("mmp_model"), dict) else ride_cfg.get("mftp"), 0)
    ride_eftp = _safe_float(ride_cfg.get("eftp") or ride_mftp, 0)
    ride_w_prime = _safe_float(
        ride_cfg.get("w_prime")
        or (ride_cfg.get("mmp_model", {}).get("wPrime") if isinstance(ride_cfg.get("mmp_model"), dict) else None),
        0,
    )
    ride_pmax = _safe_float(
        ride_cfg.get("p_max")
        or (ride_cfg.get("mmp_model", {}).get("pMax") if isinstance(ride_cfg.get("mmp_model"), dict) else None),
        0,
    )
    ride_lthr = _safe_int(ride_cfg.get("lthr") or ath_data.get("icu_lthr"))
    ride_max_hr = _safe_int(ride_cfg.get("max_hr") or ath_data.get("max_hr"))

    # Extraer métricas de Running
    run_ftp = _safe_float(run_cfg.get("ftp"), 0)
    run_mftp = _safe_float(run_cfg.get("mmp_model", {}).get("ftp") if isinstance(run_cfg.get("mmp_model"), dict) else run_cfg.get("mftp"), 0)
    run_eftp = _safe_float(run_cfg.get("eftp") or run_mftp, 0)
    run_lthr = _safe_int(run_cfg.get("lthr"))
    run_max_hr = _safe_int(run_cfg.get("max_hr") or ride_max_hr)
    run_thr_pace_ms = _safe_float(run_cfg.get("threshold_pace"), 3)

    # Descargar curvas de potencia (Ciclismo y Running)
    ride_curves = _extract_power_curves(api_key, aid, sport_type="Ride")
    run_curves = _extract_power_curves(api_key, aid, sport_type="Run")

    # Completar mFTP / W' / Pmax / Peso desde la curva de potencia si no venían en sportSettings
    if ride_curves.get("mftp") and not ride_mftp:
        ride_mftp = ride_curves["mftp"]
    if ride_curves.get("mftp") and not ride_eftp:
        ride_eftp = ride_curves["mftp"]
    if ride_curves.get("w_prime") and not ride_w_prime:
        ride_w_prime = ride_curves["w_prime"]
    if ride_curves.get("pmax") and not ride_pmax:
        ride_pmax = ride_curves["pmax"]
    if ride_curves.get("weight_kg") and not weight_kg:
        weight_kg = ride_curves["weight_kg"]
    if run_curves.get("mftp") and not run_mftp:
        run_mftp = run_curves["mftp"]
    if run_curves.get("mftp") and not run_eftp:
        run_eftp = run_curves["mftp"]

    # Construir tablas de Zonas de Potencia y Zonas de FC
    ref_ride_ftp = ride_ftp or ride_mftp or ride_eftp
    ride_power_zones = _build_power_zones_list(
        ftp_w=ref_ride_ftp,
        weight_kg=weight_kg,
        raw_pcts=ride_cfg.get("power_zones"),
        raw_names=ride_cfg.get("power_zone_names"),
    )
    run_power_zones = _build_power_zones_list(
        ftp_w=(run_ftp or run_mftp or run_eftp),
        weight_kg=weight_kg,
        raw_pcts=run_cfg.get("power_zones"),
        raw_names=run_cfg.get("power_zone_names"),
    )

    ride_hr_zones = _build_hr_zones_list(
        lthr=ride_lthr,
        max_hr=ride_max_hr,
        raw_hr_zones=ride_cfg.get("hr_zones"),
        raw_names=ride_cfg.get("hr_zone_names"),
    )
    run_hr_zones = _build_hr_zones_list(
        lthr=run_lthr or ride_lthr,
        max_hr=run_max_hr or ride_max_hr,
        raw_hr_zones=run_cfg.get("hr_zones"),
        raw_names=run_cfg.get("hr_zone_names"),
    )

    return {
        "ok": True,
        "status": code,
        "error": "",
        "intervals_id": aid,
        "intervals_name": ath_name,
        "weight_kg": weight_kg,
        "ride_ftp": ride_ftp,
        "ride_eftp": ride_eftp,
        "ride_mftp": ride_mftp,
        "ride_w_prime": ride_w_prime,
        "ride_pmax": ride_pmax,
        "ride_lthr": ride_lthr,
        "ride_max_hr": ride_max_hr,
        "run_ftp": run_ftp,
        "run_eftp": run_eftp,
        "run_mftp": run_mftp,
        "run_lthr": run_lthr,
        "run_max_hr": run_max_hr,
        "run_threshold_pace_ms": run_thr_pace_ms,
        "power_zones": {"ride": ride_power_zones, "run": run_power_zones},
        "hr_zones": {"ride": ride_hr_zones, "run": run_hr_zones},
        "power_curves_ride": ride_curves.get("curves") or {},
        "power_curves_run": run_curves.get("curves") or {},
    }


# ═════════════════════════════════════════════════════════════════════
#  PERSISTENCIA EN NEON POSTGRESQL (VÍNCULOS + SYNC DIARIO)
# ═════════════════════════════════════════════════════════════════════

def link_member_to_intervals(
    member_id: int,
    intervals_id: Optional[str],
    personal_api_key: Optional[str] = None,
) -> bool:
    """Vincula (o desvincula si `intervals_id` está vacío) un socio del CRM con su ID en Intervals.icu."""
    ensure_intervals_schema()
    clean_id = (intervals_id or "").strip() or None
    try:
        with SessionLocal() as session:
            m = session.query(Member).filter(Member.id == int(member_id)).first()
            if not m:
                return False
            m.intervals_id = clean_id
            if personal_api_key is not None:
                m.intervals_api_key = personal_api_key.strip() or None
            session.commit()
            return True
    except Exception as exc:
        print(f"Error linking member {member_id} to Intervals.icu: {exc}")
        return False


def sync_member_from_intervals(member_id: int, days: int = 90) -> Dict[str, Any]:
    """
    Sincroniza Wellness diario (`days` días) + Fisiología (`mFTP`, curva de potencia, zonas W y FC)
    de un atleta vinculado y guarda todo en Neon PostgreSQL.
    """
    ensure_intervals_schema()
    cfg = get_intervals_config()

    with SessionLocal() as session:
        m = session.query(Member).filter(Member.id == int(member_id)).first()
        if not m:
            return {"ok": False, "error": "Socio no encontrado en el CRM."}
        aid = (getattr(m, "intervals_id", None) or "").strip()
        m_key = (getattr(m, "intervals_api_key", None) or "").strip()
        m_name = m.name

    if not aid:
        return {"ok": False, "error": f"{m_name} no está vinculado a un ID de Intervals.icu todavía."}

    api_key = m_key or cfg["api_key"]
    if not api_key:
        return {"ok": False, "error": "Configura primero tu API Key de Intervals.icu en Configuración."}

    # 1. Descargar Wellness diario
    w_res = fetch_athlete_wellness(api_key=api_key, athlete_id=aid, days=days)
    # 2. Descargar Fisiología (mFTP, Curvas de Potencia, Zonas W y FC)
    p_res = fetch_athlete_physiology(api_key=api_key, athlete_id=aid)

    if not w_res["ok"] and not p_res["ok"]:
        return {"ok": False, "error": w_res["error"] or p_res["error"]}

    upserted_days = 0
    now_ts = _colombia_now()

    with SessionLocal() as session:
        m = session.query(Member).filter(Member.id == int(member_id)).first()
        # Guardar historial diario de Wellness
        if w_res["ok"] and w_res["rows"]:
            existing_rows = (
                session.query(IntervalsWellness)
                .filter(IntervalsWellness.member_id == int(member_id))
                .all()
            )
            by_date = {r.date: r for r in existing_rows}

            for row in w_res["rows"]:
                d_str = row.get("Fecha")
                if not d_str:
                    continue
                try:
                    d_obj = datetime.strptime(d_str[:10], "%Y-%m-%d").date()
                except Exception:
                    continue

                # Omitir filas completamente vacías sin ninguna métrica
                has_any = any(
                    row.get(k) is not None
                    for k in ("CTL", "ATL", "HRV (ms)", "RHR (lpm)", "sleep_secs", "Score Sueño", "Peso (kg)")
                )
                if not has_any:
                    continue

                rec = by_date.get(d_obj)
                if not rec:
                    rec = IntervalsWellness(member_id=int(member_id), intervals_id=aid, date=d_obj)
                    session.add(rec)
                    by_date[d_obj] = rec

                rec.intervals_id = aid
                rec.ctl = row.get("CTL")
                rec.atl = row.get("ATL")
                rec.tsb = row.get("TSB")
                rec.ramp_rate = row.get("Ramp")
                rec.hrv = row.get("HRV (ms)")
                rec.hrv_sdnn = row.get("HRV SDNN")
                rec.resting_hr = row.get("RHR (lpm)")
                rec.sleep_secs = row.get("sleep_secs")
                rec.sleep_score = row.get("Score Sueño")
                rec.sleep_quality = row.get("Calidad Sueño")
                rec.readiness = row.get("Readiness")
                rec.weight_kg = row.get("Peso (kg)")
                rec.stress = row.get("Estrés")
                rec.fatigue = row.get("Fatiga")
                rec.soreness = row.get("Dolor")
                rec.mood = row.get("Ánimo")
                rec.spo2 = row.get("SpO2 (%)")
                rec.vo2max = row.get("VO2max")
                rec.steps = row.get("Pasos")
                rec.updated_at = now_ts
                upserted_days += 1

        # Guardar Snapshot Fisiológico (mFTP, curvas y zonas)
        if p_res["ok"]:
            snap = (
                session.query(IntervalsAthleteSnapshot)
                .filter(IntervalsAthleteSnapshot.member_id == int(member_id))
                .first()
            )
            if not snap:
                snap = IntervalsAthleteSnapshot(member_id=int(member_id))
                session.add(snap)

            snap.intervals_id = aid
            snap.intervals_name = p_res.get("intervals_name")
            snap.ride_ftp = p_res.get("ride_ftp")
            snap.ride_eftp = p_res.get("ride_eftp")
            snap.ride_mftp = p_res.get("ride_mftp")
            snap.ride_w_prime = p_res.get("ride_w_prime")
            snap.ride_pmax = p_res.get("ride_pmax")
            snap.ride_lthr = p_res.get("ride_lthr")
            snap.ride_max_hr = p_res.get("ride_max_hr")
            snap.ride_weight_kg = p_res.get("weight_kg")
            snap.run_ftp = p_res.get("run_ftp")
            snap.run_eftp = p_res.get("run_eftp")
            snap.run_mftp = p_res.get("run_mftp")
            snap.run_lthr = p_res.get("run_lthr")
            snap.run_max_hr = p_res.get("run_max_hr")
            snap.run_threshold_pace_ms = p_res.get("run_threshold_pace_ms")
            snap.power_zones_json = json.dumps(p_res.get("power_zones") or {}, ensure_ascii=False)
            snap.hr_zones_json = json.dumps(p_res.get("hr_zones") or {}, ensure_ascii=False)
            snap.power_curve_json = json.dumps(p_res.get("power_curves_ride") or {}, ensure_ascii=False)
            snap.run_power_curve_json = json.dumps(p_res.get("power_curves_run") or {}, ensure_ascii=False)
            snap.synced_at = now_ts

            # Completar datos biométricos vacíos en la ficha del socio si aún no estaban llenos
            if m:
                if not m.max_hr and (p_res.get("ride_max_hr") or p_res.get("run_max_hr")):
                    m.max_hr = int(p_res.get("ride_max_hr") or p_res.get("run_max_hr"))
                if not m.resting_hr and w_res.get("latest", {}).get("rhr"):
                    m.resting_hr = int(w_res["latest"]["rhr"])
                if not m.weight_kg and p_res.get("weight_kg"):
                    m.weight_kg = float(p_res["weight_kg"])
                if not m.run_cp_w and (p_res.get("run_mftp") or p_res.get("run_ftp")):
                    m.run_cp_w = float(p_res.get("run_mftp") or p_res.get("run_ftp"))

        session.commit()

    return {
        "ok": True,
        "member_name": m_name,
        "intervals_id": aid,
        "days_synced": upserted_days,
        "has_physiology": bool(p_res.get("ok")),
        "wellness_error": w_res.get("error") if not w_res.get("ok") else "",
        "physiology_error": p_res.get("error") if not p_res.get("ok") else "",
    }


def sync_all_linked_members(days: int = 60, smart_days: bool = False) -> Dict[str, Any]:
    """Sincroniza todos los socios del CRM que ya tengan `intervals_id` vinculado."""
    ensure_intervals_schema()
    with SessionLocal() as session:
        linked = (
            session.query(Member.id, Member.name, Member.intervals_id)
            .filter(Member.intervals_id.isnot(None), Member.intervals_id != "")
            .order_by(Member.name)
            .all()
        )
        existing_snaps = set()
        if smart_days and linked:
            mids = [r[0] for r in linked]
            existing_snaps = {
                r[0]
                for r in session.query(IntervalsAthleteSnapshot.member_id)
                .filter(IntervalsAthleteSnapshot.member_id.in_(mids))
                .all()
            }
    if not linked:
        return {"ok": False, "synced": 0, "failed": 0, "details": [], "error": "No hay socios vinculados todavía."}

    details = []
    ok_n = 0
    fail_n = 0
    for idx_m, (mid, mname, iid) in enumerate(linked):
        req_days = (days if mid in existing_snaps else max(days, 90)) if smart_days else days
        res = sync_member_from_intervals(mid, days=req_days)
        if res["ok"]:
            ok_n += 1
        else:
            fail_n += 1
        details.append({"member_id": mid, "name": mname, "intervals_id": iid, **res})
        if idx_m < len(linked) - 1:
            time.sleep(0.15)

    # Persistir marca de tiempo global en Neon para sincronizar el reloj de auto-sync (manual y automático)
    now_co = _colombia_now()
    if ok_n > 0:
        summary_txt = f"OK · {ok_n} atleta(s) actualizados" + (f" ({fail_n} con aviso)" if fail_n else "")
        set_club_setting("intervals_last_auto_sync_at", now_co.strftime("%Y-%m-%dT%H:%M:%S"))
        set_club_setting("intervals_last_auto_sync_summary", summary_txt)
    elif fail_n > 0:
        set_club_setting("intervals_last_auto_sync_summary", f"Error · {fail_n} atleta(s) sin respuesta")

    return {"ok": ok_n > 0, "synced": ok_n, "failed": fail_n, "details": details, "error": ""}


# ═════════════════════════════════════════════════════════════════════
#  SINCRONIZACIÓN AUTOMÁTICA PROGRAMADA (DEFAULT CADA 3 HORAS)
# ═════════════════════════════════════════════════════════════════════

def _parse_iso_colombia(raw: str) -> Optional[datetime]:
    txt = (raw or "").strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(txt[:19], fmt)
        except Exception:
            continue
    return None


def get_auto_sync_config() -> Dict[str, Any]:
    """Lee la configuración y estado de la sincronización automática de Intervals.icu."""
    raw_en = get_club_setting("intervals_auto_sync_enabled", "1").strip().lower()
    enabled = raw_en not in ("0", "false", "no", "off")

    raw_hrs = get_club_setting("intervals_auto_sync_hours", str(DEFAULT_AUTO_SYNC_HOURS)).strip()
    try:
        interval_hours = int(raw_hrs)
    except Exception:
        interval_hours = DEFAULT_AUTO_SYNC_HOURS
    if interval_hours < 1 or interval_hours > 24:
        interval_hours = DEFAULT_AUTO_SYNC_HOURS

    last_raw = get_club_setting("intervals_last_auto_sync_at", "")
    last_dt = _parse_iso_colombia(last_raw)
    summary = get_club_setting("intervals_last_auto_sync_summary", "")

    now_co = _colombia_now()
    next_dt = (last_dt + timedelta(hours=interval_hours)) if last_dt else None
    is_due = bool(enabled and (last_dt is None or now_co >= next_dt))

    thr = _AUTO_SYNC_RUNTIME.get("thread")
    scheduler_active = bool(thr is not None and thr.is_alive())

    return {
        "enabled": enabled,
        "interval_hours": interval_hours,
        "last_sync_at": last_dt,
        "last_sync_str": last_dt.strftime("%d/%m/%Y %H:%M") if last_dt else "",
        "last_sync_short": last_dt.strftime("%d/%m %H:%M") if last_dt else "",
        "next_sync_at": next_dt,
        "next_sync_short": next_dt.strftime("%d/%m %H:%M") if next_dt else "En breve",
        "summary": summary,
        "is_due": is_due,
        "is_running": bool(_AUTO_SYNC_RUNTIME.get("running")),
        "scheduler_active": scheduler_active,
    }


def save_auto_sync_config(enabled: bool, interval_hours: int = DEFAULT_AUTO_SYNC_HOURS) -> bool:
    """Guarda preferencia de auto-sync en Neon y despierta el hilo programador inmediatamente."""
    hrs = int(interval_hours)
    if hrs < 1:
        hrs = 1
    elif hrs > 24:
        hrs = 24
    ok = set_club_setting("intervals_auto_sync_enabled", "1" if enabled else "0")
    ok &= set_club_setting("intervals_auto_sync_hours", str(hrs))
    _SCHEDULER_WAKE_EVENT.set()
    return bool(ok)


def run_auto_sync_if_due(force: bool = False, days: int = 30) -> Dict[str, Any]:
    """
    Ejecuta la sincronización del equipo completo si ya transcurrió el intervalo configurado
    (3 horas por defecto). Thread-safe y sin solapamientos.
    """
    cfg = get_intervals_config()
    if not cfg["is_configured"]:
        return {"ran": False, "ok": False, "reason": "not_configured"}

    auto_cfg = get_auto_sync_config()
    if not force and not auto_cfg["enabled"]:
        return {"ran": False, "ok": False, "reason": "disabled"}
    if not force and not auto_cfg["is_due"]:
        return {"ran": False, "ok": True, "reason": "fresh"}

    if not _AUTO_SYNC_TEAM_LOCK.acquire(blocking=False):
        return {"ran": False, "ok": True, "reason": "already_running"}

    try:
        # Doble verificación dentro del lock por si otro hilo/proceso acaba de sincronizar
        if not force:
            fresh_cfg = get_auto_sync_config()
            if not fresh_cfg["enabled"] or not fresh_cfg["is_due"]:
                return {"ran": False, "ok": True, "reason": "fresh"}

        _AUTO_SYNC_RUNTIME["running"] = True
        _AUTO_SYNC_RUNTIME["started_at"] = _colombia_now()
        res = sync_all_linked_members(days=days, smart_days=True)
        return {"ran": True, **res}
    except Exception as exc:
        return {"ran": True, "ok": False, "error": str(exc)}
    finally:
        _AUTO_SYNC_RUNTIME["running"] = False
        _AUTO_SYNC_TEAM_LOCK.release()


def _get_member_lock(member_id: int) -> threading.Lock:
    mid = int(member_id)
    with _MEMBER_LOCKS_GUARD:
        lock = _MEMBER_SYNC_LOCKS.get(mid)
        if lock is None:
            lock = threading.Lock()
            _MEMBER_SYNC_LOCKS[mid] = lock
        return lock


def sync_member_if_stale(
    member_id: int,
    days: int = 30,
    max_age_hours: Optional[int] = None,
) -> bool:
    """
    Refresca un único atleta vinculado si su último `synced_at` superó el umbral de frescura
    (por defecto 3h). Ideal cuando un atleta abre su app después de que el servidor estuvo dormido.
    Retorna True si realizó una actualización exitosa.
    """
    if not member_id:
        return False

    mid = int(member_id)
    now_mono = time.monotonic()
    last_attempt = _MEMBER_LAST_ATTEMPT_MONO.get(mid, 0.0)
    if (now_mono - last_attempt) < _MEMBER_RETRY_COOLDOWN_SECS:
        return False

    cfg = get_intervals_config()
    if not cfg["is_configured"]:
        return False

    auto_cfg = get_auto_sync_config()
    if not auto_cfg["enabled"]:
        return False

    hrs = int(max_age_hours) if max_age_hours is not None else int(auto_cfg["interval_hours"])
    ensure_intervals_schema()

    try:
        with SessionLocal() as session:
            m_row = session.query(Member.intervals_id).filter(Member.id == mid).first()
            if not m_row or not (m_row[0] or "").strip():
                return False
            snap_dt = (
                session.query(IntervalsAthleteSnapshot.synced_at)
                .filter(IntervalsAthleteSnapshot.member_id == mid)
                .scalar()
            )
    except Exception:
        return False

    now_co = _colombia_now()
    if snap_dt is not None and (now_co - snap_dt) < timedelta(hours=hrs):
        return False

    m_lock = _get_member_lock(mid)
    if not m_lock.acquire(blocking=False):
        return False

    try:
        _MEMBER_LAST_ATTEMPT_MONO[mid] = time.monotonic()
        req_days = days if snap_dt is not None else max(days, 90)
        res = sync_member_from_intervals(mid, days=req_days)
        return bool(res.get("ok"))
    except Exception:
        return False
    finally:
        m_lock.release()


def _auto_sync_daemon_loop() -> None:
    """
    Bucle daemon eficiente para Neon: duerme exactamente hasta la próxima ventana de 3 horas
    sin consultar la base de datos en el intermedio (permitiendo que Neon auto-suspenda).
    """
    _SCHEDULER_WAKE_EVENT.wait(timeout=5.0)
    while True:
        try:
            _SCHEDULER_WAKE_EVENT.clear()
            cfg = get_intervals_config()
            auto_cfg = get_auto_sync_config()
            interval_secs = max(3600, int(auto_cfg["interval_hours"]) * 3600)

            if not cfg["is_configured"] or not auto_cfg["enabled"]:
                _SCHEDULER_WAKE_EVENT.wait(timeout=1800)
                continue

            if auto_cfg["is_due"]:
                res = run_auto_sync_if_due(days=30)
                if res.get("ok") or res.get("reason") == "fresh" or not res.get("ran"):
                    wait_s = interval_secs
                else:
                    # Error transitorio de red o sin socios vinculados: reintentar en 30 min
                    wait_s = 1800
            else:
                next_dt = auto_cfg["next_sync_at"]
                rem = (next_dt - _colombia_now()).total_seconds() if next_dt else interval_secs
                wait_s = max(60.0, min(rem + 15.0, float(interval_secs)))

            _SCHEDULER_WAKE_EVENT.wait(timeout=wait_s)
        except Exception as exc:
            print(f"[Intervals Auto-Sync] Error en hilo programador: {exc}")
            _SCHEDULER_WAKE_EVENT.wait(timeout=600)


def ensure_intervals_auto_sync_started() -> bool:
    """Inicia una única instancia del hilo daemon de sincronización cada 3h por proceso."""
    with _SCHEDULER_START_LOCK:
        thr = _AUTO_SYNC_RUNTIME.get("thread")
        if thr is not None and thr.is_alive():
            return True
        t = threading.Thread(
            target=_auto_sync_daemon_loop,
            name="alphax-intervals-autosync",
            daemon=True,
        )
        t.start()
        _AUTO_SYNC_RUNTIME["thread"] = t
        return True


# ═════════════════════════════════════════════════════════════════════
#  LECTURA RÁPIDA DESDE NEON + MOTOR DE ALERTAS (28 DÍAS BASELINE)
# ═════════════════════════════════════════════════════════════════════

def _parse_json_safe(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def evaluate_member_intervals_alerts(wellness_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evalúa alertas de recuperación y sobrecarga comparando los últimos días
    contra la línea base personal de 28 días del atleta.
    `wellness_rows` debe venir ordenado descendente (más reciente primero).
    """
    if not wellness_rows:
        return {"alerts": [], "baselines": {}, "latest": {}}

    def _first(key: str):
        for r in wellness_rows:
            v = r.get(key)
            if v is not None:
                return v, r.get("date")
        return None, None

    lat_ctl, d_ctl = _first("ctl")
    lat_atl, _ = _first("atl")
    lat_tsb, _ = _first("tsb")
    lat_ramp, _ = _first("ramp_rate")
    lat_hrv, d_hrv = _first("hrv")
    lat_rhr, d_rhr = _first("resting_hr")
    lat_sleep_s, d_sleep = _first("sleep_secs")
    lat_sleep_sc, _ = _first("sleep_score")

    # Líneas base 28 días (usando últimos 28 registros disponibles)
    recent_28 = wellness_rows[:28]
    hrv_vals = [float(r["hrv"]) for r in recent_28 if r.get("hrv") is not None]
    rhr_vals = [float(r["resting_hr"]) for r in recent_28 if r.get("resting_hr") is not None]
    slp_vals = [float(r["sleep_secs"]) / 3600.0 for r in recent_28 if r.get("sleep_secs") is not None and r["sleep_secs"] > 0]

    hrv_base = round(statistics.mean(hrv_vals), 1) if len(hrv_vals) >= 3 else None
    rhr_base = round(statistics.mean(rhr_vals), 1) if len(rhr_vals) >= 3 else None
    slp_base_h = round(statistics.mean(slp_vals), 2) if len(slp_vals) >= 3 else None

    alerts: List[Dict[str, str]] = []

    # 1. Fatiga / Sobrecarga (TSB y Ramp Rate)
    if lat_tsb is not None:
        if lat_tsb <= -25.0:
            alerts.append({
                "severity": "critical",
                "title": f"Sobrecarga Crítica (TSB {lat_tsb:+.1f})",
                "detail": f"Fatiga muy alta (ATL {lat_atl or 0:.0f} vs CTL {lat_ctl or 0:.0f}). Priorizar descarga.",
            })
        elif lat_tsb <= -18.0 and (lat_ramp is not None and lat_ramp >= 7.0):
            alerts.append({
                "severity": "warning",
                "title": f"Carga Aguda Elevada (TSB {lat_tsb:+.1f} · Ramp +{lat_ramp:.1f})",
                "detail": "Subida rápida de carga semanal; vigilar asimilación.",
            })
    if lat_ramp is not None and lat_ramp >= 8.5 and not any("Sobrecarga" in a["title"] for a in alerts):
        alerts.append({
            "severity": "warning",
            "title": f"Ramp Rate Alto (+{lat_ramp:.1f} CTL/sem)",
            "detail": "Incremento semanal elevado; controlar riesgo de lesión/fatiga.",
        })

    # 2. Caída de HRV respecto a línea base personal 28d
    if lat_hrv is not None and hrv_base and hrv_base > 0:
        hrv_ratio = lat_hrv / hrv_base
        if hrv_ratio < 0.82:
            pct_drop = int(round((1.0 - hrv_ratio) * 100))
            alerts.append({
                "severity": "critical",
                "title": f"HRV Baja ({lat_hrv:.0f} ms · −{pct_drop}% vs base {hrv_base:.0f})",
                "detail": "Sistema nervioso autónomo bajo estrés o recuperación incompleta.",
            })

    # 3. Subida de FC en Reposo (RHR) respecto a base 28d
    if lat_rhr is not None and rhr_base and (lat_rhr - rhr_base) >= 5.0:
        alerts.append({
            "severity": "critical",
            "title": f"RHR Elevada ({lat_rhr} lpm · +{lat_rhr - rhr_base:.0f} vs base {rhr_base:.0f})",
            "detail": "Posible fatiga acumulada, estrés sistémico o inicio de resfriado.",
        })

    # 4. Déficit de Sueño (última noche < 5.5h o score < 60, o 2+ de últimas 3 noches < 6h)
    last_3_slp = [float(r["sleep_secs"]) / 3600.0 for r in wellness_rows[:3] if r.get("sleep_secs") is not None and r["sleep_secs"] > 0]
    short_nights = sum(1 for h in last_3_slp if h < 6.0)
    lat_sleep_h = (float(lat_sleep_s) / 3600.0) if (lat_sleep_s and lat_sleep_s > 0) else None
    if (lat_sleep_h is not None and lat_sleep_h < 5.5) or (lat_sleep_sc is not None and lat_sleep_sc < 58):
        sc_txt = f" · Score {lat_sleep_sc}" if lat_sleep_sc is not None else ""
        alerts.append({
            "severity": "critical",
            "title": f"Déficit de Sueño ({format_sleep_hms(lat_sleep_s)}{sc_txt})",
            "detail": "Descanso nocturno insuficiente; compromete recuperación hormonal y muscular.",
        })
    elif short_nights >= 2:
        alerts.append({
            "severity": "warning",
            "title": f"Sueño Corto Acumulado ({short_nights}/3 noches < 6h)",
            "detail": f"Última noche: {format_sleep_hms(lat_sleep_s)}. Vigilar fatiga.",
        })

    return {
        "alerts": alerts,
        "baselines": {
            "hrv_28d": hrv_base,
            "rhr_28d": rhr_base,
            "sleep_28d_h": slp_base_h,
        },
        "latest": {
            "ctl": lat_ctl,
            "atl": lat_atl,
            "tsb": lat_tsb,
            "ramp_rate": lat_ramp,
            "load_date": d_ctl,
            "hrv": lat_hrv,
            "hrv_date": d_hrv,
            "rhr": lat_rhr,
            "rhr_date": d_rhr,
            "sleep_secs": lat_sleep_s,
            "sleep_str": format_sleep_hms(lat_sleep_s),
            "sleep_score": lat_sleep_sc,
            "sleep_date": d_sleep,
        },
    }


def load_member_intervals_data(member_id: int, days: int = 90) -> Dict[str, Any]:
    """Carga rápida desde Neon PostgreSQL de Wellness + Snapshot Fisiológico + Alertas de un atleta."""
    ensure_intervals_schema()
    cutoff = _colombia_today() - timedelta(days=max(7, int(days or 90)))

    with SessionLocal() as session:
        m = session.query(Member).filter(Member.id == int(member_id)).first()
        if not m:
            return {"linked": False, "intervals_id": None, "wellness": [], "snapshot": None, "eval": {"alerts": [], "baselines": {}, "latest": {}}}
        iid = (getattr(m, "intervals_id", None) or "").strip() or None

        w_objs = (
            session.query(IntervalsWellness)
            .filter(IntervalsWellness.member_id == int(member_id), IntervalsWellness.date >= cutoff)
            .order_by(IntervalsWellness.date.desc())
            .all()
        )
        snap_obj = (
            session.query(IntervalsAthleteSnapshot)
            .filter(IntervalsAthleteSnapshot.member_id == int(member_id))
            .first()
        )

        w_list = [
            {
                "date": w.date.strftime("%Y-%m-%d"),
                "date_obj": w.date,
                "ctl": w.ctl,
                "atl": w.atl,
                "tsb": w.tsb,
                "ramp_rate": w.ramp_rate,
                "hrv": w.hrv,
                "hrv_sdnn": w.hrv_sdnn,
                "resting_hr": w.resting_hr,
                "sleep_secs": w.sleep_secs,
                "sleep_hours": round(w.sleep_secs / 3600.0, 2) if (w.sleep_secs and w.sleep_secs > 0) else None,
                "sleep_str": format_sleep_hms(w.sleep_secs),
                "sleep_score": w.sleep_score,
                "readiness": w.readiness,
                "weight_kg": w.weight_kg,
                "stress": w.stress,
                "spo2": w.spo2,
                "vo2max": w.vo2max,
            }
            for w in w_objs
        ]

        snap_dict = None
        if snap_obj:
            snap_dict = {
                "intervals_id": snap_obj.intervals_id,
                "intervals_name": snap_obj.intervals_name,
                "ride_ftp": snap_obj.ride_ftp,
                "ride_eftp": snap_obj.ride_eftp,
                "ride_mftp": snap_obj.ride_mftp,
                "ride_w_prime": snap_obj.ride_w_prime,
                "ride_pmax": snap_obj.ride_pmax,
                "ride_lthr": snap_obj.ride_lthr,
                "ride_max_hr": snap_obj.ride_max_hr,
                "ride_weight_kg": snap_obj.ride_weight_kg,
                "run_ftp": snap_obj.run_ftp,
                "run_eftp": snap_obj.run_eftp,
                "run_mftp": snap_obj.run_mftp,
                "run_lthr": snap_obj.run_lthr,
                "run_max_hr": snap_obj.run_max_hr,
                "run_threshold_pace_ms": snap_obj.run_threshold_pace_ms,
                "power_zones": _parse_json_safe(snap_obj.power_zones_json, {}),
                "hr_zones": _parse_json_safe(snap_obj.hr_zones_json, {}),
                "power_curves_ride": _parse_json_safe(snap_obj.power_curve_json, {}),
                "power_curves_run": _parse_json_safe(snap_obj.run_power_curve_json, {}),
                "synced_at": snap_obj.synced_at.strftime("%d/%m/%Y %H:%M") if snap_obj.synced_at else "",
            }

    ev = evaluate_member_intervals_alerts(w_list)
    return {
        "linked": bool(iid),
        "intervals_id": iid,
        "wellness": w_list,
        "snapshot": snap_dict,
        "eval": ev,
    }


def get_dashboard_intervals_overview() -> List[Dict[str, Any]]:
    """Resumen de todos los atletas vinculados con sus últimos datos de Garmin/Intervals y alertas."""
    ensure_intervals_schema()
    cutoff = _colombia_today() - timedelta(days=35)
    rows_out: List[Dict[str, Any]] = []

    with SessionLocal() as session:
        linked_members = (
            session.query(Member)
            .filter(Member.intervals_id.isnot(None), Member.intervals_id != "")
            .order_by(Member.name)
            .all()
        )
        if not linked_members:
            return []

        mids = [m.id for m in linked_members]
        all_w = (
            session.query(IntervalsWellness)
            .filter(IntervalsWellness.member_id.in_(mids), IntervalsWellness.date >= cutoff)
            .order_by(IntervalsWellness.date.desc())
            .all()
        )
        all_snaps = (
            session.query(IntervalsAthleteSnapshot)
            .filter(IntervalsAthleteSnapshot.member_id.in_(mids))
            .all()
        )

        w_by_mid: Dict[int, List[Dict[str, Any]]] = {mid: [] for mid in mids}
        for w in all_w:
            w_by_mid[w.member_id].append({
                "date": w.date.strftime("%Y-%m-%d"),
                "ctl": w.ctl,
                "atl": w.atl,
                "tsb": w.tsb,
                "ramp_rate": w.ramp_rate,
                "hrv": w.hrv,
                "resting_hr": w.resting_hr,
                "sleep_secs": w.sleep_secs,
                "sleep_score": w.sleep_score,
            })
        snap_by_mid = {s.member_id: s for s in all_snaps}

        for m in linked_members:
            w_list = w_by_mid.get(m.id) or []
            ev = evaluate_member_intervals_alerts(w_list)
            lat = ev["latest"]
            snap = snap_by_mid.get(m.id)
            rows_out.append({
                "member_id": m.id,
                "name": m.name,
                "group": m.group or "AlphaX",
                "intervals_id": m.intervals_id,
                "latest": lat,
                "baselines": ev["baselines"],
                "alerts": ev["alerts"],
                "mftp": (snap.ride_mftp or snap.ride_eftp or snap.ride_ftp) if snap else None,
                "synced_at": snap.synced_at.strftime("%d/%m %H:%M") if (snap and snap.synced_at) else "",
                "has_data": bool(w_list),
            })

    # Ordenar primero los que tienen alertas críticas, luego con datos recientes
    rows_out.sort(key=lambda x: (-len(x["alerts"]), not x["has_data"], x["name"].lower()))
    return rows_out
