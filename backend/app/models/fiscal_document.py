"""
fiscal_document.py — Modelos fiscales Factus API V2 por tenant:
- CreditNote (Notas Crédito electrónicas)
- SupportDocument (Documento Soporte para no obligados a facturar - DSE)
- ReceivedInvoice (Facturas de proveedores a crédito + eventos RADIAN 030-033)
- PayrollDocument (Nómina Electrónica DIAN)
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlmodel import SQLModel, Field, Column, JSON


def get_utc_now() -> datetime:
    """Retorna la hora actual en UTC con timezone-aware."""
    return datetime.now(timezone.utc)


class CreditNote(SQLModel, table=True):
    __tablename__ = "credit_notes"

    id: Optional[int] = Field(default=None, primary_key=True)
    credit_note_number: str = Field(index=True)
    invoice_id: int = Field(index=True)
    invoice_number: str = Field(index=True)
    contact_id: Optional[int] = Field(default=None, index=True)
    correction_concept_code: str = Field(default="1")  # 1..5
    reason: str = Field(default="Ajuste comercial")
    subtotal: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    tax: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    total: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    items: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    cude: Optional[str] = Field(default=None, index=True)
    dian_status: str = Field(default="accepted")  # accepted | sent | rejected
    dian_response: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    issued_at: datetime = Field(default_factory=get_utc_now)


class SupportDocument(SQLModel, table=True):
    __tablename__ = "support_documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    document_number: str = Field(index=True)
    supplier_name: str
    supplier_nit: str = Field(index=True)
    supplier_email: Optional[str] = Field(default=None)
    supplier_phone: Optional[str] = Field(default=None)
    payment_method_code: str = Field(default="10")
    subtotal: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    retefuente_amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    total: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    items: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    cuds: Optional[str] = Field(default=None, index=True)
    dian_status: str = Field(default="accepted")
    dian_response: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    accounting_entry_id: Optional[int] = Field(default=None)
    issued_at: datetime = Field(default_factory=get_utc_now)


class ReceivedInvoice(SQLModel, table=True):
    __tablename__ = "received_invoices"

    id: Optional[int] = Field(default=None, primary_key=True)
    supplier_name: str
    supplier_nit: str = Field(index=True)
    invoice_number: str = Field(index=True)
    cufe: Optional[str] = Field(default=None)
    issue_date: datetime = Field(default_factory=get_utc_now)
    due_date: Optional[datetime] = Field(default=None)
    total: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    is_credit: bool = Field(default=True)
    events: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    radian_status: str = Field(default="pending", index=True)
    # pending | 030_received | 032_goods_received | 033_accepted | 031_rejected
    accounting_entry_id: Optional[int] = Field(default=None)
    created_at: datetime = Field(default_factory=get_utc_now)


class PayrollDocument(SQLModel, table=True):
    __tablename__ = "payroll_documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    payroll_number: str = Field(index=True)
    period_month: str = Field(index=True)  # YYYY-MM
    employee_name: str
    employee_document: str = Field(index=True)
    employee_email: Optional[str] = Field(default=None)
    contract_type: str = Field(default="indefinido")  # indefinido | fijo | obra_labor
    base_salary: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    days_worked: int = Field(default=30)
    transport_allowance: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    overtime_amount: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    bonuses: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    health_deduction: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    pension_deduction: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    other_deductions: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    total_accrued: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    total_deductions: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    net_pay: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    cune: Optional[str] = Field(default=None, index=True)
    dian_status: str = Field(default="accepted")
    dian_response: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    accounting_entry_id: Optional[int] = Field(default=None)
    issued_at: datetime = Field(default_factory=get_utc_now)
