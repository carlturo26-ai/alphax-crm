
from datetime import datetime, timedelta
import os
import streamlit as st

# --- ENRUTAMIENTO PRIORITARIO (APP ATLETAS) ---
# Debe evaluarse ANTES de st.set_page_config para que app_atletas configure
# su propio título ("AlphaX Atletas"), ícono ("⚡") y layout centrado en móvil.
if st.query_params.get("app") == "atletas":
    import sys
    for _m in ("tp_theme", "security_utils", "intervals_service", "intervals_ui", "wolfy_bot", "birthday_service", "password_reset_service", "interactive_course_charts", "race_strategy_engine", "running_strategy_engine", "running_strategy_ui", "race_strategy_ui", "app_atletas"):
        if _m in sys.modules:
            del sys.modules[_m]
    import app_atletas
    st.stop()

# Configuración de página principal del CRM Administrador (Build v2.27 - Hardened)
st.set_page_config(
    page_title="AlphaX CRM",
    page_icon="🏆",
    layout="wide",
    initial_sidebar_state="expanded"
)

from streamlit_cookies_controller import CookieController
from security_utils import (
    ADMIN_COOKIE_NAME,
    ATHLETE_COOKIE_NAME,
    check_rate_limit,
    clear_rate_limit,
    create_athlete_invite_token,
    create_signed_token,
    export_full_crm_backup_json,
    hash_password_secure,
    is_admin_password_in_secrets,
    record_failed_attempt,
    set_admin_password,
    verify_admin_password,
    verify_signed_token,
)

# Initialize cookie controller
cookie_controller = CookieController()

def _get_admin_client_ip() -> str:
    try:
        headers = st.context.headers
        for h_name in ("x-forwarded-for", "x-real-ip"):
            val = headers.get(h_name)
            if val:
                return val.split(",")[0].strip()
    except Exception:
        pass
    return "local"

# --- REDIRECCIÓN AUTOMÁTICA SI EL DISPOSITIVO ES DE UN ATLETA (COOKIE FIRMADA) ---
try:
    admin_tok = cookie_controller.get(ADMIN_COOKIE_NAME)
    ath_tok = cookie_controller.get(ATHLETE_COOKIE_NAME)
    admin_ok_cookie = verify_signed_token(admin_tok, expected_role="admin") is not None
    ath_payload = verify_signed_token(ath_tok, expected_role="athlete")
    if ath_payload and not admin_ok_cookie and not st.session_state.get("password_correct"):
        st.query_params["app"] = "atletas"
        import sys
        for _m in ("tp_theme", "security_utils", "intervals_service", "intervals_ui", "wolfy_bot", "birthday_service", "password_reset_service", "interactive_course_charts", "race_strategy_engine", "running_strategy_engine", "running_strategy_ui", "race_strategy_ui", "app_atletas"):
            if _m in sys.modules:
                del sys.modules[_m]
        import app_atletas
        st.stop()
except Exception:
    pass

# --- SEGURIDAD: CONTRASEÑA DEL CRM (COOKIE FIRMADA HMAC 30 DÍAS + RATE LIMIT) ---
def check_password():
    """Retorna True si el administrador inició sesión o posee una cookie HMAC válida en este dispositivo."""
    if st.session_state.get("password_correct"):
        return True

    # Verificar cookie firmada criptográficamente (mantiene sesión 30 días en el mismo equipo/celular)
    try:
        admin_tok = cookie_controller.get(ADMIN_COOKIE_NAME)
        if verify_signed_token(admin_tok, expected_role="admin") is not None:
            st.session_state["password_correct"] = True
            return True
    except Exception:
        pass

    client_id = _get_admin_client_ip()

    def password_entered():
        if "password" not in st.session_state:
            return
        allowed, wait_s = check_rate_limit("admin_login", client_id)
        if not allowed:
            st.session_state["password_correct"] = False
            st.session_state["admin_rate_limit_wait"] = wait_s
            del st.session_state["password"]
            return

        entered = st.session_state["password"]
        if verify_admin_password(entered):
            clear_rate_limit("admin_login", client_id)
            st.session_state.pop("admin_rate_limit_wait", None)
            st.session_state.pop("admin_attempts_left", None)
            st.session_state["password_correct"] = True
            try:
                signed_tok = create_signed_token(role="admin", subject="alphax_admin", ttl_seconds=30 * 86400)
                cookie_controller.set(ADMIN_COOKIE_NAME, signed_tok, max_age=30 * 86400)
                # Limpiar cookie legacy sin firma si existiera
                cookie_controller.set("crm_admin_auth", "", max_age=0)
            except Exception:
                pass
            del st.session_state["password"]
        else:
            left, lock_s = record_failed_attempt("admin_login", client_id, max_attempts=5, window_sec=600, lock_sec=300)
            st.session_state["password_correct"] = False
            st.session_state["admin_attempts_left"] = left
            if lock_s > 0:
                st.session_state["admin_rate_limit_wait"] = lock_s
            del st.session_state["password"]

    def render_athlete_portal_shortcut():
        st.markdown("---")
        st.markdown("""
        <div style="background: rgba(0, 238, 255, 0.05); border: 1.5px solid #00EEFF; border-radius: 12px; padding: 16px; margin-top: 15px; text-align: center;">
            <h4 style="color: #00EEFF; margin-top: 0; margin-bottom: 8px;">🏃‍♂️ ¿Eres deportista de AlphaX?</h4>
            <p style="color: #CCCCCC; font-size: 0.9rem; margin-bottom: 12px;">
                Esta pantalla es solo para la administración y entrenadores del club.<br>
                Si deseas ver tus análisis de sueño, hemogramas y pruebas de lactato, ingresa aquí:
            </p>
        </div>
        """, unsafe_allow_html=True)
        if st.button("⚡ Ir a mi Portal de Atleta", use_container_width=True, key="btn_goto_athlete_portal"):
            st.query_params["app"] = "atletas"
            st.rerun()

    allowed_now, wait_now = check_rate_limit("admin_login", client_id)
    if "password_correct" not in st.session_state:
        st.markdown("<h2 style='text-align: center; color: #00EEFF;'>🔒 Acceso Privado CRM</h2>", unsafe_allow_html=True)
        if not allowed_now:
            st.error(f"🛡️ Demasiados intentos fallidos. Por seguridad espera **{wait_now} segundos** antes de volver a intentar.")
        else:
            st.text_input(
                "Por favor, ingresa la contraseña de administrador:", type="password", on_change=password_entered, key="password"
            )
            st.caption("🔐 Tu sesión quedará recordada de forma cifrada durante 30 días en este dispositivo.")
        render_athlete_portal_shortcut()
        return False
    elif not st.session_state["password_correct"]:
        st.markdown("<h2 style='text-align: center; color: #00EEFF;'>🔒 Acceso Privado CRM</h2>", unsafe_allow_html=True)
        wait_msg = wait_now or st.session_state.get("admin_rate_limit_wait", 0)
        if not allowed_now and wait_msg > 0:
            st.error(f"🛡️ Acceso bloqueado temporalmente por seguridad. Espera **{wait_msg} segundos** e intenta de nuevo.")
        else:
            st.text_input(
                "Por favor, ingresa la contraseña de administrador:", type="password", on_change=password_entered, key="password"
            )
            left_n = st.session_state.get("admin_attempts_left")
            extra_l = f" (te quedan {left_n} intentos antes de pausa de seguridad)" if left_n is not None and left_n > 0 else ""
            st.error(f"Contraseña incorrecta 🛑{extra_l}")
        render_athlete_portal_shortcut()
        return False
    else:
        return True

if not check_password():
    st.stop()

import pandas as pd
import requests
import json

try:
    from database import init_db, SessionLocal, Member, Transaction, Expense, SleepRecord, LactateTest, LactateTestStep, BloodworkRecord, engine
    from logic import import_excel_data, get_summary_kpis, update_member_phones
except Exception as e:
    st.error(f"💀 Error CRÍTICO de Importación: {e}")
    st.stop()
import plotly.express as px

def force_schema_update(db_engine):
    """
    Executes schema migrations in AUTOCOMMIT mode.
    This prevents Postgres from aborting the entire transaction block 
    if one of the columns already exists.
    """
    from sqlalchemy import text
    queries = [
        "ALTER TABLE expenses ADD COLUMN paid_by VARCHAR;",
        "ALTER TABLE members ADD COLUMN phone VARCHAR;",
        "ALTER TABLE transactions ADD COLUMN received_by VARCHAR;",
        "ALTER TABLE members ADD COLUMN start_month VARCHAR DEFAULT 'ENERO';",
        "ALTER TABLE sleep_records ADD COLUMN raw_medications VARCHAR;"
    ]
    with db_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for q in queries:
            try:
                conn.execute(text(q))
            except Exception:
                pass 
                
    with db_engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE members ALTER COLUMN active DROP DEFAULT;"))
            conn.execute(text("ALTER TABLE members ALTER COLUMN active TYPE BOOLEAN USING (active::integer <> 0);"))
            conn.execute(text("ALTER TABLE members ALTER COLUMN active SET DEFAULT true;"))
            conn.commit()
        except:
            conn.rollback()
            pass


# Estilos TrainingPeaks Coach Edition × AlphaX (Web + Móvil)
import importlib as _imp_tp_crm
import tp_theme as _tp_crm_mod
if getattr(_tp_crm_mod, "THEME_VERSION", "") != "2026-12-02-v7":
    _tp_crm_mod = _imp_tp_crm.reload(_tp_crm_mod)
css_styles = _tp_crm_mod.get_admin_tp_css()
try:
    st.html(css_styles)
except AttributeError:
    st.markdown(css_styles, unsafe_allow_html=True)

# Inicializar DB (con cache para máxima velocidad en recargas y navegación)
@st.cache_resource(show_spinner=False)
def ensure_db_ready():
    init_db()
    return True

ensure_db_ready()

@st.cache_data(ttl=60, show_spinner=False)
def get_cached_active_member_names():
    for attempt in range(2):
        s = SessionLocal()
        try:
            return [m[0] for m in s.query(Member.name).filter(Member.active == True).order_by(Member.name).all()]
        except Exception:
            try:
                engine.dispose()
            except Exception:
                pass
        finally:
            s.close()
    return []

import urllib.parse

def get_base_alphax_url():
    """Retorna la URL base de la aplicación según el contexto (Streamlit Cloud o local)."""
    try:
        host = st.context.headers.get("host")
        proto = st.context.headers.get("x-forwarded-proto", "https")
        if not host or "localhost" in host or "127.0.0.1" in host:
            return "https://alphax-crm-hqowhgixskwx9mmsrzf32r.streamlit.app"
        return f"{proto}://{host}"
    except Exception:
        return "https://alphax-crm-hqowhgixskwx9mmsrzf32r.streamlit.app"

def render_athlete_links_box(athletes_names=None, title="📲 Enlaces App de Atletas", expanded=False, key_prefix="general"):
    """
    Renderiza el generador de enlaces para la App de Atletas de AlphaX:
    1. Enlace General (para todo el equipo / redes / WhatsApp)
    2. Enlace Personalizado (acceso directo por atleta sin clave)
    3. Código QR para escaneo rápido
    """
    base_url = get_base_alphax_url()
    general_link = f"{base_url}/?app=atletas"
    
    with st.expander(title, expanded=expanded):
        tab_gen, tab_ind, tab_qr = st.tabs(["🌐 Enlace General", "👤 Enlace Personalizado", "📱 Código QR"])
        
        with tab_gen:
            st.markdown("**Enlace General para Atletas:**")
            st.caption("Comparte este enlace a todo el grupo de WhatsApp o deportistas. Desde aquí podrán registrarse o iniciar sesión con su cuenta:")
            st.code(general_link, language="text")
            
            wa_gen_msg = f"🐺 ¡Hola equipo AlphaX! Ingresen a nuestra App de Atletas (analítica, lactato, Wolfy AI y sueño) aquí: {general_link}"
            wa_gen_url = f"https://wa.me/?text={urllib.parse.quote(wa_gen_msg)}"
            
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown(
                    f"""
                    <a href="{wa_gen_url}" target="_blank" style="text-decoration: none;">
                        <button style="width:100%; background-color:#25D366; color:white; border:none; padding:8px 10px; border-radius:8px; font-weight:bold; cursor:pointer; font-size:0.8rem; display:flex; align-items:center; justify-content:center; gap:6px;">
                            📲 Compartir WhatsApp
                        </button>
                    </a>
                    """,
                    unsafe_allow_html=True
                )
            with col_b:
                st.markdown(
                    f"""
                    <a href="{general_link}" target="_blank" style="text-decoration: none;">
                        <button style="width:100%; background-color:#00EEFF; color:#050505; border:none; padding:8px 10px; border-radius:8px; font-weight:bold; cursor:pointer; font-size:0.8rem; display:flex; align-items:center; justify-content:center; gap:6px;">
                            ⚡ Abrir App
                        </button>
                    </a>
                    """,
                    unsafe_allow_html=True
                )
                
        with tab_ind:
            st.markdown("**Enlace Seguro Firmado por Atleta (Válido 7 días):**")
            st.caption("Genera un link cifrado único para ese deportista. Al abrirlo, queda conectado 30 días en su celular sin poder acceder a otros perfiles:")
            
            if not athletes_names:
                athletes_names = get_cached_active_member_names()
                    
            sel_ath = st.selectbox("Seleccionar Deportista:", ["-- Seleccionar --"] + (athletes_names or []), key=f"{key_prefix}_sel_ath")
            if sel_ath != "-- Seleccionar --":
                _inv_mid = 0
                try:
                    with SessionLocal() as _s_inv:
                        _m_inv = _s_inv.query(Member.id).filter(Member.name == sel_ath).first()
                        if _m_inv:
                            _inv_mid = int(_m_inv[0])
                except Exception:
                    _inv_mid = 0
                signed_inv = create_athlete_invite_token(sel_ath, _inv_mid, ttl_days=7)
                indiv_link = f"{base_url}/?app=atletas&token={urllib.parse.quote(signed_inv)}"
                st.code(indiv_link, language="text")
                
                wa_ind_msg = f"¡Hola {sel_ath}! Ingresa a tu App AlphaX para revisar tus análisis, Wolfy AI y reporte de descanso aquí 🐺: {indiv_link}"
                wa_ind_url = f"https://wa.me/?text={urllib.parse.quote(wa_ind_msg)}"
                
                st.markdown(
                    f"""
                    <a href="{wa_ind_url}" target="_blank" style="text-decoration: none;">
                        <button style="background-color:#25D366; color:white; border:none; padding:8px 14px; border-radius:8px; font-weight:bold; cursor:pointer; font-size:0.85rem;">
                            📲 Enviar a {sel_ath} por WhatsApp
                        </button>
                    </a>
                    """,
                    unsafe_allow_html=True
                )
                
        with tab_qr:
            st.markdown("**Código QR para escanear:**")
            st.caption("Escanea con la cámara del celular para abrir el portal:")
            qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=220x220&data={urllib.parse.quote(general_link)}&color=00eeff&bgcolor=050505"
            st.markdown(f'<div style="text-align:center; padding:10px;"><img src="{qr_url}" style="border: 2px solid #00EEFF; border-radius: 12px; max-width: 180px;" alt="QR App Atletas"><br><small style="color:#00EEFF; font-weight:bold;">Escanea para entrar a AlphaX Atletas</small></div>', unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def _load_wolf_banner_b64() -> str:
    """Carga y comprime el banner del lobo a ~30 KB JPEG para evitar frames WebSocket > 1 MB."""
    import base64
    import io
    img_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "images", "alphax_banner_logo.png")
    if not os.path.exists(img_path):
        return ""
    try:
        from PIL import Image
        with Image.open(img_path) as im:
            im = im.convert("RGB")
            im.thumbnail((360, 480), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=82, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


# Mapeo de secciones del CRM <-> parámetro URL `?sec=...` para NO volver al Home al dejar la pestaña inactiva
_CRM_NAV_TO_SLUG = {
    "Dashboard": "dashboard",
    "Socios": "socios",
    "Analíticas AlphaX": "analiticas",
    "🏁 Estrategias de Carrera": "estrategias",
    "Wolfy AI Coach": "wolfy",
    "Contabilidad": "contabilidad",
    "Configuración": "config",
}
_CRM_SLUG_TO_NAV = {v: k for k, v in _CRM_NAV_TO_SLUG.items()}
# Compatibilidad con enlaces anteriores (?sec=pagos / ?sec=gastos -> Contabilidad)
_CRM_SLUG_TO_NAV["pagos"] = "Contabilidad"
_CRM_SLUG_TO_NAV["gastos"] = "Contabilidad"


# Sidebar (TrainingPeaks Coach Edition × AlphaX)
with st.sidebar:
    # Imagen oficial del Lobo AlphaX comprimida en JPEG base64 (~30 KB, instantánea y segura para WebSocket)
    _wolf_b64 = _load_wolf_banner_b64()
    if _wolf_b64:
        _sb_brand_html = f"""
        <div style="display:flex;flex-direction:column;align-items:center;gap:8px;padding:8px 8px 10px 8px;
                    background:linear-gradient(180deg, rgba(0,238,255,0.07) 0%, rgba(11,16,28,0.25) 100%);
                    border:1px solid rgba(0,238,255,0.22);border-radius:14px;margin-bottom:10px;">
            <img src="data:image/jpeg;base64,{_wolf_b64}" alt="AlphaX Training Team"
                 style="width:100%;max-width:210px;height:auto;border-radius:10px;display:block;object-fit:cover;
                        box-shadow:0 4px 16px rgba(0,0,0,0.45);">
            <span style="background:rgba(0,238,255,0.12);color:#00EEFF;border:1px solid rgba(0,238,255,0.34);
                         font-family:Outfit,sans-serif;font-size:0.65rem;font-weight:800;letter-spacing:1.1px;
                         padding:3px 10px;border-radius:999px;text-transform:uppercase;">⚡ COACH EDITION</span>
        </div>
        """
        if hasattr(st, "html"):
            st.html(_sb_brand_html)
        else:
            st.markdown(_sb_brand_html, unsafe_allow_html=True)
    else:
        st.markdown("<h3 style='text-align:center;color:#00EEFF;margin:6px 0;'>🐺 ALPHAX COACH</h3>", unsafe_allow_html=True)

    nav_options = [
        "Dashboard",
        "Socios",
        "Analíticas AlphaX",
        "🏁 Estrategias de Carrera",
        "Wolfy AI Coach",
        "Contabilidad",
        "Configuración",
    ]
    _nav_labels = {
        "Dashboard": "🏠  Home · Dashboard",
        "Socios": "👥  Atletas y Socios",
        "Analíticas AlphaX": "📈  Analíticas y Garmin",
        "🏁 Estrategias de Carrera": "🏁  Planes de Carrera",
        "Wolfy AI Coach": "🐺  Wolfy AI Coach",
        "Contabilidad": "💰  Contabilidad",
        "Configuración": "⚙️  Configuración y APIs",
    }
    # Restaurar la pestaña activa desde la URL tras una reconexión o inactividad
    if "crm_nav_radio" not in st.session_state:
        _qp_sec = str(st.query_params.get("sec", "") or "").strip().lower()
        if _qp_sec in _CRM_SLUG_TO_NAV:
            st.session_state["crm_nav_radio"] = _CRM_SLUG_TO_NAV[_qp_sec]
            if _qp_sec in ("pagos", "gastos") and "contabilidad_subtab" not in st.session_state:
                st.session_state["contabilidad_subtab"] = _qp_sec
        else:
            st.session_state["crm_nav_radio"] = "Dashboard"
    elif st.session_state["crm_nav_radio"] not in nav_options:
        st.session_state["crm_nav_radio"] = "Dashboard"

    page = st.radio(
        "Espacio de Entrenador",
        nav_options,
        format_func=lambda opt: _nav_labels.get(opt, opt),
        key="crm_nav_radio",
    )

    # Sincronizar URL con la sección activa (para que nunca se reinicie al Home)
    _cur_sec_slug = _CRM_NAV_TO_SLUG.get(page, "dashboard")
    if st.query_params.get("sec") != _cur_sec_slug:
        st.query_params["sec"] = _cur_sec_slug
        if _cur_sec_slug != "estrategias":
            st.query_params.pop("sport", None)
            st.query_params.pop("sub", None)
        if _cur_sec_slug != "analiticas":
            st.query_params.pop("ath", None)
        if _cur_sec_slug != "contabilidad":
            st.query_params.pop("ctab", None)

    # Acceso rápido a enlaces de la App de Atletas desde el sidebar
    render_athlete_links_box(title="📲 App de Atletas (Web/Móvil)", expanded=False, key_prefix="sb_links")

# Barra superior estilo TrainingPeaks Coach Edition
_crm_page_meta = {
    "Dashboard": ("🏠 Home · Centro de Monitoreo", "Alertas clínicas, sueño, recuperación Garmin y nuevos datos o documentos de deportistas"),
    "Socios": ("👥 Gestión de Atletas y Socios", "Directorio activo, fichas biométricas, estado y vinculación"),
    "Analíticas AlphaX": ("📈 Analíticas, Carga PMC y Salud", "Hemogramas, lactato, sueño ASSQ y Garmin / Intervals.icu"),
    "🏁 Estrategias de Carrera": ("🏁 Estrategias de Carrera", "Pacing, nutrición, perfiles de altimetría y exportación Garmin FIT"),
    "Wolfy AI Coach": ("🐺 Wolfy AI Coach", "Asistente inteligente con contexto fisiológico y clínico completo"),
    "Contabilidad": ("💰 Contabilidad y Finanzas del Club", "Resumen contable, pagos y mensualidades, gastos operativos, cierres anuales y deudores"),
    "Configuración": ("⚙️ Configuración e Integraciones", "Garmin / Intervals.icu Coach API, seguridad y respaldos"),
}
_pt_title, _pt_sub = _crm_page_meta.get(page, (str(page), ""))
_crm_tb_html = _tp_crm_mod.build_tp_crm_topbar_html(_pt_title, _pt_sub)
try:
    st.html(_crm_tb_html)
except AttributeError:
    st.markdown(_crm_tb_html, unsafe_allow_html=True)

# Sub-navegación persistente de Contabilidad (Resumen | Pagos y Mensualidades | Gastos)
_active_cont_subtab = "resumen"
if page == "Contabilidad":
    _cont_tab_keys = ["resumen", "pagos", "gastos"]
    _cont_tab_labels = {
        "resumen": "📊 Resumen y Cierre Anual",
        "pagos": "💳 Pagos y Mensualidades",
        "gastos": "💸 Gastos del Club",
    }
    if "contabilidad_subtab" not in st.session_state:
        _qp_ctab = str(st.query_params.get("ctab", "") or "").strip().lower()
        st.session_state["contabilidad_subtab"] = _qp_ctab if _qp_ctab in _cont_tab_keys else "resumen"
    elif st.session_state["contabilidad_subtab"] not in _cont_tab_keys:
        st.session_state["contabilidad_subtab"] = "resumen"

    _active_cont_subtab = st.radio(
        "Módulo de Contabilidad",
        _cont_tab_keys,
        horizontal=True,
        format_func=lambda k: _cont_tab_labels.get(k, k),
        key="contabilidad_subtab",
        label_visibility="collapsed",
    )
    if st.query_params.get("ctab") != _active_cont_subtab:
        st.query_params["ctab"] = _active_cont_subtab

with st.sidebar:
    st.markdown("---")
    st.markdown("### Importar Excel")
    uploaded_file = st.file_uploader("Cargar 'CUENTA MULTISPORT'", type=["xlsx"])
    
    # NEW CHECKBOX FOR MERGE
    merge_phones = st.checkbox("☑️ Solo actualizar teléfonos (Merge)", help="Marca esto para subir tu Backup y recuperar los teléfonos sin borrar nada más.")
    
    if uploaded_file:
        if st.button("Procesar Archivo"):
            with st.spinner("Importando datos..."):
                # Save temp to process
                temp_path = f"temp_{uploaded_file.name}"
                with open(temp_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                if merge_phones:
                     msg = update_member_phones(temp_path)
                     st.success(msg)
                else:
                     msg = import_excel_data(temp_path)
                     st.success(msg)

def _open_quick_payment(member_name: str, member_id: int, target_year: int, target_month: str):
    """Abre Contabilidad -> Pagos y Mensualidades con socio, año y mes precargados."""
    m_up = str(target_month).strip().upper()
    yr_i = int(target_year)
    st.session_state["crm_nav_radio"] = "Contabilidad"
    st.session_state["contabilidad_subtab"] = "pagos"
    st.session_state["pay_sel_member"] = str(member_name)
    st.session_state["pay_selected_year"] = yr_i
    st.session_state[f"pay_start_month_{int(member_id)}_{yr_i}"] = m_up
    st.session_state["pay_prefill_notice"] = f"{member_name} · {m_up} {yr_i}"


def _get_billing_alerts():
    """Importa billing_alerts asegurando recarga en caliente en Streamlit Cloud."""
    import importlib as _imp_ba
    import billing_alerts as _ba_mod
    if not hasattr(_ba_mod, "list_waived_months") or not hasattr(_ba_mod, "waive_member_months"):
        _ba_mod = _imp_ba.reload(_ba_mod)
    return _ba_mod


def _waive_member_months_cb(member_name: str, member_id: int, year_months: list, reason: str = "Suspendido"):
    """Marca meses como Suspendido / No cobrar (WAIVED, $0) sin afectar ingresos."""
    _ba_cb = _get_billing_alerts()
    s_cb = SessionLocal()
    try:
        waived_lbls = _ba_cb.waive_member_months(
            s_cb,
            member_id=int(member_id),
            year_months=list(year_months),
            reason=reason,
        )
        if waived_lbls:
            st.cache_data.clear()
            st.session_state["billing_waive_notice"] = (
                f"⏸️ Meses marcados como **Suspendido (no cobrar)** para **{member_name}**: "
                f"{_ba_cb.format_months_spanish(waived_lbls)}."
            )
    except Exception as _e_w:
        s_cb.rollback()
        st.session_state["billing_waive_error"] = f"No se pudo marcar la suspensión: {_e_w}"
    finally:
        s_cb.close()


# --- PAGE: DASHBOARD (ALERTAS DEPORTIVAS, DOCUMENTOS Y RECORDATORIO DE PAGOS ATRASADOS) ---
if page == "Dashboard":
    session = SessionLocal()
    try:
        active_athletes_cnt = session.query(Member).filter(Member.active == True).count()
    except Exception:
        session.rollback()
        active_athletes_cnt = 0

    # Contadores rápidos deportivos (Hemogramas con alerta, Sueño con alerta, Garmin con alerta)
    _bw_alert_cnt = 0
    _slp_alert_cnt = 0
    _icu_alert_cnt = 0
    try:
        import importlib as _imp_bw_k
        import bloodwork_constants as _bw_c_k
        if not hasattr(_bw_c_k, "get_clinical_alerts"):
            _bw_c_k = _imp_bw_k.reload(_bw_c_k)
        for _rb in session.query(BloodworkRecord).order_by(BloodworkRecord.created_at.desc(), BloodworkRecord.id.desc()).limit(10).all():
            _g = getattr(_rb.member, "gender", None) or "Hombre" if _rb.member else "Hombre"
            if _bw_c_k.get_clinical_alerts(_rb, gender=_g):
                _bw_alert_cnt += 1
    except Exception:
        session.rollback()

    try:
        _seen_s = set()
        for _sr in session.query(SleepRecord).join(Member).order_by(SleepRecord.date.desc(), SleepRecord.id.desc()).limit(100).all():
            if _sr.member_id and _sr.member_id not in _seen_s:
                _seen_s.add(_sr.member_id)
                if (_sr.sds_score or 0) >= 8:
                    _slp_alert_cnt += 1
                if len(_seen_s) >= 10:
                    break
    except Exception:
        session.rollback()

    try:
        import intervals_service as _icu_k_svc
        _icu_ov_k = _icu_k_svc.get_dashboard_intervals_overview() or []
        _icu_alert_cnt = sum(1 for _row in _icu_ov_k if _row.get("alerts"))
    except Exception:
        pass

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("👥 Atletas Activos", active_athletes_cnt)
    col2.metric("🩸 Alertas Hemogramas", _bw_alert_cnt, "Últimos 10 subidos" if _bw_alert_cnt else "Sin alertas", delta_color="inverse" if _bw_alert_cnt else "normal")
    col3.metric("😴 Alertas Sueño (ASSQ)", _slp_alert_cnt, "SDS ≥ 8 (Últ. 10)" if _slp_alert_cnt else "Sin alertas", delta_color="inverse" if _slp_alert_cnt else "normal")
    col4.metric("⌚ Alertas Garmin / Carga", _icu_alert_cnt, "Recuperación / Fatiga" if _icu_alert_cnt else "Todo OK", delta_color="inverse" if _icu_alert_cnt else "normal")

    # --- RECORDATORIO EN ROJO: DEUDORES DE MESES ANTERIORES (NO MES ACTUAL) ---
    _w_msg_dash = st.session_state.pop("billing_waive_notice", None)
    if _w_msg_dash:
        st.success(_w_msg_dash)
    _w_err_dash = st.session_state.pop("billing_waive_error", None)
    if _w_err_dash:
        st.error(_w_err_dash)
    try:
        _ba_dash = _get_billing_alerts()
        from annual_finance_report import colombia_today as _dash_today
        _today_dash = _dash_today()
        _past_due_dash = _ba_dash.get_past_due_members(session, today=_today_dash)
        if _past_due_dash:
            _ba_dash.render_past_due_red_banner(
                past_due_items=_past_due_dash,
                today=_today_dash,
                on_quick_pay=_open_quick_payment,
                on_waive_overdue=_waive_member_months_cb,
                key_prefix="dash_overdue",
                show_empty_ok=False,
            )
    except Exception as _e_ov_dash:
        session.rollback()
        st.caption(f"Nota: No se pudo verificar cartera de meses anteriores ({_e_ov_dash})")

    # --- CUMPLEAÑOS DEL CLUB (ENVÍO AUTOMÁTICO + RECORDATORIO PRÓXIMOS 15 DÍAS) ---
    try:
        import birthday_service
        auto_sent_bdays = birthday_service.process_todays_birthdays_auto()
        if auto_sent_bdays:
            st.toast(f"🎂 Felicitación enviada por correo a: {', '.join(auto_sent_bdays)}", icon="✉️")
        upcoming_bdays = birthday_service.get_upcoming_birthdays(days_ahead=15)
        if upcoming_bdays:
            st.markdown("---")
            st.markdown("### 🎂 Cumpleaños del Club (Hoy y Próximos 15 Días)")
            smtp_cfg_dash = birthday_service.get_smtp_config()
            if not smtp_cfg_dash["is_configured"]:
                st.caption("💡 Activa el envío automático de felicitaciones por correo en **⚙️ Configuración → Felicitaciones de Cumpleaños (SMTP)**.")
            for b_item in upcoming_bdays[:8]:
                bc1, bc2, bc3 = st.columns([2.4, 1.3, 1.1])
                with bc1:
                    if b_item["is_today"]:
                        st.markdown(f"🎉 **HOY: {b_item['name']}** ({b_item['group']}) — cumple **{b_item['age_turning']} años** 🎂")
                    else:
                        st.markdown(f"🗓️ En **{b_item['days_until']} días** ({b_item['birth_date'].strftime('%d/%m')}): **{b_item['name']}** ({b_item['group']}) — cumplirá {b_item['age_turning']} años")
                with bc2:
                    if b_item["sent_this_year"]:
                        st.caption(f"✅ Correo {datetime.now().year} enviado")
                    elif b_item["email"]:
                        st.caption(f"📧 {b_item['email']}")
                    else:
                        st.caption("⚠️ Sin correo en ficha")
                with bc3:
                    if b_item["email"] and smtp_cfg_dash["is_configured"] and not b_item["sent_this_year"]:
                        if st.button("✉️ Felicitar", key=f"dash_bday_send_{b_item['member_id']}", use_container_width=True):
                            ok_b, msg_b = birthday_service.send_birthday_email_to_member(b_item["member_id"], force=False)
                            if ok_b:
                                st.toast(f"🎂 Correo enviado a {b_item['name']}", icon="✉️")
                                st.rerun()
                            else:
                                st.error(msg_b)
                    elif b_item["phone"]:
                        import urllib.parse as _up_bd
                        wa_b_msg = f"🎉 ¡Feliz Cumpleaños {b_item['name'].split()[0].title()}! Un abrazo enorme de parte de todo el equipo de AlphaX Endurance Coaching 🐺⚡🎂"
                        wa_b_phone = "".join(c for c in str(b_item["phone"]) if c.isdigit())
                        wa_b_url = f"https://wa.me/{wa_b_phone}?text={_up_bd.quote(wa_b_msg)}"
                        st.link_button("📲 WhatsApp", wa_b_url, use_container_width=True)
    except Exception:
        pass
    
    # --- RECORDATORIO: ÚLTIMOS 10 HEMOGRAMAS SUBIDOS POR DEPORTISTAS ---
    st.markdown("---")
    st.markdown("### 🔔 Recordatorio: Últimos 10 Hemogramas Subidos")
    st.caption("Seguimiento en tiempo real de los exámenes de sangre y hemogramas que los atletas han cargado (con alertas clínicas en rojo).")

    def _open_analytics_profile(athlete_target: str):
        st.session_state["crm_nav_radio"] = "Analíticas AlphaX"
        st.session_state["target_athlete_name"] = athlete_target

    try:
        recent_blood_recs = session.query(BloodworkRecord).order_by(
            BloodworkRecord.created_at.desc(), 
            BloodworkRecord.id.desc()
        ).limit(10).all()
        
        if recent_blood_recs:
            import html as _html_bw
            import importlib as _imp_bw_d
            import bloodwork_constants as _bw_c_dash
            if not hasattr(_bw_c_dash, "get_clinical_alerts"):
                _bw_c_dash = _imp_bw_d.reload(_bw_c_dash)
            from bloodwork_service import count_record_markers as _count_bw_dash

            # Encabezado de la lista interactiva con alertas en rojo y botón "Abrir Perfil"
            hc1, hc2, hc3, hc4, hc5 = st.columns([2.0, 1.2, 2.35, 2.25, 1.15])
            hc1.markdown("**👤 Deportista**")
            hc2.markdown("**📅 Examen / Subida**")
            hc3.markdown("**🧬 Marcadores / Archivo**")
            hc4.markdown("**🚨 Alertas Clínicas**")
            hc5.markdown("**🔎 Acción**")
            st.markdown("<hr style='margin:4px 0 8px 0; border-color:rgba(0,238,255,0.28);'>", unsafe_allow_html=True)

            for idx_bw, r in enumerate(recent_blood_recs):
                m_name = r.member.name if r.member else "N/A"
                m_grp = r.member.group if r.member else "N/A"
                m_gender = getattr(r.member, "gender", None) or "Hombre"
                f_exam = r.date.strftime("%d/%m/%Y") if r.date else "N/A"
                f_upload = r.created_at.strftime("%d/%m/%Y") if r.created_at else f_exam
                pdf_doc = r.pdf_filename if r.pdf_filename else "Formulario Web"
                bw_filled = _count_bw_dash(r)

                markers_summary = []
                if r.hemoglobin:
                    markers_summary.append(f"Hb: {r.hemoglobin} g/dL")
                if r.ferritin:
                    markers_summary.append(f"Ferritina: {r.ferritin:.0f}")
                if r.hematocrit:
                    markers_summary.append(f"Hto: {r.hematocrit}%")
                if r.glucose:
                    markers_summary.append(f"Gluc: {r.glucose:.0f}")
                markers_txt = " · ".join(markers_summary) if markers_summary else ("⚠️ Vacío" if bw_filled == 0 else "Registrado")

                # Evaluar alertas clínicas del hemograma
                try:
                    bw_alerts = _bw_c_dash.get_clinical_alerts(r, gender=m_gender) or []
                except Exception:
                    bw_alerts = []

                rc1, rc2, rc3, rc4, rc5 = st.columns([2.0, 1.2, 2.35, 2.25, 1.15], vertical_alignment="center")
                with rc1:
                    badge_new = " 🆕" if idx_bw == 0 else ""
                    st.markdown(
                        f"**{_html_bw.escape(str(m_name))}**{badge_new}<br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.75rem;'>Grupo: {_html_bw.escape(str(m_grp))} · {bw_filled}/16 datos</span>",
                        unsafe_allow_html=True,
                    )
                with rc2:
                    st.markdown(
                        f"<span style='color:#E2E8F0 !important; font-size:0.83rem;'>{f_exam}</span><br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.73rem;'>Subido: {f_upload}</span>",
                        unsafe_allow_html=True,
                    )
                with rc3:
                    short_doc = (pdf_doc[:30] + "…") if len(pdf_doc) > 31 else pdf_doc
                    st.markdown(
                        f"<span style='color:#E2E8F0 !important; font-size:0.81rem;'>{_html_bw.escape(markers_txt)}</span><br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.72rem;'>📄 {_html_bw.escape(short_doc)}</span>",
                        unsafe_allow_html=True,
                    )
                with rc4:
                    if bw_alerts:
                        shown_titles = [str(a[1]) for a in bw_alerts[:2]]
                        extra_n = len(bw_alerts) - len(shown_titles)
                        extra_txt = f" (+{extra_n} más)" if extra_n > 0 else ""
                        alerts_joined = " · ".join(_html_bw.escape(t) for t in shown_titles) + extra_txt
                        st.markdown(
                            f"<div style='background:rgba(255,75,75,0.16); border:1px solid #FF4B4B; border-radius:8px; "
                            f"padding:5px 8px; line-height:1.3;'>"
                            f"<span style='color:#FF4B4B !important; font-weight:800; font-size:0.78rem;'>"
                            f"🚨 {len(bw_alerts)} Alerta{'s' if len(bw_alerts) > 1 else ''}: {alerts_joined}"
                            f"</span></div>",
                            unsafe_allow_html=True,
                        )
                    elif bw_filled == 0:
                        st.markdown(
                            "<span style='color:#FFA500 !important; font-size:0.78rem; font-weight:700;'>⚠️ Sin valores extraídos</span>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(
                            "<span style='background:rgba(0,255,136,0.12); border:1px solid rgba(0,255,136,0.45); "
                            "border-radius:999px; padding:3px 9px; color:#00FF88 !important; font-weight:700; font-size:0.76rem;'>"
                            "✅ Sin alertas</span>",
                            unsafe_allow_html=True,
                        )
                with rc5:
                    if m_name != "N/A":
                        st.button(
                            "🔍 Abrir Perfil",
                            key=f"btn_dash_bw_open_{r.id}_{idx_bw}",
                            on_click=_open_analytics_profile,
                            args=(m_name,),
                            use_container_width=True,
                        )
                    else:
                        st.caption("—")
                if idx_bw < len(recent_blood_recs) - 1:
                    st.markdown("<hr style='margin:4px 0 6px 0; border-color:rgba(255,255,255,0.08);'>", unsafe_allow_html=True)
        else:
            st.info("ℹ️ Aún no hay registros de hemogramas cargados por los atletas.")
    except Exception as e_bw_dash:
        session.rollback()
        st.caption(f"Nota: No se pudieron cargar los últimos hemogramas ({e_bw_dash})")

    # --- RECORDATORIO: ÚLTIMOS 10 ATLETAS EN CUESTIONARIO DEL SUEÑO (ASSQ) ---
    st.markdown("---")
    st.markdown("### 😴 Recordatorio: Últimos 10 Atletas — Cuestionario del Sueño (ASSQ)")
    st.caption("Nivel de descanso más reciente de los últimos 10 atletas que completaron el cuestionario y alertas activas de sueño.")

    try:
        import html as _html_slp
        recent_sleep_raw = (
            session.query(SleepRecord)
            .join(Member)
            .order_by(SleepRecord.date.desc(), SleepRecord.id.desc())
            .limit(100)
            .all()
        )
        # Mantener el cuestionario más reciente de cada uno de los últimos 10 atletas únicos
        recent_sleep_athletes = []
        seen_sleep_mids = set()
        for sr in recent_sleep_raw:
            if sr.member_id and sr.member_id not in seen_sleep_mids:
                seen_sleep_mids.add(sr.member_id)
                recent_sleep_athletes.append(sr)
                if len(recent_sleep_athletes) >= 10:
                    break

        if recent_sleep_athletes:
            sh1, sh2, sh3, sh4, sh5 = st.columns([2.0, 1.15, 1.55, 2.9, 1.15])
            sh1.markdown("**👤 Deportista**")
            sh2.markdown("**📅 Fecha / SDS**")
            sh3.markdown("**🎯 Nivel de Sueño**")
            sh4.markdown("**🚨 Estado / Alerta de Sueño**")
            sh5.markdown("**🔎 Acción**")
            st.markdown("<hr style='margin:4px 0 8px 0; border-color:rgba(0,238,255,0.28);'>", unsafe_allow_html=True)

            for idx_sl, sr in enumerate(recent_sleep_athletes):
                s_name = sr.member.name if sr.member else "N/A"
                s_grp = sr.member.group if sr.member else "N/A"
                s_date = sr.date.strftime("%d/%m/%Y") if sr.date else "N/A"
                s_score = int(sr.sds_score) if sr.sds_score is not None else 0
                s_cat = str(sr.clinical_category or "").strip()

                if s_score >= 11:
                    lvl_txt = s_cat or "Severo"
                    lvl_col = "#FF4B4B"
                    lvl_bg = "rgba(255,75,75,0.18)"
                    lvl_icon = "🔴"
                    has_sleep_alert = True
                    alert_msg = "🚨 ALERTA CRÍTICA: Sueño severo — revisar fatiga y carga"
                elif s_score >= 8:
                    lvl_txt = s_cat or "Moderado"
                    lvl_col = "#FFA500"
                    lvl_bg = "rgba(255,165,0,0.18)"
                    lvl_icon = "🟠"
                    has_sleep_alert = True
                    alert_msg = "⚠️ ALERTA DE SUEÑO: Alteración moderada — vigilar recuperación"
                elif s_score >= 5:
                    lvl_txt = s_cat or "Leve"
                    lvl_col = "#33C1FF"
                    lvl_bg = "rgba(51,193,255,0.16)"
                    lvl_icon = "🔵"
                    has_sleep_alert = False
                    alert_msg = "Seguimiento leve · Sin alerta crítica"
                else:
                    lvl_txt = s_cat or "Óptimo"
                    lvl_col = "#00FF88"
                    lvl_bg = "rgba(0,255,136,0.14)"
                    lvl_icon = "🟢"
                    has_sleep_alert = False
                    alert_msg = "✅ Sin alerta · Buena recuperación"

                det_parts = []
                if getattr(sr, "raw_hours", None):
                    det_parts.append(f"⏱️ {sr.raw_hours}")
                if getattr(sr, "raw_quality", None):
                    det_parts.append(f"Calidad: {sr.raw_quality}")
                det_sub = " · ".join(det_parts)

                sc1, sc2, sc3, sc4, sc5 = st.columns([2.0, 1.15, 1.55, 2.9, 1.15], vertical_alignment="center")
                with sc1:
                    badge_s_new = " 🆕" if idx_sl == 0 else ""
                    st.markdown(
                        f"**{_html_slp.escape(str(s_name))}**{badge_s_new}<br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.75rem;'>Grupo: {_html_slp.escape(str(s_grp))}</span>",
                        unsafe_allow_html=True,
                    )
                with sc2:
                    st.markdown(
                        f"<span style='color:#E2E8F0 !important; font-size:0.83rem;'>{s_date}</span><br>"
                        f"<span style='color:#00EEFF !important; font-weight:800; font-size:0.80rem;'>SDS: {s_score}/17</span>",
                        unsafe_allow_html=True,
                    )
                with sc3:
                    st.markdown(
                        f"<span style='background:{lvl_bg}; border:1px solid {lvl_col}; border-radius:999px; "
                        f"padding:3px 10px; color:{lvl_col} !important; font-weight:800; font-size:0.78rem; "
                        f"display:inline-block;'>{lvl_icon} {_html_slp.escape(lvl_txt)}</span>",
                        unsafe_allow_html=True,
                    )
                with sc4:
                    if has_sleep_alert:
                        st.markdown(
                            f"<div style='background:rgba(255,75,75,0.16); border:1px solid #FF4B4B; border-radius:8px; "
                            f"padding:5px 8px; line-height:1.3;'>"
                            f"<span style='color:#FF4B4B !important; font-weight:800; font-size:0.78rem;'>"
                            f"{_html_slp.escape(alert_msg)}</span>"
                            + (f"<br><span style='color:#FCA5A5 !important; font-size:0.72rem;'>{_html_slp.escape(det_sub)}</span>" if det_sub else "")
                            + "</div>",
                            unsafe_allow_html=True,
                        )
                    else:
                        ok_col = "#00FF88" if s_score <= 4 else "#33C1FF"
                        st.markdown(
                            f"<span style='color:{ok_col} !important; font-weight:700; font-size:0.80rem;'>"
                            f"{_html_slp.escape(alert_msg)}</span>"
                            + (f"<br><span style='color:#94A3B8 !important; font-size:0.72rem;'>{_html_slp.escape(det_sub)}</span>" if det_sub else ""),
                            unsafe_allow_html=True,
                        )
                with sc5:
                    if s_name != "N/A":
                        st.button(
                            "🔍 Abrir Perfil",
                            key=f"btn_dash_slp_open_{sr.id}_{idx_sl}",
                            on_click=_open_analytics_profile,
                            args=(s_name,),
                            use_container_width=True,
                        )
                    else:
                        st.caption("—")
                if idx_sl < len(recent_sleep_athletes) - 1:
                    st.markdown("<hr style='margin:4px 0 6px 0; border-color:rgba(255,255,255,0.08);'>", unsafe_allow_html=True)
        else:
            st.info("ℹ️ Aún no hay cuestionarios de sueño registrados por los atletas.")
    except Exception as e_slp_dash:
        session.rollback()
        st.caption(f"Nota: No se pudieron cargar los últimos cuestionarios de sueño ({e_slp_dash})")

    # --- MONITOREO GARMIN / INTERVALS.ICU (SALUD, CARGA Y ALERTAS EN ROJO) ---
    try:
        import importlib as _imp_icu_d
        import intervals_ui as _icu_ui_dash
        if not hasattr(_icu_ui_dash, "render_dashboard_intervals_section"):
            _icu_ui_dash = _imp_icu_d.reload(_icu_ui_dash)
        _icu_ui_dash.render_dashboard_intervals_section(_open_analytics_profile)
    except Exception as e_icu_dash:
        st.caption(f"Nota: No se pudo cargar monitoreo Garmin/Intervals ({e_icu_dash})")

    # --- ÚLTIMAS PRUEBAS DE LACTATO REGISTRADAS ---
    st.markdown("---")
    st.markdown("### 🧪 Últimas Pruebas de Lactato Registradas")
    st.caption("Evaluaciones de umbrales LT1 / LT2 más recientes cargadas en el club.")
    try:
        import html as _html_lac_d
        recent_lac_tests = (
            session.query(LactateTest)
            .join(Member)
            .order_by(LactateTest.date.desc(), LactateTest.id.desc())
            .limit(5)
            .all()
        )
        if recent_lac_tests:
            lh1, lh2, lh3, lh4 = st.columns([2.2, 1.3, 2.5, 1.2])
            lh1.markdown("**👤 Deportista**")
            lh2.markdown("**📅 Fecha / Deporte**")
            lh3.markdown("**⚡ Umbrales (LT1 / LT2)**")
            lh4.markdown("**🔎 Acción**")
            st.markdown("<hr style='margin:4px 0 8px 0; border-color:rgba(0,238,255,0.28);'>", unsafe_allow_html=True)
            for idx_lt, lt in enumerate(recent_lac_tests):
                lt_name = lt.member.name if lt.member else "N/A"
                lt_grp = lt.member.group if lt.member else "N/A"
                lt_date = lt.date.strftime("%d/%m/%Y") if lt.date else "N/A"
                lt_sport = (lt.sport or "Ciclismo").capitalize()
                parts_lt = []
                if lt.lt1_power:
                    parts_lt.append(f"LT1: {lt.lt1_power:.0f} W")
                elif lt.lt1_hr:
                    parts_lt.append(f"LT1: {lt.lt1_hr} lpm")
                if lt.lt2_power:
                    parts_lt.append(f"LT2: {lt.lt2_power:.0f} W")
                elif lt.lt2_hr:
                    parts_lt.append(f"LT2: {lt.lt2_hr} lpm")
                lt_txt = " · ".join(parts_lt) if parts_lt else "Prueba registrada"
                lc1, lc2, lc3, lc4 = st.columns([2.2, 1.3, 2.5, 1.2], vertical_alignment="center")
                with lc1:
                    st.markdown(
                        f"**{_html_lac_d.escape(str(lt_name))}**<br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.75rem;'>Grupo: {_html_lac_d.escape(str(lt_grp))}</span>",
                        unsafe_allow_html=True,
                    )
                with lc2:
                    st.markdown(
                        f"<span style='color:#E2E8F0 !important; font-size:0.83rem;'>{lt_date}</span><br>"
                        f"<span style='color:#94A3B8 !important; font-size:0.73rem;'>{_html_lac_d.escape(lt_sport)}</span>",
                        unsafe_allow_html=True,
                    )
                with lc3:
                    st.markdown(f"<span style='color:#FDE047 !important; font-weight:700; font-size:0.84rem;'>{_html_lac_d.escape(lt_txt)}</span>", unsafe_allow_html=True)
                with lc4:
                    if lt_name != "N/A":
                        st.button(
                            "🔍 Abrir Perfil",
                            key=f"btn_dash_lac_open_{lt.id}_{idx_lt}",
                            on_click=_open_analytics_profile,
                            args=(lt_name,),
                            use_container_width=True,
                        )
                if idx_lt < len(recent_lac_tests) - 1:
                    st.markdown("<hr style='margin:4px 0 6px 0; border-color:rgba(255,255,255,0.08);'>", unsafe_allow_html=True)
        else:
            st.info("ℹ️ Aún no hay pruebas de lactato registradas.")
    except Exception as e_lac_dash:
        session.rollback()
        st.caption(f"Nota: No se pudieron cargar las últimas pruebas de lactato ({e_lac_dash})")

    session.close()


# --- PAGE: CONTABILIDAD · RESUMEN Y CIERRE ANUAL ---
elif page == "Contabilidad" and _active_cont_subtab == "resumen":
    from annual_finance_report import (
        MONTHS_ORDER as _FIN_MONTHS,
        build_annual_closing_report,
        build_yearly_comparison,
        calc_allocated_expense,
        calc_allocated_income,
        colombia_now,
        colombia_today,
        export_annual_report_excel,
        get_available_years,
    )

    session = SessionLocal()
    now_col = colombia_now()
    today_col = now_col.date()
    groups = ["Todos"] + [r[0] for r in session.query(Member.group).distinct().all() if r[0]]

    # Cargar movimientos pagados y gastos una sola vez para KPIs, gráficos y cierre anual
    try:
        all_txs_db = session.query(Transaction).filter(Transaction.status == 'PAID').all()
        all_expenses_db = session.query(Expense).all()
        _db_ok_fin = True
    except Exception as e_mig:
        session.rollback()
        all_txs_db = []
        all_expenses_db = []
        _db_ok_fin = False
        st.error("⚠️ Actualización Requerida en Pagos/Gastos: Selecciona el botón de mantenimiento abajo.")
        st.markdown("---")
        st.subheader("🔧 Herramientas de Mantenimiento Rápido")
        if st.button("🛠️ FORZAR ACTUALIZACIÓN DE TABLAS"):
            try:
                force_schema_update(engine)
                st.success("✅ Tablas reparadas en la nube. ¡Recarga la página (F5)!")
            except Exception as e_mig_2:
                st.error(f"Error forzando actualización: {e_mig_2}")

    avail_years = get_available_years(all_txs_db, all_expenses_db)
    year_filter_opts = [str(y) for y in avail_years] + ["📊 Histórico (Todos los Años)"]
    default_yr_str = str(today_col.year)
    default_yr_idx = year_filter_opts.index(default_yr_str) if default_yr_str in year_filter_opts else 0

    col_hdr_yr, col_hdr_grp = st.columns([1, 1.3])
    with col_hdr_yr:
        selected_year_lbl = st.selectbox(
            "📅 Año Fiscal:",
            year_filter_opts,
            index=default_yr_idx,
            key="dash_selected_year",
        )
    with col_hdr_grp:
        selected_group = st.selectbox("Filtrar por Grupo:", groups, key="dash_selected_group")

    selected_year = int(selected_year_lbl) if selected_year_lbl.isdigit() else None
    header_year_txt = str(selected_year) if selected_year is not None else "Histórico Multi-Año"
    st.header(f"💰 Resumen Contable del Club ({header_year_txt})")

    member_query = session.query(Member).filter(Member.active == True)
    if selected_group != "Todos":
        member_query = member_query.filter(Member.group == selected_group)

    months_order = list(_FIN_MONTHS)
    annual_report = build_annual_closing_report(
        all_txs=all_txs_db,
        all_expenses=all_expenses_db,
        target_year=selected_year,
        selected_group=selected_group,
    )
    yearly_comp_rows = build_yearly_comparison(
        all_txs=all_txs_db,
        all_expenses=all_expenses_db,
        selected_group=selected_group,
    )
    rep_sum = annual_report["summary"]
    total_income = rep_sum["total_income"]
    total_expenses = rep_sum["total_expenses"]
    net_profit = rep_sum["net_profit"]

    # Subconjunto de transacciones y gastos filtrados por año para los gráficos mensuales
    if selected_year is not None:
        all_txs = [t for t in all_txs_db if (t.year or today_col.year) == selected_year]
        all_expenses_filtered = [
            e for e in all_expenses_db
            if (e.date.year if (hasattr(e, "date") and e.date) else today_col.year) == selected_year
        ]
    else:
        all_txs = all_txs_db
        all_expenses_filtered = all_expenses_db

    try:
        member_count = member_query.count()
    except Exception as e_mem:
        session.rollback()
        st.error("⚠️ Necesitas actualizar la base de datos para usar WhatsApp.")
        member_count = 0
        if st.button("🛠️ TOCAR AQUÍ PARA HABILITAR WHATSAPP", type="primary", key="fix_members"):
             try:
                force_schema_update(engine)
                st.success("✅ ¡Actualizado! Recargando...")
                session.close(); st.rerun()
             except Exception as e:
                st.error(str(e))

    # Metrics Layout (Contabilidad)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Ingresos", f"${total_income:,.0f}")
    col2.metric("Gastos", f"${total_expenses:,.0f}", delta=-total_expenses, delta_color="inverse")
    col3.metric("Resultado Neto", f"${net_profit:,.0f}")
    col4.metric("Socios", member_count)

    # --- GRÁFICOS Y ANÁLISIS ---
    # 1. Preparar Datos Mensuales con Lógica Estratégica
    monthly_data = {m: {"Income": 0.0, "Expense": 0.0} for m in months_order}
    data_exp_cat = [] # Detalle para gráfico apilado de gastos
    
    # --- PROCESAR INGRESOS (FILTRADOS POR AÑO Y GRUPO) ---
    for t in all_txs:
        m = str(t.month or "").strip().upper()
        if m in monthly_data:
            monthly_data[m]["Income"] += calc_allocated_income(t, selected_group)

    # --- PROCESAR GASTOS (FILTRADOS POR AÑO Y GRUPO) ---
    try:
        for e in all_expenses_filtered:
            if hasattr(e, 'date') and e.date:
                m_idx = e.date.month
                m_str = months_order[m_idx - 1]
            else:
                m_str = "SIN MES"

            allocated_exp = calc_allocated_expense(e, selected_group)
            if m_str in monthly_data and allocated_exp > 0:
                monthly_data[m_str]["Expense"] += allocated_exp
                paid_by_val = getattr(e, 'paid_by', 'AlphaX (Caja)')
                data_exp_cat.append({
                    "month": m_str,
                    "Category": e.category or "General",
                    "Amount": allocated_exp,
                    "Pagado Por": paid_by_val,
                    "Descripción": e.description,
                })
        df_exp = pd.DataFrame(data_exp_cat)
    except Exception as e:
        session.rollback()
        df_exp = pd.DataFrame()
        st.warning(f"⚠️ Error cargando gastos: {e}")
        
    # Construir DataFrames de Resultados para Plotly
    df_rev_grouped = pd.DataFrame({"month": list(monthly_data.keys()), "amount": [d["Income"] for d in monthly_data.values()]})
    df_rev_grouped['month'] = pd.Categorical(df_rev_grouped['month'], categories=months_order, ordered=True)
    
    if not df_exp.empty:
        df_exp['month'] = pd.Categorical(df_exp['month'], categories=months_order, ordered=True)
        # Re-agrupar para validar la base de datos visual
        df_exp_grouped = df_exp.groupby("month", observed=False)["Amount"].sum().reset_index()
        df_exp_cat = df_exp.groupby(["month", "Category"], observed=False)["Amount"].sum().reset_index()
        df_exp_cat = df_exp_cat[df_exp_cat["Amount"] > 0]
    else:
        df_exp_grouped = pd.DataFrame({"month": list(monthly_data.keys()), "Amount": [d["Expense"] for d in monthly_data.values()]})
        df_exp_grouped['month'] = pd.Categorical(df_exp_grouped['month'], categories=months_order, ordered=True)
        df_exp_cat = pd.DataFrame()

    # 3. Preparar Datos de Utilidad Neta
    df_net = pd.merge(df_rev_grouped, df_exp_grouped, on="month", how="outer")
    df_net["amount"] = df_net["amount"].fillna(0)
    df_net["Amount"] = df_net["Amount"].fillna(0)
    df_net["Neto"] = df_net["amount"] - df_net["Amount"]
    df_net["Tipo"] = df_net["Neto"].apply(lambda x: "Ganancia" if x >= 0 else "Pérdida")
    
    # Eliminar meses futuros sin datos para que el gráfico no se vea vacío a la derecha
    # Opcional: Mostrar solo meses con movimientos
    has_movement = (df_net["amount"] > 0) | (df_net["Amount"] > 0) | (df_net["Neto"] != 0)
    # Por ahora dejamos todos los meses como pidió el usuario para ver evolución, o filtramos si vemos que es mejor.
    
    # --- FILA DE GRÁFICOS 1 (Ingresos y Gastos) ---
    col_c1, col_c2 = st.columns(2)
    with col_c1:
        st.markdown("### 📈 Evolución Ingresos")
        fig_rev = px.bar(
            df_rev_grouped, x="month", y="amount", 
            color_discrete_sequence=["#33C1FF"], text_auto='.2s'
        )
        fig_rev.update_traces(hovertemplate='<b>%{x}</b><br>Total Ingresos: <b>$%{y:,.0f}</b><extra></extra>')
        fig_rev.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="white",
            hovermode="closest", dragmode=False,
            hoverlabel=dict(bgcolor="#121212", font_size=13, font_family="Nunito Sans", bordercolor="#00EEFF")
        )
        fig_rev.update_xaxes(fixedrange=True)
        fig_rev.update_yaxes(fixedrange=True)
        st.plotly_chart(fig_rev, use_container_width=True, config={'displayModeBar': False, 'scrollZoom': False, 'doubleClick': False})
        
    with col_c2:
        st.markdown("### 📉 Evolución Gastos (Por Categoría)")
        if not df_exp_cat.empty:
            fig_exp = px.bar(
                df_exp_cat, x="month", y="Amount", color="Category",
                text_auto='.2s', color_discrete_sequence=px.colors.qualitative.Pastel,
                barmode='stack'
            )
            fig_exp.update_traces(hovertemplate='<b>%{x}</b><br>Categoría: %{fullData.name}<br>Gasto: <b>$%{y:,.0f}</b><extra></extra>')
            fig_exp.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="white",
                hovermode="closest", dragmode=False,
                hoverlabel=dict(bgcolor="#121212", font_size=13, font_family="Nunito Sans", bordercolor="#00EEFF")
            )
            fig_exp.update_xaxes(fixedrange=True)
            fig_exp.update_yaxes(fixedrange=True)
            st.plotly_chart(fig_exp, use_container_width=True, config={'displayModeBar': False, 'scrollZoom': False, 'doubleClick': False})
        else:
            st.info("No hay gastos registrados aún.")

    # --- FILA DE GRÁFICOS 2 (Utilidad Neta) ---
    st.markdown("### ⚖️ Utilidad Neta (Ingresos - Gastos)")
    fig_net = px.bar(
        df_net, x="month", y="Neto", text_auto='.2s',
        color="Tipo", color_discrete_map={"Ganancia": "#33C1FF", "Pérdida": "#FF4B4B"}
    )
    fig_net.update_traces(hovertemplate='<b>%{x}</b><br>Resultado: <b>%{customdata[0]}</b><br>Utilidad Neta: <b>$%{y:,.0f}</b><extra></extra>', customdata=df_net[["Tipo"]])
    fig_net.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="white",
        hovermode="closest", dragmode=False,
        hoverlabel=dict(bgcolor="#121212", font_size=13, font_family="Nunito Sans", bordercolor="#00EEFF")
    )
    fig_net.update_xaxes(fixedrange=True)
    fig_net.update_yaxes(fixedrange=True)
    st.plotly_chart(fig_net, use_container_width=True, config={'displayModeBar': False, 'scrollZoom': False, 'doubleClick': False})
    
    # --- TABLA DETALLADA DE GASTOS ---
    if not df_exp.empty:
        with st.expander("📋 Ver Desglose Detallado de Gastos por Mes", expanded=False):
            df_disp = df_exp.copy()
            df_disp['Amount'] = df_disp['Amount'].apply(lambda x: f"${x:,.0f}")
            df_disp.rename(columns={'month': 'Mes', 'Category': 'Categoría', 'Amount': 'Monto'}, inplace=True)
            st.dataframe(df_disp[["Mes", "Categoría", "Descripción", "Monto", "Pagado Por"]], use_container_width=True)
    
    # --- REPORTE DE CIERRE ANUAL (RESUMEN DE TOTALES POR AÑO + EXCEL / CSV) ---
    st.markdown("---")
    st.subheader(f"📑 Reporte de Cierre Anual — Totales de {header_year_txt} ({selected_group})")
    st.caption(
        "Resumen contable consolidado del año con totales de ingresos, gastos, utilidad neta, comparativa año a año "
        "y exportación oficial a Excel (9 hojas) o CSV para tu cierre fiscal."
    )

    rc1, rc2, rc3, rc4 = st.columns(4)
    rc1.metric("💰 Total Ingresos", f"${rep_sum['total_income']:,.0f}", f"Prom. ${rep_sum['avg_monthly_income']:,.0f}/mes")
    rc2.metric("📉 Total Gastos", f"${rep_sum['total_expenses']:,.0f}")
    rc3.metric("⚖️ Utilidad Neta", f"${rep_sum['net_profit']:,.0f}", f"Margen {rep_sum['margin_pct']:.1f}%")
    rc4.metric(
        "🏆 Mejor Mes / Socios",
        rep_sum["best_month"],
        f"{rep_sum['unique_paying_members']} socios · {rep_sum['total_payments']} pagos",
    )

    tab_yr_mes, tab_yr_comp, tab_yr_det = st.tabs([
        f"📅 Cierre Mes a Mes ({header_year_txt})",
        "📊 Comparativa Año a Año",
        "👥 Por Grupo, Cuenta y Deportista",
    ])

    with tab_yr_mes:
        monthly_disp_rows = []
        for r in annual_report["monthly_rows"]:
            monthly_disp_rows.append({
                "Mes": r["Mes"],
                "Ingresos": f"${r['Ingresos']:,.0f}",
                "Gastos": f"${r['Gastos']:,.0f}",
                "Utilidad Neta": f"${r['Utilidad Neta']:,.0f}",
                "Acumulado Neto": f"${r['Acumulado Neto']:,.0f}",
                "Pagos ($>0)": r["Pagos ($>0)"],
                "Socios Pagaron": r["Socios Pagaron"],
            })
        monthly_disp_rows.append({
            "Mes": "🏁 TOTAL ANUAL",
            "Ingresos": f"${rep_sum['total_income']:,.0f}",
            "Gastos": f"${rep_sum['total_expenses']:,.0f}",
            "Utilidad Neta": f"${rep_sum['net_profit']:,.0f}",
            "Acumulado Neto": f"${rep_sum['net_profit']:,.0f}",
            "Pagos ($>0)": rep_sum["total_payments"],
            "Socios Pagaron": rep_sum["unique_paying_members"],
        })
        st.dataframe(pd.DataFrame(monthly_disp_rows), use_container_width=True, hide_index=True)

    with tab_yr_comp:
        if yearly_comp_rows:
            comp_disp = [
                {
                    "Año": str(r["Año"]),
                    "Total Ingresos": f"${r['Ingresos']:,.0f}",
                    "Total Gastos": f"${r['Gastos']:,.0f}",
                    "Utilidad Neta": f"${r['Utilidad Neta']:,.0f}",
                    "Margen (%)": f"{r['Margen (%)']:.1f}%",
                    "Prom. Mensual": f"${r['Prom. Mensual']:,.0f}",
                    "Meses Activos": r["Meses Activos"],
                    "Pagos": r["Pagos ($>0)"],
                    "Socios Únicos": r["Socios Únicos"],
                }
                for r in yearly_comp_rows
            ]
            st.dataframe(pd.DataFrame(comp_disp), use_container_width=True, hide_index=True)

            if len(yearly_comp_rows) >= 2:
                df_comp_plot = pd.DataFrame(yearly_comp_rows)
                df_comp_plot["Año"] = df_comp_plot["Año"].astype(str)
                fig_yr = px.bar(
                    df_comp_plot.melt(id_vars=["Año"], value_vars=["Ingresos", "Gastos", "Utilidad Neta"], var_name="Concepto", value_name="Monto"),
                    x="Año", y="Monto", color="Concepto", barmode="group", text_auto=".2s",
                    color_discrete_map={"Ingresos": "#00EEFF", "Gastos": "#FF5252", "Utilidad Neta": "#00FF88"},
                )
                fig_yr.update_layout(
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="white",
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(fig_yr, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("Aún no hay movimientos registrados para comparar años.")

    with tab_yr_det:
        cd1, cd2 = st.columns(2)
        with cd1:
            st.markdown("##### 👥 Ingresos por Grupo")
            if annual_report["group_rows"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Grupo": r["Grupo"],
                            "Ingresos": f"${r['Ingresos']:,.0f}",
                            "% del Año": f"{r['% del Total']:.1f}%",
                            "Pagos": r["Pagos ($>0)"],
                            "Socios": r["Socios Únicos"],
                        }
                        for r in annual_report["group_rows"]
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("Sin ingresos en este periodo.")

            st.markdown("##### 🏦 Ingresos por Cuenta Destino")
            if annual_report["account_rows"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Cuenta": r["Cuenta Destino"],
                            "Total Recibido": f"${r['Total Recibido']:,.0f}",
                            "% del Año": f"{r['% del Total']:.1f}%",
                        }
                        for r in annual_report["account_rows"]
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("Sin cuentas registradas en este periodo.")

        with cd2:
            st.markdown("##### 📉 Gastos por Categoría")
            if annual_report["exp_cat_rows"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Categoría": r["Categoría"],
                            "Total Gastos": f"${r['Total Gastos']:,.0f}",
                            "% del Año": f"{r['% del Total']:.1f}%",
                            "Movs.": r["Movimientos"],
                        }
                        for r in annual_report["exp_cat_rows"]
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("Sin gastos en este periodo.")

            st.markdown("##### 🏅 Total Aportado por Deportista en el Año")
            if annual_report["member_rows"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Socio": r["Socio"],
                            "Grupo": r["Grupo"],
                            "Meses Cubiertos": r["Meses Cubiertos"],
                            "Total Aportado": f"${r['Total Aportado']:,.0f}",
                        }
                        for r in annual_report["member_rows"]
                    ]),
                    use_container_width=True,
                    hide_index=True,
                    height=260,
                )
            else:
                st.caption("Sin aportes de socios en este periodo.")

    # Botones de descarga del reporte anual (Excel multi-hoja + CSV)
    c_dl1, c_dl2 = st.columns(2)
    safe_yr_slug = str(selected_year) if selected_year is not None else "historico"
    safe_grp_slug = selected_group.lower().replace(" ", "_")
    with c_dl1:
        try:
            xlsx_bytes = export_annual_report_excel(annual_report, yearly_comp_rows)
            st.download_button(
                f"📥 Descargar Reporte Anual Completo {header_year_txt} (Excel .xlsx)",
                data=xlsx_bytes,
                file_name=f"AlphaX_Cierre_Anual_{safe_yr_slug}_{safe_grp_slug}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True,
                key=f"dl_annual_xlsx_{safe_yr_slug}_{safe_grp_slug}",
            )
        except Exception as _x_err:
            st.warning(f"No se pudo generar el Excel: {_x_err}")
    with c_dl2:
        csv_monthly_bytes = pd.DataFrame(annual_report["monthly_rows"]).to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            f"⬇️ Descargar Resumen Mensual {header_year_txt} (CSV)",
            data=csv_monthly_bytes,
            file_name=f"AlphaX_Resumen_Mensual_{safe_yr_slug}_{safe_grp_slug}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"dl_annual_csv_{safe_yr_slug}_{safe_grp_slug}",
        )

    # --- DEUDORES / PENDIENTES ---
    st.markdown("---")
    debtor_year = selected_year if selected_year is not None else today_col.year
    months_list = list(_FIN_MONTHS)
    default_m_idx = (today_col.month - 1) if debtor_year == today_col.year else 0
    col_deb_h1, col_deb_h2 = st.columns([2.2, 1])
    with col_deb_h1:
        st.subheader(f"⚠️ Pendientes de Pago ({debtor_year})")
    with col_deb_h2:
        current_month_name = st.selectbox(
            "Mes a revisar:",
            months_list,
            index=default_m_idx,
            key=f"dash_debtor_month_{debtor_year}",
        )
    current_month_index = months_list.index(current_month_name)
    current_year = debtor_year

    # Alert Logic (solo para el mes calendario actual)
    current_day = today_col.day
    if debtor_year == today_col.year and current_month_index == (today_col.month - 1):
        if current_day > 10:
            st.error(f"🚨 **Alerta de Cobro**: Estamos a día {current_day}. Verifica los pendientes abajo.")
        elif current_day > 5:
            st.warning(f"Estamos a día {current_day}. Recuerda enviar cobros pronto.")

    # Query Debtors (unificado con billing_alerts para consistencia total)
    try:
        _ba_res = _get_billing_alerts()
        _res_summary = _ba_res.get_monthly_pending_summary(
            session,
            year=int(current_year),
            selected_group=selected_group,
            today=today_col,
        )
        _res_m_entry = _res_summary["by_month"][current_month_name]
        pending_members = _res_m_entry["pending_members"]

        col_d1, col_d2 = st.columns([1, 3])
        col_d1.metric("Pendientes", len(pending_members), delta_color="inverse")

        with col_d2:
            if pending_members:
                with st.expander(f":black[Ver Lista de {len(pending_members)} Deudores ({current_month_name} {current_year})]", expanded=True):
                    dept_data = []
                    _wa_m_lbl = current_month_name if int(current_year) == today_col.year else f"{current_month_name} {current_year}"
                    for p_it in pending_members:
                        wa_link = _ba_res.build_whatsapp_cobro_url(
                            member_name=p_it["name"],
                            phone=p_it.get("phone"),
                            month_text=_wa_m_lbl,
                            is_overdue=bool(_res_m_entry["is_past"]),
                        )
                        dept_data.append({"Nombre": p_it["name"], "WhatsApp": wa_link})
                        
                    df_dept = pd.DataFrame(dept_data)
                    
                    st.dataframe(
                        df_dept,
                        column_config={
                            "WhatsApp": st.column_config.LinkColumn(
                                "Acción (WhatsApp)",
                                help="Click para abrir WhatsApp Web",
                                validate="^https://.*",
                                display_text="📲 Enviar Cobro"
                            ),
                            "Nombre": st.column_config.TextColumn(
                                "Socio Pendiente",
                                width="large" # Force wider name column
                            )
                        },
                        hide_index=True,
                        use_container_width=True # FIX: Expands to full width
                    )
            else:
                 st.success("¡Nadie debe nada! 🎉")
                 
    except Exception as e:
        session.rollback()
        st.error(f"⚠️ Error cargando deudores: {e}")
        st.info("👉 Ve a 'Configuración' -> 'ACTUALIZAR DB'.")
        
    session.close()

# --- PAGE: SOCIOS ---
elif page == "Socios":
    st.header("👥 Gestión de Socios")
    session = SessionLocal()

    # Enlaces de la App para Atletas (General, Directo y QR)
    render_athlete_links_box(title="📲 Enlaces de Acceso para Atletas (General, Directo y QR)", expanded=False, key_prefix="socios_links")

    # Months list for dropdowns
    months_order = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", 
                    "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]

    # 1. Add New Member
    with st.expander("➕ Registrar Nuevo Atleta"):
        with st.form("new_member"):
            c1, c2 = st.columns(2)
            new_name = c1.text_input("Nombre Completo")
            new_phone = c1.text_input("Teléfono (Ej: 57300...)", placeholder="573001234567")
            
            new_group = c2.selectbox("Grupo", ["Carlos", "Aprendizaje", "Nuevo..."])
            new_start_month = c2.selectbox("Mes de Inicio (Inscripción)", months_order)
            
            submit_member = st.form_submit_button("Guardar Atleta")
            
            if submit_member and new_name:
                # Check duplicate
                exists = session.query(Member).filter(Member.name == new_name.upper()).first()
                if exists:
                    st.error("Ya existe un atleta con este nombre.")
                else:
                    m = Member(name=new_name.upper(), group=new_group, phone=new_phone, start_month=new_start_month, active=True)
                    session.add(m)
                    session.commit()
                    st.success(f"Atleta {new_name} creado exitosamente. Obligaciones inician en {new_start_month}.")
                    session.close(); st.rerun()

    st.markdown("---")
    
    # 2. Manage Members (Edit Status)
    st.subheader("Directorio de Atletas")
    search = st.text_input("Buscar socio...", "")
    
    query = session.query(Member)
    if search:
        query = query.filter(Member.name.ilike(f"%{search}%"))
        
    members_list = query.order_by(Member.name).all()
    
    if members_list:
        # Prepare data with Visual Status
        data = {
            "ID": [m.id for m in members_list],
            "Estado Visual": ["✅ Activo" if m.active else "❌ Inactivo" for m in members_list], # NEW
            "Nombre": [m.name for m in members_list],
            "Teléfono": [m.phone for m in members_list],
            "Grupo": [m.group for m in members_list],
            "Mes Inicio": [getattr(m, 'start_month', 'ENERO') for m in members_list],
            "Activo": [m.active for m in members_list] # Keep for editing
        }
        df_members = pd.DataFrame(data)
        
        # --- EDITOR ---
        st.markdown("### ✏️ Editor de Datos")
        st.caption("Agrega los teléfonos aquí para activar WhatsApp directo.")
        
        existing_groups = [r[0] for r in session.query(Member.group).distinct().all() if r[0]] 
        
        edited_df = st.data_editor(
            df_members,
            column_config={
                "ID": st.column_config.NumberColumn(disabled=True),
                "Estado Visual": st.column_config.TextColumn("Estado", disabled=True), # Read-only Visual
                "Nombre": st.column_config.TextColumn(disabled=True),
                "Teléfono": st.column_config.TextColumn("WhatsApp (Ej: 57...)", required=False),
                "Grupo": st.column_config.SelectboxColumn("Grupo", options=existing_groups, required=True),
                "Mes Inicio": st.column_config.SelectboxColumn("Inicio (Cobros)", options=months_order, required=True),
                "Activo": st.column_config.CheckboxColumn("¿Activo?", help="Desmarcar para inhabilitar")
            },
            hide_index=True,
            use_container_width=True,
            key="member_editor_main"
        )
        
        _soc_react_notice = st.session_state.pop("socios_reactivated_notice", None)
        if _soc_react_notice:
            st.success(_soc_react_notice)

        if st.button("Guardar Cambios en Directorio"):
            _ba_soc = _get_billing_alerts()
            from annual_finance_report import colombia_today as _soc_today
            _today_soc = _soc_today()
            reactivated_notes = []
            # Update loop
            for index, row in edited_df.iterrows():
                m_id = row["ID"]
                m_active = bool(row["Activo"])
                m_group = row["Grupo"]
                m_phone = row["Teléfono"]
                m_start_month = row["Mes Inicio"]
                
                # Fetch and update
                m_obj = session.query(Member).filter(Member.id == m_id).first()
                if m_obj:
                    was_inactive = (not bool(m_obj.active)) and m_active
                    old_start = getattr(m_obj, 'start_month', 'ENERO')
                    # Update if changed
                    if (m_obj.active != m_active) or (m_obj.group != m_group) or (m_obj.phone != m_phone) or (old_start != m_start_month):
                        m_obj.active = m_active
                        m_obj.group = m_group
                        m_obj.phone = m_phone
                        m_obj.start_month = m_start_month
                        if was_inactive:
                            waived_m = _ba_soc.waive_past_unpaid_months_for_member(
                                session,
                                m_obj,
                                today=_today_soc,
                                reason="Suspendido (reactivado)",
                            )
                            if waived_m:
                                reactivated_notes.append(
                                    f"**{m_obj.name}** (exonerados meses previos: {_ba_soc.format_months_spanish(waived_m)})"
                                )
            
            session.commit()
            st.cache_data.clear()
            if reactivated_notes:
                st.session_state["socios_reactivated_notice"] = (
                    "✅ Cambios guardados. Al reactivar servicio se marcaron como **Suspendido (no cobrar)** "
                    "los meses anteriores no pagados de: " + "; ".join(reactivated_notes) + "."
                )
            else:
                st.session_state["socios_reactivated_notice"] = "✅ Cambios actualizados correctamente."
            session.close(); st.rerun()
            
        st.markdown("---")
        st.subheader("🔑 Gestionar / Restablecer Acceso de Atleta (App)")
        st.markdown(
            "Aquí aparecen **todos los deportistas del club** (tengan o no cuenta creada todavía). "
            "Puedes asignarles un correo y contraseña temporal al instante o eliminar su acceso para que se registren de nuevo."
        )
        
        try:
            import hashlib as _hl
            from database import AthleteUser
            all_club_members = session.query(Member).order_by(Member.active.desc(), Member.name.asc()).all()
            registered_users = session.query(AthleteUser).all()
            users_by_name = {u.athlete_name: u for u in registered_users}

            if all_club_members:
                acc_options = {}
                for m_acc in all_club_members:
                    u_acc = users_by_name.get(m_acc.name)
                    if not m_acc.active:
                        status_tag = f"🔒 Inactivo" + (f" · cuenta: {u_acc.email}" if u_acc else "")
                    elif u_acc:
                        status_tag = f"✅ Con cuenta App ({u_acc.email})"
                    else:
                        crm_em = getattr(m_acc, "email", None)
                        status_tag = f"⚪ Sin cuenta App aún" + (f" · CRM: {crm_em}" if crm_em else "")
                    acc_options[f"{m_acc.name} — {status_tag}"] = (m_acc, u_acc)

                sel_acc_lbl = st.selectbox(
                    "Selecciona al deportista:",
                    ["-- Seleccionar --"] + list(acc_options.keys()),
                    key="admin_reset_athlete_sel",
                )
                if sel_acc_lbl != "-- Seleccionar --":
                    sel_m_acc, sel_u_acc = acc_options[sel_acc_lbl]
                    default_em = (
                        (sel_u_acc.email if (sel_u_acc and sel_u_acc.email) else None)
                        or getattr(sel_m_acc, "email", None)
                        or ""
                    )
                    if not sel_m_acc.active:
                        st.warning(f"⚠️ **{sel_m_acc.name}** está marcado como **INACTIVO** en el CRM. Aunque le crees contraseña, la App bloqueará su ingreso hasta que lo actives en la tabla de arriba.")

                    c_adm1, c_adm2 = st.columns(2)
                    with c_adm1:
                        adm_new_email = st.text_input(
                            "📧 Correo de acceso a la App:",
                            value=default_em,
                            placeholder="correo@ejemplo.com",
                            key=f"adm_rst_email_{sel_m_acc.id}",
                        )
                    with c_adm2:
                        adm_new_pass = st.text_input(
                            "🔑 Nueva contraseña temporal (mín. 6 caracteres):",
                            placeholder="Ej. AlphaX2026",
                            key=f"adm_rst_pass_{sel_m_acc.id}",
                        )

                    c_btn1, c_btn2 = st.columns([1.4, 1])
                    with c_btn1:
                        if st.button("💾 Guardar / Restablecer Correo y Contraseña", type="primary", use_container_width=True, key=f"adm_save_acc_{sel_m_acc.id}"):
                            em_clean = (adm_new_email or "").strip().lower()
                            pw_clean = (adm_new_pass or "").strip()
                            if not em_clean or "@" not in em_clean:
                                st.error("Ingresa un correo electrónico válido.")
                            elif len(pw_clean) < 6:
                                st.error("La contraseña debe tener al menos 6 caracteres.")
                            else:
                                # Verificar que el correo no esté usado por otro deportista
                                clash = session.query(AthleteUser).filter(AthleteUser.email == em_clean).first()
                                if clash and clash.athlete_name != sel_m_acc.name:
                                    st.error(f"Ese correo ya está asignado a **{clash.athlete_name}**.")
                                else:
                                    pw_hash = hash_password_secure(pw_clean)
                                    if sel_u_acc:
                                        sel_u_acc.email = em_clean
                                        sel_u_acc.password_hash = pw_hash
                                        sel_u_acc.reset_code_hash = None
                                        sel_u_acc.reset_code_expires = None
                                        sel_u_acc.reset_attempts = 0
                                    else:
                                        session.add(AthleteUser(
                                            email=em_clean,
                                            password_hash=pw_hash,
                                            athlete_name=sel_m_acc.name,
                                        ))
                                    sel_m_acc.email = em_clean
                                    session.commit()
                                    st.success(f"✅ Acceso listo para **{sel_m_acc.name}** (`{em_clean}`). Ya puede iniciar sesión con la nueva contraseña.")
                                    session.close()
                                    st.rerun()
                    with c_btn2:
                        if sel_u_acc:
                            if st.button("🗑️ Eliminar Acceso (Crear de cero)", use_container_width=True, key=f"adm_del_acc_{sel_m_acc.id}"):
                                session.delete(sel_u_acc)
                                session.commit()
                                st.success(f"Acceso de **{sel_m_acc.name}** eliminado. Ahora puede ir a la app y 'Crear Cuenta' de nuevo.")
                                session.close()
                                st.rerun()
                        else:
                            st.caption("Aún no tiene cuenta App creada; usa el botón de la izquierda para creársela directo.")
            else:
                st.info("No hay deportistas registrados en el CRM todavía.")
        except Exception as e:
            st.error(f"Error cargando usuarios: {e}")
            
    else:
        st.info("No se encontraron socios.")
        
    session.close()

# --- PAGE: CONTABILIDAD · PAGOS Y MENSUALIDADES ---
elif page == "Contabilidad" and _active_cont_subtab == "pagos":
    import html as _html_pay
    _ba_pay = _get_billing_alerts()
    from annual_finance_report import MONTHS_ORDER as _PAY_MONTHS, colombia_today as _pay_today

    session = SessionLocal()
    today_pay = _pay_today()
    now_yr_pay = today_pay.year
    pay_year_options = list(range(min(2025, now_yr_pay - 1), max(2030, now_yr_pay + 4) + 1))
    if "pay_selected_year" not in st.session_state or st.session_state["pay_selected_year"] not in pay_year_options:
        st.session_state["pay_selected_year"] = now_yr_pay

    def _jump_pay_year(target_yr: int):
        st.session_state["pay_selected_year"] = target_yr

    # --- 1. RECORDATORIO EN ROJO AL PRINCIPIO: DEUDORES DE MESES ANTERIORES (NO MES ACTUAL) ---
    _w_msg_pay = st.session_state.pop("billing_waive_notice", None)
    if _w_msg_pay:
        st.success(_w_msg_pay)
    _w_err_pay = st.session_state.pop("billing_waive_error", None)
    if _w_err_pay:
        st.error(_w_err_pay)

    past_due_by_mid = {}
    try:
        past_due_pagos = _ba_pay.get_past_due_members(session, today=today_pay)
        for _pd_it in past_due_pagos:
            past_due_by_mid[int(_pd_it["member_id"])] = _pd_it
        _ba_pay.render_past_due_red_banner(
            past_due_items=past_due_pagos,
            today=today_pay,
            on_quick_pay=_open_quick_payment,
            on_waive_overdue=_waive_member_months_cb,
            key_prefix="pagos_top_overdue",
            show_empty_ok=True,
        )
    except Exception as _e_ov_pay:
        session.rollback()
        st.caption(f"Nota: No se pudo verificar cartera de meses anteriores ({_e_ov_pay})")

    st.header("💰 Registrar Pago")

    _prefill_notice = st.session_state.pop("pay_prefill_notice", None)
    if _prefill_notice:
        st.info(f"⚡ Formulario precargado para: **{_prefill_notice}** — verifica el monto y haz clic en **Registrar Transacción**.")

    col1, col2 = st.columns(2)
    
    months_list = list(_PAY_MONTHS)
    
    members = session.query(Member).filter(Member.active == True).order_by(Member.name).all()
    member_names = ["+ Agregar Nuevo Socio..."] + [m.name for m in members]
    if "pay_sel_member" in st.session_state and st.session_state["pay_sel_member"] not in member_names:
        st.session_state["pay_sel_member"] = member_names[0]
    
    with col1:
        selected_member_ui = st.selectbox("Seleccionar Socio", member_names, key="pay_sel_member")
        selected_pay_year = st.selectbox(
            "📅 Año del Pago:",
            pay_year_options,
            key="pay_selected_year",
        )
        
        new_member_group = None
        new_member_start_month = "ENERO"
        mem_obj_temp = None
        last_amount = None
        paid_months = []
        member_start_idx = 0
        
        if selected_member_ui == "+ Agregar Nuevo Socio...":
            final_member_name = st.text_input("Escribe el nombre del nuevo deportista:").strip().upper()
            new_member_group = st.selectbox("Grupo al que ingresa:", ["Carlos", "Aprendizaje"])
            new_member_start_month = st.selectbox("Mes de Inicio (Inscripción):", months_list)
            if new_member_start_month in months_list:
                member_start_idx = months_list.index(new_member_start_month)
        else:
            final_member_name = selected_member_ui
            mem_obj_temp = next((m for m in members if m.name == final_member_name), None)
            if mem_obj_temp:
                # Buscar el último pago registrado con monto > 0 (tarifa real que pagó el mes anterior)
                last_tx = (
                    session.query(Transaction)
                    .filter(
                        Transaction.member_id == mem_obj_temp.id,
                        Transaction.status == 'PAID',
                        Transaction.amount > 0
                    )
                    .order_by(Transaction.id.desc())
                    .first()
                )
                if last_tx and last_tx.amount:
                    last_amount = int(last_tx.amount)

                # Solo restringir por mes de inscripción en 2026; a partir de 2027 todos los socios activos pueden pagar desde ENERO
                if selected_pay_year <= 2026:
                    m_start = getattr(mem_obj_temp, 'start_month', 'ENERO')
                    if m_start in months_list:
                        member_start_idx = months_list.index(m_start)
                else:
                    member_start_idx = 0
                    
                paid_txs = (
                    session.query(Transaction.month)
                    .filter(
                        Transaction.member_id == mem_obj_temp.id,
                        Transaction.year == selected_pay_year,
                        Transaction.status.in_(('PAID', 'WAIVED'))
                    )
                    .all()
                )
                paid_months = [str(m[0]).strip().upper() for m in paid_txs if m[0]]
    
    with col2:
        ath_key = str(mem_obj_temp.id) if mem_obj_temp else "nuevo"
        if last_amount is not None:
            opcion_anterior = f"${last_amount:,.0f} (Monto Mes Anterior)"
            opciones_monto = [opcion_anterior, "Otro Monto..."]
            amount_sel = st.selectbox("Monto", opciones_monto, key=f"sel_monto_{ath_key}")
            if amount_sel == "Otro Monto...":
                amount = st.number_input("Monto Manual ($)", min_value=0, step=1000, value=0, key=f"num_monto_{ath_key}")
            else:
                amount = last_amount
        else:
            opciones_monto = ["Otro Monto..."]
            st.selectbox("Monto", opciones_monto, key=f"sel_monto_{ath_key}")
            amount = st.number_input("Monto Manual ($)", min_value=0, step=1000, value=0, key=f"num_monto_{ath_key}")
    
    col3, col4 = st.columns(2)
    with col3:
        valid_months = months_list[member_start_idx:]
        available_months = [m for m in valid_months if m not in paid_months]
        
        if not available_months:
            st.info(f"✅ Este socio ya completó todos sus pagos de **{selected_pay_year}**.")
            next_y = selected_pay_year + 1
            if next_y in pay_year_options:
                st.button(
                    f"➡️ Cambiar a Año {next_y} para registrar nuevos pagos",
                    key=f"btn_jump_yr_{ath_key}_{next_y}",
                    on_click=_jump_pay_year,
                    args=(next_y,),
                    use_container_width=True,
                )
            start_month = None
        else:
            _m_widget_key = f"pay_start_month_{ath_key}_{selected_pay_year}"
            if _m_widget_key in st.session_state and st.session_state[_m_widget_key] not in available_months:
                del st.session_state[_m_widget_key]
            start_month = st.selectbox(
                f"Mes de Inicio ({selected_pay_year} · Disponibles)",
                available_months,
                key=_m_widget_key,
            )
        
    with col4:
        # Payment Type / Frequency
        package_type = st.selectbox("Tipo de Pago", ["Mensual", "Trimestral (3 Meses)", "Semestral (6 Meses)", "Anual (12 Meses)"])
        
    c5, c6 = st.columns(2)
    with c5:
        # Status is mostly PAID for packages, but let's keep it flexible
        status = st.selectbox("Estado", ["PAID", "PENDING"])
    with c6:
        # Bank Account routing
        received_by = st.selectbox("Cuenta Destino (Ingresó a)", ["Carlos"])
        
    if st.button("Registrar Transacción", type="primary"):
        if not final_member_name:
            st.error("Por favor selecciona o ingresa el nombre del socio.")
        elif not start_month:
            st.error(f"No hay meses disponibles en {selected_pay_year}. Cambia al año {selected_pay_year + 1} para registrar el pago.")
        elif amount <= 0 and status == 'PAID':
            st.warning("⚠️ Ingresa un valor en 'Monto Manual' mayor a $0 (actualmente está en $0).")
        else:
            mem_obj = mem_obj_temp
            if not mem_obj:
                mem_obj = session.query(Member).filter(Member.name == final_member_name).first()
            if not mem_obj:
                mem_obj = Member(name=final_member_name, group=new_member_group, active=True, phone="", start_month=new_member_start_month)
                session.add(mem_obj)
                session.commit()
                session.refresh(mem_obj)
            
            # Determine Duration
            duration = 1
            if "Trimestral" in package_type: duration = 3
            elif "Semestral" in package_type: duration = 6
            elif "Anual" in package_type: duration = 12
            
            # Start Index & Selected Year (supports 2026, 2027, 2028... and crossing Dec -> Jan)
            start_idx = months_list.index(start_month)
            start_year = int(selected_pay_year)
            created_periods = []
            
            for i in range(duration):
                current_month_idx = (start_idx + i) % 12
                year_offset = (start_idx + i) // 12
                current_year = start_year + year_offset
                current_month_name = months_list[current_month_idx]
                
                # First month gets full amount (Cash Basis); subsequent package months $0 marked PAID
                current_amount = amount if i == 0 else 0
                
                new_tx = Transaction(
                    member_id=mem_obj.id,
                    month=current_month_name,
                    year=current_year,
                    amount=current_amount,
                    status=status,
                    period=f"{current_year}-{current_month_name[:3]}",
                    received_by=received_by if i == 0 else "" # Solo la cuota 1 trae la plata real al banco
                )
                session.add(new_tx)
                created_periods.append(f"{current_month_name[:3]} {current_year}")
            
            session.commit()
            st.cache_data.clear() # Invalida cache para que se actualicen Dashboard y Socios
            if duration > 1:
                st.success(f"¡Paquete registrado ({', '.join(created_periods)})! Mes 1: ${amount:,.0f}, Resto: $0 cubierto.")
            else:
                st.success(f"¡Pago de {start_month} {start_year} registrado exitosamente (${amount:,.0f})!")
            import time
            time.sleep(0.5)
            session.close()
            st.rerun()

    # --- 2. PENDIENTES DE PAGO POR MES (CONTROL MENSUAL EN LA MISMA PESTAÑA) ---
    st.markdown("---")
    st.subheader("📋 Pendientes de Pago por Mes")
    st.caption(
        "Control directo de mensualidades pendientes mes a mes (por defecto muestra el mes actual). "
        "Envía recordatorio por WhatsApp o carga el pago en 1 clic al formulario de arriba."
    )

    try:
        _pend_groups_opts = ["Todos"] + sorted(
            {str(m.group) for m in members if getattr(m, "group", None)}
        )
        _pend_yr_opts = list(range(min(2026, now_yr_pay), max(2030, now_yr_pay + 2) + 1))
        if "pay_pend_year" not in st.session_state or st.session_state["pay_pend_year"] not in _pend_yr_opts:
            st.session_state["pay_pend_year"] = now_yr_pay

        fp1, fp2, fp3 = st.columns([1.0, 1.4, 1.3])
        with fp1:
            pend_year = st.selectbox("📅 Año:", _pend_yr_opts, key="pay_pend_year")
        with fp2:
            _def_pend_m_idx = (today_pay.month - 1) if pend_year == today_pay.year else 0
            _pend_m_key = f"pay_pend_month_{pend_year}"
            if _pend_m_key not in st.session_state or st.session_state[_pend_m_key] not in months_list:
                st.session_state[_pend_m_key] = months_list[_def_pend_m_idx]
            pend_month = st.selectbox("🗓️ Mes a revisar:", months_list, key=_pend_m_key)
        with fp3:
            pend_group = st.selectbox("👥 Grupo:", _pend_groups_opts, key="pay_pend_group")

        monthly_summary = _ba_pay.get_monthly_pending_summary(
            session,
            year=int(pend_year),
            selected_group=pend_group,
            today=today_pay,
        )

        # Franja visual de los 12 meses del año (rojo = pasado con deuda, ámbar = mes actual con pendientes, verde = al día)
        _tiles_html_parts = []
        for _me in monthly_summary["months"]:
            _m_nm = _me["month"]
            _p_cnt = int(_me["pending_count"])
            _is_sel = (_m_nm == pend_month)
            if _me["is_past"]:
                if _p_cnt > 0:
                    _bg = "rgba(220,38,38,0.22)"
                    _bd = "#00EEFF" if _is_sel else "#FF4B4B"
                    _txt_c = "#FCA5A5"
                    _sub = f"🔴 {_p_cnt} pend."
                else:
                    _bg = "rgba(0,255,136,0.10)"
                    _bd = "#00EEFF" if _is_sel else "rgba(0,255,136,0.40)"
                    _txt_c = "#00FF88"
                    _sub = "✅ Al día"
            elif _me["is_current"]:
                if _p_cnt > 0:
                    _bg = "rgba(245,158,11,0.20)"
                    _bd = "#00EEFF" if _is_sel else "#F59E0B"
                    _txt_c = "#FCD34D"
                    _sub = f"⏳ {_p_cnt} pend."
                else:
                    _bg = "rgba(0,255,136,0.14)"
                    _bd = "#00EEFF" if _is_sel else "#00FF88"
                    _txt_c = "#00FF88"
                    _sub = "✅ Al día"
            else:
                _bg = "rgba(148,163,184,0.08)"
                _bd = "#00EEFF" if _is_sel else "rgba(148,163,184,0.25)"
                _txt_c = "#94A3B8"
                _sub = f"{_p_cnt} pend." if _p_cnt > 0 else "✅ 0"

            _shadow = "box-shadow:0 0 0 2px rgba(0,238,255,0.35);" if _is_sel else ""
            _tag_cur = " · HOY" if _me["is_current"] else ""
            _tiles_html_parts.append(
                f"<div style='background:{_bg}; border:1.5px solid {_bd}; border-radius:9px; "
                f"padding:6px 5px; text-align:center; {_shadow}'>"
                f"<div style='color:#E2E8F0 !important; font-weight:800; font-size:0.74rem;'>"
                f"{_m_nm[:3]}{_tag_cur}</div>"
                f"<div style='color:{_txt_c} !important; font-weight:800; font-size:0.72rem; margin-top:2px;'>"
                f"{_sub}</div>"
                f"</div>"
            )
        st.markdown(
            "<div style='display:grid; grid-template-columns:repeat(auto-fit, minmax(92px, 1fr)); gap:6px; margin:6px 0 12px 0;'>"
            + "".join(_tiles_html_parts)
            + "</div>",
            unsafe_allow_html=True,
        )

        sel_m_info = monthly_summary["by_month"][pend_month]
        sel_pending_list = sel_m_info["pending_members"]

        km1, km2, km3 = st.columns(3)
        km1.metric(
            f"⏳ Pendientes ({pend_month})",
            sel_m_info["pending_count"],
            delta_color="inverse" if sel_m_info["pending_count"] > 0 else "normal",
        )
        km2.metric(
            f"✅ Pagados ({pend_month})",
            f"{sel_m_info['paid_count']} / {sel_m_info['obligated_count']}",
        )
        km3.metric("📊 Cumplimiento", f"{sel_m_info['compliance_pct']:.1f}%")
        if sel_m_info.get("waived_count", 0) > 0:
            _w_c = int(sel_m_info["waived_count"])
            st.caption(f"⏸️ {_w_c} deportista{'s' if _w_c != 1 else ''} con servicio suspendido/pausado en **{pend_month} {pend_year}** (excluido del cobro).")

        # Alerta según día del mes (solo cuando se revisa el mes calendario actual con pendientes)
        if sel_m_info["is_current"] and sel_pending_list:
            if today_pay.day > 10:
                st.error(f"🚨 **Alerta de Cobro ({pend_month}):** Estamos a día {today_pay.day} y hay **{len(sel_pending_list)}** pendientes del mes actual.")
            elif today_pay.day > 5:
                st.warning(f"⏳ Estamos a día {today_pay.day}. Recuerda enviar los recordatorios de **{pend_month}**.")
        elif sel_m_info["is_past"] and sel_pending_list:
            st.error(f"🔴 **Mes Anterior Vencido ({pend_month} {pend_year}):** Hay **{len(sel_pending_list)}** deportista(s) aún pendientes de pago en este mes.")

        if sel_pending_list:
            _pend_search = ""
            if len(sel_pending_list) > 5:
                _pend_search = st.text_input(
                    "🔎 Filtrar pendiente por nombre:",
                    "",
                    key=f"pay_pend_search_{pend_year}_{pend_month}",
                    placeholder="Escribe el nombre del deportista...",
                ).strip().upper()

            filtered_pending = [
                it for it in sel_pending_list
                if (not _pend_search or _pend_search in str(it["name"]).upper())
            ]

            if not filtered_pending:
                st.info("No hay pendientes que coincidan con ese filtro.")
            else:
                ph1, ph2, ph3, ph4, ph5 = st.columns([2.2, 1.75, 1.0, 1.2, 1.15])
                ph1.markdown("**👤 Deportista Pendiente**")
                ph2.markdown("**📌 Estado**")
                ph3.markdown("**📲 Cobro**")
                ph4.markdown("**💳 Pagar**")
                ph5.markdown("**⏸️ Pausa**")
                st.markdown("<hr style='margin:4px 0 8px 0; border-color:rgba(0,238,255,0.28);'>", unsafe_allow_html=True)

                for idx_p, p_item in enumerate(filtered_pending):
                    p_name = str(p_item["name"])
                    p_grp = str(p_item["group"])
                    p_id = int(p_item["member_id"])
                    p_amt = p_item.get("last_amount")
                    p_amt_txt = f" · Ref: ${p_amt:,.0f}" if p_amt else ""

                    # Verificar si además debe meses anteriores (para visibilidad total)
                    extra_ov = past_due_by_mid.get(p_id)
                    extra_ov_html = ""
                    if extra_ov and not sel_m_info["is_past"]:
                        ov_lbls = [x["label"] for x in extra_ov["overdue_months"]]
                        extra_ov_html = (
                            f"<br><span style='color:#FF4B4B !important; font-weight:800; font-size:0.72rem;'>"
                            f"🔴 También debe mes(es) anterior(es): {_html_pay.escape(_ba_pay.format_months_spanish(ov_lbls))}</span>"
                        )

                    if sel_m_info["is_past"]:
                        st_badge = (
                            f"<span style='background:rgba(255,75,75,0.20); border:1px solid #FF4B4B; "
                            f"border-radius:999px; padding:3px 10px; color:#FCA5A5 !important; font-weight:800; font-size:0.75rem;'>"
                            f"🔴 Atrasado ({pend_month})</span>"
                        )
                    elif sel_m_info["is_current"]:
                        st_badge = (
                            f"<span style='background:rgba(245,158,11,0.18); border:1px solid #F59E0B; "
                            f"border-radius:999px; padding:3px 10px; color:#FCD34D !important; font-weight:800; font-size:0.75rem;'>"
                            f"⏳ Pendiente Mes Actual</span>"
                        )
                    else:
                        st_badge = (
                            f"<span style='background:rgba(51,193,255,0.15); border:1px solid #33C1FF; "
                            f"border-radius:999px; padding:3px 10px; color:#7DD3FC !important; font-weight:700; font-size:0.75rem;'>"
                            f"🗓️ Pendiente ({pend_month})</span>"
                        )

                    wa_month_lbl = pend_month if int(pend_year) == today_pay.year else f"{pend_month} {pend_year}"
                    wa_url_p = _ba_pay.build_whatsapp_cobro_url(
                        member_name=p_name,
                        phone=p_item.get("phone"),
                        month_text=wa_month_lbl,
                        is_overdue=bool(sel_m_info["is_past"]),
                    )

                    pc1, pc2, pc3, pc4, pc5 = st.columns([2.2, 1.75, 1.0, 1.2, 1.15], vertical_alignment="center")
                    with pc1:
                        st.markdown(
                            f"**{_html_pay.escape(p_name)}**<br>"
                            f"<span style='color:#94A3B8 !important; font-size:0.74rem;'>"
                            f"Grupo: {_html_pay.escape(p_grp)}{_html_pay.escape(p_amt_txt)}</span>"
                            + extra_ov_html,
                            unsafe_allow_html=True,
                        )
                    with pc2:
                        st.markdown(st_badge, unsafe_allow_html=True)
                    with pc3:
                        st.link_button("📲 Cobrar", wa_url_p, use_container_width=True)
                    with pc4:
                        st.button(
                            "💳 Cargar Pago",
                            key=f"pay_pend_load_{p_id}_{pend_year}_{pend_month}_{idx_p}",
                            on_click=_open_quick_payment,
                            args=(p_name, p_id, int(pend_year), pend_month),
                            use_container_width=True,
                            help=f"Precargar {p_name} ({pend_month} {pend_year}) en Registrar Pago arriba",
                        )
                    with pc5:
                        st.button(
                            "⏸️ Suspendió",
                            key=f"pay_pend_waive_{p_id}_{pend_year}_{pend_month}_{idx_p}",
                            on_click=_waive_member_months_cb,
                            args=(p_name, p_id, [(int(pend_year), pend_month)], "Suspendido"),
                            use_container_width=True,
                            help=f"Marcar {pend_month} {pend_year} como Suspendido / No cobrar para {p_name} ($0, no afecta ingresos)",
                        )
                    if idx_p < len(filtered_pending) - 1:
                        st.markdown("<hr style='margin:4px 0 6px 0; border-color:rgba(255,255,255,0.08);'>", unsafe_allow_html=True)
        else:
            st.success(f"🎉 ¡Todos los deportistas activos están al día en **{pend_month} {pend_year}**!")

        # --- GESTOR DE PAUSAS / MESES SUSPENDIDOS (NO COBRAR) ---
        with st.expander(f"⏸️ Pausas / Meses Suspendidos ({pend_year}) — Marcar varios meses o revertir", expanded=False):
            st.caption(
                "Usa esta opción si un deportista suspendió el servicio temporalmente y luego regresó, "
                "para exonerar uno o varios meses sin alterar sus pagos previos ni los ingresos del club ($0)."
            )
            if members:
                wm_c1, wm_c2 = st.columns([1.4, 1.6])
                with wm_c1:
                    w_member_name = st.selectbox(
                        "Deportista:",
                        [m.name for m in members],
                        key="waive_mgr_member",
                    )
                    w_reason = st.selectbox(
                        "Motivo:",
                        ["Suspendido / Pausa temporal", "Lesión / Incapacidad", "Vacaciones", "Cortesía / Beca"],
                        key="waive_mgr_reason",
                    )
                with wm_c2:
                    w_months_sel = st.multiselect(
                        f"Meses a suspender en {pend_year} (no cobrar):",
                        months_list,
                        key=f"waive_mgr_months_{pend_year}",
                    )
                    if st.button("⏸️ Guardar Meses Suspendidos (No cobrar)", type="primary", key=f"btn_waive_mgr_{pend_year}", use_container_width=True):
                        w_mem_obj = next((m for m in members if m.name == w_member_name), None)
                        if not w_mem_obj or not w_months_sel:
                            st.warning("Selecciona al menos un mes para marcar como suspendido.")
                        else:
                            w_pairs = [(int(pend_year), mo) for mo in w_months_sel]
                            created_w = _ba_pay.waive_member_months(session, w_mem_obj.id, w_pairs, reason=w_reason)
                            if created_w:
                                st.cache_data.clear()
                                st.session_state["billing_waive_notice"] = (
                                    f"⏸️ Marcados como **{w_reason}** para **{w_member_name}**: "
                                    f"{_ba_pay.format_months_spanish(created_w)}."
                                )
                                session.close()
                                st.rerun()
                            else:
                                st.info("Esos meses ya estaban pagados o marcados como suspendidos.")

            waived_rows = _ba_pay.list_waived_months(session, year=int(pend_year))
            if waived_rows:
                st.markdown(f"**📋 Meses suspendidos registrados en {pend_year}:**")
                for idx_wr, wr in enumerate(waived_rows):
                    wc1, wc2, wc3 = st.columns([2.4, 2.0, 1.3], vertical_alignment="center")
                    wc1.markdown(f"**{_html_pay.escape(str(wr['name']))}** · `{wr['month']} {wr['year']}`")
                    wc2.caption(f"⏸️ {wr['reason']}")
                    with wc3:
                        if st.button("↩️ Volver a cobrar", key=f"btn_unwaive_{wr['tx_id']}_{idx_wr}", use_container_width=True):
                            if _ba_pay.unwaive_transaction(session, wr["tx_id"]):
                                st.cache_data.clear()
                                st.session_state["billing_waive_notice"] = (
                                    f"↩️ Se reactivó el cobro de **{wr['month']} {wr['year']}** para **{wr['name']}**."
                                )
                                session.close()
                                st.rerun()
            else:
                st.caption(f"No hay meses suspendidos registrados en {pend_year}.")
    except Exception as _e_pend_pay:
        session.rollback()
        st.error(f"⚠️ No se pudieron cargar los pendientes del mes: {_e_pend_pay}")

    # --- HISTORIAL Y ANULACIÓN ---
    st.markdown("---")
    c_hp1, c_hp2 = st.columns([2.2, 1])
    with c_hp1:
        st.subheader("📜 Historial de Pagos Recientes")
    with c_hp2:
        hist_yr_opts = ["Todos los años"] + [str(y) for y in sorted(pay_year_options, reverse=True)]
        hist_yr_filter = st.selectbox("Filtrar por año:", hist_yr_opts, key="pay_hist_year_filter")
    
    try:
        hist_q = session.query(Transaction).join(Member)
        if hist_yr_filter.isdigit():
            hist_q = hist_q.filter(Transaction.year == int(hist_yr_filter))
        recent_txs = hist_q.order_by(Transaction.id.desc()).limit(50).all()
    except Exception as e_hist:
        session.rollback()
        st.error("⚠️ Actualización Requerida: El banco de datos necesita la nueva columna 'Cuenta Destino'.")
        if st.button("🛠️ FORZAR ACTUALIZACIÓN DE TABLAS", key="fix_hist_pagos"):
            try:
                force_schema_update(engine)
                st.success("✅ Tablas reparadas. ¡Recarga la página (F5)!")
                import time
                time.sleep(1)
                session.close(); st.rerun()
            except Exception as e_mig:
                st.error(f"Error forzando actualización: {e_mig}")
        recent_txs = []
    
    if recent_txs:
        _st_lbl_map = {"PAID": "✅ PAID", "PENDING": "⏳ PENDING", "WAIVED": "⏸️ Suspendido (No cobrar)"}
        hist_data = [
            {
                "ID": t.id,
                "Fecha": t.created_at,
                "Socio": t.member.name,
                "Año": t.year,
                "Mes": t.month,
                "Monto": f"${t.amount:,.0f}",
                "Cuenta Destino": t.received_by,
                "Estado": _st_lbl_map.get(str(t.status or "").strip().upper(), t.status),
            }
            for t in recent_txs
        ]
        st.dataframe(hist_data, use_container_width=True, hide_index=True)
        
        with st.expander("🗑️ Anular/Eliminar un Pago Incorrecto"):
            st.warning("Esta acción borrará el pago de la base de datos permanentemente.")
            options = {f"ID: {t.id} - {t.member.name} - ${t.amount:,.0f} ({t.month} {t.year})": t.id for t in recent_txs}
            selected_option = st.selectbox("Seleccionar Pago a Eliminar", list(options.keys()))
            
            if st.button("Eliminar Pago Seleccionado", type="primary"):
                tx_id_to_delete = options[selected_option]
                tx_to_del = session.query(Transaction).filter(Transaction.id == tx_id_to_delete).first()
                if tx_to_del:
                    session.delete(tx_to_del)
                    session.commit()
                    st.success(f"Pago {tx_id_to_delete} eliminado.")
                    session.close(); st.rerun()
                else:
                    st.error("No se encontró el pago.")
    else:
        st.info("No hay pagos registrados para el filtro seleccionado.")
            
    session.close()

# --- PAGE: CONTABILIDAD · GASTOS DEL CLUB ---
elif page == "Contabilidad" and _active_cont_subtab == "gastos":
    from database import Expense
    from annual_finance_report import colombia_today as _exp_today
    st.header("📉 Gestión de Gastos")
    
    session = SessionLocal()
    
    with st.form("add_expense"):
        st.subheader("Nuevo Gasto")
        c1, c2 = st.columns(2)
        desc = c1.text_input("Descripción", placeholder="Ej. Pago Piscina")
        amt = c2.number_input("Monto", min_value=0, step=1000)
        c3, c4 = st.columns(2)
        cat = c3.selectbox("Categoría", ["Operativo", "Honorarios", "Alquiler", "Mantenimiento", "Otros"])
        
        # New Field: Paid By
        payer = c4.selectbox("Pagado Por", ["Carlos"])
        
        date_exp = st.date_input("Fecha", value=_exp_today(), format="DD/MM/YYYY")
        
        submitted = st.form_submit_button("Registrar Gasto")
        if submitted and desc and amt > 0:
            exp = Expense(description=desc, amount=amt, category=cat, date=date_exp, paid_by=payer)
            session.add(exp)
            session.commit()
            st.success("Gasto guardado.")
            session.close(); st.rerun()
            
    st.markdown("---")
    c_gh1, c_gh2 = st.columns([2.2, 1])
    with c_gh1:
        st.subheader("Historial de Gastos")
    all_exps_raw = session.query(Expense).order_by(Expense.date.desc()).all()
    exp_years_avail = sorted({e.date.year for e in all_exps_raw if getattr(e, "date", None)} | {_exp_today().year, _exp_today().year + 1}, reverse=True)
    with c_gh2:
        exp_yr_filter = st.selectbox("Filtrar por año:", ["Todos los años"] + [str(y) for y in exp_years_avail], key="exp_hist_yr_filter")

    expenses = [
        e for e in all_exps_raw
        if (not exp_yr_filter.isdigit()) or (getattr(e, "date", None) and e.date.year == int(exp_yr_filter))
    ][:100]
    if expenses:
        tot_exp_view = sum(float(e.amount or 0) for e in expenses)
        st.caption(f"Mostrando **{len(expenses)}** gasto(s) · Total en vista: **${tot_exp_view:,.0f}**")
        data = [{"ID": e.id, "Fecha": e.date, "Descripción": e.description, "Categoría": e.category, "Monto": f"${e.amount:,.0f}", "Pagado Por": e.paid_by} for e in expenses]
        st.dataframe(data, use_container_width=True, hide_index=True)
        
        # Selective Deletion for Expenses
        with st.expander("🗑️ Eliminar un Gasto"):
            st.warning("Esta acción borrará el gasto seleccionado.")
            options = {f"ID: {e.id} - {e.description} - ${e.amount:,.0f} ({e.date})": e.id for e in expenses}
            selected_option = st.selectbox("Seleccionar Gasto a Eliminar", list(options.keys()))
            
            if st.button("Eliminar Gasto Seleccionado", type="primary"):
                exp_id_to_delete = options[selected_option]
                exp_to_del = session.query(Expense).filter(Expense.id == exp_id_to_delete).first()
                if exp_to_del:
                    session.delete(exp_to_del)
                    session.commit()
                    st.success(f"Gasto {exp_id_to_delete} eliminado.")
                    session.close(); st.rerun()
                else:
                    st.error("No se encontró el gasto.")
    else:
        st.info("No hay gastos registrados.")
        
    session.close()

# --- PAGE: CONFIG ---
elif page == "Configuración":
    st.header("⚙️ Configuración")
    st.write("Versión 2.35 - AlphaX CRM (Estrategias de Carrera, Wolfy AI, Cierre Anual e Intervals.icu)")

    # ── PANEL DE CONEXIÓN INTERVALS.ICU (COACH · GARMIN SALUD, CARGA, mFTP Y ZONAS) ──
    st.markdown("---")
    st.subheader("🔗 Conexión Intervals.icu (Garmin · Sueño, HRV, RHR, CTL/ATL/TSB, mFTP y Zonas)")
    try:
        import importlib as _imp_icu_cfg
        import intervals_service as _icu_svc_cfg
        import intervals_ui as _icu_ui_cfg
        if not hasattr(_icu_svc_cfg, "sync_all_linked_members"):
            _icu_svc_cfg = _imp_icu_cfg.reload(_icu_svc_cfg)
        if not hasattr(_icu_ui_cfg, "render_config_intervals_panel"):
            _icu_ui_cfg = _imp_icu_cfg.reload(_icu_ui_cfg)
        _icu_ui_cfg.render_config_intervals_panel()
    except Exception as icu_cfg_err:
        st.warning(f"No se pudo cargar el módulo de Intervals.icu: {icu_cfg_err}")

    # ── PANEL DE CORREOS AUTOMÁTICOS DE CUMPLEAÑOS (SMTP) ─────────────
    st.markdown("---")
    st.subheader("🎂 Felicitaciones Automáticas de Cumpleaños (Correo Electrónico)")
    try:
        import birthday_service
        smtp_cfg = birthday_service.get_smtp_config()
        status_pill = "🟢 **SMTP Activo y Listo**" if smtp_cfg["is_configured"] else "🟡 **Pendiente de configurar correo remitente**"
        st.caption(
            f"Estado actual: {status_pill}. Cuando un deportista tenga su fecha de nacimiento y correo en su ficha, "
            "AlphaX le enviará automáticamente una tarjeta HTML de felicitación el día de su cumpleaños."
        )
        with st.form("alphax_smtp_birthday_form"):
            sc1, sc2, sc3 = st.columns([1.4, 0.7, 1.4])
            with sc1:
                in_smtp_host = st.text_input("Servidor SMTP:", value=smtp_cfg["host"], placeholder="smtp.gmail.com")
            with sc2:
                in_smtp_port = st.number_input("Puerto:", min_value=25, max_value=2525, value=int(smtp_cfg["port"]), step=1)
            with sc3:
                in_smtp_name = st.text_input("Nombre remitente:", value=smtp_cfg["from_name"], placeholder="AlphaX Endurance Coaching")

            sc4, sc5 = st.columns(2)
            with sc4:
                in_smtp_user = st.text_input("Correo remitente del club:", value=smtp_cfg["user"], placeholder="clubalphax@gmail.com")
            with sc5:
                in_smtp_pass = st.text_input(
                    "Contraseña de Aplicación (App Password):",
                    value="",
                    type="password",
                    placeholder="Dejar vacío para conservar la guardada" if smtp_cfg["password"] else "xxxx xxxx xxxx xxxx",
                    help="En Gmail: Cuenta de Google → Seguridad → Verificación en 2 pasos → Contraseñas de aplicaciones.",
                )

            in_bday_msg = st.text_area(
                "Mensaje personalizado de cumpleaños del Club AlphaX:",
                value=smtp_cfg["custom_msg"],
                height=80,
            )
            in_bday_auto = st.checkbox(
                "✅ Enviar automáticamente el correo el día del cumpleaños de cada atleta activo",
                value=bool(smtp_cfg["auto_enabled"]),
            )
            if st.form_submit_button("💾 Guardar Configuración de Cumpleaños y Correo", type="primary", use_container_width=True):
                if birthday_service.save_smtp_config(
                    in_smtp_host, int(in_smtp_port), in_smtp_user, in_smtp_pass, in_smtp_name, in_bday_auto, in_bday_msg
                ):
                    st.success("✅ Configuración de correo guardada en la base de datos central del club.")
                    st.rerun()
                else:
                    st.error("No se pudo guardar la configuración SMTP.")

        # Correo de prueba y lista de próximos cumpleaños (30 días)
        ct1, ct2 = st.columns([2, 1])
        with ct1:
            test_to = st.text_input("Correo de prueba para verificar el envío:", value=smtp_cfg["user"], key="cfg_smtp_test_to")
        with ct2:
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            if st.button("✉️ Enviar Correo de Prueba", use_container_width=True, key="cfg_smtp_test_btn"):
                ok_t, msg_t = birthday_service.send_test_email(test_to)
                if ok_t:
                    st.success(f"✅ {msg_t} Revisa tu bandeja de entrada ({test_to}).")
                else:
                    st.error(msg_t)

        up_30 = birthday_service.get_upcoming_birthdays(days_ahead=30)
        with st.expander(f"📅 Próximos Cumpleaños en los siguientes 30 días ({len(up_30)})", expanded=bool(up_30)):
            if not up_30:
                st.info("No hay cumpleaños registrados en los próximos 30 días (los deportistas pueden completar su fecha de nacimiento y correo en la App de Atletas → 👤 Mi Perfil).")
            else:
                for b_it in up_30:
                    r1, r2, r3 = st.columns([2.2, 1.5, 1.1])
                    with r1:
                        tag_d = "🎉 HOY" if b_it["is_today"] else f"En {b_it['days_until']} días ({b_it['birth_date'].strftime('%d/%m')})"
                        st.markdown(f"**{tag_d}** · {b_it['name']} ({b_it['group']}) — {b_it['age_turning']} años")
                    with r2:
                        st.caption(f"📧 {b_it['email'] or 'Sin correo'} · {'✅ Enviado' if b_it['sent_this_year'] else 'Pendiente'}")
                    with r3:
                        if b_it["email"] and smtp_cfg["is_configured"]:
                            btn_l = "🔁 Reenviar" if b_it["sent_this_year"] else "✉️ Enviar ahora"
                            if st.button(btn_l, key=f"cfg_bday_send_{b_it['member_id']}", use_container_width=True):
                                ok_s, msg_s = birthday_service.send_birthday_email_to_member(b_it["member_id"], force=True)
                                if ok_s:
                                    st.success(f"✅ Felicitación enviada a {b_it['name']}.")
                                    st.rerun()
                                else:
                                    st.error(msg_s)
    except Exception as bday_cfg_err:
        st.warning(f"No se pudo cargar el módulo de cumpleaños: {bday_cfg_err}")

    st.markdown("---")
    st.subheader("🛡️ Seguridad, Contraseña Admin y Copias de Seguridad (Backup)")

    sec_badges = [
        "✅ Cookies firmadas HMAC-SHA256 (30 días en tu equipo)",
        "✅ Contraseñas cifradas PBKDF2 + Salt",
        "✅ Rate Limiting anti fuerza bruta (5 intentos)",
        "✅ Enlaces de atletas con token firmado",
        "✅ Modo Debug oculto + XSRF/CORS activos",
    ]
    st.markdown(" · ".join(sec_badges))

    if not is_admin_password_in_secrets():
        st.caption(
            "💡 Recomendación extra: también puedes definir `ADMIN_PASSWORD` y `APP_SECRET_KEY` en "
            "**Streamlit Cloud → Settings → Secrets** (o cambiar tu contraseña de administrador aquí abajo)."
        )

    c_sec1, c_sec2 = st.columns([1.05, 1.15])
    with c_sec1:
        st.markdown("##### 💾 Copia de Seguridad Completa del CRM")
        st.caption(
            "Descarga en un solo archivo `.json` toda tu base de datos (socios, pagos, gastos, lactato, "
            "hemogramas, sueño, estrategias de carrera y chats Wolfy) para resguardarla en tu Mac o Google Drive."
        )
        if st.button("📦 Generar Backup Completo Ahora", type="primary", use_container_width=True, key="btn_gen_full_backup"):
            try:
                bkp_bytes, bkp_counts = export_full_crm_backup_json()
                st.session_state["_crm_backup_bytes"] = bkp_bytes
                st.session_state["_crm_backup_counts"] = bkp_counts
                st.session_state["_crm_backup_fname"] = f"alphax_crm_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
            except Exception as bkp_err:
                st.error(f"Error generando backup: {bkp_err}")
        if st.session_state.get("_crm_backup_bytes"):
            cnts = st.session_state.get("_crm_backup_counts", {})
            st.download_button(
                f"⬇️ Descargar {st.session_state['_crm_backup_fname']} ({round(len(st.session_state['_crm_backup_bytes'])/1024, 1)} KB)",
                data=st.session_state["_crm_backup_bytes"],
                file_name=st.session_state["_crm_backup_fname"],
                mime="application/json",
                use_container_width=True,
                key="btn_dl_full_backup",
            )
            st.caption(
                f"Incluye: **{cnts.get('members', 0)}** socios · **{cnts.get('transactions', 0)}** pagos · "
                f"**{cnts.get('lactate_tests', 0)}** lactatos · **{cnts.get('bloodwork_records', 0)}** hemogramas · "
                f"**{cnts.get('sleep_records', 0)}** sueños · **{cnts.get('race_strategy_scenarios', 0)}** planes."
            )

    with c_sec2:
        st.markdown("##### 🔑 Cambiar Contraseña de Administrador")
        if is_admin_password_in_secrets():
            st.info("Tu contraseña de administrador está gestionada desde `ADMIN_PASSWORD` en **Streamlit Cloud Secrets**.")
        else:
            cur_adm_pw = st.text_input("Contraseña actual:", type="password", key="cfg_cur_adm_pw")
            new_adm_pw1 = st.text_input("Nueva contraseña (mín. 8 caracteres):", type="password", key="cfg_new_adm_pw1")
            new_adm_pw2 = st.text_input("Confirmar nueva contraseña:", type="password", key="cfg_new_adm_pw2")
            if st.button("🔐 Actualizar Contraseña Admin", use_container_width=True, key="cfg_save_adm_pw"):
                if not verify_admin_password(cur_adm_pw):
                    st.error("La contraseña actual es incorrecta.")
                elif new_adm_pw1 != new_adm_pw2:
                    st.error("Las nuevas contraseñas no coinciden.")
                else:
                    ok_pw, msg_pw = set_admin_password(new_adm_pw1)
                    if ok_pw:
                        st.success(f"✅ {msg_pw}")
                    else:
                        st.error(msg_pw)

        if st.button("🚪 Cerrar Sesión Admin en este dispositivo", use_container_width=True, key="cfg_admin_logout"):
            st.session_state["password_correct"] = False
            try:
                cookie_controller.set(ADMIN_COOKIE_NAME, "", max_age=0)
                cookie_controller.set("crm_admin_auth", "", max_age=0)
            except Exception:
                pass
            st.rerun()

    st.markdown("---")
    with st.expander("🧨 Zona de Peligro (Borrado de Datos — Requiere Doble Confirmación)", expanded=False):
        st.error("⚠️ Estas acciones son **IRREVERSIBLES**. Descarga primero un **Backup Completo** arriba.")
        danger_confirm = st.text_input(
            "Para habilitar el borrado, escribe exactamente `CONFIRMAR BORRADO TOTAL`:",
            key="cfg_danger_phrase",
        )
        danger_pw = st.text_input("Ingresa tu contraseña de administrador:", type="password", key="cfg_danger_pw")
        can_wipe = (danger_confirm.strip() == "CONFIRMAR BORRADO TOTAL") and verify_admin_password(danger_pw)

        if st.button("⚠️ BORRAR BASE DE DATOS (RESETEO TOTAL)", disabled=not can_wipe, key="cfg_wipe_db_btn"):
            session = SessionLocal()
            try:
                from sqlalchemy import text
                session.execute(text("DROP TABLE IF EXISTS transactions CASCADE;"))
                session.execute(text("DROP TABLE IF EXISTS expenses CASCADE;"))
                session.execute(text("DROP TABLE IF EXISTS members CASCADE;"))
                session.commit()
                st.warning("Tablas eliminadas...")
                from database import init_db
                init_db()
                st.success("♻️ Base de datos RECONSTRUIDA y lista.")
            except Exception as e:
                st.error(f"Error reseteando: {e}")
            finally:
                session.close()
            
        st.markdown("---")
        st.warning("Limpiar solo contabilidad (borra **Pagos** y **Gastos**, mantiene Socios y datos deportivos):")
        if st.button("🧹 BORRAR SÓLO PAGOS Y GASTOS", type="primary", disabled=not can_wipe, key="cfg_wipe_acct_btn"):
            session = SessionLocal()
            try:
                from sqlalchemy import text
                session.execute(text("DELETE FROM transactions;"))
                session.execute(text("DELETE FROM expenses;"))
                session.commit()
                st.success("✅ Historial de contabilidad en $0. ¡Los atletas siguen a salvo!")
            except Exception as e_del:
                st.error(f"Error limpiando contabilidad: {e_del}")
            finally:
                session.close()
        
    st.markdown("---")
    st.subheader("🔧 Herramientas de Mantenimiento")
    
    # Updated Migration Button for Phone & Expenses & Fixes
    if st.button("🛠️ ACTUALIZAR DB (Agregar campos nuevos generales)"):
        try:
            force_schema_update(engine)
            st.success("✅ ¡Base de datos actualizada y REPARADA! (Columnas y tipos corregidos).")
            import time
            time.sleep(1)
            session.close(); st.rerun() # Auto-refresh to show fixes immediately
        except Exception as e:
            st.error(f"Error en migración: {e}")

    # Secrets Revealer for Bot
    st.markdown("---")
    with st.expander("🔌 Conexión para el Bot Local"):
        st.info("Copia esta dirección y pégala cuando el Bot te la pida (en la ventana negra).")
        
        db_url = None
        if "DATABASE_URL" in st.secrets:
             db_url = st.secrets["DATABASE_URL"]
        elif "DATABASE_URL" in os.environ:
             db_url = os.environ["DATABASE_URL"]
        
        if db_url:
             st.code(db_url, language="bash")
        else:
             st.error("No se encontró DATABASE_URL configurada en esta App.")

    # New Download Button Section (SQLite)
    st.markdown("---")
    st.subheader("💾 Copia de Seguridad (SQLite Local)")
    st.info("Si tu App está usando una memoria temporal (sin Secretos), descarga tus datos aquí para usarlos con el Bot.")
    
    db_file_path = os.path.join("data", "club_crm.db")
    if os.path.exists(db_file_path):
        with open(db_file_path, "rb") as f:
            st.download_button(
                label="📥 Descargar Base de Datos (club_crm.db)",
                data=f,
                file_name="club_crm.db",
                mime="application/octet-stream"
            )
    else:
        st.warning("⚠️ No se encontró archivo de base de datos local (club_crm.db).")

    # Excel Export Button (Universal)
    st.markdown("---")
    st.subheader("📊 Exportar Datos a Excel (Backup Completo)")
    st.info("Genera una copia de seguridad en Excel con todas tus tablas: Socios, Pagos y Gastos.")
    
    if st.button("📥 Generar Backup en Excel"):
        try:
            # Create a BytesIO buffer
            from io import BytesIO
            import pandas as pd
            output = BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                # Get DataFrames
                # Use current engine (Postgres or SQLite)
                df_members = pd.read_sql("SELECT * FROM members", engine)
                df_transactions = pd.read_sql("SELECT * FROM transactions", engine)
                df_expenses = pd.read_sql("SELECT * FROM expenses", engine)
                
                # Write Sheets
                df_members_out = df_members.rename(columns={
                    "id": "ID", "name": "Nombre", "group": "Grupo", 
                    "active": "Activo", "created_at": "Fecha Registro", "phone": "Teléfono"
                })
                # Drop unnecessary columns if they exist
                if "created_at" in df_members_out.columns: df_members_out["Fecha Registro"] = pd.to_datetime(df_members_out["Fecha Registro"]).dt.tz_localize(None)

                # Build a dictionary to map IDs to Names
                id_to_name = dict(zip(df_members["id"], df_members["name"]))
                df_transactions["Atleta"] = df_transactions["member_id"].map(id_to_name).fillna("Desconocido")
                
                df_transactions_out = df_transactions.rename(columns={
                    "id": "ID", "period": "Periodo", 
                    "year": "Año", "month": "Mes", "amount": "Monto", 
                    "status": "Estado", "payment_date": "Fecha Pago", 
                    "created_at": "Fecha Registro", "received_by": "Cuenta Destino"
                })
                
                # Enforce a clean, human-readable column order
                wanted_tx_cols = ["ID", "Atleta", "Periodo", "Año", "Mes", "Monto", "Estado", "Cuenta Destino", "Fecha Pago", "Fecha Registro"]
                valid_tx_cols = [c for c in wanted_tx_cols if c in df_transactions_out.columns]
                df_transactions_out = df_transactions_out[valid_tx_cols]
                
                if "Fecha Registro" in df_transactions_out.columns: df_transactions_out["Fecha Registro"] = pd.to_datetime(df_transactions_out["Fecha Registro"]).dt.tz_localize(None)
                if "Fecha Pago" in df_transactions_out.columns: df_transactions_out["Fecha Pago"] = pd.to_datetime(df_transactions_out["Fecha Pago"]).dt.tz_localize(None)

                df_expenses_out = df_expenses.rename(columns={
                    "id": "ID", "description": "Descripción", "amount": "Monto", 
                    "date": "Fecha", "category": "Categoría", "created_at": "Fecha Registro",
                    "paid_by": "Pagado Por"
                })
                if "Fecha" in df_expenses_out.columns: df_expenses_out["Fecha"] = pd.to_datetime(df_expenses_out["Fecha"]).dt.tz_localize(None)
                if "Fecha Registro" in df_expenses_out.columns: df_expenses_out["Fecha Registro"] = pd.to_datetime(df_expenses_out["Fecha Registro"]).dt.tz_localize(None)

                df_members_out.to_excel(writer, sheet_name='Socios', index=False)
                df_transactions_out.to_excel(writer, sheet_name='Pagos', index=False)
                df_expenses_out.to_excel(writer, sheet_name='Gastos', index=False)
                
            output.seek(0)
            
            st.download_button(
                label="⬇️ Descargar Backup Excel (.xlsx)",
                data=output,
                file_name=f"alphax_backup_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            st.success("✅ Archivo generado. ¡Descárgalo arriba!")
            
        except Exception as e:
            st.error(f"Error generando Excel: {e}")


# --- PAGE: ANALÍTICAS ALPHAX (UNIFICADA) ---
elif page == "Analíticas AlphaX":
    from sqlalchemy.orm import joinedload
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    import lactate_parser
    from bloodwork_constants import (
        ALL_MARKER_KEYS,
        get_bloodwork_ranges,
        classify_bloodwork_value,
        get_clinical_alerts,
        generate_endurance_reference_table_html,
    )
    
    st.title("🔬 Analíticas AlphaX")
    st.markdown("Perfil Integral del Atleta: Marcadores Clínicos, Pruebas de Lactato y Monitoreo de Sueño")
    
    def badge_html(label, color):
        return f'<span style="background:{color}22; color:{color}; padding:2px 6px; border-radius:10px; font-size:0.7rem; font-weight:bold; border:1px solid {color}44;">{label}</span>'
    
    def delta_html(current, previous, default_color="#888888"):
        if current is None or previous is None:
            return '<span style="color:#555555; font-size:0.75rem;">—</span>'
        diff = current - previous
        if abs(diff) < 0.001:
            return f'<span style="color:{default_color}; font-size:0.75rem; font-weight:600;">= 0.0</span>'
        elif diff > 0:
            return f'<span style="color:#00FF00; font-weight:bold; font-size:0.82rem;">▲ +{diff:.1f}</span>'
        else:
            return f'<span style="color:#FF4B4B; font-weight:bold; font-size:0.82rem;">▼ {diff:.1f}</span>'
    
    # ── Selector de deportista ───────────────────────────────────────
    session = SessionLocal()
    try:
        active_members = session.query(Member).filter(Member.active == True).order_by(Member.name).all()
        atletas_nombres = [m.name for m in active_members]
    except Exception as e:
        atletas_nombres = []
        st.error(f"Error cargando socios: {e}")
    finally:
        session.close()
        
    target_ath_def = st.session_state.get("target_athlete_name", "-- Seleccionar --")
    if target_ath_def not in (["-- Seleccionar --"] + atletas_nombres):
        target_ath_def = "-- Seleccionar --"
    def_idx = (["-- Seleccionar --"] + atletas_nombres).index(target_ath_def)
    
    st.markdown("---")
    # Restaurar atleta seleccionado desde `?ath=<id>` tras reconexión por inactividad
    if "unified_analytics_athlete_sel" not in st.session_state:
        _qp_ath_id = str(st.query_params.get("ath", "") or "").strip()
        if _qp_ath_id.isdigit():
            try:
                _s_ra = SessionLocal()
                _m_ra = _s_ra.query(Member).filter(Member.id == int(_qp_ath_id)).first()
                _s_ra.close()
                if _m_ra and _m_ra.name in atletas_nombres:
                    def_idx = atletas_nombres.index(_m_ra.name) + 1
            except Exception:
                pass
    col_sel, col_sex = st.columns([3, 2])
    with col_sel:
        selected_athlete = st.selectbox(
            "🎯 Selecciona un deportista para ver su perfil integral:",
            ["-- Seleccionar --"] + atletas_nombres,
            index=def_idx,
            key="unified_analytics_athlete_sel"
        )
        st.session_state["target_athlete_name"] = selected_athlete

    if selected_athlete == "-- Seleccionar --":
        st.info("💡 **Selecciona un deportista arriba** para acceder a su perfil integral con análisis clínico, curvas de lactato y descanso.")
        # --- ALERTAS CRÍTICAS DE SUEÑO (ÚLTIMOS 7 DÍAS) ---
        from sqlalchemy.orm import joinedload
        session = SessionLocal()
        alert_records = []
        try:
            seven_days_ago = datetime.now().date() - timedelta(days=7)
            alert_records = session.query(SleepRecord).options(joinedload(SleepRecord.member)).join(Member).filter(
                Member.active == True,
                SleepRecord.date >= seven_days_ago,
                SleepRecord.sds_score >= 8
            ).order_by(SleepRecord.date.desc(), SleepRecord.id.desc()).all()
        except Exception as e:
            print(f"Error querying sleep alerts: {e}")
        finally:
            session.close()
        # --- DESPLEGABLE DE ALERTAS DE SUEÑO (ÚLTIMOS 7 DÍAS) ---
        if alert_records:
            with st.expander("🚨 ALERTA: Deportistas con Recuperación Crítica (Últimos 7 días)", expanded=True):
                st.markdown(
                    """
                    <div style="background: rgba(255, 75, 75, 0.08); padding: 10px; border-radius: 8px; margin-bottom: 12px;">
                        <p style="color: #FFFFFF; font-size: 0.95rem; margin-bottom: 0px;">
                            Los siguientes deportistas activos han registrado problemas de descanso moderados o graves recientemente (Score ≥ 8):
                        </p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                for r in alert_records:
                    badge_color = "#ff4b4b" if r.sds_score > 10 else "#ffa500"
                    st.markdown(
                        f"""
                        <div style="background: rgba(255, 255, 255, 0.05); padding: 12px; border-radius: 8px; border-left: 4px solid {badge_color}; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center;">
                            <div>
                                <strong style="color: #00EEFF; font-size: 0.95rem;">{r.member.name}</strong><br>
                                <span style="font-size: 0.8rem; color: #aaaaaa;">Fecha: {r.date.strftime('%Y-%m-%d')} | Puntuación SDS: {r.sds_score}/17</span>
                            </div>
                            <span style="background: {badge_color}; color: white; padding: 4px 8px; border-radius: 12px; font-size: 0.75rem; font-weight: bold; text-transform: uppercase;">
                                {r.clinical_category}
                            </span>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
        else:
            with st.expander("🚨 Alertas de Sueño Activas (Últimos 7 días)", expanded=False):
                st.success("✅ No hay alertas de descanso críticas activas en los últimos 7 días. ¡Excelente recuperación general! 👍")
        st.info("Utiliza el enlace público para que los deportistas llenen el cuestionario de sueño sin ver el CRM.", icon="ℹ️")
        # --- GENERADOR DE ENLACES DE ACCESO RÁPIDO ---
        render_athlete_links_box(athletes_names=atletas_nombres, title="🔗 Enlaces de Acceso para Atletas (General, Directo y QR)", expanded=True, key_prefix="assq_links")

        # --- HISTORIAL DE SUEÑO ---
        st.markdown("---")
        st.subheader("📊 Historial Reciente de Sueño")
        session = SessionLocal()
        try:
            records = session.query(SleepRecord).options(joinedload(SleepRecord.member)).join(Member).order_by(SleepRecord.date.desc(), SleepRecord.id.desc()).limit(50).all()
            if records:
                data = []
                for r in records:
                    data.append({
                        "Fecha": r.date.strftime("%Y-%m-%d") if r.date else "",
                        "Atleta": r.member.name if r.member else "Desconocido",
                        "Score (SDS)": r.sds_score,
                        "Categoría": r.clinical_category,
                        "Horas": r.raw_hours,
                        "Calidad": r.raw_quality
                    })
                df_sleep = pd.DataFrame(data)
                st.dataframe(df_sleep, use_container_width=True, hide_index=True)
            else:
                st.info("Aún no hay registros de sueño guardados.")
        except Exception as e:
            st.warning("⚠️ Debes recargar la aplicación para que se cree la tabla de historial de sueño en la base de datos.")
        finally:
            session.close()

    else:
        session = SessionLocal()
        member_obj = session.query(Member).filter(Member.name == selected_athlete).first()
        session.close()
        
        if not member_obj:
            st.error("Atleta no encontrado en el sistema.")
        else:
            if str(st.query_params.get("ath", "")) != str(member_obj.id):
                st.query_params["ath"] = str(member_obj.id)
            current_gender = "Hombre"
            try:
                current_gender = getattr(member_obj, "gender", None)
            except Exception:
                pass
            if not current_gender:
                s_chk = SessionLocal()
                try:
                    res_g = s_chk.execute(text("SELECT gender FROM members WHERE id = :mid"), {"mid": member_obj.id}).scalar()
                    if res_g:
                        current_gender = str(res_g).strip()
                except Exception:
                    pass
                finally:
                    s_chk.close()
            current_gender = current_gender or "Hombre"

            with col_sex:
                sel_gender = st.radio(
                    "Perfil Fisiológico (Rangos Hombre/Mujer):",
                    ["👨 Hombre", "👩 Mujer"],
                    index=1 if current_gender == "Mujer" else 0,
                    horizontal=True,
                    key=f"gender_choice_{member_obj.id}"
                )
                clean_gender = "Mujer" if "Mujer" in sel_gender else "Hombre"
                if clean_gender != current_gender:
                    s_up = SessionLocal()
                    try:
                        s_up.execute(text("UPDATE members SET gender = :g WHERE id = :mid"), {"g": clean_gender, "mid": member_obj.id})
                        s_up.commit()
                    except Exception:
                        pass
                    try:
                        m_to_up = s_up.query(Member).filter(Member.id == member_obj.id).first()
                        if m_to_up and hasattr(m_to_up, "gender"):
                            m_to_up.gender = clean_gender
                            s_up.commit()
                    except Exception:
                        pass
                    finally:
                        s_up.close()
                    if hasattr(member_obj, "gender"):
                        member_obj.gender = clean_gender
                    st.toast(f"Perfil actualizado a {clean_gender}", icon="🧬")
                    st.rerun()

            athlete_gender = clean_gender
            BLOODWORK_RANGES = get_bloodwork_ranges(athlete_gender)
            gender_badge = "👩 Mujer" if athlete_gender == "Mujer" else "👨 Hombre"


            st.markdown(f"### 🏃‍♂️ {selected_athlete} · Grupo: `{member_obj.group or 'AlphaX'}` · {gender_badge}")
            try:
                import wolfy_bot as _wb_prof
                _wb_prof.render_athlete_biometric_profile_editor(
                    member_obj.id,
                    key_prefix=f"crm_prof_{member_obj.id}",
                    expanded=False,
                    is_admin=True,
                )
            except Exception:
                pass
            
            tab_clin, tab_icu, tab_lac, tab_sleep = st.tabs([
                "🩸 Marcadores Clínicos / Hemogramas",
                "⌚ Salud, Carga y Zonas (Garmin)",
                "🧪 Pruebas de Lactato",
                "💤 Monitoreo de Sueño (ASSQ)"
            ])

            with tab_icu:
                try:
                    import importlib as _imp_icu_an
                    import intervals_ui as _icu_ui_an
                    if getattr(_icu_ui_an, "UI_VERSION", "") != "2026-12-01-v2":
                        _icu_ui_an = _imp_icu_an.reload(_icu_ui_an)
                    _icu_ui_an.render_athlete_intervals_tab(
                        member_id=member_obj.id,
                        athlete_name=selected_athlete,
                        is_admin=True,
                        key_prefix=f"crm_icu_{member_obj.id}",
                    )
                except Exception as e_icu_an:
                    st.error(f"Error cargando panel Garmin / Intervals.icu: {e_icu_an}")

            with tab_clin:
                tab_clin_history, tab_clin_new = st.tabs(["📊 Historial y Evolución", "📥 Registrar Nuevo Examen"])

                # ═══════════════════════════════════════════════════════════
                #  TAB: HISTORIAL Y EVOLUCIÓN
                # ═══════════════════════════════════════════════════════════
                with tab_clin_history:
                    st.subheader(f"Evolución de Marcadores — {selected_athlete} ({gender_badge})")
                    from bloodwork_ui import (
                        render_duplicate_cleanup_banner,
                        render_bloodwork_manager,
                    )

                    session = SessionLocal()
                    try:
                        records = session.query(BloodworkRecord).filter(
                            BloodworkRecord.member_id == member_obj.id
                        ).order_by(BloodworkRecord.date.desc(), BloodworkRecord.id.desc()).all()
                    except Exception as e:
                        records = []
                        st.error(f"Error cargando marcadores: {e}")
                    finally:
                        session.close()

                    if records:
                        render_duplicate_cleanup_banner(
                            records=records,
                            member_id=member_obj.id,
                            SessionLocal=SessionLocal,
                            BloodworkRecord=BloodworkRecord,
                            key_prefix=f"crm_hist_{member_obj.id}",
                        )
                        marker_keys = ALL_MARKER_KEYS

                        # ── Tabla de historial con deltas ────────────────────
                        st.markdown("### 📋 Historial de Biomarcadores y Perfil Clínico")

                        table_html = """
                        <div style="overflow-x: auto; max-width: 100%;">
                        <table style="width:100%; border-collapse:collapse; font-size:0.82rem; background:#121212; border-radius:10px; overflow:hidden; border:1px solid #222;">
                        <thead>
                        <tr style="background:#181828; border-bottom:1px solid rgba(255,255,255,0.08);">
                            <th rowspan="2" style="padding:10px 12px; color:#00EEFF; text-align:left; font-size:0.85rem; vertical-align:middle; position:sticky; left:0; background:#181828; z-index:2;">Fecha</th>
                        """
                        for key in marker_keys:
                            r = BLOODWORK_RANGES[key]
                            c_color = r["color"]
                            table_html += f'<th colspan="2" style="padding:10px 8px; color:{c_color}; text-align:center; border-left:1px solid rgba(255,255,255,0.08); font-size:0.8rem; background:{r["bg"]}; vertical-align:middle; white-space:nowrap;">{r["emoji"]} {r["name"]}<br><span style="font-size:0.7rem; color:{c_color}CC; font-weight:normal;">({r["unit"]})</span></th>'

                        table_html += '<th rowspan="2" style="padding:10px; color:#888; text-align:center; border-left:1px solid rgba(255,255,255,0.08); vertical-align:middle;">Notas</th>'
                        table_html += '<th rowspan="2" style="padding:10px; color:#888; text-align:center; border-left:1px solid rgba(255,255,255,0.08); vertical-align:middle;">PDF</th>'
                        table_html += '</tr><tr style="background:#141422; border-bottom:2px solid #00EEFF;">'

                        for key in marker_keys:
                            r = BLOODWORK_RANGES[key]
                            c_color = r["color"]
                            table_html += f'<th style="padding:5px 8px; color:{c_color}EE; text-align:center; border-left:1px solid rgba(255,255,255,0.08); font-size:0.75rem; background:{r["bg"]}; font-weight:bold;">Valor</th>'
                            table_html += f'<th style="padding:5px 6px; color:{c_color}AA; text-align:center; font-size:0.75rem; background:{r["bg"]}; font-weight:600;">Δ</th>'

                        table_html += "</tr></thead><tbody>"

                        for idx, rec in enumerate(records):
                            prev_rec = records[idx + 1] if idx + 1 < len(records) else None
                            row_bg = "#161625" if idx % 2 == 0 else "#121212"
                            table_html += f'<tr style="background:{row_bg}; border-bottom:1px solid #222;">'
                            table_html += f'<td style="padding:8px 10px; color:#FFFFFF; font-weight:bold; white-space:nowrap; position:sticky; left:0; background:{row_bg}; z-index:1;">{rec.date.strftime("%d/%m/%Y") if rec.date else "—"}</td>'

                            for key in marker_keys:
                                r = BLOODWORK_RANGES[key]
                                val = getattr(rec, key, None)
                                prev_val = getattr(prev_rec, key, None) if prev_rec else None
                                label, val_status_color = classify_bloodwork_value(key, val, athlete_gender)

                                val_str = f"{val:.1f}" if val is not None else "—"

                                table_html += f'<td style="padding:8px 6px; text-align:center; border-left:1px solid rgba(255,255,255,0.05); background:{r["bg"]}; white-space:nowrap;">'
                                table_html += f'<span style="font-weight:bold; color:{val_status_color}; font-size:0.88rem;">{val_str}</span> {badge_html(label, val_status_color)}'
                                table_html += '</td>'

                                table_html += f'<td style="padding:8px 6px; text-align:center; background:{r["bg"]}; white-space:nowrap;">'
                                table_html += f'{delta_html(val, prev_val, default_color=r["color"])}'
                                table_html += '</td>'

                            notes_str = (rec.notes or "")[:30]
                            pdf_str = "📎" if rec.pdf_filename else ""
                            table_html += f'<td style="padding:8px 6px; text-align:center; color:#888; font-size:0.8rem; border-left:1px solid rgba(255,255,255,0.05);">{notes_str}</td>'
                            table_html += f'<td style="padding:8px 6px; text-align:center; border-left:1px solid rgba(255,255,255,0.05);">{pdf_str}</td>'
                            table_html += "</tr>"

                        table_html += "</tbody></table></div>"
                        st.markdown(table_html, unsafe_allow_html=True)

                        # ── Alertas inteligentes y patrones clínicos ───────────
                        latest = records[0]
                        alerts = get_clinical_alerts(latest, gender=athlete_gender)

                        if alerts:
                            st.markdown(f"### 🔔 Alertas y Patrones Clínicos ({gender_badge})")
                            for emoji, title, detail, color in alerts:
                                st.markdown(
                                    f"""
                                    <div style="background:rgba(255,255,255,0.03); border-left:4px solid {color}; border-radius:8px; padding:12px 16px; margin-bottom:8px;">
                                        <strong style="color:{color}; font-size:0.95rem;">{emoji} {title}</strong><br>
                                        <span style="color:#ccc; font-size:0.85rem;">{detail}</span>
                                    </div>
                                    """,
                                    unsafe_allow_html=True
                                )

                        # ── Gráficas Plotly de evolución (5 Grupos de 3) ─────
                        st.markdown("---")
                        st.markdown(f"### 📈 Evolución Temporal de Biomarcadores ({gender_badge})")

                        records_chrono = list(reversed(records))
                        dates_list = [r.date.strftime("%d/%m/%Y") if r.date else "" for r in records_chrono]

                        marker_groups = [
                            ("hemoglobin", "vcm", "chcm"),
                            ("rbc", "hematocrit", "ferritin"),
                            ("ck", "vitamin_b12", "folic_acid"),
                            ("total_cholesterol", "hdl", "ldl", "triglycerides"),
                            ("glucose", "hba1c", "pcr_us"),
                        ]

                        import importlib as _imp_bw
                        import bloodwork_constants as _bw_mod
                        if not hasattr(_bw_mod, "build_bloodwork_marker_figure"):
                            _bw_mod = _imp_bw.reload(_bw_mod)
                        _build_bw_fig = _bw_mod.build_bloodwork_marker_figure
                        for group in marker_groups:
                            cols = st.columns(len(group))
                            for col, key in zip(cols, group):
                                with col:
                                    r = BLOODWORK_RANGES[key]
                                    values = [getattr(rec, key, None) for rec in records_chrono]
                                    values_clean = [v for v in values if v is not None]

                                    if not values_clean:
                                        st.info(f"Sin datos de {r['name']}")
                                        continue

                                    fig = _build_bw_fig(r, key, dates_list, values)
                                    st.plotly_chart(
                                        fig,
                                        use_container_width=True,
                                        theme=None,
                                        config={'displayModeBar': False, 'staticPlot': True},
                                    )

                        # ── Gestionar, Completar, Editar o Eliminar Exámenes ──
                        st.markdown("---")
                        st.markdown("### 🗂️ Gestionar Exámenes (Completar, Editar Fecha/Datos o Eliminar)")
                        render_bloodwork_manager(
                            records=records,
                            member_id=member_obj.id,
                            gender=athlete_gender,
                            ranges=BLOODWORK_RANGES,
                            SessionLocal=SessionLocal,
                            BloodworkRecord=BloodworkRecord,
                            key_prefix=f"crm_mgr_{member_obj.id}",
                            is_coach=True,
                        )

                    else:
                        st.info(f"{selected_athlete} aún no tiene exámenes registrados. Ve a la pestaña 'Registrar Nuevo Examen' para cargar uno.")

                # ═══════════════════════════════════════════════════════════
                #  TAB: REGISTRAR NUEVO EXAMEN
                # ═══════════════════════════════════════════════════════════
                with tab_clin_new:
                    st.subheader("📥 Registrar Examen de Sangre y Marcadores")
                    from bloodwork_ui import render_bloodwork_upload_wizard

                    render_bloodwork_upload_wizard(
                        member_id=member_obj.id,
                        gender=athlete_gender,
                        ranges=BLOODWORK_RANGES,
                        SessionLocal=SessionLocal,
                        BloodworkRecord=BloodworkRecord,
                        key_prefix=f"crm_up_{member_obj.id}",
                        is_coach=True,
                        athlete_name=selected_athlete,
                    )

                    # ── Tabla de referencia rápida (Hombres y Mujeres Atletas) ──
                    st.markdown("---")
                    with st.expander("📖 Guía y Tabla de Rangos de Referencia (Hombres y Mujeres - Atletas de Resistencia)", expanded=False):
                        ref_html = generate_endurance_reference_table_html(gender=athlete_gender)
                        try:
                            st.html(ref_html)
                        except AttributeError:
                            st.markdown(ref_html, unsafe_allow_html=True)

            with tab_lac:
                tab_lac_history, tab_lac_new = st.tabs(["📊 Historial y Comparación", "📥 Registrar Nueva Prueba"])

                # --- TAB: HISTORIAL Y COMPARACIÓN ---
                with tab_lac_history:
                    st.subheader(f"Evolución de {selected_athlete}")

                    session = SessionLocal()
                    try:
                        tests = session.query(LactateTest).filter(LactateTest.member_id == member_obj.id).order_by(LactateTest.date.desc()).all()
                    except Exception as e:
                        tests = []
                        st.error(f"Error cargando pruebas: {e}")
                    finally:
                        session.close()

                    if tests:
                        # 1. Show history table
                        st.markdown("### Pruebas Registradas")
                        history_data = []
                        for t in tests:
                            history_data.append({
                                "id": t.id,
                                "Fecha": t.date.strftime("%Y-%m-%d"),
                                "Deporte": t.sport,
                                "Peso (kg)": t.weight or "",
                                "FTP/CP": t.ftp or "",
                                "LT1 Potencia": f"{t.lt1_power:.0f} W" if t.lt1_power else "",
                                "LT1 Pulso": f"{t.lt1_hr} lpm" if t.lt1_hr else "",
                                "LT2 Potencia": f"{t.lt2_power:.0f} W" if t.lt2_power else "",
                                "LT2 Pulso": f"{t.lt2_hr} lpm" if t.lt2_hr else "",
                                "CTL/ATL/TSB": f"{t.ctl or 0:.0f}/{t.atl or 0:.0f}/{t.tsb or 0:.0f}"
                            })
                        df_history = pd.DataFrame(history_data)

                        # Show dataframe
                        st.dataframe(df_history.drop(columns=["id"]), use_container_width=True, hide_index=True)

                        st.markdown("---")
                        st.markdown("### 📈 Superponer y Comparar Curvas")
                        st.info("Selecciona una o más pruebas del historial para visualizar y superponer sus curvas de rendimiento.")

                        # Selectbox/multiselect for comparison
                        test_options = {f"{t.date.strftime('%Y-%m-%d')} - {t.sport}": t.id for t in tests}
                        selected_tests = st.multiselect("Selecciona pruebas a comparar:", list(test_options.keys()), default=[list(test_options.keys())[0]])

                        if selected_tests:
                            selected_ids = [test_options[name] for name in selected_tests]

                            fig = make_subplots(specs=[[{"secondary_y": True}]])
                            lac_colors = ["#00EEFF", "#3B82F6", "#1D4ED8", "#60A5FA", "#2563EB"]
                            hr_colors = ["#FF3333", "#F87171", "#DC2626", "#FCA5A5", "#EF4444"]

                            session = SessionLocal()
                            try:
                                for idx, t_id in enumerate(selected_ids):
                                    t = session.query(LactateTest).filter(LactateTest.id == t_id).first()
                                    steps = session.query(LactateTestStep).filter(LactateTestStep.test_id == t_id).order_by(LactateTestStep.id).all()

                                    ignored_keywords = {"v4", "lt1", "lt2", "fatmax", "anaerobica", "anaeróbica", "aerobica", "aeróbica", "umbral"}
                                    valid_steps = [s for s in steps if str(s.step_number or "").strip().lower() not in ignored_keywords]

                                    df_steps = pd.DataFrame([{
                                        "step_number": s.step_number,
                                        "pot_rel": s.pot_rel or 0.0,
                                        "lactate": s.lactate if (s.lactate is not None and s.lactate <= 35.0) else None,
                                        "watts": s.watts if s.watts is not None else (0.0 if "reposo" in str(s.step_number or "").lower() else None),
                                        "heart_rate": s.heart_rate
                                    } for s in valid_steps])

                                    # Filter None for plotting and ensure sorted by intensity/watts
                                    df_plot = df_steps.dropna(subset=["lactate", "watts"]).sort_values("watts")
                                    df_hr_plot = df_steps.dropna(subset=["heart_rate", "watts"]).sort_values("watts")

                                    lac_color = lac_colors[idx % len(lac_colors)]
                                    hr_color = hr_colors[idx % len(hr_colors)]
                                    date_str = t.date.strftime("%Y-%m-%d")
                                    sport_str = t.sport

                                    # Define clean legend names based on comparison count
                                    lac_name = "Lactato" if len(selected_ids) == 1 else f"Lactato ({date_str})"
                                    hr_name = "Pulso" if len(selected_ids) == 1 else f"Pulso ({date_str})"

                                    # Add Lactate curve
                                    fig.add_trace(
                                        go.Scatter(
                                            x=df_plot["watts"], 
                                            y=df_plot["lactate"], 
                                            mode='lines+markers',
                                            name=lac_name,
                                            line=dict(color=lac_color, width=3),
                                            marker=dict(size=10, symbol='circle')
                                        ),
                                        secondary_y=False
                                    )

                                    # Add Heart Rate curve
                                    fig.add_trace(
                                        go.Scatter(
                                            x=df_hr_plot["watts"], 
                                            y=df_hr_plot["heart_rate"], 
                                            mode='lines+markers',
                                            name=hr_name,
                                            line=dict(color=hr_color, width=2, dash='dash'),
                                            marker=dict(size=14, symbol='triangle-up') # Larger red triangle markers
                                        ),
                                        secondary_y=True
                                    )

                                    # Cuando se comparan varias pruebas, rotular cada curva con su fecha en letra pequeña cerca de su pico máximo
                                    if len(selected_ids) > 1 and not df_plot.empty:
                                        peak_row = df_plot.loc[df_plot["lactate"].idxmax()]
                                        peak_watts = peak_row["watts"]
                                        peak_lac = peak_row["lactate"]
                                        formatted_date_str = t.date.strftime("%d/%m/%Y") if hasattr(t, "date") and t.date else date_str
                                        
                                        # Alternar desplazamiento para evitar solapes si coinciden picos
                                        offset_y = -22 - ((idx % 3) * 14)
                                        offset_x = 10 if (idx % 2 == 0) else -10

                                        fig.add_annotation(
                                            x=peak_watts,
                                            y=peak_lac,
                                            text=f"{formatted_date_str}",
                                            showarrow=True,
                                            arrowhead=1,
                                            arrowsize=0.8,
                                            arrowwidth=1,
                                            arrowcolor=lac_color,
                                            ax=offset_x,
                                            ay=offset_y,
                                            font=dict(color=lac_color, size=9, weight="bold"),
                                            bgcolor="rgba(18, 18, 18, 0.85)",
                                            bordercolor=lac_color,
                                            borderwidth=1,
                                            borderpad=2,
                                            xref="x",
                                            yref="y"
                                        )

                                    # Add horizontal yellow line at 4.0 mmol/L (V4 threshold)
                                    if idx == 0:
                                        fig.add_hline(
                                            y=4.0, 
                                            line_width=2, 
                                            line_dash="dash", 
                                            line_color="#FFD700", 
                                            annotation_text="4.0 mmol/L (V4)", 
                                            annotation_position="top left",
                                            annotation_font=dict(color="#FFD700", size=11, weight="bold")
                                        )

                                    # Calculate intersection point with the lactate curve at 4.0 mmol/L
                                    v4_power = None
                                    v4_hr = None

                                    lac_pts = df_plot.to_dict("records")
                                    for i in range(len(lac_pts) - 1):
                                        w1, l1 = lac_pts[i]["watts"], lac_pts[i]["lactate"]
                                        w2, l2 = lac_pts[i+1]["watts"], lac_pts[i+1]["lactate"]
                                        if (l1 <= 4.0 <= l2) or (l2 <= 4.0 <= l1):
                                            if l2 != l1:
                                                frac = (4.0 - l1) / (l2 - l1)
                                                v4_power = w1 + frac * (w2 - w1)
                                            else:
                                                v4_power = w1
                                            break

                                    if v4_power is None and len(lac_pts) >= 1:
                                        if t.lt2_power and (t.lt2_lactate is not None and abs(t.lt2_lactate - 4.0) < 0.6):
                                            v4_power = t.lt2_power
                                        elif abs(lac_pts[-1]["lactate"] - 4.0) < 0.4:
                                            v4_power = lac_pts[-1]["watts"]

                                    # Interpolate Heart Rate at v4_power
                                    if v4_power is not None:
                                        hr_pts = df_hr_plot.to_dict("records")
                                        for i in range(len(hr_pts) - 1):
                                            hw1, h1 = hr_pts[i]["watts"], hr_pts[i]["heart_rate"]
                                            hw2, h2 = hr_pts[i+1]["watts"], hr_pts[i+1]["heart_rate"]
                                            if (hw1 <= v4_power <= hw2) or (hw2 <= v4_power <= hw1):
                                                if hw2 != hw1:
                                                    h_frac = (v4_power - hw1) / (hw2 - hw1)
                                                    v4_hr = h1 + h_frac * (h2 - h1)
                                                else:
                                                    v4_hr = h1
                                                break
                                        if v4_hr is None and t.lt2_hr:
                                            v4_hr = float(t.lt2_hr)

                                        # Highlight intersection on single test view
                                        if len(selected_ids) == 1:
                                            # Vertical guide line from intersection
                                            fig.add_vline(
                                                x=v4_power,
                                                line_width=1.5,
                                                line_dash="dot",
                                                line_color="#FFD700",
                                                annotation_text=f"V4: {v4_power:.0f} W",
                                                annotation_position="top left",
                                                annotation_font=dict(color="#FFD700", size=11, weight="bold")
                                            )

                                            # Intersection point marker on lactate curve
                                            fig.add_trace(
                                                go.Scatter(
                                                    x=[v4_power],
                                                    y=[4.0],
                                                    mode='markers',
                                                    name='V4 (4 mmol)',
                                                    marker=dict(size=13, color='#FFD700', symbol='diamond', line=dict(color='#000000', width=1.5)),
                                                    showlegend=False
                                                ),
                                                secondary_y=False
                                            )

                                            # Lactate annotation at (v4_power, 4.0)
                                            fig.add_annotation(
                                                x=v4_power,
                                                y=4.0,
                                                text=f"<b>V4: {v4_power:.0f} W</b><br>4.0 mmol/L",
                                                showarrow=True,
                                                arrowhead=2,
                                                ax=0,
                                                ay=-35,
                                                font=dict(color="#FFD700", size=11, weight="bold"),
                                                bordercolor="#FFD700",
                                                borderwidth=1,
                                                borderpad=4,
                                                bgcolor="#121212",
                                                xref="x",
                                                yref="y"
                                            )

                                            # Heart rate annotation at (v4_power, v4_hr)
                                            if v4_hr is not None:
                                                fig.add_annotation(
                                                    x=v4_power,
                                                    y=v4_hr,
                                                    text=f"<b>Pulso V4: {v4_hr:.0f} lpm</b>",
                                                    showarrow=True,
                                                    arrowhead=2,
                                                    ax=0,
                                                    ay=35,
                                                    font=dict(color="#FF3366", size=11, weight="bold"),
                                                    bordercolor="#FF3366",
                                                    borderwidth=1,
                                                    borderpad=4,
                                                    bgcolor="#121212",
                                                    xref="x",
                                                    yref="y2"
                                                )

                                # Define title text with date and sport when only one test is selected
                                title_text = f"TEST DE LACTATO: {sport_str.upper()} - {date_str}" if len(selected_ids) == 1 else "COMPARACIÓN DE PRUEBAS DE LACTATO"
                                fig.update_layout(
                                    title=dict(
                                        text=title_text,
                                        x=0.5,
                                        xanchor='center',
                                        font=dict(color="#00EEFF", size=18, weight="bold")
                                    ),
                                    paper_bgcolor="#121212",
                                    plot_bgcolor="#121212",
                                    font_color="#FFFFFF",
                                    xaxis=dict(
                                        title="Potencia (watts) / Velocidad", 
                                        gridcolor="#333333", 
                                        showgrid=True,
                                        tickfont=dict(color="#FFFFFF")
                                    ),
                                    yaxis=dict(
                                        title=dict(
                                            text="Lactato (mmol/L)",
                                            font=dict(color="#00EEFF")
                                        ),
                                        gridcolor="#333333", 
                                        showgrid=True,
                                        tickfont=dict(color="#00EEFF"),
                                        fixedrange=True
                                    ),
                                    yaxis2=dict(
                                        title=dict(
                                            text="Pulso (bpm)",
                                            font=dict(color="#FF3366")
                                        ),
                                        showgrid=False,
                                        tickfont=dict(color="#FF3366"),
                                        overlaying="y",
                                        side="right",
                                        fixedrange=True
                                    ),
                                    legend=dict(
                                        bgcolor="rgba(0,0,0,0.5)",
                                        bordercolor="#00EEFF",
                                        borderwidth=1
                                    ),
                                    margin=dict(l=10, r=10, t=50, b=10)
                                )

                                st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
                                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False, 'staticPlot': True})
                                st.markdown("</div>", unsafe_allow_html=True)
                            except Exception as e:
                                st.error(f"Error cargando gráficos: {e}")
                            finally:
                                session.close()
                        else:
                            st.info("Selecciona al menos una prueba para graficar.")

                        # 2. Show threshold evolution over time
                        st.markdown("---")
                        st.markdown("### 📈 Evolución de Umbrales (LT1 y LT2)")

                        # Sort tests by date ascending for evolution line chart
                        tests_asc = sorted(tests, key=lambda x: x.date)
                        dates_evolution = [t.date.strftime("%Y-%m-%d") for t in tests_asc]
                        lt1_p_evolution = [t.lt1_power for t in tests_asc]
                        lt2_p_evolution = [t.lt2_power for t in tests_asc]
                        lt1_hr_evolution = [t.lt1_hr for t in tests_asc]
                        lt2_hr_evolution = [t.lt2_hr for t in tests_asc]

                        df_evo = pd.DataFrame({
                            "Fecha": dates_evolution,
                            "LT1 Potencia (W)": lt1_p_evolution,
                            "LT2 Potencia (W)": lt2_p_evolution,
                            "LT1 Pulso (bpm)": lt1_hr_evolution,
                            "LT2 Pulso (bpm)": lt2_hr_evolution
                        })

                        # Plotly lines for power evolution
                        fig_evo_p = px.line(df_evo, x="Fecha", y=["LT1 Potencia (W)", "LT2 Potencia (W)"], markers=True,
                                            color_discrete_map={"LT1 Potencia (W)": "#FFD700", "LT2 Potencia (W)": "#FF3333"})
                        fig_evo_p.update_layout(
                            title="Evolución de Potencia de Umbral (W)",
                            paper_bgcolor="#121212", plot_bgcolor="#121212", font_color="#FFFFFF",
                            dragmode=False,
                            xaxis=dict(gridcolor="#333333", fixedrange=True), yaxis=dict(gridcolor="#333333", fixedrange=True)
                        )

                        fig_evo_hr = px.line(df_evo, x="Fecha", y=["LT1 Pulso (bpm)", "LT2 Pulso (bpm)"], markers=True,
                                             color_discrete_map={"LT1 Pulso (bpm)": "#FFD700", "LT2 Pulso (bpm)": "#FF3333"})
                        fig_evo_hr.update_layout(
                            title="Evolución de Pulso de Umbral (bpm)",
                            paper_bgcolor="#121212", plot_bgcolor="#121212", font_color="#FFFFFF",
                            dragmode=False,
                            xaxis=dict(gridcolor="#333333", fixedrange=True), yaxis=dict(gridcolor="#333333", fixedrange=True)
                        )

                        col_evo1, col_evo2 = st.columns(2)
                        with col_evo1:
                            st.plotly_chart(fig_evo_p, use_container_width=True)
                        with col_evo2:
                            st.plotly_chart(fig_evo_hr, use_container_width=True)

                        # 3. Editar o Corregir Prueba
                        st.markdown("---")
                        with st.expander("✏️ Editar o Corregir una Prueba Existente", expanded=False):
                            edit_test_map = {f"{t.date.strftime('%d/%m/%Y')} - {t.sport} (ID: {t.id})": t.id for t in tests}
                            sel_edit_label = st.selectbox("Selecciona la prueba a editar:", list(edit_test_map.keys()), key="lac_edit_sel")
                            selected_test_id = edit_test_map[sel_edit_label]

                            s_edit = SessionLocal()
                            try:
                                t_to_edit = s_edit.query(LactateTest).filter(LactateTest.id == selected_test_id).first()
                                steps_to_edit = s_edit.query(LactateTestStep).filter(LactateTestStep.test_id == selected_test_id).order_by(LactateTestStep.id).all()

                                if t_to_edit:
                                    st.markdown("##### 📋 Cabecera / Metadatos de la Prueba")
                                    ec1, ec2, ec3 = st.columns(3)
                                    with ec1:
                                        ed_date = st.date_input("Fecha:", value=t_to_edit.date or datetime.now().date(), key=f"ed_date_{selected_test_id}")
                                        sport_opts = ["Ciclismo", "Running"]
                                        curr_sport_idx = sport_opts.index(t_to_edit.sport) if t_to_edit.sport in sport_opts else 0
                                        ed_sport = st.selectbox("Deporte:", sport_opts, index=curr_sport_idx, key=f"ed_sport_{selected_test_id}")
                                        ed_weight = st.number_input("Peso (kg):", value=float(t_to_edit.weight or 0.0), step=0.1, key=f"ed_weight_{selected_test_id}")
                                        ed_ftp = st.number_input("FTP o Umbral CP (W):", value=float(t_to_edit.ftp or 0.0), step=5.0, key=f"ed_ftp_{selected_test_id}")
                                        ed_temp = st.number_input("Temperatura (°C):", value=float(t_to_edit.temperature or 18.0), step=1.0, key=f"ed_temp_{selected_test_id}")

                                    with ec2:
                                        ed_ctl = st.number_input("CTL (Fitness):", value=float(t_to_edit.ctl or 0.0), step=1.0, key=f"ed_ctl_{selected_test_id}")
                                        ed_atl = st.number_input("ATL (Fatiga):", value=float(t_to_edit.atl or 0.0), step=1.0, key=f"ed_atl_{selected_test_id}")
                                        ed_tsb = st.number_input("TSB (Forma):", value=float(t_to_edit.tsb or 0.0), step=1.0, key=f"ed_tsb_{selected_test_id}")
                                        ed_breakfast = st.text_input("Desayuno / Ingesta previa:", value=t_to_edit.breakfast or "", key=f"ed_bk_{selected_test_id}")
                                        ed_duration = st.text_input("Duración total / protocolo:", value=t_to_edit.duration or "", key=f"ed_dur_{selected_test_id}")
                                        ed_intensity = st.text_input("Intensidad percibida:", value=t_to_edit.intensity or "", key=f"ed_int_{selected_test_id}")

                                    with ec3:
                                        ed_sim = st.text_input("Rodillo / Simulador:", value=t_to_edit.simulator or "", key=f"ed_sim_{selected_test_id}")
                                        ed_meter = st.text_input("Lactímetro usado:", value=t_to_edit.lactate_meter or "", key=f"ed_meter_{selected_test_id}")
                                        ed_shoes = st.text_input("Bici o Zapatillas:", value=t_to_edit.bike_or_shoes or "", key=f"ed_shoes_{selected_test_id}")
                                        ed_power_src = st.text_input("Fuente de Potencia / Sensor:", value=t_to_edit.power_source or "", key=f"ed_psrc_{selected_test_id}")
                                        ed_last_tr = st.text_input("Último entrenamiento previo:", value=t_to_edit.last_training or "", key=f"ed_ltr_{selected_test_id}")

                                    st.markdown("---")
                                    st.markdown("##### 🪜 Escalones del Test (Valores por Fase)")
                                    st.caption("Puedes modificar directamente cualquier valor de la tabla o agregar nuevos escalones.")

                                    steps_raw_data = []
                                    for s in steps_to_edit:
                                        dur_min = round(s.duration / 60.0, 2) if s.duration is not None else None
                                        steps_raw_data.append({
                                            "NÚMERO DE PASO": s.step_number or "",
                                            "POTENCIA RELATIVA (W/KG)": float(s.pot_rel) if s.pot_rel is not None else None,
                                            "LACTATO (MMOL)": float(s.lactate) if s.lactate is not None else None,
                                            "POTENCIA (WATTS)": float(s.watts) if s.watts is not None else None,
                                            "FRECUENCIA CARDÍACA (BPM)": int(s.heart_rate) if s.heart_rate is not None else None,
                                            "DURACIÓN (MINUTOS)": dur_min,
                                            "RPE (ESFUERZO)": float(s.rpe) if s.rpe is not None else None
                                        })

                                    df_steps_edit = pd.DataFrame(steps_raw_data)
                                    edited_steps_grid = st.data_editor(
                                        df_steps_edit,
                                        use_container_width=True,
                                        num_rows="dynamic",
                                        key=f"grid_edit_{selected_test_id}"
                                    )

                                    st.markdown("---")
                                    st.markdown("##### 🎯 Definición de Umbrales (LT1 y LT2)")
                                    col_ut1, col_ut2 = st.columns(2)
                                    with col_ut1:
                                        st.markdown("<h5 style='color: #FFD700;'>LT1 (Umbral Aeróbico)</h5>", unsafe_allow_html=True)
                                        ed_lt1_p = st.number_input("Potencia / Velocidad LT1:", value=float(t_to_edit.lt1_power or 0.0), key=f"ed_lt1_p_{selected_test_id}")
                                        ed_lt1_hr = st.number_input("Pulso LT1 (bpm):", value=int(t_to_edit.lt1_hr or 0), key=f"ed_lt1_hr_{selected_test_id}")
                                        ed_lt1_lac = st.number_input("Lactato LT1 (mmol/L):", value=float(t_to_edit.lt1_lactate or 0.0), step=0.1, key=f"ed_lt1_lac_{selected_test_id}")

                                    with col_ut2:
                                        st.markdown("<h5 style='color: #FF3333;'>LT2 (Umbral Anaeróbico / FTP)</h5>", unsafe_allow_html=True)
                                        ed_lt2_p = st.number_input("Potencia / Velocidad LT2:", value=float(t_to_edit.lt2_power or 0.0), key=f"ed_lt2_p_{selected_test_id}")
                                        ed_lt2_hr = st.number_input("Pulso LT2 (bpm):", value=int(t_to_edit.lt2_hr or 0), key=f"ed_lt2_hr_{selected_test_id}")
                                        ed_lt2_lac = st.number_input("Lactato LT2 (mmol/L):", value=float(t_to_edit.lt2_lactate or 0.0), step=0.1, key=f"ed_lt2_lac_{selected_test_id}")

                                    st.markdown("---")
                                    if st.button("💾 Guardar Cambios en la Prueba", type="primary", key=f"btn_save_lac_{selected_test_id}"):
                                        try:
                                            t_to_edit.date = ed_date
                                            t_to_edit.sport = ed_sport
                                            t_to_edit.weight = ed_weight
                                            t_to_edit.ftp = ed_ftp
                                            t_to_edit.temperature = ed_temp
                                            t_to_edit.ctl = ed_ctl
                                            t_to_edit.atl = ed_atl
                                            t_to_edit.tsb = ed_tsb
                                            t_to_edit.breakfast = ed_breakfast if ed_breakfast else None
                                            t_to_edit.duration = ed_duration if ed_duration else None
                                            t_to_edit.intensity = ed_intensity if ed_intensity else None
                                            t_to_edit.simulator = ed_sim if ed_sim else None
                                            t_to_edit.lactate_meter = ed_meter if ed_meter else None
                                            t_to_edit.bike_or_shoes = ed_shoes if ed_shoes else None
                                            t_to_edit.power_source = ed_power_src if ed_power_src else None
                                            t_to_edit.last_training = ed_last_tr if ed_last_tr else None

                                            t_to_edit.lt1_power = ed_lt1_p
                                            t_to_edit.lt1_hr = ed_lt1_hr
                                            t_to_edit.lt1_lactate = ed_lt1_lac
                                            t_to_edit.lt2_power = ed_lt2_p
                                            t_to_edit.lt2_hr = ed_lt2_hr
                                            t_to_edit.lt2_lactate = ed_lt2_lac

                                            # Recreate steps from edited table
                                            s_edit.query(LactateTestStep).filter(LactateTestStep.test_id == selected_test_id).delete()
                                            s_edit.flush()

                                            for _, row in edited_steps_grid.iterrows():
                                                step_num = str(row.get("NÚMERO DE PASO") or "").strip()
                                                if not step_num:
                                                    continue
                                                dur_sec = None
                                                if row.get("DURACIÓN (MINUTOS)") is not None and not pd.isna(row.get("DURACIÓN (MINUTOS)")):
                                                    try:
                                                        dur_sec = int(float(row.get("DURACIÓN (MINUTOS)")) * 60)
                                                    except:
                                                        pass
                                                
                                                def _clean_num(val, is_int=False):
                                                    if val is None or pd.isna(val):
                                                        return None
                                                    try:
                                                        return int(val) if is_int else float(val)
                                                    except:
                                                        return None

                                                new_step = LactateTestStep(
                                                    test_id=selected_test_id,
                                                    step_number=step_num,
                                                    pot_rel=_clean_num(row.get("POTENCIA RELATIVA (W/KG)")),
                                                    lactate=_clean_num(row.get("LACTATO (MMOL)")),
                                                    watts=_clean_num(row.get("POTENCIA (WATTS)")),
                                                    heart_rate=_clean_num(row.get("FRECUENCIA CARDÍACA (BPM)"), is_int=True),
                                                    duration=dur_sec,
                                                    rpe=_clean_num(row.get("RPE (ESFUERZO)"))
                                                )
                                                s_edit.add(new_step)

                                            s_edit.commit()
                                            st.success("🎉 ¡Prueba de lactato actualizada exitosamente!")
                                            st.rerun()
                                        except Exception as err_save:
                                            s_edit.rollback()
                                            st.error(f"Error al guardar cambios: {err_save}")
                            finally:
                                s_edit.close()

                        # 4. Eliminar Prueba
                        with st.expander("🗑️ Eliminar una Prueba de Lactato", expanded=False):
                            del_test_map = {f"{t.date.strftime('%d/%m/%Y')} - {t.sport} (ID: {t.id})": t.id for t in tests}
                            sel_del_label = st.selectbox("Selecciona la prueba que deseas eliminar:", list(del_test_map.keys()), key="lac_del_sel")
                            selected_del_id = del_test_map[sel_del_label]

                            col_d1, col_d2 = st.columns([1, 2])
                            with col_d1:
                                confirm_del = st.checkbox("Confirmo la eliminación definitiva", key=f"lac_confirm_del_{selected_del_id}")
                                if st.button("🗑️ Eliminar Prueba Definitivamente", type="primary", key=f"lac_btn_del_{selected_del_id}", disabled=not confirm_del):
                                    s_del = SessionLocal()
                                    try:
                                        t_del = s_del.query(LactateTest).filter(LactateTest.id == selected_del_id).first()
                                        if t_del:
                                            s_del.query(LactateTestStep).filter(LactateTestStep.test_id == selected_del_id).delete()
                                            s_del.delete(t_del)
                                            s_del.commit()
                                            st.success("✅ Prueba de lactato eliminada correctamente.")
                                            st.rerun()
                                    except Exception as del_err:
                                        s_del.rollback()
                                        st.error(f"Error al eliminar la prueba: {del_err}")
                                    finally:
                                        s_del.close()
                    else:
                        st.info("Este atleta aún no tiene pruebas de lactato registradas. Ve a la pestaña 'Registrar Nueva Prueba' para cargar una.")

                # --- TAB: REGISTRAR NUEVA PRUEBA ---
                with tab_lac_new:
                    st.subheader("Cargar Datos de Test de Lactato")

                    # Form values inputs
                    col_in1, col_in2 = st.columns(2)
                    with col_in1:
                        test_sport = st.selectbox("Deporte:", ["Ciclismo", "Running"])
                        input_method = st.radio("Método de entrada de datos:", ["Copiar y Pegar Celdas (TSV)", "Subir Archivo Excel (.xlsx)"], horizontal=True)
                    with col_in2:
                        test_date = st.date_input("Fecha de la prueba:", datetime.now().date())

                    parsed_header = {}
                    parsed_steps = []

                    if input_method == "Copiar y Pegar Celdas (TSV)":
                        tsv_data = st.text_area("Pega las celdas aquí (Copia directamente el bloque de celdas desde Google Sheets o Excel):", height=200, placeholder="ESCALON\tPOT/REL\tLACTATO\tPOWER\t...\nReposo\t0\t1.2\t0\t...\n1\t2.03\t1.4\t138\t...")
                        if tsv_data:
                            try:
                                parsed_header, parsed_steps = lactate_parser.parse_tsv_text(tsv_data)
                            except Exception as parse_err:
                                st.error(f"Error procesando el texto pegado: {parse_err}")
                    else:
                        uploaded_xlsx = st.file_uploader("Sube el archivo Excel de la prueba (.xlsx):", type=["xlsx"])
                        if uploaded_xlsx:
                            try:
                                # Write temporarily
                                temp_xlsx = f"temp_lactate_{uploaded_xlsx.name}"
                                with open(temp_xlsx, "wb") as f:
                                    f.write(uploaded_xlsx.getbuffer())

                                parsed_header, parsed_steps = lactate_parser.parse_excel_file(temp_xlsx)

                                # Clean up temp
                                try: os.remove(temp_xlsx)
                                except: pass
                            except Exception as parse_err:
                                st.error(f"Error procesando el archivo Excel: {parse_err}")

                    if parsed_steps:
                        st.success("✅ ¡Datos leídos exitosamente! Revisa los detalles abajo antes de guardar.")

                        # Merge parsed values with default inputs
                        st.markdown("### 📋 Cabecera / Metadatos del Test")

                        col_m1, col_m2, col_m3 = st.columns(3)
                        with col_m1:
                            weight_val = parsed_header.get("weight") or 0.0
                            test_weight = st.number_input("Peso (kg):", value=float(weight_val), step=0.1)

                            ftp_val = parsed_header.get("ftp") or 0.0
                            test_ftp = st.number_input("FTP o Umbral CP previo (W):", value=float(ftp_val), step=5.0)

                            temp_val = parsed_header.get("temperature") or 18.0
                            test_temperature = st.number_input("Temperatura (°C):", value=float(temp_val), step=1.0)

                        with col_m2:
                            ctl_val = parsed_header.get("ctl") or 0.0
                            test_ctl = st.number_input("CTL (Fitness):", value=float(ctl_val), step=1.0)

                            atl_val = parsed_header.get("atl") or 0.0
                            test_atl = st.number_input("ATL (Fatiga):", value=float(atl_val), step=1.0)

                            tsb_val = parsed_header.get("tsb") or 0.0
                            test_tsb = st.number_input("TSB (Forma):", value=float(tsb_val), step=1.0)

                        with col_m3:
                            test_simulator = st.text_input("Simulador / Rodillo:", value=parsed_header.get("simulator") or "")
                            test_lactate_meter = st.text_input("Medidor de Lactato:", value=parsed_header.get("lactate_meter") or "")
                            test_bike_or_shoes = st.text_input("Bicicleta / Zapatillas:", value=parsed_header.get("bike_or_shoes") or "")
                            test_power_source = st.text_input("Fuente de Potencia:", value=parsed_header.get("power_source") or "")

                        col_m4, col_m5 = st.columns(2)
                        with col_m4:
                            test_breakfast = st.text_area("Desayuno / Nutrición previa:", value=parsed_header.get("breakfast") or "", height=80)
                        with col_m5:
                            test_last_training = st.text_input("Último entrenamiento realizado:", value=parsed_header.get("last_training") or "")
                            col_m5_1, col_m5_2 = st.columns(2)
                            with col_m5_1:
                                test_duration = st.text_input("Duración de la sesión:", value=parsed_header.get("duration") or "")
                            with col_m5_2:
                                test_intensity = st.text_input("Intensidad percibida global:", value=parsed_header.get("intensity") or "")

                        # Table editor for step data
                        st.markdown("### 📊 Escalones del Test")
                        st.info("Puedes modificar los valores directamente en la tabla si hay errores de lectura.")

                        # Convert duration from seconds to minutes for display in editor
                        for s in parsed_steps:
                            if s.get("duration") is not None:
                                try:
                                    s["duration"] = round(float(s["duration"]) / 60.0, 2)
                                except:
                                    pass

                        # Convert parsed steps list of dicts to DataFrame for st.data_editor
                        df_steps_input = pd.DataFrame(parsed_steps)

                        # Columns formatting
                        columns_order = ["step_number", "pot_rel", "lactate", "watts", "heart_rate", "duration", "rpe"]
                        for col in columns_order:
                            if col not in df_steps_input.columns:
                                df_steps_input[col] = None
                        df_steps_input = df_steps_input[columns_order]

                        # Rename columns to uppercase Spanish names for a premium look
                        rename_dict = {
                            "step_number": "NÚMERO DE PASO",
                            "pot_rel": "POTENCIA RELATIVA (W/KG)",
                            "lactate": "LACTATO (MMOL)",
                            "watts": "POTENCIA (WATTS)",
                            "heart_rate": "FRECUENCIA CARDÍACA (BPM)",
                            "duration": "DURACIÓN (MINUTOS)",
                            "rpe": "RPE (ESFUERZO)"
                        }
                        df_steps_input.rename(columns=rename_dict, inplace=True)

                        # Show interactive data editor
                        edited_df = st.data_editor(df_steps_input, use_container_width=True, num_rows="dynamic")

                        # Map Spanish column names back to standard database keys for logic & storage
                        reverse_rename_dict = {v: k for k, v in rename_dict.items()}
                        edited_df_renamed = edited_df.rename(columns=reverse_rename_dict)

                        # Recalculate thresholds based on edited table data
                        edited_steps_list = edited_df_renamed.to_dict("records")

                        # Convert duration from minutes back to seconds for DB storage
                        for s in edited_steps_list:
                            if s.get("duration") is not None:
                                try:
                                    s["duration"] = int(float(s["duration"]) * 60)
                                except:
                                    s["duration"] = None

                        # Filter out rows with all None
                        edited_steps_list = [s for s in edited_steps_list if s.get("step_number")]

                        if edited_steps_list:
                            # Suggested thresholds from logic
                            sug_lt1, sug_lt2 = lactate_parser.estimate_thresholds(edited_steps_list)

                            st.markdown("---")
                            st.markdown("### 🎯 Definición de Umbrales (LT1 y LT2)")

                            # Dropdowns of step options
                            step_labels = [s.get("step_number") for s in edited_steps_list]

                            sug_lt1_idx = step_labels.index(sug_lt1.get("step_number")) if sug_lt1 and sug_lt1.get("step_number") in step_labels else 0
                            sug_lt2_idx = step_labels.index(sug_lt2.get("step_number")) if sug_lt2 and sug_lt2.get("step_number") in step_labels else len(step_labels)-1

                            col_t1, col_t2 = st.columns(2)

                            with col_t1:
                                st.markdown("<h4 style='color: #FFD700;'>LT1 (Umbral Aeróbico)</h4>", unsafe_allow_html=True)
                                selected_lt1_step = st.selectbox("Seleccionar Escalón LT1:", step_labels, index=sug_lt1_idx, key="sel_lt1")

                                # Fetch values from selected step
                                lt1_step_data = next((s for s in edited_steps_list if s.get("step_number") == selected_lt1_step), {})

                                lt1_power = st.number_input("Potencia/Velocidad LT1:", value=float(lt1_step_data.get("watts") or 0.0), key="lt1_pow_input")
                                lt1_hr = st.number_input("Pulso LT1 (bpm):", value=int(lt1_step_data.get("heart_rate") or 0), key="lt1_hr_input")
                                lt1_lactate = st.number_input("Lactato LT1 (mmol/L):", value=float(lt1_step_data.get("lactate") or 0.0), step=0.1, key="lt1_lac_input")

                            with col_t2:
                                st.markdown("<h4 style='color: #FF3333;'>LT2 (Umbral Anaeróbico / FTP)</h4>", unsafe_allow_html=True)
                                selected_lt2_step = st.selectbox("Seleccionar Escalón LT2:", step_labels, index=sug_lt2_idx, key="sel_lt2")

                                # Fetch values from selected step
                                lt2_step_data = next((s for s in edited_steps_list if s.get("step_number") == selected_lt2_step), {})

                                lt2_power = st.number_input("Potencia/Velocidad LT2:", value=float(lt2_step_data.get("watts") or 0.0), key="lt2_pow_input")
                                lt2_hr = st.number_input("Pulso LT2 (bpm):", value=int(lt2_step_data.get("heart_rate") or 0), key="lt2_hr_input")
                                lt2_lactate = st.number_input("Lactato LT2 (mmol/L):", value=float(lt2_step_data.get("lactate") or 0.0), step=0.1, key="lt2_lac_input")

                            st.markdown("---")

                            if st.button("💾 Guardar Prueba de Lactato", type="primary"):
                                session = SessionLocal()
                                try:
                                    # Verify member still exists
                                    m = session.query(Member).filter(Member.name == selected_athlete).first()
                                    if not m:
                                        st.error("El deportista seleccionado no existe.")
                                        session.close()
                                        st.stop()

                                    new_test = LactateTest(
                                        member_id=m.id,
                                        date=test_date,
                                        sport=test_sport,
                                        simulator=test_simulator,
                                        lactate_meter=test_lactate_meter,
                                        bike_or_shoes=test_bike_or_shoes,
                                        power_source=test_power_source,
                                        weight=test_weight,
                                        ftp=test_ftp,
                                        temperature=test_temperature,
                                        ctl=test_ctl,
                                        atl=test_atl,
                                        tsb=test_tsb,
                                        breakfast=test_breakfast,
                                        duration=test_duration,
                                        intensity=test_intensity,
                                        last_training=test_last_training,

                                        lt1_power=lt1_power,
                                        lt1_hr=lt1_hr,
                                        lt1_lactate=lt1_lactate,
                                        lt2_power=lt2_power,
                                        lt2_hr=lt2_hr,
                                        lt2_lactate=lt2_lactate
                                    )
                                    session.add(new_test)
                                    session.flush() # Populate new_test.id

                                    # Add steps
                                    for s in edited_steps_list:
                                        new_step = LactateTestStep(
                                            test_id=new_test.id,
                                            step_number=s.get("step_number"),
                                            pot_rel=lactate_parser.parse_float(s.get("pot_rel")),
                                            lactate=lactate_parser.parse_float(s.get("lactate")),
                                            watts=lactate_parser.parse_float(s.get("watts")),
                                            heart_rate=lactate_parser.parse_int(s.get("heart_rate")),
                                            duration=lactate_parser.parse_int(s.get("duration")),
                                            rpe=lactate_parser.parse_float(s.get("rpe"))
                                        )
                                        session.add(new_step)

                                    session.commit()
                                    st.success(f"🎉 ¡La prueba del {test_date} para {selected_athlete} fue guardada exitosamente!")
                                    st.balloons()
                                    session.close()
                                    # Rerun to refresh list
                                    st.rerun()
                                except Exception as save_err:
                                    session.rollback()
                                    st.error(f"Error al guardar la prueba de lactato: {save_err}")
                                finally:
                                    session.close()
                    else:
                        st.info("Pega datos tabulados o sube un archivo Excel para previsualizar los resultados del test.")

            with tab_sleep:
                session_sleep = SessionLocal()
                try:
                    sleep_records = session_sleep.query(SleepRecord).filter(
                        SleepRecord.member_id == member_obj.id
                    ).order_by(SleepRecord.date.asc()).all()
                except Exception as e:
                    sleep_records = []
                finally:
                    session_sleep.close()

                if sleep_records:
                    meses_es = {1: "ENE", 2: "FEB", 3: "MAR", 4: "ABR", 5: "MAY", 6: "JUN", 7: "JUL", 8: "AGO", 9: "SEP", 10: "OCT", 11: "NOV", 12: "DIC"}
                    def format_date_es(d):
                        if isinstance(d, str):
                            try: d = datetime.strptime(d.split()[0], "%Y-%m-%d")
                            except: pass
                        if hasattr(d, "month"): return f"{d.day} {meses_es[d.month]}"
                        return str(d)

                    df_history = pd.DataFrame([{
                        "Fecha": format_date_es(r.date),
                        "Score (SDS)": r.sds_score,
                        "Categoría": r.clinical_category
                    } for r in sleep_records])

                    # Crear gráfico adaptado al CRM (Dark Mode) con bandas sombreadas garantizadas
                    fig = go.Figure()
                    _sds_bands = [
                        (-0.5, 4.5, "rgba(0, 230, 118, 0.20)", "Óptimo (0-4)", "#00FF88"),
                        (4.5, 7.5, "rgba(0, 176, 255, 0.18)", "Leve (5-7)", "#33C1FF"),
                        (7.5, 10.5, "rgba(255, 165, 0, 0.20)", "Moderado (8-10)", "#FFB347"),
                        (10.5, 17.5, "rgba(255, 75, 75, 0.22)", "Severo (11-17)", "#FF4B4B"),
                    ]
                    for _by0, _by1, _bfill, _blbl, _bcol in _sds_bands:
                        fig.add_trace(go.Scatter(
                            x=[0.0, 1.0, 1.0, 0.0, 0.0],
                            y=[_by0, _by0, _by1, _by1, _by0],
                            xaxis="x2",
                            mode="none",
                            fill="toself",
                            fillcolor=_bfill,
                            hoverinfo="skip",
                            showlegend=False,
                        ))
                        fig.add_annotation(
                            x=0.015,
                            y=(_by0 + _by1) * 0.5,
                            xref="paper",
                            yref="y",
                            text=f"<b>{_blbl}</b>",
                            showarrow=False,
                            xanchor="left",
                            yanchor="middle",
                            font=dict(color=_bcol, size=10),
                            bgcolor="rgba(12, 16, 24, 0.72)",
                            borderpad=2,
                        )
                    fig.add_trace(go.Scatter(
                        x=df_history["Fecha"],
                        y=df_history["Score (SDS)"],
                        xaxis="x",
                        mode="lines+markers",
                        line=dict(width=3, color="#00EEFF"),
                        marker=dict(symbol="circle", size=10, line=dict(width=2, color="#121212"), color="#00EEFF"),
                        showlegend=False,
                    ))

                    fig.update_layout(
                        title=dict(text=f"EVOLUCIÓN DE SUEÑO: {selected_athlete}", x=0.5, xanchor='center', font=dict(size=18, color="#00EEFF", weight="bold")),
                        paper_bgcolor="#121212",
                        plot_bgcolor="rgba(0,0,0,0)",
                        font_color="#FFFFFF",
                        margin=dict(l=5, r=5, t=60, b=5),
                        dragmode=False,
                        yaxis=dict(range=[18, -1], title=dict(text="SCORE (SDS)", font=dict(color="#00EEFF"), standoff=0), fixedrange=True, showgrid=True, gridcolor="rgba(255,255,255,0.10)", tickfont=dict(color="#FFFFFF"), ticks=""),
                        xaxis=dict(title=dict(text="FECHA", font=dict(color="#00EEFF"), standoff=0), fixedrange=True, showgrid=False, tickfont=dict(color="#FFFFFF"), type="category", ticks=""),
                        xaxis2=dict(overlaying="x", range=[0.0, 1.0], visible=False, showgrid=False, zeroline=False, fixedrange=True),
                        showlegend=False,
                    )

                    st.plotly_chart(fig, use_container_width=True, theme=None, config={'displayModeBar': False, 'staticPlot': True})
                else:
                    st.info(f"El atleta {selected_athlete} aún no tiene registros de sueño guardados.")

            # ── INTEGRACIÓN: Último Hemograma + Última Prueba de Lactato ──
            if selected_athlete != "-- Seleccionar --":
                session_int = SessionLocal()
                m_int = session_int.query(Member).filter(Member.name == selected_athlete).first()
                if m_int:
                    from bloodwork_constants import ALL_MARKER_KEYS, get_bloodwork_ranges, classify_bloodwork_value
                    ath_gender = getattr(m_int, "gender", None) or "Hombre"
                    _BW_RANGES = get_bloodwork_ranges(ath_gender)

                    with st.expander("🩸 Último Hemograma + 🧪 Última Prueba de Lactato", expanded=False):
                        col_bw, col_lac = st.columns(2)

                        with col_bw:
                            st.markdown(f"**🩸 Último Hemograma** <span style='font-size:0.8rem; color:#00EEFF;'>({ath_gender})</span>", unsafe_allow_html=True)
                            try:
                                last_bw = session_int.query(BloodworkRecord).filter(
                                    BloodworkRecord.member_id == m_int.id
                                ).order_by(BloodworkRecord.date.desc()).first()

                                if last_bw:
                                    bw_date_str = last_bw.date.strftime("%d/%m/%Y") if last_bw.date else "—"
                                    bw_html = f'<div style="background:#161625; border:1px solid #00EEFF33; border-radius:8px; padding:12px; font-size:0.85rem; max-height:340px; overflow-y:auto;">'
                                    bw_html += f'<span style="color:#00EEFF; font-weight:bold;">📅 {bw_date_str}</span><br>'
                                    for key in ALL_MARKER_KEYS:
                                        val = getattr(last_bw, key, None)
                                        if val is not None:
                                            label, color = classify_bloodwork_value(key, val, ath_gender)
                                            val_str = f"{val:.1f}" if isinstance(val, (int, float)) else str(val)
                                            bw_html += f'<span style="color:{color};">●</span> <span style="color:#aaa;">{_BW_RANGES[key]["name"]}:</span> <span style="color:#fff; font-weight:bold;">{val_str}</span> <span style="color:#666; font-size:0.75rem;">{_BW_RANGES[key]["unit"]}</span> <span style="color:{color}; font-size:0.7rem; font-weight:bold;">[{label}]</span><br>'
                                    bw_html += '</div>'
                                    st.markdown(bw_html, unsafe_allow_html=True)
                                else:
                                    st.caption("Sin hemogramas registrados.")
                            except Exception:
                                st.caption("Sin datos de hemograma.")

                        with col_lac:
                            st.markdown("**🧪 Última Prueba de Lactato**")
                            try:
                                last_lac = session_int.query(LactateTest).filter(
                                    LactateTest.member_id == m_int.id
                                ).order_by(LactateTest.date.desc()).first()

                                if last_lac:
                                    lac_date_str = last_lac.date.strftime("%d/%m/%Y") if last_lac.date else "—"
                                    lac_html = f'<div style="background:#161625; border:1px solid #00EEFF33; border-radius:8px; padding:12px; font-size:0.85rem;">'
                                    lac_html += f'<span style="color:#00EEFF; font-weight:bold;">📅 {lac_date_str} — {last_lac.sport or ""}</span><br>'
                                    if last_lac.lt1_power:
                                        lac_html += f'<span style="color:#FFD700;">LT1:</span> <span style="color:#fff; font-weight:bold;">{last_lac.lt1_power:.0f} W</span>'
                                        if last_lac.lt1_hr:
                                            lac_html += f' · <span style="color:#FF3366;">{last_lac.lt1_hr} lpm</span>'
                                        if last_lac.lt1_lactate:
                                            lac_html += f' · <span style="color:#00EEFF;">{last_lac.lt1_lactate:.1f} mmol</span>'
                                        lac_html += '<br>'
                                    if last_lac.lt2_power:
                                        lac_html += f'<span style="color:#FF3333;">LT2:</span> <span style="color:#fff; font-weight:bold;">{last_lac.lt2_power:.0f} W</span>'
                                        if last_lac.lt2_hr:
                                            lac_html += f' · <span style="color:#FF3366;">{last_lac.lt2_hr} lpm</span>'
                                        if last_lac.lt2_lactate:
                                            lac_html += f' · <span style="color:#00EEFF;">{last_lac.lt2_lactate:.1f} mmol</span>'
                                        lac_html += '<br>'
                                    if last_lac.weight:
                                        lac_html += f'<span style="color:#aaa;">Peso:</span> <span style="color:#fff;">{last_lac.weight:.1f} kg</span><br>'
                                    lac_html += '</div>'
                                    st.markdown(lac_html, unsafe_allow_html=True)
                                else:
                                    st.caption("Sin pruebas de lactato registradas.")
                            except Exception:
                                st.caption("Sin datos de lactato.")
                session_int.close()

                session.close()

elif page == "🏁 Estrategias de Carrera":
    _RS_BUILD_TAG = "2.35"
    try:
        import importlib
        if st.session_state.get("_rs_loaded_build") != _RS_BUILD_TAG:
            # Recargar en orden estricto de dependencias (de hojas hacia UI) para evitar
            # ImportError cuando un módulo nuevo agrega constantes importadas por la UI.
            _ordered_mods = [
                "weather_service",
                "interactive_course_charts",
                "race_strategy_engine",
                "running_strategy_engine",
                "cda_estimator",
                "fit_race_exporter",
                "fit_export_ui",
                "running_strategy_ui",
                "race_strategy_ui",
            ]
            for _mname in _ordered_mods:
                _mod = importlib.import_module(_mname)
                importlib.reload(_mod)
            st.session_state["_rs_loaded_build"] = _RS_BUILD_TAG
        import race_strategy_ui
        race_strategy_ui.render_race_strategy_page()
    except Exception as _rs_err:
        st.error(f"⚠️ Se produjo un inconveniente al actualizar Estrategias de Carrera ({type(_rs_err).__name__}).")
        st.caption("Esto puede ocurrir durante una actualización en vivo de la plataforma. Pulsa el botón para recargar limpio:")
        if st.button("🔄 Recargar Estrategias de Carrera", type="primary", key="rs_recover_reload_btn"):
            st.session_state.pop("_rs_loaded_build", None)
            st.cache_data.clear()
            st.rerun()

elif page == "Wolfy AI Coach":
    session = SessionLocal()
    try:
        active_athletes = session.query(Member).order_by(Member.name).all()
        ath_dict = {f"{m.name} ({m.gender or 'Hombre'} - {m.group or 'AlphaX'})": m.id for m in active_athletes}
        if ath_dict:
            sel_ath_label = st.selectbox("🎯 Seleccionar atleta para el análisis de Wolfy:", list(ath_dict.keys()), key="wolfy_admin_athlete")
            selected_member_id = ath_dict[sel_ath_label]
            import wolfy_bot
            wolfy_bot.render_wolfy_tab(selected_member_id, is_admin=True)
        else:
            st.info("No hay atletas registrados en el CRM.")
    finally:
        session.close()



