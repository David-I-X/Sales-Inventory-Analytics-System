from pydantic import BaseModel, ConfigDict, model_validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from decimal import Decimal

class InvoiceItem(BaseModel):
    sku: str
    description: str
    quantity: int
    unit_price: float
    tax_rate: float = 0.19

class InvoiceCreate(BaseModel):
    contact_id: int
    items: List[InvoiceItem]
    # Opciones de Contabilidad para Marketplace / Comisiones (ej: Tec360)
    auto_accounting: bool = True
    commission_amount: Optional[float] = None
    invoice_type: Optional[str] = "standard"  # "standard", "mandate_service", "platform_commission"
    due_days: int = 30

class InvoiceResponse(BaseModel):
    id: int
    invoice_number: str
    contact_id: Optional[int] = None
    cufe: Optional[str] = None
    dian_status: str
    subtotal: float
    tax: float
    total: float
    amount_paid: float = 0.0
    balance_due: float = 0.0
    payment_status: str = "pending"
    due_date: Optional[datetime] = None
    line_items: Optional[List[Dict[str, Any]]] = None
    issued_at: datetime
    dian_responded_at: Optional[datetime] = None
    dian_response: Optional[Dict[str, Any]] = None
    qr_url: Optional[str] = None
    pdf_url: Optional[str] = None
    
    @model_validator(mode="before")
    @classmethod
    def extract_links(cls, data: Any) -> Any:
        try:
            d: Optional[Dict[str, Any]] = None
            if hasattr(data, "__dict__"):
                d = dict(data.__dict__)
            elif isinstance(data, dict):
                d = dict(data)

            if d is not None:
                dian_resp = d.get("dian_response")
                if dian_resp and isinstance(dian_resp, dict):
                    links = dian_resp.get("links") or dian_resp.get("data", {}).get("links") or {}
                    qr = dian_resp.get("qr_url") or links.get("qr")
                    pdf = dian_resp.get("pdf_url") or links.get("public_url")
                    d.setdefault("qr_url", qr)
                    d.setdefault("pdf_url", pdf)

                total_val = float(d.get("total") or 0.0)
                paid_val = float(d.get("amount_paid") or 0.0)
                d["amount_paid"] = paid_val
                d["balance_due"] = max(0.0, round(total_val - paid_val, 2))
                d.setdefault("payment_status", "paid" if paid_val >= total_val and total_val >= 0 else "pending")
                return d
        except Exception:
            pass
        return data

    model_config = ConfigDict(from_attributes=True)
