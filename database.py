
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, Date, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime
import os
import streamlit as st

# Database setup
# Check for Streamlit Secrets (Cloud) or Environment Variable
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DB_PATH = os.environ.get("DATABASE_URL")

if not DB_PATH:
    try:
        if "DATABASE_URL" in st.secrets:
            DB_PATH = st.secrets["DATABASE_URL"]
    except Exception:
        pass

if not DB_PATH:
    # Local fallback
    DB_FOLDER = os.path.join(os.path.dirname(__file__), "data")
    if not os.path.exists(DB_FOLDER):
        os.makedirs(DB_FOLDER)
    DB_PATH = f"sqlite:///{os.path.join(DB_FOLDER, 'club_crm.db')}"

if DB_PATH.startswith("postgres://"):
    DB_PATH = DB_PATH.replace("postgres://", "postgresql+psycopg2://", 1)
elif DB_PATH.startswith("postgresql://") and not DB_PATH.startswith("postgresql+"):
    DB_PATH = DB_PATH.replace("postgresql://", "postgresql+psycopg2://", 1)

@st.cache_resource(show_spinner=False)
def get_engine(db_url):
    # Optimize pooling settings specifically for Cloud Postgres (Neon)
    if db_url.startswith("sqlite"):
        return create_engine(db_url, echo=False, connect_args={"check_same_thread": False})
    else:
        # pool_recycle=240 limits lifespan of connections to 4 min, below Neon's default autosuspend
        return create_engine(
            db_url,
            echo=False,
            pool_size=5,
            max_overflow=10,
            pool_recycle=240,
            pool_pre_ping=True,
            pool_timeout=15,
            connect_args={"connect_timeout": 10},
        )

engine = get_engine(DB_PATH)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

# Models
class Member(Base):
    __tablename__ = "members"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    group = Column(String) # Carlos, Alejandro, Aprendizaje
    phone = Column(String, nullable=True) # WhatsApp Number (International Format)
    active = Column(Boolean, default=True)
    start_month = Column(String, default="ENERO") # Month the member joined the club
    gender = Column(String, default="Hombre", nullable=True) # "Hombre" o "Mujer" (para rangos clínicos)
    notes = Column(String, nullable=True)

    # Perfil biométrico y deportivo (usado por Wolfy AI Coach y Analíticas)
    email = Column(String, nullable=True)             # Correo electrónico (felicitaciones de cumpleaños y comunicados)
    city = Column(String, nullable=True)              # Ciudad y país donde vive (ej. Rionegro, Colombia)
    height_cm = Column(Float, nullable=True)          # Estatura en cm (ej. 176)
    weight_kg = Column(Float, nullable=True)          # Peso actual en kg (ej. 68.5)
    birth_date = Column(Date, nullable=True)          # Fecha de nacimiento (edad exacta y cumpleaños)
    primary_sport = Column(String, nullable=True)     # Deporte principal (compatibilidad)
    sport_interests = Column(Text, nullable=True)     # JSON con múltiples disciplinas de interés (Triatlón, Running, Trail, MTB, Gravel, Natación...)
    experience_level = Column(String, nullable=True)  # Principiante / Intermedio / Avanzado / Competitivo
    weekly_hours = Column(Float, nullable=True)       # Horas de entrenamiento promedio por semana
    resting_hr = Column(Integer, nullable=True)       # Frecuencia cardíaca en reposo (lpm)
    max_hr = Column(Integer, nullable=True)           # Frecuencia cardíaca máxima (lpm)
    altitude_m = Column(Integer, nullable=True)       # Altitud habitual donde vive/entrena (msnm)
    athlete_goal = Column(String, nullable=True)      # Objetivo / competencia principal
    goal_race_date = Column(Date, nullable=True)      # Fecha de la competencia objetivo principal
    shirt_size = Column(String, nullable=True)        # Talla de uniforme / camiseta (XS, S, M, L, XL, XXL)
    blood_type = Column(String, nullable=True)        # Grupo sanguíneo / RH (O+, O-, A+, etc.)
    emergency_contact = Column(String, nullable=True) # Contacto de emergencia (nombre y teléfono)
    medical_notes = Column(String, nullable=True)     # Alergias, dieta, lesiones o antecedentes
    calibrated_cda = Column(Float, nullable=True)     # CdA real calibrado desde carrera (m²)
    calibrated_cda_bike = Column(String, nullable=True)  # Bici usada en la calibración de CdA
    calibrated_cda_date = Column(Date, nullable=True)    # Fecha de la carrera usada para calibrar CdA
    pb_5k = Column(String, nullable=True)             # Mejor marca 5K (ej. "19:30")
    pb_10k = Column(String, nullable=True)            # Mejor marca 10K (ej. "40:15")
    pb_21k = Column(String, nullable=True)            # Mejor marca 21.1K Media Maratón (ej. "1:28:40")
    pb_42k = Column(String, nullable=True)            # Mejor marca 42.2K Maratón (ej. "3:08:00")
    run_cp_w = Column(Float, nullable=True)           # Potencia Crítica en Running (Stryd / Garmin, W)
    run_re = Column(Float, nullable=True)             # Running Effectiveness Stryd (RE = v / (W/kg), ej. 0.94)
    birthday_email_last_year = Column(Integer, nullable=True)  # Último año en que se envió correo de cumpleaños
    intervals_id = Column(String, nullable=True, index=True)   # Athlete ID en Intervals.icu (ej. "i248201")
    intervals_api_key = Column(String, nullable=True)          # Opcional: API Key personal del atleta (si difiere del Coach)
    avatar_b64 = Column(Text, nullable=True)                   # Foto de perfil del deportista (JPEG base64 220x220)

    transactions = relationship("Transaction", back_populates="member")

class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"))
    period = Column(String)  # Format: "YYYY-MM" or "MonthName" depending on usage, let's stick to Month Name for simplicity with Excel or YYYY-MM
    year = Column(Integer)
    month = Column(String)
    amount = Column(Float)
    status = Column(String)  # PAID, PENDING, WAIVED
    payment_date = Column(Date, default=datetime.now)
    received_by = Column(String, nullable=True) # Account that received the money
    created_at = Column(Date, default=datetime.now)
    
    member = relationship("Member", back_populates="transactions")

class Expense(Base):
    __tablename__ = "expenses"
    
    id = Column(Integer, primary_key=True, index=True)
    description = Column(String)
    amount = Column(Float)
    date = Column(Date, default=datetime.now)
    category = Column(String, nullable=True) # e.g. Operativo, Honorarios, Piscina
    paid_by = Column(String, nullable=True) # Carlos, Alejandro, AlphaX
    created_at = Column(Date, default=datetime.now)

class SleepRecord(Base):
    __tablename__ = "sleep_records"
    
    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"))
    date = Column(Date, default=datetime.now)
    sds_score = Column(Integer)
    clinical_category = Column(String)
    raw_hours = Column(String)
    raw_quality = Column(String)
    raw_latency = Column(String)
    raw_awakenings = Column(String)
    raw_medications = Column(String)
    
    member = relationship("Member")

class AthleteUser(Base):
    __tablename__ = "athlete_users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    athlete_name = Column(String) # Link logically to Member.name
    last_ip = Column(String, nullable=True)
    reset_code_hash = Column(String, nullable=True)
    reset_code_expires = Column(DateTime, nullable=True)
    reset_attempts = Column(Integer, default=0, nullable=True)
    created_at = Column(Date, default=datetime.now)

class LactateTest(Base):
    __tablename__ = "lactate_tests"
    
    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"))
    date = Column(Date, default=datetime.now)
    sport = Column(String)  # Ciclismo, Running
    simulator = Column(String, nullable=True)
    lactate_meter = Column(String, nullable=True)
    bike_or_shoes = Column(String, nullable=True)
    power_source = Column(String, nullable=True)
    weight = Column(Float, nullable=True)
    ftp = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    ctl = Column(Float, nullable=True)
    atl = Column(Float, nullable=True)
    tsb = Column(Float, nullable=True)
    breakfast = Column(String, nullable=True)
    duration = Column(String, nullable=True)
    intensity = Column(String, nullable=True)
    last_training = Column(String, nullable=True)
    
    # Thresholds
    lt1_power = Column(Float, nullable=True)
    lt1_hr = Column(Integer, nullable=True)
    lt1_lactate = Column(Float, nullable=True)
    lt2_power = Column(Float, nullable=True)
    lt2_hr = Column(Integer, nullable=True)
    lt2_lactate = Column(Float, nullable=True)
    
    created_at = Column(Date, default=datetime.now)
    
    member = relationship("Member")
    steps = relationship("LactateTestStep", back_populates="test", cascade="all, delete-orphan")

class LactateTestStep(Base):
    __tablename__ = "lactate_test_steps"
    
    id = Column(Integer, primary_key=True, index=True)
    test_id = Column(Integer, ForeignKey("lactate_tests.id"))
    step_number = Column(String)  # Reposo, 1, 2, 3, etc.
    pot_rel = Column(Float, nullable=True)  # w/kg
    lactate = Column(Float, nullable=True)  # mmol/L
    watts = Column(Float, nullable=True)  # watts or km/h or pace depending on sport
    heart_rate = Column(Integer, nullable=True)  # bpm
    duration = Column(Integer, nullable=True)  # seconds
    rpe = Column(Float, nullable=True)  # borg scale
    
    test = relationship("LactateTest", back_populates="steps")

class BloodworkRecord(Base):
    __tablename__ = "bloodwork_records"
    
    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"))
    date = Column(Date, default=datetime.now)
    
    # 15 marcadores clínicos para deportistas de resistencia
    hemoglobin = Column(Float, nullable=True)        # g/dL
    vcm = Column(Float, nullable=True)               # fL (Volumen Corpuscular Medio)
    chcm = Column(Float, nullable=True)              # g/dL (Concentración Hb Corpuscular Media)
    rbc = Column(Float, nullable=True)               # x10⁶/μL (Recuento Glóbulos Rojos)
    hematocrit = Column(Float, nullable=True)        # %
    ferritin = Column(Float, nullable=True)           # ng/mL
    ck = Column(Float, nullable=True)                # U/L (Creatina Kinasa)
    vitamin_b12 = Column(Float, nullable=True)       # pg/mL (Vitamina B12)
    folic_acid = Column(Float, nullable=True)        # ng/mL (Ácido Fólico)
    total_cholesterol = Column(Float, nullable=True) # mg/dL (Colesterol Total)
    hdl = Column(Float, nullable=True)               # mg/dL (Colesterol HDL)
    ldl = Column(Float, nullable=True)               # mg/dL (Colesterol LDL)
    triglycerides = Column(Float, nullable=True)     # mg/dL (Triglicéridos)
    glucose = Column(Float, nullable=True)           # mg/dL (Glucemia Basal)
    hba1c = Column(Float, nullable=True)             # % (Hemoglobina Glicosilada HbA1c)
    pcr_us = Column(Float, nullable=True)            # mg/L (Proteína C Reactiva Ultra Sensible)
    
    pdf_filename = Column(String, nullable=True)     # Nombre del archivo PDF de referencia
    notes = Column(String, nullable=True)
    
    created_at = Column(Date, default=datetime.now)
    
    member = relationship("Member")

class ClubSetting(Base):
    __tablename__ = "club_settings"
    
    key = Column(String, primary_key=True, index=True)
    value = Column(String, nullable=True)
    updated_at = Column(Date, default=datetime.now)


class WolfyChatMessage(Base):
    __tablename__ = "wolfy_chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"), index=True)
    role = Column(String)      # "user" o "assistant"
    content = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    member = relationship("Member")


class RaceStrategyScenario(Base):
    __tablename__ = "race_strategy_scenarios"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"), index=True)
    scenario_name = Column(String)
    route_name = Column(String)
    distance_km = Column(Float)
    elevation_gain_m = Column(Float)
    estimated_time_sec = Column(Float)
    avg_speed_kmh = Column(Float)
    avg_power_w = Column(Float)
    norm_power_w = Column(Float)
    intensity_factor = Column(Float)
    tss = Column(Float)
    cda = Column(Float)
    total_mass_kg = Column(Float)
    config_json = Column(Text)
    splits_json = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    member = relationship("Member")


class IntervalsWellness(Base):
    """Historial diario de salud y carga sincronizado desde Garmin / Intervals.icu."""
    __tablename__ = "intervals_wellness"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"), nullable=False, index=True)
    intervals_id = Column(String, nullable=True, index=True)
    date = Column(Date, nullable=False, index=True)

    ctl = Column(Float, nullable=True)           # Fitness / Carga crónica
    atl = Column(Float, nullable=True)           # Fatigue / Carga aguda
    tsb = Column(Float, nullable=True)           # Form = CTL - ATL
    ramp_rate = Column(Float, nullable=True)     # Tasa semanal de subida CTL

    hrv = Column(Float, nullable=True)           # HRV RMSSD nocturna (ms)
    hrv_sdnn = Column(Float, nullable=True)      # HRV SDNN (ms)
    resting_hr = Column(Integer, nullable=True)  # FC en reposo (lpm)

    sleep_secs = Column(Integer, nullable=True)  # Duración de sueño en segundos
    sleep_score = Column(Integer, nullable=True) # Puntaje de sueño (0-100)
    sleep_quality = Column(Integer, nullable=True)
    readiness = Column(Integer, nullable=True)

    weight_kg = Column(Float, nullable=True)
    stress = Column(Integer, nullable=True)
    fatigue = Column(Integer, nullable=True)
    soreness = Column(Integer, nullable=True)
    mood = Column(Integer, nullable=True)
    spo2 = Column(Float, nullable=True)
    vo2max = Column(Float, nullable=True)
    steps = Column(Integer, nullable=True)

    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    member = relationship("Member")


class IntervalsAthleteSnapshot(Base):
    """Perfil fisiológico sincronizado de Intervals.icu: mFTP, eFTP, W', Pmax, LTHR, curvas MMP y zonas."""
    __tablename__ = "intervals_athlete_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id"), nullable=False, unique=True, index=True)
    intervals_id = Column(String, nullable=True, index=True)
    intervals_name = Column(String, nullable=True)

    # Ciclismo
    ride_ftp = Column(Float, nullable=True)
    ride_eftp = Column(Float, nullable=True)
    ride_mftp = Column(Float, nullable=True)
    ride_w_prime = Column(Float, nullable=True)   # Julios (J)
    ride_pmax = Column(Float, nullable=True)      # Vatios (W)
    ride_lthr = Column(Integer, nullable=True)    # Umbral FC ciclismo (lpm)
    ride_max_hr = Column(Integer, nullable=True)  # FC máx ciclismo (lpm)
    ride_weight_kg = Column(Float, nullable=True)

    # Running
    run_ftp = Column(Float, nullable=True)
    run_eftp = Column(Float, nullable=True)
    run_mftp = Column(Float, nullable=True)
    run_lthr = Column(Integer, nullable=True)
    run_max_hr = Column(Integer, nullable=True)
    run_threshold_pace_ms = Column(Float, nullable=True)

    # Zonas y Curvas (JSON)
    power_zones_json = Column(Text, nullable=True)
    hr_zones_json = Column(Text, nullable=True)
    power_curve_json = Column(Text, nullable=True)
    run_power_curve_json = Column(Text, nullable=True)

    synced_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    member = relationship("Member")


_intervals_schema_ready = False

def ensure_intervals_schema():
    """Garantiza que las tablas y columnas de Intervals.icu existan incluso tras hot-reload en Streamlit Cloud."""
    global _intervals_schema_ready
    if _intervals_schema_ready:
        return
    from sqlalchemy import text
    is_sqlite = "sqlite" in str(engine.url)
    try:
        Base.metadata.create_all(
            bind=engine,
            tables=[IntervalsWellness.__table__, IntervalsAthleteSnapshot.__table__],
            checkfirst=True,
        )
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            if is_sqlite:
                cols = {str(r[1]).lower() for r in conn.execute(text("PRAGMA table_info(members);")).fetchall()}
                for col_n, col_t in (("intervals_id", "VARCHAR"), ("intervals_api_key", "VARCHAR")):
                    if col_n not in cols:
                        conn.execute(text(f"ALTER TABLE members ADD COLUMN {col_n} {col_t};"))
            else:
                try:
                    conn.execute(text("SET lock_timeout = '3s';"))
                except Exception:
                    pass
                for col_n, col_t in (("intervals_id", "VARCHAR"), ("intervals_api_key", "VARCHAR")):
                    try:
                        conn.execute(text(f"ALTER TABLE members ADD COLUMN IF NOT EXISTS {col_n} {col_t};"))
                    except Exception:
                        pass
                try:
                    conn.execute(text("RESET lock_timeout;"))
                except Exception:
                    pass
        _intervals_schema_ready = True
    except Exception:
        pass

def get_club_setting(key: str, default: str = "") -> str:
    """Obtiene una configuración global del club desde la base de datos central."""
    try:
        with SessionLocal() as session:
            setting = session.query(ClubSetting).filter(ClubSetting.key == key).first()
            if setting and setting.value:
                return setting.value.strip()
    except Exception as e:
        print(f"Error reading club setting {key}: {e}")
    return default

def set_club_setting(key: str, value: str) -> bool:
    """Guarda o actualiza una configuración global del club en la base de datos central."""
    try:
        with SessionLocal() as session:
            setting = session.query(ClubSetting).filter(ClubSetting.key == key).first()
            if not setting:
                setting = ClubSetting(key=key, value=value.strip())
                session.add(setting)
            else:
                setting.value = value.strip()
                setting.updated_at = datetime.now()
            session.commit()
            return True
    except Exception as e:
        print(f"Error saving club setting {key}: {e}")
        return False

_db_initialized = False

def init_db():
    """
    Inicializa tablas y columnas faltantes de forma 100% libre de bloqueos (lock-free):
      - Primero consulta metadatos (information_schema / PRAGMA) con un SELECT instantáneo.
      - Solo ejecuta CREATE TABLE / ALTER TABLE si realmente falta alguna tabla o columna,
        aplicando `lock_timeout = 3s` en PostgreSQL para jamás colgar la aplicación.
    """
    global _db_initialized
    if _db_initialized:
        return

    from sqlalchemy import text
    is_sqlite = "sqlite" in str(engine.url)

    migrations = {
        "members": [
            ("gender", "VARCHAR DEFAULT 'Hombre'"),
            ("email", "VARCHAR"),
            ("city", "VARCHAR"),
            ("height_cm", "FLOAT"),
            ("weight_kg", "FLOAT"),
            ("birth_date", "DATE"),
            ("primary_sport", "VARCHAR"),
            ("sport_interests", "TEXT"),
            ("experience_level", "VARCHAR"),
            ("weekly_hours", "FLOAT"),
            ("resting_hr", "INTEGER"),
            ("max_hr", "INTEGER"),
            ("altitude_m", "INTEGER"),
            ("athlete_goal", "VARCHAR"),
            ("goal_race_date", "DATE"),
            ("shirt_size", "VARCHAR"),
            ("blood_type", "VARCHAR"),
            ("emergency_contact", "VARCHAR"),
            ("medical_notes", "VARCHAR"),
            ("calibrated_cda", "FLOAT"),
            ("calibrated_cda_bike", "VARCHAR"),
            ("calibrated_cda_date", "DATE"),
            ("pb_5k", "VARCHAR"),
            ("pb_10k", "VARCHAR"),
            ("pb_21k", "VARCHAR"),
            ("pb_42k", "VARCHAR"),
            ("run_cp_w", "FLOAT"),
            ("run_re", "FLOAT"),
            ("birthday_email_last_year", "INTEGER"),
            ("intervals_id", "VARCHAR"),
            ("intervals_api_key", "VARCHAR"),
            ("avatar_b64", "TEXT"),
        ],
        "bloodwork_records": [
            ("ck", "FLOAT"),
            ("vitamin_b12", "FLOAT"),
            ("folic_acid", "FLOAT"),
            ("total_cholesterol", "FLOAT"),
            ("hdl", "FLOAT"),
            ("ldl", "FLOAT"),
            ("triglycerides", "FLOAT"),
            ("glucose", "FLOAT"),
            ("hba1c", "FLOAT"),
            ("pcr_us", "FLOAT"),
        ],
        "athlete_users": [
            ("last_ip", "VARCHAR"),
            ("reset_code_hash", "VARCHAR"),
            ("reset_code_expires", "TIMESTAMP"),
            ("reset_attempts", "INTEGER DEFAULT 0"),
        ],
        "sleep_records": [
            ("raw_medications", "VARCHAR"),
        ],
    }

    expected_tables = set(Base.metadata.tables.keys())

    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            # 1. Revisar tablas existentes sin tomar locks
            if is_sqlite:
                res_t = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table';")).fetchall()
            else:
                res_t = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public';")).fetchall()
            existing_tables = {r[0] for r in res_t}

            if not expected_tables.issubset(existing_tables):
                Base.metadata.create_all(bind=engine)

            # 2. Revisar columnas existentes en un solo SELECT sin bloqueos
            existing_cols = {tbl: set() for tbl in migrations}
            if is_sqlite:
                for tbl in migrations:
                    try:
                        rows = conn.execute(text(f"PRAGMA table_info({tbl});")).fetchall()
                        existing_cols[tbl] = {str(r[1]).lower() for r in rows}
                    except Exception:
                        pass
            else:
                rows = conn.execute(
                    text(
                        "SELECT table_name, column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND table_name IN "
                        "('members', 'bloodwork_records', 'athlete_users', 'sleep_records');"
                    )
                ).fetchall()
                for t_name, c_name in rows:
                    if t_name in existing_cols:
                        existing_cols[t_name].add(str(c_name).lower())

            # 3. Ejecutar ALTER TABLE ÚNICAMENTE para las columnas que realmente falten
            missing_ops = []
            for tbl, cols in migrations.items():
                present = existing_cols.get(tbl, set())
                for col_name, col_type in cols:
                    if col_name.lower() not in present:
                        missing_ops.append((tbl, col_name, col_type))

            if missing_ops:
                if not is_sqlite:
                    try:
                        conn.execute(text("SET lock_timeout = '3s';"))
                    except Exception:
                        pass
                for tbl, col_name, col_type in missing_ops:
                    try:
                        if is_sqlite:
                            conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_type};"))
                        else:
                            conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col_name} {col_type};"))
                    except Exception:
                        pass
                if not is_sqlite:
                    try:
                        conn.execute(text("RESET lock_timeout;"))
                    except Exception:
                        pass

        _db_initialized = True
    except Exception:
        try:
            engine.dispose()
        except Exception:
            pass
        # Reintento ligero solo para crear tablas si es BD nueva
        try:
            Base.metadata.create_all(bind=engine)
            _db_initialized = True
        except Exception:
            pass

    
def ensure_avatar_schema():
    """Asegura de forma idempotente la columna members.avatar_b64 en SQLite o PostgreSQL."""
    is_sqlite = DB_PATH.startswith("sqlite")
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            if is_sqlite:
                cols = {str(r[1]).lower() for r in conn.execute(text("PRAGMA table_info(members);")).fetchall()}
                if "avatar_b64" not in cols:
                    conn.execute(text("ALTER TABLE members ADD COLUMN avatar_b64 TEXT;"))
            else:
                conn.execute(text("ALTER TABLE members ADD COLUMN IF NOT EXISTS avatar_b64 TEXT;"))
    except Exception:
        pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


