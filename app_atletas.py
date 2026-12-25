import streamlit as st
from datetime import date, datetime, timedelta
import html as _html
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import hashlib
import unicodedata
from streamlit_cookies_controller import CookieController
from logo_base64 import SIMBOLO_B64, TEXTO_BLANCO_B64
import urllib.parse
from sqlalchemy import text
from password_reset_service import (
    MIN_PASSWORD_LEN,
    is_email_recovery_available,
    lookup_account_hint_by_name,
    request_email_reset_code,
    resolve_account_by_email,
    verify_crm_identity_and_set_password,
    verify_email_reset_code_and_set_password,
)
from security_utils import (
    ATHLETE_COOKIE_NAME,
    check_rate_limit,
    clear_rate_limit,
    create_signed_token,
    esc,
    hash_password_secure,
    record_failed_attempt,
    verify_password_secure,
    verify_signed_token,
)

_DB_IMPORT_ERROR = None
try:
    from database import init_db, SessionLocal, Member, SleepRecord, AthleteUser, LactateTest, LactateTestStep, BloodworkRecord, Transaction, engine

    @st.cache_resource(show_spinner=False)
    def _ensure_athlete_db_ready() -> bool:
        init_db()
        return True
except Exception as _db_imp_err:
    _DB_IMPORT_ERROR = _db_imp_err

def get_athlete_membership_status(member_id: int) -> dict:
    """
    Calcula el estado de pago de la mensualidad del atleta:
    - is_paid (bool): True si no debe ningún mes hasta el mes actual
    - status_level (str): 'green' (al día), 'yellow' (pendiente día <= 10), 'red' (crítico día > 10 o meses atrasados)
    - status_label (str): '✅ Activo', '⚠️ Pendiente de Pago de Mensualidad', '🚨 Pago de Mensualidad Vencido'
    - unpaid_months (list): lista de meses adeudados
    - current_month (str): mes actual en español
    - current_day (int): día del mes actual
    - current_year (int): año actual
    """
    months_list = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", 
                   "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
    now = datetime.now()
    curr_month_idx = now.month - 1
    curr_month = months_list[curr_month_idx]
    curr_year = now.year
    curr_day = now.day

    unpaid_months = []
    
    if not member_id:
        return {
            "is_paid": True,
            "status_level": "green",
            "status_label": "✅ Activo",
            "unpaid_months": [],
            "current_month": curr_month,
            "current_day": curr_day,
            "current_year": curr_year
        }

    try:
        with SessionLocal() as session:
            member = session.query(Member).filter(Member.id == member_id).first()
            if member:
                m_start = getattr(member, 'start_month', 'ENERO') or 'ENERO'
                start_idx = months_list.index(m_start) if m_start in months_list else 0
                
                # Obtener meses cubiertos ('PAID') o suspendidos sin cobro ('WAIVED') en el año actual
                paid_txs = {
                    str(t.month).strip().upper() for t in session.query(Transaction).filter(
                        Transaction.member_id == member_id,
                        Transaction.year == curr_year,
                        Transaction.status.in_(('PAID', 'WAIVED'))
                    ).all()
                    if t.month
                }
                
                # Meses adeudados desde el mes de ingreso del atleta hasta el mes en curso
                if start_idx <= curr_month_idx:
                    unpaid_months = [
                        months_list[i] for i in range(start_idx, curr_month_idx + 1)
                        if months_list[i] not in paid_txs
                    ]
    except Exception as e:
        print(f"Error checking membership payment: {e}")

    # 1. Si no debe ningún mes -> AL DÍA (Verde)
    if not unpaid_months:
        return {
            "is_paid": True,
            "status_level": "green",
            "status_label": "✅ Activo",
            "unpaid_months": [],
            "current_month": curr_month,
            "current_day": curr_day,
            "current_year": curr_year
        }
    
    # 2. Si debe meses anteriores a este mes, O si ya pasó del día 10 del mes en curso -> CRÍTICO (Rojo)
    has_past_debt = any(m != curr_month for m in unpaid_months)
    if has_past_debt or curr_day > 10:
        return {
            "is_paid": False,
            "status_level": "red",
            "status_label": "🚨 Pago de Mensualidad Vencido",
            "unpaid_months": unpaid_months,
            "current_month": curr_month,
            "current_day": curr_day,
            "current_year": curr_year
        }
    else:
        # 3. Solo debe el mes actual y estamos dentro del plazo (día <= 10) -> PENDIENTE (Amarillo)
        return {
            "is_paid": False,
            "status_level": "yellow",
            "status_label": "⚠️ Pendiente de Pago de Mensualidad",
            "unpaid_months": unpaid_months,
            "current_month": curr_month,
            "current_day": curr_day,
            "current_year": curr_year
        }

# --- LÓGICA DE PUNTUACIÓN CLÍNICA (ASSQ) ---
puntajes_horas = {
    "Más de 9 horas": 0, "8 a 9 horas": 1, "7 a 8 horas": 2, "6 a 7 horas": 3, "5 a 6 horas": 4
}
puntajes_calidad = {
    "Muy satisfecho": 0, "Algo satisfecho": 1, "Ni satisfecho ni insatisfecho": 2, "Algo insatisfecho": 3, "Muy insatisfecho": 4
}
puntajes_latencia = {
    "15 minutos o menos": 0, "16 a 30 minutos": 1, "31 a 60 minutos": 2, "Más de 60 minutos": 3
}
puntajes_despertares = {
    "Ninguna": 0, "Una o dos veces por semana": 1, "Tres o cuatro veces por semana": 2, "Cinco a siete días por semana": 3
}
puntajes_medicamentos = {
    "Ninguna": 0, "Una o dos veces por semana": 1, "Tres o cuatro veces por semana": 2, "Cinco a siete veces por semana": 3
}

# --- RANGOS Y HELPERS DE HEMOGRAMA Y MARCADORES CLÍNICOS ---
from bloodwork_constants import (
    ALL_MARKER_KEYS,
    get_bloodwork_ranges,
    classify_bloodwork_value,
    get_clinical_alerts,
    generate_endurance_reference_table_html,
)

def badge_html_ath(label, color):
    return f'<span style="background:{color}22; color:{color}; padding:2px 6px; border-radius:10px; font-size:0.7rem; font-weight:bold; border:1px solid {color}44;">{label}</span>'

def delta_html_ath(current, previous, default_color="#888888"):
    if current is None or previous is None:
        return '<span style="color:#555555; font-size:0.75rem;">—</span>'
    diff = current - previous
    if abs(diff) < 0.001:
        return f'<span style="color:{default_color}; font-size:0.75rem; font-weight:600;">= 0.0</span>'
    elif diff > 0:
        return f'<span style="color:#00FF00; font-weight:bold; font-size:0.82rem;">▲ +{diff:.1f}</span>'
    else:
        return f'<span style="color:#FF4B4B; font-weight:bold; font-size:0.82rem;">▼ {diff:.1f}</span>'

def hash_password(password):
    return hash_password_secure(password)

def clean_and_normalize(name):
    if not name:
        return ""
    n = "".join(
        c for c in unicodedata.normalize('NFD', name)
        if unicodedata.category(c) != 'Mn'
    )
    n = n.lower().replace('ñ', 'n')
    n = "".join(c if c.isalnum() or c.isspace() else "" for c in n)
    return " ".join(n.split())

def get_best_matches(query, active_members):
    input_clean = clean_and_normalize(query)
    if not input_clean:
        return []
        
    input_words = input_clean.split()
    matches = []
    
    for m in active_members:
        member_clean = clean_and_normalize(m.name)
        member_words = member_clean.split()
        
        score = 0
        if member_clean == input_clean:
            score += 20
            
        for iw in input_words:
            if iw in member_words:
                score += 5
            elif any(iw in mw for mw in member_words):
                score += 2
                
        if score > 0:
            from difflib import SequenceMatcher
            similarity = SequenceMatcher(None, input_clean, member_clean).ratio()
            score += similarity * 2
            matches.append((m, score))
            
    matches.sort(key=lambda x: x[1], reverse=True)
    return [m[0] for m in matches]

def get_client_ip():
    try:
        headers = st.context.headers
        for header_name in ["x-forwarded-for", "x-real-ip", "forwarded"]:
            val = headers.get(header_name)
            if val:
                if header_name == "x-forwarded-for":
                    return val.split(",")[0].strip()
                elif header_name == "forwarded":
                    for part in val.split(";"):
                        if part.strip().startswith("for="):
                            return part.split("=")[1].strip().strip('"')
                return val.strip()
    except Exception:
        pass
    return None

def obtener_recomendaciones(score):
    if score <= 4:
        return (
            "🏆 **Óptimo (0-4):** ¡Excelente descanso! Mantén tus hábitos actuales de higiene del sueño. "
            "Estás durmiendo lo suficiente para asimilar de forma óptima las cargas de entrenamiento 🐺.<br><br>"
            "💡 *Consejo:* Evita pantallas 30 minutos antes de dormir para maximizar la melatonina natural y la relajación."
        )
    elif score <= 7:
        return (
            "💤 **Leve (5-7):** Tu descanso tiene pequeñas oportunidades de mejora. Podrías experimentar algo de fatiga acumulada.<br><br>"
            "💡 *Consejo:* Revisa que tu habitación esté completamente a oscuras y fresca (18-20°C). Limita la cafeína después de las 2:00 PM."
        )
    elif score <= 10:
        return (
            "⚠️ **Moderado (8-10):** ¡Alerta de recuperación! Tu descanso no está siendo óptimo y esto "
            "puede incrementar tu fatiga, mermar tu rendimiento y elevar el riesgo de lesiones.<br><br>"
            "💡 *Consejo:* Te recomendamos comentarle a tu coach cómo te estás sintiendo. Intenta realizar 5-10 minutos de "
            "respiración profunda o estiramiento suave antes de acostarte para inducir la relajación."
        )
    else:
        return (
            "🚨 **Severo (11-17):** ¡Alerta crítica de sueño! Tu descanso está severamente afectado. Tu cuerpo "
            "se encuentra en un estado de recuperación muy deficiente y alta susceptibilidad a fatiga crónica 🛑.<br><br>"
            "💡 *Consejo Urgente:* Es muy importante que hables con tu coach de inmediato para ajustar tus cargas de entrenamiento "
            "de forma temporal. Prioriza el descanso y considera consultar con un especialista del sueño."
        )

meses_es = {1: "ENE", 2: "FEB", 3: "MAR", 4: "ABR", 5: "MAY", 6: "JUN", 7: "JUL", 8: "AGO", 9: "SEP", 10: "OCT", 11: "NOV", 12: "DIC"}

def format_date_es(d):
    if isinstance(d, str):
        try: d = datetime.strptime(d.split()[0], "%Y-%m-%d")
        except: pass
    if hasattr(d, "month"): return f"{d.day} {meses_es[d.month]}"
    return str(d)

def _ensure_avatar_col_safe() -> None:
    """Crea members.avatar_b64 directamente vía SQL (inmune a caché de módulos en Streamlit Cloud)."""
    from sqlalchemy import text as _sql_text
    try:
        is_sqlite = str(engine.url).startswith("sqlite")
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            if is_sqlite:
                cols = {str(r[1]).lower() for r in conn.execute(_sql_text("PRAGMA table_info(members);")).fetchall()}
                if "avatar_b64" not in cols:
                    conn.execute(_sql_text("ALTER TABLE members ADD COLUMN avatar_b64 TEXT;"))
            else:
                conn.execute(_sql_text("ALTER TABLE members ADD COLUMN IF NOT EXISTS avatar_b64 TEXT;"))
    except Exception:
        pass


def _get_member_avatar_b64(member_id: int):
    from sqlalchemy import text as _sql_text
    if not member_id:
        return None
    try:
        _ensure_avatar_col_safe()
        with engine.connect() as conn:
            row = conn.execute(_sql_text("SELECT avatar_b64 FROM members WHERE id = :mid"), {"mid": int(member_id)}).fetchone()
            return row[0] if row else None
    except Exception:
        return None


def _set_member_avatar_b64(member_id: int, b64_val) -> None:
    from sqlalchemy import text as _sql_text
    _ensure_avatar_col_safe()
    with engine.begin() as conn:
        conn.execute(
            _sql_text("UPDATE members SET avatar_b64 = :av WHERE id = :mid"),
            {"av": b64_val, "mid": int(member_id)},
        )


def _save_athlete_avatar_photo(member_id: int, uploaded_file) -> tuple[bool, str]:
    """Recorta a cuadrado 220x220 JPEG base64 y guarda en members.avatar_b64."""
    try:
        import base64 as _b64
        import io as _io
        from PIL import Image, ImageOps

        raw_bytes = uploaded_file.getvalue()
        img = Image.open(_io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img = ImageOps.fit(img, (220, 220), method=Image.Resampling.LANCZOS)
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=84, optimize=True)
        b64_str = _b64.b64encode(buf.getvalue()).decode("ascii")
        _set_member_avatar_b64(member_id, b64_str)
        return True, "✅ Foto de perfil actualizada."
    except Exception as e_av:
        return False, f"No se pudo procesar la foto: {e_av}"


def _render_avatar_uploader_panel(member_id: int, current_avatar_b64, key_prefix: str) -> None:
    """Widget limpio para subir o quitar la foto de perfil del deportista."""
    up_av = st.file_uploader(
        "Sube tu foto de perfil (JPG o PNG):",
        type=["jpg", "jpeg", "png", "webp"],
        key=f"{key_prefix}_av_up_{member_id}",
    )
    c_av1, c_av2 = st.columns([1.4, 1.0])
    with c_av1:
        if up_av is not None:
            if st.button("💾 Guardar Foto", type="primary", use_container_width=True, key=f"{key_prefix}_av_save_{member_id}"):
                ok_av, msg_av = _save_athlete_avatar_photo(member_id, up_av)
                if ok_av:
                    st.session_state["show_avatar_editor"] = False
                    st.toast(msg_av, icon="📷")
                    st.rerun()
                else:
                    st.error(msg_av)
    with c_av2:
        if current_avatar_b64:
            if st.button("🗑️ Quitar Foto", use_container_width=True, key=f"{key_prefix}_av_del_{member_id}"):
                try:
                    _set_member_avatar_b64(member_id, None)
                    st.session_state["show_avatar_editor"] = False
                    st.toast("Foto eliminada", icon="🗑️")
                    st.rerun()
                except Exception as e_del:
                    st.error(f"Error al quitar foto: {e_del}")


def _apply_tp_card_jump(action: str, mid: int) -> None:
    """Callback instantáneo para saltos desde Avatar, Fitness/CTL, Recuperación Hoy, FTP y Objetivo."""
    act = str(action or "").strip().lower()
    sub_key = f"ath_icu_{mid}_subtab"
    if act == "avatar":
        st.session_state["show_avatar_editor"] = not bool(st.session_state.get("show_avatar_editor", False))
        return
    st.session_state["show_avatar_editor"] = False
    if act in ("pmc", "rec", "phys"):
        st.session_state["ath_active_nav"] = "salud"
        st.session_state[sub_key] = act
        st.session_state["tp_scroll_to_content"] = True
    elif act in ("lactato", "planes", "perfil", "sangre", "sueno", "wolfy"):
        st.session_state["ath_active_nav"] = act
        st.session_state["tp_scroll_to_content"] = True


def _render_inactive_member_notice(athlete_name: str):
    """Muestra un aviso claro y respetuoso explicando por qué un deportista inactivo no puede acceder."""
    safe_name = _html.escape(str(athlete_name or "Deportista"))
    notice_html = f"""
    <div style="background: rgba(255, 75, 75, 0.10); border: 2px solid #FF4B4B; border-radius: 14px; padding: 18px 20px; margin: 10px 0 18px 0;">
        <h4 style="color: #FF4B4B; margin: 0 0 8px 0; font-size: 1.02rem; font-weight: 800;">
            🔒 Acceso Restringido: Deportista Inactivo en AlphaX
        </h4>
        <p style="color: #F1F5F9; font-size: 0.92rem; margin: 0 0 8px 0; line-height: 1.5;">
            El perfil vinculado a <strong>{safe_name}</strong> figura actualmente como <strong>inactivo</strong> en la base de datos administrativa de <strong>AlphaX Endurance Coaching</strong>.
        </p>
        <p style="color: #CBD5E1; font-size: 0.85rem; margin: 0; line-height: 1.5;">
            El acceso a la App de Atletas (planes de carrera, pruebas de lactato, laboratorios clínicos, monitoreo de sueño y Wolfy AI) es un beneficio exclusivo para deportistas activos del club.
            Si deseas reactivar tu membresía o crees que se trata de un error, por favor comunícate con tu entrenador.
        </p>
    </div>
    """
    if hasattr(st, "html"):
        st.html(notice_html)
    else:
        st.markdown(notice_html, unsafe_allow_html=True)



def render_athlete_portal() -> None:
    """Punto de entrada principal y thread-safe del Portal de Atletas AlphaX."""
    # --- CONFIGURACIÓN DE LA PÁGINA (Optimizada para móvil) ---
    try:
        st.set_page_config(
            page_title="AlphaX Atletas",
            page_icon="⚡",
            layout="centered",
            initial_sidebar_state="collapsed"
        )
    except Exception:
        pass

    if _DB_IMPORT_ERROR is not None:
        st.error(f"💀 Error de Importación de DB: {_DB_IMPORT_ERROR}")
        st.stop()
    try:
        _ensure_athlete_db_ready()
    except Exception as _db_init_err:
        st.error(f"💀 Error de Inicialización de DB: {_db_init_err}")
        st.stop()

    # Garantizar que el parámetro de enrutamiento app=atletas se mantenga en la URL
    if st.query_params.get("app") != "atletas":
        st.query_params["app"] = "atletas"

    # Estilos TrainingPeaks × AlphaX (Web Dashboard + Móvil PWA)
    import importlib as _imp_tp_ath
    import tp_theme as _tp_ath_mod
    if getattr(_tp_ath_mod, "THEME_VERSION", "") != "2026-12-24-nav-v9":
        _tp_ath_mod = _imp_tp_ath.reload(_tp_ath_mod)
    css_styles = _tp_ath_mod.get_athlete_tp_css()
    if hasattr(st, "html"):
        st.html(css_styles)
    else:
        st.markdown(css_styles, unsafe_allow_html=True)


    # --- INTERFAZ DE USUARIO Y BANNER PRINCIPAL (ALPHAX PRO BRANDING) ---
    banner_html = f"""<div style="display: flex; flex-direction: column; align-items: center; justify-content: center; margin-top: 2px; margin-bottom: 12px;">
    <div style="display: flex; align-items: center; justify-content: center; gap: 12px; margin-bottom: 6px;">
    <img src="data:image/png;base64,{SIMBOLO_B64}" style="height: 40px; object-fit: contain; filter: drop-shadow(0 0 14px rgba(0, 238, 255, 0.6));">
    <img src="data:image/png;base64,{TEXTO_BLANCO_B64}" style="height: 26px; object-fit: contain;">
    </div>
    <p style='text-align: center; color: #94A3B8; font-size: 0.86rem; font-weight: 600; margin: 0;'>
    Portal de Monitoreo de Rendimiento, Fisiología y Recuperación
    </p>
    </div>"""
    if hasattr(st, "html"):
        st.html(banner_html)
    else:
        st.markdown(banner_html, unsafe_allow_html=True)



    cookie_controller = CookieController()

    if "athlete_user" not in st.session_state:
        st.session_state["athlete_user"] = None
    if "athlete_member_id" not in st.session_state:
        st.session_state["athlete_member_id"] = None
    if "last_score" not in st.session_state:
        st.session_state["last_score"] = None
    if "last_recommendations" not in st.session_state:
        st.session_state["last_recommendations"] = None
    if "show_toast" not in st.session_state:
        st.session_state["show_toast"] = False
    if "logged_out" not in st.session_state:
        st.session_state["logged_out"] = False

    # Rerun inicial único para garantizar que las cookies se lean del navegador
    if "cookie_checked" not in st.session_state:
        st.session_state["cookie_checked"] = False

    if not st.session_state["cookie_checked"]:
        st.session_state["cookie_checked"] = True
        st.rerun()

    # Iniciar sesión automática segura (EXCLUSIVO PARA SOCIOS ACTIVOS):
    #   1. Enlace firmado con token HMAC enviado por el entrenador (?app=atletas&token=...)
    #   2. Cookie firmada HMAC-SHA256 guardada en ESTE mismo teléfono/computador (30 días)
    #   (Se eliminan accesos inseguros por ?athlete=Nombre sin firma e IP compartida de Wi-Fi)
    if not st.session_state["logged_out"] and st.session_state["athlete_user"] is None:
        # Limpiar parámetros legacy inseguros sin firma si alguien los pone manualmente en la URL
        if st.query_params.get("athlete") or st.query_params.get("email"):
            st.query_params.pop("athlete", None)
            st.query_params.pop("email", None)

        # 1. Token de invitación firmado por el entrenador (?app=atletas&token=...)
        invite_token = st.query_params.get("token")
        if invite_token:
            inv_payload = verify_signed_token(invite_token, expected_role="athlete_invite")
            st.query_params.pop("token", None)
            if inv_payload and inv_payload.get("s"):
                try:
                    with SessionLocal() as session:
                        target_member = session.query(Member).filter(Member.name == inv_payload["s"]).first()
                        if target_member and not target_member.active:
                            st.session_state["athlete_user"] = None
                            st.session_state["athlete_member_id"] = None
                            st.session_state["inactive_denied_athlete"] = target_member.name
                            try:
                                cookie_controller.set(ATHLETE_COOKIE_NAME, "", max_age=0)
                            except Exception:
                                pass
                        elif target_member and target_member.active:
                            st.session_state["athlete_user"] = target_member.name
                            st.session_state["athlete_member_id"] = target_member.id
                            st.session_state.pop("inactive_denied_athlete", None)
                            signed_ath = create_signed_token(
                                role="athlete",
                                subject=target_member.name,
                                ttl_seconds=30 * 86400,
                                extra={"uid": int(target_member.id)},
                            )
                            try:
                                cookie_controller.set(ATHLETE_COOKIE_NAME, signed_ath, max_age=30 * 86400)
                            except Exception:
                                pass
                            try:
                                cookie_controller.set("athlete_user_cookie", "", max_age=0)
                            except Exception:
                                pass
                            st.query_params["app"] = "atletas"
                            st.rerun()
                except Exception:
                    pass
            else:
                st.warning("⚠️ Este enlace de acceso expiró o no es válido. Inicia sesión con tu correo y contraseña (o pide un nuevo enlace a tu entrenador).")

        # 2. Cookie firmada HMAC-SHA256 del dispositivo (recuerda tu sesión 30 días en este teléfono/PC)
        try:
            signed_cookie = cookie_controller.get(ATHLETE_COOKIE_NAME)
        except Exception:
            signed_cookie = None

        if signed_cookie and st.session_state["athlete_user"] is None:
            ath_payload = verify_signed_token(signed_cookie, expected_role="athlete")
            if ath_payload and ath_payload.get("s"):
                try:
                    with SessionLocal() as session:
                        m_obj = session.query(Member).filter(Member.name == ath_payload["s"]).first()
                        if m_obj and m_obj.active:
                            st.session_state["athlete_user"] = m_obj.name
                            st.session_state["athlete_member_id"] = m_obj.id
                            st.session_state.pop("inactive_denied_athlete", None)
                            st.query_params["app"] = "atletas"
                            st.rerun()
                        elif m_obj and not m_obj.active:
                            try:
                                cookie_controller.set(ATHLETE_COOKIE_NAME, "", max_age=0)
                            except Exception:
                                pass
                            st.session_state["inactive_denied_athlete"] = m_obj.name
                except Exception:
                    pass
            else:
                try:
                    cookie_controller.set(ATHLETE_COOKIE_NAME, "", max_age=0)
                except Exception:
                    pass

    submitted = False

    if not st.session_state["athlete_user"]:
        # AVISO DE ACCESO RESTRINGIDO SI SE DETECTA CUENTA INACTIVA
        denied_name = st.session_state.get("inactive_denied_athlete")
        if denied_name:
            _render_inactive_member_notice(denied_name)

        # LOGIN / REGISTRO / RECUPERACIÓN DE CONTRASEÑA
        col_acc, col_ref = st.columns([2.8, 1.2])
        with col_acc:
            st.subheader("👤 Acceso de Atleta")
        with col_ref:
            if st.button("🔄 Refrescar", key="sync_login_btn", use_container_width=True, help="Refrescar aplicación"):
                st.cache_data.clear()
                st.cache_resource.clear()
                st.query_params["_t"] = str(int(datetime.now().timestamp()))
                st.rerun()
        tab1, tab2, tab3 = st.tabs(["🔐 Iniciar Sesión", "🆕 Crear Cuenta", "🔑 Recuperar Contraseña"])

        with tab1:
            st.markdown("Si ya tienes cuenta, ingresa aquí:")
            login_email = st.text_input("Correo Electrónico", key="login_email")
            login_pass = st.text_input("Contraseña", type="password", key="login_pass")
            if st.button("Entrar", use_container_width=True, key="btn_login"):
                rl_key = f"{get_client_ip() or 'local'}:{(login_email or '').strip().lower()}"
                allowed_rl, wait_rl = check_rate_limit("athlete_login", rl_key)
                if not allowed_rl:
                    st.error(f"🛡️ Demasiados intentos fallidos. Por seguridad espera **{wait_rl} segundos** antes de intentar nuevamente.")
                else:
                    try:
                        with SessionLocal() as session:
                            acc_status, user, m_obj = resolve_account_by_email(session, login_email)
                            if acc_status == "inactive":
                                ath_inact = (m_obj.name if m_obj else (user.athlete_name if user else login_email))
                                st.session_state["athlete_user"] = None
                                st.session_state["athlete_member_id"] = None
                                st.session_state["inactive_denied_athlete"] = ath_inact
                                _render_inactive_member_notice(ath_inact)
                            else:
                                pw_ok, needs_rehash = (
                                    verify_password_secure(login_pass, user.password_hash)
                                    if (acc_status == "active" and user and user.password_hash)
                                    else (False, False)
                                )
                                if pw_ok:
                                    clear_rate_limit("athlete_login", rl_key)
                                    st.session_state["athlete_user"] = m_obj.name
                                    st.session_state["athlete_member_id"] = m_obj.id
                                    st.session_state["logged_out"] = False
                                    st.session_state.pop("inactive_denied_athlete", None)
                                    # Actualizar hash heredado a PBKDF2 con salt transparentemente
                                    changed_u = False
                                    if needs_rehash:
                                        user.password_hash = hash_password_secure(login_pass)
                                        changed_u = True
                                    client_ip = get_client_ip()
                                    if client_ip and user.last_ip != client_ip:
                                        user.last_ip = client_ip
                                        changed_u = True
                                    if changed_u:
                                        session.commit()
                                    signed_ath = create_signed_token(
                                        role="athlete",
                                        subject=m_obj.name,
                                        ttl_seconds=30 * 86400,
                                        extra={"uid": int(m_obj.id)},
                                    )
                                    try:
                                        cookie_controller.set(ATHLETE_COOKIE_NAME, signed_ath, max_age=30 * 86400)
                                    except Exception:
                                        pass
                                    try:
                                        cookie_controller.set("athlete_user_cookie", "", max_age=0)
                                    except Exception:
                                        pass
                                    st.query_params["app"] = "atletas"
                                    st.rerun()
                                else:
                                    left_a, lock_a = record_failed_attempt("athlete_login", rl_key, max_attempts=5, window_sec=600, lock_sec=300)
                                    if lock_a > 0:
                                        st.error(f"🛡️ Cuenta pausada {lock_a // 60} min por seguridad tras varios intentos fallidos. También puedes usar **🔑 Recuperar Contraseña**.")
                                    else:
                                        st.error(f"Correo o contraseña incorrectos (intentos restantes: {left_a}). Si olvidaste tu clave, ve a **🔑 Recuperar Contraseña**.")
                    except Exception as e:
                        st.error(f"Error al iniciar sesión: {e}")
            st.caption("🔐 Tu sesión quedará recordada de forma cifrada durante 30 días en este dispositivo.")

        with tab2:
            st.markdown("¿Es tu primera vez? Crea tu cuenta para vincular tu progreso.")
            reg_name_query = st.text_input("Busca tu Nombre o Apellido (oficial de AlphaX):", key="reg_name_query")

            m_obj = None
            if reg_name_query.strip():
                try:
                    with SessionLocal() as session:
                        active_members = session.query(Member).filter(Member.active == True).all()
                        matches = get_best_matches(reg_name_query, active_members)
                        if matches:
                            options = {m.name: m for m in matches}
                            selected_name = st.selectbox(
                                "Selecciona tu nombre oficial en AlphaX:", 
                                options=list(options.keys()), 
                                key="reg_selected_name"
                            )
                            m_obj = options[selected_name]
                        else:
                            # Verificar si coincide con un deportista INACTIVO para darle un aviso claro del motivo
                            inactive_members = session.query(Member).filter(Member.active == False).all()
                            inact_matches = get_best_matches(reg_name_query, inactive_members)
                            if inact_matches:
                                _render_inactive_member_notice(inact_matches[0].name)
                            else:
                                st.error("❌ No encontramos coincidencias activas en la base de datos del club. Verifica tu nombre o contacta a tu entrenador.")
                except Exception as e:
                    st.error(f"Error buscando deportistas: {e}")
            else:
                st.info("Escribe tu nombre o apellido arriba para buscar tu perfil en AlphaX.")

            reg_email = st.text_input("Tu Correo Electrónico", key="reg_email")
            reg_pass = st.text_input("Crea una Contraseña (mínimo 6 caracteres)", type="password", key="reg_pass")

            if st.button("Registrarme", use_container_width=True, key="btn_reg"):
                if not reg_name_query.strip() or not m_obj:
                    st.error("Debes buscar y seleccionar tu nombre oficial activo de la lista.")
                elif not reg_email or "@" not in reg_email:
                    st.warning("Por favor, ingresa un correo electrónico válido.")
                elif not reg_pass or len(reg_pass.strip()) < MIN_PASSWORD_LEN:
                    st.warning(f"La contraseña debe tener al menos {MIN_PASSWORD_LEN} caracteres.")
                else:
                    try:
                        with SessionLocal() as session:
                            m_fresh = session.query(Member).filter(Member.id == m_obj.id).first()
                            if not m_fresh or not m_fresh.active:
                                _render_inactive_member_notice(m_obj.name)
                            else:
                                email_clean = reg_email.lower().strip()
                                existing_email = session.query(AthleteUser).filter(AthleteUser.email == email_clean).first()
                                if existing_email:
                                    st.error("Este correo ya está registrado. Si olvidaste tu contraseña, usa la pestaña **🔑 Recuperar Contraseña**.")
                                else:
                                    new_user = AthleteUser(
                                        email=email_clean,
                                        password_hash=hash_password(reg_pass),
                                        athlete_name=m_fresh.name,
                                        last_ip=get_client_ip()
                                    )
                                    session.add(new_user)
                                    # Sincronizar correo al perfil del CRM si estaba vacío
                                    if not getattr(m_fresh, "email", None):
                                        m_fresh.email = email_clean
                                    session.commit()
                                    st.success(f"✅ Cuenta creada exitosamente vinculada a **{m_fresh.name}**. Puedes iniciar sesión ahora.")
                    except Exception as e:
                        st.error(f"Error al registrar la cuenta: {e}")

        with tab3:
            st.markdown("Restablece tu contraseña tú mismo en menos de 1 minuto *(exclusivo para deportistas activos de AlphaX)*:")
            smtp_ready = is_email_recovery_available()

            def _complete_auto_login(res_dict: dict):
                ath_n = res_dict["athlete_name"]
                mem_id = res_dict["member_id"]
                st.session_state["athlete_user"] = ath_n
                st.session_state["athlete_member_id"] = mem_id
                st.session_state["logged_out"] = False
                st.session_state.pop("inactive_denied_athlete", None)
                st.session_state.pop("pwd_reset_email_sent", None)
                try:
                    signed_ath = create_signed_token(
                        role="athlete",
                        subject=ath_n,
                        ttl_seconds=30 * 86400,
                        extra={"uid": int(mem_id or 0)},
                    )
                    cookie_controller.set(ATHLETE_COOKIE_NAME, signed_ath, max_age=30 * 86400)
                    cookie_controller.set("athlete_user_cookie", "", max_age=0)
                except Exception:
                    pass
                st.query_params["app"] = "atletas"
                st.rerun()

            if smtp_ready:
                st.markdown("##### 1️⃣ Recibir código de 6 dígitos en tu correo electrónico")
                rst_email = st.text_input(
                    "Tu Correo Electrónico registrado en AlphaX:",
                    value=st.session_state.get("pwd_reset_email_sent", ""),
                    placeholder="ejemplo@correo.com",
                    key="rst_email_input",
                )
                if st.button("📨 Enviar código de verificación a mi correo", use_container_width=True, key="btn_send_otp"):
                    res_send = request_email_reset_code(rst_email)
                    if res_send.get("ok"):
                        st.session_state["pwd_reset_email_sent"] = res_send.get("target_email", rst_email.strip().lower())
                        st.success(res_send["message"])
                    elif res_send.get("status") == "inactive":
                        st.session_state["inactive_denied_athlete"] = res_send.get("athlete_name", "Deportista")
                        _render_inactive_member_notice(res_send.get("athlete_name", "Deportista"))
                    else:
                        st.warning(res_send.get("message", "No se pudo enviar el código."))

                if st.session_state.get("pwd_reset_email_sent"):
                    st.markdown("---")
                    st.markdown(f"##### 2️⃣ Ingresa el código enviado a `{st.session_state['pwd_reset_email_sent']}`")
                    otp_code = st.text_input("Código de 6 dígitos:", max_chars=8, placeholder="123456", key="rst_otp_code")
                    new_p1 = st.text_input("Nueva Contraseña (mínimo 6 caracteres):", type="password", key="rst_new_p1")
                    new_p2 = st.text_input("Confirmar Nueva Contraseña:", type="password", key="rst_new_p2")
                    if st.button("✅ Restablecer Contraseña e Ingresar", use_container_width=True, key="btn_verify_otp"):
                        if new_p1 != new_p2:
                            st.error("Las contraseñas no coinciden.")
                        else:
                            res_v = verify_email_reset_code_and_set_password(
                                st.session_state["pwd_reset_email_sent"],
                                otp_code,
                                new_p1,
                            )
                            if res_v.get("ok"):
                                st.success(res_v["message"])
                                _complete_auto_login(res_v)
                            elif res_v.get("status") == "inactive":
                                _render_inactive_member_notice(res_v.get("athlete_name", "Deportista"))
                            else:
                                st.error(res_v.get("message", "No se pudo validar el código."))

                crm_box = st.expander("📱 ¿No recibiste el correo? Verificar identidad con tus datos del CRM", expanded=False)
            else:
                st.info(
                    "🔐 Verifica tu identidad con los datos registrados en tu ficha de **AlphaX CRM** "
                    "(correo, WhatsApp/teléfono y fecha de nacimiento) para crear una nueva contraseña al instante."
                )
                crm_box = st.container()

            with crm_box:
                crm_name = st.text_input("Tu Nombre y Apellido (como figuras en AlphaX):", placeholder="Ej. Carlos Adame", key="crm_rst_name")
                crm_email = st.text_input("Tu Correo Electrónico (para ingresar a la App):", placeholder="ejemplo@correo.com", key="crm_rst_email")
                crm_phone = st.text_input("Teléfono / WhatsApp registrado en AlphaX:", placeholder="Ej. 3001234567", key="crm_rst_phone")
                crm_bdate = st.date_input(
                    "Fecha de Nacimiento (si está registrada en tu ficha del club):",
                    value=date(1990, 1, 1),
                    min_value=date(1940, 1, 1),
                    max_value=date.today(),
                    key="crm_rst_bdate",
                )
                crm_p1 = st.text_input("Nueva Contraseña (mínimo 6 caracteres):", type="password", key="crm_rst_p1")
                crm_p2 = st.text_input("Confirmar Nueva Contraseña:", type="password", key="crm_rst_p2")
                if st.button("🔐 Verificar Identidad y Cambiar Contraseña", use_container_width=True, key="btn_crm_rst"):
                    if crm_p1 != crm_p2:
                        st.error("Las contraseñas no coinciden.")
                    else:
                        res_crm = verify_crm_identity_and_set_password(
                            crm_email,
                            crm_phone,
                            crm_bdate,
                            crm_p1,
                            name_input=crm_name,
                        )
                        if res_crm.get("ok"):
                            st.success(res_crm["message"])
                            _complete_auto_login(res_crm)
                        elif res_crm.get("status") == "inactive":
                            st.session_state["inactive_denied_athlete"] = res_crm.get("athlete_name", "Deportista")
                            _render_inactive_member_notice(res_crm.get("athlete_name", "Deportista"))
                        else:
                            st.error(res_crm.get("message", "No se pudo verificar tu identidad."))

            with st.expander("🔍 ¿No recuerdas con qué correo te registraste?", expanded=False):
                hint_q = st.text_input("Escribe tu nombre y apellido:", key="rst_hint_name")
                if hint_q.strip():
                    hint_res = lookup_account_hint_by_name(hint_q, get_best_matches)
                    if hint_res.get("status") == "inactive":
                        _render_inactive_member_notice(hint_res.get("athlete_name", "Deportista"))
                    elif hint_res.get("status") == "active":
                        if hint_res.get("masked_email"):
                            st.success(
                                f"Encontramos el perfil activo de **{hint_res['athlete_name']}**. "
                                f"El correo registrado es: **`{hint_res['masked_email']}`**"
                            )
                        else:
                            st.warning(
                                f"Encontramos el perfil activo de **{hint_res['athlete_name']}**, "
                                "pero aún no tiene un correo registrado. Ve a la pestaña **🆕 Crear Cuenta** o pídele a tu entrenador que agregue tu correo en el CRM."
                            )
                    elif hint_res.get("status") == "not_found":
                        st.info("No encontramos ningún deportista con ese nombre.")

    else:
        atleta = st.session_state["athlete_user"]

        # Asegurar columna de foto de perfil antes de consultar el socio
        _ensure_avatar_col_safe()

        # REGLA ESTRICTA: Validar en tiempo real si el socio sigue activo en AlphaX
        member_avatar_b64 = None
        with SessionLocal() as s_verif:
            m_check = s_verif.query(Member).filter(Member.name == atleta).first()
            if not m_check or not m_check.active:
                st.session_state["athlete_user"] = None
                st.session_state["athlete_member_id"] = None
                st.session_state["inactive_denied_athlete"] = atleta
                try:
                    cookie_controller.set(ATHLETE_COOKIE_NAME, "", max_age=0)
                    cookie_controller.set("athlete_user_cookie", "", max_age=0)
                except Exception:
                    pass
                st.query_params["app"] = "atletas"
                st.query_params.pop("athlete", None)
                st.rerun()
            else:
                member_id = m_check.id
                member_gender = getattr(m_check, "gender", None) or "Hombre"
                member_goal_name = getattr(m_check, "athlete_goal", None)
                member_goal_date = getattr(m_check, "goal_race_date", None)
                st.session_state["athlete_member_id"] = member_id
        member_avatar_b64 = _get_member_avatar_b64(member_id)

        # Mantener app=atletas sin exponer el nombre del deportista en la URL
        if st.query_params.get("app") != "atletas":
            st.query_params["app"] = "atletas"
        if "athlete" in st.query_params:
            st.query_params.pop("athlete", None)

        # Consultar datos más recientes para el Home Dashboard estilo TrainingPeaks
        latest_lac = None
        icu_data = {"linked": False, "eval": {"latest": {}, "alerts": []}, "snapshot": None}
        if member_id:
            try:
                with SessionLocal() as s_hud:
                    latest_lac = s_hud.query(LactateTest).filter(LactateTest.member_id == member_id).order_by(LactateTest.test_date.desc(), LactateTest.id.desc()).first()
            except Exception:
                pass
            try:
                import intervals_service as _icu_hdr_svc
                if getattr(_icu_hdr_svc, "SERVICE_VERSION", "") != "2026-12-24-auto3h":
                    _icu_hdr_svc = _imp_tp_ath.reload(_icu_hdr_svc)
                _icu_hdr_svc.ensure_intervals_auto_sync_started()
                _icu_hdr_svc.sync_member_if_stale(member_id, days=30)
                icu_data = _icu_hdr_svc.load_member_intervals_data(member_id, days=35)
            except Exception:
                pass

        icu_latest = (icu_data.get("eval") or {}).get("latest") or {}
        icu_alerts = (icu_data.get("eval") or {}).get("alerts") or []
        icu_snapshot = icu_data.get("snapshot") or {}

        # ── ESTADO DE PAGO DE MENSUALIDAD (AL DÍA, PENDIENTE O CRÍTICO) ──
        pay_status = get_athlete_membership_status(member_id)
        if pay_status["status_level"] == "green":
            badge_html = """<span style="background: rgba(34, 197, 94, 0.15); color: #4ADE80; border: 1px solid rgba(34, 197, 94, 0.45); font-size: 0.70rem; font-weight: 800; padding: 3px 9px; border-radius: 999px; display: inline-flex; align-items: center; gap: 4px;">✅ Activo</span>"""
        elif pay_status["status_level"] == "yellow":
            badge_html = """<span style="background: rgba(250, 204, 21, 0.16); color: #FDE047; border: 1px solid rgba(250, 204, 21, 0.55); font-size: 0.68rem; font-weight: 800; padding: 3px 9px; border-radius: 999px; display: inline-flex; align-items: center; gap: 4px;">⚠️ Pago Pendiente</span>"""
        else:
            badge_html = """<span style="background: rgba(255, 75, 75, 0.20); color: #FF6B6B; border: 1px solid #FF4B4B; font-size: 0.68rem; font-weight: 800; padding: 3px 9px; border-radius: 999px; display: inline-flex; align-items: center; gap: 4px;">🚨 Pago Vencido</span>"""

        # Fallback URL (?jump=avatar|pmc|rec|phys|planes|perfil|lactato) si el navegador navegó por enlace directo
        _qp_jump = str(st.query_params.get("jump", "") or "").strip().lower()
        if _qp_jump:
            st.query_params.pop("jump", None)
            if _qp_jump == "avatar":
                st.session_state["show_avatar_editor"] = True
            else:
                _apply_tp_card_jump(_qp_jump, member_id)

        # ── CABECERA ESTILO TRAININGPEAKS (FOTO + NOMBRE/ACTIVO + CTL/ATL/TSB + META) ──
        prof_html = _tp_ath_mod.build_tp_athlete_topbar_html(
            athlete_name=atleta,
            badge_html=badge_html,
            intervals_latest=icu_latest,
            intervals_linked=bool(icu_data.get("linked")),
            goal_race_name=member_goal_name,
            goal_race_date=member_goal_date,
            avatar_b64=member_avatar_b64,
            device_name="Garmin",
        )
        if hasattr(st, "html"):
            st.html(prof_html)
        else:
            st.markdown(prof_html, unsafe_allow_html=True)

        # Panel inline instantáneo para cambiar la foto al tocar el avatar (100% estable en iOS Safari)
        if st.session_state.get("show_avatar_editor"):
            with st.container(border=True):
                c_avh1, c_avh2 = st.columns([3.0, 1.0], vertical_alignment="center")
                with c_avh1:
                    st.markdown("**📷 Cambiar mi Foto de Perfil**")
                with c_avh2:
                    if st.button("✖️ Cerrar", key="btn_close_avatar_ed", use_container_width=True):
                        st.session_state["show_avatar_editor"] = False
                        st.rerun()
                _render_avatar_uploader_panel(member_id, member_avatar_b64, key_prefix="top_tap")

        # Banner inmediato si hay alertas de recuperación Garmin / Intervals
        if icu_alerts:
            al_banner = _tp_ath_mod.build_tp_athlete_alerts_banner_html(icu_alerts)
            if hasattr(st, "html"):
                st.html(al_banner)
            else:
                st.markdown(al_banner, unsafe_allow_html=True)

        # ── RESUMEN SUPERIOR TRAININGPEAKS: RECUPERACIÓN HOY (HRV · FC REPOSO · SUEÑO) + UMBRAL FTP ──
        if latest_lac:
            if latest_lac.lt2_power:
                lac_lt2_txt = f"{latest_lac.lt2_power:.0f}<span style='font-size:0.75rem; color:#FFD700;'> W</span>"
            elif latest_lac.lt2_hr:
                lac_lt2_txt = f"{latest_lac.lt2_hr}<span style='font-size:0.75rem; color:#FFD700;'> lpm</span>"
            else:
                lac_lt2_txt = "Evaluado"

            if latest_lac.lt1_power:
                lac_sub_txt = f"LT1: {latest_lac.lt1_power:.0f} W"
            elif latest_lac.lt1_hr:
                lac_sub_txt = f"LT1: {latest_lac.lt1_hr} lpm"
            else:
                lac_sub_txt = (latest_lac.sport or "Ciclismo").capitalize()
            lac_date_txt = format_date_es(latest_lac.test_date)
        else:
            lac_lt2_txt = "--"
            lac_sub_txt = "Sin prueba"
            lac_date_txt = "Pendiente"

        hud_html = _tp_ath_mod.build_tp_athlete_home_grid_html(
            intervals_latest=icu_latest,
            intervals_snapshot=icu_snapshot,
            intervals_alerts=icu_alerts,
            lac_lt2_html=lac_lt2_txt,
            lac_sub_txt=lac_sub_txt,
            lac_date_txt=lac_date_txt,
        )
        if hasattr(st, "html"):
            st.html(hud_html)
        else:
            st.markdown(hud_html, unsafe_allow_html=True)

        # Verificar estado de ficha y cumpleaños antes de pintar el menú (para badge de Perfil)
        import wolfy_bot
        try:
            import birthday_service
            birthday_service.process_todays_birthdays_auto()
        except Exception:
            pass

        prof_status = wolfy_bot.get_athlete_profile_status(member_id) if member_id else {"is_complete": True, "is_birthday_today": False, "pct": 100, "missing_core": []}

        # ── NAVEGACIÓN PRINCIPAL DESTACADA Y DESLIZABLE (JUSTO DEBAJO DE RECUPERACIÓN HOY) ──
        # Persiste la pestaña activa en `?view=...` y muestra botones de alto contraste con pista de deslizamiento.
        nav_header_html = """
        <div class="tp-nav-header">
            <span class="tp-nav-title">🧭 Secciones del Portal</span>
            <span class="tp-nav-swipe-hint">👉 Desliza para ver más <span class="tp-nav-swipe-arrow">➔</span></span>
        </div>
        """
        if hasattr(st, "html"):
            st.html(nav_header_html)
        else:
            st.markdown(nav_header_html, unsafe_allow_html=True)

        prof_tab_lbl = "👤 Perfil ⚠️" if (member_id and not prof_status.get("is_complete")) else "👤 Perfil"
        _ath_view_keys = ["salud", "planes", "wolfy", "sangre", "lactato", "sueno", "perfil"]
        _ath_view_labels = {
            "salud": "📈 Salud y Carga",
            "planes": "🏁 Planes",
            "wolfy": "🐺 Wolfy AI",
            "sangre": "🩸 Sangre",
            "lactato": "🧪 Lactato",
            "sueno": "💤 Sueño",
            "perfil": prof_tab_lbl,
        }
        if "ath_active_nav" not in st.session_state:
            _qp_view = str(st.query_params.get("view", "") or "").strip().lower()
            st.session_state["ath_active_nav"] = _qp_view if _qp_view in _ath_view_keys else "salud"
        elif st.session_state["ath_active_nav"] not in _ath_view_keys:
            st.session_state["ath_active_nav"] = "salud"

        active_ath_view = st.radio(
            "Sección del Portal",
            _ath_view_keys,
            horizontal=True,
            format_func=lambda k: _ath_view_labels.get(k, k),
            key="ath_active_nav",
            label_visibility="collapsed",
        )
        if st.query_params.get("view") != active_ath_view:
            st.query_params["view"] = active_ath_view

        with st.container(key="tp_nav_triggers"):
            for _trig_act in ("avatar", "pmc", "rec", "phys", "lactato", "planes", "perfil"):
                st.button(
                    _trig_act,
                    key=f"tp_go_{_trig_act}",
                    on_click=_apply_tp_card_jump,
                    args=(_trig_act, member_id),
                )

        # ── BOTONES DE UTILIDAD (REFRESCAR / SALIR) DEBAJO DEL MENÚ PRINCIPAL ──
        col_sync, col_logout = st.columns([1, 1])
        with col_sync:
            if st.button("🔄 Refrescar", key="sync_btn", use_container_width=True, help="Refresca y sincroniza la última versión en tu teléfono"):
                st.cache_data.clear()
                st.cache_resource.clear()
                st.query_params["_t"] = str(int(datetime.now().timestamp()))
                st.toast("⚡ AlphaX actualizado con éxito", icon="🔄")
                st.rerun()

        with col_logout:
            if st.button("Salir", key="logout_btn", use_container_width=True):
                st.session_state["athlete_user"] = None
                st.session_state["athlete_member_id"] = None
                st.session_state["logged_out"] = True
                st.session_state["show_avatar_editor"] = False
                try:
                    cookie_controller.set(ATHLETE_COOKIE_NAME, "", max_age=0)
                    cookie_controller.set("athlete_user_cookie", "", max_age=0)
                except Exception:
                    pass
                st.query_params.clear()
                st.query_params["app"] = "atletas"
                st.rerun()

        # Puente JS ligero (height=0): convierte clics en Avatar/PMC/Recuperación/FTP en navegación
        # instantánea sin recarga completa y desplaza suavemente hacia la gráfica correspondiente.
        _should_scroll_now = bool(st.session_state.pop("tp_scroll_to_content", False))
        try:
            import streamlit.components.v1 as _st_components
            _st_components.html(
                f"""<script>
                (function() {{
                    try {{
                        const pWin = window.parent;
                        const pDoc = pWin.document;
                        if (!pWin.__axTpCardNavBound) {{
                            pWin.__axTpCardNavBound = true;
                            pDoc.addEventListener('click', function(ev) {{
                                const link = ev.target && ev.target.closest ? ev.target.closest('a[data-tp-action]') : null;
                                if (!link) return;
                                const act = link.getAttribute('data-tp-action');
                                if (!act) return;
                                const btn = pDoc.querySelector('.st-key-tp_go_' + act + ' button');
                                if (btn) {{
                                    ev.preventDefault();
                                    ev.stopPropagation();
                                    btn.click();
                                }}
                            }}, true);
                        }}
                        if ({'true' if _should_scroll_now else 'false'}) {{
                            setTimeout(function() {{
                                const anchor = pDoc.getElementById('tp-content-anchor');
                                if (anchor) {{
                                    anchor.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
                                }}
                            }}, 140);
                        }}
                    }} catch (e) {{}}
                }})();
                </script>""",
                height=0,
            )
        except Exception:
            pass

        # ── AVISO DESTACADO DE MENSUALIDAD AL ENTRAR (SOLO SI NO ESTÁ AL DÍA) ──
        if not pay_status["is_paid"]:
            wa_unpaid_text = ", ".join(pay_status["unpaid_months"]) if pay_status["unpaid_months"] else pay_status["current_month"]
            wa_pay_msg = f"¡Hola AlphaX! Adjunto mi comprobante de pago de la mensualidad ({wa_unpaid_text}) - {atleta} 🐺"
            wa_pay_url = f"https://wa.me/?text={urllib.parse.quote(wa_pay_msg)}"

            if pay_status["status_level"] == "yellow":
                notice_html = f"""
                <div style="background: linear-gradient(135deg, rgba(255, 170, 0, 0.12), rgba(18, 22, 34, 0.95)); border: 1.5px solid #FFAA00; border-radius: 14px; padding: 14px 16px; margin: 10px 0 14px 0; box-shadow: 0 4px 18px rgba(255, 170, 0, 0.15);">
                    <div style="display: flex; align-items: flex-start; gap: 12px;">
                        <span style="font-size: 1.6rem; line-height: 1;">⚠️</span>
                        <div style="flex-grow: 1;">
                            <div style="color: #FFAA00; font-size: 0.95rem; font-weight: 900; letter-spacing: 0.3px;">
                                RECORDATORIO DE PAGO: MENSUALIDAD {pay_status['current_month']}
                            </div>
                            <div style="color: #E2E8F0; font-size: 0.84rem; margin-top: 4px; line-height: 1.4;">
                                Hola <b>{atleta}</b>, te recordamos que el plazo oportuno para el pago de tu mensualidad de <b>{pay_status['current_month']}</b> vence el <b>día 10</b> de este mes (estamos a día {pay_status['current_day']}). ¡Agradecemos tu gestión a tiempo para mantener tus entrenamientos al 100%!
                            </div>
                            <div style="margin-top: 10px;">
                                <a href="{wa_pay_url}" target="_blank" style="text-decoration: none;">
                                    <button style="background-color: #25D366; color: white; border: none; padding: 7px 14px; border-radius: 7px; font-weight: 800; font-size: 0.8rem; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; box-shadow: 0 3px 10px rgba(37, 211, 102, 0.3);">
                                        📲 Reportar Pago por WhatsApp
                                    </button>
                                </a>
                            </div>
                        </div>
                    </div>
                </div>
                """
            else: # Red (Vencido)
                notice_html = f"""
                <div style="background: linear-gradient(135deg, rgba(255, 51, 85, 0.18), rgba(22, 14, 20, 0.98)); border: 2px solid #FF3355; border-radius: 14px; padding: 14px 16px; margin: 10px 0 14px 0; box-shadow: 0 0 22px rgba(255, 51, 85, 0.28);">
                    <div style="display: flex; align-items: flex-start; gap: 12px;">
                        <span style="font-size: 1.6rem; line-height: 1;">🚨</span>
                        <div style="flex-grow: 1;">
                            <div style="color: #FF3355; font-size: 0.98rem; font-weight: 900; letter-spacing: 0.4px; text-transform: uppercase;">
                                AVISO CRÍTICO: MENSUALIDAD PENDIENTE DE PAGO
                            </div>
                            <div style="color: #FFFFFF; font-size: 0.85rem; margin-top: 4px; line-height: 1.4;">
                                Estimado/a <b>{atleta}</b>, registras mensualidad pendiente de <b>{wa_unpaid_text}</b>. La fecha límite del <b>día 10</b> ya fue superada. Por favor realiza tu pago lo antes posible para no presentar interrupciones en tu planificación y acompañamiento deportivo.
                            </div>
                            <div style="margin-top: 10px;">
                                <a href="{wa_pay_url}" target="_blank" style="text-decoration: none;">
                                    <button style="background-color: #FF3355; color: white; border: none; padding: 8px 16px; border-radius: 7px; font-weight: 800; font-size: 0.82rem; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; box-shadow: 0 4px 14px rgba(255, 51, 85, 0.4);">
                                        📲 Enviar Comprobante por WhatsApp
                                    </button>
                                </a>
                            </div>
                        </div>
                    </div>
                </div>
                """
            if hasattr(st, "html"):
                st.html(notice_html)
            else:
                st.markdown(notice_html, unsafe_allow_html=True)

        if st.session_state.get("last_score"):
            st.success(st.session_state["last_score"])
            st.session_state["last_score"] = None

        if prof_status.get("is_birthday_today"):
            age_txt = f" por tus {prof_status['age_turning']} años" if prof_status.get("age_turning") else ""
            bday_banner = f"""
            <div style="background:linear-gradient(135deg, rgba(0,238,255,0.22), rgba(0,255,136,0.16));
                        border:2px solid #00EEFF; border-radius:15px; padding:14px 16px; margin:6px 0 12px 0;
                        text-align:center; box-shadow:0 0 22px rgba(0,238,255,0.3);">
                <div style="font-size:1.35rem; font-weight:900; color:#FFFFFF;">🎂 ¡FELIZ CUMPLEAÑOS, {atleta.split()[0].title()}! 🎉🐺</div>
                <div style="color:#E2E8F0; font-size:0.86rem; margin-top:4px; line-height:1.45;">
                    Todo el equipo de <b>AlphaX Endurance Coaching</b> te felicita{age_txt}. ¡Que venga un año lleno de salud, récords y grandes metas!
                </div>
            </div>
            """
            if hasattr(st, "html"):
                st.html(bday_banner)
            else:
                st.markdown(bday_banner, unsafe_allow_html=True)

        if member_id and not prof_status.get("is_complete"):
            miss_txt = ", ".join(prof_status.get("missing_core", []))
            pct_val = prof_status.get("pct", 0)
            incomp_html = f"""
            <div style="background:linear-gradient(135deg, rgba(255,215,0,0.12), rgba(16,22,36,0.95));
                        border:1.5px solid rgba(255,215,0,0.6); border-radius:14px; padding:12px 14px; margin:4px 0 10px 0;">
                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                    <span style="color:#FFD700; font-weight:900; font-size:0.88rem;">📋 Completa tu Ficha AlphaX ({pct_val}%)</span>
                    <span style="background:rgba(255,215,0,0.18); color:#FFD700; font-size:0.68rem; font-weight:800; padding:2px 8px; border-radius:8px;">Para Wolfy y Club</span>
                </div>
                <div style="background:rgba(255,255,255,0.1); border-radius:6px; height:6px; margin:7px 0; overflow:hidden;">
                    <div style="background:linear-gradient(90deg,#FFD700,#00EEFF); width:{max(6, pct_val)}%; height:100%;"></div>
                </div>
                <div style="color:#E2E8F0; font-size:0.78rem; line-height:1.4;">
                    Te falta completar: <b>{miss_txt}</b>. Llenar tu ficha ayuda a que <b>Wolfy AI Coach</b> te dé respuestas exactas según tu edad, altitud y disciplinas, y permite felicitarte en tu cumpleaños 🎂.
                </div>
            </div>
            """
            if hasattr(st, "html"):
                st.html(incomp_html)
            else:
                st.markdown(incomp_html, unsafe_allow_html=True)
            with st.expander("✍️ Completar mi Ficha ahora (toma 1 minuto)", expanded=False):
                wolfy_bot.render_athlete_biometric_profile_editor(
                    member_id, key_prefix="ath_quick_prof", expanded=True, is_admin=False, use_expander=False
                )

        # Ancla de desplazamiento suave al tocar tarjetas superiores (Fitness, Recuperación, FTP, etc.)
        st.markdown('<div id="tp-content-anchor" style="scroll-margin-top: 12px;"></div>', unsafe_allow_html=True)

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: WOLFY AI COACH (MENTOR DEPORTIVO Y ASISTENTE ALPHAX)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "wolfy":
            wolfy_bot.render_wolfy_tab(member_id, is_admin=False)

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: PLANES DE CARRERA (SOLO LECTURA — PACING + NUTRICIÓN)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "planes":
            import race_strategy_ui
            race_strategy_ui.render_athlete_race_plans_tab(member_id, atleta)

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: SALUD, CARGA PMC, FTP Y ZONAS (GARMIN / INTERVALS.ICU)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "salud":
            try:
                import importlib as _imp_icu_p
                import intervals_ui as _icu_ui_p
                if getattr(_icu_ui_p, "UI_VERSION", "") != "2026-12-24-interactive":
                    _icu_ui_p = _imp_icu_p.reload(_icu_ui_p)
                if member_id:
                    _icu_ui_p.render_athlete_intervals_tab(
                        member_id=member_id,
                        athlete_name=atleta,
                        is_admin=False,
                        key_prefix=f"ath_icu_{member_id}",
                    )
                else:
                    st.info("Tu cuenta aún no tiene un perfil de deportista vinculado.")
            except Exception as e_icu_p:
                st.warning(f"No se pudo cargar tu panel de Garmin / Intervals.icu: {e_icu_p}")

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: MI PERFIL COMPLETO (FOTO + DATOS PARA WOLFY Y CLUB)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "perfil":
            st.markdown("<h3 style='text-align: center; color: #00EEFF; font-weight: 900;'>👤 MI FICHA COMPLETA DE DEPORTISTA ALPHAX</h3>", unsafe_allow_html=True)
            if member_id:
                with st.expander("📷 Foto de Perfil del Deportista", expanded=not bool(member_avatar_b64)):
                    _render_avatar_uploader_panel(member_id, member_avatar_b64, key_prefix="prof_tab")
            st.caption(
                "Mantén actualizados tus datos personales, estatura, peso, altitud, ciudad, correo electrónico y todas tus disciplinas deportivas de interés para que Wolfy AI Coach y tu entrenador personalicen al máximo tu preparación."
            )
            wolfy_bot.render_athlete_biometric_profile_editor(
                member_id, key_prefix="ath_tab_prof", expanded=True, is_admin=False, use_expander=False
            )

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: SUEÑO Y RECUPERACIÓN (VISUALIZACIÓN + REGISTRO + GUÍA)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "sueno":
            st.markdown("<h3 style='text-align: center; color: #00EEFF; font-weight: bold;'>📈 EVOLUCIÓN Y ESTADO DE SUEÑO (ASSQ)</h3>", unsafe_allow_html=True)
            if member_id:
                try:
                    with SessionLocal() as session:
                        records = session.query(SleepRecord).filter(SleepRecord.member_id == member_id).order_by(SleepRecord.date).all()
                        if records:
                            df_history = pd.DataFrame([{
                                "Fecha": format_date_es(r.date),
                                "Score (SDS)": r.sds_score,
                                "Categoría": r.clinical_category
                            } for r in records])

                            fig = go.Figure()
                            _sds_bands_a = [
                                (-0.5, 4.5, "rgba(0, 230, 118, 0.20)", "Óptimo (0-4)", "#00FF88"),
                                (4.5, 7.5, "rgba(0, 176, 255, 0.18)", "Leve (5-7)", "#00EEFF"),
                                (7.5, 10.5, "rgba(255, 170, 0, 0.20)", "Moderado (8-10)", "#FFAA00"),
                                (10.5, 17.5, "rgba(255, 51, 85, 0.22)", "Severo (11-17)", "#FF3355"),
                            ]
                            for _by0, _by1, _bfill, _blbl, _bcol in _sds_bands_a:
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
                                line=dict(width=3.5, color="#00EEFF"),
                                marker=dict(symbol="circle", size=10, line=dict(width=2, color="#FFFFFF"), color="#00EEFF"),
                                showlegend=False,
                            ))

                            fig.update_layout(
                                title=dict(text="EVOLUCIÓN DE CALIDAD DEL SUEÑO", x=0.5, xanchor='center', font=dict(size=16, color="#00EEFF", weight="bold")),
                                paper_bgcolor="rgba(14, 18, 28, 0.95)", 
                                plot_bgcolor="rgba(0,0,0,0)", 
                                font_color="#F0F4F8",
                                dragmode=False,
                                margin=dict(l=10, r=10, t=55, b=10),
                                yaxis=dict(range=[18, -1], title=dict(text="SCORE (SDS)", font=dict(color="#8E9BAE"), standoff=0), fixedrange=True, showgrid=True, gridcolor="rgba(255, 255, 255, 0.08)", tickfont=dict(color="#F0F4F8"), ticks=""),
                                xaxis=dict(title=dict(text="FECHA", font=dict(color="#8E9BAE"), standoff=0), fixedrange=True, showgrid=False, tickfont=dict(color="#F0F4F8"), type="category", ticks=""),
                                xaxis2=dict(overlaying="x", range=[0.0, 1.0], visible=False, showgrid=False, zeroline=False, fixedrange=True),
                                showlegend=False,
                            )
                            st.plotly_chart(fig, use_container_width=True, theme=None, config={'displayModeBar': False, 'staticPlot': True})

                            last_record = session.query(SleepRecord).filter(SleepRecord.member_id == member_id).order_by(SleepRecord.date.desc(), SleepRecord.id.desc()).first()
                            if last_record:
                                st.markdown(
                                    f"""
                                    <div style="background: rgba(255, 255, 255, 0.08); border: 1px solid rgba(0, 238, 255, 0.3); border-radius: 12px; padding: 15px; margin-top: 15px; margin-bottom: 15px;">
                                        <h3 style="margin-top: 0; color: #00EEFF; font-size: 1.1rem; font-weight: bold; display: flex; align-items: center; gap: 8px;">
                                            💡 TU RECOMENDACIÓN DE RECUPERACIÓN ACTUAL (Score: {last_record.sds_score}/17)
                                        </h3>
                                        <p style="margin-bottom: 0; line-height: 1.5; color: #FFFFFF; font-size: 0.95rem;">
                                            {obtener_recomendaciones(last_record.sds_score)}
                                        </p>
                                    </div>
                                    """,
                                    unsafe_allow_html=True
                                )
                        else:
                            st.info("Aún no tienes registros de sueño guardados. Diligencia el formulario abajo para tu primer reporte.")
                except Exception as e:
                    st.error(f"Error cargando historial de sueño: {e}")
            else:
                st.info("No se encontró tu perfil de atleta en la base de datos.")

            # Sección de Registro de Sueño
            st.markdown("---")
            st.markdown("<h4 style='color: #00EEFF; font-weight: bold;'>📝 Registrar Nuevo Reporte de Sueño (ASSQ)</h4>", unsafe_allow_html=True)
            with st.form("form_assq", clear_on_submit=True):
                st.subheader("💤 Calidad del Descanso")

                horas = st.radio("**1. En los ultimos 7 dias, ¿cuántas horas de sueño real tuviste por la noche? (Es diferente del número de horas que pasaste en la cama)**", 
                                 options=list(puntajes_horas.keys()), index=None)

                calidad = st.radio("**2. ¿Qué tan satisfecho/insatisfecho estás con la calidad de tu sueño?**", 
                                   options=list(puntajes_calidad.keys()), index=None)

                latencia = st.radio("**3. En los ultimos 7 dias, ¿cuánto tiempo te toma habitualmente quedarte dormido cada noche?**", 
                                    options=list(puntajes_latencia.keys()), index=None)

                despertares = st.radio("**4. ¿Con qué frecuencia tienes problemas para mantenerte dormido?**", 
                                       options=list(puntajes_despertares.keys()), index=None)

                medicamentos = st.radio("**5. En los ultimos 7 dias, ¿con qué frecuencia has tomado medicamentos (recetados o de venta libre) para ayudarte a dormir?**", 
                                       options=list(puntajes_medicamentos.keys()), index=None)

                st.markdown("---")
                submitted = st.form_submit_button("ENVIAR REPORTE", use_container_width=True)

            if submitted:
                if horas is None or calidad is None or latencia is None or despertares is None or medicamentos is None:
                    st.error("⚠️ Por favor responde todas las preguntas antes de enviar el reporte.")
                else:
                    with st.spinner('Guardando tu reporte...'):
                        sds_score = (
                            puntajes_horas[horas] + 
                            puntajes_calidad[calidad] + 
                            puntajes_latencia[latencia] + 
                            puntajes_despertares[despertares] +
                            puntajes_medicamentos[medicamentos]
                        )

                        if sds_score <= 4: categoria = "Sin problema clínico"
                        elif sds_score <= 7: categoria = "Problema leve"
                        elif sds_score <= 10: categoria = "Problema moderado"
                        else: categoria = "Problema grave"

                        if member_id:
                            try:
                                with SessionLocal() as session:
                                    nuevo_registro = SleepRecord(
                                        member_id=member_id,
                                        sds_score=sds_score,
                                        clinical_category=categoria,
                                        raw_hours=horas,
                                        raw_quality=calidad,
                                        raw_latency=latencia,
                                        raw_awakenings=despertares,
                                        raw_medications=medicamentos
                                    )
                                    session.add(nuevo_registro)
                                    session.commit()

                                    st.session_state["last_score"] = f"✅ Reporte enviado a tu coach. 📊 **Tu último Score SDS:** {sds_score}/17 ({categoria})"
                                    st.session_state["show_toast"] = True
                                    st.rerun()
                            except Exception as e:
                                st.error(f"Error técnico al guardar: {e}")
                        else:
                            st.error("⚠️ No se encontró tu nombre en la base de datos.")

            # Guía e Interpretación al final
            st.markdown("---")
            st.markdown("<h4 style='text-align: center; color: #00EEFF; font-weight: bold;'>📊 GUÍA E INTERPRETACIÓN DEL SCORE DE SUEÑO (ESS / ASSQ)</h4>", unsafe_allow_html=True)
            st.image("assq_banner.jpg", use_container_width=True)

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: HEMOGRAMAS (CARGAR + HISTORIAL + ALERTAS + GRÁFICAS)
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "sangre":
            st.markdown("<h3 style='text-align: center; color: #00EEFF; font-weight: bold;'>🩸 HISTORIAL Y CARGA DE MARCADORES CLÍNICOS</h3>", unsafe_allow_html=True)

            # Obtener y permitir verificar el perfil de género del atleta de forma segura
            ath_gender = "Hombre"
            if member_id:
                with SessionLocal() as s_ath:
                    try:
                        res_g = s_ath.execute(text("SELECT gender FROM members WHERE id = :mid"), {"mid": member_id}).scalar()
                        if res_g:
                            ath_gender = str(res_g).strip()
                    except Exception:
                        try:
                            m_curr = s_ath.query(Member).filter(Member.id == member_id).first()
                            if m_curr:
                                ath_gender = getattr(m_curr, "gender", None) or "Hombre"
                        except Exception:
                            ath_gender = "Hombre"

            if not ath_gender or ath_gender not in ["Hombre", "Mujer"]:
                ath_gender = "Hombre"

            col_g1, col_g2, col_g3 = st.columns([1, 2, 1])
            with col_g2:
                g_choice = st.radio(
                    "Perfil fisiológico para rangos de referencia:",
                    ["👨 Hombre", "👩 Mujer"],
                    index=1 if ath_gender == "Mujer" else 0,
                    horizontal=True,
                    key=f"ath_gender_toggle_{member_id}"
                )
                new_ath_gender = "Mujer" if "Mujer" in g_choice else "Hombre"
                if new_ath_gender != ath_gender and member_id:
                    with SessionLocal() as s_up:
                        try:
                            s_up.execute(text("UPDATE members SET gender = :g WHERE id = :mid"), {"g": new_ath_gender, "mid": member_id})
                            s_up.commit()
                        except Exception:
                            pass
                        try:
                            m_up = s_up.query(Member).filter(Member.id == member_id).first()
                            if m_up and hasattr(m_up, "gender"):
                                m_up.gender = new_ath_gender
                                s_up.commit()
                        except Exception:
                            pass
                    st.toast(f"Perfil actualizado a {new_ath_gender}", icon="🧬")
                    st.rerun()
                ath_gender = new_ath_gender

            BLOODWORK_RANGES_FULL = get_bloodwork_ranges(ath_gender)
            gender_badge = "👩 Mujer" if ath_gender == "Mujer" else "👨 Hombre"

            from bloodwork_ui import (
                render_bloodwork_upload_wizard,
                render_bloodwork_manager,
                render_duplicate_cleanup_banner,
            )

            records = []
            if member_id:
                try:
                    with SessionLocal() as session:
                        records = session.query(BloodworkRecord).filter(
                            BloodworkRecord.member_id == member_id
                        ).order_by(BloodworkRecord.date.desc(), BloodworkRecord.id.desc()).all()
                except Exception as e:
                    st.error(f"Error cargando hemogramas: {e}")

            subtab_bw_res, subtab_bw_up, subtab_bw_mgr = st.tabs([
                "📊 Mis Resultados",
                "📤 Subir Examen",
                f"🗂️ Gestionar ({len(records)})",
            ])

            # ── SUB-TAB 1: MIS RESULTADOS, ALERTAS Y GRÁFICAS ─────────────
            with subtab_bw_res:
                if member_id:
                    render_duplicate_cleanup_banner(
                        records=records,
                        member_id=member_id,
                        SessionLocal=SessionLocal,
                        BloodworkRecord=BloodworkRecord,
                        key_prefix=f"ath_res_{member_id}",
                    )

                if records:
                    marker_keys = ALL_MARKER_KEYS

                    table_html = """
                    <div style="overflow-x: auto; max-width: 100%;">
                    <table style="width:100%; border-collapse:collapse; font-size:0.82rem; background:#121212; border-radius:10px; overflow:hidden; border:1px solid #222;">
                    <thead>
                    <tr style="background:#181828; border-bottom:1px solid rgba(255,255,255,0.08);">
                        <th rowspan="2" style="padding:10px 12px; color:#00EEFF; text-align:left; font-size:0.85rem; vertical-align:middle; position:sticky; left:0; background:#181828; z-index:2;">Fecha</th>
                    """
                    for key in marker_keys:
                        r = BLOODWORK_RANGES_FULL[key]
                        c_color = r["color"]
                        table_html += f'<th colspan="2" style="padding:10px 8px; color:{c_color}; text-align:center; border-left:1px solid rgba(255,255,255,0.08); font-size:0.8rem; background:{r["bg"]}; vertical-align:middle; white-space:nowrap;">{r["emoji"]} {r["name"]}<br><span style="font-size:0.7rem; color:{c_color}CC; font-weight:normal;">({r["unit"]})</span></th>'

                    table_html += '<th rowspan="2" style="padding:10px; color:#888; text-align:center; border-left:1px solid rgba(255,255,255,0.08); vertical-align:middle;">Notas</th>'
                    table_html += '<th rowspan="2" style="padding:10px; color:#888; text-align:center; border-left:1px solid rgba(255,255,255,0.08); vertical-align:middle;">PDF</th>'
                    table_html += '</tr><tr style="background:#141422; border-bottom:2px solid #00EEFF;">'

                    for key in marker_keys:
                        r = BLOODWORK_RANGES_FULL[key]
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
                            r = BLOODWORK_RANGES_FULL[key]
                            val = getattr(rec, key, None)
                            prev_val = getattr(prev_rec, key, None) if prev_rec else None
                            label, val_status_color = classify_bloodwork_value(key, val, ath_gender)
                            val_str = f"{val:.1f}" if val is not None else "—"

                            table_html += f'<td style="padding:8px 6px; text-align:center; border-left:1px solid rgba(255,255,255,0.05); background:{r["bg"]}; white-space:nowrap;">'
                            table_html += f'<span style="font-weight:bold; color:{val_status_color}; font-size:0.88rem;">{val_str}</span> {badge_html_ath(label, val_status_color)}'
                            table_html += '</td>'

                            table_html += f'<td style="padding:8px 6px; text-align:center; background:{r["bg"]}; white-space:nowrap;">'
                            table_html += f'{delta_html_ath(val, prev_val, default_color=r["color"])}'
                            table_html += '</td>'

                        notes_str = (rec.notes or "")[:30]
                        pdf_str = "📎" if rec.pdf_filename else ""
                        table_html += f'<td style="padding:8px 6px; text-align:center; color:#888; font-size:0.8rem; border-left:1px solid rgba(255,255,255,0.05);">{notes_str}</td>'
                        table_html += f'<td style="padding:8px 6px; text-align:center; border-left:1px solid rgba(255,255,255,0.05);">{pdf_str}</td>'
                        table_html += "</tr>"

                    table_html += "</tbody></table></div>"
                    st.markdown(table_html, unsafe_allow_html=True)

                    # Alertas del último examen
                    latest = records[0]
                    alerts = get_clinical_alerts(latest, gender=ath_gender)
                    if alerts:
                        st.markdown(f"#### 💡 Observaciones de tu Último Examen ({gender_badge})")
                        for icon, title, msg, color in alerts:
                            st.markdown(
                                f"""
                                <div style="background:{color}15; border-left:4px solid {color}; padding:10px 14px; border-radius:6px; margin-bottom:8px;">
                                    <strong style="color:{color};">{icon} {title}:</strong> <span style="color:#EEE;">{msg}</span>
                                </div>
                                """,
                                unsafe_allow_html=True
                            )

                    # ── Gráficas Plotly de evolución (5 Grupos) ─────
                    st.markdown("---")
                    st.markdown(f"<h4 style='text-align: center; color: #00EEFF; font-weight: bold;'>📈 EVOLUCIÓN TEMPORAL DE TUS BIOMARCADORES ({gender_badge})</h4>", unsafe_allow_html=True)

                    records_chrono = list(reversed(records))
                    dates_list = [r.date.strftime("%d/%m/%Y") if r.date else "" for r in records_chrono]

                    marker_groups = [
                        ("hemoglobin", "vcm", "chcm"),
                        ("rbc", "hematocrit", "ferritin"),
                        ("ck", "vitamin_b12", "folic_acid"),
                        ("total_cholesterol", "hdl", "ldl", "triglycerides"),
                        ("glucose", "hba1c", "pcr_us"),
                    ]

                    import importlib as _imp_bw_ath
                    import bloodwork_constants as _bw_mod_ath
                    if not hasattr(_bw_mod_ath, "build_bloodwork_marker_figure"):
                        _bw_mod_ath = _imp_bw_ath.reload(_bw_mod_ath)
                    _build_bw_fig_ath = _bw_mod_ath.build_bloodwork_marker_figure
                    for group in marker_groups:
                        cols = st.columns(len(group))
                        for col, key in zip(cols, group):
                            with col:
                                r = BLOODWORK_RANGES_FULL[key]
                                values = [getattr(rec, key, None) for rec in records_chrono]
                                values_clean = [v for v in values if v is not None]

                                if not values_clean:
                                    st.info(f"Sin datos de {r['name']}")
                                    continue

                                fig = _build_bw_fig_ath(r, key, dates_list, values)
                                st.plotly_chart(
                                    fig,
                                    use_container_width=True,
                                    theme=None,
                                    config={'displayModeBar': False, 'staticPlot': True},
                                )

                    # Tabla de referencia completa para deportistas de resistencia (Hombres y Mujeres)
                    st.markdown("---")
                    with st.expander("📖 Guía y Tabla de Rangos de Referencia (Hombres y Mujeres - Atletas de Resistencia)", expanded=False):
                        ref_html = generate_endurance_reference_table_html(gender=ath_gender)
                        try:
                            st.html(ref_html)
                        except AttributeError:
                            st.markdown(ref_html, unsafe_allow_html=True)
                else:
                    st.info("📥 Aún no tienes exámenes de sangre registrados. Toca la pestaña **📤 Subir Examen** aquí arriba para cargar tu primer PDF o foto.")

            # ── SUB-TAB 2: SUBIR NUEVO EXAMEN (ASISTENTE EN 3 PASOS) ──────
            with subtab_bw_up:
                if member_id:
                    render_bloodwork_upload_wizard(
                        member_id=member_id,
                        gender=ath_gender,
                        ranges=BLOODWORK_RANGES_FULL,
                        SessionLocal=SessionLocal,
                        BloodworkRecord=BloodworkRecord,
                        key_prefix=f"ath_up_{member_id}",
                        is_coach=False,
                    )
                else:
                    st.warning("No se encontró tu perfil de deportista para registrar exámenes.")

            # ── SUB-TAB 3: GESTIONAR EXÁMENES (COMPLETAR / EDITAR / BORRAR) ─
            with subtab_bw_mgr:
                if member_id:
                    render_bloodwork_manager(
                        records=records,
                        member_id=member_id,
                        gender=ath_gender,
                        ranges=BLOODWORK_RANGES_FULL,
                        SessionLocal=SessionLocal,
                        BloodworkRecord=BloodworkRecord,
                        key_prefix=f"ath_mgr_{member_id}",
                        is_coach=False,
                    )
                else:
                    st.warning("No se encontró tu perfil de deportista.")

        # ══════════════════════════════════════════════════════════════════
        #  SECCIÓN: VER MIS MEDICIONES DE LACTATO
        # ══════════════════════════════════════════════════════════════════
        if active_ath_view == "lactato":
            st.markdown("<h3 style='text-align: center; color: #00EEFF; font-weight: bold;'>🧪 HISTORIAL Y CURVAS DE LACTATO</h3>", unsafe_allow_html=True)
            if member_id:
                try:
                    with SessionLocal() as session:
                        tests = session.query(LactateTest).filter(
                            LactateTest.member_id == member_id
                        ).order_by(LactateTest.date.desc()).all()

                        if tests:
                            st.markdown("#### 📋 Pruebas Registradas")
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
                            st.dataframe(df_history.drop(columns=["id"]), use_container_width=True, hide_index=True)

                            st.markdown("---")
                            st.markdown("#### 📈 Superponer y Comparar Curvas Fisiológicas")
                            st.caption("Selecciona una o varias pruebas para graficar y ver tu evolución de lactato y frecuencia cardíaca:")

                            test_options = {f"{t.date.strftime('%Y-%m-%d')} - {t.sport}": t.id for t in tests}
                            selected_tests = st.multiselect("Pruebas a visualizar:", list(test_options.keys()), default=[list(test_options.keys())[0]])

                            if selected_tests:
                                selected_ids = [test_options[name] for name in selected_tests]

                                fig = make_subplots(specs=[[{"secondary_y": True}]])
                                lac_colors = ["#00EEFF", "#3B82F6", "#1D4ED8", "#60A5FA", "#2563EB"]
                                hr_colors = ["#FF3333", "#F87171", "#DC2626", "#FCA5A5", "#EF4444"]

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

                                    df_plot = df_steps.dropna(subset=["lactate", "watts"]).sort_values("watts")
                                    df_hr_plot = df_steps.dropna(subset=["heart_rate", "watts"]).sort_values("watts")

                                    lac_color = lac_colors[idx % len(lac_colors)]
                                    hr_color = hr_colors[idx % len(hr_colors)]
                                    date_str = t.date.strftime("%Y-%m-%d")
                                    sport_str = t.sport or ""

                                    lac_name = "Lactato" if len(selected_ids) == 1 else f"Lactato ({date_str})"
                                    hr_name = "Pulso" if len(selected_ids) == 1 else f"Pulso ({date_str})"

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

                                    fig.add_trace(
                                        go.Scatter(
                                            x=df_hr_plot["watts"], 
                                            y=df_hr_plot["heart_rate"], 
                                            mode='lines+markers',
                                            name=hr_name,
                                            line=dict(color=hr_color, width=2, dash='dash'),
                                            marker=dict(size=12, symbol='triangle-up')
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

                                        if len(selected_ids) == 1:
                                            fig.add_vline(
                                                x=v4_power,
                                                line_width=1.5,
                                                line_dash="dot",
                                                line_color="#FFD700",
                                                annotation_text=f"V4: {v4_power:.0f} W",
                                                annotation_position="top left",
                                                annotation_font=dict(color="#FFD700", size=11, weight="bold")
                                            )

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

                                title_text = f"TEST DE LACTATO: {sport_str.upper()} - {date_str}" if len(selected_ids) == 1 else "COMPARACIÓN DE PRUEBAS DE LACTATO"
                                fig.update_layout(
                                    title=dict(text=title_text, x=0.5, font=dict(size=16, color="#00EEFF", weight="bold")),
                                    paper_bgcolor="rgba(14, 18, 28, 0.95)",
                                    plot_bgcolor="rgba(14, 18, 28, 0.95)",
                                    font_color="#F0F4F8",
                                    dragmode=False,
                                    margin=dict(l=10, r=10, t=50, b=10),
                                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(color="#FFFFFF", size=10), bgcolor="rgba(15, 19, 30, 0.7)")
                                )
                                fig.update_xaxes(title_text="Potencia / Carga (Watts)", gridcolor="rgba(255, 255, 255, 0.08)", title_font=dict(color="#8E9BAE"), tickfont=dict(color="#FFFFFF"), fixedrange=True)
                                fig.update_yaxes(title_text="Lactato (mmol/L)", secondary_y=False, gridcolor="rgba(255, 255, 255, 0.08)", title_font=dict(color="#00EEFF"), tickfont=dict(color="#00EEFF"), fixedrange=True)
                                fig.update_yaxes(title_text="Frecuencia Cardíaca (lpm)", secondary_y=True, showgrid=False, title_font=dict(color="#FF3366"), tickfont=dict(color="#FF3366"), fixedrange=True)

                                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False, 'staticPlot': True})
                        else:
                            st.info("Aún no tienes pruebas de lactato registradas en tu perfil.")
                except Exception as e:
                    st.error(f"Error cargando pruebas de lactato: {e}")

        # Animación Toast de confirmación
        if st.session_state.get("show_toast"):
            moon_animation = """
            <style>
            @keyframes floatUp {
                0% { transform: translateY(0) rotate(0deg); opacity: 1; }
                80% { opacity: 1; }
                100% { transform: translateY(-150vh) rotate(360deg); opacity: 0; display: none; }
            }
            .moon {
                position: fixed;
                bottom: -100px;
                font-size: 6rem;
                filter: drop-shadow(0 0 20px #FFD700);
                animation: floatUp 3s linear forwards;
                z-index: 999999;
            }
            .m1 { left: 10%; animation-duration: 2.5s; animation-delay: 0s; }
            .m2 { left: 30%; animation-duration: 3s; animation-delay: 0.2s; }
            .m3 { left: 50%; animation-duration: 2.2s; animation-delay: 0.1s; }
            .m4 { left: 70%; animation-duration: 3.5s; animation-delay: 0.4s; }
            .m5 { left: 90%; animation-duration: 2.8s; animation-delay: 0.1s; }
            .m6 { left: 20%; animation-duration: 3.2s; animation-delay: 0.3s; }
            .m7 { left: 80%; animation-duration: 2.6s; animation-delay: 0.5s; }
            </style>
            <div class="moon m1">🌙</div>
            <div class="moon m2">🌙</div>
            <div class="moon m3">🌙</div>
            <div class="moon m4">🌙</div>
            <div class="moon m5">🌙</div>
            <div class="moon m6">🌙</div>
            <div class="moon m7">🌙</div>
            """
            st.markdown(moon_animation, unsafe_allow_html=True)
            st.session_state["show_toast"] = False


if __name__ == "__main__":
    render_athlete_portal()
