"""
tp_theme.py — Sistema de Diseño AlphaX × TrainingPeaks (Web + Móvil).

Provee la estética y ergonomía familiar de TrainingPeaks (App Web + App Móvil +
Coach Edition) preservando la identidad oficial de AlphaX:
  - Tipografía: Outfit (títulos, KPIs, botones) + Nunito Sans (lectura y tablas)
  - Paleta AlphaX Dark: Obsidian (#070B12 / #0B101C / #101726) + Cyan Eléctrico (#00EEFF)
  - Semántica TrainingPeaks: Fitness/CTL (#00EEFF), Fatigue/ATL (#F472B6),
    Form/TSB (#22C55E / #FACC15 / #FF4B4B)
  - Diseño responsivo Web + Móvil con targets táctiles >= 44px y soporte PWA iOS/Android.
"""

from __future__ import annotations

from datetime import date
import html as _html
from typing import Any, Dict, List, Optional

THEME_VERSION = "2026-12-25-avatar-zoom-v11"


_FONTS_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800;900'
    '&family=Nunito+Sans:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">'
)


def _e(value: Any) -> str:
    return _html.escape("" if value is None else str(value), quote=True)


def _tsb_semantic(tsb: Optional[float]) -> tuple[str, str, str]:
    """Devuelve (color_hex, bg_rgba, etiqueta_estado) estilo TrainingPeaks para TSB/Forma."""
    if tsb is None:
        return "#94A3B8", "rgba(148, 163, 184, 0.12)", "Sin datos"
    v = float(tsb)
    if v >= 5.0:
        return "#22C55E", "rgba(34, 197, 94, 0.14)", "Fresco"
    if v >= -10.0:
        return "#38BDF8", "rgba(56, 189, 248, 0.14)", "Transición"
    if v > -25.0:
        return "#FACC15", "rgba(250, 204, 21, 0.14)", "Carga Óptima"
    return "#FF4B4B", "rgba(255, 75, 75, 0.18)", "Sobrecarga"


# ═════════════════════════════════════════════════════════════════════
#  1. CSS: APP DE ATLETAS (TRAININGPEAKS WEB + MÓVIL RESPONSIVE)
# ═════════════════════════════════════════════════════════════════════

def get_athlete_tp_css() -> str:
    """Retorna el bloque completo de fuentes y CSS TrainingPeaks × AlphaX para app_atletas.py."""
    return f"""{_FONTS_LINK}
<style>
:root {{
    color-scheme: dark;
    --ax-bg: #070B12;
    --ax-surface: #0F1624;
    --ax-surface-2: #151F33;
    --ax-border: rgba(148, 163, 184, 0.16);
    --ax-border-cyan: rgba(0, 238, 255, 0.30);
    --ax-cyan: #00EEFF;
    --ax-cyan-soft: rgba(0, 238, 255, 0.12);
    --ax-pink: #F472B6;
    --ax-amber: #FACC15;
    --ax-green: #22C55E;
    --ax-red: #FF4B4B;
    --ax-text: #F1F5F9;
    --ax-muted: #94A3B8;
    --ax-subtle: #64748B;
    --ax-font-display: 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif;
    --ax-font-body: 'Nunito Sans', 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif;
}}

/* ── Base & Fondo Obsidian Limpio (TrainingPeaks Dark × AlphaX) ── */
html, body, [class*="css"], .stApp {{
    font-family: var(--ax-font-body) !important;
    color: var(--ax-text) !important;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}}
body, .stApp {{
    background-color: var(--ax-bg) !important;
    background-image:
        radial-gradient(ellipse 80% 45% at 50% -10%, rgba(0, 238, 255, 0.09) 0%, transparent 65%),
        radial-gradient(ellipse 50% 40% at 100% 0%, rgba(56, 189, 248, 0.05) 0%, transparent 60%) !important;
    background-attachment: fixed !important;
    overscroll-behavior-y: auto !important;
}}
h1, h2, h3, h4, .tp-kpi-val, .tp-topbar-name {{
    font-family: var(--ax-font-display) !important;
    letter-spacing: -0.015em;
}}

/* ── Contenedor Web Amplio tipo TrainingPeaks + Full-Bleed en Móvil ── */
div[data-testid="stMainBlockContainer"], .stMainBlockContainer, section.main .block-container {{
    max-width: 1060px !important;
    padding-top: 3.4rem !important;
    padding-left: 1.4rem !important;
    padding-right: 1.4rem !important;
    padding-bottom: calc(2.4rem + env(safe-area-inset-bottom, 0px)) !important;
}}

/* Limpieza de Chrome nativo de Streamlit */
header[data-testid="stHeader"] {{ background: transparent !important; backdrop-filter: none !important; }}
footer {{ visibility: hidden !important; }}
[data-testid="InputInstructions"],
div[data-testid="stNumberInput"] [data-testid="InputInstructions"],
div[data-testid="stTextInput"] [data-testid="InputInstructions"] {{
    display: none !important;
}}

/* ── Inputs, Selects y DatePickers (Alto Contraste Dark) ── */
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"],
div[data-baseweb="textarea"] > div {{
    background-color: #0D1422 !important;
    border: 1px solid rgba(148, 163, 184, 0.24) !important;
    border-radius: 10px !important;
    color: #F8FAFC !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
}}
div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within {{
    border-color: var(--ax-cyan) !important;
    box-shadow: 0 0 0 3px rgba(0, 238, 255, 0.18) !important;
}}
input:-webkit-autofill,
input:-webkit-autofill:hover,
input:-webkit-autofill:focus {{
    -webkit-box-shadow: 0 0 0 1000px #0D1422 inset !important;
    -webkit-text-fill-color: #F8FAFC !important;
    caret-color: #00EEFF !important;
}}
div[data-baseweb="select"] > div {{
    background-color: #0D1422 !important;
    border: 1px solid rgba(148, 163, 184, 0.24) !important;
    border-radius: 10px !important;
    color: #F8FAFC !important;
}}
div[data-baseweb="menu"], div[role="listbox"], div[role="option"] {{
    background-color: #0F172A !important;
    color: #F8FAFC !important;
}}
div[role="option"]:hover, div[role="option"][aria-selected="true"] {{
    background: rgba(0, 238, 255, 0.18) !important;
    color: #00EEFF !important;
    font-weight: 700 !important;
}}
div[data-baseweb="calendar"], div[data-baseweb="calendar"] > div {{
    background-color: #0F172A !important;
    color: #F8FAFC !important;
    border-radius: 12px !important;
}}
div[data-baseweb="calendar"] [role="gridcell"][aria-selected="true"] {{
    color: #05080F !important;
    font-weight: 900 !important;
}}
div[data-baseweb="calendar"] [role="gridcell"][aria-selected="true"]::after {{
    background-color: var(--ax-cyan) !important;
}}

/* ── Botones estilo TrainingPeaks (Limpios, Táctiles >= 44px) ── */
.stButton > button,
.stDownloadButton > button,
div[data-testid="stFormSubmitButton"] > button {{
    font-family: var(--ax-font-display) !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    letter-spacing: 0.2px !important;
    min-height: 42px !important;
    border: 1px solid rgba(0, 238, 255, 0.36) !important;
    color: #E2F8FF !important;
    background: rgba(15, 23, 42, 0.85) !important;
    padding: 8px 16px !important;
    transition: background 0.18s ease, border-color 0.18s ease, transform 0.15s ease, box-shadow 0.18s ease !important;
}}
.stButton > button:hover,
.stDownloadButton > button:hover,
div[data-testid="stFormSubmitButton"] > button:hover {{
    background: rgba(0, 238, 255, 0.16) !important;
    border-color: var(--ax-cyan) !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 16px rgba(0, 238, 255, 0.22) !important;
    transform: translateY(-1px) !important;
}}
.stButton > button[kind="primary"],
div[data-testid="stFormSubmitButton"] > button[kind="primary"] {{
    background: linear-gradient(135deg, #00EEFF 0%, #0EA5E9 100%) !important;
    color: #04101A !important;
    border-color: #00EEFF !important;
    font-weight: 800 !important;
}}
.stButton > button[kind="primary"]:hover,
div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {{
    box-shadow: 0 6px 20px rgba(0, 238, 255, 0.38) !important;
    color: #02080E !important;
}}
button:focus-visible, a:focus-visible {{
    outline: 2px solid var(--ax-cyan) !important;
    outline-offset: 2px !important;
}}

/* ── Navegación Principal estilo TrainingPeaks (Sticky Web Bar + Mobile Pill Strip) ── */
div[data-baseweb="tab-list"] {{
    position: sticky !important;
    top: 0.2rem !important;
    z-index: 50 !important;
    display: flex !important;
    flex-wrap: nowrap !important;
    align-items: stretch !important;
    gap: 6px !important;
    padding: 6px !important;
    margin-bottom: 14px !important;
    background: rgba(11, 16, 28, 0.92) !important;
    backdrop-filter: blur(12px) !important;
    -webkit-backdrop-filter: blur(12px) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 14px !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.42) !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scroll-snap-type: x proximity !important;
    scrollbar-width: none !important;
}}
div[data-baseweb="tab-list"]::-webkit-scrollbar {{ display: none !important; }}

button[data-baseweb="tab"] {{
    font-family: var(--ax-font-display) !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    padding: 9px 13px !important;
    min-height: 44px !important;
    font-size: 0.84rem !important;
    font-weight: 700 !important;
    color: var(--ax-muted) !important;
    text-align: center !important;
    white-space: nowrap !important;
    flex: 1 0 auto !important;
    scroll-snap-align: start !important;
    transition: background 0.18s ease, color 0.18s ease, border-color 0.18s ease !important;
    box-shadow: none !important;
}}
button[data-baseweb="tab"]:hover {{
    background: rgba(148, 163, 184, 0.08) !important;
    color: #F8FAFC !important;
}}
button[data-baseweb="tab"][aria-selected="true"] {{
    background: linear-gradient(180deg, rgba(0, 238, 255, 0.18) 0%, rgba(14, 165, 233, 0.12) 100%) !important;
    border: 1px solid rgba(0, 238, 255, 0.48) !important;
    color: #00EEFF !important;
    font-weight: 800 !important;
    box-shadow: inset 0 -2px 0 #00EEFF, 0 2px 12px rgba(0, 238, 255, 0.15) !important;
}}
div[data-baseweb="tab-border"], div[data-baseweb="tab-highlight"] {{ display: none !important; }}

/* ── Navegación Stateful Persistente del Atleta (.st-key-ath_active_nav) ── */
/* Alto contraste (azul eléctrico + botón activo dorado/ámbar) + indicador claro de deslizamiento */
@keyframes tp-swipe-nudge {{
    0%, 100% {{ transform: translateX(0px); }}
    50% {{ transform: translateX(4px); }}
}}
.tp-nav-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin: 4px 2px 6px 2px;
    padding: 0 2px;
}}
.tp-nav-title {{
    font-family: var(--ax-font-display);
    font-size: 0.74rem;
    font-weight: 900;
    letter-spacing: 0.85px;
    text-transform: uppercase;
    color: #38BDF8;
}}
.tp-nav-swipe-hint {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(250, 204, 21, 0.16);
    border: 1px solid rgba(250, 204, 21, 0.55);
    color: #FDE047;
    font-family: var(--ax-font-display);
    font-size: 0.71rem;
    font-weight: 800;
    padding: 3px 10px;
    border-radius: 999px;
    white-space: nowrap;
}}
.tp-nav-swipe-arrow {{
    display: inline-block;
    animation: tp-swipe-nudge 1.4s ease-in-out infinite;
}}
.st-key-ath_active_nav {{
    position: relative !important;
    z-index: 20 !important;
    margin-top: 0 !important;
    margin-bottom: 12px !important;
}}
.st-key-ath_active_nav::after {{
    content: "";
    position: absolute;
    top: 2px;
    right: 2px;
    bottom: 12px;
    width: 30px;
    border-radius: 0 14px 14px 0;
    background: linear-gradient(90deg, rgba(22, 41, 75, 0) 0%, rgba(16, 30, 56, 0.92) 100%);
    pointer-events: none;
    z-index: 2;
}}
.st-key-ath_active_nav div[role="radiogroup"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: stretch !important;
    gap: 8px !important;
    padding: 10px 26px 12px 10px !important;
    background: linear-gradient(135deg, #101E38 0%, #16294B 100%) !important;
    border: 2px solid rgba(56, 189, 248, 0.55) !important;
    border-radius: 16px !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.08) !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scroll-snap-type: x proximity !important;
    scrollbar-width: thin !important;
    scrollbar-color: #FACC15 rgba(255, 255, 255, 0.14) !important;
}}
.st-key-ath_active_nav div[role="radiogroup"]::-webkit-scrollbar {{
    height: 6px !important;
    display: block !important;
}}
.st-key-ath_active_nav div[role="radiogroup"]::-webkit-scrollbar-track {{
    background: rgba(255, 255, 255, 0.10) !important;
    border-radius: 999px !important;
    margin: 0 10px !important;
}}
.st-key-ath_active_nav div[role="radiogroup"]::-webkit-scrollbar-thumb {{
    background: linear-gradient(90deg, #FACC15, #F59E0B) !important;
    border-radius: 999px !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label {{
    margin: 0 !important;
    padding: 10px 15px !important;
    min-height: 46px !important;
    border-radius: 12px !important;
    border: 1.5px solid rgba(96, 165, 250, 0.65) !important;
    background: linear-gradient(180deg, #1E3A63 0%, #152B4D 100%) !important;
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.30) !important;
    flex: 0 0 auto !important;
    justify-content: center !important;
    align-items: center !important;
    scroll-snap-align: start !important;
    cursor: pointer !important;
    transition: background 0.16s ease, border-color 0.16s ease, transform 0.14s ease, box-shadow 0.16s ease !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label > div:first-child {{
    display: none !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label p {{
    font-family: var(--ax-font-display) !important;
    font-size: 0.88rem !important;
    font-weight: 800 !important;
    color: #FFFFFF !important;
    white-space: nowrap !important;
    margin: 0 !important;
    letter-spacing: 0.15px !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label:hover {{
    background: linear-gradient(180deg, #254B80 0%, #1A3762 100%) !important;
    border-color: #38BDF8 !important;
    transform: translateY(-1px) !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label:hover p {{
    color: #FFFFFF !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label[data-checked="true"],
.st-key-ath_active_nav div[role="radiogroup"] label:has(input:checked) {{
    background: linear-gradient(135deg, #FACC15 0%, #F59E0B 100%) !important;
    border: 2px solid #FEF08A !important;
    box-shadow: 0 4px 18px rgba(250, 204, 21, 0.48) !important;
    transform: translateY(-1px) !important;
}}
.st-key-ath_active_nav div[role="radiogroup"] label[data-checked="true"] p,
.st-key-ath_active_nav div[role="radiogroup"] label:has(input:checked) p {{
    color: #070B12 !important;
    font-weight: 900 !important;
}}

/* ── Tarjetas KPI nativas de Streamlit (st.metric) estilo TrainingPeaks ── */
div[data-testid="stMetric"] {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    padding: 12px 14px !important;
}}
div[data-testid="stMetricLabel"] {{
    color: var(--ax-muted) !important;
    font-size: 0.74rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.4px !important;
}}
div[data-testid="stMetricValue"] {{
    font-family: var(--ax-font-display) !important;
    font-variant-numeric: tabular-nums !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
}}

/* ── Gráficas Plotly & Expanders ── */
.stPlotlyChart {{
    background: var(--ax-surface) !important;
    border-radius: 14px !important;
    border: 1px solid var(--ax-border) !important;
    padding: 6px !important;
    overflow: hidden !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
}}
div.stExpander {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
}}
div[data-testid="stDataFrame"] {{
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}}

/* ═══════════════════════════════════════════════════════════════════
   COMPONENTES TRAININGPEAKS × ALPHAX (TOPBAR + HOME GRID)
   ═══════════════════════════════════════════════════════════════════ */
.tp-topbar {{
    background: linear-gradient(180deg, #11192A 0%, #0C1220 100%);
    border: 1px solid var(--ax-border);
    border-top: 2.5px solid var(--ax-cyan);
    border-radius: 14px;
    padding: 12px 16px;
    margin-bottom: 10px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    box-shadow: 0 8px 26px rgba(0, 0, 0, 0.42);
}}
.tp-topbar-left {{
    display: flex;
    align-items: center;
    gap: 16px;
    min-width: 0;
    flex: 1 1 220px;
}}
.tp-avatar-wrap {{
    position: relative;
    flex-shrink: 0;
}}
.tp-avatar-cam-badge {{
    position: absolute;
    bottom: -2px;
    right: -2px;
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: linear-gradient(135deg, #00EEFF, #0EA5E9);
    color: #050B14;
    border: 2px solid #0C1220;
    font-size: 0.72rem;
    line-height: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.6);
}}
.tp-card-go {{
    font-size: 0.64rem;
    font-weight: 800;
    color: #38BDF8;
    opacity: 0.92;
    white-space: nowrap;
}}

/* ── Visor ampliado de Foto de Perfil estilo WhatsApp / Instagram ── */
@keyframes tp-avatar-zoom {{
    0% {{ opacity: 0; transform: scale(0.84); }}
    100% {{ opacity: 1; transform: scale(1); }}
}}
.st-key-tp_avatar_lightbox {{
    background: radial-gradient(circle at 50% 24%, rgba(0, 238, 255, 0.14) 0%, #0A101E 62%, #070B12 100%) !important;
    border: 1.5px solid rgba(0, 238, 255, 0.42) !important;
    border-radius: 22px !important;
    padding: 18px 16px 16px 16px !important;
    margin: 4px 0 14px 0 !important;
    box-shadow: 0 22px 54px rgba(0, 0, 0, 0.78), 0 0 28px rgba(0, 238, 255, 0.14) !important;
    animation: tp-avatar-zoom 0.22s ease-out !important;
}}
.tp-avatar-zoom-stage {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 6px 0 10px 0;
}}
.tp-avatar-zoom-ring {{
    width: 215px;
    height: 215px;
    border-radius: 50%;
    padding: 4px;
    background: linear-gradient(135deg, #00EEFF 0%, #38BDF8 50%, #FACC15 100%);
    box-shadow: 0 0 36px rgba(0, 238, 255, 0.36), 0 12px 28px rgba(0, 0, 0, 0.65);
    display: flex;
    align-items: center;
    justify-content: center;
}}
.tp-avatar-zoom-inner {{
    width: 100%;
    height: 100%;
    border-radius: 50%;
    overflow: hidden;
    background: #0D1526;
    display: flex;
    align-items: center;
    justify-content: center;
}}
.tp-avatar-zoom-name {{
    font-family: var(--ax-font-display);
    font-size: 1.15rem;
    font-weight: 900;
    color: #FFFFFF;
    margin-top: 12px;
    letter-spacing: -0.01em;
}}
.tp-avatar-zoom-sub {{
    font-size: 0.76rem;
    font-weight: 700;
    color: #94A3B8;
    margin-top: 2px;
}}

/* ── Contenedores interactivos 100% nativos de Streamlit (cero recarga, cero pérdida de sesión) ── */
.st-key-tp_topbar_card {{
    background: linear-gradient(180deg, #11192A 0%, #0C1220 100%) !important;
    border: 1px solid var(--ax-border) !important;
    border-top: 2.5px solid var(--ax-cyan) !important;
    border-radius: 14px !important;
    padding: 10px 14px !important;
    margin-bottom: 8px !important;
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: wrap !important;
    align-items: center !important;
    justify-content: space-between !important;
    column-gap: 14px !important;
    row-gap: 6px !important;
    box-shadow: 0 8px 26px rgba(0, 0, 0, 0.42) !important;
}}
.st-key-tp_topbar_identity {{
    position: relative !important;
    flex: 1 1 250px !important;
    min-width: 0 !important;
    min-height: 0 !important;
    gap: 0 !important;
    row-gap: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-tp_topbar_pmc {{
    position: relative !important;
    flex: 0 1 auto !important;
    min-height: 0 !important;
    gap: 0 !important;
    row-gap: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-tp_topbar_identity > div[data-testid="stElementContainer"],
.st-key-tp_topbar_pmc > div[data-testid="stElementContainer"] {{
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-tp_card_alerts {{
    position: relative !important;
    gap: 0 !important;
    margin: 4px 0 8px 0 !important;
}}
.st-key-tp_rec_ftp_shell {{
    display: grid !important;
    grid-template-columns: minmax(0, 2.35fr) minmax(0, 1fr) !important;
    gap: 10px !important;
    margin: 2px 0 10px 0 !important;
    align-items: stretch !important;
}}
.st-key-tp_card_rec,
.st-key-tp_card_ftp {{
    position: relative !important;
    gap: 0 !important;
    height: 100% !important;
}}
.st-key-tp_card_rec > div:first-child,
.st-key-tp_card_ftp > div:first-child,
.st-key-tp_card_rec .tp-card,
.st-key-tp_card_ftp .tp-card {{
    height: 100% !important;
}}

/* Botones nativos invisibles superpuestos exactamente sobre cada tarjeta y avatar */
.st-key-btn_tap_avatar {{
    position: absolute !important;
    top: -2px !important;
    left: -2px !important;
    width: 80px !important;
    height: 80px !important;
    z-index: 9 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-btn_tap_perfil {{
    position: absolute !important;
    top: 0 !important;
    left: 94px !important;
    right: 0 !important;
    bottom: 0 !important;
    z-index: 7 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-btn_tap_pmc,
.st-key-btn_tap_alerts,
.st-key-btn_tap_rec,
.st-key-btn_tap_ftp {{
    position: absolute !important;
    inset: 0 !important;
    width: 100% !important;
    height: 100% !important;
    z-index: 8 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-btn_tap_avatar > div,
.st-key-btn_tap_perfil > div,
.st-key-btn_tap_pmc > div,
.st-key-btn_tap_alerts > div,
.st-key-btn_tap_rec > div,
.st-key-btn_tap_ftp > div {{
    width: 100% !important;
    height: 100% !important;
}}
.st-key-btn_tap_avatar button,
.st-key-btn_tap_perfil button,
.st-key-btn_tap_pmc button,
.st-key-btn_tap_alerts button,
.st-key-btn_tap_rec button,
.st-key-btn_tap_ftp button {{
    width: 100% !important;
    height: 100% !important;
    min-height: 100% !important;
    opacity: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    cursor: pointer !important;
}}
.st-key-btn_tap_avatar button {{
    border-radius: 50% !important;
}}
.st-key-tp_topbar_pmc:hover .tp-pmc-pill {{
    transform: translateY(-2px);
    background: rgba(15, 28, 48, 0.92);
    border-color: rgba(0, 238, 255, 0.55);
    box-shadow: 0 4px 14px rgba(0, 238, 255, 0.18);
}}
.st-key-tp_card_rec:hover .tp-card,
.st-key-tp_card_ftp:hover .tp-card,
.st-key-tp_card_alerts:hover .tp-alert-strip {{
    transform: translateY(-2px);
    border-color: rgba(0, 238, 255, 0.52);
    box-shadow: 0 8px 22px rgba(0, 238, 255, 0.16);
}}
.tp-pmc-pill,
.tp-card,
.tp-alert-strip {{
    transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
}}
/* Botón Cerrar Sesión al final de la app */
.st-key-logout_btn button {{
    border: 1px solid rgba(255, 75, 75, 0.42) !important;
    color: #FCA5A5 !important;
    background: rgba(255, 75, 75, 0.08) !important;
}}
.st-key-logout_btn button:hover {{
    border-color: #FF4B4B !important;
    color: #FFFFFF !important;
    background: rgba(255, 75, 75, 0.22) !important;
    box-shadow: 0 4px 14px rgba(255, 75, 75, 0.25) !important;
}}
/* Sub-pestañas stateful de Salud / Carga / Potencia (Intervals.icu) */
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"],
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 6px !important;
    padding: 5px !important;
    background: rgba(15, 22, 36, 0.92) !important;
    border: 1px solid rgba(56, 189, 248, 0.28) !important;
    border-radius: 12px !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scrollbar-width: thin !important;
    scrollbar-color: rgba(0, 238, 255, 0.55) transparent !important;
    margin-bottom: 10px !important;
}}
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label {{
    margin: 0 !important;
    padding: 8px 13px !important;
    min-height: 40px !important;
    border-radius: 9px !important;
    border: 1px solid rgba(148, 163, 184, 0.20) !important;
    background: rgba(20, 31, 52, 0.72) !important;
    flex: 1 0 auto !important;
    justify-content: center !important;
    align-items: center !important;
    cursor: pointer !important;
    transition: background 0.15s ease, border-color 0.15s ease !important;
}}
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label > div:first-child,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label > div:first-child {{
    display: none !important;
}}
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label p {{
    font-family: var(--ax-font-display) !important;
    font-size: 0.80rem !important;
    font-weight: 700 !important;
    color: #CBD5E1 !important;
    white-space: nowrap !important;
    margin: 0 !important;
}}
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"],
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked),
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"],
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked) {{
    background: linear-gradient(135deg, rgba(0, 238, 255, 0.22), rgba(14, 165, 233, 0.18)) !important;
    border: 1.5px solid #00EEFF !important;
    box-shadow: 0 2px 12px rgba(0, 238, 255, 0.20) !important;
}}
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"] p,
[class*="st-key-ath_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked) p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"] p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked) p {{
    color: #00EEFF !important;
    font-weight: 800 !important;
}}
.tp-avatar {{
    width: 76px;
    height: 76px;
    border-radius: 50%;
    background: linear-gradient(135deg, rgba(0,238,255,0.20), rgba(14,165,233,0.26));
    border: 2.5px solid var(--ax-cyan);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 0 18px rgba(0,238,255,0.34);
}}
.tp-avatar-dot {{
    position: absolute;
    bottom: 0;
    right: 0;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--ax-green);
    border: 2px solid #0C1220;
}}
.tp-topbar-meta {{
    min-width: 0;
    line-height: 1.28;
    padding-left: 14px;
    border-left: 1.5px solid rgba(0, 238, 255, 0.22);
}}
.tp-topbar-name-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
}}
.tp-topbar-name {{
    color: #FFFFFF;
    font-size: 1.08rem;
    font-weight: 800;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}
.tp-topbar-sub {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    margin-top: 4px;
}}
.tp-chip-brand {{
    background: rgba(0, 238, 255, 0.14);
    color: var(--ax-cyan);
    border: 1px solid rgba(0, 238, 255, 0.30);
    font-size: 0.64rem;
    font-weight: 800;
    padding: 2px 7px;
    border-radius: 999px;
    letter-spacing: 0.6px;
    text-transform: uppercase;
}}
.tp-chip-dev {{
    background: rgba(56, 189, 248, 0.10);
    color: #BAE6FD;
    border: 1px solid rgba(56, 189, 248, 0.28);
    font-size: 0.66rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
}}
.tp-chip-race {{
    background: rgba(250, 204, 21, 0.12);
    color: #FDE047;
    border: 1px solid rgba(250, 204, 21, 0.30);
    font-size: 0.66rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
}}

/* Fila única de Recuperación Hoy (HRV · FC Reposo · Sueño) + Umbral FTP */
.tp-rec-ftp-row {{
    display: grid;
    grid-template-columns: minmax(0, 2.35fr) minmax(0, 1fr);
    gap: 10px;
    margin: 8px 0 14px 0;
}}
.tp-rec-items {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    margin-top: 8px;
}}
.tp-rec-cell {{
    background: rgba(7, 11, 18, 0.58);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 10px;
    padding: 8px 8px;
    text-align: center;
    font-variant-numeric: tabular-nums;
}}
.tp-rec-cell-lbl {{
    color: var(--ax-muted);
    font-size: 0.62rem;
    font-weight: 800;
    letter-spacing: 0.45px;
    text-transform: uppercase;
}}
.tp-rec-cell-val {{
    font-family: var(--ax-font-display);
    font-size: 1.08rem;
    font-weight: 900;
    line-height: 1.2;
    margin-top: 3px;
}}

/* TrainingPeaks PMC Header Pills (Fitness · Fatigue · Form) */
.tp-pmc-strip {{
    display: grid;
    grid-template-columns: repeat(3, minmax(76px, 1fr));
    gap: 7px;
    flex: 0 1 auto;
}}
.tp-pmc-pill {{
    background: rgba(7, 11, 18, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 10px;
    padding: 6px 10px;
    text-align: center;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}}
.tp-pmc-lbl {{
    font-size: 0.60rem;
    font-weight: 800;
    letter-spacing: 0.65px;
    text-transform: uppercase;
    color: var(--ax-muted);
}}
.tp-pmc-val {{
    font-family: var(--ax-font-display);
    font-size: 1.08rem;
    font-weight: 900;
    margin-top: 2px;
}}
.tp-pmc-sub {{
    font-size: 0.58rem;
    font-weight: 700;
    opacity: 0.85;
    margin-top: 1px;
}}

/* Home Summary Grid (4 cols Web -> 2x2 Mobile) */
.tp-home-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    margin: 8px 0 14px 0;
}}
.tp-card {{
    background: var(--ax-surface);
    border: 1px solid var(--ax-border);
    border-radius: 13px;
    padding: 12px 12px 11px 12px;
    position: relative;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 104px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.32);
}}
.tp-card-accent {{
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3px;
}}
.tp-card-hdr {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    color: var(--ax-muted);
    font-size: 0.67rem;
    font-weight: 800;
    letter-spacing: 0.55px;
    text-transform: uppercase;
}}
.tp-kpi-val {{
    font-variant-numeric: tabular-nums;
    font-size: 1.32rem;
    font-weight: 900;
    color: #FFFFFF;
    line-height: 1.15;
    margin: 6px 0 4px 0;
}}
.tp-kpi-unit {{
    font-size: 0.72rem;
    font-weight: 700;
    color: var(--ax-muted);
}}
.tp-card-foot {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    flex-wrap: wrap;
    margin-top: 2px;
}}
.tp-pill-tag {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 0.64rem;
    font-weight: 800;
    padding: 2px 7px;
    border-radius: 6px;
}}
.tp-date-meta {{
    font-size: 0.63rem;
    color: var(--ax-subtle);
    font-weight: 600;
}}

/* Alert Strip */
.tp-alert-strip {{
    background: linear-gradient(90deg, rgba(255, 75, 75, 0.16) 0%, rgba(15, 22, 36, 0.96) 100%);
    border: 1px solid rgba(255, 75, 75, 0.45);
    border-left: 4px solid #FF4B4B;
    border-radius: 11px;
    padding: 10px 14px;
    margin: 4px 0 12px 0;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
}}

/* ── RESPONSIVE MÓVIL (<= 768px — Experiencia TrainingPeaks Mobile App) ── */
@media (max-width: 768px) {{
    div[data-testid="stMainBlockContainer"], .stMainBlockContainer, section.main .block-container {{
        padding-top: calc(4.1rem + env(safe-area-inset-top, 0px)) !important;
        padding-left: 0.68rem !important;
        padding-right: 0.68rem !important;
        padding-bottom: calc(2.2rem + env(safe-area-inset-bottom, 0px)) !important;
    }}
    .tp-topbar,
    .st-key-tp_topbar_card {{
        flex-direction: column !important;
        align-items: stretch !important;
        padding: 9px 10px !important;
        gap: 4px !important;
        row-gap: 4px !important;
    }}
    .st-key-tp_topbar_identity,
    .st-key-tp_topbar_pmc {{
        width: 100% !important;
        flex: 0 1 auto !important;
    }}
    .tp-topbar-left {{
        gap: 14px;
    }}
    .tp-topbar-meta {{
        padding-left: 12px;
    }}
    .st-key-btn_tap_avatar {{
        width: 72px !important;
        height: 72px !important;
    }}
    .st-key-btn_tap_perfil {{
        left: 86px !important;
    }}
    .st-key-tp_rec_ftp_shell {{
        grid-template-columns: 1fr !important;
        gap: 8px !important;
        margin: 2px 0 8px 0 !important;
    }}
    .tp-avatar {{
        width: 68px;
        height: 68px;
    }}
    .tp-avatar-zoom-ring {{
        width: 195px;
        height: 195px;
    }}
    .tp-topbar-name {{
        font-size: 0.98rem;
    }}
    .tp-pmc-strip {{
        width: 100%;
        grid-template-columns: repeat(3, 1fr);
    }}
    .tp-pmc-pill {{
        padding: 6px 6px;
    }}
    .tp-pmc-val {{
        font-size: 1.0rem;
    }}
    .tp-home-grid {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 8px;
        margin: 6px 0 12px 0;
    }}
    .tp-rec-ftp-row {{
        grid-template-columns: 1fr;
        gap: 8px;
        margin: 6px 0 12px 0;
    }}
    .tp-rec-items {{
        gap: 6px;
    }}
    .tp-rec-cell {{
        padding: 7px 4px;
    }}
    .tp-rec-cell-val {{
        font-size: 0.96rem;
    }}
    .tp-card {{
        padding: 10px 10px 9px 10px;
        min-height: 94px;
    }}
    .tp-kpi-val {{
        font-size: 1.16rem;
    }}
    div[data-baseweb="tab-list"] {{
        padding: 5px !important;
        gap: 5px !important;
        border-radius: 12px !important;
    }}
    button[data-baseweb="tab"] {{
        flex: 0 0 auto !important;
        padding: 9px 12px !important;
        font-size: 0.80rem !important;
        min-height: 44px !important;
    }}
    .st-key-ath_active_nav div[role="radiogroup"] {{
        padding: 9px 26px 11px 9px !important;
        gap: 7px !important;
        border-radius: 14px !important;
    }}
    .st-key-ath_active_nav div[role="radiogroup"] label {{
        padding: 10px 14px !important;
        min-height: 46px !important;
    }}
    .st-key-ath_active_nav div[role="radiogroup"] label p {{
        font-size: 0.86rem !important;
    }}
    .stButton > button {{
        font-size: 0.84rem !important;
        min-height: 44px !important;
    }}
}}

@media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
    }}
}}
</style>
"""


# ═════════════════════════════════════════════════════════════════════
#  2. CSS: CRM ADMINISTRADOR (TRAININGPEAKS COACH EDITION × ALPHAX)
# ═════════════════════════════════════════════════════════════════════

def get_admin_tp_css() -> str:
    """Retorna CSS TrainingPeaks Coach Edition × AlphaX para main.py (Web + Móvil)."""
    return f"""{_FONTS_LINK}
<style>
:root {{
    color-scheme: dark;
    --ax-bg: #070B12;
    --ax-rail: #0B101C;
    --ax-surface: #101726;
    --ax-surface-2: #162035;
    --ax-border: rgba(148, 163, 184, 0.16);
    --ax-border-strong: rgba(0, 238, 255, 0.34);
    --ax-cyan: #00EEFF;
    --ax-text: #F1F5F9;
    --ax-muted: #94A3B8;
    --ax-subtle: #64748B;
    --ax-font-display: 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif;
    --ax-font-body: 'Nunito Sans', 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif;
}}

/* ── Base & Jerarquía Tipográfica Limpia (Sin forzar todo en cyan) ── */
html, body, [class*="css"], .stApp {{
    font-family: var(--ax-font-body) !important;
    background-color: var(--ax-bg) !important;
    color: var(--ax-text) !important;
    -webkit-font-smoothing: antialiased;
}}
body, .stApp {{
    background-image:
        radial-gradient(ellipse 70% 38% at 60% -12%, rgba(0, 238, 255, 0.06) 0%, transparent 65%) !important;
}}
h1, h2, h3 {{
    font-family: var(--ax-font-display) !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
    letter-spacing: -0.015em !important;
}}
h4, h5, h6 {{
    font-family: var(--ax-font-display) !important;
    color: #E2E8F0 !important;
    font-weight: 700 !important;
}}
p, li {{
    color: #E2E8F0;
}}
.stCaption, small {{
    color: var(--ax-muted) !important;
}}
label[data-testid="stWidgetLabel"] p {{
    color: #CBD5E1 !important;
    font-weight: 600 !important;
    font-size: 0.88rem !important;
}}

/* Contenedor principal limpio (con margen seguro debajo de la barra superior de Streamlit) */
div[data-testid="stMainBlockContainer"], .stMainBlockContainer, section.main .block-container, .block-container {{
    padding-top: 4.5rem !important;
    padding-bottom: calc(2.6rem + env(safe-area-inset-bottom, 0px)) !important;
}}
header[data-testid="stHeader"] {{
    background: transparent !important;
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
}}

/* ── Sidebar Rail estilo TrainingPeaks Coach Edition ── */
section[data-testid="stSidebar"] {{
    background-color: var(--ax-rail) !important;
    border-right: 1px solid var(--ax-border) !important;
}}
section[data-testid="stSidebar"] > div:first-child {{
    padding-top: 0.8rem !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] > label {{
    font-family: var(--ax-font-display) !important;
    font-size: 0.72rem !important;
    font-weight: 800 !important;
    color: var(--ax-subtle) !important;
    letter-spacing: 0.9px !important;
    text-transform: uppercase !important;
    margin-bottom: 6px !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] {{
    gap: 3px !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label {{
    padding: 9px 12px !important;
    margin-bottom: 2px !important;
    border-radius: 10px !important;
    border-left: 3px solid transparent !important;
    transition: background 0.16s ease, border-color 0.16s ease !important;
    min-height: 40px !important;
}}
/* Ocultar el círculo nativo del radio en el sidebar para aspecto de menú SaaS TrainingPeaks */
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label > div:first-child {{
    display: none !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label:hover {{
    background-color: rgba(148, 163, 184, 0.08) !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label p,
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label span {{
    font-family: var(--ax-font-display) !important;
    font-size: 0.95rem !important;
    font-weight: 600 !important;
    color: #CBD5E1 !important;
    letter-spacing: 0.1px !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label[data-checked="true"],
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {{
    background: linear-gradient(90deg, rgba(0, 238, 255, 0.14) 0%, rgba(0, 238, 255, 0.03) 100%) !important;
    border-left: 3px solid var(--ax-cyan) !important;
}}
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label[data-checked="true"] p,
section[data-testid="stSidebar"] div[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) p {{
    color: var(--ax-cyan) !important;
    font-weight: 800 !important;
}}

/* ── Tarjetas KPI (st.metric y .metric-card) estilo TrainingPeaks ── */
.metric-card {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-top: 2.5px solid var(--ax-cyan) !important;
    padding: 16px 18px !important;
    border-radius: 12px !important;
    color: var(--ax-text) !important;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.30) !important;
}}
div[data-testid="stMetric"] {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    padding: 14px 16px !important;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.24) !important;
}}
div[data-testid="stMetricLabel"] p {{
    color: var(--ax-muted) !important;
    font-size: 0.74rem !important;
    font-weight: 800 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.45px !important;
}}
div[data-testid="stMetricValue"] {{
    font-family: var(--ax-font-display) !important;
    font-variant-numeric: tabular-nums !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
}}

/* ── Pestañas estilo TrainingPeaks (Limpia, Escroleable en Móvil) ── */
div[data-baseweb="tab-list"] {{
    gap: 6px !important;
    padding: 5px !important;
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scrollbar-width: none !important;
    margin-bottom: 12px !important;
}}
/* Sub-navegación persistente de Contabilidad (Resumen | Pagos | Gastos) y Garmin/Intervals */
.st-key-contabilidad_subtab div[role="radiogroup"],
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 6px !important;
    padding: 6px !important;
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    overflow-x: auto !important;
    scrollbar-width: none !important;
    margin-bottom: 14px !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"]::-webkit-scrollbar,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"]::-webkit-scrollbar {{ display: none !important; }}
.st-key-contabilidad_subtab div[role="radiogroup"] label,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label {{
    margin: 0 !important;
    padding: 9px 16px !important;
    min-height: 42px !important;
    border-radius: 9px !important;
    border: 1px solid transparent !important;
    flex: 1 0 auto !important;
    justify-content: center !important;
    align-items: center !important;
    cursor: pointer !important;
    transition: background 0.16s ease, border-color 0.16s ease !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label > div:first-child,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label > div:first-child {{
    display: none !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label p {{
    font-family: var(--ax-font-display) !important;
    font-size: 0.90rem !important;
    font-weight: 700 !important;
    color: var(--ax-muted) !important;
    white-space: nowrap !important;
    margin: 0 !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label:hover,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:hover {{
    background: rgba(148, 163, 184, 0.09) !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label:hover p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:hover p {{
    color: #F8FAFC !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label[data-checked="true"],
.st-key-contabilidad_subtab div[role="radiogroup"] label:has(input:checked),
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"],
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked) {{
    background: rgba(0, 238, 255, 0.14) !important;
    border: 1px solid rgba(0, 238, 255, 0.45) !important;
    box-shadow: inset 0 -2px 0 #00EEFF !important;
}}
.st-key-contabilidad_subtab div[role="radiogroup"] label[data-checked="true"] p,
.st-key-contabilidad_subtab div[role="radiogroup"] label:has(input:checked) p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label[data-checked="true"] p,
[class*="st-key-crm_icu_"][class*="_subtab"] div[role="radiogroup"] label:has(input:checked) p {{
    color: var(--ax-cyan) !important;
    font-weight: 800 !important;
}}
div[data-baseweb="tab-list"]::-webkit-scrollbar {{ display: none !important; }}
button[data-baseweb="tab"] {{
    font-family: var(--ax-font-display) !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 9px !important;
    padding: 8px 14px !important;
    min-height: 40px !important;
    color: var(--ax-muted) !important;
    font-weight: 700 !important;
    font-size: 0.86rem !important;
    white-space: nowrap !important;
    transition: background 0.16s ease, color 0.16s ease !important;
}}
button[data-baseweb="tab"]:hover {{
    background: rgba(148, 163, 184, 0.08) !important;
    color: #F8FAFC !important;
}}
button[data-baseweb="tab"][aria-selected="true"] {{
    background: rgba(0, 238, 255, 0.14) !important;
    border: 1px solid rgba(0, 238, 255, 0.42) !important;
    color: var(--ax-cyan) !important;
    font-weight: 800 !important;
}}
div[data-baseweb="tab-border"], div[data-baseweb="tab-highlight"] {{ display: none !important; }}

/* ── Inputs, Selects, DatePickers, Expanders & Gráficas ── */
.stDataFrame,
.stTextInput > div > div > input,
.stSelectbox > div > div > div,
.stNumberInput > div > div > input,
.stDateInput input,
.stTextArea textarea {{
    color: #F8FAFC !important;
    caret-color: var(--ax-cyan) !important;
}}
[data-testid="InputInstructions"],
div[data-testid="stNumberInput"] [data-testid="InputInstructions"],
div[data-testid="stTextInput"] [data-testid="InputInstructions"] {{
    display: none !important;
}}
div[data-baseweb="input"] > div,
div[data-baseweb="base-input"],
div[data-baseweb="textarea"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="datepicker"] > div {{
    background-color: #0E1525 !important;
    border: 1px solid rgba(148, 163, 184, 0.24) !important;
    border-radius: 10px !important;
    color: #F8FAFC !important;
}}
div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within {{
    border-color: var(--ax-cyan) !important;
    box-shadow: 0 0 0 3px rgba(0, 238, 255, 0.16) !important;
}}
div[data-baseweb="menu"], div[role="listbox"], div[role="option"] {{
    background-color: #0F172A !important;
    color: #F8FAFC !important;
}}
div[role="option"]:hover, div[role="option"][aria-selected="true"] {{
    background-color: rgba(0, 238, 255, 0.18) !important;
    color: var(--ax-cyan) !important;
    font-weight: 700 !important;
}}

/* Calendar popover — Alto contraste en dark mode */
div[data-baseweb="calendar"], div[data-baseweb="calendar"] > div {{
    background-color: #111827 !important;
    color: #FFFFFF !important;
    border-radius: 10px !important;
}}
div[data-baseweb="calendar"] button {{
    color: var(--ax-cyan) !important;
    background-color: transparent !important;
    border: none !important;
}}
div[data-baseweb="calendar"] button:hover {{
    background-color: rgba(0, 238, 255, 0.16) !important;
    color: #FFFFFF !important;
}}
div[data-baseweb="calendar"] [role="gridcell"] {{
    color: #F8FAFC !important;
    font-weight: 700 !important;
}}
div[data-baseweb="calendar"] [role="gridcell"]:hover {{
    color: var(--ax-cyan) !important;
}}
div[data-baseweb="calendar"] [role="gridcell"][aria-selected="true"] {{
    color: #050505 !important;
    font-weight: 900 !important;
}}
div[data-baseweb="calendar"] [role="gridcell"][aria-selected="true"]::after {{
    background-color: var(--ax-cyan) !important;
}}
div[data-baseweb="calendar"] [role="gridcell"][aria-disabled="true"] {{
    color: #475569 !important;
    opacity: 0.45 !important;
}}

/* Botones Coach Edition */
.stButton > button,
.stDownloadButton > button,
div[data-testid="stFormSubmitButton"] > button {{
    font-family: var(--ax-font-display) !important;
    border-radius: 9px !important;
    font-weight: 700 !important;
    border: 1px solid rgba(0, 238, 255, 0.36) !important;
    color: #E2F8FF !important;
    background-color: rgba(16, 23, 38, 0.9) !important;
    transition: all 0.18s ease !important;
}}
.stButton > button:hover,
.stDownloadButton > button:hover,
div[data-testid="stFormSubmitButton"] > button:hover {{
    background-color: rgba(0, 238, 255, 0.16) !important;
    border-color: var(--ax-cyan) !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 14px rgba(0, 238, 255, 0.22) !important;
}}
.stButton > button[kind="primary"],
div[data-testid="stFormSubmitButton"] > button[kind="primary"] {{
    background: linear-gradient(135deg, #00EEFF 0%, #0EA5E9 100%) !important;
    color: #04101A !important;
    border-color: #00EEFF !important;
    font-weight: 800 !important;
}}

/* Tarjetas Plotly, Expanders y Tablas */
.stPlotlyChart {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 13px !important;
    padding: 6px !important;
    overflow: hidden !important;
}}
div.stExpander {{
    background: var(--ax-surface) !important;
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
}}
div[data-testid="stDataFrame"] {{
    border: 1px solid var(--ax-border) !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}}
div[data-testid="stDataEditor"] button,
div[data-testid="stDataEditor"] div,
div[data-testid="stDataEditor"] span {{
    font-size: 1.02rem !important;
    font-weight: 700 !important;
    color: #FFFFFF !important;
}}

/* ── Topbar de Sección Coach CRM ── */
.tp-crm-topbar {{
    background: linear-gradient(90deg, rgba(16, 23, 38, 0.96) 0%, rgba(11, 16, 28, 0.96) 100%);
    border: 1px solid var(--ax-border);
    border-left: 3.5px solid var(--ax-cyan);
    border-radius: 12px;
    padding: 13px 18px;
    margin-top: 0.4rem;
    margin-bottom: 14px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
}}
.tp-crm-title {{
    font-family: var(--ax-font-display);
    font-size: 1.18rem;
    font-weight: 800;
    color: #FFFFFF;
    line-height: 1.2;
}}
.tp-crm-sub {{
    font-size: 0.80rem;
    color: var(--ax-muted);
    margin-top: 2px;
}}
.tp-crm-badge {{
    background: rgba(0, 238, 255, 0.12);
    color: var(--ax-cyan);
    border: 1px solid rgba(0, 238, 255, 0.30);
    font-family: var(--ax-font-display);
    font-size: 0.68rem;
    font-weight: 800;
    letter-spacing: 0.7px;
    text-transform: uppercase;
    padding: 4px 10px;
    border-radius: 999px;
}}

/* ── Responsive Móvil para el Admin CRM ── */
@media (max-width: 768px) {{
    div[data-testid="stMainBlockContainer"], .stMainBlockContainer, section.main .block-container {{
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
        padding-top: 3.6rem !important;
    }}
    .tp-crm-topbar {{
        padding: 10px 12px;
    }}
    .tp-crm-title {{
        font-size: 1.02rem;
    }}
    div[data-testid="stMetric"] {{
        padding: 10px 12px !important;
    }}
}}
</style>
"""


# ═════════════════════════════════════════════════════════════════════
#  3. COMPONENTES HTML REUTILIZABLES (ESTILO TRAININGPEAKS × ALPHAX)
# ═════════════════════════════════════════════════════════════════════

def _athlete_initials(name: str) -> str:
    parts = [p for p in str(name or "").strip().split() if p]
    if not parts:
        return "AX"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def build_tp_athlete_topbar_html(
    athlete_name: str,
    symbol_b64: str = "",
    badge_html: str = "",
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_linked: bool = False,
    goal_race_name: Optional[str] = None,
    goal_race_date: Optional[date] = None,
    avatar_b64: Optional[str] = None,
    device_name: str = "Garmin",
) -> str:
    """
    Cabecera estilo TrainingPeaks (Web + Móvil):
      - Izquierda: Foto de perfil del deportista (o iniciales) + Nombre + badge Activo al lado +
        Tag ALPHAX PRO + Dispositivo (Garmin) + "Faltan X días para <objetivo principal>"
      - Derecha: Pills PMC con colores exactos de TrainingPeaks:
        Fitness/CTL en AZUL (+ Ramp Rate), Fatigue/ATL en FUCSIA, Form/TSB en AMARILLO.
    """
    lat = intervals_latest or {}
    ctl = lat.get("ctl")
    atl = lat.get("atl")
    tsb = lat.get("tsb")
    ramp = lat.get("ramp_rate")

    ctl_txt = f"{float(ctl):.0f}" if ctl is not None else "--"
    atl_txt = f"{float(atl):.0f}" if atl is not None else "--"
    tsb_txt = f"{float(tsb):+.0f}" if tsb is not None else "--"
    ramp_txt = f"Ramp {float(ramp):+.1f}" if ramp is not None else "Aptitud"
    _, _, tsb_lbl = _tsb_semantic(tsb)

    # Foto del deportista (o iniciales limpias, nunca el logo de AlphaX)
    if avatar_b64 and str(avatar_b64).strip():
        avatar_inner = (
            f'<img src="data:image/jpeg;base64,{str(avatar_b64).strip()}" alt="{_e(athlete_name)}" '
            'style="width:100%;height:100%;object-fit:cover;border-radius:50%;display:block;">'
        )
    else:
        initials = _athlete_initials(athlete_name)
        avatar_inner = (
            f'<span style="font-family:Outfit,sans-serif;font-size:0.95rem;font-weight:900;'
            f'color:#00EEFF;letter-spacing:0.5px;">{_e(initials)}</span>'
        )

    # Dispositivo usado (nunca mostrar "Garmin inactivo")
    dev_clean = (device_name or "Garmin").strip()
    dev_chip = (
        f'<span class="tp-chip-dev">⌚ Dispositivo: {_e(dev_clean)}</span>'
        if intervals_linked
        else '<span class="tp-chip-dev">⌚ Dispositivo: Conectar Garmin</span>'
    )

    # Countdown de objetivo principal
    race_chip = ""
    if goal_race_date:
        try:
            d_obj = goal_race_date if isinstance(goal_race_date, date) else date.fromisoformat(str(goal_race_date)[:10])
            days_left = (d_obj - date.today()).days
            r_label = (goal_race_name or "").strip()
            target_txt = r_label if r_label else "tu objetivo principal"
            if len(target_txt) > 36:
                target_txt = target_txt[:35] + "…"
            if days_left > 1:
                race_chip = f'<span class="tp-chip-race">🏁 Faltan {days_left} días para {_e(target_txt)}</span>'
            elif days_left == 1:
                race_chip = f'<span class="tp-chip-race">🏁 Falta 1 día para {_e(target_txt)}</span>'
            elif days_left == 0:
                race_chip = f'<span class="tp-chip-race">🏁 ¡HOY es {_e(target_txt)}!</span>'
        except Exception:
            race_chip = ""
    elif goal_race_name and str(goal_race_name).strip():
        r_label = str(goal_race_name).strip()
        if len(r_label) > 34:
            r_label = r_label[:33] + "…"
        race_chip = f'<span class="tp-chip-race">🏁 Objetivo: {_e(r_label)}</span>'

    identity_html = f"""
<div class="tp-topbar-left">
    <div class="tp-avatar-wrap" title="Toca tu foto para cambiarla">
        <div class="tp-avatar" style="overflow:hidden;padding:0;">
            {avatar_inner}
        </div>
        <span class="tp-avatar-cam-badge" aria-hidden="true">📷</span>
    </div>
    <div class="tp-topbar-meta">
        <div class="tp-topbar-name-row">
            <div class="tp-topbar-name">{_e(athlete_name)}</div>
            {badge_html}
        </div>
        <div class="tp-topbar-sub">
            <span class="tp-chip-brand">⚡ ALPHAX PRO</span>
            {dev_chip}
            {race_chip}
        </div>
    </div>
</div>
"""

    pmc_html = f"""
<div class="tp-pmc-strip" aria-label="Performance Management Chart">
    <div class="tp-pmc-pill" style="border-top:2.5px solid #2B8AEF;">
        <div class="tp-pmc-lbl" style="color:#93C5FD;">Fitness · CTL ↗</div>
        <div class="tp-pmc-val" style="color:#38BDF8;">{ctl_txt}</div>
        <div class="tp-pmc-sub" style="color:#7DD3FC;">{_e(ramp_txt)}</div>
    </div>
    <div class="tp-pmc-pill" style="border-top:2.5px solid #EC4899;">
        <div class="tp-pmc-lbl" style="color:#F9A8D4;">Fatigue · ATL ↗</div>
        <div class="tp-pmc-val" style="color:#F472B6;">{atl_txt}</div>
        <div class="tp-pmc-sub" style="color:#F9A8D4;">Fatiga</div>
    </div>
    <div class="tp-pmc-pill" style="border-top:2.5px solid #FACC15;">
        <div class="tp-pmc-lbl" style="color:#FEF08A;">Form · TSB ↗</div>
        <div class="tp-pmc-val" style="color:#FACC15;">{tsb_txt}</div>
        <div class="tp-pmc-sub" style="color:#FDE047;">{_e(tsb_lbl)}</div>
    </div>
</div>
"""
    return f'<div class="tp-topbar">{identity_html}{pmc_html}</div>'


def build_tp_athlete_topbar_parts(
    *,
    athlete_name: str,
    badge_html: str,
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_linked: bool = False,
    goal_race_name: Optional[str] = None,
    goal_race_date: Optional[Any] = None,
    avatar_b64: Optional[str] = None,
    device_name: str = "Garmin",
) -> tuple[str, str]:
    """Devuelve `(identity_html, pmc_html)` por separado para botones nativos superpuestos sin recarga."""
    lat = intervals_latest or {}
    ctl = lat.get("ctl")
    atl = lat.get("atl")
    tsb = lat.get("tsb")
    ramp = lat.get("ramp_rate")

    ctl_txt = f"{float(ctl):.0f}" if ctl is not None else "--"
    atl_txt = f"{float(atl):.0f}" if atl is not None else "--"
    tsb_txt = f"{float(tsb):+.0f}" if tsb is not None else "--"
    ramp_txt = f"Ramp {float(ramp):+.1f}" if ramp is not None else "Aptitud"
    _, _, tsb_lbl = _tsb_semantic(tsb)

    if avatar_b64 and str(avatar_b64).strip():
        avatar_inner = (
            f'<img src="data:image/jpeg;base64,{str(avatar_b64).strip()}" alt="{_e(athlete_name)}" '
            'style="width:100%;height:100%;object-fit:cover;border-radius:50%;display:block;">'
        )
    else:
        initials = _athlete_initials(athlete_name)
        avatar_inner = (
            f'<span style="font-family:Outfit,sans-serif;font-size:0.95rem;font-weight:900;'
            f'color:#00EEFF;letter-spacing:0.5px;">{_e(initials)}</span>'
        )

    dev_clean = (device_name or "Garmin").strip()
    dev_chip = (
        f'<span class="tp-chip-dev">⌚ Dispositivo: {_e(dev_clean)}</span>'
        if intervals_linked
        else '<span class="tp-chip-dev">⌚ Dispositivo: Conectar Garmin</span>'
    )

    race_chip = ""
    if goal_race_date:
        try:
            d_obj = goal_race_date if isinstance(goal_race_date, date) else date.fromisoformat(str(goal_race_date)[:10])
            days_left = (d_obj - date.today()).days
            r_label = (goal_race_name or "").strip()
            target_txt = r_label if r_label else "tu objetivo principal"
            if len(target_txt) > 36:
                target_txt = target_txt[:35] + "…"
            if days_left > 1:
                race_chip = f'<span class="tp-chip-race">🏁 Faltan {days_left} días para {_e(target_txt)}</span>'
            elif days_left == 1:
                race_chip = f'<span class="tp-chip-race">🏁 Falta 1 día para {_e(target_txt)}</span>'
            elif days_left == 0:
                race_chip = f'<span class="tp-chip-race">🏁 ¡HOY es {_e(target_txt)}!</span>'
        except Exception:
            race_chip = ""
    elif goal_race_name and str(goal_race_name).strip():
        r_label = str(goal_race_name).strip()
        if len(r_label) > 34:
            r_label = r_label[:33] + "…"
        race_chip = f'<span class="tp-chip-race">🏁 Objetivo: {_e(r_label)}</span>'

    identity_html = f"""
<div class="tp-topbar-left">
    <div class="tp-avatar-wrap" title="Toca tu foto para cambiarla">
        <div class="tp-avatar" style="overflow:hidden;padding:0;">
            {avatar_inner}
        </div>
        <span class="tp-avatar-cam-badge" aria-hidden="true">📷</span>
    </div>
    <div class="tp-topbar-meta">
        <div class="tp-topbar-name-row">
            <div class="tp-topbar-name">{_e(athlete_name)}</div>
            {badge_html}
        </div>
        <div class="tp-topbar-sub">
            <span class="tp-chip-brand">⚡ ALPHAX PRO</span>
            {dev_chip}
            {race_chip}
        </div>
    </div>
</div>
"""

    pmc_html = f"""
<div class="tp-pmc-strip" aria-label="Performance Management Chart">
    <div class="tp-pmc-pill" style="border-top:2.5px solid #2B8AEF;">
        <div class="tp-pmc-lbl" style="color:#93C5FD;">Fitness · CTL ↗</div>
        <div class="tp-pmc-val" style="color:#38BDF8;">{ctl_txt}</div>
        <div class="tp-pmc-sub" style="color:#7DD3FC;">{_e(ramp_txt)}</div>
    </div>
    <div class="tp-pmc-pill" style="border-top:2.5px solid #EC4899;">
        <div class="tp-pmc-lbl" style="color:#F9A8D4;">Fatigue · ATL ↗</div>
        <div class="tp-pmc-val" style="color:#F472B6;">{atl_txt}</div>
        <div class="tp-pmc-sub" style="color:#F9A8D4;">Fatiga</div>
    </div>
    <div class="tp-pmc-pill" style="border-top:2.5px solid #FACC15;">
        <div class="tp-pmc-lbl" style="color:#FEF08A;">Form · TSB ↗</div>
        <div class="tp-pmc-val" style="color:#FACC15;">{tsb_txt}</div>
        <div class="tp-pmc-sub" style="color:#FDE047;">{_e(tsb_lbl)}</div>
    </div>
</div>
"""
    return identity_html, pmc_html


def build_tp_athlete_home_grid_html(
    *,
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_snapshot: Optional[Dict[str, Any]] = None,
    intervals_alerts: Optional[List[Dict[str, Any]]] = None,
    lac_lt2_html: str = "--",
    lac_sub_txt: str = "Sin prueba",
    lac_date_txt: str = "Pendiente",
    **_unused_kwargs: Any,
) -> str:
    """
    Resumen superior limpio (SIN Sangre y SIN Sueño ASSQ):
      - Tarjeta 1 (una sola fila): Recuperación Hoy -> HRV (ms) · FC Reposo (lpm) · Sueño (horas)
      - Tarjeta 2: Umbral FTP (prioriza FTP por defecto configurado en Intervals.icu `ride_ftp`)
    """
    lat = intervals_latest or {}
    snap = intervals_snapshot or {}
    alerts = intervals_alerts or []

    # 1. Recuperación de hoy en una sola fila (HRV · FC Reposo · Sueño)
    hrv = lat.get("hrv")
    rhr = lat.get("rhr")
    slp_str = lat.get("sleep_str")
    slp_sc = lat.get("sleep_score")

    hrv_txt = f"{float(hrv):.0f} <span class='tp-kpi-unit'>ms</span>" if hrv is not None else "--"
    rhr_txt = f"{int(round(float(rhr)))} <span class='tp-kpi-unit'>lpm</span>" if rhr is not None else "--"
    if slp_str and slp_str != "—":
        slp_txt = f"{_e(slp_str)}" + (f" <span class='tp-kpi-unit'>({int(slp_sc)})</span>" if slp_sc is not None else "")
    else:
        slp_txt = "--"

    rec_date = lat.get("hrv_date") or lat.get("sleep_date") or lat.get("rhr_date") or "Hoy"
    rec_accent = "linear-gradient(90deg, #FF4B4B, #F97316)" if alerts else "linear-gradient(90deg, #22C55E, #00EEFF)"
    rec_tag = f"🚨 {len(alerts)} alerta(s)" if alerts else f"📅 {rec_date}"

    # 2. Umbral FTP (USA EL FTP POR DEFECTO DE INTERVALS.ICU `ride_ftp`, NO mFTP)
    ftp_default = snap.get("ride_ftp")
    wt = snap.get("ride_weight_kg")
    if ftp_default and float(ftp_default) > 20:
        pwr_title = "⚡ UMBRAL FTP"
        pwr_src = "INTERVALS.ICU"
        pwr_main = f'{float(ftp_default):.0f} <span class="tp-kpi-unit">W</span>'
        pwr_sub = f"{float(ftp_default)/float(wt):.2f} W/kg · FTP Default" if (wt and float(wt) > 25) else "FTP Default"
        pwr_date = snap.get("synced_at") or ""
    elif (snap.get("ride_eftp") or snap.get("ride_mftp")):
        fallback_ftp = snap.get("ride_eftp") or snap.get("ride_mftp")
        pwr_title = "⚡ UMBRAL FTP"
        pwr_src = "INTERVALS.ICU"
        pwr_main = f'{float(fallback_ftp):.0f} <span class="tp-kpi-unit">W</span>'
        pwr_sub = f"{float(fallback_ftp)/float(wt):.2f} W/kg" if (wt and float(wt) > 25) else "Ciclismo"
        pwr_date = snap.get("synced_at") or ""
    else:
        pwr_title = "⚡ UMBRAL FTP / LT2"
        pwr_src = "LACTATO"
        pwr_main = lac_lt2_html
        pwr_sub = lac_sub_txt
        pwr_date = lac_date_txt

    pwr_action = "phys" if pwr_src == "INTERVALS.ICU" else "lactato"
    pwr_go_lbl = "Perfil potencia ↗" if pwr_action == "phys" else "Ver lactato ↗"

    rec_card_html = f"""
<div class="tp-card" style="min-height:96px;">
    <div class="tp-card-accent" style="background:{rec_accent};"></div>
    <div class="tp-card-hdr">
        <span>⌚ RECUPERACIÓN DE HOY</span>
        <span class="tp-card-go">{_e(rec_tag)} · Ver ↗</span>
    </div>
    <div class="tp-rec-items">
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">HRV</div>
            <div class="tp-rec-cell-val" style="color:#4ADE80;">{hrv_txt}</div>
        </div>
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">FC Reposo</div>
            <div class="tp-rec-cell-val" style="color:#FB7185;">{rhr_txt}</div>
        </div>
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">Sueño</div>
            <div class="tp-rec-cell-val" style="color:#38BDF8;">{slp_txt}</div>
        </div>
    </div>
</div>
"""

    ftp_card_html = f"""
<div class="tp-card" style="min-height:96px;">
    <div class="tp-card-accent" style="background:linear-gradient(90deg, #FACC15, #00EEFF);"></div>
    <div class="tp-card-hdr"><span>{_e(pwr_title)}</span><span class="tp-card-go">{_e(pwr_go_lbl)}</span></div>
    <div class="tp-kpi-val" style="color:#FDE047;margin:8px 0 4px 0;">{pwr_main}</div>
    <div class="tp-card-foot">
        <span class="tp-pill-tag" style="background:rgba(250,204,21,0.14);color:#FDE047;">{_e(pwr_sub)}</span>
        <span class="tp-date-meta">{_e(pwr_date)}</span>
    </div>
</div>
"""
    return f'<div class="tp-rec-ftp-row">{rec_card_html}{ftp_card_html}</div>'


def build_tp_athlete_home_cards(
    *,
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_snapshot: Optional[Dict[str, Any]] = None,
    intervals_alerts: Optional[List[Dict[str, Any]]] = None,
    lac_lt2_html: str = "--",
    lac_sub_txt: str = "Sin prueba",
    lac_date_txt: str = "Pendiente",
) -> tuple[str, str, str]:
    """Devuelve `(rec_card_html, ftp_card_html, ftp_action)` para tarjetas 100% nativas clicables."""
    lat = intervals_latest or {}
    snap = intervals_snapshot or {}
    alerts = intervals_alerts or []

    hrv = lat.get("hrv")
    rhr = lat.get("rhr")
    slp_str = lat.get("sleep_str")
    slp_sc = lat.get("sleep_score")

    hrv_txt = f"{float(hrv):.0f} <span class='tp-kpi-unit'>ms</span>" if hrv is not None else "--"
    rhr_txt = f"{int(round(float(rhr)))} <span class='tp-kpi-unit'>lpm</span>" if rhr is not None else "--"
    if slp_str and slp_str != "—":
        slp_txt = f"{_e(slp_str)}" + (f" <span class='tp-kpi-unit'>({int(slp_sc)})</span>" if slp_sc is not None else "")
    else:
        slp_txt = "--"

    rec_date = lat.get("hrv_date") or lat.get("sleep_date") or lat.get("rhr_date") or "Hoy"
    rec_accent = "linear-gradient(90deg, #FF4B4B, #F97316)" if alerts else "linear-gradient(90deg, #22C55E, #00EEFF)"
    rec_tag = f"🚨 {len(alerts)} alerta(s)" if alerts else f"📅 {rec_date}"

    ftp_default = snap.get("ride_ftp")
    wt = snap.get("ride_weight_kg")
    if ftp_default and float(ftp_default) > 20:
        pwr_title = "⚡ UMBRAL FTP"
        pwr_src = "INTERVALS.ICU"
        pwr_main = f'{float(ftp_default):.0f} <span class="tp-kpi-unit">W</span>'
        pwr_sub = f"{float(ftp_default)/float(wt):.2f} W/kg · FTP Default" if (wt and float(wt) > 25) else "FTP Default"
        pwr_date = snap.get("synced_at") or ""
    elif (snap.get("ride_eftp") or snap.get("ride_mftp")):
        fallback_ftp = snap.get("ride_eftp") or snap.get("ride_mftp")
        pwr_title = "⚡ UMBRAL FTP"
        pwr_src = "INTERVALS.ICU"
        pwr_main = f'{float(fallback_ftp):.0f} <span class="tp-kpi-unit">W</span>'
        pwr_sub = f"{float(fallback_ftp)/float(wt):.2f} W/kg" if (wt and float(wt) > 25) else "Ciclismo"
        pwr_date = snap.get("synced_at") or ""
    else:
        pwr_title = "⚡ UMBRAL FTP / LT2"
        pwr_src = "LACTATO"
        pwr_main = lac_lt2_html
        pwr_sub = lac_sub_txt
        pwr_date = lac_date_txt

    pwr_action = "phys" if pwr_src == "INTERVALS.ICU" else "lactato"
    pwr_go_lbl = "Perfil potencia ↗" if pwr_action == "phys" else "Ver lactato ↗"

    rec_card_html = f"""
<div class="tp-card" style="min-height:96px;">
    <div class="tp-card-accent" style="background:{rec_accent};"></div>
    <div class="tp-card-hdr">
        <span>⌚ RECUPERACIÓN DE HOY</span>
        <span class="tp-card-go">{_e(rec_tag)} · Ver ↗</span>
    </div>
    <div class="tp-rec-items">
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">HRV</div>
            <div class="tp-rec-cell-val" style="color:#4ADE80;">{hrv_txt}</div>
        </div>
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">FC Reposo</div>
            <div class="tp-rec-cell-val" style="color:#FB7185;">{rhr_txt}</div>
        </div>
        <div class="tp-rec-cell">
            <div class="tp-rec-cell-lbl">Sueño</div>
            <div class="tp-rec-cell-val" style="color:#38BDF8;">{slp_txt}</div>
        </div>
    </div>
</div>
"""

    ftp_card_html = f"""
<div class="tp-card" style="min-height:96px;">
    <div class="tp-card-accent" style="background:linear-gradient(90deg, #FACC15, #00EEFF);"></div>
    <div class="tp-card-hdr"><span>{_e(pwr_title)}</span><span class="tp-card-go">{_e(pwr_go_lbl)}</span></div>
    <div class="tp-kpi-val" style="color:#FDE047;margin:8px 0 4px 0;">{pwr_main}</div>
    <div class="tp-card-foot">
        <span class="tp-pill-tag" style="background:rgba(250,204,21,0.14);color:#FDE047;">{_e(pwr_sub)}</span>
        <span class="tp-date-meta">{_e(pwr_date)}</span>
    </div>
</div>
"""
    return rec_card_html, ftp_card_html, pwr_action


def build_tp_athlete_alerts_banner_html(alerts: Optional[List[Dict[str, Any]]]) -> str:
    """Banner compacto estilo TrainingPeaks si hay alertas activas de recuperación o sobrecarga."""
    if not alerts:
        return ""
    chips = []
    for a in alerts[:3]:
        sev = a.get("severity", "warning")
        col = "#FF6B6B" if sev == "critical" else "#FACC15"
        bg = "rgba(255, 75, 75, 0.16)" if sev == "critical" else "rgba(250, 204, 21, 0.14)"
        chips.append(
            f'<span style="background:{bg};color:{col};border:1px solid {col}55;'
            f'font-size:0.74rem;font-weight:800;padding:3px 9px;border-radius:999px;">'
            f'{"🚨" if sev == "critical" else "⚠️"} {_e(a.get("title", ""))}</span>'
        )
    return (
        '<div class="tp-alert-strip">'
        '<span style="color:#FF6B6B;font-weight:900;font-size:0.78rem;letter-spacing:0.4px;text-transform:uppercase;">'
        'ALERTA DE RECUPERACIÓN (GARMIN):</span>'
        + "".join(chips)
        + '<span class="tp-card-go" style="margin-left:auto;">Ver detalle ↗</span>'
        + "</div>"
    )


def build_tp_avatar_zoom_html(
    athlete_name: str,
    avatar_b64: Optional[str] = None,
) -> str:
    """Vista ampliada de la foto de perfil estilo WhatsApp / Instagram al tocar el avatar."""
    if avatar_b64 and str(avatar_b64).strip():
        inner = (
            f'<img src="data:image/jpeg;base64,{str(avatar_b64).strip()}" alt="{_e(athlete_name)}" '
            'style="width:100%;height:100%;object-fit:cover;display:block;">'
        )
    else:
        initials = _athlete_initials(athlete_name)
        inner = (
            f'<span style="font-family:Outfit,sans-serif;font-size:3.2rem;font-weight:900;'
            f'color:#00EEFF;letter-spacing:1.5px;">{_e(initials)}</span>'
        )
    return f"""
<div class="tp-avatar-zoom-stage">
    <div class="tp-avatar-zoom-ring">
        <div class="tp-avatar-zoom-inner">
            {inner}
        </div>
    </div>
    <div class="tp-avatar-zoom-name">{_e(athlete_name)}</div>
    <div class="tp-avatar-zoom-sub">Foto de perfil · AlphaX Pro</div>
</div>
"""


def build_tp_crm_topbar_html(
    page_title: str,
    subtitle: str = "",
    badge_text: str = "ALPHAX COACH EDITION",
) -> str:
    """Barra superior limpia estilo TrainingPeaks Coach Edition para cada vista de main.py."""
    sub_html = f'<div class="tp-crm-sub">{_e(subtitle)}</div>' if subtitle else ""
    return f"""
<div class="tp-crm-topbar">
    <div>
        <div class="tp-crm-title">{_e(page_title)}</div>
        {sub_html}
    </div>
    <span class="tp-crm-badge">⚡ {_e(badge_text)}</span>
</div>
"""
