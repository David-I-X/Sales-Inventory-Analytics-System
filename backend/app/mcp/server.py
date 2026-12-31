"""
server.py — Servidor MCP nativo de Vertical (`app.mcp("/mcp", auth=...)`).

Expone 12 herramientas de alto nivel orientadas a negocio para que cualquier empresa
conecte sus agentes IA o automatizaciones (Claude, Cursor, ChatGPT, n8n) usando
su API Key (`sk_live_...`) sobre Streamable HTTP stateless.
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from sqlmodel import select

from app.api.accounting import _collect_accountant_pack
from app.api.quotes import execute_convert_quote_to_invoice
from app.core.config import settings
from app.core.mcp_auth import VerticalApiKeyVerifier, tenant_mcp_session
from app.core.modules import get_merged_module_settings
from app.models.contact import Contact
from app.models.fiscal_document import (
    CreditNote,
    PayrollDocument,
    ReceivedInvoice,
    SupportDocument,
)
from app.models.invoice import Invoice
from app.models.payment import PaymentLink
from app.models.product import Product
from app.models.quote import Quote
from app.services.ai_ops_service import parse_quote_request_to_items
from app.services.dunning_service import evaluate_action_center
from app.services.factus_pay_service import (
    ensure_utc,
    evaluate_payment_rail,
    factus_pay_service,
)
from app.services.fiscal_v2_service import build_simulated_ubl_xml


def _public_base_url() -> str:
    return settings.get_public_base_url()


def mount_vertical_mcp(app: FastAPI):
    """
    Crea y monta el servidor MCP nativo de FastAPI en `/mcp` antes del catch-all SPA.
    """
    mcp = app.mcp(
        "/mcp",
        name="Vertical ERP Colombia",
        instructions=(
            "Eres un asistente conectado a Vertical (ERP modular colombiano: WhatsApp & IA, "
            "Cotizaciones, Cartera Factus Pay con QR lazy, Facturación Electrónica DIAN, "
            "Fiscal V2 y Puente Contador). Todos los montos están en COP. Nunca asumas "
            "permisos de módulos desactivados y verifica siempre antes de emitir una factura DIAN."
        ),
        auth=VerticalApiKeyVerifier(),
    )

    # ─── Nivel 1: Lectura Segura (8 herramientas) ────────────────────────────

    @mcp.tool
    def get_company_overview() -> Dict[str, Any]:
        """Obtiene el resumen ejecutivo de hoy: módulos activos, plata en juego, cartera vencida y estado fiscal."""
        with tenant_mcp_session() as (tenant, session):
            now = datetime.now(timezone.utc)
            contacts = session.exec(select(Contact)).all()
            contacts_map = {
                c.id: {"name": c.name, "phone": c.phone}
                for c in contacts
                if c.id is not None
            }
            invoices = session.exec(select(Invoice)).all()
            quotes = session.exec(select(Quote)).all()
            action_center = evaluate_action_center(
                invoices=invoices,
                quotes=quotes,
                contacts_map=contacts_map,
                now=now,
                app_base_url=_public_base_url(),
                company_name=tenant.name or "la empresa",
            )
            return {
                "tenant_id": tenant.id,
                "tenant_name": tenant.name,
                "plan": tenant.plan,
                "enabled_modules": list(tenant.enabled_modules or []),
                "counts": {
                    "contacts": len(contacts),
                    "quotes": len(quotes),
                    "invoices": len(invoices),
                },
                "action_center": action_center,
            }

    @mcp.tool
    def search_contacts(
        query: str = "",
        funnel_stage: Optional[str] = None,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """Busca clientes o prospectos en el CRM por nombre, teléfono, correo o etapa del embudo."""
        safe_limit = max(1, min(int(limit or 20), 100))
        needle = (query or "").strip().lower()
        with tenant_mcp_session() as (_tenant, session):
            stmt = select(Contact)
            if funnel_stage:
                stmt = stmt.where(Contact.funnel_stage == funnel_stage.strip().lower())
            rows = session.exec(stmt.order_by(Contact.updated_at.desc())).all()
            matched: List[Dict[str, Any]] = []
            for c in rows:
                haystack = f"{c.name or ''} {c.phone or ''} {c.email or ''}".lower()
                if needle and needle not in haystack:
                    continue
                meta = c.metadata_ or {}
                matched.append(
                    {
                        "id": c.id,
                        "name": c.name,
                        "phone": c.phone,
                        "email": c.email,
                        "nit": meta.get("nit") or meta.get("identification"),
                        "funnel_stage": c.funnel_stage,
                        "lead_score": float(c.lead_score or 0),
                    }
                )
                if len(matched) >= safe_limit:
                    break
            return {"count": len(matched), "contacts": matched}

    @mcp.tool
    def search_catalog(
        query: str = "",
        item_type: Optional[str] = None,
        limit: int = 25,
    ) -> Dict[str, Any]:
        """Busca productos o servicios activos del catálogo con SKU, precio COP y stock."""
        safe_limit = max(1, min(int(limit or 25), 100))
        needle = (query or "").strip().lower()
        with tenant_mcp_session() as (_tenant, session):
            rows = session.exec(select(Product).where(Product.is_active == True)).all()
            matched: List[Dict[str, Any]] = []
            for p in rows:
                p_type = getattr(p, "item_type", "product") or "product"
                if item_type and p_type != item_type.strip().lower():
                    continue
                haystack = f"{p.sku or ''} {p.name or ''} {p.category or ''}".lower()
                if needle and needle not in haystack:
                    continue
                matched.append(
                    {
                        "id": p.id,
                        "sku": p.sku,
                        "name": p.name,
                        "item_type": p_type,
                        "unit_measure": p.unit_measure,
                        "sale_price_cop": float(p.sale_price or 0),
                        "current_stock": int(p.current_stock or 0),
                    }
                )
                if len(matched) >= safe_limit:
                    break
            return {"count": len(matched), "items": matched}

    @mcp.tool
    def list_quotes(
        status: Optional[str] = None,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """Lista cotizaciones con número, cliente, total COP, estado y URL pública de aprobación."""
        safe_limit = max(1, min(int(limit or 20), 100))
        base_url = _public_base_url()
        with tenant_mcp_session(required_module="quotes") as (_tenant, session):
            stmt = select(Quote)
            if status:
                stmt = stmt.where(Quote.status == status.strip().lower())
            rows = session.exec(stmt.order_by(Quote.issued_at.desc()).limit(safe_limit)).all()
            contacts = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
            items = []
            for q in rows:
                approval_url = (
                    f"{base_url}/q/{q.approval_token}"
                    if base_url and q.approval_token
                    else (f"/q/{q.approval_token}" if q.approval_token else None)
                )
                items.append(
                    {
                        "id": q.id,
                        "quote_number": q.quote_number,
                        "title": q.title,
                        "status": q.status,
                        "contact_id": q.contact_id,
                        "contact_name": contacts.get(q.contact_id) if q.contact_id else None,
                        "total_cop": float(q.total or 0),
                        "invoice_number": q.invoice_number,
                        "approval_url": approval_url,
                        "issued_at": ensure_utc(q.issued_at).isoformat() if q.issued_at else None,
                    }
                )
            return {"count": len(items), "quotes": items}

    @mcp.tool
    def get_receivables_summary() -> Dict[str, Any]:
        """Consulta el saldo pendiente por cobrar, facturas vencidas y links Factus Pay activos."""
        with tenant_mcp_session() as (_tenant, session):
            now = datetime.now(timezone.utc)
            invoices = session.exec(select(Invoice)).all()
            total_pending = Decimal("0.00")
            overdue_total = Decimal("0.00")
            overdue_count = 0
            for inv in invoices:
                if str(inv.payment_status or "").lower() == "paid":
                    continue
                base = inv.net_receivable if inv.net_receivable is not None else inv.total
                paid = inv.amount_paid or Decimal("0.00")
                bal = max(Decimal("0.00"), Decimal(str(base or 0)) - Decimal(str(paid)))
                if bal <= Decimal("0.00"):
                    continue
                total_pending += bal
                due = ensure_utc(inv.due_date) if inv.due_date else None
                if due and due < now:
                    overdue_total += bal
                    overdue_count += 1

            pending_links = session.exec(
                select(PaymentLink).where(PaymentLink.status == "pending")
            ).all()
            return {
                "total_pending_cop": float(total_pending),
                "overdue_cop": float(overdue_total),
                "overdue_count": overdue_count,
                "pending_payment_links_count": len(pending_links),
                "pending_payment_links": [
                    {
                        "id": lnk.id,
                        "reference": lnk.reference,
                        "amount_cop": float(lnk.amount or 0),
                        "description": lnk.description,
                        "payment_url": lnk.payment_url,
                        "qr_generated": bool(lnk.qr_payload),
                    }
                    for lnk in pending_links[:15]
                ],
            }

    @mcp.tool
    def list_invoices(
        limit: int = 20,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Lista facturas electrónicas DIAN emitidas con CUFE, estado DIAN, estado de pago y total COP."""
        safe_limit = max(1, min(int(limit or 20), 100))
        with tenant_mcp_session(required_module="dian_invoicing") as (_tenant, session):
            stmt = select(Invoice)
            if status:
                stmt = stmt.where(Invoice.payment_status == status.strip().lower())
            rows = session.exec(stmt.order_by(Invoice.issued_at.desc()).limit(safe_limit)).all()
            contacts = {c.id: c.name for c in session.exec(select(Contact)).all() if c.id is not None}
            return {
                "count": len(rows),
                "invoices": [
                    {
                        "id": inv.id,
                        "invoice_number": inv.invoice_number,
                        "contact_id": inv.contact_id,
                        "contact_name": contacts.get(inv.contact_id) if inv.contact_id else None,
                        "cufe": inv.cufe,
                        "dian_status": inv.dian_status,
                        "payment_status": inv.payment_status,
                        "total_cop": float(inv.total or 0),
                        "issued_at": ensure_utc(inv.issued_at).isoformat() if inv.issued_at else None,
                    }
                    for inv in rows
                ],
            }

    @mcp.tool
    def get_invoice_xml(invoice_id: int) -> Dict[str, Any]:
        """Obtiene el XML UBL 2.1 de una factura electrónica DIAN perteneciente a esta empresa."""
        with tenant_mcp_session(required_module="dian_invoicing") as (_tenant, session):
            invoice = session.get(Invoice, int(invoice_id))
            if not invoice:
                return {"error": f"Factura #{invoice_id} no encontrada."}
            contact = session.get(Contact, invoice.contact_id) if invoice.contact_id else None
            xml_text = build_simulated_ubl_xml(
                invoice_number=invoice.invoice_number,
                cufe=invoice.cufe,
                total=Decimal(str(invoice.total or 0)),
                issued_at=invoice.issued_at or datetime.now(timezone.utc),
                customer_name=contact.name if contact else "Consumidor Final",
            )
            return {
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "cufe": invoice.cufe,
                "xml_ubl": xml_text,
            }

    @mcp.tool
    def get_fiscal_and_accounting_summary(month: Optional[str] = None) -> Dict[str, Any]:
        """Retorna el resumen fiscal Factus V2 (NC, DSE, RADIAN, Nómina) y el Paquete Contador PUC del mes."""
        target_month = (month or datetime.now(timezone.utc).strftime("%Y-%m")).strip()
        with tenant_mcp_session() as (tenant, session):
            enabled = set(tenant.enabled_modules or [])
            result: Dict[str, Any] = {
                "tenant_name": tenant.name,
                "month": target_month,
            }
            if "dian_invoicing" in enabled:
                cns = session.exec(select(CreditNote)).all()
                dses = session.exec(select(SupportDocument)).all()
                recs = session.exec(select(ReceivedInvoice)).all()
                payrolls = session.exec(select(PayrollDocument)).all()
                result["fiscal_v2"] = {
                    "credit_notes": len(cns),
                    "support_documents": len(dses),
                    "radian_received": len(recs),
                    "payroll_documents": len(payrolls),
                }
            if "accounting" in enabled:
                pack = _collect_accountant_pack(session, tenant, target_month)
                result["accountant_pack_summary"] = pack["summary"]
            return result

    # ─── Nivel 2: Operación Controlada (4 herramientas) ──────────────────────

    @mcp.tool
    def create_contact(
        name: str,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        nit: Optional[str] = None,
        funnel_stage: str = "lead",
    ) -> Dict[str, Any]:
        """Crea un cliente o prospecto nuevo en el CRM de esta empresa."""
        clean_name = (name or "").strip()
        if not clean_name:
            return {"error": "El nombre del contacto es obligatorio."}
        clean_phone = (phone or "").strip() or None
        clean_email = (email or "").strip() or None
        clean_stage = (funnel_stage or "lead").strip().lower()
        if clean_stage not in ("new", "lead", "customer", "inactive"):
            clean_stage = "lead"

        with tenant_mcp_session() as (_tenant, session):
            if clean_phone:
                existing = session.exec(
                    select(Contact).where(Contact.phone == clean_phone)
                ).first()
                if existing:
                    return {
                        "status": "already_exists",
                        "contact": {
                            "id": existing.id,
                            "name": existing.name,
                            "phone": existing.phone,
                            "email": existing.email,
                        },
                    }
            meta: Dict[str, Any] = {}
            if nit:
                meta["nit"] = nit.strip()
            contact = Contact(
                name=clean_name,
                phone=clean_phone,
                email=clean_email,
                funnel_stage=clean_stage,
                metadata_=meta,
            )
            session.add(contact)
            session.flush()
            response = {
                "status": "created",
                "contact": {
                    "id": contact.id,
                    "name": contact.name,
                    "phone": contact.phone,
                    "email": contact.email,
                    "nit": meta.get("nit"),
                    "funnel_stage": contact.funnel_stage,
                },
            }
            session.commit()
            return response

    @mcp.tool
    def create_quote_from_text(
        request_text: str,
        contact_id: Optional[int] = None,
        title: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Crea un borrador de cotización desde texto libre emparejando ítems contra el catálogo
        real con `rapidfuzz` local ($ 0 en IA) y genera un enlace público de aprobación.
        """
        transcript = (request_text or "").strip()
        if not transcript:
            return {"error": "request_text no puede estar vacío."}

        with tenant_mcp_session(required_module="quotes") as (tenant, session):
            products = session.exec(select(Product).where(Product.is_active == True)).all()
            catalog_items = [
                {
                    "id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "sale_price": float(p.sale_price or 0),
                    "unit_measure": p.unit_measure,
                    "item_type": getattr(p, "item_type", "product"),
                }
                for p in products
            ]
            quotes_cfg = get_merged_module_settings("quotes", tenant.module_settings)
            tax_rate = float(quotes_cfg.get("default_tax_rate", 0.19))
            parsed = parse_quote_request_to_items(transcript, catalog_items, tax_rate=tax_rate)

            existing_count = len(session.exec(select(Quote)).all())
            quote_number = f"COT-{existing_count + 1:04d}"
            validity_days = int(quotes_cfg.get("default_validity_days", 15))
            now = datetime.now(timezone.utc)
            approval_token = f"APR-{tenant.id}-{uuid.uuid4().hex[:16]}"
            quote_items = [
                {
                    "description": item["description"],
                    "quantity": item["quantity"],
                    "unit_price": item["unit_price"],
                    "unit_measure": item["unit_measure"],
                    "total": item["total"],
                    "sku": item.get("sku"),
                    "product_id": item.get("product_id"),
                    "item_type": item.get("item_type", "product"),
                }
                for item in parsed["items"]
            ]

            quote = Quote(
                quote_number=quote_number,
                contact_id=contact_id,
                title=(title or f"Borrador MCP — {transcript[:48]}").strip(),
                status="draft",
                subtotal=Decimal(str(parsed["subtotal"])),
                tax_rate=Decimal(str(round(tax_rate, 2))),
                tax=Decimal(str(parsed["tax"])),
                discount=Decimal("0.00"),
                total=Decimal(str(parsed["total"])),
                items=quote_items,
                terms=str(quotes_cfg.get("default_terms") or "Validez de la oferta: 15 días."),
                notes=f"Generado vía MCP: {transcript[:280]}",
                issued_at=now,
                valid_until=now + timedelta(days=validity_days),
                updated_at=now,
                version=1,
                approval_token=approval_token,
            )
            session.add(quote)
            session.flush()
            base_url = _public_base_url()
            response = {
                "quote_id": quote.id,
                "quote_number": quote.quote_number,
                "status": quote.status,
                "subtotal_cop": float(quote.subtotal),
                "tax_cop": float(quote.tax),
                "total_cop": float(quote.total),
                "items": quote_items,
                "approval_token": approval_token,
                "approval_url": f"{base_url}/q/{approval_token}" if base_url else f"/q/{approval_token}",
                "engine_mode": "rapidfuzz_local_zero_cost",
            }
            session.commit()
            return response

    @mcp.tool
    def create_payment_link(
        amount: float,
        description: str,
        contact_id: Optional[int] = None,
        quote_id: Optional[int] = None,
        invoice_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Crea un enlace de cobro Factus Pay con QR lazy (NO genera QR ni cobra $ 35 + IVA
        hasta que el cliente final abra el enlace).
        """
        amt = Decimal(str(amount)).quantize(Decimal("0.01"))
        with tenant_mcp_session() as (tenant, session):
            try:
                link_data = factus_pay_service.create_payment_link(
                    tenant_id=tenant.id,
                    module_settings=tenant.module_settings,
                    doc_code=f"MCP-{uuid.uuid4().hex[:6].upper()}",
                    amount=amt,
                    description=(description or "Pago en línea Vertical").strip(),
                )
            except ValueError as exc:
                return {"error": str(exc)}

            rail = evaluate_payment_rail(amt)
            link = PaymentLink(
                reference=link_data["reference"],
                provider=link_data["provider"],
                contact_id=contact_id,
                quote_id=quote_id,
                invoice_id=invoice_id,
                amount=link_data["amount"],
                currency=link_data["currency"],
                description=link_data["description"],
                payment_url=link_data["payment_url"],
                status="pending",
                expires_at=link_data["expires_at"],
            )
            session.add(link)
            session.flush()
            response = {
                "link_id": link.id,
                "reference": link.reference,
                "amount_cop": float(link.amount),
                "payment_url": link.payment_url,
                "status": link.status,
                "qr_generated": False,
                "payment_rail": rail["rail"],
                "rail_message": rail["message"],
            }
            session.commit()
            return response

    @mcp.tool
    async def issue_dian_invoice_from_quote(quote_id: int) -> Dict[str, Any]:
        """
        Emite una Factura Electrónica DIAN (Factus V2) a partir de una cotización APROBADA.
        Rechaza cotizaciones que no estén en estado 'approved' o que ya hayan sido facturadas.
        """
        with tenant_mcp_session(required_modules=["quotes", "dian_invoicing"]) as (tenant, session):
            try:
                res = await execute_convert_quote_to_invoice(
                    quote_id=int(quote_id),
                    tenant=tenant,
                    session=session,
                    background_tasks=None,
                    require_approved=True,
                )
                return {
                    "quote_id": res.quote_id,
                    "quote_number": res.quote_number,
                    "status": res.status,
                    "invoice_id": res.invoice_id,
                    "invoice_number": res.invoice_number,
                    "total_cop": float(res.total),
                    "cufe": res.cufe,
                    "message": res.message,
                }
            except HTTPException as exc:
                return {"error": exc.detail, "status_code": exc.status_code}

    return mcp
