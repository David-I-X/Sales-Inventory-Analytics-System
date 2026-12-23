from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from app.models.payment import Payment, PaymentLink
from app.schemas.payment import (
    PaymentCreate,
    PaymentLinkCreate,
    ReceivablesSummaryResponse,
    AgingBuckets,
)
from app.services.factus_pay_service import (
    ensure_utc,
    compute_payment_status,
    compute_aging_bucket,
    validate_payment_amount,
    build_factus_pay_link_data,
)


def test_ensure_utc_handles_naive_and_aware_datetimes():
    naive = datetime(2026, 12, 22, 10, 0, 0)
    aware = ensure_utc(naive)
    assert aware.tzinfo == timezone.utc
    assert aware.hour == 10

    already_utc = datetime(2026, 12, 22, 15, 0, 0, tzinfo=timezone.utc)
    assert ensure_utc(already_utc) == already_utc


def test_compute_payment_status_states():
    now = datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc)
    future_due = now + timedelta(days=10)
    past_due_naive = datetime(2026, 12, 10, 12, 0, 0)

    assert compute_payment_status(Decimal("1000"), Decimal("1000"), past_due_naive, now) == "paid"
    assert compute_payment_status(Decimal("1000"), Decimal("1200"), future_due, now) == "paid"
    assert compute_payment_status(Decimal("1000"), Decimal("400"), future_due, now) == "partial"
    assert compute_payment_status(Decimal("1000"), Decimal("0"), future_due, now) == "pending"
    assert compute_payment_status(Decimal("1000"), Decimal("0"), past_due_naive, now) == "overdue"
    assert compute_payment_status(Decimal("1000"), Decimal("250"), past_due_naive, now) == "overdue"


def test_compute_aging_bucket_ranges():
    now = datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc)

    assert compute_aging_bucket(Decimal("0"), now - timedelta(days=45), now) == "current"
    assert compute_aging_bucket(Decimal("500"), now + timedelta(days=5), now) == "current"
    assert compute_aging_bucket(Decimal("500"), None, now) == "current"
    assert compute_aging_bucket(Decimal("500"), now - timedelta(days=1), now) == "days_1_30"
    assert compute_aging_bucket(Decimal("500"), now - timedelta(days=30), now) == "days_1_30"
    assert compute_aging_bucket(Decimal("500"), now - timedelta(days=31), now) == "days_31_60"
    assert compute_aging_bucket(Decimal("500"), now - timedelta(days=60), now) == "days_31_60"
    assert compute_aging_bucket(Decimal("500"), now - timedelta(days=61), now) == "days_60_plus"


def test_validate_payment_amount_rejects_invalid_amounts():
    assert validate_payment_amount(Decimal("250.50"), Decimal("1000.00")) == Decimal("250.50")
    assert validate_payment_amount(Decimal("1000.00"), Decimal("1000.00")) == Decimal("1000.00")

    with pytest.raises(ValueError, match="mayor a cero"):
        validate_payment_amount(Decimal("0"), Decimal("1000.00"))

    with pytest.raises(ValueError, match="mayor a cero"):
        validate_payment_amount(Decimal("-50"), Decimal("1000.00"))

    with pytest.raises(ValueError, match="saldo pendiente"):
        validate_payment_amount(Decimal("1000.01"), Decimal("1000.00"))


def test_build_factus_pay_link_data_checks_flag_and_builds_url():
    with pytest.raises(ValueError, match="Factus Pay"):
        build_factus_pay_link_data(
            tenant_id=1,
            doc_code="SETT-0033",
            amount=Decimal("500000"),
            description="Pago Factura SETT-0033",
            dian_settings={"factus_pay_enabled": False},
            app_domain="vertical-co.duckdns.org",
            expires_in_hours=72,
        )

    link_custom = build_factus_pay_link_data(
        tenant_id=7,
        doc_code="COT-0024",
        amount=Decimal("2261000"),
        description="Anticipo 50% COT-0024",
        dian_settings={"factus_pay_enabled": True, "environment": "sandbox"},
        app_domain="vertical-co.duckdns.org",
        expires_in_hours=48,
    )
    assert link_custom["reference"].startswith("FP-7-COT0024-")
    assert link_custom["payment_url"] == f"https://vertical-co.duckdns.org/pagar/{link_custom['reference']}"
    assert link_custom["expires_at"].tzinfo == timezone.utc

    link_fallback = build_factus_pay_link_data(
        tenant_id=2,
        doc_code="SETT-0001",
        amount=Decimal("100000"),
        description="Pago prueba",
        dian_settings={"factus_pay_enabled": True, "environment": "sandbox"},
        app_domain="",
        expires_in_hours=24,
    )
    assert link_fallback["payment_url"].startswith("https://pay-sandbox.factus.com.co/checkout/")


def test_payment_models_and_schemas_use_utc_and_validate():
    p = Payment(
        payment_number="REC-0001",
        amount=Decimal("500000.00"),
        payment_type="advance",
        payment_method="factus_pay",
    )
    assert p.payment_date.tzinfo == timezone.utc
    assert p.created_at.tzinfo == timezone.utc

    pl = PaymentLink(
        reference="FP-1-COT0001-ABC123",
        amount=Decimal("500000.00"),
        description="Anticipo COT-0001",
        payment_url="https://vertical-co.duckdns.org/pagar/FP-1-COT0001-ABC123",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=72),
    )
    assert pl.created_at.tzinfo == timezone.utc

    req = PaymentCreate(quote_id=1, amount=250000, payment_method="factus_pay")
    assert req.amount == 250000

    link_req = PaymentLinkCreate(invoice_id=10, amount=100000, expires_in_hours=72)
    assert link_req.expires_in_hours == 72

    summary = ReceivablesSummaryResponse(
        total_receivable=1000000.0,
        overdue_amount=250000.0,
        collected_month=500000.0,
        advances_held=300000.0,
        open_invoices_count=2,
        overdue_invoices_count=1,
        aging_buckets=AgingBuckets(
            current=750000.0,
            days_1_30=250000.0,
            days_31_60=0.0,
            days_60_plus=0.0,
        ),
        items=[],
        quote_advances=[],
    )
    assert summary.total_receivable == 1000000.0
