"""
payments.py — API de Anticipos, Cartera (Cuentas por Cobrar) y Links de Pago Factus Pay.
"""
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.modules import get_merged_module_settings
from app.core.tenant import ensure_tenant_schema_tables, get_tenant_by_api_key
from app.models.accounting_entry import AccountingEntry
from app.models.contact import Contact
from app.models.invoice import Invoice
from app.models.payment import Payment, PaymentLink
from app.models.quote import Quote
from app.models.tenant import Tenant
from app.schemas.payment import (
    AgingBuckets,
    ConfirmPaymentLinkRequest,
    FactusPayWebhookPayload,
    PaymentCreate,
    PaymentLinkCreate,
    PaymentLinkResponse,
    PaymentResponse,
    PublicPaymentLinkResponse,
    QuoteAdvanceItem,
    ReceivableItem,
    ReceivablesSummaryResponse,
)
from app.services.factus_pay_service import (
    compute_aging_bucket,
    compute_payment_status,
    ensure_utc,
    evaluate_payment_rail,
    factus_pay_service,
    validate_payment_amount,
)

router = APIRouter()

ALLOWED_MODULES = {"dian_invoicing", "quotes", "accounting"}


def _require_commercial_access(tenant: Tenant) -> None:
    modules = set(tenant.enabled_modules or [])
    if not (modules & ALLOWED_MODULES):
        raise HTTPException(
            status_code=403,
            detail="Active 'Facturación DIAN', 'Cotizaciones' o 'Contabilidad' en Módulos para usar Cartera y Pagos.",
        )


def _next_payment_number(session: Session) -> str:
    count = len(session.exec(select(Payment)).all()) + 1
    return f"REC-{count:04d}"


def _build_payment_response(
    payment: Payment,
    contacts_map: Dict[int, str],
    invoices_map: Dict[int, str],
    quotes_map: Dict[int, str],
) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        payment_number=payment.payment_number,
        contact_id=payment.contact_id,
        contact_name=contacts_map.get(payment.contact_id) if payment.contact_id else None,
        quote_id=payment.quote_id,
        quote_number=quotes_map.get(payment.quote_id) if payment.quote_id else None,
        invoice_id=payment.invoice_id,
        invoice_number=invoices_map.get(payment.invoice_id) if payment.invoice_id else None,
        payment_type=payment.payment_type,
        amount=float(payment.amount),
        payment_method=payment.payment_method,
        status=payment.status,
        reference=payment.reference,
        notes=payment.notes,
        payment_date=ensure_utc(payment.payment_date),
        created_at=ensure_utc(payment.created_at),
    )


def _build_link_response(
    link: PaymentLink,
    contacts_map: Dict[int, str],
    invoices_map: Dict[int, str],
    quotes_map: Dict[int, str],
) -> PaymentLinkResponse:
    return PaymentLinkResponse(
        id=link.id,
        reference=link.reference,
        provider=link.provider,
        contact_id=link.contact_id,
        contact_name=contacts_map.get(link.contact_id) if link.contact_id else None,
        quote_id=link.quote_id,
        quote_number=quotes_map.get(link.quote_id) if link.quote_id else None,
        invoice_id=link.invoice_id,
        invoice_number=invoices_map.get(link.invoice_id) if link.invoice_id else None,
        amount=float(link.amount),
        currency=link.currency,
        description=link.description,
        payment_url=link.payment_url,
        status=link.status,
        expires_at=ensure_utc(link.expires_at),
        paid_at=ensure_utc(link.paid_at) if link.paid_at else None,
        payment_id=link.payment_id,
        created_at=ensure_utc(link.created_at),
    )


def _record_confirmed_payment(
    session: Session,
    tenant: Tenant,
    invoice_id: Optional[int],
    quote_id: Optional[int],
    amount: Decimal,
    payment_method: str,
    reference: Optional[str] = None,
    notes: Optional[str] = None,
) -> Payment:
    """Registra un pago/anticipo confirmado, actualiza saldos y sincroniza Contabilidad sin duplicar ingresos."""
    if (invoice_id is None and quote_id is None) or (invoice_id is not None and quote_id is not None):
        raise HTTPException(
            status_code=400,
            detail="Debe indicar exactamente una factura (invoice_id) o una cotización (quote_id).",
        )

    now = datetime.now(timezone.utc)
    modules = set(tenant.enabled_modules or [])
    contact_id: Optional[int] = None
    payment_type = "payment"
    accounting_desc = ""
    accounting_category = "recaudo_cartera"
    should_book_accounting = False

    if invoice_id is not None:
        invoice = session.get(Invoice, invoice_id)
        if not invoice:
            raise HTTPException(status_code=404, detail="Factura no encontrada.")
        total = Decimal(str(invoice.total or 0))
        paid = Decimal(str(invoice.amount_paid or 0))
        balance_due = max(Decimal("0.00"), total - paid)
        try:
            validated_amt = validate_payment_amount(amount, balance_due)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        contact_id = invoice.contact_id
        new_paid = paid + validated_amt
        invoice.amount_paid = new_paid
        invoice.payment_status = compute_payment_status(total, new_paid, invoice.due_date, now)
        session.add(invoice)

        # Solo asentar en contabilidad si la factura no fue asentada previamente por su total
        existing_invoice_entry = session.exec(
            select(AccountingEntry).where(
                AccountingEntry.reference_type == "invoice",
                AccountingEntry.reference_id == invoice.id,
            )
        ).first()
        if "accounting" in modules and existing_invoice_entry is None:
            should_book_accounting = True
            accounting_category = "recaudo_cartera"
            accounting_desc = f"Recaudo Factura {invoice.invoice_number} ({payment_method})"
    else:
        quote = session.get(Quote, quote_id)
        if not quote:
            raise HTTPException(status_code=404, detail="Cotización no encontrada.")
        if quote.status == "invoiced":
            raise HTTPException(
                status_code=400,
                detail="Esta cotización ya fue facturada. Registra el pago directamente sobre su Factura DIAN.",
            )
        existing_advances = session.exec(
            select(Payment).where(
                Payment.quote_id == quote.id,
                Payment.status == "confirmed",
            )
        ).all()
        already_paid = sum(
            (Decimal(str(p.amount or 0)) for p in existing_advances),
            Decimal("0.00"),
        )
        balance_due = max(Decimal("0.00"), Decimal(str(quote.total or 0)) - already_paid)
        try:
            validated_amt = validate_payment_amount(amount, balance_due)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        contact_id = quote.contact_id
        payment_type = "advance"
        if "accounting" in modules:
            should_book_accounting = True
            accounting_category = "anticipos"
            accounting_desc = f"Anticipo Cotización {quote.quote_number} ({payment_method})"

    payment = Payment(
        payment_number=_next_payment_number(session),
        contact_id=contact_id,
        quote_id=quote_id,
        invoice_id=invoice_id,
        payment_type=payment_type,
        amount=validated_amt,
        payment_method=payment_method,
        status="confirmed",
        reference=reference,
        notes=notes,
        payment_date=now,
        created_at=now,
    )
    session.add(payment)
    session.flush()

    if should_book_accounting:
        entry = AccountingEntry(
            entry_type="income",
            amount=validated_amt,
            category=accounting_category,
            description=f"{payment.payment_number} · {accounting_desc}",
            reference_type="payment",
            reference_id=payment.id,
            entry_date=now,
            created_at=now,
        )
        session.add(entry)

    return payment


def _find_tenant_and_link_by_reference(
    session: Session, reference: str
) -> tuple[Optional[Tenant], Optional[PaymentLink]]:
    """Resuelve tenant y PaymentLink de forma segura a partir de la referencia FP-{tenant_id}-..."""
    match = re.match(r"^FP-(\d+)-", reference.strip())
    candidate_tenants: List[Tenant] = []
    if match:
        tenant = session.get(Tenant, int(match.group(1)))
        if tenant and tenant.is_active:
            candidate_tenants.append(tenant)
    if not candidate_tenants:
        candidate_tenants = session.exec(
            select(Tenant).where(Tenant.is_active == True)
        ).all()

    for tenant in candidate_tenants:
        ensure_tenant_schema_tables(tenant.schema_name, session)
        session.execute(text(f"SET search_path TO {tenant.schema_name}, public"))
        link = session.exec(
            select(PaymentLink).where(PaymentLink.reference == reference.strip())
        ).first()
        if link:
            return tenant, link

    return None, None


@router.get("/receivables/summary", response_model=ReceivablesSummaryResponse)
def get_receivables_summary(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Resumen consolidado de Cartera (Cuentas por Cobrar), rangos de vencimiento y anticipos."""
    _require_commercial_access(tenant)
    now = datetime.now(timezone.utc)

    contacts = session.exec(select(Contact)).all()
    contacts_map = {c.id: c.name for c in contacts if c.id is not None}
    phones_map = {c.id: c.phone for c in contacts if c.id is not None}

    invoices = session.exec(select(Invoice)).all()
    quotes = session.exec(select(Quote)).all()
    payments = session.exec(select(Payment)).all()
    links = session.exec(select(PaymentLink).where(PaymentLink.status == "pending")).all()

    active_invoice_links: Dict[int, PaymentLink] = {}
    active_quote_links: Dict[int, PaymentLink] = {}
    for lnk in links:
        if lnk.invoice_id and lnk.invoice_id not in active_invoice_links:
            active_invoice_links[lnk.invoice_id] = lnk
        if lnk.quote_id and lnk.quote_id not in active_quote_links:
            active_quote_links[lnk.quote_id] = lnk

    total_receivable = Decimal("0.00")
    overdue_amount = Decimal("0.00")
    open_invoices_count = 0
    overdue_invoices_count = 0
    aging = {"current": Decimal("0.00"), "days_1_30": Decimal("0.00"), "days_31_60": Decimal("0.00"), "days_60_plus": Decimal("0.00")}

    receivable_items: List[ReceivableItem] = []
    for inv in sorted(invoices, key=lambda x: ensure_utc(x.issued_at), reverse=True):
        total = Decimal(str(inv.total or 0))
        paid = Decimal(str(inv.amount_paid or 0))
        balance = max(Decimal("0.00"), total - paid)
        p_status = compute_payment_status(total, paid, inv.due_date, now)
        bucket = compute_aging_bucket(balance, inv.due_date, now)

        if balance > Decimal("0.00"):
            total_receivable += balance
            open_invoices_count += 1
            aging[bucket] += balance
            if p_status == "overdue":
                overdue_amount += balance
                overdue_invoices_count += 1

        lnk = active_invoice_links.get(inv.id) if inv.id is not None else None
        receivable_items.append(
            ReceivableItem(
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                contact_id=inv.contact_id,
                contact_name=contacts_map.get(inv.contact_id) if inv.contact_id else None,
                contact_phone=phones_map.get(inv.contact_id) if inv.contact_id else None,
                issued_at=ensure_utc(inv.issued_at),
                due_date=ensure_utc(inv.due_date) if inv.due_date else None,
                total=float(total),
                amount_paid=float(paid),
                balance_due=float(balance),
                payment_status=p_status,
                aging_bucket=bucket,
                active_link_id=lnk.id if lnk else None,
                active_link_url=lnk.payment_url if lnk else None,
                active_link_reference=lnk.reference if lnk else None,
            )
        )

    # Recaudado en el mes actual
    collected_month = Decimal("0.00")
    advances_by_quote: Dict[int, Decimal] = {}
    for p in payments:
        if p.status != "confirmed":
            continue
        p_amt = Decimal(str(p.amount or 0))
        p_date = ensure_utc(p.payment_date)
        if p_date.year == now.year and p_date.month == now.month:
            collected_month += p_amt
        if p.quote_id and p.invoice_id is None:
            advances_by_quote[p.quote_id] = advances_by_quote.get(p.quote_id, Decimal("0.00")) + p_amt

    advances_held = Decimal("0.00")
    quote_advances: List[QuoteAdvanceItem] = []
    for q in sorted(quotes, key=lambda x: ensure_utc(x.issued_at), reverse=True):
        if q.status in ("invoiced", "rejected"):
            continue
        q_total = Decimal(str(q.total or 0))
        q_paid = advances_by_quote.get(q.id, Decimal("0.00")) if q.id is not None else Decimal("0.00")
        q_bal = max(Decimal("0.00"), q_total - q_paid)
        advances_held += q_paid
        lnk = active_quote_links.get(q.id) if q.id is not None else None
        quote_advances.append(
            QuoteAdvanceItem(
                quote_id=q.id,
                quote_number=q.quote_number,
                title=q.title,
                status=q.status,
                contact_id=q.contact_id,
                contact_name=contacts_map.get(q.contact_id) if q.contact_id else None,
                contact_phone=phones_map.get(q.contact_id) if q.contact_id else None,
                total=float(q_total),
                advance_paid=float(q_paid),
                balance_due=float(q_bal),
                valid_until=ensure_utc(q.valid_until),
                active_link_id=lnk.id if lnk else None,
                active_link_url=lnk.payment_url if lnk else None,
                active_link_reference=lnk.reference if lnk else None,
            )
        )

    return ReceivablesSummaryResponse(
        total_receivable=float(total_receivable),
        overdue_amount=float(overdue_amount),
        collected_month=float(collected_month),
        advances_held=float(advances_held),
        open_invoices_count=open_invoices_count,
        overdue_invoices_count=overdue_invoices_count,
        aging_buckets=AgingBuckets(
            current=float(aging["current"]),
            days_1_30=float(aging["days_1_30"]),
            days_31_60=float(aging["days_31_60"]),
            days_60_plus=float(aging["days_60_plus"]),
        ),
        items=receivable_items,
        quote_advances=quote_advances,
    )


@router.get("", response_model=List[PaymentResponse], include_in_schema=False)
@router.get("/", response_model=List[PaymentResponse])
def list_payments(
    payment_type: Optional[str] = Query(default=None),
    invoice_id: Optional[int] = Query(default=None),
    quote_id: Optional[int] = Query(default=None),
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Lista pagos y anticipos registrados en el tenant."""
    _require_commercial_access(tenant)
    stmt = select(Payment)
    if payment_type:
        stmt = stmt.where(Payment.payment_type == payment_type)
    if invoice_id is not None:
        stmt = stmt.where(Payment.invoice_id == invoice_id)
    if quote_id is not None:
        stmt = stmt.where(Payment.quote_id == quote_id)
    rows = session.exec(stmt).all()
    rows.sort(key=lambda x: ensure_utc(x.payment_date), reverse=True)

    contacts_map = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
    invoices_map = {i.id: i.invoice_number for i in session.exec(select(Invoice)).all() if i.id is not None}
    quotes_map = {q.id: q.quote_number for q in session.exec(select(Quote)).all() if q.id is not None}
    return [_build_payment_response(p, contacts_map, invoices_map, quotes_map) for p in rows]


@router.post("", response_model=PaymentResponse, include_in_schema=False)
@router.post("/", response_model=PaymentResponse)
def create_payment(
    payload: PaymentCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Registra un abono manual sobre factura o un anticipo sobre cotización."""
    _require_commercial_access(tenant)
    payment = _record_confirmed_payment(
        session=session,
        tenant=tenant,
        invoice_id=payload.invoice_id,
        quote_id=payload.quote_id,
        amount=Decimal(str(payload.amount)),
        payment_method=payload.payment_method,
        reference=payload.reference,
        notes=payload.notes,
    )
    session.commit()

    contacts_map = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
    invoices_map = {i.id: i.invoice_number for i in session.exec(select(Invoice)).all() if i.id is not None}
    quotes_map = {q.id: q.quote_number for q in session.exec(select(Quote)).all() if q.id is not None}
    return _build_payment_response(payment, contacts_map, invoices_map, quotes_map)


@router.get("/links", response_model=List[PaymentLinkResponse])
def list_payment_links(
    status: Optional[str] = Query(default=None),
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Lista los links de pago Factus Pay emitidos por la empresa."""
    _require_commercial_access(tenant)
    stmt = select(PaymentLink)
    if status:
        stmt = stmt.where(PaymentLink.status == status)
    rows = session.exec(stmt).all()
    rows.sort(key=lambda x: ensure_utc(x.created_at), reverse=True)

    contacts_map = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
    invoices_map = {i.id: i.invoice_number for i in session.exec(select(Invoice)).all() if i.id is not None}
    quotes_map = {q.id: q.quote_number for q in session.exec(select(Quote)).all() if q.id is not None}
    return [_build_link_response(l, contacts_map, invoices_map, quotes_map) for l in rows]


@router.post("/links", response_model=PaymentLinkResponse)
def create_payment_link(
    payload: PaymentLinkCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Genera un link de pago con Factus Pay para una factura o anticipo de cotización."""
    _require_commercial_access(tenant)
    if (payload.invoice_id is None and payload.quote_id is None) or (
        payload.invoice_id is not None and payload.quote_id is not None
    ):
        raise HTTPException(
            status_code=400,
            detail="Indica exactamente una factura (invoice_id) o una cotización (quote_id).",
        )

    contact_id: Optional[int] = None
    doc_code = "DOC"
    default_desc = "Pago en línea Factus Pay"
    balance_due = Decimal("0.00")

    if payload.invoice_id is not None:
        inv = session.get(Invoice, payload.invoice_id)
        if not inv:
            raise HTTPException(status_code=404, detail="Factura no encontrada.")
        balance_due = max(Decimal("0.00"), Decimal(str(inv.total or 0)) - Decimal(str(inv.amount_paid or 0)))
        if balance_due <= Decimal("0.00"):
            raise HTTPException(status_code=400, detail="Esta factura ya se encuentra pagada en su totalidad.")
        contact_id = inv.contact_id
        doc_code = inv.invoice_number
        default_desc = f"Pago Factura DIAN {inv.invoice_number}"
        target_amount = Decimal(str(payload.amount)) if payload.amount is not None else balance_due
    else:
        q = session.get(Quote, payload.quote_id)
        if not q:
            raise HTTPException(status_code=404, detail="Cotización no encontrada.")
        if q.status == "invoiced":
            raise HTTPException(
                status_code=400,
                detail="Esta cotización ya fue facturada. Genera el link sobre la Factura DIAN.",
            )
        existing_adv = session.exec(
            select(Payment).where(Payment.quote_id == q.id, Payment.status == "confirmed")
        ).all()
        already_paid = sum((Decimal(str(p.amount or 0)) for p in existing_adv), Decimal("0.00"))
        balance_due = max(Decimal("0.00"), Decimal(str(q.total or 0)) - already_paid)
        if balance_due <= Decimal("0.00"):
            raise HTTPException(status_code=400, detail="Esta cotización ya tiene cubierto el 100% de su valor.")
        contact_id = q.contact_id
        doc_code = q.quote_number
        default_desc = f"Anticipo Cotización {q.quote_number} — {q.title}"
        default_50 = (Decimal(str(q.total or 0)) * Decimal("0.50")).quantize(Decimal("0.01"))
        target_amount = (
            Decimal(str(payload.amount))
            if payload.amount is not None
            else min(balance_due, default_50 if default_50 > 0 else balance_due)
        )

    try:
        validated_amt = validate_payment_amount(target_amount, balance_due)
        link_data = factus_pay_service.create_payment_link(
            tenant_id=tenant.id,
            module_settings=tenant.module_settings,
            doc_code=doc_code,
            amount=validated_amt,
            description=payload.description or default_desc,
            expires_in_hours=payload.expires_in_hours,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    link = PaymentLink(
        **link_data,
        contact_id=contact_id,
        quote_id=payload.quote_id,
        invoice_id=payload.invoice_id,
        created_at=datetime.now(timezone.utc),
    )
    session.add(link)
    session.commit()

    contacts_map = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
    invoices_map = {i.id: i.invoice_number for i in session.exec(select(Invoice)).all() if i.id is not None}
    quotes_map = {q.id: q.quote_number for q in session.exec(select(Quote)).all() if q.id is not None}
    return _build_link_response(link, contacts_map, invoices_map, quotes_map)


@router.post("/links/{link_id}/confirm", response_model=PaymentLinkResponse)
def confirm_payment_link(
    link_id: int,
    payload: Optional[ConfirmPaymentLinkRequest] = None,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Confirma manualmente (o en modo sandbox) el pago de un link Factus Pay de forma idempotente."""
    _require_commercial_access(tenant)
    link = session.get(PaymentLink, link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Link de pago no encontrado.")

    if link.status != "paid":
        req = payload or ConfirmPaymentLinkRequest()
        payment = _record_confirmed_payment(
            session=session,
            tenant=tenant,
            invoice_id=link.invoice_id,
            quote_id=link.quote_id,
            amount=Decimal(str(link.amount)),
            payment_method=req.payment_method or "factus_pay",
            reference=req.transaction_reference or link.reference,
            notes=req.notes or f"Conciliado desde link Factus Pay {link.reference}",
        )
        link.status = "paid"
        link.paid_at = datetime.now(timezone.utc)
        link.payment_id = payment.id
        session.add(link)
        session.commit()

    contacts_map = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
    invoices_map = {i.id: i.invoice_number for i in session.exec(select(Invoice)).all() if i.id is not None}
    quotes_map = {q.id: q.quote_number for q in session.exec(select(Quote)).all() if q.id is not None}
    return _build_link_response(link, contacts_map, invoices_map, quotes_map)


@router.post("/factus-pay/webhook")
def factus_pay_webhook(
    payload: FactusPayWebhookPayload,
    session: Session = Depends(get_session),
):
    """Webhook idempotente para confirmación automática de pagos Factus Pay."""
    tenant, link = _find_tenant_and_link_by_reference(session, payload.reference)
    if not tenant or not link:
        raise HTTPException(status_code=404, detail="Referencia de pago no encontrada.")

    normalized_status = payload.status.strip().lower()
    if normalized_status in ("approved", "paid", "completed"):
        if link.status == "paid":
            return {"status": "already_paid", "reference": link.reference, "payment_id": link.payment_id}

        amt = Decimal(str(payload.paid_amount)) if payload.paid_amount is not None else Decimal(str(link.amount))
        payment = _record_confirmed_payment(
            session=session,
            tenant=tenant,
            invoice_id=link.invoice_id,
            quote_id=link.quote_id,
            amount=amt,
            payment_method="factus_pay",
            reference=payload.transaction_id or link.reference,
            notes=f"Pago confirmado por webhook Factus Pay ({link.reference})",
        )
        link.status = "paid"
        link.paid_at = datetime.now(timezone.utc)
        link.payment_id = payment.id
        session.add(link)
        session.commit()
        return {"status": "confirmed", "reference": link.reference, "payment_id": payment.id}

    if normalized_status in ("expired", "cancelled", "failed"):
        if link.status == "pending":
            link.status = "cancelled" if normalized_status == "failed" else normalized_status
            session.add(link)
            session.commit()
        return {"status": link.status, "reference": link.reference}

    return {"status": "ignored", "reference": link.reference}


@router.get("/public/links/{reference}", response_model=PublicPaymentLinkResponse)
def get_public_payment_link(
    reference: str,
    session: Session = Depends(get_session),
):
    """Consulta pública (sin autenticación) de un link de pago Factus Pay para el cliente final."""
    tenant, link = _find_tenant_and_link_by_reference(session, reference)
    if not tenant or not link:
        raise HTTPException(status_code=404, detail="Enlace de pago no encontrado o expirado.")

    dian_cfg = get_merged_module_settings("dian_invoicing", tenant.module_settings)
    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    env = str(dian_cfg.get("environment") or "sandbox")
    rail_info = evaluate_payment_rail(Decimal(str(link.amount)))
    return PublicPaymentLinkResponse(
        reference=link.reference,
        tenant_name=tenant.name,
        provider=link.provider,
        amount=float(link.amount),
        currency=link.currency,
        description=link.description,
        status=link.status,
        expires_at=ensure_utc(link.expires_at),
        paid_at=ensure_utc(link.paid_at) if link.paid_at else None,
        environment=env,
        qr_payload=link.qr_payload,
        qr_generated_at=ensure_utc(link.qr_generated_at) if link.qr_generated_at else None,
        payment_rail=rail_info["rail"],
        supports_qr=rail_info["supports_qr"],
        max_qr_amount=rail_info["max_qr_amount"],
        suggested_splits=rail_info["suggested_splits"],
        rail_message=rail_info["message"],
        bank_account_info=quotes_cfg.get("bank_account_info") or None,
    )


@router.post("/public/links/{reference}/generate-qr", response_model=PublicPaymentLinkResponse)
def generate_lazy_payment_qr(
    reference: str,
    session: Session = Depends(get_session),
):
    """
    Genera el QR de Factus Pay (Bre-B) BAJO DEMANDA (lazy) para no pagar $35 + IVA
    en cotizaciones o enlaces que nunca se abren. Es idempotente: si ya existe QR,
    reutiliza el mismo sin volver a generar.
    """
    tenant, link = _find_tenant_and_link_by_reference(session, reference)
    if not tenant or not link:
        raise HTTPException(status_code=404, detail="Enlace de pago no encontrado o expirado.")

    rail_info = evaluate_payment_rail(Decimal(str(link.amount)))
    if not rail_info["supports_qr"]:
        raise HTTPException(
            status_code=400,
            detail=rail_info["message"],
        )

    if link.status != "pending":
        raise HTTPException(status_code=400, detail="Este enlace ya no está pendiente de pago.")

    if not link.qr_payload:
        now = datetime.now(timezone.utc)
        link.qr_payload = f"BREB|FACTUS_PAY|{link.reference}|{float(link.amount):.2f}|COP"
        link.qr_generated_at = now
        session.add(link)
        session.commit()

    dian_cfg = get_merged_module_settings("dian_invoicing", tenant.module_settings)
    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    return PublicPaymentLinkResponse(
        reference=link.reference,
        tenant_name=tenant.name,
        provider=link.provider,
        amount=float(link.amount),
        currency=link.currency,
        description=link.description,
        status=link.status,
        expires_at=ensure_utc(link.expires_at),
        paid_at=ensure_utc(link.paid_at) if link.paid_at else None,
        environment=str(dian_cfg.get("environment") or "sandbox"),
        qr_payload=link.qr_payload,
        qr_generated_at=ensure_utc(link.qr_generated_at) if link.qr_generated_at else None,
        payment_rail=rail_info["rail"],
        supports_qr=rail_info["supports_qr"],
        max_qr_amount=rail_info["max_qr_amount"],
        suggested_splits=rail_info["suggested_splits"],
        rail_message=rail_info["message"],
        bank_account_info=quotes_cfg.get("bank_account_info") or None,
    )
