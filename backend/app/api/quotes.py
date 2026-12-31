"""
api/quotes.py — Endpoints para Cotizaciones y Presupuestos de Servicios / Productos.
Protegido por el guard modular require_module("quotes").
"""
from typing import List, Optional
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Response
from sqlmodel import Session, select
from sqlalchemy import text
from app.core.database import get_session
from app.core.tenant import ensure_tenant_schema_tables, get_tenant_by_api_key
from app.core.module_guard import require_module
from app.core.modules import get_merged_module_settings
from app.core.config import settings
from app.models.tenant import Tenant
from app.models.contact import Contact
from app.models.quote import Quote
from app.models.invoice import Invoice
from app.models.product import Product
from app.models.inventory_movement import InventoryMovement
from app.models.accounting_entry import AccountingEntry
from app.models.payment import Payment, PaymentLink
from app.services.factus_pay_service import build_factus_pay_link_data, compute_payment_status
from app.services.quote_pdf_service import render_quote_pdf
from app.schemas.quote import (
    QuoteCreate,
    QuoteUpdate,
    QuoteStatusUpdate,
    QuoteResponse,
    ConvertToInvoiceResponse,
    PublicQuoteApproveRequest,
    PublicQuoteApproveResponse,
    PublicQuoteResponse,
)
from app.services.dian_service import dian_service
from app.services.webhook_service import webhook_service

router = APIRouter()
QUOTES_GUARD = [Depends(require_module("quotes"))]


def _ensure_approval_token(quote: Quote, tenant_id: int) -> str:
    if not quote.approval_token:
        quote.approval_token = f"APR-{tenant_id}-{secrets.token_hex(8)}"
    return quote.approval_token


def _to_quote_response(quote: Quote, tenant_id: int, contact_name: Optional[str] = None) -> QuoteResponse:
    token = _ensure_approval_token(quote, tenant_id)
    resp = QuoteResponse.model_validate(quote.model_dump())
    resp.contact_name = contact_name
    resp.version = quote.version or 1
    resp.approval_token = token
    resp.approval_url = f"/aprobar/{token}"
    return resp


def _resolve_tenant_and_quote_by_token(session: Session, approval_token: str):
    match = re.match(r"^APR-(\d+)-([a-f0-9]+)$", approval_token.strip())
    if not match:
        return None, None
    tenant_id = int(match.group(1))
    tenant = session.get(Tenant, tenant_id)
    if not tenant or not tenant.is_active:
        return None, None
    ensure_tenant_schema_tables(tenant.schema_name, session)
    session.execute(text(f"SET search_path TO {tenant.schema_name}, public"))
    quote = session.exec(
        select(Quote).where(Quote.approval_token == approval_token.strip())
    ).first()
    return tenant, quote

def _calculate_totals(items: list, tax_rate: Decimal, discount: Decimal):
    """Calcula subtotales, impuestos y totales de una lista de ítems."""
    subtotal = Decimal("0.00")
    serialized_items = []
    
    for it in items:
        qty = Decimal(str(it.quantity if hasattr(it, 'quantity') else it.get('quantity', 1)))
        price = Decimal(str(it.unit_price if hasattr(it, 'unit_price') else it.get('unit_price', 0)))
        item_disc = Decimal(str(it.discount if hasattr(it, 'discount') else it.get('discount', 0)))
        
        item_subtotal = (qty * price) - item_disc
        if item_subtotal < 0:
            item_subtotal = Decimal("0.00")
            
        subtotal += item_subtotal
        
        serialized_items.append({
            "description": it.description if hasattr(it, 'description') else it.get('description', ''),
            "quantity": float(qty),
            "unit_price": float(price),
            "discount": float(item_disc),
            "subtotal": float(item_subtotal),
            "sku": it.sku if hasattr(it, 'sku') else it.get('sku'),
            "item_type": it.item_type if hasattr(it, 'item_type') else it.get('item_type', 'service')
        })
        
    tax = (subtotal - discount) * tax_rate
    if tax < 0:
        tax = Decimal("0.00")
    total = (subtotal - discount) + tax
    if total < 0:
        total = Decimal("0.00")
        
    return subtotal, tax, total, serialized_items


@router.post("", response_model=QuoteResponse, include_in_schema=False, dependencies=QUOTES_GUARD)
@router.post("/", response_model=QuoteResponse, dependencies=QUOTES_GUARD)
def create_quote(
    quote_in: QuoteCreate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Crea una nueva cotización formal en el esquema del tenant.
    Asigna un consecutivo único COT-XXXX.
    """
    contact_name = None
    if quote_in.contact_id:
        contact = session.get(Contact, quote_in.contact_id)
        if not contact:
            raise HTTPException(status_code=404, detail="El contacto especificado no existe.")
        contact_name = contact.name

    # Leer configuración personalizada del módulo de Cotizaciones
    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    fields_set = getattr(quote_in, "model_fields_set", set())
    eff_tax_rate = quote_in.tax_rate if "tax_rate" in fields_set else Decimal(str(quotes_cfg.get("default_tax_rate", quote_in.tax_rate)))
    eff_terms = quote_in.terms if "terms" in fields_set else (quotes_cfg.get("default_terms") or quote_in.terms)

    # Generar consecutivo correlativo (ej: COT-0001)
    quote_count = len(session.exec(select(Quote)).all()) + 1
    quote_number = f"COT-{quote_count:04d}"

    subtotal, tax, total, serialized_items = _calculate_totals(
        quote_in.items, eff_tax_rate, quote_in.discount
    )

    now = datetime.now(timezone.utc)
    valid_until = quote_in.valid_until
    if valid_until is not None and valid_until.tzinfo is None:
        valid_until = valid_until.replace(tzinfo=timezone.utc)
    elif valid_until is None:
        validity_days = int(quotes_cfg.get("default_validity_days", 15) or 15)
        valid_until = now + timedelta(days=validity_days)
    
    quote = Quote(
        quote_number=quote_number,
        contact_id=quote_in.contact_id,
        title=quote_in.title,
        status="draft",
        subtotal=subtotal,
        tax_rate=eff_tax_rate,
        tax=tax,
        discount=quote_in.discount,
        total=total,
        items=serialized_items,
        terms=eff_terms,
        notes=quote_in.notes,
        issued_at=now,
        valid_until=valid_until,
        updated_at=now,
        version=1,
        approval_token=f"APR-{tenant.id}-{secrets.token_hex(8)}",
    )

    session.add(quote)
    session.commit()

    return _to_quote_response(quote, tenant.id, contact_name)


@router.get("", response_model=List[QuoteResponse], include_in_schema=False, dependencies=QUOTES_GUARD)
@router.get("/", response_model=List[QuoteResponse], dependencies=QUOTES_GUARD)
def list_quotes(
    status: Optional[str] = Query(None, description="Filtrar por estado (draft, sent, approved, rejected, invoiced)"),
    search: Optional[str] = Query(None, description="Búsqueda por número o título"),
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Lista todas las cotizaciones del tenant con sus contactos relacionados.
    """
    statement = select(Quote)
    if status:
        statement = statement.where(Quote.status == status)
    
    quotes = session.exec(statement.order_by(Quote.id.desc())).all()
    
    # Pre-cargar contactos para resolución rápida de nombres
    contact_ids = [q.contact_id for q in quotes if q.contact_id]
    contacts_map = {}
    if contact_ids:
        contacts = session.exec(select(Contact).where(Contact.id.in_(contact_ids))).all()
        contacts_map = {c.id: c.name for c in contacts}

    results = []
    for q in quotes:
        if search:
            match_number = search.lower() in q.quote_number.lower()
            match_title = search.lower() in q.title.lower()
            c_name = contacts_map.get(q.contact_id, "")
            match_contact = search.lower() in c_name.lower()
            if not (match_number or match_title or match_contact):
                continue
                
        results.append(_to_quote_response(q, tenant.id, contacts_map.get(q.contact_id)))
        
    return results


@router.get("/{quote_id}", response_model=QuoteResponse, dependencies=QUOTES_GUARD)
def get_quote(
    quote_id: int,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """Obtiene los detalles completos de una cotización."""
    quote = session.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")
        
    contact_name = None
    if quote.contact_id:
        contact = session.get(Contact, quote.contact_id)
        if contact:
            contact_name = contact.name

    resp = QuoteResponse.model_validate(quote.model_dump())
    resp.contact_name = contact_name
    return resp


@router.put("/{quote_id}", response_model=QuoteResponse, dependencies=QUOTES_GUARD)
def update_quote(
    quote_id: int,
    quote_in: QuoteUpdate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Actualiza una cotización existente durante la negociación comercial:
    modifica ítems, cantidades, precios unitarios, vigencia, notas o términos.
    
    REGLA DE NEGOCIO: No se puede modificar una cotización que ya fue facturada (invoiced).
    """
    quote = session.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    if quote.status == "invoiced":
        raise HTTPException(
            status_code=400,
            detail="La cotización ya fue facturada electrónicamente ante la DIAN y no puede modificarse por motivos de trazabilidad contable."
        )

    # Actualizar contacto si cambió
    if quote_in.contact_id is not None:
        if quote_in.contact_id != quote.contact_id:
            contact = session.get(Contact, quote_in.contact_id)
            if not contact:
                raise HTTPException(status_code=404, detail="El contacto especificado no existe.")
            quote.contact_id = quote_in.contact_id

    if quote_in.title is not None:
        quote.title = quote_in.title
    if quote_in.terms is not None:
        quote.terms = quote_in.terms
    if quote_in.notes is not None:
        quote.notes = quote_in.notes
    if quote_in.valid_until is not None:
        val_until = quote_in.valid_until
        if val_until.tzinfo is None:
            val_until = val_until.replace(tzinfo=timezone.utc)
        quote.valid_until = val_until
    if quote_in.status is not None:
        if quote_in.status not in ["draft", "sent", "approved", "rejected"]:
            raise HTTPException(status_code=400, detail=f"Estado '{quote_in.status}' no válido.")
        quote.status = quote_in.status

    tax_rate = quote_in.tax_rate if quote_in.tax_rate is not None else quote.tax_rate
    discount = quote_in.discount if quote_in.discount is not None else quote.discount
    quote.tax_rate = tax_rate
    quote.discount = discount

    # Recalcular totales si se actualizaron los ítems o las tasas
    if quote_in.items is not None:
        subtotal, tax, total, serialized_items = _calculate_totals(
            quote_in.items, tax_rate, discount
        )
        quote.subtotal = subtotal
        quote.tax = tax
        quote.total = total
        quote.items = serialized_items
        quote.version = (quote.version or 1) + 1
    else:
        # Recalcular con los ítems existentes en caso de cambio de tasa o descuento
        subtotal, tax, total, _ = _calculate_totals(
            quote.items, tax_rate, discount
        )
        if quote_in.tax_rate is not None or quote_in.discount is not None:
            quote.version = (quote.version or 1) + 1
        quote.subtotal = subtotal
        quote.tax = tax
        quote.total = total

    _ensure_approval_token(quote, tenant.id)
    quote.updated_at = datetime.now(timezone.utc)

    session.add(quote)
    session.commit()

    contact_name = None
    if quote.contact_id:
        c = session.get(Contact, quote.contact_id)
        if c:
            contact_name = c.name

    return _to_quote_response(quote, tenant.id, contact_name)


@router.patch("/{quote_id}/status", response_model=QuoteResponse, dependencies=QUOTES_GUARD)
def update_quote_status(
    quote_id: int,
    status_in: QuoteStatusUpdate,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Cambio rápido de estado de la cotización (draft -> sent -> approved -> rejected).
    """
    quote = session.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    if quote.status == "invoiced":
        raise HTTPException(
            status_code=400,
            detail="La cotización ya fue facturada y no puede cambiar de estado."
        )

    if status_in.status not in ["draft", "sent", "approved", "rejected"]:
        raise HTTPException(status_code=400, detail=f"Estado '{status_in.status}' no válido.")

    quote.status = status_in.status
    quote.updated_at = datetime.now(timezone.utc)

    session.add(quote)
    session.commit()

    contact_name = None
    if quote.contact_id:
        c = session.get(Contact, quote.contact_id)
        if c:
            contact_name = c.name

    resp = QuoteResponse.model_validate(quote.model_dump())
    resp.contact_name = contact_name
    return resp


async def execute_convert_quote_to_invoice(
    quote_id: int,
    tenant: Tenant,
    session: Session,
    background_tasks: Optional[BackgroundTasks] = None,
    require_approved: bool = False,
) -> ConvertToInvoiceResponse:
    """
    Lógica compartida (REST + MCP) para convertir una cotización en Factura Electrónica DIAN.
    """
    # 1. Validar que la herramienta dian_invoicing esté activa para la empresa
    modules = tenant.enabled_modules or []
    if "dian_invoicing" not in modules:
        raise HTTPException(
            status_code=403,
            detail="Para emitir facturas electrónicas debe activar la herramienta 'Facturación Electrónica DIAN' en el Centro de Herramientas."
        )

    quote = session.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")

    if quote.status == "invoiced":
        raise HTTPException(
            status_code=400,
            detail=f"Esta cotización ya fue facturada previamente con el número {quote.invoice_number}."
        )

    if require_approved and quote.status != "approved":
        raise HTTPException(
            status_code=400,
            detail=(
                f"Solo se pueden facturar por MCP/API cotizaciones en estado 'approved' "
                f"(estado actual: '{quote.status}'). Aprueba la cotización primero."
            ),
        )

    # 2. Verificar contacto
    if not quote.contact_id:
        raise HTTPException(
            status_code=400,
            detail="La cotización debe tener un cliente/contacto asociado antes de ser facturada ante la DIAN."
        )
    contact = session.get(Contact, quote.contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="El cliente asociado a la cotización no existe.")

    # 3. Preparar ítems para Factus API V2 usando el prefijo configurado en module_settings
    dian_cfg = get_merged_module_settings("dian_invoicing", tenant.module_settings)
    prefix = (dian_cfg.get("prefix") or "SETT").strip() or "SETT"
    invoice_count = len(session.exec(select(Invoice)).all()) + 1
    invoice_number = f"{prefix}-{invoice_count:04d}"

    factus_items = []
    for item in quote.items:
        factus_items.append({
            "name": item.get("description", "Servicio Profesional"),
            "quantity": float(item.get("quantity", 1)),
            "unit_price": float(item.get("unit_price", 0)),
            "sku": item.get("sku")
        })

    # 4. Envío a la DIAN vía Factus API V2
    dian_response = await dian_service.send_invoice({
        "invoice_number": invoice_number,
        "subtotal": float(quote.subtotal),
        "tax": float(quote.tax),
        "total": float(quote.total),
        "items": factus_items,
        "customer": {
            "name": contact.name,
            "email": contact.email,
            "phone": contact.phone,
            "metadata": contact.metadata_ or {}
        }
    })

    official_number = dian_response.get("number") or invoice_number

    # 5. Calcular anticipos confirmados de la cotización y crear Factura
    now_inv = datetime.now(timezone.utc)
    due_date_inv = now_inv + timedelta(days=30)
    quote_advances = session.exec(
        select(Payment).where(
            Payment.quote_id == quote.id,
            Payment.status == "confirmed",
        )
    ).all()
    total_advances = sum(
        (Decimal(str(p.amount or 0)) for p in quote_advances),
        Decimal("0.00"),
    )
    applied_paid = min(Decimal(str(quote.total)), total_advances)
    inv_payment_status = compute_payment_status(
        Decimal(str(quote.total)), applied_paid, due_date_inv, now_inv
    )

    invoice = Invoice(
        tenant_id=tenant.id,
        contact_id=contact.id,
        invoice_number=official_number,
        cufe=dian_response.get("cufe"),
        subtotal=quote.subtotal,
        tax=quote.tax,
        total=quote.total,
        line_items=quote.items,
        dian_status=dian_response.get("status", "accepted"),
        dian_response=dian_response,
        issued_at=now_inv,
        dian_responded_at=now_inv,
        due_date=due_date_inv,
        amount_paid=applied_paid,
        payment_status=inv_payment_status,
    )
    session.add(invoice)
    session.flush()

    # Vincular anticipos existentes a la factura emitida
    for adv in quote_advances:
        adv.invoice_id = invoice.id
        session.add(adv)

    # 6. Automatización Contable si 'accounting' está activo (evitando duplicar anticipos ya asentados)
    if "accounting" in modules:
        remaining_to_book = Decimal(str(quote.total)) - total_advances
        if remaining_to_book > Decimal("0.00"):
            desc = (
                f"Saldo Factura {invoice.invoice_number} (Origen: {quote.quote_number}, anticipos previos descontados) - {contact.name}"
                if total_advances > Decimal("0.00")
                else f"Factura {invoice.invoice_number} (Origen: {quote.quote_number}) - {contact.name}"
            )
            entry = AccountingEntry(
                entry_type="income",
                amount=remaining_to_book,
                category="ventas",
                description=desc,
                reference_type="invoice",
                reference_id=invoice.id,
                entry_date=now_inv,
                created_at=now_inv
            )
            session.add(entry)

    # 7. Automatización de Stock si 'inventory' está activo y el ítem es producto físico (no servicio)
    if "inventory" in modules:
        for item in quote.items:
            sku = item.get("sku")
            if sku and item.get("item_type", "service") != "service":
                qty = int(item.get("quantity", 0))
                prod = session.exec(select(Product).where(Product.sku == sku)).first()
                if prod and (getattr(prod, "item_type", None) or "product") != "service":
                    now_mov = datetime.now(timezone.utc)
                    prod.current_stock -= qty
                    prod.updated_at = now_mov
                    session.add(prod)
                    mov = InventoryMovement(
                        product_id=prod.id,
                        movement_type="out",
                        quantity=qty,
                        unit_cost=prod.cost_price,
                        reference_type="invoice",
                        reference_id=invoice.id,
                        notes=f"Salida Factura {invoice.invoice_number} desde {quote.quote_number}",
                        created_at=now_mov
                    )
                    session.add(mov)

    # 8. Actualizar estado de la cotización
    quote.status = "invoiced"
    quote.invoice_id = invoice.id
    quote.invoice_number = official_number
    quote.updated_at = datetime.now(timezone.utc)
    session.add(quote)

    session.commit()

    # 9. Webhook en segundo plano si está configurado
    if tenant.webhook_url and background_tasks is not None:
        payload = {
            "event": "quote.converted_to_invoice",
            "quote_id": quote.id,
            "quote_number": quote.quote_number,
            "invoice_id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "total": float(invoice.total),
            "cufe": invoice.cufe
        }
        background_tasks.add_task(
            webhook_service.send_webhook,
            tenant.webhook_url,
            payload,
            tenant.webhook_secret
        )

    return ConvertToInvoiceResponse(
        quote_id=quote.id,
        quote_number=quote.quote_number,
        status="invoiced",
        invoice_id=invoice.id,
        invoice_number=official_number,
        total=invoice.total,
        cufe=invoice.cufe,
        message=f"Cotización {quote.quote_number} convertida exitosamente a Factura DIAN {official_number}."
    )


@router.post("/{quote_id}/convert-to-invoice", response_model=ConvertToInvoiceResponse, dependencies=QUOTES_GUARD)
async def convert_quote_to_invoice(
    quote_id: int,
    background_tasks: BackgroundTasks,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session)
):
    """
    Convierte una cotización aprobada directamente en Factura Electrónica DIAN.
    """
    return await execute_convert_quote_to_invoice(
        quote_id=quote_id,
        tenant=tenant,
        session=session,
        background_tasks=background_tasks,
        require_approved=False,
    )


@router.get("/{quote_id}/pdf", dependencies=QUOTES_GUARD)
def download_quote_pdf(
    quote_id: int,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Genera y descarga el PDF corporativo de la cotización."""
    quote = session.get(Quote, quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada.")
    contact_name = "Cliente"
    if quote.contact_id:
        contact = session.get(Contact, quote.contact_id)
        if contact:
            contact_name = contact.name
    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    pdf_bytes = render_quote_pdf(
        quote_data={
            "quote_number": quote.quote_number,
            "version": quote.version or 1,
            "title": quote.title,
            "contact_name": contact_name,
            "status": quote.status,
            "issued_at": quote.issued_at.isoformat() if quote.issued_at else "",
            "valid_until": quote.valid_until.isoformat() if quote.valid_until else "",
            "subtotal": float(quote.subtotal),
            "discount": float(quote.discount),
            "tax": float(quote.tax),
            "total": float(quote.total),
            "terms": quote.terms,
            "notes": quote.notes,
            "items": quote.items or [],
        },
        company_data={
            "name": tenant.name,
            "company_nit": quotes_cfg.get("company_nit", ""),
            "company_phone": quotes_cfg.get("company_phone", ""),
            "bank_account_info": quotes_cfg.get("bank_account_info", ""),
        },
    )
    filename = f"{quote.quote_number}-v{quote.version or 1}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/public/{approval_token}", response_model=PublicQuoteResponse)
def get_public_quote(
    approval_token: str,
    session: Session = Depends(get_session),
):
    """Consulta pública (sin login) de una cotización para /aprobar/:token."""
    tenant, quote = _resolve_tenant_and_quote_by_token(session, approval_token)
    if not tenant or not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada o enlace inválido.")

    contact_name = None
    if quote.contact_id:
        c = session.get(Contact, quote.contact_id)
        if c:
            contact_name = c.name

    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    active_link = session.exec(
        select(PaymentLink)
        .where(PaymentLink.quote_id == quote.id, PaymentLink.status == "pending")
        .order_by(PaymentLink.id.desc())
    ).first()

    return PublicQuoteResponse(
        quote_number=quote.quote_number,
        version=quote.version or 1,
        title=quote.title,
        status=quote.status,
        tenant_name=tenant.name,
        company_nit=quotes_cfg.get("company_nit") or None,
        company_phone=quotes_cfg.get("company_phone") or None,
        bank_account_info=quotes_cfg.get("bank_account_info") or None,
        contact_name=contact_name,
        subtotal=float(quote.subtotal),
        tax_rate=float(quote.tax_rate),
        tax=float(quote.tax),
        discount=float(quote.discount),
        total=float(quote.total),
        items=quote.items or [],
        terms=quote.terms,
        notes=quote.notes,
        issued_at=quote.issued_at,
        valid_until=quote.valid_until,
        approved_at=quote.approved_at,
        approved_by_name=quote.approved_by_name,
        pdf_url=f"/api/v1/quotes/public/{approval_token}/pdf",
        advance_payment_url=active_link.payment_url if active_link else None,
        advance_payment_reference=active_link.reference if active_link else None,
    )


@router.get("/public/{approval_token}/pdf")
def download_public_quote_pdf(
    approval_token: str,
    session: Session = Depends(get_session),
):
    """Descarga pública del PDF corporativo de la cotización."""
    tenant, quote = _resolve_tenant_and_quote_by_token(session, approval_token)
    if not tenant or not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada o enlace inválido.")
    contact_name = "Cliente"
    if quote.contact_id:
        c = session.get(Contact, quote.contact_id)
        if c:
            contact_name = c.name
    quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
    pdf_bytes = render_quote_pdf(
        quote_data={
            "quote_number": quote.quote_number,
            "version": quote.version or 1,
            "title": quote.title,
            "contact_name": contact_name,
            "status": quote.status,
            "issued_at": quote.issued_at.isoformat() if quote.issued_at else "",
            "valid_until": quote.valid_until.isoformat() if quote.valid_until else "",
            "subtotal": float(quote.subtotal),
            "discount": float(quote.discount),
            "tax": float(quote.tax),
            "total": float(quote.total),
            "terms": quote.terms,
            "notes": quote.notes,
            "items": quote.items or [],
        },
        company_data={
            "name": tenant.name,
            "company_nit": quotes_cfg.get("company_nit", ""),
            "company_phone": quotes_cfg.get("company_phone", ""),
            "bank_account_info": quotes_cfg.get("bank_account_info", ""),
        },
    )
    filename = f"{quote.quote_number}-v{quote.version or 1}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/public/{approval_token}/approve", response_model=PublicQuoteApproveResponse)
def approve_public_quote(
    approval_token: str,
    payload: PublicQuoteApproveRequest,
    session: Session = Depends(get_session),
):
    """Aprueba una cotización públicamente (idempotente) y opcionalmente genera link de anticipo 50%."""
    tenant, quote = _resolve_tenant_and_quote_by_token(session, approval_token)
    if not tenant or not quote:
        raise HTTPException(status_code=404, detail="Cotización no encontrada o enlace inválido.")
    if quote.status == "invoiced":
        raise HTTPException(status_code=400, detail="Esta cotización ya fue facturada.")

    now = datetime.now(timezone.utc)
    if quote.status != "approved":
        quote.status = "approved"
        quote.approved_at = now
        quote.approved_by_name = payload.approved_by_name.strip()
        quote.updated_at = now
        session.add(quote)
        session.flush()

    payment_ref = None
    payment_url = None
    advance_amount = None

    if payload.generate_advance_link and float(quote.total) > 0:
        existing_link = session.exec(
            select(PaymentLink)
            .where(PaymentLink.quote_id == quote.id, PaymentLink.status == "pending")
            .order_by(PaymentLink.id.desc())
        ).first()
        if existing_link:
            payment_ref = existing_link.reference
            payment_url = existing_link.payment_url
            advance_amount = float(existing_link.amount)
        else:
            adv_dec = (Decimal(str(quote.total)) * Decimal(str(payload.advance_percentage)) / Decimal("100")).quantize(Decimal("0.01"))
            dian_cfg = get_merged_module_settings("dian_invoicing", tenant.module_settings)
            link_data = build_factus_pay_link_data(
                tenant_id=tenant.id,
                doc_code=quote.quote_number,
                amount=adv_dec,
                description=f"Anticipo {payload.advance_percentage}% {quote.quote_number} - {quote.title}",
                dian_settings=dian_cfg,
                app_domain=settings.APP_DOMAIN,
                expires_in_hours=72,
                now=now,
            )
            new_link = PaymentLink(
                reference=link_data["reference"],
                provider="factus_pay",
                contact_id=quote.contact_id,
                quote_id=quote.id,
                amount=adv_dec,
                currency="COP",
                description=link_data["description"],
                payment_url=link_data["payment_url"],
                status="pending",
                expires_at=link_data["expires_at"],
                created_at=now,
            )
            session.add(new_link)
            payment_ref = new_link.reference
            payment_url = new_link.payment_url
            advance_amount = float(adv_dec)

    session.commit()
    return PublicQuoteApproveResponse(
        quote_number=quote.quote_number,
        version=quote.version or 1,
        status=quote.status,
        approved_by_name=quote.approved_by_name or payload.approved_by_name.strip(),
        approved_at=quote.approved_at or now,
        payment_reference=payment_ref,
        payment_url=payment_url,
        advance_amount=advance_amount,
    )
