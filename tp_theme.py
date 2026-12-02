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

THEME_VERSION = "2026-12-01-v3"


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
    gap: 12px;
    min-width: 0;
    flex: 1 1 220px;
}}
.tp-avatar-wrap {{
    position: relative;
    flex-shrink: 0;
}}
.tp-avatar {{
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: linear-gradient(135deg, rgba(0,238,255,0.18), rgba(14,165,233,0.22));
    border: 2px solid var(--ax-cyan);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 0 14px rgba(0,238,255,0.28);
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
    line-height: 1.25;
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
    margin-top: 3px;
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
    .stMainBlockContainer, section.main .block-container {{
        padding-top: 2.6rem !important;
        padding-left: 0.68rem !important;
        padding-right: 0.68rem !important;
        padding-bottom: calc(2.2rem + env(safe-area-inset-bottom, 0px)) !important;
    }}
    .tp-topbar {{
        padding: 10px 11px;
        gap: 9px;
    }}
    .tp-avatar {{
        width: 38px;
        height: 38px;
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

def build_tp_athlete_topbar_html(
    athlete_name: str,
    symbol_b64: str,
    badge_html: str,
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_linked: bool = False,
    goal_race_name: Optional[str] = None,
    goal_race_date: Optional[date] = None,
) -> str:
    """
    Cabecera estilo TrainingPeaks (Web + Móvil):
      - Izquierda: Avatar AlphaX + Nombre + Tag Pro + Countdown a próxima carrera (si existe)
      - Centro: Pills PMC en vivo (Fitness/CTL · Fatigue/ATL · Form/TSB) idénticos en lectura a TP
      - Derecha: Estado de membresía AlphaX
    """
    lat = intervals_latest or {}
    ctl = lat.get("ctl")
    atl = lat.get("atl")
    tsb = lat.get("tsb")

    ctl_txt = f"{float(ctl):.0f}" if ctl is not None else "--"
    atl_txt = f"{float(atl):.0f}" if atl is not None else "--"
    tsb_txt = f"{float(tsb):+.0f}" if tsb is not None else "--"
    tsb_col, _, tsb_lbl = _tsb_semantic(tsb)

    # Countdown de próxima carrera (muy querido en TrainingPeaks Home)
    race_chip = ""
    if goal_race_date:
        try:
            d_obj = goal_race_date if isinstance(goal_race_date, date) else date.fromisoformat(str(goal_race_date)[:10])
            days_left = (d_obj - date.today()).days
            r_label = (goal_race_name or "Meta").strip()
            if len(r_label) > 22:
                r_label = r_label[:21] + "…"
            if days_left > 0:
                race_chip = f'<span class="tp-chip-race">🏁 {days_left}d · {_e(r_label)}</span>'
            elif days_left == 0:
                race_chip = f'<span class="tp-chip-race">🏁 HOY · {_e(r_label)}</span>'
        except Exception:
            race_chip = ""

    sync_label = "Garmin Activo" if (intervals_linked and (ctl is not None or lat.get("hrv") is not None)) else "Portal Atleta"

    return f"""
<div class="tp-topbar">
    <div class="tp-topbar-left">
        <div class="tp-avatar-wrap">
            <div class="tp-avatar">
                <img src="data:image/png;base64,{symbol_b64}" alt="AlphaX" style="width:24px;height:24px;object-fit:contain;">
            </div>
            <span class="tp-avatar-dot"></span>
        </div>
        <div class="tp-topbar-meta">
            <div class="tp-topbar-name">{_e(athlete_name)}</div>
            <div class="tp-topbar-sub">
                <span class="tp-chip-brand">⚡ ALPHAX PRO</span>
                <span style="color:#94A3B8;font-size:0.70rem;font-weight:600;">{_e(sync_label)}</span>
                {race_chip}
            </div>
        </div>
    </div>

    <div class="tp-pmc-strip" aria-label="Performance Management Chart">
        <div class="tp-pmc-pill" style="border-top:2px solid #00EEFF;">
            <div class="tp-pmc-lbl">Fitness · CTL</div>
            <div class="tp-pmc-val" style="color:#00EEFF;">{ctl_txt}</div>
            <div class="tp-pmc-sub" style="color:#7DD3FC;">Aptitud</div>
        </div>
        <div class="tp-pmc-pill" style="border-top:2px solid #F472B6;">
            <div class="tp-pmc-lbl">Fatigue · ATL</div>
            <div class="tp-pmc-val" style="color:#F472B6;">{atl_txt}</div>
            <div class="tp-pmc-sub" style="color:#F9A8D4;">Fatiga</div>
        </div>
        <div class="tp-pmc-pill" style="border-top:2px solid {tsb_col};">
            <div class="tp-pmc-lbl">Form · TSB</div>
            <div class="tp-pmc-val" style="color:{tsb_col};">{tsb_txt}</div>
            <div class="tp-pmc-sub" style="color:{tsb_col};">{_e(tsb_lbl)}</div>
        </div>
    </div>

    <div style="flex-shrink:0;text-align:right;">
        {badge_html}
    </div>
</div>
"""


def build_tp_athlete_home_grid_html(
    *,
    intervals_latest: Optional[Dict[str, Any]] = None,
    intervals_snapshot: Optional[Dict[str, Any]] = None,
    intervals_alerts: Optional[List[Dict[str, Any]]] = None,
    sleep_score_html: str = "--",
    sleep_cat_txt: str = "Pendiente",
    sleep_color: str = "#94A3B8",
    sleep_bg: str = "rgba(148,163,184,0.12)",
    sleep_date_txt: str = "Sin registros",
    hb_val_html: str = "--",
    blood_sub_txt: str = "Sin exámenes",
    blood_date_txt: str = "Pendiente",
    blood_has_alert: bool = False,
    lac_lt2_html: str = "--",
    lac_sub_txt: str = "Sin prueba",
    lac_date_txt: str = "Pendiente",
) -> str:
    """
    4 tarjetas estilo TrainingPeaks Home (4 columnas Web / 2x2 Móvil):
      1. Recuperación Garmin (HRV · RHR · Sueño nocturno)
      2. Potencia / Umbral (mFTP Garmin o LT2 Lactato)
      3. Analítica Sanguínea (Hemoglobina / Ferritina)
      4. Sueño Clínico (ASSQ)
    """
    lat = intervals_latest or {}
    snap = intervals_snapshot or {}
    alerts = intervals_alerts or []

    # Card 1: Recuperación Garmin (HRV + RHR + Sueño)
    hrv = lat.get("hrv")
    rhr = lat.get("rhr")
    slp_str = lat.get("sleep_str")
    if hrv is not None or rhr is not None or (slp_str and slp_str != "—"):
        if hrv is not None:
            rec_main = f'{float(hrv):.0f} <span class="tp-kpi-unit">ms HRV</span>'
        elif rhr is not None:
            rec_main = f'{int(round(float(rhr)))} <span class="tp-kpi-unit">lpm RHR</span>'
        else:
            rec_main = f'{_e(slp_str)}'
        sub_parts = []
        if rhr is not None and hrv is not None:
            sub_parts.append(f"RHR {int(round(float(rhr)))}")
        if slp_str and slp_str != "—" and hrv is not None:
            sub_parts.append(f"💤 {slp_str}")
        rec_sub = " · ".join(sub_parts) if sub_parts else "Garmin Sync"
        rec_date = lat.get("hrv_date") or lat.get("sleep_date") or lat.get("load_date") or "Hoy"
        if alerts:
            rec_accent = "linear-gradient(90deg, #FF4B4B, #F97316)"
            rec_badge_col, rec_badge_bg = "#FF6B6B", "rgba(255, 75, 75, 0.16)"
            rec_sub = f"🚨 {len(alerts)} alerta(s) · {rec_sub}"
        else:
            rec_accent = "linear-gradient(90deg, #22C55E, #00EEFF)"
            rec_badge_col, rec_badge_bg = "#4ADE80", "rgba(34, 197, 94, 0.14)"
    else:
        rec_main = "--"
        rec_sub = "Conecta Garmin / Intervals"
        rec_date = "Sin sync"
        rec_accent = "linear-gradient(90deg, #38BDF8, #00EEFF)"
        rec_badge_col, rec_badge_bg = "#94A3B8", "rgba(148, 163, 184, 0.12)"

    # Card 2: Potencia / Umbral (prioriza mFTP/eFTP si existe; complementa con LT2 lactato)
    mftp = snap.get("ride_mftp") or snap.get("ride_eftp") or snap.get("ride_ftp")
    wt = snap.get("ride_weight_kg")
    if mftp and float(mftp) > 20:
        pwr_title = "⚡ mFTP / UMBRAL"
        pwr_main = f'{float(mftp):.0f} <span class="tp-kpi-unit">W</span>'
        wkg_txt = f"{float(mftp)/float(wt):.2f} W/kg" if (wt and float(wt) > 25) else "Ciclismo"
        if lac_lt2_html != "--":
            pwr_sub = f"{wkg_txt} · LT2 OK"
        else:
            pwr_sub = wkg_txt
        pwr_date = snap.get("synced_at") or lac_date_txt
    else:
        pwr_title = "⚡ UMBRAL LT2"
        pwr_main = lac_lt2_html
        pwr_sub = lac_sub_txt
        pwr_date = lac_date_txt

    # Card 3: Sangre
    bw_accent = "linear-gradient(90deg, #FF4B4B, #F97316)" if blood_has_alert else "linear-gradient(90deg, #F43F5E, #FB923C)"
    bw_pill_col = "#FF6B6B" if blood_has_alert else "#FDA4AF"
    bw_pill_bg = "rgba(255, 75, 75, 0.18)" if blood_has_alert else "rgba(244, 63, 94, 0.14)"

    return f"""
<div class="tp-home-grid">
    <div class="tp-card">
        <div class="tp-card-accent" style="background:{rec_accent};"></div>
        <div class="tp-card-hdr"><span>⌚ RECUPERACIÓN</span><span>GARMIN</span></div>
        <div class="tp-kpi-val">{rec_main}</div>
        <div class="tp-card-foot">
            <span class="tp-pill-tag" style="background:{rec_badge_bg};color:{rec_badge_col};">{_e(rec_sub)}</span>
            <span class="tp-date-meta">{_e(rec_date)}</span>
        </div>
    </div>

    <div class="tp-card">
        <div class="tp-card-accent" style="background:linear-gradient(90deg, #FACC15, #00EEFF);"></div>
        <div class="tp-card-hdr"><span>{_e(pwr_title)}</span><span>ZONES</span></div>
        <div class="tp-kpi-val" style="color:#FDE047;">{pwr_main}</div>
        <div class="tp-card-foot">
            <span class="tp-pill-tag" style="background:rgba(250,204,21,0.14);color:#FDE047;">{_e(pwr_sub)}</span>
            <span class="tp-date-meta">{_e(pwr_date)}</span>
        </div>
    </div>

    <div class="tp-card">
        <div class="tp-card-accent" style="background:{bw_accent};"></div>
        <div class="tp-card-hdr"><span>🩸 SANGRE</span><span>LAB</span></div>
        <div class="tp-kpi-val">{hb_val_html}</div>
        <div class="tp-card-foot">
            <span class="tp-pill-tag" style="background:{bw_pill_bg};color:{bw_pill_col};">{_e(blood_sub_txt)}</span>
            <span class="tp-date-meta">{_e(blood_date_txt)}</span>
        </div>
    </div>

    <div class="tp-card">
        <div class="tp-card-accent" style="background:linear-gradient(90deg, #00EEFF, #3B82F6);"></div>
        <div class="tp-card-hdr"><span>💤 SUEÑO ASSQ</span><span>TEST</span></div>
        <div class="tp-kpi-val" style="color:{sleep_color};">{sleep_score_html}</div>
        <div class="tp-card-foot">
            <span class="tp-pill-tag" style="background:{sleep_bg};color:{sleep_color};">{_e(sleep_cat_txt)}</span>
            <span class="tp-date-meta">{_e(sleep_date_txt)}</span>
        </div>
    </div>
</div>
"""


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
        + "</div>"
    )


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
