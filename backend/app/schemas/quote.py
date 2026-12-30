"""
schemas/quote.py — Esquemas de validación para Cotizaciones y Presupuestos.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field

class QuoteItem(BaseModel):
    description: str
    quantity: Decimal = Field(default=Decimal("1.00"), ge=0.01)
    unit_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0)
    subtotal: Optional[Decimal] = None
    sku: Optional[str] = None
    item_type: str = "service" # "service" | "product"

class QuoteCreate(BaseModel):
    contact_id: Optional[int] = None
    title: str = "Cotización de Servicios / Productos"
    items: List[QuoteItem]
    tax_rate: Decimal = Field(default=Decimal("0.19"), ge=0, le=1)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0)
    terms: Optional[str] = "Validez de la oferta: 15 días. Pago: 50% anticipo, 50% entrega."
    notes: Optional[str] = None
    valid_until: Optional[datetime] = None

class QuoteUpdate(BaseModel):
    """
    Permite actualizar cualquier aspecto de la cotización durante la negociación:
    ítems, cantidades, tarifas, descuentos, vigencia o notas.
    """
    contact_id: Optional[int] = None
    title: Optional[str] = None
    items: Optional[List[QuoteItem]] = None
    tax_rate: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    terms: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None # 'draft', 'sent', 'approved', 'rejected'
    valid_until: Optional[datetime] = None

class QuoteStatusUpdate(BaseModel):
    status: str # 'draft', 'sent', 'approved', 'rejected'

class ConvertToInvoiceResponse(BaseModel):
    quote_id: int
    quote_number: str
    status: str
    invoice_id: int
    invoice_number: str
    total: Decimal
    cufe: Optional[str] = None
    message: str

class QuoteResponse(BaseModel):
    id: int
    quote_number: str
    contact_id: Optional[int] = None
    contact_name: Optional[str] = None
    title: str
    status: str
    subtotal: Decimal
    tax_rate: Decimal
    tax: Decimal
    discount: Decimal
    total: Decimal
    items: List[Dict[str, Any]]
    terms: Optional[str] = None
    notes: Optional[str] = None
    issued_at: datetime
    valid_until: datetime
    updated_at: datetime
    invoice_id: Optional[int] = None
    invoice_number: Optional[str] = None
    version: int = 1
    approval_token: Optional[str] = None
    approval_url: Optional[str] = None
    approved_at: Optional[datetime] = None
    approved_by_name: Optional[str] = None


class PublicQuoteApproveRequest(BaseModel):
    approved_by_name: str = Field(..., min_length=2)
    generate_advance_link: bool = True
    advance_percentage: int = Field(default=50, ge=1, le=100)


class PublicQuoteApproveResponse(BaseModel):
    quote_number: str
    version: int
    status: str
    approved_by_name: str
    approved_at: datetime
    payment_reference: Optional[str] = None
    payment_url: Optional[str] = None
    advance_amount: Optional[float] = None


class PublicQuoteResponse(BaseModel):
    quote_number: str
    version: int
    title: str
    status: str
    tenant_name: str
    company_nit: Optional[str] = None
    company_phone: Optional[str] = None
    bank_account_info: Optional[str] = None
    contact_name: Optional[str] = None
    subtotal: float
    tax_rate: float
    tax: float
    discount: float
    total: float
    items: List[Dict[str, Any]]
    terms: Optional[str] = None
    notes: Optional[str] = None
    issued_at: datetime
    valid_until: datetime
    approved_at: Optional[datetime] = None
    approved_by_name: Optional[str] = None
    pdf_url: str
    advance_payment_url: Optional[str] = None
    advance_payment_reference: Optional[str] = None
