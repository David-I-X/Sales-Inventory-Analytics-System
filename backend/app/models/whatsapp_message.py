"""
whatsapp_message.py — Historial de mensajes de WhatsApp Cloud API (Modo Coexistencia).
Vive en el schema aislado de cada tenant.
"""
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


def get_utc_now() -> datetime:
    """Retorna la hora actual en UTC con timezone-aware."""
    return datetime.now(timezone.utc)


class WhatsAppMessageRecord(SQLModel, table=True):
    __tablename__ = "whatsapp_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    contact_id: Optional[int] = Field(default=None, index=True)
    phone_number: str = Field(index=True)
    direction: str = Field(default="inbound")  # inbound | outbound
    sender_type: str = Field(default="customer")  # customer | agent | human_phone | ai_bot
    message_type: str = Field(default="text")  # text | audio | image | document
    body: str
    media_url: Optional[str] = Field(default=None)
    meta_message_id: Optional[str] = Field(default=None, index=True)
    intent: Optional[str] = Field(default=None)
    confidence: Optional[float] = Field(default=None)
    delivery_mode: str = Field(default="sandbox")  # meta_cloud | sandbox
    status: str = Field(default="received")  # received | sent | failed | echo
    created_at: datetime = Field(default_factory=get_utc_now)
