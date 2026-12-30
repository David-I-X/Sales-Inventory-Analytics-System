from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlmodel import Session, select
from typing import List, Optional, Dict
from decimal import Decimal
from datetime import datetime, timedelta, timezone
import io
import csv
import re
import secrets

from sqlalchemy import text
from sqlalchemy.orm.attributes import flag_modified
from app.core.database import get_session
from app.core.tenant import ensure_tenant_schema_tables, get_tenant_by_api_key
from app.core.module_guard import require_module
from app.core.modules import get_merged_module_settings
from app.models.tenant import Tenant
from app.models.accounting_entry import AccountingEntry
from app.models.contact import Contact
from app.models.invoice import Invoice
from app.models.payment import Payment
from app.services.tax_retention_service import (
    build_accountant_pack_rows,
    render_accountant_pack_csv,
)
from app.schemas.accounting import (
    ExpenseCreate,
    IncomeCreate,
    AccountingEntryResponse,
    DailyCashFlowItem,
    CategoryBreakdownItem,
    AccountingDashboardResponse,
    MonthlyPnLResponse,
)

router = APIRouter()

ACCOUNTING_GUARD = [Depends(require_module("accounting"))]


def _resolve_tenant_by_accountant_token(session: Session, token: str) -> Optional[Tenant]:
    match = re.match(r"^ACC-(\d+)-([a-f0-9]+)$", token.strip())
    if not match:
        return None
    tenant_id = int(match.group(1))
    tenant = session.get(Tenant, tenant_id)
    if not tenant or not tenant.is_active:
        return None
    acct_cfg = get_merged_module_settings("accounting", tenant.module_settings)
    if acct_cfg.get("accountant_portal_token") != token.strip():
        return None
    ensure_tenant_schema_tables(tenant.schema_name, session)
    session.execute(text(f"SET search_path TO {tenant.schema_name}, public"))
    return tenant


def _collect_accountant_pack(session: Session, tenant: Tenant, target_month: str) -> Dict:
    invoices = [
        i for i in session.exec(select(Invoice)).all()
        if i.issued_at and i.issued_at.strftime("%Y-%m") == target_month
    ]
    payments = [
        p for p in session.exec(select(Payment)).all()
        if p.payment_date and p.payment_date.strftime("%Y-%m") == target_month
    ]
    expenses = [
        e for e in session.exec(select(AccountingEntry).where(AccountingEntry.entry_type == "expense")).all()
        if e.entry_date and e.entry_date.strftime("%Y-%m") == target_month
    ]
    contacts_map = {}
    for c in session.exec(select(Contact)).all():
        if c.id is not None:
            meta = c.metadata_ or {}
            contacts_map[c.id] = {
                "name": c.name,
                "nit": str(meta.get("nit") or meta.get("identification") or ""),
            }

    rows = build_accountant_pack_rows(invoices, payments, expenses, contacts_map)
    total_sales = sum(float(i.subtotal or 0) for i in invoices)
    total_iva = sum(float(i.tax or 0) for i in invoices)
    total_rf = sum(float(getattr(i, "retefuente_amount", 0) or 0) for i in invoices)
    total_ica = sum(float(getattr(i, "reteica_amount", 0) or 0) for i in invoices)
    total_expenses = sum(float(e.amount or 0) for e in expenses)
    total_collected = sum(float(p.amount or 0) for p in payments)

    return {
        "tenant_name": tenant.name,
        "month": target_month,
        "summary": {
            "sales_subtotal": round(total_sales, 2),
            "iva_generated": round(total_iva, 2),
            "retefuente": round(total_rf, 2),
            "reteica": round(total_ica, 2),
            "collected": round(total_collected, 2),
            "expenses": round(total_expenses, 2),
            "net_cash": round(total_collected - total_expenses, 2),
            "rows_count": len(rows),
        },
        "rows": rows,
    }

@router.get("/entries", response_model=List[AccountingEntryResponse], dependencies=ACCOUNTING_GUARD)
@router.get("/entries/", response_model=List[AccountingEntryResponse], include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def list_entries(
    entry_type: Optional[str] = None,
    category: Optional[str] = None,
    month: Optional[str] = None,  # YYYY-MM
    limit: int = 100,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    statement = select(AccountingEntry)
    if entry_type:
        statement = statement.where(AccountingEntry.entry_type == entry_type)
    if category:
        statement = statement.where(AccountingEntry.category == category)
        
    entries = session.exec(statement.order_by(AccountingEntry.entry_date.desc()).limit(limit)).all()
    
    if month:
        entries = [e for e in entries if e.entry_date.strftime("%Y-%m") == month]
        
    return entries

@router.post("/expenses", response_model=AccountingEntryResponse, dependencies=ACCOUNTING_GUARD)
@router.post("/expenses/", response_model=AccountingEntryResponse, include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def create_expense(
    expense_in: ExpenseCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    entry = AccountingEntry(
        entry_type="expense",
        amount=expense_in.amount,
        category=expense_in.category,
        description=expense_in.description,
        reference_type="manual",
        reference_number=expense_in.reference_number,
        supplier_name=expense_in.supplier_name,
        supplier_nit=expense_in.supplier_nit,
        retention_amount=expense_in.retention_amount or Decimal("0.00"),
        entry_date=expense_in.entry_date or datetime.now(timezone.utc),
    )
    session.add(entry)
    session.flush()
    session.commit()
    return entry

@router.post("/incomes", response_model=AccountingEntryResponse, dependencies=ACCOUNTING_GUARD)
@router.post("/incomes/", response_model=AccountingEntryResponse, include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def create_income(
    income_in: IncomeCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Registra un ingreso directo o recarga de saldo/comisión sin pasar por factura de venta tradicional.
    Ideal para modelos de marketplace / comisiones (Tec360 recargas de técnicos).
    """
    entry = AccountingEntry(
        entry_type="income",
        amount=income_in.amount,
        category=income_in.category,
        description=income_in.description,
        reference_type=income_in.reference_type or "manual",
        reference_id=income_in.reference_id,
        entry_date=income_in.entry_date or datetime.utcnow(),
    )
    session.add(entry)
    session.flush()
    session.commit()
    return entry

@router.get("/dashboard", response_model=AccountingDashboardResponse, dependencies=ACCOUNTING_GUARD)
@router.get("/dashboard/", response_model=AccountingDashboardResponse, include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def get_accounting_dashboard(
    month: Optional[str] = None,  # YYYY-MM, default current month
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    now = datetime.utcnow()
    target_month_str = month or now.strftime("%Y-%m")
    
    entries = session.exec(select(AccountingEntry).order_by(AccountingEntry.entry_date.desc())).all()
    month_entries = [e for e in entries if e.entry_date.strftime("%Y-%m") == target_month_str]
    
    total_income = Decimal("0.00")
    total_expenses = Decimal("0.00")
    income_count = 0
    expense_count = 0
    
    daily_map: Dict[str, Dict[str, Decimal]] = {}
    category_map: Dict[str, Dict[str, Any]] = {}
    
    for e in month_entries:
        date_key = e.entry_date.strftime("%Y-%m-%d")
        if date_key not in daily_map:
            daily_map[date_key] = {"income": Decimal("0.00"), "expense": Decimal("0.00")}
            
        if e.entry_type == "income":
            total_income += e.amount
            income_count += 1
            daily_map[date_key]["income"] += e.amount
        else:
            total_expenses += e.amount
            expense_count += 1
            daily_map[date_key]["expense"] += e.amount
            
            cat = e.category or "otros"
            if cat not in category_map:
                category_map[cat] = {"total": Decimal("0.00"), "count": 0}
            category_map[cat]["total"] += e.amount
            category_map[cat]["count"] += 1
            
    net_profit = total_income - total_expenses
    
    # Sort daily cashflow by date
    daily_flow = []
    for d in sorted(daily_map.keys()):
        inc = daily_map[d]["income"]
        exp = daily_map[d]["expense"]
        daily_flow.append(DailyCashFlowItem(
            date=d,
            income=inc,
            expense=exp,
            net=inc - exp
        ))
        
    # Category breakdown
    cat_breakdown = []
    for cat, data in category_map.items():
        pct = float((data["total"] / total_expenses) * 100) if total_expenses > 0 else 0.0
        cat_breakdown.append(CategoryBreakdownItem(
            category=cat,
            total=data["total"],
            percentage=round(pct, 1),
            count=data["count"]
        ))
    cat_breakdown.sort(key=lambda x: x.total, reverse=True)
    
    return AccountingDashboardResponse(
        current_month=target_month_str,
        month_income=total_income,
        month_expenses=total_expenses,
        month_net_profit=net_profit,
        is_profitable=net_profit >= 0,
        income_count=income_count,
        expense_count=expense_count,
        daily_cash_flow=daily_flow,
        expenses_by_category=cat_breakdown,
        recent_entries=month_entries[:10]
    )

@router.get("/pnl", response_model=MonthlyPnLResponse, dependencies=ACCOUNTING_GUARD)
@router.get("/pnl/", response_model=MonthlyPnLResponse, include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def get_monthly_pnl(
    month: Optional[str] = None,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    now = datetime.utcnow()
    target_month_str = month or now.strftime("%Y-%m")
    
    entries = session.exec(select(AccountingEntry)).all()
    month_entries = [e for e in entries if e.entry_date.strftime("%Y-%m") == target_month_str]
    
    gross_revenue = Decimal("0.00")
    cogs = Decimal("0.00")
    operating_expenses = Decimal("0.00")
    
    for e in month_entries:
        if e.entry_type == "income":
            gross_revenue += e.amount
        else:
            if e.category == "proveedores":
                cogs += e.amount
            else:
                operating_expenses += e.amount
                
    gross_profit = gross_revenue - cogs
    gross_margin = float((gross_profit / gross_revenue) * 100) if gross_revenue > 0 else 0.0
    net_operating_income = gross_profit - operating_expenses
    net_margin = float((net_operating_income / gross_revenue) * 100) if gross_revenue > 0 else 0.0
    
    return MonthlyPnLResponse(
        month=target_month_str,
        gross_revenue=gross_revenue,
        cost_of_goods_sold=cogs,
        gross_profit=gross_profit,
        gross_margin_percentage=round(gross_margin, 1),
        operating_expenses=operating_expenses,
        net_operating_income=net_operating_income,
        net_margin_percentage=round(net_margin, 1)
    )

@router.get("/export", dependencies=ACCOUNTING_GUARD)
@router.get("/export/", include_in_schema=False, dependencies=ACCOUNTING_GUARD)
def export_accounting_csv(
    month: Optional[str] = None,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    now = datetime.utcnow()
    target_month_str = month or now.strftime("%Y-%m")
    
    entries = session.exec(select(AccountingEntry).order_by(AccountingEntry.entry_date.asc())).all()
    month_entries = [e for e in entries if e.entry_date.strftime("%Y-%m") == target_month_str]
    
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    
    # Header
    writer.writerow(["ID", "Fecha", "Tipo", "Categoria", "Descripcion", "Monto (COP)", "Referencia Tipo", "Referencia ID"])
    
    for e in month_entries:
        writer.writerow([
            e.id,
            e.entry_date.strftime("%Y-%m-%d %H:%M"),
            "Ingreso" if e.entry_type == "income" else "Gasto",
            e.category,
            e.description,
            float(e.amount),
            e.reference_type or "",
            e.reference_id or ""
        ])
        
    csv_content = output.getvalue().encode("utf-8-sig")  # BOM for Excel compatibility in Spanish
    filename = f"contabilidad_{tenant.schema_name}_{target_month_str}.csv"
    
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/accountant-pack", dependencies=ACCOUNTING_GUARD)
def get_accountant_pack(
    month: Optional[str] = None,
    format: str = Query("json", pattern="^(json|csv)$"),
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Exporta el Paquete Contador Universal (cuentas PUC + retenciones + terceros)."""
    target_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    pack = _collect_accountant_pack(session, tenant, target_month)
    if format == "csv":
        csv_bytes = render_accountant_pack_csv(pack["rows"]).encode("utf-8")
        filename = f"paquete_contador_puc_{tenant.schema_name}_{target_month}.csv"
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    return pack


@router.post("/accountant-portal-link", dependencies=ACCOUNTING_GUARD)
def create_accountant_portal_link(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Genera o reutiliza un enlace público de solo lectura para el contador externo."""
    all_settings = dict(tenant.module_settings or {})
    acct_cfg = dict(all_settings.get("accounting") or {})
    token = acct_cfg.get("accountant_portal_token")
    if not token:
        token = f"ACC-{tenant.id}-{secrets.token_hex(8)}"
        acct_cfg["accountant_portal_token"] = token
        all_settings["accounting"] = acct_cfg
        tenant.module_settings = all_settings
        flag_modified(tenant, "module_settings")
        session.add(tenant)
        session.commit()
    return {
        "token": token,
        "portal_url": f"/portal-contador/{token}",
    }


@router.get("/public/accountant-portal/{token}")
def get_public_accountant_portal(
    token: str,
    month: Optional[str] = None,
    session: Session = Depends(get_session),
):
    """Consulta pública de solo lectura del Paquete Contador por token."""
    tenant = _resolve_tenant_by_accountant_token(session, token)
    if not tenant:
        raise HTTPException(status_code=404, detail="Enlace de portal contador inválido o revocado.")
    target_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    pack = _collect_accountant_pack(session, tenant, target_month)
    pack["csv_url"] = f"/api/v1/accounting/public/accountant-portal/{token}/csv?month={target_month}"
    return pack


@router.get("/public/accountant-portal/{token}/csv")
def download_public_accountant_csv(
    token: str,
    month: Optional[str] = None,
    session: Session = Depends(get_session),
):
    """Descarga CSV PUC UTF-8 BOM desde el portal público del contador."""
    tenant = _resolve_tenant_by_accountant_token(session, token)
    if not tenant:
        raise HTTPException(status_code=404, detail="Enlace de portal contador inválido o revocado.")
    target_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    pack = _collect_accountant_pack(session, tenant, target_month)
    csv_bytes = render_accountant_pack_csv(pack["rows"]).encode("utf-8")
    filename = f"paquete_contador_puc_{tenant.schema_name}_{target_month}.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
