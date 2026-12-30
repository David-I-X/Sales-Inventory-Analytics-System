"""
whatsapp_service.py — Integración real con Meta WhatsApp Cloud API y Modo Coexistencia.

Incluye utilidades puras (verificación HMAC-SHA256, parsing de mensajes entrantes y
ecos de teléfono humano, control de pausa de IA, normalización de teléfonos CO y links wa.me)
más envío saliente vía Graph API con fallback limpio a modo sandbox cuando faltan credenciales.
"""
import hashlib
import hmac
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Convierte un datetime naive o aware a UTC aware."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def verify_meta_signature(
    raw_body: bytes,
    signature_header: Optional[str],
    app_secret: str,
) -> bool:
    """
    Valida la firma X-Hub-Signature-256 de Meta usando HMAC-SHA256 en tiempo constante.
    Si app_secret está vacío (entorno sandbox/local), no bloquea la petición.
    """
    secret = (app_secret or "").strip()
    if not secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    received_hex = signature_header.split("=", 1)[1].strip()
    expected_hex = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(received_hex, expected_hex)


def normalize_co_phone(phone: Optional[str]) -> str:
    """Normaliza teléfonos colombianos al formato internacional de dígitos (sin +)."""
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return ""
    if len(digits) == 10 and digits.startswith("3"):
        return f"57{digits}"
    return digits


def build_wa_me_url(phone: Optional[str], message: str) -> str:
    """Construye un enlace wa.me listo para enviar manualmente desde WhatsApp."""
    normalized = normalize_co_phone(phone)
    encoded = quote(message or "", safe="")
    if not normalized:
        return f"https://wa.me/?text={encoded}"
    return f"https://wa.me/{normalized}?text={encoded}"


def is_ai_paused_for_contact(
    ai_paused_until: Optional[datetime],
    now: Optional[datetime] = None,
) -> bool:
    """Indica si la IA está pausada por intervención humana (Modo Coexistencia)."""
    paused_dt = ensure_utc(ai_paused_until)
    if paused_dt is None:
        return False
    ref_now = ensure_utc(now) or datetime.now(timezone.utc)
    return paused_dt > ref_now


def _extract_message_content(msg: Dict[str, Any]) -> Dict[str, Optional[str]]:
    msg_type = str(msg.get("type") or "text")
    if msg_type == "text" or "text" in msg:
        text_obj = msg.get("text") or {}
        return {
            "message_type": "text",
            "body": str(text_obj.get("body") or "").strip(),
            "media_id": None,
            "media_url": None,
        }
    if msg_type == "audio" and isinstance(msg.get("audio"), dict):
        audio = msg["audio"]
        return {
            "message_type": "audio",
            "body": "[Audio recibido por WhatsApp]",
            "media_id": audio.get("id"),
            "media_url": audio.get("url"),
        }
    if msg_type == "image" and isinstance(msg.get("image"), dict):
        image = msg["image"]
        caption = str(image.get("caption") or "").strip()
        return {
            "message_type": "image",
            "body": caption or "[Imagen/comprobante recibido por WhatsApp]",
            "media_id": image.get("id"),
            "media_url": image.get("url"),
        }
    if msg_type == "document" and isinstance(msg.get("document"), dict):
        doc = msg["document"]
        filename = doc.get("filename") or "documento"
        caption = str(doc.get("caption") or "").strip()
        return {
            "message_type": "document",
            "body": caption or f"[Documento recibido: {filename}]",
            "media_id": doc.get("id"),
            "media_url": doc.get("url"),
        }
    return {
        "message_type": msg_type,
        "body": f"[Mensaje {msg_type} recibido]",
        "media_id": None,
        "media_url": None,
    }


def parse_meta_webhook_events(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extrae eventos normalizados desde un webhook de Meta WhatsApp Cloud API.
    Soporta:
    - Mensajes entrantes de clientes (`value.messages`)
    - Ecos del teléfono humano en Modo Coexistencia (`value.message_echoes` o `field == "smb_message_echoes"`)
    """
    events: List[Dict[str, Any]] = []
    if not isinstance(payload, dict):
        return events

    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            field = str(change.get("field") or "messages")
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue

            metadata = value.get("metadata") or {}
            phone_number_id = str(metadata.get("phone_number_id") or "").strip()

            contacts_map: Dict[str, str] = {}
            for c in value.get("contacts") or []:
                if isinstance(c, dict):
                    wa_id = str(c.get("wa_id") or "").strip()
                    profile = c.get("profile") or {}
                    name = str(profile.get("name") or "").strip()
                    if wa_id and name:
                        contacts_map[wa_id] = name

            # Mensajes entrantes de cliente
            for msg in value.get("messages") or []:
                if not isinstance(msg, dict):
                    continue
                from_phone = str(msg.get("from") or "").strip()
                if not from_phone:
                    continue
                content = _extract_message_content(msg)
                events.append(
                    {
                        "event_type": "inbound",
                        "phone_number_id": phone_number_id,
                        "phone_number": from_phone,
                        "contact_name": contacts_map.get(from_phone),
                        "meta_message_id": msg.get("id"),
                        **content,
                    }
                )

            # Ecos del negocio (Modo Coexistencia: humano respondió desde la app del teléfono)
            echoes = value.get("message_echoes") or []
            if field == "smb_message_echoes" and not echoes:
                echoes = value.get("smb_message_echoes") or []
            for echo in echoes:
                if not isinstance(echo, dict):
                    continue
                to_phone = str(echo.get("to") or echo.get("recipient_id") or "").strip()
                if not to_phone:
                    continue
                content = _extract_message_content(echo)
                events.append(
                    {
                        "event_type": "coexistence_echo",
                        "phone_number_id": phone_number_id,
                        "phone_number": to_phone,
                        "contact_name": contacts_map.get(to_phone),
                        "meta_message_id": echo.get("id"),
                        **content,
                    }
                )

    return events


async def send_meta_text_message(
    phone_number_id: str,
    access_token: str,
    to_phone: str,
    text: str,
    graph_version: str = "v21.0",
) -> Dict[str, Any]:
    """
    Envía un mensaje de texto real por Meta WhatsApp Cloud API cuando existen credenciales
    del tenant. Si faltan credenciales, opera en modo sandbox seguro y devuelve wa_me_url.
    """
    normalized_to = normalize_co_phone(to_phone)
    wa_me_url = build_wa_me_url(to_phone, text)

    pid = (phone_number_id or "").strip()
    token = (access_token or "").strip()

    if not pid or not token or not normalized_to:
        return {
            "success": True,
            "delivery_mode": "sandbox",
            "status": "sent",
            "meta_message_id": f"sim-{uuid.uuid4().hex[:12]}",
            "wa_me_url": wa_me_url,
            "error": None,
        }

    url = f"https://graph.facebook.com/{graph_version}/{pid}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": normalized_to,
        "type": "text",
        "text": {"body": text},
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
        if 200 <= resp.status_code < 300:
            data = resp.json() if resp.content else {}
            messages = data.get("messages") or []
            meta_id = messages[0].get("id") if messages else f"meta-{uuid.uuid4().hex[:10]}"
            return {
                "success": True,
                "delivery_mode": "meta_cloud",
                "status": "sent",
                "meta_message_id": meta_id,
                "wa_me_url": wa_me_url,
                "error": None,
            }
        return {
            "success": False,
            "delivery_mode": "meta_cloud",
            "status": "failed",
            "meta_message_id": None,
            "wa_me_url": wa_me_url,
            "error": f"Meta API {resp.status_code}: {resp.text[:250]}",
        }
    except Exception as exc:
        return {
            "success": False,
            "delivery_mode": "meta_cloud",
            "status": "failed",
            "meta_message_id": None,
            "wa_me_url": wa_me_url,
            "error": str(exc)[:250],
        }
