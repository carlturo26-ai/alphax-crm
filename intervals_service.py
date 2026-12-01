"""
intervals_service.py — Integración oficial con Intervals.icu REST API v1
para AlphaX CRM (Sueño, HRV, RHR/FCR, CTL, ATL, TSB y métricas de salud).

Usa únicamente la biblioteca estándar de Python (`urllib`, `base64`, `json`),
sin dependencias externas, y guarda la configuración de forma centralizada en
`ClubSetting` (Neon PostgreSQL / SQLite) o `st.secrets`.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta, timezone
import json
import os
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

from database import get_club_setting, set_club_setting

INTERVALS_BASE_URL = "https://intervals.icu/api/v1"


def _colombia_today() -> date:
    return datetime.now(timezone(timedelta(hours=-5))).date()


# ═════════════════════════════════════════════════════════════════════
#  CONFIGURACIÓN EN BASE DE DATOS CENTRAL (ClubSetting / st.secrets)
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
    timeout: int = 15,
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
        qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        if qs:
            url = f"{url}?{qs}"

    token = base64.b64encode(f"API_KEY:{key_clean}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Basic {token}",
            "Accept": "application/json",
            "User-Agent": "AlphaX-CRM/2.35",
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
            msg = "403 Sin permiso: Intervals.icu restringe este recurso para la API Key usada."
        elif code == 404:
            msg = "404 No encontrado: revisa el Athlete ID (ej. i12345 o 0)."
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
    """
    Lista todos los atletas vinculados a la cuenta Coach de Intervals.icu.
    Combina `/athlete/{id}/athlete-summary.json` (con CTL/ATL/TSB recientes)
    y `/athletes` como respaldo para no perder ningún atleta.
    """
    cid = (coach_id or "0").strip() or "0"
    today = _colombia_today()
    start_s = (today - timedelta(days=7)).isoformat()
    end_s = today.isoformat()

    athletes_by_id: Dict[str, Dict[str, Any]] = {}
    used_endpoint = ""
    errors: List[str] = []

    # 1. Intentar athlete-summary.json (es la vista exacta de Coach -> Atletas con CTL/ATL/TSB)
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
            ctl_v = item.get("fitness")
            if ctl_v is None:
                ctl_v = item.get("ctl")
            atl_v = item.get("fatigue")
            if atl_v is None:
                atl_v = item.get("atl")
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
                "summary_ctl": ctl_v,
                "summary_atl": atl_v,
                "summary_tsb": tsb_v,
                "eftp": item.get("eftp"),
                "date": str(item.get("date") or ""),
            }
    elif err_s:
        errors.append(f"athlete-summary: {err_s}")

    # 2. Complementar o respaldar con GET /athletes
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


# ═════════════════════════════════════════════════════════════════════
#  EXTRACCIÓN Y DIAGNÓSTICO DE WELLNESS (SUEÑO, HRV, RHR, CTL, ATL, TSB)
# ═════════════════════════════════════════════════════════════════════

def _fmt_sleep_hms(sleep_secs: Any) -> str:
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


def _safe_round(val: Any, ndigits: int = 1) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        v = float(val)
        return round(v, ndigits)
    except Exception:
        return None


def fetch_athlete_wellness(
    api_key: str,
    athlete_id: str = "0",
    days: int = 14,
) -> Dict[str, Any]:
    """
    Descarga los registros diarios de Wellness de un atleta en Intervals.icu
    (`/api/v1/athlete/{id}/wellness`) y devuelve:
      - `ok`, `status`, `error`
      - `rows`: lista cronológica descendente (más reciente primero)
      - `latest`: último valor no nulo encontrado para cada métrica clave
      - `availability`: dict booleano de qué campos llegaron (`sleep`, `hrv`, `rhr`, `ctl`, `atl`, `tsb`)
    """
    aid = (athlete_id or "0").strip() or "0"
    days_clean = max(1, min(90, int(days or 14)))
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
            "availability": {
                "sleep": False,
                "hrv": False,
                "rhr": False,
                "ctl": False,
                "atl": False,
                "tsb": False,
            },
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

        ctl = _safe_round(rec.get("ctl"), 1)
        atl = _safe_round(rec.get("atl"), 1)
        tsb = round(ctl - atl, 1) if (ctl is not None and atl is not None) else None
        ramp = _safe_round(rec.get("rampRate"), 1)
        hrv = _safe_round(rec.get("hrv"), 1)
        hrv_sdnn = _safe_round(rec.get("hrvSDNN"), 1)
        rhr = _safe_round(rec.get("restingHR"), 0)
        sleep_secs = _safe_round(rec.get("sleepSecs"), 0)
        sleep_score = _safe_round(rec.get("sleepScore"), 0)
        sleep_quality = rec.get("sleepQuality")
        readiness = _safe_round(rec.get("readiness"), 0)
        weight = _safe_round(rec.get("weight"), 1)
        stress = rec.get("stress")
        spo2 = _safe_round(rec.get("spO2"), 1)
        vo2max = _safe_round(rec.get("vo2max"), 1)

        rows.append({
            "Fecha": str(rec.get("id") or ""),
            "CTL": ctl,
            "ATL": atl,
            "TSB": tsb,
            "Ramp": ramp,
            "HRV (ms)": hrv,
            "HRV SDNN": hrv_sdnn,
            "RHR (lpm)": int(rhr) if rhr is not None else None,
            "Sueño": _fmt_sleep_hms(sleep_secs),
            "sleep_secs": sleep_secs,
            "Score Sueño": int(sleep_score) if sleep_score is not None else None,
            "Calidad Sueño": sleep_quality,
            "Readiness": int(readiness) if readiness is not None else None,
            "Peso (kg)": weight,
            "Estrés": stress,
            "SpO2 (%)": spo2,
            "VO2max": vo2max,
        })

    # Más reciente primero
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
    max_athletes: int = 25,
) -> List[Dict[str, Any]]:
    """
    Audita hasta `max_athletes` atletas entrenados usando la API Key del Coach
    para mostrar exactamente qué métricas llegan de cada atleta.
    """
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
