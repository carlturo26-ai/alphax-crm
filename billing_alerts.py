"""
billing_alerts.py — Control de mensualidades pendientes, pausas/suspensiones de servicio (WAIVED)
y recordatorios en rojo de cartera vencida (meses anteriores al mes actual) para AlphaX CRM.

Reglas de negocio:
  - El mes actual NO se considera "mes anterior vencido"; queda en la lista normal de Pendientes de Pago.
  - Cualquier deportista activo (Member.active == True) sin pago 'PAID' y sin pausa 'WAIVED' para un mes
    estrictamente anterior al mes calendario actual (respetando su `start_month` desde 2026) aparece en el
    recordatorio rojo de meses anteriores (tanto en el Dashboard como al inicio de Pagos y Mensualidades).
  - Un mes marcado como 'WAIVED' (Suspendido / No cobrar, monto $0) NO se cobra, NO aparece como deuda ni
    en el CRM ni en la App de Atletas, y NO afecta ingresos ni reportes financieros (que solo suman 'PAID').
"""

from __future__ import annotations

from datetime import date, datetime
import html as _html
import urllib.parse as _urlparse
from typing import Callable, Dict, List, Optional, Tuple

import streamlit as st

from annual_finance_report import MONTHS_ORDER, colombia_today
from database import Member, Transaction

CLUB_BILLING_START_YEAR = 2026


def _norm_month(val: Optional[str]) -> str:
    return str(val or "").strip().upper()


def _member_start_idx_for_year(member: Member, year: int, first_tx_year: Optional[int] = None) -> int:
    """Índice de mes (0..11) a partir del cual aplican obligaciones del socio en `year`."""
    raw_start = _norm_month(getattr(member, "start_month", None) or "ENERO")
    start_idx = MONTHS_ORDER.index(raw_start) if raw_start in MONTHS_ORDER else 0
    if year <= CLUB_BILLING_START_YEAR:
        return start_idx
    # Para años posteriores a 2026: si el socio ya venía de un año anterior, debe desde ENERO;
    # si es un socio nuevo sin historial en años anteriores, respetamos su `start_month`.
    if first_tx_year is not None and first_tx_year < year:
        return 0
    return start_idx


def _load_active_and_settled_index(
    session,
    selected_group: str = "Todos",
) -> Tuple[List[Member], set, set, Dict[int, int], Dict[int, float]]:
    """
    Carga socios activos y un índice compacto de transacciones PAID y WAIVED en 2 consultas ligeras.

    Retorna:
      - active_members: lista ordenada alfabéticamente de Member activos
      - paid_set: set de tuplas (member_id, year_int, MONTH_UPPER) con status == 'PAID'
      - waived_set: set de tuplas (member_id, year_int, MONTH_UPPER) con status == 'WAIVED'
      - first_tx_year: {member_id: min_year con PAID o WAIVED}
      - last_paid_amount: {member_id: last_positive_amount con PAID}
    """
    q = session.query(Member).filter(Member.active == True)
    if selected_group and selected_group != "Todos":
        q = q.filter(Member.group == selected_group)
    active_members = q.order_by(Member.name).all()
    if not active_members:
        return [], set(), set(), {}, {}

    active_ids = [m.id for m in active_members]
    tx_rows = (
        session.query(
            Transaction.id,
            Transaction.member_id,
            Transaction.year,
            Transaction.month,
            Transaction.amount,
            Transaction.status,
        )
        .filter(
            Transaction.member_id.in_(active_ids),
            Transaction.status.in_(("PAID", "WAIVED")),
        )
        .order_by(Transaction.id.asc())
        .all()
    )

    paid_set = set()
    waived_set = set()
    first_tx_year: Dict[int, int] = {}
    last_paid_amount: Dict[int, float] = {}

    for _tx_id, mid, yr, m_raw, amt, st_raw in tx_rows:
        if mid is None or yr is None:
            continue
        try:
            yr_int = int(yr)
        except Exception:
            continue
        m_up = _norm_month(m_raw)
        st_up = str(st_raw or "").strip().upper()
        if m_up in MONTHS_ORDER:
            if st_up == "PAID":
                paid_set.add((mid, yr_int, m_up))
            elif st_up == "WAIVED":
                waived_set.add((mid, yr_int, m_up))
        if mid not in first_tx_year or yr_int < first_tx_year[mid]:
            first_tx_year[mid] = yr_int
        if st_up == "PAID" and amt is not None and float(amt) > 0:
            last_paid_amount[mid] = float(amt)

    return active_members, paid_set, waived_set, first_tx_year, last_paid_amount


def get_past_due_members(
    session,
    today: Optional[date] = None,
    selected_group: str = "Todos",
) -> List[Dict]:
    """
    Devuelve los deportistas activos con mensualidades pendientes de MESES ANTERIORES
    (estrictamente antes del mes calendario actual; NUNCA incluye el mes actual ni meses WAIVED/suspendidos).
    """
    ref_today = today or colombia_today()
    cur_year = int(ref_today.year)
    cur_month_idx = int(ref_today.month) - 1  # 0=ENERO .. 11=DICIEMBRE

    if cur_year < CLUB_BILLING_START_YEAR:
        return []

    active_members, paid_set, waived_set, first_tx_year, last_paid_amount = _load_active_and_settled_index(
        session, selected_group=selected_group
    )
    if not active_members:
        return []

    settled_set = paid_set | waived_set
    results: List[Dict] = []

    for m in active_members:
        raw_start = _norm_month(getattr(m, "start_month", None) or "ENERO")
        m_start_idx = MONTHS_ORDER.index(raw_start) if raw_start in MONTHS_ORDER else 0

        if cur_year <= CLUB_BILLING_START_YEAR:
            scan_start_year = CLUB_BILLING_START_YEAR
        else:
            ft_yr = first_tx_year.get(m.id)
            if ft_yr is not None and ft_yr < cur_year:
                scan_start_year = max(CLUB_BILLING_START_YEAR, ft_yr)
            else:
                scan_start_year = cur_year

        overdue_months: List[Dict] = []
        for yr in range(scan_start_year, cur_year + 1):
            if yr == CLUB_BILLING_START_YEAR:
                start_i = m_start_idx
            elif yr == scan_start_year and scan_start_year == cur_year and m.id not in first_tx_year:
                start_i = m_start_idx
            else:
                start_i = 0

            # En el año actual, solo hasta el mes ANTERIOR al mes actual (exclusivo).
            end_i = cur_month_idx if yr == cur_year else 12
            if end_i <= start_i:
                continue

            for idx in range(start_i, end_i):
                m_name = MONTHS_ORDER[idx]
                if (m.id, yr, m_name) not in settled_set:
                    overdue_months.append({
                        "year": yr,
                        "month": m_name,
                        "month_idx": idx,
                        "label": m_name if yr == cur_year else f"{m_name} {yr}",
                    })

        if overdue_months:
            results.append({
                "member": m,
                "member_id": m.id,
                "name": m.name,
                "group": m.group or "Sin Grupo",
                "phone": getattr(m, "phone", None) or "",
                "overdue_months": overdue_months,
                "overdue_count": len(overdue_months),
                "oldest_year": overdue_months[0]["year"],
                "oldest_month": overdue_months[0]["month"],
                "last_amount": last_paid_amount.get(m.id),
            })

    # Primero quienes deben más meses anteriores; a igual cantidad, orden alfabético
    results.sort(key=lambda item: (-item["overdue_count"], str(item["name"])))
    return results


def get_monthly_pending_summary(
    session,
    year: int,
    selected_group: str = "Todos",
    today: Optional[date] = None,
) -> Dict:
    """
    Calcula el estado de pendientes de pago para los 12 meses de `year`.
    Los meses marcados como WAIVED (Suspendido / No cobrar) no se cuentan como pendientes ni obligados.
    """
    ref_today = today or colombia_today()
    yr_int = int(year)
    active_members, paid_set, waived_set, first_tx_year, last_paid_amount = _load_active_and_settled_index(
        session, selected_group=selected_group
    )

    months_out: List[Dict] = []
    by_month: Dict[str, Dict] = {}

    for idx, m_name in enumerate(MONTHS_ORDER):
        is_past = (yr_int < ref_today.year) or (yr_int == ref_today.year and idx < (ref_today.month - 1))
        is_current = (yr_int == ref_today.year and idx == (ref_today.month - 1))
        is_future = not is_past and not is_current

        obligated_count = 0
        paid_count = 0
        waived_count = 0
        pending_list: List[Dict] = []

        for m in active_members:
            if yr_int > CLUB_BILLING_START_YEAR:
                ft_yr = first_tx_year.get(m.id)
                m_start_idx = _member_start_idx_for_year(m, yr_int, ft_yr)
            else:
                raw_start = _norm_month(getattr(m, "start_month", None) or "ENERO")
                m_start_idx = MONTHS_ORDER.index(raw_start) if raw_start in MONTHS_ORDER else 0

            if m_start_idx > idx:
                continue

            if (m.id, yr_int, m_name) in waived_set:
                waived_count += 1
                continue

            obligated_count += 1
            if (m.id, yr_int, m_name) in paid_set:
                paid_count += 1
            else:
                pending_list.append({
                    "member": m,
                    "member_id": m.id,
                    "name": m.name,
                    "group": m.group or "Sin Grupo",
                    "phone": getattr(m, "phone", None) or "",
                    "last_amount": last_paid_amount.get(m.id),
                })

        compliance_pct = (100.0 * paid_count / obligated_count) if obligated_count > 0 else 100.0
        entry = {
            "year": yr_int,
            "month": m_name,
            "month_idx": idx,
            "pending_members": pending_list,
            "pending_count": len(pending_list),
            "paid_count": paid_count,
            "waived_count": waived_count,
            "obligated_count": obligated_count,
            "compliance_pct": compliance_pct,
            "is_past": is_past,
            "is_current": is_current,
            "is_future": is_future,
        }
        months_out.append(entry)
        by_month[m_name] = entry

    return {
        "year": yr_int,
        "months": months_out,
        "by_month": by_month,
    }


def waive_member_months(
    session,
    member_id: int,
    year_months: List[Tuple[int, str]],
    reason: str = "Suspendido",
) -> List[str]:
    """
    Marca uno o varios meses como WAIVED (Suspendido / No cobrar, monto $0) para un deportista.
    - No crea duplicados si ya existe PAID o WAIVED para ese (year, month).
    - Si existe un registro PENDING para ese mes, lo convierte en WAIVED ($0).
    - Retorna las etiquetas marcadas (ej. ['FEBRERO 2026', 'MARZO 2026']).
    """
    if not year_months:
        return []

    existing_txs = (
        session.query(Transaction)
        .filter(Transaction.member_id == int(member_id))
        .all()
    )
    existing_by_ym: Dict[Tuple[int, str], List[Transaction]] = {}
    for tx in existing_txs:
        if tx.year is None:
            continue
        k = (int(tx.year), _norm_month(tx.month))
        existing_by_ym.setdefault(k, []).append(tx)

    clean_reason = str(reason or "Suspendido").strip() or "Suspendido"
    waived_labels: List[str] = []
    seen_keys = set()

    for yr, m_raw in year_months:
        yr_i = int(yr)
        m_up = _norm_month(m_raw)
        if m_up not in MONTHS_ORDER:
            continue
        k = (yr_i, m_up)
        if k in seen_keys:
            continue
        seen_keys.add(k)

        rows = existing_by_ym.get(k, [])
        if any(str(r.status or "").strip().upper() in ("PAID", "WAIVED") for r in rows):
            continue

        # Si hay una fila PENDING para ese mes, actualizarla a WAIVED
        pending_row = next(
            (r for r in rows if str(r.status or "").strip().upper() == "PENDING"),
            None,
        )
        if pending_row is not None:
            pending_row.status = "WAIVED"
            pending_row.amount = 0.0
            pending_row.received_by = clean_reason
            pending_row.payment_date = datetime.now().date()
        else:
            session.add(
                Transaction(
                    member_id=int(member_id),
                    month=m_up,
                    year=yr_i,
                    amount=0.0,
                    status="WAIVED",
                    period=f"{yr_i}-{m_up[:3]}",
                    received_by=clean_reason,
                )
            )
        waived_labels.append(f"{m_up} {yr_i}")

    if waived_labels:
        session.commit()
    return waived_labels


def waive_past_unpaid_months_for_member(
    session,
    member: Member,
    today: Optional[date] = None,
    reason: str = "Suspendido (reactivado)",
) -> List[str]:
    """
    Al reactivar un deportista que había suspendido el servicio, exonera (WAIVED) automáticamente
    todos sus meses anteriores no pagados previos al mes calendario actual, para que solo se le
    cobre desde el mes en que volvió a activarse en adelante.
    """
    ref_today = today or colombia_today()
    cur_year = int(ref_today.year)
    cur_month_idx = int(ref_today.month) - 1
    if cur_year < CLUB_BILLING_START_YEAR:
        return []

    raw_start = _norm_month(getattr(member, "start_month", None) or "ENERO")
    m_start_idx = MONTHS_ORDER.index(raw_start) if raw_start in MONTHS_ORDER else 0

    existing_txs = (
        session.query(Transaction.year, Transaction.month, Transaction.status)
        .filter(
            Transaction.member_id == member.id,
            Transaction.status.in_(("PAID", "WAIVED")),
        )
        .all()
    )
    settled = set()
    first_tx_year: Optional[int] = None
    for yr, m_raw, _st in existing_txs:
        if yr is None:
            continue
        yr_i = int(yr)
        settled.add((yr_i, _norm_month(m_raw)))
        if first_tx_year is None or yr_i < first_tx_year:
            first_tx_year = yr_i

    if cur_year <= CLUB_BILLING_START_YEAR:
        scan_start_year = CLUB_BILLING_START_YEAR
    elif first_tx_year is not None and first_tx_year < cur_year:
        scan_start_year = max(CLUB_BILLING_START_YEAR, first_tx_year)
    else:
        scan_start_year = cur_year

    to_waive: List[Tuple[int, str]] = []
    for yr in range(scan_start_year, cur_year + 1):
        if yr == CLUB_BILLING_START_YEAR:
            start_i = m_start_idx
        elif yr == scan_start_year and scan_start_year == cur_year and first_tx_year is None:
            start_i = m_start_idx
        else:
            start_i = 0

        end_i = cur_month_idx if yr == cur_year else 12
        if end_i <= start_i:
            continue
        for idx in range(start_i, end_i):
            m_name = MONTHS_ORDER[idx]
            if (yr, m_name) not in settled:
                to_waive.append((yr, m_name))

    if not to_waive:
        return []
    return waive_member_months(session, member.id, to_waive, reason=reason)


def list_waived_months(session, year: Optional[int] = None) -> List[Dict]:
    """Lista las pausas/suspensiones (status == 'WAIVED') registradas para poder auditarlas o revertirlas."""
    q = (
        session.query(Transaction, Member)
        .join(Member, Transaction.member_id == Member.id)
        .filter(Transaction.status == "WAIVED")
    )
    if year is not None:
        q = q.filter(Transaction.year == int(year))
    rows = q.order_by(Transaction.year.desc(), Member.name.asc(), Transaction.id.desc()).all()
    out: List[Dict] = []
    for tx, mem in rows:
        m_up = _norm_month(tx.month)
        m_idx = MONTHS_ORDER.index(m_up) if m_up in MONTHS_ORDER else 0
        out.append({
            "tx_id": int(tx.id),
            "member_id": int(mem.id),
            "name": mem.name,
            "group": mem.group or "Sin Grupo",
            "year": int(tx.year) if tx.year is not None else 0,
            "month": m_up,
            "month_idx": m_idx,
            "reason": (tx.received_by or "").strip() or "Suspendido",
            "created_at": tx.created_at,
        })
    out.sort(key=lambda r: (-r["year"], r["name"], r["month_idx"]))
    return out


def unwaive_transaction(session, tx_id: int) -> bool:
    """Elimina una pausa (WAIVED) para volver a habilitar el cobro de ese mes."""
    tx = (
        session.query(Transaction)
        .filter(Transaction.id == int(tx_id), Transaction.status == "WAIVED")
        .first()
    )
    if not tx:
        return False
    session.delete(tx)
    session.commit()
    return True


def format_months_spanish(labels: List[str]) -> str:
    """Une nombres de meses en español natural: 'MARZO', 'FEBRERO y MARZO', 'ENERO, FEBRERO y MARZO'."""
    clean = [str(x).strip() for x in labels if str(x).strip()]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    return ", ".join(clean[:-1]) + f" y {clean[-1]}"


def build_whatsapp_cobro_url(
    member_name: str,
    phone: Optional[str],
    month_text: str,
    is_overdue: bool = False,
) -> str:
    """Genera enlace a WhatsApp Web con mensaje cordial de cobro (mes actual o meses anteriores)."""
    pretty_name = str(member_name or "").strip().title()
    if is_overdue:
        msg = (
            f"¡Hola *{pretty_name}*! espero todo vaya super bien!\n\n"
            f"Te escribo un mensajito rápido porque tenemos pendiente el pago de la mensualidad "
            f"correspondiente a *{month_text}*. Agradezco mucho si puedes ponerte al día pronto "
            f"para mantener todo en orden administrativo ✅.\n\n"
            f"¡Un abrazo y a seguir sumando kilómetros 🐺!"
        )
    else:
        msg = (
            f"¡Hola *{pretty_name}*! espero todo vaya super bien!\n\n"
            f"Te escribo un mensajito rápido para recordarte el pago de la mensualidad "
            f"correspondiente al mes de *{month_text}*. Agradezco mucho si puedes gestionarlo pronto "
            f"para mantener todo en orden administrativo ✅.\n\n"
            f"¡Un abrazo y a seguir sumando kilómetros 🐺!"
        )

    encoded_msg = _urlparse.quote(msg)
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if digits:
        return f"https://web.whatsapp.com/send?phone={digits}&text={encoded_msg}"
    return f"https://web.whatsapp.com/send?text={encoded_msg}"


def render_past_due_red_banner(
    past_due_items: List[Dict],
    today: Optional[date] = None,
    on_quick_pay: Optional[Callable[[str, int, int, str], None]] = None,
    on_waive_overdue: Optional[Callable[[str, int, List[Tuple[int, str]]], None]] = None,
    key_prefix: str = "overdue",
    show_empty_ok: bool = False,
) -> None:
    """
    Renderiza el recordatorio destacado en ROJO para deportistas que deben meses anteriores
    (NUNCA incluye el mes calendario actual ni meses marcados como Suspendido/WAIVED).
    """
    ref_today = today or colombia_today()
    cur_month_lbl = MONTHS_ORDER[ref_today.month - 1]

    if not past_due_items:
        if show_empty_ok:
            st.markdown(
                f"<div style='background:rgba(0,255,136,0.10); border:1px solid rgba(0,255,136,0.40); "
                f"border-radius:10px; padding:10px 14px; margin-bottom:12px;'>"
                f"<span style='color:#00FF88 !important; font-weight:800; font-size:0.90rem;'>"
                f"✅ Al día con meses anteriores</span> "
                f"<span style='color:#CBD5E1 !important; font-size:0.84rem;'>"
                f"— Ningún deportista activo tiene mensualidades vencidas previas a <b>{cur_month_lbl} {ref_today.year}</b>."
                f"</span></div>",
                unsafe_allow_html=True,
            )
        return

    total_athletes = len(past_due_items)
    total_months_owed = sum(int(it["overdue_count"]) for it in past_due_items)
    ath_word = "deportista debe" if total_athletes == 1 else "deportistas deben"
    m_word = "mensualidad atrasada" if total_months_owed == 1 else "mensualidades atrasadas"

    st.markdown(
        f"<div style='background:linear-gradient(135deg, rgba(220,38,38,0.22), rgba(153,27,27,0.16)); "
        f"border:2px solid #FF4B4B; border-left:6px solid #FF2E2E; border-radius:12px; "
        f"padding:14px 16px; margin:8px 0 12px 0; box-shadow:0 4px 18px rgba(255,75,75,0.16);'>"
        f"<div style='display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;'>"
        f"<div style='color:#FF4B4B !important; font-weight:900; font-size:1.05rem; letter-spacing:0.2px;'>"
        f"🚨 RECORDATORIO EN ROJO · DEUDAS DE MESES ANTERIORES</div>"
        f"<span style='background:#DC2626; color:#FFFFFF !important; font-weight:800; font-size:0.78rem; "
        f"padding:3px 10px; border-radius:999px;'>"
        f"{total_athletes} {ath_word} · {total_months_owed} {m_word}</span>"
        f"</div>"
        f"<div style='color:#FECACA !important; font-size:0.82rem; margin-top:5px;'>"
        f"Solo muestra mensualidades vencidas de <b>meses pasados</b> (no incluye el mes actual: "
        f"<b>{cur_month_lbl} {ref_today.year}</b>). Si un deportista suspendió el servicio en esos meses y volvió después, "
        f"usa <b>⏸️ Suspendió</b> para no cobrarle esos meses."
        f"</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # Lista accionable en rojo para cada deportista con deuda de meses anteriores
    for idx_it, item in enumerate(past_due_items):
        m_name = str(item["name"])
        m_grp = str(item["group"])
        m_id = int(item["member_id"])
        ov_list = item["overdue_months"]
        ov_labels = [x["label"] for x in ov_list]
        ov_pairs = [(int(x["year"]), str(x["month"])) for x in ov_list]
        months_text = format_months_spanish(ov_labels)
        last_amt = item.get("last_amount")
        est_txt = f" · Tarifa ref: ${last_amt:,.0f}" if last_amt else ""

        pills_html = " ".join(
            f"<span style='background:rgba(255,75,75,0.22); border:1px solid #FF4B4B; "
            f"border-radius:999px; padding:2px 9px; color:#FCA5A5 !important; font-weight:800; "
            f"font-size:0.74rem; display:inline-block; margin:2px 3px 2px 0;'>"
            f"🔴 {_html.escape(lbl)}</span>"
            for lbl in ov_labels
        )

        wa_url = build_whatsapp_cobro_url(
            member_name=m_name,
            phone=item.get("phone"),
            month_text=months_text,
            is_overdue=True,
        )

        if on_waive_overdue is not None:
            c1, c2, c3, c4, c5 = st.columns([2.0, 2.2, 1.0, 1.15, 1.15], vertical_alignment="center")
        else:
            c1, c2, c3, c4 = st.columns([2.1, 2.5, 1.15, 1.25], vertical_alignment="center")
            c5 = None

        with c1:
            st.markdown(
                f"<div style='border-left:3px solid #FF4B4B; padding-left:9px; line-height:1.28;'>"
                f"<span style='color:#FFE4E6 !important; font-weight:800; font-size:0.90rem;'>"
                f"{_html.escape(m_name)}</span><br>"
                f"<span style='color:#FCA5A5 !important; font-size:0.74rem;'>"
                f"Grupo: {_html.escape(m_grp)}{_html.escape(est_txt)}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(pills_html, unsafe_allow_html=True)
        with c3:
            st.link_button("📲 Cobrar", wa_url, use_container_width=True)
        with c4:
            if on_quick_pay is not None:
                oldest_m = str(item["oldest_month"])
                oldest_y = int(item["oldest_year"])
                st.button(
                    f"💳 Pagar {oldest_m[:3]}",
                    key=f"{key_prefix}_qpay_{m_id}_{oldest_y}_{oldest_m}_{idx_it}",
                    on_click=on_quick_pay,
                    args=(m_name, m_id, oldest_y, oldest_m),
                    use_container_width=True,
                    help=f"Cargar pago de {m_name} para {oldest_m} {oldest_y}",
                )
        if c5 is not None and on_waive_overdue is not None:
            with c5:
                st.button(
                    "⏸️ Suspendió",
                    key=f"{key_prefix}_waive_{m_id}_{idx_it}",
                    on_click=on_waive_overdue,
                    args=(m_name, m_id, ov_pairs),
                    use_container_width=True,
                    help=f"Marcar {months_text} como Suspendido / No cobrar (monto $0, no afecta ingresos)",
                )
        if idx_it < len(past_due_items) - 1:
            st.markdown(
                "<hr style='margin:4px 0 6px 0; border-color:rgba(255,75,75,0.22);'>",
                unsafe_allow_html=True,
            )
