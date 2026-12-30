"""
factus_pay_service.py — Lógica pura de Cartera (CxC), Anticipos y Links de Pago Factus Pay.
"""
import math
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from app.core.config import settings
from app.core.modules import get_merged_module_settings

FACTUS_PAY_MIN_AMOUNT = Decimal("5000.00")
FACTUS_PAY_MAX_AMOUNT = Decimal("12100000.00")  # Tope normativo Bre-B 1.000 UVB (2026)
FACTUS_PAY_RECAUDO_FEE_COP = 800
FACTUS_PAY_QR_FEE_COP = 35


def evaluate_payment_rail(amount: Decimal) -> Dict[str, Any]:
    """Determina el riel de cobro óptimo según el tope de Bre-B / Factus Pay ($12.1M)."""
    amt = Decimal(str(amount or 0)).quantize(Decimal("0.01"))
    if amt <= FACTUS_PAY_MAX_AMOUNT:
        return {
            "rail": "factus_pay_breb",
            "supports_qr": True,
            "fee_cop": FACTUS_PAY_RECAUDO_FEE_COP + FACTUS_PAY_QR_FEE_COP,
            "max_qr_amount": float(FACTUS_PAY_MAX_AMOUNT),
            "suggested_splits": 1,
            "message": "Elegible para QR Bre-B Factus Pay (tarifa plana $835 + IVA).",
        }

    splits = max(2, int(math.ceil(float(amt / FACTUS_PAY_MAX_AMOUNT))))
    return {
        "rail": "b2b_transfer_or_split",
        "supports_qr": False,
        "fee_cop": 0,
        "max_qr_amount": float(FACTUS_PAY_MAX_AMOUNT),
        "suggested_splits": splits,
        "message": (
            f"El monto supera el tope Bre-B de $12.100.000 COP. "
            f"Usa transferencia bancaria directa o divide el pago en {splits} abonos."
        ),
    }


def ensure_utc(dt: datetime) -> datetime:
    """Convierte un datetime naive a UTC-aware para comparaciones seguras."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_payment_status(
    total: Decimal,
    amount_paid: Decimal,
    due_date: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> str:
    """Calcula el estado de pago real de una factura."""
    total_d = Decimal(str(total or 0))
    paid_d = Decimal(str(amount_paid or 0))
    if paid_d >= total_d and total_d >= 0:
        return "paid"

    current = ensure_utc(now or datetime.now(timezone.utc))
    if due_date is not None and current > ensure_utc(due_date):
        return "overdue"

    if paid_d > Decimal("0.00"):
        return "partial"
    return "pending"


def compute_aging_bucket(
    balance_due: Decimal,
    due_date: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> str:
    """Clasifica un saldo pendiente en rango de vencimiento (aging)."""
    balance_d = Decimal(str(balance_due or 0))
    if balance_d <= Decimal("0.00") or due_date is None:
        return "current"

    current = ensure_utc(now or datetime.now(timezone.utc))
    due = ensure_utc(due_date)
    if current <= due:
        return "current"

    days_overdue = (current.date() - due.date()).days
    if days_overdue <= 0:
        # Si venció el mismo día hace horas, cuenta en 1-30
        return "days_1_30"
    if days_overdue <= 30:
        return "days_1_30"
    if days_overdue <= 60:
        return "days_31_60"
    return "days_60_plus"


def validate_payment_amount(amount: Decimal, balance_due: Decimal) -> Decimal:
    """Valida que el monto del abono o anticipo sea > 0 y <= saldo pendiente."""
    amt = Decimal(str(amount)).quantize(Decimal("0.01"))
    bal = Decimal(str(balance_due)).quantize(Decimal("0.01"))

    if amt <= Decimal("0.00"):
        raise ValueError("El monto del pago debe ser mayor a cero.")
    if amt > bal:
        raise ValueError(
            f"El monto ({amt}) no puede superar el saldo pendiente ({bal})."
        )
    return amt


def build_factus_pay_link_data(
    tenant_id: int,
    doc_code: str,
    amount: Decimal,
    description: str,
    dian_settings: Dict[str, Any],
    app_domain: str = "",
    expires_in_hours: int = 72,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Construye los metadatos del link de pago Factus Pay validando su activación."""
    if not dian_settings.get("factus_pay_enabled", True):
        raise ValueError(
            "Factus Pay está desactivado para esta empresa. Actívalo en Módulos → Facturación Electrónica DIAN."
        )

    amt = Decimal(str(amount)).quantize(Decimal("0.01"))
    if amt <= Decimal("0.00"):
        raise ValueError("El monto del link de pago debe ser mayor a cero.")

    clean_doc = re.sub(r"[^A-Za-z0-9]", "", (doc_code or "DOC")).upper()[:16] or "DOC"
    token_suffix = uuid.uuid4().hex[:6].upper()
    reference = f"FP-{tenant_id}-{clean_doc}-{token_suffix}"

    domain = (app_domain or "").strip()
    if domain and not domain.startswith(":"):
        payment_url = f"https://{domain}/pagar/{reference}"
    else:
        env = str(dian_settings.get("environment") or "sandbox").lower()
        base = "https://pay.factus.com.co/checkout" if env == "production" else "https://pay-sandbox.factus.com.co/checkout"
        payment_url = f"{base}/{reference}"

    current = ensure_utc(now or datetime.now(timezone.utc))
    hours = max(1, min(int(expires_in_hours or 72), 720))
    expires_at = current + timedelta(hours=hours)

    return {
        "reference": reference,
        "provider": "factus_pay",
        "amount": amt,
        "currency": "COP",
        "description": description.strip()[:240] if description else f"Pago {doc_code}",
        "payment_url": payment_url,
        "status": "pending",
        "expires_at": expires_at,
    }


class FactusPayService:
    """Servicio de generación de links de pago integrados con la configuración Factus Pay del tenant."""

    def create_payment_link(
        self,
        tenant_id: int,
        module_settings: Optional[Dict[str, Any]],
        doc_code: str,
        amount: Decimal,
        description: str,
        expires_in_hours: int = 72,
    ) -> Dict[str, Any]:
        dian_cfg = get_merged_module_settings("dian_invoicing", module_settings)
        return build_factus_pay_link_data(
            tenant_id=tenant_id,
            doc_code=doc_code,
            amount=amount,
            description=description,
            dian_settings=dian_cfg,
            app_domain=settings.APP_DOMAIN,
            expires_in_hours=expires_in_hours,
        )


factus_pay_service = FactusPayService()
