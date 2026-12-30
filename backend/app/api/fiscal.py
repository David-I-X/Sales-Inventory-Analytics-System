"""
fiscal.py — API REST del Ecosistema Fiscal Factus V2:
- Notas Crédito electrónicas + ajuste de cartera y contabilidad
- Descarga XML UBL 2.1 oficial / vista previa
- Documento Soporte Electrónico (DSE)
- Recepción y Acuses RADIAN secuenciales (030 -> 032 -> 033 | 031)
- Nómina Electrónica colombiana (preview + emisión + asiento contable)
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.module_guard import require_module
from app.core.tenant import get_tenant_by_api_key
from app.models.accounting_entry import AccountingEntry
from app.models.contact import Contact
from app.models.fiscal_document import (
    CreditNote,
    PayrollDocument,
    ReceivedInvoice,
    SupportDocument,
)
from app.models.invoice import Invoice
from app.models.tenant import Tenant
from app.services.fiscal_v2_service import (
    CREDIT_NOTE_CONCEPTS,
    RADIAN_EVENTS,
    build_credit_note_payload,
    build_support_document_payload,
    calculate_colombian_payroll,
    calculate_support_document_totals,
    fiscal_v2_service,
    validate_credit_note_amount,
    validate_radian_transition,
)

router = APIRouter(dependencies=[Depends(require_module("dian_invoicing"))])


# ─── Schemas ─────────────────────────────────────────────────────────────────

class CreditNoteCreate(BaseModel):
    invoice_id: int
    correction_concept_code: str = "1"
    reason: str = "Ajuste comercial / devolución"
    amount: Decimal = Field(..., gt=0)
    auto_accounting: bool = True


class SupportDocItem(BaseModel):
    description: str
    quantity: float = Field(default=1, gt=0)
    unit_price: float = Field(..., gt=0)


class SupportDocumentCreate(BaseModel):
    supplier_name: str
    supplier_nit: str
    supplier_email: Optional[str] = None
    supplier_phone: Optional[str] = None
    payment_method_code: str = "10"
    retefuente_pct: Decimal = Decimal("0.00")
    items: List[SupportDocItem]
    auto_accounting: bool = True


class ReceivedInvoiceCreate(BaseModel):
    supplier_name: str
    supplier_nit: str
    invoice_number: str
    cufe: Optional[str] = None
    total: Decimal = Field(..., gt=0)
    is_credit: bool = True


class RadianEventCreate(BaseModel):
    event_code: str  # 030 | 032 | 033 | 031
    reason: Optional[str] = None
    auto_accounting: bool = True


class PayrollCalcRequest(BaseModel):
    period_month: str = Field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m"))
    employee_name: str
    employee_document: str
    employee_email: Optional[str] = None
    contract_type: str = "indefinido"
    base_salary: Decimal = Field(..., gt=0)
    days_worked: int = Field(default=30, ge=1, le=30)
    overtime_amount: Decimal = Decimal("0.00")
    bonuses: Decimal = Decimal("0.00")
    other_deductions: Decimal = Decimal("0.00")
    include_transport_allowance: bool = True
    auto_accounting: bool = True


# ─── Resumen KPI del Centro Fiscal ───────────────────────────────────────────

@router.get("/summary")
def get_fiscal_summary(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    cns = session.exec(select(CreditNote)).all()
    dses = session.exec(select(SupportDocument)).all()
    recs = session.exec(select(ReceivedInvoice)).all()
    payrolls = session.exec(select(PayrollDocument)).all()

    radian_counts = {"pending": 0, "in_progress": 0, "accepted": 0, "rejected": 0}
    for r in recs:
        if r.radian_status == "pending":
            radian_counts["pending"] += 1
        elif r.radian_status in ("030_received", "032_goods_received"):
            radian_counts["in_progress"] += 1
        elif r.radian_status == "033_accepted":
            radian_counts["accepted"] += 1
        elif r.radian_status == "031_rejected":
            radian_counts["rejected"] += 1

    return {
        "credit_notes": {
            "count": len(cns),
            "total_cop": float(sum((c.total for c in cns), Decimal("0.00"))),
        },
        "support_documents": {
            "count": len(dses),
            "total_cop": float(sum((d.total for d in dses), Decimal("0.00"))),
        },
        "radian_received": {
            "count": len(recs),
            "total_cop": float(sum((r.total for r in recs), Decimal("0.00"))),
            "counts": radian_counts,
        },
        "payroll": {
            "count": len(payrolls),
            "total_net_cop": float(sum((p.net_pay for p in payrolls), Decimal("0.00"))),
        },
        "credit_note_concepts": CREDIT_NOTE_CONCEPTS,
        "radian_event_labels": RADIAN_EVENTS,
    }


# ─── Notas Crédito + XML Oficial / Preview ───────────────────────────────────

@router.get("/credit-notes")
def list_credit_notes(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    rows = session.exec(select(CreditNote).order_by(CreditNote.issued_at.desc())).all()
    return rows


@router.post("/credit-notes")
async def create_credit_note(
    payload: CreditNoteCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    invoice = session.get(Invoice, payload.invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Factura no encontrada.")

    existing_cns = session.exec(
        select(CreditNote).where(CreditNote.invoice_id == invoice.id)
    ).all()
    already_credited = sum((c.total for c in existing_cns), Decimal("0.00"))

    try:
        valid_total = validate_credit_note_amount(invoice.total, already_credited, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Desglosar IVA proporcional (19%) si aplica
    subtotal = (valid_total / Decimal("1.19")).quantize(Decimal("0.01"))
    tax = valid_total - subtotal

    count = len(session.exec(select(CreditNote)).all()) + 1
    cn_number = f"NC-{count:04d}"
    contact = session.get(Contact, invoice.contact_id) if invoice.contact_id else None
    items = [
        {
            "description": payload.reason,
            "quantity": 1,
            "unit_price": float(subtotal),
            "tax": float(tax),
            "total": float(valid_total),
        }
    ]

    try:
        factus_payload = build_credit_note_payload(
            credit_note_number=cn_number,
            invoice_number=invoice.invoice_number,
            correction_concept_code=payload.correction_concept_code,
            reason=payload.reason,
            items=items,
            customer={"name": contact.name if contact else "Cliente", "email": contact.email if contact else None},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    dian_res = await fiscal_v2_service.send_credit_note(factus_payload)
    now = datetime.now(timezone.utc)
    cn = CreditNote(
        credit_note_number=cn_number,
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        contact_id=invoice.contact_id,
        correction_concept_code=payload.correction_concept_code,
        reason=payload.reason,
        subtotal=subtotal,
        tax=tax,
        total=valid_total,
        items=items,
        cude=dian_res.get("cude"),
        dian_status=dian_res.get("status", "accepted"),
        dian_response=dian_res,
        issued_at=now,
    )
    session.add(cn)
    session.flush()

    # Ajustar saldo neto por cobrar en la factura
    current_net = invoice.net_receivable if invoice.net_receivable is not None else invoice.total
    new_net = max(Decimal("0.00"), Decimal(str(current_net)) - valid_total)
    invoice.net_receivable = new_net
    if (invoice.amount_paid or Decimal("0.00")) >= new_net:
        invoice.payment_status = "paid"
    session.add(invoice)

    # Registrar devolución en contabilidad si el módulo está activo
    if payload.auto_accounting and "accounting" in (tenant.enabled_modules or []):
        session.add(
            AccountingEntry(
                entry_type="expense",
                amount=valid_total,
                category="devoluciones_ventas",
                description=f"Nota Crédito {cn_number} sobre factura {invoice.invoice_number}",
                reference_type="credit_note",
                reference_id=cn.id,
                reference_number=cn_number,
                entry_date=now,
                created_at=now,
            )
        )

    session.commit()
    session.refresh(cn)
    return cn


@router.get("/invoices/{invoice_id}/xml")
async def download_invoice_xml(
    invoice_id: int,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    invoice = session.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Factura no encontrada.")
    contact = session.get(Contact, invoice.contact_id) if invoice.contact_id else None
    result = await fiscal_v2_service.fetch_invoice_xml(
        invoice_number=invoice.invoice_number,
        cufe=invoice.cufe,
        total=invoice.total,
        issued_at=invoice.issued_at,
        customer_name=contact.name if contact else "Consumidor Final",
    )
    return Response(
        content=result["xml"],
        media_type="application/xml",
        headers={
            "Content-Disposition": f'attachment; filename="{invoice.invoice_number}.xml"',
            "X-XML-Source": result["source"],
        },
    )


# ─── Documento Soporte Electrónico (DSE) ─────────────────────────────────────

@router.get("/support-documents")
def list_support_documents(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    return session.exec(select(SupportDocument).order_by(SupportDocument.issued_at.desc())).all()


@router.post("/support-documents")
async def create_support_document(
    payload: SupportDocumentCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    items_raw = [it.model_dump() for it in payload.items]
    try:
        totals = calculate_support_document_totals(items_raw, retefuente_pct=payload.retefuente_pct)
        count = len(session.exec(select(SupportDocument)).all()) + 1
        doc_number = f"DSE-{count:04d}"
        factus_payload = build_support_document_payload(
            document_number=doc_number,
            supplier={
                "name": payload.supplier_name,
                "nit": payload.supplier_nit,
                "email": payload.supplier_email,
                "phone": payload.supplier_phone,
            },
            items=items_raw,
            payment_method_code=payload.payment_method_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    dian_res = await fiscal_v2_service.send_support_document(factus_payload)
    now = datetime.now(timezone.utc)
    doc = SupportDocument(
        document_number=doc_number,
        supplier_name=payload.supplier_name,
        supplier_nit=payload.supplier_nit,
        supplier_email=payload.supplier_email,
        supplier_phone=payload.supplier_phone,
        payment_method_code=payload.payment_method_code,
        subtotal=totals["subtotal"],
        retefuente_amount=totals["retefuente_amount"],
        total=totals["net_payable"],
        items=items_raw,
        cuds=dian_res.get("cuds"),
        dian_status=dian_res.get("status", "accepted"),
        dian_response=dian_res,
        issued_at=now,
    )
    session.add(doc)
    session.flush()

    if payload.auto_accounting and "accounting" in (tenant.enabled_modules or []):
        entry = AccountingEntry(
            entry_type="expense",
            amount=totals["net_payable"],
            category="documento_soporte",
            description=f"Documento Soporte {doc_number} — {payload.supplier_name}",
            reference_type="support_document",
            reference_id=doc.id,
            reference_number=doc_number,
            supplier_name=payload.supplier_name,
            supplier_nit=payload.supplier_nit,
            retention_amount=totals["retefuente_amount"],
            entry_date=now,
            created_at=now,
        )
        session.add(entry)
        session.flush()
        doc.accounting_entry_id = entry.id
        session.add(doc)

    session.commit()
    session.refresh(doc)
    return doc


# ─── Recepción & Eventos RADIAN (030 -> 032 -> 033 | 031) ───────────────────

@router.get("/radian/received")
def list_received_invoices(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    return session.exec(select(ReceivedInvoice).order_by(ReceivedInvoice.created_at.desc())).all()


@router.post("/radian/received")
def register_received_invoice(
    payload: ReceivedInvoiceCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    now = datetime.now(timezone.utc)
    rec = ReceivedInvoice(
        supplier_name=payload.supplier_name.strip(),
        supplier_nit=payload.supplier_nit.strip(),
        invoice_number=payload.invoice_number.strip(),
        cufe=payload.cufe,
        issue_date=now,
        total=payload.total,
        is_credit=payload.is_credit,
        events=[],
        radian_status="pending",
        created_at=now,
    )
    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


@router.post("/radian/received/{doc_id}/events")
async def emit_radian_event(
    doc_id: int,
    payload: RadianEventCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    rec = session.get(ReceivedInvoice, doc_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Factura recibida no encontrada.")

    existing_codes = [str(ev.get("code")) for ev in (rec.events or []) if isinstance(ev, dict)]
    try:
        new_status = validate_radian_transition(existing_codes, payload.event_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    dian_res = await fiscal_v2_service.emit_radian_event(
        invoice_number=rec.invoice_number,
        cufe=rec.cufe,
        event_code=payload.event_code,
        reason=payload.reason,
    )
    now = datetime.now(timezone.utc)
    new_event = {
        "code": payload.event_code,
        "label": RADIAN_EVENTS[payload.event_code],
        "cude": dian_res.get("cude"),
        "reason": payload.reason,
        "emitted_at": now.isoformat(),
    }
    rec.events = list(rec.events or []) + [new_event]
    rec.radian_status = new_status

    # Al aceptar expresamente (033), causar automáticamente gasto deducible en contabilidad
    if (
        payload.event_code == "033"
        and payload.auto_accounting
        and not rec.accounting_entry_id
        and "accounting" in (tenant.enabled_modules or [])
    ):
        entry = AccountingEntry(
            entry_type="expense",
            amount=rec.total,
            category="proveedores",
            description=f"Factura recibida {rec.invoice_number} (RADIAN 033) — {rec.supplier_name}",
            reference_type="radian_invoice",
            reference_id=rec.id,
            reference_number=rec.invoice_number,
            supplier_name=rec.supplier_name,
            supplier_nit=rec.supplier_nit,
            entry_date=now,
            created_at=now,
        )
        session.add(entry)
        session.flush()
        rec.accounting_entry_id = entry.id

    session.add(rec)
    session.commit()
    session.refresh(rec)
    return rec


# ─── Nómina Electrónica DIAN ─────────────────────────────────────────────────

@router.get("/payroll")
def list_payroll(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    return session.exec(select(PayrollDocument).order_by(PayrollDocument.issued_at.desc())).all()


@router.post("/payroll/preview")
def preview_payroll(
    payload: PayrollCalcRequest,
    tenant: Tenant = Depends(get_tenant_by_api_key),
):
    try:
        calc = calculate_colombian_payroll(
            base_salary=payload.base_salary,
            days_worked=payload.days_worked,
            overtime_amount=payload.overtime_amount,
            bonuses=payload.bonuses,
            other_deductions=payload.other_deductions,
            include_transport_allowance=payload.include_transport_allowance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {k: float(v) for k, v in calc.items()}


@router.post("/payroll")
async def create_payroll(
    payload: PayrollCalcRequest,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    try:
        calc = calculate_colombian_payroll(
            base_salary=payload.base_salary,
            days_worked=payload.days_worked,
            overtime_amount=payload.overtime_amount,
            bonuses=payload.bonuses,
            other_deductions=payload.other_deductions,
            include_transport_allowance=payload.include_transport_allowance,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    count = len(session.exec(select(PayrollDocument)).all()) + 1
    payroll_number = f"NOM-{count:04d}"
    dian_res = await fiscal_v2_service.send_payroll_document(
        {
            "payroll_number": payroll_number,
            "period_month": payload.period_month,
            "employee_name": payload.employee_name,
            "employee_document": payload.employee_document,
            "contract_type": payload.contract_type,
            "net_pay": float(calc["net_pay"]),
        }
    )

    now = datetime.now(timezone.utc)
    doc = PayrollDocument(
        payroll_number=payroll_number,
        period_month=payload.period_month,
        employee_name=payload.employee_name.strip(),
        employee_document=payload.employee_document.strip(),
        employee_email=payload.employee_email,
        contract_type=payload.contract_type,
        base_salary=payload.base_salary,
        days_worked=payload.days_worked,
        transport_allowance=calc["transport_allowance"],
        overtime_amount=calc["overtime_amount"],
        bonuses=calc["bonuses"],
        health_deduction=calc["health_deduction"],
        pension_deduction=calc["pension_deduction"],
        other_deductions=calc["other_deductions"],
        total_accrued=calc["total_accrued"],
        total_deductions=calc["total_deductions"],
        net_pay=calc["net_pay"],
        cune=dian_res.get("cune"),
        dian_status=dian_res.get("status", "accepted"),
        dian_response=dian_res,
        issued_at=now,
    )
    session.add(doc)
    session.flush()

    if payload.auto_accounting and "accounting" in (tenant.enabled_modules or []):
        entry = AccountingEntry(
            entry_type="expense",
            amount=calc["net_pay"],
            category="nomina",
            description=f"Nómina {payroll_number} ({payload.period_month}) — {payload.employee_name}",
            reference_type="payroll",
            reference_id=doc.id,
            reference_number=payroll_number,
            supplier_name=payload.employee_name,
            supplier_nit=payload.employee_document,
            entry_date=now,
            created_at=now,
        )
        session.add(entry)
        session.flush()
        doc.accounting_entry_id = entry.id
        session.add(doc)

    session.commit()
    session.refresh(doc)
    return doc
