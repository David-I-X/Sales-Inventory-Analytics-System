"""
payment.py — Modelos de Pagos/Recibos, Anticipos y Links de Pago (Factus Pay).
Viven en el schema aislado de cada tenant.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlmodel import SQLModel, Field


def get_utc_now() -> datetime:
    """Retorna la hora actual en UTC con timezone-aware."""
    return datetime.now(timezone.utc)


class Payment(SQLModel, table=True):
    __tablename__ = "payments"

    id: Optional[int] = Field(default=None, primary_key=True)
    payment_number: str = Field(index=True)  # REC-0001
    contact_id: Optional[int] = Field(default=None, index=True)
    quote_id: Optional[int] = Field(default=None, index=True)
    invoice_id: Optional[int] = Field(default=None, index=True)

    payment_type: str = Field(default="payment", index=True)  # payment | advance
    amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    payment_method: str = Field(default="factus_pay")  # factus_pay | pse | transfer | cash | card
    status: str = Field(default="confirmed", index=True)  # confirmed | pending | failed | cancelled
    reference: Optional[str] = Field(default=None, index=True)
    notes: Optional[str] = Field(default=None)

    payment_date: datetime = Field(default_factory=get_utc_now, index=True)
    created_at: datetime = Field(default_factory=get_utc_now)


class PaymentLink(SQLModel, table=True):
    __tablename__ = "payment_links"

    id: Optional[int] = Field(default=None, primary_key=True)
    reference: str = Field(unique=True, index=True)  # FP-{tenant_id}-{DOC}-{UUID6}
    provider: str = Field(default="factus_pay")

    contact_id: Optional[int] = Field(default=None, index=True)
    quote_id: Optional[int] = Field(default=None, index=True)
    invoice_id: Optional[int] = Field(default=None, index=True)

    amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency: str = Field(default="COP")
    description: str = Field(default="Pago en línea Factus Pay")
    payment_url: str = Field(default="")
    status: str = Field(default="pending", index=True)  # pending | paid | expired | cancelled

    expires_at: datetime = Field(default_factory=get_utc_now)
    paid_at: Optional[datetime] = Field(default=None)
    payment_id: Optional[int] = Field(default=None, index=True)
    qr_payload: Optional[str] = Field(default=None)
    qr_generated_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=get_utc_now)
