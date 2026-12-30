from typing import Optional
from sqlmodel import SQLModel, Field
from datetime import datetime, timezone
from decimal import Decimal

def get_utc_now() -> datetime:
    return datetime.now(timezone.utc)

class AccountingEntry(SQLModel, table=True):
    __tablename__ = "accounting_entries"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    
    entry_type: str = Field(index=True)     # income | expense
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    category: str = Field(index=True)       # ventas, proveedores, arriendo, nomina, servicios, transporte, impuestos, otros
    description: str
    
    # Traceability
    reference_type: Optional[str] = None    # invoice, purchase, manual
    reference_id: Optional[int] = None
    reference_number: Optional[str] = None
    supplier_name: Optional[str] = None
    supplier_nit: Optional[str] = None
    retention_amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    
    entry_date: datetime = Field(default_factory=get_utc_now, index=True)
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=get_utc_now)
