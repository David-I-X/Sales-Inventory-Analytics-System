"""
crm.py — API de CRM WhatsApp Cloud API (Modo Coexistencia), IA Operativa,
Borradores de Cotización, Lectura de Comprobantes, Cobranza Automática y Centro de Acciones.
"""
import base64
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine, get_session
from app.core.module_guard import require_module
from app.core.modules import get_merged_module_settings
from app.core.tenant import (
    ensure_tenant_schema_tables,
    get_tenant_by_api_key,
    get_tenant_by_api_key_sync,
)
from app.models.accounting_entry import AccountingEntry
from app.models.ai_usage import AiUsageLog
from app.models.contact import Contact
from app.models.invoice import Invoice
from app.models.payment import PaymentLink
from app.models.product import Product
from app.models.quote import Quote
from app.models.tenant import Tenant
from app.models.whatsapp_message import WhatsAppMessageRecord
from app.services.ai_ops_service import (
    compute_media_hash,
    evaluate_monthly_quota,
    extract_receipt_from_image_bytes,
    parse_quote_request_to_items,
    parse_receipt_text,
    transcribe_audio_bytes,
)
from app.services.dunning_service import (
    build_dunning_whatsapp_message,
    evaluate_action_center,
)
from app.services.factus_pay_service import factus_pay_service
from app.services.nlp_service import nlp_service
from app.services.whatsapp_service import (
    build_wa_me_url,
    ensure_utc,
    is_ai_paused_for_contact,
    normalize_co_phone,
    parse_meta_webhook_events,
    send_meta_text_message,
    verify_meta_signature,
)

router = APIRouter()

AI_OPS_ALLOWED_MODULES = {"crm_whatsapp", "quotes", "dian_invoicing", "accounting"}


def _require_ai_ops_access(tenant: Tenant) -> None:
    enabled = set(tenant.enabled_modules or [])
    if not (enabled & AI_OPS_ALLOWED_MODULES):
        raise HTTPException(
            status_code=403,
            detail=(
                "Active 'CRM WhatsApp', 'Cotizaciones', 'Facturación DIAN' o 'Contabilidad' "
                "en Módulos para usar IA Operativa y Centro de Acciones."
            ),
        )


def _get_app_base_url() -> str:
    domain = (settings.APP_DOMAIN or "").strip()
    if domain and not domain.startswith(":"):
        return f"https://{domain}"
    return ""


def _resolve_tenant_for_webhook(
    session: Session,
    phone_number_id: str,
    api_key: Optional[str],
) -> Optional[Tenant]:
    pid = (phone_number_id or "").strip()
    if pid:
        tenants = session.exec(select(Tenant).where(Tenant.is_active == True)).all()
        for t in tenants:
            wa_cfg = get_merged_module_settings("crm_whatsapp", t.module_settings)
            if str(wa_cfg.get("whatsapp_phone_number_id") or "").strip() == pid:
                ensure_tenant_schema_tables(t.schema_name, session)
                session.execute(text(f"SET search_path TO {t.schema_name}, public"))
                return t
    if api_key:
        try:
            return get_tenant_by_api_key_sync(api_key, session)
        except HTTPException:
            return None
    return None


def _upsert_contact_by_phone(
    session: Session,
    phone_number: str,
    contact_name: Optional[str] = None,
) -> Contact:
    normalized = normalize_co_phone(phone_number) or phone_number
    candidates = {phone_number, normalized}
    if normalized.startswith("57") and len(normalized) == 12:
        candidates.add(normalized[2:])
        candidates.add(f"+{normalized}")

    contacts = session.exec(select(Contact)).all()
    for c in contacts:
        if c.phone and (c.phone in candidates or normalize_co_phone(c.phone) == normalized):
            if contact_name and c.name.startswith("Unknown"):
                c.name = contact_name
            return c

    contact = Contact(
        name=contact_name or f"WhatsApp {phone_number}",
        phone=phone_number,
        whatsapp_id=normalized or phone_number,
        funnel_stage="new",
    )
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


async def _process_webhook_event(event: Dict[str, Any], api_key: Optional[str]) -> None:
    """Procesa un evento inbound o eco de Coexistencia en background."""
    with Session(engine) as session:
        try:
            tenant = _resolve_tenant_for_webhook(
                session=session,
                phone_number_id=event.get("phone_number_id", ""),
                api_key=api_key,
            )
            if not tenant:
                return

            wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)
            coexistence_enabled = bool(wa_cfg.get("coexistence_enabled", True))
            pause_minutes = max(1, int(wa_cfg.get("coexistence_pause_minutes") or 30))

            phone_number = event["phone_number"]
            body_text = event.get("body") or ""
            event_type = event.get("event_type", "inbound")
            now = datetime.now(timezone.utc)

            contact = _upsert_contact_by_phone(
                session=session,
                phone_number=phone_number,
                contact_name=event.get("contact_name"),
            )

            if event_type == "coexistence_echo":
                msg_rec = WhatsAppMessageRecord(
                    contact_id=contact.id,
                    phone_number=phone_number,
                    direction="outbound",
                    sender_type="human_phone",
                    message_type=event.get("message_type") or "text",
                    body=body_text,
                    media_url=event.get("media_url"),
                    meta_message_id=event.get("meta_message_id"),
                    delivery_mode="meta_cloud",
                    status="echo",
                    created_at=now,
                )
                session.add(msg_rec)
                if coexistence_enabled:
                    contact.ai_paused_until = now + timedelta(minutes=pause_minutes)
                contact.updated_at = now
                session.add(contact)
                session.commit()
                return

            # Evento entrante de cliente
            intent, confidence = nlp_service.classify_intent(body_text)
            msg_rec = WhatsAppMessageRecord(
                contact_id=contact.id,
                phone_number=phone_number,
                direction="inbound",
                sender_type="customer",
                message_type=event.get("message_type") or "text",
                body=body_text,
                media_url=event.get("media_url"),
                meta_message_id=event.get("meta_message_id"),
                intent=intent,
                confidence=float(confidence),
                delivery_mode="meta_cloud",
                status="received",
                created_at=now,
            )
            session.add(msg_rec)

            if intent == "sales_inquiry":
                contact.funnel_stage = "lead"
                contact.lead_score = float(contact.lead_score or 0) + 10.0
            elif intent == "invoice_request":
                contact.funnel_stage = "customer"

            ai_paused = is_ai_paused_for_contact(contact.ai_paused_until, now)
            contact.updated_at = now
            session.add(contact)
            session.commit()

            # Reenviar al webhook del cliente externo si está configurado
            if tenant.webhook_url:
                payload = {
                    "event": "whatsapp.message_received",
                    "contact_id": contact.id,
                    "phone": contact.phone,
                    "text": body_text,
                    "intent": intent,
                    "confidence": float(confidence),
                    "ai_paused": ai_paused,
                }
                async with httpx.AsyncClient(timeout=5.0) as client:
                    await client.post(tenant.webhook_url, json=payload)
        except Exception as exc:
            print(f"Background WhatsApp webhook error: {exc}")


# ─── Schemas ─────────────────────────────────────────────────────────────────

class WhatsAppMessage(BaseModel):
    contact_id: int
    text: str
    pause_ai: bool = True


class PauseAiRequest(BaseModel):
    paused: bool
    minutes: int = 30


class SimulateInboundRequest(BaseModel):
    text: str
    sender_type: str = "customer"  # customer | human_phone


class DraftQuoteAiRequest(BaseModel):
    contact_id: Optional[int] = None
    text: Optional[str] = None
    audio_base64: Optional[str] = None
    audio_mime_type: str = "audio/ogg"
    title: Optional[str] = None
    create_quote: bool = False


class ParseReceiptAiRequest(BaseModel):
    text: Optional[str] = None
    image_base64: Optional[str] = None
    image_mime_type: str = "image/jpeg"
    mode: str = "payment_proof"  # payment_proof | expense
    supplier_name: Optional[str] = None
    category: str = "Gastos Operativos"
    auto_create_expense: bool = False


def _get_monthly_ai_usage_summary(session: Session, tenant: Tenant) -> Dict[str, Any]:
    wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)
    monthly_limit = int(wa_cfg.get("ai_monthly_api_quota", 50))
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    logs = session.exec(select(AiUsageLog)).all()
    used_external = 0
    estimated_cost = 0.0
    for log in logs:
        created = ensure_utc(log.created_at)
        if created and created >= month_start and str(log.provider or "").startswith("gemini"):
            used_external += 1
            estimated_cost += float(log.estimated_cost_usd or 0.0)
    quota = evaluate_monthly_quota(used_external, monthly_limit)
    return {
        "provider": settings.GEMINI_MODEL,
        "gemini_configured": bool((settings.GEMINI_API_KEY or "").strip()),
        "used_this_month": quota["used"],
        "monthly_limit": quota["limit"],
        "remaining": quota["remaining"],
        "allowed": quota["allowed"],
        "estimated_cost_usd": round(estimated_cost, 6),
    }


def _find_cached_media_text(
    session: Session,
    media_hash: str,
    operation: str,
) -> Optional[str]:
    rec = session.exec(
        select(AiUsageLog)
        .where(
            AiUsageLog.media_hash == media_hash,
            AiUsageLog.operation == operation,
        )
        .order_by(AiUsageLog.created_at.desc())
    ).first()
    if rec and rec.cached_text:
        return rec.cached_text
    return None


class SendDunningRequest(BaseModel):
    force: bool = False
    custom_message: Optional[str] = None


# ─── Webhook Meta Cloud API (Público, protegido por HMAC-SHA256) ────────────

@router.get("/whatsapp/webhook")
async def verify_webhook(request: Request):
    """Endpoint para que Meta (WhatsApp) verifique el Webhook."""
    expected_token = settings.META_VERIFY_TOKEN.strip()
    if not expected_token:
        raise HTTPException(status_code=503, detail="META_VERIFY_TOKEN no configurado")

    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == expected_token:
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Invalid verification token")


@router.post("/whatsapp/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Recibe mensajes entrantes y ecos de Coexistencia desde Meta Graph API.
    Valida X-Hub-Signature-256 si META_APP_SECRET está configurado.
    """
    raw_body = await request.body()
    if settings.META_APP_SECRET.strip():
        sig = request.headers.get("x-hub-signature-256")
        if not verify_meta_signature(raw_body, sig, settings.META_APP_SECRET):
            raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256")

    if not raw_body:
        return {"status": "ok", "events_queued": 0}

    try:
        data = await request.json()
    except Exception:
        return {"status": "ok", "events_queued": 0}

    events = parse_meta_webhook_events(data)
    api_key = request.headers.get("x-api-key")
    for ev in events:
        background_tasks.add_task(_process_webhook_event, ev, api_key)

    return {"status": "ok", "events_queued": len(events)}


# ─── Envío y Bandeja Omnicanal WhatsApp (Coexistencia) ───────────────────────

@router.post("/whatsapp/send")
async def send_whatsapp(
    msg_in: WhatsAppMessage,
    tenant: Tenant = Depends(require_module("crm_whatsapp")),
    session: Session = Depends(get_session),
):
    """
    Envía un mensaje saliente por Meta WhatsApp Cloud API (o modo sandbox seguro si faltan credenciales)
    y persiste el historial en whatsapp_messages.
    """
    contact = session.get(Contact, msg_in.contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)
    result = await send_meta_text_message(
        phone_number_id=str(wa_cfg.get("whatsapp_phone_number_id") or ""),
        access_token=str(wa_cfg.get("whatsapp_access_token") or ""),
        to_phone=contact.phone or "",
        text=msg_in.text,
        graph_version=settings.META_GRAPH_API_VERSION,
    )

    now = datetime.now(timezone.utc)
    rec = WhatsAppMessageRecord(
        contact_id=contact.id,
        phone_number=contact.phone or "",
        direction="outbound",
        sender_type="agent",
        message_type="text",
        body=msg_in.text,
        meta_message_id=result.get("meta_message_id"),
        delivery_mode=result.get("delivery_mode", "sandbox"),
        status=result.get("status", "sent"),
        created_at=now,
    )
    session.add(rec)

    if msg_in.pause_ai and bool(wa_cfg.get("coexistence_enabled", True)):
        pause_minutes = max(1, int(wa_cfg.get("coexistence_pause_minutes") or 30))
        contact.ai_paused_until = now + timedelta(minutes=pause_minutes)
        contact.updated_at = now
        session.add(contact)

    session.commit()
    session.refresh(rec)

    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("error") or "Error enviando por Meta API")

    return {
        "status": result.get("status", "sent"),
        "delivery_mode": result.get("delivery_mode", "sandbox"),
        "to": contact.phone,
        "text": msg_in.text,
        "message_id": rec.id,
        "meta_message_id": result.get("meta_message_id"),
        "wa_me_url": result.get("wa_me_url"),
    }


@router.get("/conversations")
def list_conversations(
    include_all: bool = Query(default=True),
    tenant: Tenant = Depends(require_module("crm_whatsapp")),
    session: Session = Depends(get_session),
):
    """Lista conversaciones de WhatsApp agrupadas por contacto con contexto comercial."""
    now = datetime.now(timezone.utc)
    contacts = session.exec(select(Contact)).all()
    messages = session.exec(
        select(WhatsAppMessageRecord).order_by(WhatsAppMessageRecord.created_at.desc())
    ).all()
    quotes = session.exec(select(Quote)).all()
    invoices = session.exec(select(Invoice)).all()

    msgs_by_contact: Dict[int, List[WhatsAppMessageRecord]] = {}
    for m in messages:
        if m.contact_id is not None:
            msgs_by_contact.setdefault(m.contact_id, []).append(m)

    open_quotes_by_contact: Dict[int, int] = {}
    for q in quotes:
        if q.contact_id is not None and str(q.status).lower() in ("draft", "sent", "approved"):
            open_quotes_by_contact[q.contact_id] = open_quotes_by_contact.get(q.contact_id, 0) + 1

    balance_by_contact: Dict[int, float] = {}
    for inv in invoices:
        if inv.contact_id is None or str(inv.payment_status).lower() == "paid":
            continue
        base = inv.net_receivable if inv.net_receivable is not None else inv.total
        paid = inv.amount_paid or Decimal("0.00")
        bal = max(0.0, float(Decimal(str(base or 0)) - Decimal(str(paid))))
        if bal > 0:
            balance_by_contact[inv.contact_id] = round(
                balance_by_contact.get(inv.contact_id, 0.0) + bal, 2
            )

    threads: List[Dict[str, Any]] = []
    for c in contacts:
        c_msgs = msgs_by_contact.get(c.id or -1, [])
        if not c_msgs and not (include_all and c.phone):
            continue
        last_msg = c_msgs[0] if c_msgs else None
        paused_dt = ensure_utc(c.ai_paused_until)
        threads.append(
            {
                "contact_id": c.id,
                "name": c.name,
                "phone": c.phone,
                "funnel_stage": c.funnel_stage,
                "last_message": last_msg.body if last_msg else None,
                "last_direction": last_msg.direction if last_msg else None,
                "last_sender_type": last_msg.sender_type if last_msg else None,
                "last_intent": last_msg.intent if last_msg else None,
                "last_message_at": ensure_utc(last_msg.created_at).isoformat() if last_msg else None,
                "message_count": len(c_msgs),
                "ai_paused": is_ai_paused_for_contact(paused_dt, now),
                "ai_paused_until": paused_dt.isoformat() if paused_dt else None,
                "open_quotes_count": open_quotes_by_contact.get(c.id or -1, 0),
                "pending_balance_cop": balance_by_contact.get(c.id or -1, 0.0),
            }
        )

    threads.sort(
        key=lambda t: (
            1 if t["last_message_at"] else 0,
            t["last_message_at"] or "",
            t["pending_balance_cop"],
        ),
        reverse=True,
    )

    wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)
    has_live_meta = bool(
        str(wa_cfg.get("whatsapp_phone_number_id") or "").strip()
        and str(wa_cfg.get("whatsapp_access_token") or "").strip()
    )
    return {
        "mode": "meta_cloud" if has_live_meta else "sandbox",
        "coexistence_enabled": bool(wa_cfg.get("coexistence_enabled", True)),
        "conversations": threads,
    }


@router.get("/conversations/{contact_id}/messages")
def get_conversation_messages(
    contact_id: int,
    tenant: Tenant = Depends(require_module("crm_whatsapp")),
    session: Session = Depends(get_session),
):
    """Retorna el historial cronológico de mensajes de un contacto."""
    contact = session.get(Contact, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")

    now = datetime.now(timezone.utc)
    paused_dt = ensure_utc(contact.ai_paused_until)
    msgs = session.exec(
        select(WhatsAppMessageRecord)
        .where(WhatsAppMessageRecord.contact_id == contact_id)
        .order_by(WhatsAppMessageRecord.created_at.asc())
    ).all()

    return {
        "contact": {
            "id": contact.id,
            "name": contact.name,
            "phone": contact.phone,
            "funnel_stage": contact.funnel_stage,
            "ai_paused": is_ai_paused_for_contact(paused_dt, now),
            "ai_paused_until": paused_dt.isoformat() if paused_dt else None,
        },
        "messages": [
            {
                "id": m.id,
                "contact_id": m.contact_id,
                "phone_number": m.phone_number,
                "direction": m.direction,
                "sender_type": m.sender_type,
                "message_type": m.message_type,
                "body": m.body,
                "intent": m.intent,
                "confidence": m.confidence,
                "delivery_mode": m.delivery_mode,
                "status": m.status,
                "created_at": ensure_utc(m.created_at).isoformat() if m.created_at else None,
            }
            for m in msgs
        ],
    }


@router.post("/conversations/{contact_id}/pause-ai")
def toggle_conversation_ai_pause(
    contact_id: int,
    body: PauseAiRequest,
    tenant: Tenant = Depends(require_module("crm_whatsapp")),
    session: Session = Depends(get_session),
):
    """Pausa o reanuda la IA para un contacto (Modo Coexistencia)."""
    contact = session.get(Contact, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")

    now = datetime.now(timezone.utc)
    if body.paused:
        mins = max(1, min(int(body.minutes or 30), 1440))
        contact.ai_paused_until = now + timedelta(minutes=mins)
    else:
        contact.ai_paused_until = None
    contact.updated_at = now
    session.add(contact)
    session.commit()

    paused_dt = ensure_utc(contact.ai_paused_until)
    return {
        "contact_id": contact.id,
        "ai_paused": is_ai_paused_for_contact(paused_dt, now),
        "ai_paused_until": paused_dt.isoformat() if paused_dt else None,
    }


@router.post("/conversations/{contact_id}/simulate-inbound")
def simulate_inbound_or_echo(
    contact_id: int,
    body: SimulateInboundRequest,
    tenant: Tenant = Depends(require_module("crm_whatsapp")),
    session: Session = Depends(get_session),
):
    """
    Simula un mensaje entrante de cliente o un eco enviado desde el teléfono humano
    (ideal para probar Modo Coexistencia y extracción IA en el Inbox).
    """
    contact = session.get(Contact, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contacto no encontrado")

    text_body = (body.text or "").strip()
    if not text_body:
        raise HTTPException(status_code=400, detail="El texto del mensaje no puede estar vacío.")

    now = datetime.now(timezone.utc)
    wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)

    if body.sender_type == "human_phone":
        pause_minutes = max(1, int(wa_cfg.get("coexistence_pause_minutes") or 30))
        rec = WhatsAppMessageRecord(
            contact_id=contact.id,
            phone_number=contact.phone or "",
            direction="outbound",
            sender_type="human_phone",
            message_type="text",
            body=text_body,
            meta_message_id=f"sim-echo-{uuid.uuid4().hex[:10]}",
            delivery_mode="sandbox",
            status="echo",
            created_at=now,
        )
        contact.ai_paused_until = now + timedelta(minutes=pause_minutes)
    else:
        intent, confidence = nlp_service.classify_intent(text_body)
        rec = WhatsAppMessageRecord(
            contact_id=contact.id,
            phone_number=contact.phone or "",
            direction="inbound",
            sender_type="customer",
            message_type="text",
            body=text_body,
            meta_message_id=f"sim-in-{uuid.uuid4().hex[:10]}",
            intent=intent,
            confidence=float(confidence),
            delivery_mode="sandbox",
            status="received",
            created_at=now,
        )
        if intent == "sales_inquiry":
            contact.funnel_stage = "lead"
            contact.lead_score = float(contact.lead_score or 0) + 10.0

    session.add(rec)
    contact.updated_at = now
    session.add(contact)
    session.commit()
    session.refresh(rec)

    paused_dt = ensure_utc(contact.ai_paused_until)
    return {
        "id": rec.id,
        "sender_type": rec.sender_type,
        "direction": rec.direction,
        "body": rec.body,
        "intent": rec.intent,
        "ai_paused": is_ai_paused_for_contact(paused_dt, now),
        "ai_paused_until": paused_dt.isoformat() if paused_dt else None,
    }


# ─── IA Operativa #1: Audio/Texto → Borrador de Cotización + Comprobantes ────

@router.get("/ai/usage")
def get_ai_usage(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Retorna consumo mensual y cuota disponible de la única API externa (Gemini)."""
    _require_ai_ops_access(tenant)
    return _get_monthly_ai_usage_summary(session, tenant)


@router.post("/ai/draft-quote")
async def ai_draft_quote(
    payload: DraftQuoteAiRequest,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """
    Convierte una nota de voz o mensaje de WhatsApp en líneas de cotización emparejadas
    contra el catálogo real del tenant (rapidfuzz local $0 + caché SHA-256 + cuota Gemini).
    """
    _require_ai_ops_access(tenant)

    transcript = (payload.text or "").strip()
    transcript_provider = "local_deterministic"
    usage_info = _get_monthly_ai_usage_summary(session, tenant)

    if not transcript and payload.audio_base64:
        try:
            raw_b64 = payload.audio_base64
            if "," in raw_b64 and raw_b64.startswith("data:"):
                raw_b64 = raw_b64.split(",", 1)[1]
            audio_bytes = base64.b64decode(raw_b64)
            media_hash = compute_media_hash(audio_bytes)
            cached = _find_cached_media_text(session, media_hash, "audio_transcribe")
            if cached:
                transcript = cached
                transcript_provider = "cache"
            else:
                if not usage_info["allowed"]:
                    raise HTTPException(
                        status_code=429,
                        detail=(
                            f"Cuota mensual de IA externa alcanzada ({usage_info['used_this_month']}/"
                            f"{usage_info['monthly_limit']}). Usa el dictado por voz web gratis o pega el texto."
                        ),
                    )
                tr = await transcribe_audio_bytes(
                    audio_bytes=audio_bytes,
                    mime_type=payload.audio_mime_type or "audio/ogg",
                )
                transcript = tr["text"]
                transcript_provider = tr["provider"]
                session.add(
                    AiUsageLog(
                        operation="audio_transcribe",
                        media_hash=media_hash,
                        provider=transcript_provider,
                        cached_text=transcript,
                        estimated_cost_usd=float(tr.get("estimated_cost_usd") or 0.0),
                        created_at=datetime.now(timezone.utc),
                    )
                )
                session.commit()
                usage_info = _get_monthly_ai_usage_summary(session, tenant)
        except HTTPException:
            raise
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Audio inválido: {str(exc)[:180]}")

    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Envía un texto o un archivo de audio en base64 para generar la cotización.",
        )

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

    created_quote: Optional[Quote] = None
    if payload.create_quote:
        existing_count = len(session.exec(select(Quote)).all())
        quote_number = f"COT-{existing_count + 1:04d}"
        validity_days = int(quotes_cfg.get("default_validity_days", 15))
        now = datetime.now(timezone.utc)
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
        created_quote = Quote(
            quote_number=quote_number,
            contact_id=payload.contact_id,
            title=payload.title or f"Borrador IA — {transcript[:48]}",
            status="draft",
            subtotal=Decimal(str(parsed["subtotal"])),
            tax_rate=Decimal(str(round(tax_rate, 2))),
            tax=Decimal(str(parsed["tax"])),
            discount=Decimal("0.00"),
            total=Decimal(str(parsed["total"])),
            items=quote_items,
            terms=str(quotes_cfg.get("default_terms") or "Validez de la oferta: 15 días."),
            notes=f"Generado con IA desde WhatsApp: {transcript[:280]}",
            issued_at=now,
            valid_until=now + timedelta(days=validity_days),
            updated_at=now,
            version=1,
            approval_token=f"APR-{tenant.id}-{uuid.uuid4().hex[:16]}",
        )
        session.add(created_quote)
        session.commit()
        session.refresh(created_quote)

    return {
        "transcript": transcript,
        "transcript_provider": transcript_provider,
        "engine_mode": transcript_provider,
        "quota": {
            "used": usage_info["used_this_month"],
            "limit": usage_info["monthly_limit"],
            "remaining": usage_info["remaining"],
        },
        "parsed": parsed,
        "quote_id": created_quote.id if created_quote else None,
        "quote_number": created_quote.quote_number if created_quote else None,
        "approval_token": created_quote.approval_token if created_quote else None,
    }


@router.post("/ai/parse-receipt")
async def ai_parse_receipt(
    payload: ParseReceiptAiRequest,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """
    Extrae monto COP, NIT, referencia y método desde texto o imagen de comprobante.
    Cascada Local-First: texto local ($0) -> Tesseract OCR español ($0) -> Gemini Flash-Lite solo si hace falta.
    """
    _require_ai_ops_access(tenant)
    usage_info = _get_monthly_ai_usage_summary(session, tenant)
    raw_text = (payload.text or "").strip()
    provider = "local_text"
    used_external_api = False

    if raw_text:
        extracted = parse_receipt_text(raw_text)
    elif payload.image_base64:
        try:
            raw_b64 = payload.image_base64
            if "," in raw_b64 and raw_b64.startswith("data:"):
                raw_b64 = raw_b64.split(",", 1)[1]
            image_bytes = base64.b64decode(raw_b64)
            media_hash = compute_media_hash(image_bytes)
            cached = _find_cached_media_text(session, media_hash, "receipt_vision")
            if cached:
                raw_text = cached
                extracted = parse_receipt_text(cached)
                provider = "cache"
            else:
                ocr_res = await extract_receipt_from_image_bytes(
                    image_bytes=image_bytes,
                    mime_type=payload.image_mime_type or "image/jpeg",
                    allow_gemini=bool(usage_info["allowed"]),
                )
                raw_text = ocr_res["raw_text"]
                extracted = ocr_res["extracted"]
                provider = ocr_res["provider"]
                used_external_api = bool(ocr_res["used_external_api"])
                if raw_text:
                    session.add(
                        AiUsageLog(
                            operation="receipt_vision",
                            media_hash=media_hash,
                            provider=provider,
                            cached_text=raw_text,
                            estimated_cost_usd=float(ocr_res.get("estimated_cost_usd") or 0.0),
                            created_at=datetime.now(timezone.utc),
                        )
                    )
                    session.commit()
                    usage_info = _get_monthly_ai_usage_summary(session, tenant)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Imagen inválida: {str(exc)[:180]}")
    else:
        raise HTTPException(
            status_code=400,
            detail="Envía el texto o una imagen en base64 del comprobante para analizar.",
        )

    if payload.supplier_name and not extracted.get("supplier_name"):
        extracted["supplier_name"] = payload.supplier_name.strip()

    expense_id: Optional[int] = None
    if payload.mode == "expense" and payload.auto_create_expense and extracted["amount"] > 0:
        entry = AccountingEntry(
            entry_type="expense",
            amount=Decimal(str(extracted["amount"])),
            category=payload.category or "Gastos Operativos",
            description=(
                f"Gasto extraído por IA ({extracted['payment_method'].upper()})"
                + (f" — {extracted['supplier_name']}" if extracted.get("supplier_name") else "")
            ),
            reference_type="ai_receipt",
            reference_number=extracted.get("reference"),
            supplier_name=extracted.get("supplier_name"),
            supplier_nit=extracted.get("nit"),
            retention_amount=Decimal("0.00"),
            entry_date=datetime.now(timezone.utc),
            created_by="ai_ops",
        )
        session.add(entry)
        session.commit()
        session.refresh(entry)
        expense_id = entry.id

    return {
        "mode": payload.mode,
        "provider": provider,
        "used_external_api": used_external_api,
        "raw_text": raw_text[:600],
        "extracted": extracted,
        "expense_id": expense_id,
        "quota": {
            "used": usage_info["used_this_month"],
            "limit": usage_info["monthly_limit"],
            "remaining": usage_info["remaining"],
        },
    }


# ─── IA Operativa #2: Centro de Acciones de Hoy + Cobranza (Dunning) ─────────

@router.get("/action-center")
def get_action_center(
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """Retorna la plata en juego hoy y las acciones priorizadas de cobro y seguimiento."""
    _require_ai_ops_access(tenant)

    contacts = session.exec(select(Contact)).all()
    contacts_map = {
        c.id: {"name": c.name, "phone": c.phone}
        for c in contacts
        if c.id is not None
    }
    invoices = session.exec(select(Invoice)).all()
    quotes = session.exec(select(Quote)).all()

    return evaluate_action_center(
        invoices=invoices,
        quotes=quotes,
        contacts_map=contacts_map,
        now=datetime.now(timezone.utc),
        app_base_url=_get_app_base_url(),
        company_name=tenant.name or "nuestro equipo",
    )


@router.post("/dunning/{invoice_id}/send")
async def send_dunning_reminder(
    invoice_id: int,
    payload: Optional[SendDunningRequest] = None,
    tenant: Tenant = Depends(get_tenant_by_api_key),
    session: Session = Depends(get_session),
):
    """
    Envía recordatorio de cobranza por WhatsApp reutilizando o creando un link Factus Pay
    (CON QR LAZY — nunca genera QR automáticamente) con idempotencia diaria.
    """
    _require_ai_ops_access(tenant)
    req = payload or SendDunningRequest()

    invoice = session.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Factura no encontrada")

    base_total = invoice.net_receivable if invoice.net_receivable is not None else invoice.total
    paid = invoice.amount_paid or Decimal("0.00")
    balance_due = (Decimal(str(base_total or 0)) - Decimal(str(paid))).quantize(Decimal("0.01"))
    if balance_due <= Decimal("0.00") or str(invoice.payment_status).lower() == "paid":
        raise HTTPException(status_code=400, detail="La factura ya está pagada.")

    now = datetime.now(timezone.utc)
    idempotency_key = f"dunning-{invoice.id}-{now.date().isoformat()}"
    already_sent = session.exec(
        select(WhatsAppMessageRecord).where(
            WhatsAppMessageRecord.meta_message_id == idempotency_key
        )
    ).first()

    contact = session.get(Contact, invoice.contact_id) if invoice.contact_id else None
    contact_name = contact.name if contact else f"Cliente #{invoice.contact_id or '—'}"
    contact_phone = contact.phone if contact else ""

    # Reutilizar link pendiente existente o crear uno nuevo (SIN generar QR para evitar cobro $35 + IVA)
    link = session.exec(
        select(PaymentLink).where(
            PaymentLink.invoice_id == invoice.id,
            PaymentLink.status == "pending",
        )
    ).first()
    if not link:
        try:
            link_data = factus_pay_service.create_payment_link(
                tenant_id=tenant.id,
                module_settings=tenant.module_settings,
                doc_code=invoice.invoice_number,
                amount=balance_due,
                description=f"Pago saldo factura {invoice.invoice_number}",
            )
            link = PaymentLink(
                reference=link_data["reference"],
                provider=link_data["provider"],
                contact_id=invoice.contact_id,
                invoice_id=invoice.id,
                amount=link_data["amount"],
                currency=link_data["currency"],
                description=link_data["description"],
                payment_url=link_data["payment_url"],
                status="pending",
                expires_at=link_data["expires_at"],
            )
            session.add(link)
            session.commit()
            session.refresh(link)
        except ValueError:
            link = None

    payment_url = link.payment_url if link else None
    due_dt = ensure_utc(invoice.due_date)
    days_delta = (now.date() - due_dt.date()).days if due_dt else 0
    action_type = "overdue_invoice" if days_delta > 0 else "due_soon_invoice"
    message_text = (req.custom_message or "").strip() or build_dunning_whatsapp_message(
        action_type=action_type,
        contact_name=contact_name,
        document_number=invoice.invoice_number,
        amount_cop=float(balance_due),
        days_delta=max(0, abs(days_delta)),
        payment_url=payment_url,
        company_name=tenant.name or "nuestro equipo",
    )
    wa_me_url = build_wa_me_url(contact_phone, message_text)

    if already_sent and not req.force:
        return {
            "status": "already_sent_today",
            "already_sent_today": True,
            "delivery_mode": already_sent.delivery_mode,
            "payment_url": payment_url,
            "wa_me_url": wa_me_url,
            "message": already_sent.body,
        }

    wa_cfg = get_merged_module_settings("crm_whatsapp", tenant.module_settings)
    send_res = await send_meta_text_message(
        phone_number_id=str(wa_cfg.get("whatsapp_phone_number_id") or ""),
        access_token=str(wa_cfg.get("whatsapp_access_token") or ""),
        to_phone=contact_phone or "",
        text=message_text,
        graph_version=settings.META_GRAPH_API_VERSION,
    )

    msg_rec = WhatsAppMessageRecord(
        contact_id=invoice.contact_id,
        phone_number=contact_phone or "",
        direction="outbound",
        sender_type="ai_bot",
        message_type="text",
        body=message_text,
        meta_message_id=idempotency_key if not already_sent else f"{idempotency_key}-{uuid.uuid4().hex[:4]}",
        delivery_mode=send_res.get("delivery_mode", "sandbox"),
        status=send_res.get("status", "sent"),
        created_at=now,
    )
    session.add(msg_rec)
    session.commit()

    return {
        "status": send_res.get("status", "sent"),
        "already_sent_today": False,
        "delivery_mode": send_res.get("delivery_mode", "sandbox"),
        "payment_url": payment_url,
        "wa_me_url": send_res.get("wa_me_url") or wa_me_url,
        "message": message_text,
    }
