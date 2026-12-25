"""
intervals_ui.py — Interfaz visual interactiva de Salud, Carga (PMC), mFTP,
Curva de Potencia (MMP) y Zonas (Potencia + FC) sincronizados desde Garmin / Intervals.icu.

Reutilizable en:
  - Analíticas AlphaX (Admin CRM)
  - Portal / App del Atleta
  - Dashboard (alertas en rojo de recuperación y fatiga)
  - Configuración (credenciales Coach + vinculación automática de atletas + sincronización masiva)
"""

from __future__ import annotations

import html
import importlib
from typing import Any, Callable, Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import intervals_service as _icu_mod

UI_VERSION = "2026-12-24-interactive"
_PLOTLY_SCRUB_CONFIG = {
    "displayModeBar": False,
    "scrollZoom": False,
    "doubleClick": False,
    "responsive": True,
}


def _svc():
    global _icu_mod
    if getattr(_icu_mod, "SERVICE_VERSION", "") != "2026-12-24-auto3h":
        _icu_mod = importlib.reload(_icu_mod)
    return _icu_mod


def _render_html(markup: str) -> None:
    if hasattr(st, "html"):
        st.html(markup)
    else:
        st.markdown(markup, unsafe_allow_html=True)


def _fmt_pace_from_ms(speed_ms: Optional[float]) -> str:
    if not speed_ms or speed_ms <= 0.5:
        return "—"
    sec_km = int(round(1000.0 / float(speed_ms)))
    return f"{sec_km // 60}:{sec_km % 60:02d} /km"


# ═════════════════════════════════════════════════════════════════════
#  GRÁFICAS PLOTLY (PMC + RECUPERACIÓN + CURVA DE POTENCIA MMP)
# ═════════════════════════════════════════════════════════════════════

def _build_pmc_figure(wellness_asc: List[Dict[str, Any]]) -> go.Figure:
    """Gráfica PMC de 2 paneles: Arriba CTL/ATL, Abajo TSB con zonas sombreadas."""
    dates = [r["date"] for r in wellness_asc]
    ctls = [r.get("ctl") for r in wellness_asc]
    atls = [r.get("atl") for r in wellness_asc]
    tsbs = [r.get("tsb") for r in wellness_asc]

    tsb_clean = [v for v in tsbs if v is not None]
    tsb_min = min([-30.0] + [v - 6.0 for v in tsb_clean])
    tsb_max = max([28.0] + [v + 6.0 for v in tsb_clean])

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.09,
        row_heights=[0.60, 0.40],
        subplot_titles=("📈 Fitness (CTL) y Fatiga (ATL)", "⚖️ Forma / Frescura (TSB = CTL − ATL)"),
    )

    # Panel 1: CTL (Azul TrainingPeaks) & ATL (Fucsia TrainingPeaks)
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=ctls,
            name="Fitness (CTL)",
            mode="lines",
            line=dict(color="#38BDF8", width=3),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.12)",
            hovertemplate="<span style='color:#38BDF8'>●</span> Fitness (CTL): <b>%{y:.1f}</b><extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=atls,
            name="Fatiga (ATL)",
            mode="lines",
            line=dict(color="#EC4899", width=2.5),
            hovertemplate="<span style='color:#F472B6'>●</span> Fatiga (ATL): <b>%{y:.1f}</b><extra></extra>",
        ),
        row=1,
        col=1,
    )

    # Panel 2: Zonas sombreadas TSB (usando trazas rellenas de ancho completo x=[dates[0], dates[-1]])
    if len(dates) >= 2:
        x_span = [dates[0], dates[-1], dates[-1], dates[0], dates[0]]
        tsb_bands = [
            (5.0, min(25.0, tsb_max), "rgba(0, 230, 118, 0.16)"),       # Fresco / Carrera
            (-10.0, 5.0, "rgba(0, 176, 255, 0.12)"),                    # Gris / Transición
            (-25.0, -10.0, "rgba(255, 193, 7, 0.14)"),                  # Óptimo carga
            (tsb_min, -25.0, "rgba(255, 75, 75, 0.20)"),                # Riesgo sobrecarga
        ]
        for y0, y1, fcol in tsb_bands:
            if y1 > y0:
                fig.add_trace(
                    go.Scatter(
                        x=x_span,
                        y=[y0, y0, y1, y1, y0],
                        mode="none",
                        fill="toself",
                        fillcolor=fcol,
                        hoverinfo="skip",
                        showlegend=False,
                    ),
                    row=2,
                    col=1,
                )

    fig.add_trace(
        go.Scatter(
            x=dates,
            y=tsbs,
            name="Forma (TSB)",
            mode="lines+markers",
            line=dict(color="#FACC15", width=2.6),
            marker=dict(size=4, color="#FACC15"),
            hovertemplate="<span style='color:#FACC15'>●</span> Forma (TSB): <b>%{y:+.1f}</b><extra></extra>",
        ),
        row=2,
        col=1,
    )

    # Unificar todos los trazos sobre un único eje X ("x") para que `hoversubplots="axis"`
    # sincronice la línea vertical guía y muestre CTL (azul), ATL (fucsia) y TSB (amarillo)
    # juntos al deslizar el dedo o mouse en cualquiera de los dos paneles, sin hacer zoom.
    fig.update_traces(xaxis="x")
    fig.update_layout(
        paper_bgcolor="#0F1624",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E2E8F0", size=11),
        height=440,
        margin=dict(l=10, r=10, t=44, b=22),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="center", x=0.5, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
        hoversubplots="axis",
        hoverdistance=100,
        spikedistance=-1,
        dragmode=False,
        xaxis=dict(
            anchor="y2",
            domain=[0.0, 1.0],
            showticklabels=True,
            showgrid=False,
            fixedrange=True,
            showspikes=True,
            spikemode="across",
            spikesnap="cursor",
            spikecolor="rgba(0, 238, 255, 0.70)",
            spikethickness=1.5,
            spikedash="dot",
            tickfont=dict(color="#CBD5E1", size=10),
        ),
        xaxis2=dict(visible=False, fixedrange=True),
        hoverlabel=dict(
            bgcolor="rgba(11, 16, 28, 0.96)",
            bordercolor="#38BDF8",
            font=dict(color="#F8FAFC", size=12),
        ),
    )
    fig.update_yaxes(
        showgrid=True,
        fixedrange=True,
        gridcolor="rgba(255,255,255,0.08)",
        tickfont=dict(color="#CBD5E1", size=10),
    )
    fig.update_yaxes(range=[tsb_min, tsb_max], fixedrange=True, row=2, col=1)
    return fig


def _build_recovery_figure(wellness_asc: List[Dict[str, Any]], baselines: Dict[str, Any]) -> go.Figure:
    """Gráfica de 2 paneles: Arriba HRV (ms) + RHR (lpm); Abajo Sueño (horas) + Sleep Score."""
    dates = [r["date"] for r in wellness_asc]
    hrvs = [r.get("hrv") for r in wellness_asc]
    rhrs = [r.get("resting_hr") for r in wellness_asc]
    slp_h = [r.get("sleep_hours") for r in wellness_asc]
    slp_sc = [r.get("sleep_score") for r in wellness_asc]

    # Media móvil 7 días de HRV
    hrv_ma7: List[Optional[float]] = []
    for i in range(len(hrvs)):
        win = [v for v in hrvs[max(0, i - 6) : i + 1] if v is not None]
        hrv_ma7.append(round(sum(win) / len(win), 1) if win else None)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.11,
        row_heights=[0.52, 0.48],
        specs=[[{"secondary_y": True}], [{"secondary_y": True}]],
        subplot_titles=("❤️ HRV Nocturna (ms) vs FC en Reposo (lpm)", "😴 Horas de Sueño y Puntaje Garmin (0–100)"),
    )

    # Panel 1: HRV & RHR
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=hrvs,
            name="HRV (ms)",
            mode="lines+markers",
            line=dict(color="#00FF88", width=2.2),
            marker=dict(size=5, color="#00FF88"),
            hovertemplate="HRV: <b>%{y:.0f} ms</b><extra></extra>",
        ),
        row=1,
        col=1,
        secondary_y=False,
    )
    if any(v is not None for v in hrv_ma7):
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=hrv_ma7,
                name="HRV Prom 7d",
                mode="lines",
                line=dict(color="rgba(0, 255, 136, 0.45)", width=2, dash="dash"),
                hovertemplate="HRV 7d: <b>%{y:.1f} ms</b><extra></extra>",
            ),
            row=1,
            col=1,
            secondary_y=False,
        )
    if any(v is not None for v in rhrs):
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=rhrs,
                name="RHR (lpm)",
                mode="lines+markers",
                line=dict(color="#FF5252", width=2),
                marker=dict(size=4, color="#FF5252"),
                hovertemplate="RHR: <b>%{y:.0f} lpm</b><extra></extra>",
            ),
            row=1,
            col=1,
            secondary_y=True,
        )

    # Panel 2: Horas de Sueño + Score
    bar_colors = [
        ("#00FF88" if (h is not None and h >= 7.0) else ("#00EEFF" if (h is not None and h >= 6.0) else "#FF4B4B"))
        for h in slp_h
    ]
    fig.add_trace(
        go.Bar(
            x=dates,
            y=slp_h,
            name="Sueño (h)",
            marker_color=bar_colors,
            opacity=0.82,
            hovertemplate="Sueño: <b>%{y:.2f} h</b><extra></extra>",
        ),
        row=2,
        col=1,
        secondary_y=False,
    )
    if any(v is not None for v in slp_sc):
        fig.add_trace(
            go.Scatter(
                x=dates,
                y=slp_sc,
                name="Score Sueño",
                mode="lines+markers",
                line=dict(color="#FFD700", width=2),
                marker=dict(size=4, color="#FFD700"),
                hovertemplate="Score: <b>%{y:.0f}/100</b><extra></extra>",
            ),
            row=2,
            col=1,
            secondary_y=True,
        )

    fig.update_traces(xaxis="x")
    fig.update_layout(
        paper_bgcolor="#0F1624",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E2E8F0", size=11),
        height=450,
        margin=dict(l=10, r=10, t=44, b=22),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="center", x=0.5, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
        hoversubplots="axis",
        hoverdistance=100,
        spikedistance=-1,
        dragmode=False,
        xaxis=dict(
            anchor="y3",
            domain=[0.0, 1.0],
            showticklabels=True,
            showgrid=False,
            fixedrange=True,
            showspikes=True,
            spikemode="across",
            spikesnap="cursor",
            spikecolor="rgba(0, 238, 255, 0.60)",
            spikethickness=1.3,
            spikedash="dot",
            tickfont=dict(color="#CBD5E1", size=10),
        ),
        xaxis2=dict(visible=False, fixedrange=True),
        hoverlabel=dict(bgcolor="rgba(11, 16, 28, 0.96)", bordercolor="#00EEFF", font=dict(color="#F8FAFC", size=12)),
    )
    fig.update_yaxes(showgrid=True, fixedrange=True, gridcolor="rgba(255,255,255,0.08)", tickfont=dict(color="#CBD5E1", size=10))
    fig.update_yaxes(title_text="HRV (ms)", fixedrange=True, row=1, col=1, secondary_y=False, title_font=dict(color="#00FF88", size=10))
    fig.update_yaxes(title_text="RHR (lpm)", fixedrange=True, row=1, col=1, secondary_y=True, showgrid=False, title_font=dict(color="#FF5252", size=10))
    fig.update_yaxes(title_text="Horas", fixedrange=True, row=2, col=1, secondary_y=False, title_font=dict(color="#00EEFF", size=10))
    fig.update_yaxes(title_text="Score", fixedrange=True, row=2, col=1, secondary_y=True, range=[0, 105], showgrid=False, title_font=dict(color="#FFD700", size=10))
    return fig


def _build_power_curve_figure(
    curves_dict: Dict[str, Any],
    unit_mode: str = "W",
    mftp_w: Optional[float] = None,
    weight_kg: Optional[float] = None,
) -> Optional[go.Figure]:
    """Curva de Potencia (MMP) en escala logarítmica comparando 42 días vs 1 Año."""
    if not curves_dict:
        return None
    svc = _svc()
    fig = go.Figure()
    palette = [
        ("#00EEFF", "solid", 3.2, "rgba(0, 238, 255, 0.14)"),
        ("#FFD700", "dash", 2.4, "rgba(255, 215, 0, 0.05)"),
        ("#00FF88", "dot", 2.0, None),
    ]
    has_trace = False
    for idx, (label, c_data) in enumerate(curves_dict.items()):
        secs = c_data.get("secs") or []
        vals = (c_data.get("wkg") if unit_mode == "W/kg" else c_data.get("watts")) or []
        pairs = [(s, v) for s, v in zip(secs, vals) if s and v is not None]
        if not pairs:
            continue
        xs = [p[0] for p in pairs]
        ys = [p[1] for p in pairs]
        texts = [svc.format_dur_label(s) for s in xs]
        col, dash_style, lw, fillc = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                name=label,
                mode="lines+markers",
                line=dict(color=col, width=lw, dash=dash_style),
                marker=dict(size=5, color=col),
                fill="tozeroy" if (idx == 0 and fillc) else None,
                fillcolor=fillc if idx == 0 else None,
                customdata=texts,
                hovertemplate=(
                    f"<b>{label}</b><br>Duración: <b>%{{customdata}}</b><br>"
                    + ("Potencia: <b>%{y:.2f} W/kg</b>" if unit_mode == "W/kg" else "Potencia: <b>%{y:.0f} W</b>")
                    + "<extra></extra>"
                ),
            )
        )
        has_trace = True

    if not has_trace:
        return None

    # Línea de referencia horizontal para mFTP
    if mftp_w and mftp_w > 30:
        ref_val = (mftp_w / weight_kg) if (unit_mode == "W/kg" and weight_kg and weight_kg > 25) else mftp_w
        ref_lbl = f"mFTP {ref_val:.2f} W/kg" if unit_mode == "W/kg" else f"mFTP {ref_val:.0f} W"
        fig.add_hline(
            y=ref_val,
            line_dash="dot",
            line_color="#FF6B9D",
            line_width=1.6,
            annotation_text=ref_lbl,
            annotation_position="top right",
            annotation_font=dict(color="#FF6B9D", size=11),
        )

    tick_vals = [5, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200]
    tick_text = ["5s", "15s", "30s", "1m", "2m", "5m", "10m", "20m", "30m", "1h", "2h"]

    fig.update_layout(
        title=dict(
            text=f"⚡ Curva de Potencia Máxima (MMP · {unit_mode})",
            x=0.5,
            xanchor="center",
            font=dict(color="#00EEFF", size=14, weight="bold"),
        ),
        paper_bgcolor="#0F1624",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E2E8F0", size=11),
        height=340,
        margin=dict(l=12, r=12, t=48, b=16),
        xaxis=dict(
            type="log",
            tickmode="array",
            tickvals=tick_vals,
            ticktext=tick_text,
            title="Duración del Esfuerzo (escala logarítmica)",
            gridcolor="rgba(255,255,255,0.08)",
            showgrid=True,
            fixedrange=True,
        ),
        yaxis=dict(
            title="W/kg" if unit_mode == "W/kg" else "Vatios (W)",
            gridcolor="rgba(255,255,255,0.08)",
            showgrid=True,
            fixedrange=True,
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
        dragmode=False,
    )
    return fig


# ═════════════════════════════════════════════════════════════════════
#  1) PESTAÑA COMPLETA DE ATLETA (ANALÍTICAS ALPHAX Y APP ATLETAS)
# ═════════════════════════════════════════════════════════════════════

def render_athlete_intervals_tab(
    member_id: int,
    athlete_name: str,
    is_admin: bool = True,
    key_prefix: str = "icu_ath",
) -> None:
    """Renderiza el tablero completo de Salud, Carga PMC, mFTP, Curva de Potencia y Zonas."""
    svc = _svc()
    try:
        svc.ensure_intervals_auto_sync_started()
        svc.sync_member_if_stale(member_id, days=30)
    except Exception:
        pass
    data = svc.load_member_intervals_data(member_id, days=90)
    cfg = svc.get_intervals_config()
    auto_cfg = svc.get_auto_sync_config()

    # Caso 1: Atleta aún no vinculado a Intervals.icu
    if not data["linked"]:
        if is_admin:
            st.info(
                f"🔗 **{athlete_name}** aún no está vinculado a su cuenta de **Intervals.icu**. "
                "Puedes vincularlo aquí mismo o en **⚙️ Configuración → Conexión Intervals.icu**."
            )
            c_lnk1, c_lnk2 = st.columns([2.0, 1.0])
            with c_lnk1:
                new_iid = st.text_input(
                    "ID de Atleta en Intervals.icu (ej. `i248201`):",
                    placeholder="Ej. i446422",
                    key=f"{key_prefix}_quick_link_id_{member_id}",
                )
            with c_lnk2:
                st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
                if st.button("🔗 Vincular y Sincronizar", type="primary", use_container_width=True, key=f"{key_prefix}_quick_link_btn_{member_id}"):
                    if new_iid.strip():
                        svc.link_member_to_intervals(member_id, new_iid.strip())
                        with st.spinner("Sincronizando 90 días de salud, carga, mFTP, curva de potencia y zonas..."):
                            s_res = svc.sync_member_from_intervals(member_id, days=90)
                        if s_res["ok"]:
                            st.success(f"✅ Sincronizado ({s_res['days_synced']} días + fisiología).")
                            st.rerun()
                        else:
                            st.error(f"Vínculo guardado, pero falló la sincronización: {s_res['error']}")
                    else:
                        st.warning("Ingresa un ID válido de Intervals.icu.")
        else:
            st.info(
                "⌚ **Tu cuenta Garmin / Intervals.icu aún no está enlazada a tu perfil AlphaX.**\n\n"
                "Para activar tu monitoreo automático de **Sueño, HRV, FC en Reposo, Carga (CTL/ATL/TSB), mFTP y Zonas**:\n"
                "1. Conecta tu **Garmin Connect** en `intervals.icu` marcando **Datos de bienestar (Wellness)**.\n"
                "2. Acepta a **Alphax team** como tu entrenador y en **Ajustes → Aplicaciones** cambia *«Quién puede acceder a tus datos mediante aplicaciones»* a **«Tus entrenadores»**.\n"
                "3. Avisa a tu coach para enlazar tu cuenta en 1 clic."
            )
        return

    snap = data.get("snapshot") or {}
    wellness_desc = data.get("wellness") or []
    ev = data.get("eval") or {}
    lat = ev.get("latest") or {}
    base = ev.get("baselines") or {}
    alerts = ev.get("alerts") or []

    # Encabezado + Botón Sincronizar en 1 clic
    c_top1, c_top2 = st.columns([2.6, 1.2], vertical_alignment="center")
    with c_top1:
        sync_lbl = f" · Última sincronización: **{snap['synced_at']}**" if snap.get("synced_at") else " · Pendiente de sincronizar"
        auto_tag = f" · 🤖 Auto cada {auto_cfg['interval_hours']}h" if auto_cfg.get("enabled") else ""
        st.markdown(
            f"#### ⌚ Salud, Carga y Potencia (Garmin / Intervals.icu) — `{data['intervals_id']}`"
        )
        st.caption(f"Atleta: **{athlete_name}**{sync_lbl}{auto_tag}")
    with c_top2:
        if cfg["is_configured"]:
            if st.button(
                "🔄 Sincronizar Ahora",
                type="primary",
                use_container_width=True,
                key=f"{key_prefix}_sync_now_{member_id}",
            ):
                with st.spinner("Actualizando 90 días de salud, carga PMC, mFTP, curva de potencia y zonas..."):
                    res_s = svc.sync_member_from_intervals(member_id, days=90)
                if res_s["ok"]:
                    st.success(f"✅ Actualizado ({res_s['days_synced']} días).")
                    st.rerun()
                else:
                    st.error(f"❌ {res_s['error']}")

    if not wellness_desc and not snap:
        st.warning("Este atleta ya está vinculado, pulsa **🔄 Sincronizar Ahora** para descargar sus datos desde Garmin / Intervals.icu.")
        return

    # En modo Admin CRM mostramos el banner de alertas y los 6 KPIs;
    # en el Portal del Atleta (is_admin=False) ya aparecen en la cabecera superior para NO repetirlos.
    if is_admin:
        if alerts:
            items_html = "".join(
                f"<div style='margin-bottom:4px;'><strong style='color:#FF4B4B !important;'>🚨 {html.escape(a['title'])}</strong> "
                f"<span style='color:#FCA5A5 !important; font-size:0.84rem;'>— {html.escape(a['detail'])}</span></div>"
                for a in alerts
            )
            _render_html(
                f"<div style='background:rgba(255,75,75,0.14); border:1.5px solid #FF4B4B; border-radius:10px; "
                f"padding:10px 14px; margin-bottom:12px;'>{items_html}</div>"
            )

        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("💪 CTL (Fitness)", f"{lat['ctl']:.1f}" if lat.get("ctl") is not None else "—", f"Ramp {lat['ramp_rate']:+.1f}" if lat.get("ramp_rate") is not None else None)
        k2.metric("🔥 ATL (Fatiga)", f"{lat['atl']:.1f}" if lat.get("atl") is not None else "—")
        tsb_val = lat.get("tsb")
        tsb_tag = (
            "Fresco" if (tsb_val is not None and tsb_val > 5)
            else ("Óptimo" if (tsb_val is not None and tsb_val >= -10)
            else ("Carga Alta" if (tsb_val is not None and tsb_val >= -25) else ("Sobrecarga" if tsb_val is not None else None)))
        )
        k3.metric("⚖️ TSB (Forma)", f"{tsb_val:+.1f}" if tsb_val is not None else "—", tsb_tag)
        hrv_delta = f"Base 28d: {base['hrv_28d']:.0f}" if base.get("hrv_28d") is not None else None
        k4.metric("💚 HRV", f"{lat['hrv']:.0f} ms" if lat.get("hrv") is not None else "—", hrv_delta)
        rhr_delta = f"Base 28d: {base['rhr_28d']:.0f}" if base.get("rhr_28d") is not None else None
        k5.metric("❤️ RHR (Reposo)", f"{lat['rhr']} lpm" if lat.get("rhr") is not None else "—", rhr_delta)
        slp_delta = f"Score {lat['sleep_score']}/100" if lat.get("sleep_score") is not None else (f"Base {base['sleep_28d_h']:.1f}h" if base.get("sleep_28d_h") else None)
        k6.metric("😴 Sueño", str(lat.get("sleep_str") or "—"), slp_delta)

    # Sub-pestañas stateful (permiten salto directo desde las tarjetas PMC / Recuperación / FTP)
    _icu_sub_keys = ["pmc", "rec", "phys"]
    _icu_sub_labels = {
        "pmc": "📈 Carga PMC (CTL / ATL / TSB)",
        "rec": "❤️ Salud y Recuperación (HRV · RHR · Sueño)",
        "phys": "⚡ FTP, Curva de Potencia y Zonas (W / FC)",
    }
    subtab_key = f"{key_prefix}_subtab"
    if subtab_key not in st.session_state or st.session_state[subtab_key] not in _icu_sub_keys:
        _qp_sub = str(st.query_params.get("sub", "") or "").strip().lower()
        st.session_state[subtab_key] = _qp_sub if _qp_sub in _icu_sub_keys else "pmc"

    active_icu_sub = st.radio(
        "Sección Garmin / Intervals.icu",
        _icu_sub_keys,
        horizontal=True,
        format_func=lambda k: _icu_sub_labels.get(k, k),
        key=subtab_key,
        label_visibility="collapsed",
    )
    if not is_admin and st.query_params.get("sub") != active_icu_sub:
        st.query_params["sub"] = active_icu_sub

    if active_icu_sub == "pmc":
        if wellness_desc:
            win_days = st.radio(
                "Ventana de análisis:",
                [30, 60, 90],
                index=1,
                horizontal=True,
                format_func=lambda d: f"Últimos {d} días",
                key=f"{key_prefix}_pmc_win_{member_id}",
            )
            w_asc = list(reversed(wellness_desc[:win_days]))
            st.plotly_chart(
                _build_pmc_figure(w_asc),
                use_container_width=True,
                theme=None,
                config=_PLOTLY_SCRUB_CONFIG,
            )
            st.caption("Desliza el dedo o cursor sobre la gráfica para ver Fitness (CTL), Fatiga (ATL) y Forma (TSB) por día. Zonas TSB: 🟢 Frescura (+5 a +25) · 🔵 Transición (−10 a +5) · 🟡 Carga Óptima (−25 a −10) · 🔴 Sobrecarga (< −25).")
        else:
            st.info("Sin registros recientes de CTL/ATL/TSB.")

    if active_icu_sub == "rec":
        if wellness_desc:
            win_r = st.radio(
                "Ventana de recuperación:",
                [14, 30, 60],
                index=1,
                horizontal=True,
                format_func=lambda d: f"Últimos {d} días",
                key=f"{key_prefix}_rec_win_{member_id}",
            )
            w_asc_r = list(reversed(wellness_desc[:win_r]))
            st.plotly_chart(
                _build_recovery_figure(w_asc_r, base),
                use_container_width=True,
                theme=None,
                config=_PLOTLY_SCRUB_CONFIG,
            )
            with st.expander("📋 Ver Tabla Diaria de Salud y Carga", expanded=False):
                tbl_rows = [
                    {
                        "Fecha": r["date"],
                        "CTL": r["ctl"],
                        "ATL": r["atl"],
                        "TSB": r["tsb"],
                        "HRV (ms)": r["hrv"],
                        "RHR (lpm)": r["resting_hr"],
                        "Sueño": r["sleep_str"],
                        "Score Sueño": r["sleep_score"],
                        "Peso (kg)": r["weight_kg"],
                        "Estrés": r["stress"],
                    }
                    for r in wellness_desc[:win_r]
                ]
                st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, hide_index=True)
        else:
            st.info("Sin registros diarios de HRV, RHR o Sueño en este periodo.")

    if active_icu_sub == "phys":
        if not snap:
            st.info("Pulsa **🔄 Sincronizar Ahora** arriba para descargar mFTP, Curva de Potencia y Zonas.")
        else:
            eff_w = snap.get("ride_weight_kg")
            mftp_v = snap.get("ride_mftp") or snap.get("ride_eftp")
            ftp_v = snap.get("ride_ftp")
            w_prime_j = snap.get("ride_w_prime")
            pmax_v = snap.get("ride_pmax")
            lthr_v = snap.get("ride_lthr")
            maxhr_v = snap.get("ride_max_hr")

            st.markdown("##### 🚴‍♂️ Perfil Fisiológico de Ciclismo")
            p1, p2, p3, p4, p5, p6 = st.columns(6)
            ftp_wkg = f"{ftp_v / eff_w:.2f} W/kg" if (ftp_v and eff_w and eff_w > 25) else None
            p1.metric("🎯 FTP (Intervals.icu)", f"{ftp_v:.0f} W" if ftp_v else "—", ftp_wkg)
            mftp_wkg = f"{mftp_v / eff_w:.2f} W/kg" if (mftp_v and eff_w and eff_w > 25) else None
            p2.metric("⚡ mFTP / eFTP", f"{mftp_v:.0f} W" if mftp_v else "—", mftp_wkg)
            p3.metric("🔋 W' / FRC", f"{w_prime_j / 1000.0:.1f} kJ" if w_prime_j else "—")
            p4.metric("💥 Pmax", f"{pmax_v:.0f} W" if pmax_v else "—")
            p5.metric("❤️ LTHR (Umbral)", f"{lthr_v} lpm" if lthr_v else "—")
            p6.metric("🔥 FC Máxima", f"{maxhr_v} lpm" if maxhr_v else "—")

            # Resumen de Running si tiene datos en Intervals.icu
            if any(snap.get(k) for k in ("run_mftp", "run_ftp", "run_lthr", "run_threshold_pace_ms")):
                st.markdown("##### 🏃‍♂️ Perfil Fisiológico de Running")
                rn1, rn2, rn3, rn4 = st.columns(4)
                r_mftp = snap.get("run_mftp") or snap.get("run_eftp") or snap.get("run_ftp")
                r_wkg = f"{r_mftp / eff_w:.2f} W/kg" if (r_mftp and eff_w and eff_w > 25) else None
                rn1.metric("⚡ Run mFTP / rCP", f"{r_mftp:.0f} W" if r_mftp else "—", r_wkg)
                rn2.metric("⏱️ Ritmo Umbral", _fmt_pace_from_ms(snap.get("run_threshold_pace_ms")))
                rn3.metric("❤️ LTHR Running", f"{snap['run_lthr']} lpm" if snap.get("run_lthr") else "—")
                rn4.metric("🔥 FC Máx. Run", f"{snap['run_max_hr']} lpm" if snap.get("run_max_hr") else "—")

            # Curva de Potencia (MMP)
            st.markdown("---")
            ride_curves = snap.get("power_curves_ride") or {}
            run_curves = snap.get("power_curves_run") or {}
            curve_sport_opts = []
            if ride_curves:
                curve_sport_opts.append("🚴‍♂️ Ciclismo")
            if run_curves:
                curve_sport_opts.append("🏃‍♂️ Running")

            if curve_sport_opts:
                cc1, cc2 = st.columns([1.4, 1.0])
                with cc1:
                    if len(curve_sport_opts) > 1:
                        sel_cs = st.radio("Curva de Potencia:", curve_sport_opts, horizontal=True, key=f"{key_prefix}_cs_{member_id}")
                    else:
                        sel_cs = curve_sport_opts[0]
                with cc2:
                    unit_mode = st.radio("Unidad:", ["W", "W/kg"], horizontal=True, key=f"{key_prefix}_cu_{member_id}")

                active_curves = ride_curves if "Ciclismo" in sel_cs else run_curves
                active_mftp = mftp_v if "Ciclismo" in sel_cs else (snap.get("run_mftp") or snap.get("run_ftp"))
                fig_mmp = _build_power_curve_figure(active_curves, unit_mode=unit_mode, mftp_w=active_mftp, weight_kg=eff_w)
                if fig_mmp is not None:
                    st.plotly_chart(fig_mmp, use_container_width=True, theme=None, config=_PLOTLY_SCRUB_CONFIG)

                # Tabla comparativa de récords clave (5s, 15s, 30s, 1m, 5m, 10m, 20m, 60m)
                bm_by_dur: Dict[str, Dict[str, Any]] = {}
                for c_lbl, c_obj in active_curves.items():
                    for bm in c_obj.get("benchmarks") or []:
                        d_lbl = bm["Duración"]
                        if d_lbl not in bm_by_dur:
                            bm_by_dur[d_lbl] = {"Duración": d_lbl, "_s": bm["secs"]}
                        w_txt = f"{bm['Vatios (W)']} W"
                        if bm.get("W/kg") is not None:
                            w_txt += f" ({bm['W/kg']:.2f} W/kg)"
                        bm_by_dur[d_lbl][c_lbl] = w_txt
                if bm_by_dur:
                    bm_sorted = sorted(bm_by_dur.values(), key=lambda x: x["_s"])
                    for r_bm in bm_sorted:
                        r_bm.pop("_s", None)
                    st.dataframe(pd.DataFrame(bm_sorted), use_container_width=True, hide_index=True)
            else:
                st.caption("ℹ️ Aún no hay actividades con potenciómetro registradas en Intervals.icu para generar la curva de potencia.")

            # Tablas de Zonas de Potencia y Zonas de Frecuencia Cardíaca
            st.markdown("---")
            p_zones = snap.get("power_zones") or {}
            h_zones = snap.get("hr_zones") or {}
            cz1, cz2 = st.columns(2)
            with cz1:
                st.markdown("##### ⚡ Zonas de Potencia (Ciclismo)")
                ride_pz = p_zones.get("ride") or []
                if ride_pz:
                    df_pz = pd.DataFrame([
                        {"Zona": z["Zona"], "Nombre": z["Nombre"], "% FTP": z["% FTP"], "Rango (W)": z["Rango (W)"], "W/kg": z["W/kg"]}
                        for z in ride_pz
                    ])
                    st.dataframe(df_pz, use_container_width=True, hide_index=True)
                else:
                    st.caption("Sin FTP configurado para calcular zonas de potencia.")
            with cz2:
                st.markdown("##### ❤️ Zonas de Frecuencia Cardíaca")
                hr_tabs_opts = []
                if h_zones.get("ride"):
                    hr_tabs_opts.append("Ciclismo")
                if h_zones.get("run"):
                    hr_tabs_opts.append("Running")
                if hr_tabs_opts:
                    sel_hr_sp = hr_tabs_opts[0]
                    if len(hr_tabs_opts) > 1:
                        sel_hr_sp = st.radio("Deporte FC:", hr_tabs_opts, horizontal=True, key=f"{key_prefix}_hrsp_{member_id}")
                    active_hz = h_zones.get("ride" if sel_hr_sp == "Ciclismo" else "run") or []
                    df_hz = pd.DataFrame([
                        {"Zona": z["Zona"], "Nombre": z["Nombre"], "% LTHR": z["% LTHR"], "Rango (lpm)": z["Rango (lpm)"]}
                        for z in active_hz
                    ])
                    st.dataframe(df_hz, use_container_width=True, hide_index=True)
                else:
                    st.caption("Sin LTHR / zonas de FC configuradas en Intervals.icu.")


# ═════════════════════════════════════════════════════════════════════
#  2) SECCIÓN EN DASHBOARD (ALERTAS EN ROJO DE GARMIN / INTERVALS)
# ═════════════════════════════════════════════════════════════════════

def render_dashboard_intervals_section(open_profile_callback: Callable[[str], None]) -> None:
    """Muestra en el Dashboard el estado de Salud/Carga (Garmin/Intervals) con alertas en rojo."""
    svc = _svc()
    cfg = svc.get_intervals_config()
    if not cfg["is_configured"]:
        return

    try:
        svc.ensure_intervals_auto_sync_started()
    except Exception:
        pass
    auto_cfg = svc.get_auto_sync_config()

    overview = svc.get_dashboard_intervals_overview()
    st.markdown("---")
    h1, h2 = st.columns([2.8, 1.1], vertical_alignment="center")
    with h1:
        st.markdown("### ⌚ Monitoreo Garmin / Intervals.icu — Salud y Carga del Equipo")
        if auto_cfg["is_running"]:
            auto_caption = "⏳ **Sincronización automática en curso en segundo plano...** Recarga en unos segundos para ver los nuevos datos."
        elif auto_cfg["enabled"]:
            last_txt = f" · Última: **{auto_cfg['last_sync_short']}**" if auto_cfg["last_sync_short"] else ""
            next_txt = f" · Próxima: **~{auto_cfg['next_sync_short']}**" if auto_cfg["last_sync_at"] else " · Próxima: **en breve**"
            auto_caption = f"🤖 Auto-sync activo cada **{auto_cfg['interval_hours']}h**{last_txt}{next_txt} · Alertas automáticas en rojo."
        else:
            auto_caption = "⏸️ Auto-sync pausado (actívalo en **⚙️ Configuración → Intervals.icu**) · Alertas automáticas en rojo."
        st.caption(auto_caption)
    with h2:
        if st.button("🔄 Sincronizar Equipo", use_container_width=True, key="btn_dash_sync_icu_all"):
            with st.spinner("Sincronizando salud, carga, mFTP y zonas de los atletas vinculados..."):
                res_all = svc.sync_all_linked_members(days=60)
            if res_all["ok"]:
                st.toast(f"✅ Sincronizados {res_all['synced']} atleta(s) desde Intervals.icu", icon="⌚")
                st.rerun()
            else:
                st.warning(res_all.get("error") or "No se pudo sincronizar.")

    if not overview:
        st.info("🔗 Aún no hay atletas vinculados en **⚙️ Configuración → Conexión Intervals.icu**.")
        return

    hc1, hc2, hc3, hc4, hc5 = st.columns([1.9, 1.55, 1.85, 2.35, 1.15])
    hc1.markdown("**👤 Deportista**")
    hc2.markdown("**📈 Carga (CTL / ATL / TSB)**")
    hc3.markdown("**❤️ Salud (HRV · RHR · Sueño)**")
    hc4.markdown("**🚨 Alertas de Recuperación**")
    hc5.markdown("**🔎 Acción**")
    st.markdown("<hr style='margin:4px 0 8px 0; border-color:rgba(0,238,255,0.28);'>", unsafe_allow_html=True)

    for idx, item in enumerate(overview):
        lat = item["latest"]
        alerts = item["alerts"]
        ctl_s = f"{lat['ctl']:.0f}" if lat.get("ctl") is not None else "—"
        atl_s = f"{lat['atl']:.0f}" if lat.get("atl") is not None else "—"
        tsb_v = lat.get("tsb")
        tsb_s = f"{tsb_v:+.0f}" if tsb_v is not None else "—"
        tsb_col = "#FF4B4B" if (tsb_v is not None and tsb_v <= -25) else ("#FFA500" if (tsb_v is not None and tsb_v <= -15) else "#00FF88")

        hrv_s = f"{lat['hrv']:.0f}ms" if lat.get("hrv") is not None else "—"
        rhr_s = f"{lat['rhr']}lpm" if lat.get("rhr") is not None else "—"
        slp_s = lat.get("sleep_str") or "—"
        if lat.get("sleep_score") is not None and slp_s != "—":
            slp_s += f" ({lat['sleep_score']})"
        mftp_sub = f" · mFTP {item['mftp']:.0f}W" if item.get("mftp") else ""

        c1, c2, c3, c4, c5 = st.columns([1.9, 1.55, 1.85, 2.35, 1.15], vertical_alignment="center")
        with c1:
            st.markdown(
                f"**{html.escape(item['name'])}**<br>"
                f"<span style='color:#94A3B8 !important; font-size:0.74rem;'>{html.escape(item['group'])}{mftp_sub}</span>",
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f"<span style='color:#E2E8F0 !important; font-size:0.82rem;'>CTL <b>{ctl_s}</b> · ATL <b>{atl_s}</b></span><br>"
                f"<span style='color:{tsb_col} !important; font-weight:800; font-size:0.80rem;'>TSB: {tsb_s}</span>",
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f"<span style='color:#E2E8F0 !important; font-size:0.81rem;'>HRV: <b>{hrv_s}</b> · RHR: <b>{rhr_s}</b></span><br>"
                f"<span style='color:#94A3B8 !important; font-size:0.75rem;'>😴 {html.escape(slp_s)}</span>",
                unsafe_allow_html=True,
            )
        with c4:
            if alerts:
                titles_str = " · ".join(html.escape(a["title"]) for a in alerts[:2])
                extra = f" (+{len(alerts) - 2} más)" if len(alerts) > 2 else ""
                st.markdown(
                    f"<div style='background:rgba(255,75,75,0.16); border:1px solid #FF4B4B; border-radius:8px; "
                    f"padding:5px 8px; line-height:1.3;'>"
                    f"<span style='color:#FF4B4B !important; font-weight:800; font-size:0.77rem;'>"
                    f"🚨 {titles_str}{extra}</span></div>",
                    unsafe_allow_html=True,
                )
            elif not item["has_data"]:
                st.markdown(
                    "<span style='color:#94A3B8 !important; font-size:0.76rem;'>⚪ Sin datos Garmin recientes</span>",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    "<span style='background:rgba(0,255,136,0.12); border:1px solid rgba(0,255,136,0.45); "
                    "border-radius:999px; padding:3px 9px; color:#00FF88 !important; font-weight:700; font-size:0.76rem;'>"
                    "✅ Recuperación óptima</span>",
                    unsafe_allow_html=True,
                )
        with c5:
            st.button(
                "🔍 Abrir Perfil",
                key=f"btn_dash_icu_open_{item['member_id']}_{idx}",
                on_click=open_profile_callback,
                args=(item["name"],),
                use_container_width=True,
            )
        if idx < len(overview) - 1:
            st.markdown("<hr style='margin:4px 0 6px 0; border-color:rgba(255,255,255,0.08);'>", unsafe_allow_html=True)


# ═════════════════════════════════════════════════════════════════════
#  3) PANEL EN CONFIGURACIÓN (CREDENCIALES + VÍNCULO EQUIPO + SYNC)
# ═════════════════════════════════════════════════════════════════════

def render_config_intervals_panel() -> None:
    """Panel completo en Configuración para gestionar API Key, vincular socios y sincronizar equipo."""
    from database import Member, SessionLocal, ensure_intervals_schema

    svc = _svc()
    ensure_intervals_schema()
    icu_cfg = svc.get_intervals_config()
    icu_pill = "🟢 **API Key de Coach Guardada**" if icu_cfg["is_configured"] else "🟡 **Pendiente de ingresar API Key de Coach**"
    st.caption(
        f"Estado actual: {icu_pill}. En Intervals.icu entra a **Ajustes → Configuración de desarrollador (Developer Settings)** "
        "para copiar tu **API Key** (deja el ID en `0` para usar tu cuenta Coach)."
    )

    with st.form("alphax_intervals_config_form"):
        ic1, ic2 = st.columns([1.0, 2.0])
        with ic1:
            in_icu_id = st.text_input(
                "🆔 Athlete ID Coach (o `0`):",
                value=icu_cfg["coach_id"],
                placeholder="0 o i248201",
            )
        with ic2:
            in_icu_key = st.text_input(
                "🔑 API Key de Intervals.icu (Coach):",
                value="",
                type="password",
                placeholder="Dejar vacío para conservar la guardada" if icu_cfg["is_configured"] else "Pega aquí tu API Key de Intervals.icu",
            )
        if st.form_submit_button("💾 Guardar Credenciales Intervals.icu", type="primary", use_container_width=True):
            if svc.save_intervals_config(in_icu_id, in_icu_key):
                st.success("✅ Credenciales de Intervals.icu guardadas de forma segura en la base de datos.")
                st.rerun()
            else:
                st.error("No se pudieron guardar las credenciales.")

    if not icu_cfg["is_configured"]:
        return

    ct1, ct2, ct3, ct4 = st.columns([1.3, 1.35, 1.35, 0.8])
    with ct1:
        run_discover = st.button("🧪 1. Listar Atletas", use_container_width=True, key="btn_icu_test_conn")
    with ct2:
        run_sync_all = st.button("🔄 2. Sincronizar Vinculados", type="primary", use_container_width=True, key="btn_icu_sync_linked")
    with ct3:
        run_audit_all = st.button("🔍 3. Auditar API Coach", use_container_width=True, key="btn_icu_audit_all")
    with ct4:
        if st.button("🗑️ Borrar", use_container_width=True, key="btn_icu_clear_key"):
            svc.clear_intervals_api_key()
            st.session_state.pop("icu_coached_athletes", None)
            st.session_state.pop("icu_audit_rows", None)
            st.rerun()

    if run_discover:
        with st.spinner("Conectando con Intervals.icu..."):
            prof_res = svc.fetch_coach_profile(icu_cfg["api_key"], icu_cfg["coach_id"])
            if prof_res["ok"]:
                p_info = prof_res["profile"]
                list_res = svc.fetch_coached_athletes(icu_cfg["api_key"], p_info["id"])
                st.session_state["icu_coached_athletes"] = list_res["athletes"]
                st.success(f"✅ Conectado como **{p_info['name']}** (`{p_info['id']}`) · **{len(list_res['athletes'])} atleta(s)** encontrados.")
            else:
                st.error(f"❌ {prof_res['error']}")

    if run_sync_all:
        with st.spinner("Sincronizando 60 días de Salud, Carga PMC, mFTP, Curvas de Potencia y Zonas a Neon..."):
            s_all = svc.sync_all_linked_members(days=60)
        if s_all["ok"]:
            st.success(f"✅ Sincronización completa: **{s_all['synced']}** atleta(s) actualizados en Neon" + (f" ({s_all['failed']} con error)." if s_all["failed"] else "."))
        else:
            st.warning(s_all.get("error") or "Primero vincula tus atletas en la tabla de abajo.")

    if run_audit_all:
        with st.spinner("Auditando Salud y Carga de todos los atletas de tu cuenta Coach..."):
            athletes_chk = st.session_state.get("icu_coached_athletes")
            if not athletes_chk:
                prof_res = svc.fetch_coach_profile(icu_cfg["api_key"], icu_cfg["coach_id"])
                cid_u = prof_res["profile"]["id"] if prof_res["ok"] else icu_cfg["coach_id"]
                athletes_chk = svc.fetch_coached_athletes(icu_cfg["api_key"], cid_u)["athletes"]
                st.session_state["icu_coached_athletes"] = athletes_chk
            if athletes_chk:
                st.session_state["icu_audit_rows"] = svc.audit_coached_athletes_wellness(icu_cfg["api_key"], athletes_chk, days=10, max_athletes=30)

    # ── PROGRAMACIÓN DE ACTUALIZACIÓN AUTOMÁTICA (DEFAULT CADA 3 HORAS) ──
    try:
        svc.ensure_intervals_auto_sync_started()
    except Exception:
        pass
    auto_cfg = svc.get_auto_sync_config()
    st.markdown("##### ⏱️ Actualización Automática de Métricas (Intervals.icu)")
    status_badge = (
        f"🟢 **Activa cada {auto_cfg['interval_hours']}h**"
        if auto_cfg["enabled"]
        else "⏸️ **Pausada**"
    )
    last_info = f" · Última: **{auto_cfg['last_sync_str']}**" if auto_cfg["last_sync_str"] else " · Aún sin ejecutar"
    next_info = (
        f" · Próxima: **~{auto_cfg['next_sync_short']}**"
        if (auto_cfg["enabled"] and auto_cfg["last_sync_at"])
        else (" · Próxima: **en breve**" if auto_cfg["enabled"] else "")
    )
    sum_info = f" ({auto_cfg['summary']})" if auto_cfg["summary"] else ""
    st.caption(f"Estado: {status_badge}{last_info}{sum_info}{next_info}")

    with st.form("alphax_intervals_autosync_form"):
        ac1, ac2, ac3 = st.columns([1.4, 1.3, 1.0], vertical_alignment="bottom")
        with ac1:
            in_auto_en = st.checkbox(
                "Activar sincronización automática",
                value=bool(auto_cfg["enabled"]),
                help="Sincroniza automáticamente todos los atletas vinculados en segundo plano y refresca cada perfil al abrirlo si supera el intervalo.",
            )
        with ac2:
            hrs_opts = list(svc.VALID_AUTO_SYNC_HOURS)
            cur_h = auto_cfg["interval_hours"] if auto_cfg["interval_hours"] in hrs_opts else 3
            in_auto_hrs = st.selectbox(
                "Frecuencia de actualización:",
                options=hrs_opts,
                index=hrs_opts.index(cur_h),
                format_func=lambda h: f"Cada {h} hora" if h == 1 else (f"Cada {h} horas (Recomendado)" if h == 3 else f"Cada {h} horas"),
            )
        with ac3:
            save_auto = st.form_submit_button("💾 Guardar", use_container_width=True)
        if save_auto:
            if svc.save_auto_sync_config(in_auto_en, int(in_auto_hrs)):
                st.success(
                    f"✅ Sincronización automática {'activada cada ' + str(in_auto_hrs) + 'h' if in_auto_en else 'pausada'}."
                )
                st.rerun()
            else:
                st.error("No se pudo guardar la programación automática.")

    # ── TABLA DE VINCULACIÓN ATLETA INTERVALS.ICU <-> SOCIO ALPHAX CRM ──
    coached_cached = st.session_state.get("icu_coached_athletes")
    with SessionLocal() as s_mem:
        crm_members = [
            {"id": m.id, "name": m.name, "group": m.group or "", "intervals_id": getattr(m, "intervals_id", None) or ""}
            for m in s_mem.query(Member).order_by(Member.active.desc(), Member.name.asc()).all()
        ]
    linked_count = sum(1 for m in crm_members if m["intervals_id"])

    with st.expander(f"🔗 Vincular Atletas de Intervals.icu con Socios de AlphaX CRM ({linked_count} vinculados)", expanded=bool(coached_cached) or linked_count == 0):
        if not coached_cached:
            st.caption("Pulsa **🧪 1. Listar Atletas** arriba para cargar automáticamente tus atletas de Intervals.icu y emparejarlos en 1 clic (`Alphax team` se vincula automáticamente con **Carlos Zuluaga**).")
        else:
            st.caption("Revisa el emparejamiento sugerido (incluye `Alphax team` → **Carlos Zuluaga**) y pulsa **💾 Guardar Vínculos y Sincronizar**.")
            crm_opts = ["-- Sin vincular --"] + [f"{m['name']} (#{m['id']})" for m in crm_members]
            crm_id_by_lbl = {f"{m['name']} (#{m['id']})": m["id"] for m in crm_members}
            existing_by_iid = {m["intervals_id"]: m["id"] for m in crm_members if m["intervals_id"]}
            lbl_by_crm_id = {m["id"]: f"{m['name']} (#{m['id']})" for m in crm_members}

            selections: Dict[str, Optional[int]] = {}
            with st.form("icu_link_athletes_form"):
                for ath in coached_cached:
                    aid = ath["id"]
                    aname = ath["name"]
                    cur_mid = existing_by_iid.get(aid) or svc.suggest_crm_member_match(aname, aid, crm_members)
                    def_lbl = lbl_by_crm_id.get(cur_mid, "-- Sin vincular --")
                    def_idx = crm_opts.index(def_lbl) if def_lbl in crm_opts else 0

                    lc1, lc2 = st.columns([1.4, 2.0], vertical_alignment="center")
                    with lc1:
                        tag_coach = " 👑 (Coach / Carlos)" if ("alphax" in aname.lower() or aid == "i248201") else ""
                        st.markdown(f"**{html.escape(aname)}**{tag_coach} · `{aid}`")
                    with lc2:
                        chosen = st.selectbox(
                            f"Socio CRM para {aname}",
                            crm_opts,
                            index=def_idx,
                            label_visibility="collapsed",
                            key=f"icu_map_sel_{aid}",
                        )
                        selections[aid] = crm_id_by_lbl.get(chosen)

                if st.form_submit_button("💾 Guardar Vínculos y Sincronizar Todo el Equipo (60 días + mFTP + Zonas)", type="primary", use_container_width=True):
                    # Limpiar vínculos previos de los IDs gestionados y aplicar los nuevos
                    for m in crm_members:
                        if m["intervals_id"] in selections and selections.get(m["intervals_id"]) != m["id"]:
                            svc.link_member_to_intervals(m["id"], None)
                    saved_n = 0
                    for aid, mid in selections.items():
                        if mid:
                            if svc.link_member_to_intervals(mid, aid):
                                saved_n += 1
                    with st.spinner(f"Vínculos guardados ({saved_n}). Sincronizando salud, carga, mFTP, curvas y zonas..."):
                        res_sync = svc.sync_all_linked_members(days=60)
                    st.success(
                        f"✅ **{saved_n} atleta(s) vinculados** y **{res_sync['synced']} sincronizados** en Neon "
                        "(ya disponibles en Dashboard, Analíticas AlphaX, App del Atleta y Wolfy AI)."
                    )
                    st.rerun()

        if linked_count > 0:
            st.markdown("##### ✅ Socios Actualmente Vinculados")
            df_lnk = pd.DataFrame([
                {"Socio AlphaX CRM": m["name"], "Grupo": m["group"], "Intervals.icu ID": m["intervals_id"]}
                for m in crm_members if m["intervals_id"]
            ])
            st.dataframe(df_lnk, use_container_width=True, hide_index=True)

    # Tabla de auditoría si se corrió
    audit_rows_cached = st.session_state.get("icu_audit_rows")
    if audit_rows_cached:
        n_full = sum(1 for r in audit_rows_cached if "Salud + Carga OK" in str(r["Estado API Coach"]))
        n_load = sum(1 for r in audit_rows_cached if "Solo Carga" in str(r["Estado API Coach"]))
        n_403 = sum(1 for r in audit_rows_cached if "403" in str(r["Estado API Coach"]))
        st.markdown(
            f"**📊 Auditoría API Coach ({len(audit_rows_cached)} atletas):** "
            f"🟢 **{n_full}** Salud + Carga · 🟡 **{n_load}** solo Carga · 🔒 **{n_403}** restringidos."
        )
        st.dataframe(pd.DataFrame(audit_rows_cached), use_container_width=True, hide_index=True)
