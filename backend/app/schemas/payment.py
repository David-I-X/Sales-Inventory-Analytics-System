from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class PaymentCreate(BaseModel):
    invoice_id: Optional[int] = None
    quote_id: Optional[int] = None
    amount: float = Field(..., gt=0)
    payment_method: str = "factus_pay"  # factus_pay | pse | transfer | cash | card
    reference: Optional[str] = None
    notes: Optional[str] = None


class PaymentResponse(BaseModel):
    id: int
    payment_number: str
    contact_id: Optional[int] = None
    contact_name: Optional[str] = None
    quote_id: Optional[int] = None
    quote_number: Optional[str] = None
    invoice_id: Optional[int] = None
    invoice_number: Optional[str] = None
    payment_type: str
    amount: float
    payment_method: str
    status: str
    reference: Optional[str] = None
    notes: Optional[str] = None
    payment_date: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentLinkCreate(BaseModel):
    invoice_id: Optional[int] = None
    quote_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, gt=0)
    description: Optional[str] = None
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class PaymentLinkResponse(BaseModel):
    id: int
    reference: str
    provider: str
    contact_id: Optional[int] = None
    contact_name: Optional[str] = None
    quote_id: Optional[int] = None
    quote_number: Optional[str] = None
    invoice_id: Optional[int] = None
    invoice_number: Optional[str] = None
    amount: float
    currency: str
    description: str
    payment_url: str
    status: str
    expires_at: datetime
    paid_at: Optional[datetime] = None
    payment_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PublicPaymentLinkResponse(BaseModel):
    reference: str
    tenant_name: str
    provider: str
    amount: float
    currency: str
    description: str
    status: str
    expires_at: datetime
    paid_at: Optional[datetime] = None
    environment: str = "sandbox"
    qr_payload: Optional[str] = None
    qr_generated_at: Optional[datetime] = None
    payment_rail: str = "factus_pay_breb"
    supports_qr: bool = True
    max_qr_amount: float = 12100000.0
    suggested_splits: int = 1
    rail_message: Optional[str] = None
    bank_account_info: Optional[str] = None


class ConfirmPaymentLinkRequest(BaseModel):
    transaction_reference: Optional[str] = None
    payment_method: str = "factus_pay"
    notes: Optional[str] = None


class FactusPayWebhookPayload(BaseModel):
    reference: str
    status: str  # approved | paid | failed | expired | cancelled
    transaction_id: Optional[str] = None
    paid_amount: Optional[float] = None


class AgingBuckets(BaseModel):
    current: float = 0.0
    days_1_30: float = 0.0
    days_31_60: float = 0.0
    days_60_plus: float = 0.0


class ReceivableItem(BaseModel):
    invoice_id: int
    invoice_number: str
    contact_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    issued_at: datetime
    due_date: Optional[datetime] = None
    total: float
    amount_paid: float
    balance_due: float
    payment_status: str  # pending | partial | paid | overdue
    aging_bucket: str  # current | days_1_30 | days_31_60 | days_60_plus
    active_link_id: Optional[int] = None
    active_link_url: Optional[str] = None
    active_link_reference: Optional[str] = None


class QuoteAdvanceItem(BaseModel):
    quote_id: int
    quote_number: str
    title: str
    status: str
    contact_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    total: float
    advance_paid: float
    balance_due: float
    valid_until: datetime
    active_link_id: Optional[int] = None
    active_link_url: Optional[str] = None
    active_link_reference: Optional[str] = None


class ReceivablesSummaryResponse(BaseModel):
    total_receivable: float
    overdue_amount: float
    collected_month: float
    advances_held: float
    open_invoices_count: int
    overdue_invoices_count: int
    aging_buckets: AgingBuckets
    items: List[ReceivableItem]
    quote_advances: List[QuoteAdvanceItem]
