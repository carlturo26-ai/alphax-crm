"""
annual_finance_report.py — Motor de reportes financieros multi-año y cierre anual para AlphaX CRM.

Características:
  - Soporte completo multi-año (2025, 2026, 2027, 2028...) sin años quemados.
  - Respeta las reglas históricas de reparto por entrenador (Jan–Jun 2026: 50/50 Aprendizaje y gastos;
    desde Jul 2026 y años 2027+: 100% Carlos / 0% Alejandro en Aprendizaje y gastos; 20/80 en Alejandro).
  - Genera:
      1. Resumen consolidado multi-año (Ingresos, Gastos, Utilidad Neta, Margen %, Pagos, Socios).
      2. Cierre detallado del año seleccionado:
         - Mes a mes (Enero–Diciembre + Total Anual + Acumulado)
         - Ingresos por Grupo y por Cuenta Destino
         - Gastos por Categoría
         - Recaudo total por Deportista (meses pagados + total del año)
      3. Exportación profesional a Excel (.xlsx multi-hoja con formato de moneda) y CSV.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import io
from typing import Dict, List, Optional

import pandas as pd

try:
    from zoneinfo import ZoneInfo as _ZoneInfo
except Exception:
    _ZoneInfo = None


MONTHS_ORDER = [
    "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
    "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE",
]


def colombia_now() -> datetime:
    """Retorna fecha y hora actual en Colombia (America/Bogota, UTC-5)."""
    try:
        if _ZoneInfo is not None:
            return datetime.now(_ZoneInfo("America/Bogota"))
    except Exception:
        pass
    return datetime.now(timezone.utc) - timedelta(hours=5)


def colombia_today() -> date:
    return colombia_now().date()


def _month_index(month_name: Optional[str]) -> int:
    if not month_name:
        return 1
    m_up = str(month_name).strip().upper()
    return (MONTHS_ORDER.index(m_up) + 1) if m_up in MONTHS_ORDER else 1


def _tx_year(tx) -> int:
    yr = getattr(tx, "year", None)
    if yr is not None:
        try:
            return int(yr)
        except Exception:
            pass
    p_dt = getattr(tx, "payment_date", None) or getattr(tx, "created_at", None)
    if p_dt and hasattr(p_dt, "year"):
        return int(p_dt.year)
    return colombia_today().year


def _exp_year_month(exp) -> tuple:
    dt = getattr(exp, "date", None) or getattr(exp, "created_at", None)
    if dt and hasattr(dt, "year") and hasattr(dt, "month"):
        return int(dt.year), int(dt.month)
    now_d = colombia_today()
    return int(now_d.year), int(now_d.month)


def _is_post_jul_2026(year: int, month_idx: int) -> bool:
    """Regla contable del club: desde Julio 2026 (y todo 2027+), Aprendizaje y gastos van 100% a Carlos."""
    return (year > 2026) or (year == 2026 and month_idx >= 7)


def calc_allocated_income(tx, selected_group: str) -> float:
    """Calcula el ingreso asignado a `selected_group` para una transacción pagada."""
    amt = float(getattr(tx, "amount", 0.0) or 0.0)
    if amt == 0.0:
        return 0.0
    grp = getattr(tx.member, "group", None) if getattr(tx, "member", None) else None
    if selected_group == "Todos":
        return amt

    yr = _tx_year(tx)
    m_idx = _month_index(getattr(tx, "month", None))
    post_split = _is_post_jul_2026(yr, m_idx)

    if selected_group == "Carlos":
        if grp == "Carlos":
            return amt
        if grp == "Alejandro":
            return amt * 0.20
        if grp == "Aprendizaje":
            return amt if post_split else (amt / 2.0)
        return 0.0
    if selected_group == "Alejandro":
        if grp == "Alejandro":
            return amt * 0.80
        if grp == "Aprendizaje":
            return 0.0 if post_split else (amt / 2.0)
        return 0.0
    if selected_group == "Aprendizaje":
        return amt if grp == "Aprendizaje" else 0.0
    return amt if grp == selected_group else 0.0


def calc_allocated_expense(exp, selected_group: str) -> float:
    """Calcula el gasto asignado a `selected_group` para un egreso."""
    amt = float(getattr(exp, "amount", 0.0) or 0.0)
    if amt == 0.0:
        return 0.0
    yr, m_idx = _exp_year_month(exp)
    post_split = _is_post_jul_2026(yr, m_idx)

    if selected_group in ("Todos", "Aprendizaje"):
        return amt
    if selected_group == "Carlos":
        return amt if post_split else (amt / 2.0)
    if selected_group == "Alejandro":
        return 0.0 if post_split else (amt / 2.0)
    return 0.0


def get_available_years(all_txs: list, all_expenses: list) -> List[int]:
    """Devuelve los años ordenados descendentemente presentes en DB + año actual y siguiente."""
    now_yr = colombia_today().year
    yrs = {now_yr, now_yr + 1}
    for t in all_txs:
        yrs.add(_tx_year(t))
    for e in all_expenses:
        ey, _ = _exp_year_month(e)
        yrs.add(ey)
    return sorted(yrs, reverse=True)


def build_yearly_comparison(all_txs: list, all_expenses: list, selected_group: str = "Todos") -> List[Dict]:
    """Construye tabla comparativa de cierre año a año (totales de ingresos, gastos, neto, margen, socios)."""
    yrs = sorted(
        {_tx_year(t) for t in all_txs} | {_exp_year_month(e)[0] for e in all_expenses} | {colombia_today().year}
    )
    rows = []
    for yr in yrs:
        yr_txs = [t for t in all_txs if _tx_year(t) == yr]
        yr_exps = [e for e in all_expenses if _exp_year_month(e)[0] == yr]

        inc = sum(calc_allocated_income(t, selected_group) for t in yr_txs)
        exp = sum(calc_allocated_expense(e, selected_group) for e in yr_exps)
        net = inc - exp
        margin = (100.0 * net / inc) if inc > 0 else 0.0

        # Contar meses con ingresos > 0 para promedio mensual realista
        months_with_inc = {
            str(t.month).upper()
            for t in yr_txs
            if calc_allocated_income(t, selected_group) > 0 and getattr(t, "month", None)
        }
        paying_members = {
            t.member_id
            for t in yr_txs
            if calc_allocated_income(t, selected_group) > 0
        }
        paid_tx_count = sum(1 for t in yr_txs if calc_allocated_income(t, selected_group) > 0)
        avg_monthly = inc / max(1, len(months_with_inc)) if inc > 0 else 0.0

        rows.append({
            "Año": int(yr),
            "Ingresos": round(inc, 0),
            "Gastos": round(exp, 0),
            "Utilidad Neta": round(net, 0),
            "Margen (%)": round(margin, 1),
            "Prom. Mensual": round(avg_monthly, 0),
            "Meses Activos": len(months_with_inc),
            "Pagos ($>0)": paid_tx_count,
            "Socios Únicos": len(paying_members),
        })
    return rows


def build_annual_closing_report(
    all_txs: list,
    all_expenses: list,
    target_year: Optional[int],
    selected_group: str = "Todos",
) -> Dict:
    """
    Construye el reporte completo de cierre anual para `target_year`
    (si `target_year is None`, consolida el histórico de todos los años).
    """
    if target_year is not None:
        txs = [t for t in all_txs if _tx_year(t) == int(target_year)]
        exps = [e for e in all_expenses if _exp_year_month(e)[0] == int(target_year)]
        period_label = str(target_year)
    else:
        txs = list(all_txs)
        exps = list(all_expenses)
        period_label = "Histórico Completo"

    # 1. Desglose mes a mes
    monthly = {
        m: {"Ingresos": 0.0, "Gastos": 0.0, "Pagos": 0, "Socios": set()}
        for m in MONTHS_ORDER
    }
    by_group: Dict[str, Dict[str, float]] = {}
    by_account: Dict[str, float] = {}
    by_member: Dict[str, Dict] = {}
    raw_tx_rows = []

    for t in txs:
        alloc = calc_allocated_income(t, selected_group)
        m_str = str(getattr(t, "month", "") or "").strip().upper()
        grp = (getattr(t.member, "group", None) if getattr(t, "member", None) else None) or "Sin Grupo"
        m_name = (getattr(t.member, "name", None) if getattr(t, "member", None) else None) or f"Socio #{t.member_id}"
        acct = (getattr(t, "received_by", None) or "").strip() or "Sin especificar"
        yr = _tx_year(t)

        if m_str in monthly:
            monthly[m_str]["Ingresos"] += alloc
            if alloc > 0:
                monthly[m_str]["Pagos"] += 1
                monthly[m_str]["Socios"].add(t.member_id)

        if alloc > 0:
            if grp not in by_group:
                by_group[grp] = {"Ingresos": 0.0, "Pagos": 0, "Socios": set()}
            by_group[grp]["Ingresos"] += alloc
            by_group[grp]["Pagos"] += 1
            by_group[grp]["Socios"].add(t.member_id)

            by_account[acct] = by_account.get(acct, 0.0) + alloc

        if selected_group == "Todos" or alloc > 0 or grp == selected_group:
            if m_name not in by_member:
                by_member[m_name] = {
                    "Socio": m_name,
                    "Grupo": grp,
                    "Meses Cubiertos": set(),
                    "Total Pagado": 0.0,
                }
            if m_str in MONTHS_ORDER:
                by_member[m_name]["Meses Cubiertos"].add((yr, m_str))
            by_member[m_name]["Total Pagado"] += alloc

        if alloc > 0 or selected_group == "Todos":
            raw_tx_rows.append({
                "ID": t.id,
                "Año": yr,
                "Mes": m_str,
                "Socio": m_name,
                "Grupo": grp,
                "Monto Bruto": float(t.amount or 0.0),
                "Ingreso Asignado": round(alloc, 0),
                "Cuenta Destino": acct,
                "Fecha Registro": str(getattr(t, "created_at", "") or ""),
            })

    by_exp_cat: Dict[str, Dict] = {}
    raw_exp_rows = []
    for e in exps:
        alloc_e = calc_allocated_expense(e, selected_group)
        if alloc_e <= 0:
            continue
        ey, em = _exp_year_month(e)
        m_str = MONTHS_ORDER[em - 1] if 1 <= em <= 12 else "ENERO"
        cat = (getattr(e, "category", None) or "").strip() or "General"
        payer = (getattr(e, "paid_by", None) or "").strip() or "AlphaX"

        monthly[m_str]["Gastos"] += alloc_e
        if cat not in by_exp_cat:
            by_exp_cat[cat] = {"Gastos": 0.0, "Movimientos": 0}
        by_exp_cat[cat]["Gastos"] += alloc_e
        by_exp_cat[cat]["Movimientos"] += 1

        raw_exp_rows.append({
            "ID": e.id,
            "Fecha": str(getattr(e, "date", "") or ""),
            "Año": ey,
            "Mes": m_str,
            "Categoría": cat,
            "Descripción": str(getattr(e, "description", "") or ""),
            "Monto": round(alloc_e, 0),
            "Pagado Por": payer,
        })

    monthly_rows = []
    running_net = 0.0
    total_inc = 0.0
    total_exp = 0.0
    total_pagos = 0
    for m in MONTHS_ORDER:
        mi = monthly[m]["Ingresos"]
        me = monthly[m]["Gastos"]
        mn = mi - me
        running_net += mn
        total_inc += mi
        total_exp += me
        total_pagos += monthly[m]["Pagos"]
        monthly_rows.append({
            "Mes": m,
            "Ingresos": round(mi, 0),
            "Gastos": round(me, 0),
            "Utilidad Neta": round(mn, 0),
            "Acumulado Neto": round(running_net, 0),
            "Pagos ($>0)": monthly[m]["Pagos"],
            "Socios Pagaron": len(monthly[m]["Socios"]),
        })

    total_net = total_inc - total_exp
    margin_pct = round((100.0 * total_net / total_inc), 1) if total_inc > 0 else 0.0
    active_months = sum(1 for r in monthly_rows if r["Ingresos"] > 0)
    avg_monthly_inc = round(total_inc / max(1, active_months), 0) if total_inc > 0 else 0.0
    best_month_row = max(monthly_rows, key=lambda r: r["Ingresos"], default=None)

    group_rows = sorted(
        [
            {
                "Grupo": g,
                "Ingresos": round(v["Ingresos"], 0),
                "% del Total": round(100.0 * v["Ingresos"] / total_inc, 1) if total_inc > 0 else 0.0,
                "Pagos ($>0)": v["Pagos"],
                "Socios Únicos": len(v["Socios"]),
            }
            for g, v in by_group.items()
        ],
        key=lambda r: r["Ingresos"],
        reverse=True,
    )

    account_rows = sorted(
        [
            {
                "Cuenta Destino": a,
                "Total Recibido": round(v, 0),
                "% del Total": round(100.0 * v / total_inc, 1) if total_inc > 0 else 0.0,
            }
            for a, v in by_account.items()
        ],
        key=lambda r: r["Total Recibido"],
        reverse=True,
    )

    exp_cat_rows = sorted(
        [
            {
                "Categoría": c,
                "Total Gastos": round(v["Gastos"], 0),
                "% del Total": round(100.0 * v["Gastos"] / total_exp, 1) if total_exp > 0 else 0.0,
                "Movimientos": v["Movimientos"],
            }
            for c, v in by_exp_cat.items()
        ],
        key=lambda r: r["Total Gastos"],
        reverse=True,
    )

    member_rows = sorted(
        [
            {
                "Socio": v["Socio"],
                "Grupo": v["Grupo"],
                "Meses Cubiertos": len(v["Meses Cubiertos"]),
                "Total Aportado": round(v["Total Pagado"], 0),
            }
            for v in by_member.values()
            if v["Total Pagado"] > 0 or len(v["Meses Cubiertos"]) > 0
        ],
        key=lambda r: (-r["Total Aportado"], r["Socio"]),
    )

    return {
        "period_label": period_label,
        "selected_group": selected_group,
        "summary": {
            "total_income": round(total_inc, 0),
            "total_expenses": round(total_exp, 0),
            "net_profit": round(total_net, 0),
            "margin_pct": margin_pct,
            "total_payments": total_pagos,
            "unique_paying_members": sum(1 for r in member_rows if r["Total Aportado"] > 0),
            "active_months": active_months,
            "avg_monthly_income": avg_monthly_inc,
            "best_month": best_month_row["Mes"] if (best_month_row and best_month_row["Ingresos"] > 0) else "—",
            "best_month_amount": best_month_row["Ingresos"] if best_month_row else 0.0,
        },
        "monthly_rows": monthly_rows,
        "group_rows": group_rows,
        "account_rows": account_rows,
        "exp_cat_rows": exp_cat_rows,
        "member_rows": member_rows,
        "raw_tx_rows": raw_tx_rows,
        "raw_exp_rows": raw_exp_rows,
    }


def export_annual_report_excel(
    report: Dict,
    yearly_comp_rows: List[Dict],
) -> bytes:
    """Genera un libro Excel (.xlsx) multi-hoja profesional con el cierre anual del club."""
    buf = io.BytesIO()
    period_lbl = report.get("period_label", "Anual")
    grp_lbl = report.get("selected_group", "Todos")
    s = report["summary"]

    df_summary = pd.DataFrame([
        {"Indicador": "Periodo / Año Fiscal", "Valor": period_lbl},
        {"Indicador": "Filtro de Grupo / Entrenador", "Valor": grp_lbl},
        {"Indicador": "Total Ingresos ($)", "Valor": s["total_income"]},
        {"Indicador": "Total Gastos ($)", "Valor": s["total_expenses"]},
        {"Indicador": "Utilidad Neta ($)", "Valor": s["net_profit"]},
        {"Indicador": "Margen Neto (%)", "Valor": s["margin_pct"]},
        {"Indicador": "Promedio Mensual de Ingresos ($)", "Valor": s["avg_monthly_income"]},
        {"Indicador": "Mejor Mes de Recaudo", "Valor": f"{s['best_month']} (${s['best_month_amount']:,.0f})"},
        {"Indicador": "Total Pagos Registrados ($ > 0)", "Valor": s["total_payments"]},
        {"Indicador": "Socios Únicos con Aporte", "Valor": s["unique_paying_members"]},
        {"Indicador": "Fecha de Generación", "Valor": colombia_now().strftime("%Y-%m-%d %H:%M")},
    ])

    monthly_with_tot = list(report["monthly_rows"]) + [{
        "Mes": "TOTAL ANUAL",
        "Ingresos": s["total_income"],
        "Gastos": s["total_expenses"],
        "Utilidad Neta": s["net_profit"],
        "Acumulado Neto": s["net_profit"],
        "Pagos ($>0)": s["total_payments"],
        "Socios Pagaron": s["unique_paying_members"],
    }]
    df_monthly = pd.DataFrame(monthly_with_tot)
    df_comp = pd.DataFrame(yearly_comp_rows) if yearly_comp_rows else pd.DataFrame([{"Info": "Sin datos"}])
    df_groups = pd.DataFrame(report["group_rows"]) if report["group_rows"] else pd.DataFrame([{"Info": "Sin ingresos"}])
    df_accounts = pd.DataFrame(report["account_rows"]) if report["account_rows"] else pd.DataFrame([{"Info": "Sin cuentas"}])
    df_exp_cat = pd.DataFrame(report["exp_cat_rows"]) if report["exp_cat_rows"] else pd.DataFrame([{"Info": "Sin gastos"}])
    df_members = pd.DataFrame(report["member_rows"]) if report["member_rows"] else pd.DataFrame([{"Info": "Sin aportes"}])
    df_raw_tx = pd.DataFrame(report["raw_tx_rows"]) if report["raw_tx_rows"] else pd.DataFrame([{"Info": "Sin pagos"}])
    df_raw_exp = pd.DataFrame(report["raw_exp_rows"]) if report["raw_exp_rows"] else pd.DataFrame([{"Info": "Sin gastos"}])

    engine_name = "xlsxwriter"
    try:
        import xlsxwriter  # noqa: F401
    except ImportError:
        engine_name = "openpyxl"

    with pd.ExcelWriter(buf, engine=engine_name) as writer:
        df_summary.to_excel(writer, sheet_name="Resumen_Ejecutivo", index=False)
        df_monthly.to_excel(writer, sheet_name="Mes_a_Mes", index=False)
        df_comp.to_excel(writer, sheet_name="Comparativa_Anual", index=False)
        df_groups.to_excel(writer, sheet_name="Ingresos_por_Grupo", index=False)
        df_accounts.to_excel(writer, sheet_name="Ingresos_por_Cuenta", index=False)
        df_exp_cat.to_excel(writer, sheet_name="Gastos_por_Categoria", index=False)
        df_members.to_excel(writer, sheet_name="Aportes_por_Socio", index=False)
        df_raw_tx.to_excel(writer, sheet_name="Detalle_Pagos", index=False)
        df_raw_exp.to_excel(writer, sheet_name="Detalle_Gastos", index=False)

        if engine_name == "xlsxwriter":
            wb = writer.book
            hdr_fmt = wb.add_format({"bold": True, "bg_color": "#0B1628", "font_color": "#00EEFF", "border": 1})
            money_fmt = wb.add_format({"num_format": "$#,##0"})
            for sheet_name, df_s in [
                ("Resumen_Ejecutivo", df_summary),
                ("Mes_a_Mes", df_monthly),
                ("Comparativa_Anual", df_comp),
                ("Ingresos_por_Grupo", df_groups),
                ("Ingresos_por_Cuenta", df_accounts),
                ("Gastos_por_Categoria", df_exp_cat),
                ("Aportes_por_Socio", df_members),
                ("Detalle_Pagos", df_raw_tx),
                ("Detalle_Gastos", df_raw_exp),
            ]:
                ws = writer.sheets[sheet_name]
                for col_idx, col_name in enumerate(df_s.columns):
                    ws.write(0, col_idx, col_name, hdr_fmt)
                    is_money = any(k in col_name for k in ("Ingreso", "Gasto", "Utilidad", "Neto", "Monto", "Total", "Prom."))
                    width = max(len(str(col_name)) + 4, 15)
                    ws.set_column(col_idx, col_idx, width, money_fmt if is_money else None)

    return buf.getvalue()
