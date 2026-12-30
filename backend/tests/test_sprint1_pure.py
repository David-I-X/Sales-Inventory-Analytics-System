"""
test_sprint1_pure.py — Pruebas TDD unitarias puras del Sprint 1 (codework):
- Slice 1.1: Defaults de módulos, eliminación de META_VERIFY_TOKEN hardcodeado,
  cambio/reset de contraseña y rol 'accountant'.
- Slice 1.2: Gastos operativos con proveedor/NIT sin acoplar a inventario.
- Slice 1.3: PDF corporativo de cotizaciones, versionado y Factus Pay QR lazy + tope Bre-B ($12.1M).
- Slice 1.4: Retenciones reales (ReteFuente / ReteICA) y Paquete Contador Universal (PUC + CSV BOM).
"""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.core.modules import MODULE_CATALOG, DEFAULT_MODULE_SETTINGS, get_default_modules
from app.models.tenant import Tenant

ROOT_DIR = Path(__file__).resolve().parents[2]


class TestSlice11FocusSecurityAndPasswords:
    def test_module_defaults_promote_whatsapp_and_disable_ml_leads(self):
        assert MODULE_CATALOG["crm_whatsapp"].default_enabled is True
        assert MODULE_CATALOG["ml_leads"].default_enabled is False
        defaults = set(get_default_modules())
        assert "crm_whatsapp" in defaults
        assert "ml_leads" not in defaults

        tenant = Tenant(name="Demo", schema_name="demo_s1")
        assert "crm_whatsapp" in tenant.enabled_modules
        assert "quotes" in tenant.enabled_modules
        assert "ml_leads" not in tenant.enabled_modules

    def test_meta_verify_token_not_hardcoded_in_crm(self):
        crm_src = (ROOT_DIR / "backend" / "app" / "api" / "crm.py").read_text(encoding="utf-8")
        assert "my_secure_verify_token_123" not in crm_src
        cfg = Settings(META_VERIFY_TOKEN="")
        assert cfg.META_VERIFY_TOKEN == ""

    def test_password_reset_token_model_and_schemas(self):
        from app.models.user import PasswordResetToken
        from app.schemas.user import (
            ChangePasswordRequest,
            ForgotPasswordRequest,
            ResetPasswordRequest,
        )

        tok = PasswordResetToken(
            user_id=1,
            token_hash="abc" * 20,
            expires_at=datetime.now(timezone.utc),
        )
        assert tok.used_at is None

        chg = ChangePasswordRequest(current_password="oldpassword", new_password="newpassword123")
        assert chg.new_password == "newpassword123"
        assert ForgotPasswordRequest(email="a@b.com").email == "a@b.com"
        assert ResetPasswordRequest(token="tok123", new_password="newpassword123").token == "tok123"


class TestSlice12DecoupledExpenses:
    def test_expense_create_accepts_optional_supplier_and_nit(self):
        from app.schemas.accounting import ExpenseCreate

        exp = ExpenseCreate(
            category="servicios",
            amount=Decimal("250000.00"),
            description="Honorarios freelance",
            supplier_name="Juan Perez",
            supplier_nit="71234567-8",
            reference_number="CC-001",
        )
        assert exp.supplier_name == "Juan Perez"
        assert exp.supplier_nit == "71234567-8"
        assert exp.reference_number == "CC-001"

        # Backward compatible
        legacy = ExpenseCreate(category="arriendo", amount=Decimal("1000000"), description="Local")
        assert legacy.supplier_name is None


class TestSlice13QuotePdfAndFactusPayLazy:
    def test_render_quote_pdf_produces_valid_pdf_bytes(self):
        from app.services.quote_pdf_service import render_quote_pdf

        pdf_bytes = render_quote_pdf(
            quote_data={
                "quote_number": "COT-0042",
                "version": 2,
                "title": "Instalación Cámaras CCTV — Sede El Poblado",
                "contact_name": "Construcciones Modernas S.A.",
                "status": "sent",
                "issued_at": "2026-12-25",
                "valid_until": "2027-01-09",
                "subtotal": 2000000,
                "discount": 100000,
                "tax": 361000,
                "total": 2261000,
                "terms": "50% anticipo, 50% entrega.",
                "notes": "Garantía 12 meses — soporte incluido.",
                "items": [
                    {
                        "description": "Cámara IP 4MP PoE",
                        "quantity": 4,
                        "unit_price": 350000,
                        "discount": 0,
                        "subtotal": 1400000,
                    },
                    {
                        "description": "Instalación y configuración NVR",
                        "quantity": 1,
                        "unit_price": 600000,
                        "discount": 0,
                        "subtotal": 600000,
                    },
                ],
            },
            company_data={
                "name": "Tec360 Medellín S.A.S.",
                "company_nit": "901234567-1",
                "company_phone": "+57 300 555 0199",
                "bank_account_info": "Bancolombia Ahorros 001-234567-89",
            },
        )
        assert isinstance(pdf_bytes, bytes)
        assert pdf_bytes.startswith(b"%PDF-")
        assert len(pdf_bytes) > 1000

    def test_evaluate_payment_rail_breb_limit_and_splits(self):
        from app.services.factus_pay_service import (
            FACTUS_PAY_MAX_AMOUNT,
            evaluate_payment_rail,
        )

        assert FACTUS_PAY_MAX_AMOUNT == Decimal("12100000.00")

        low = evaluate_payment_rail(Decimal("500000"))
        assert low["rail"] == "factus_pay_breb"
        assert low["supports_qr"] is True
        assert low["fee_cop"] == 835

        exact = evaluate_payment_rail(Decimal("12100000"))
        assert exact["rail"] == "factus_pay_breb"
        assert exact["supports_qr"] is True

        high = evaluate_payment_rail(Decimal("25000000"))
        assert high["rail"] == "b2b_transfer_or_split"
        assert high["supports_qr"] is False
        assert high["suggested_splits"] == 3


class TestSlice14TaxRetentionsAndAccountantPack:
    def test_calculate_invoice_retentions_services_and_products(self):
        from app.services.tax_retention_service import calculate_invoice_retentions

        settings = DEFAULT_MODULE_SETTINGS["accounting"]

        svc = calculate_invoice_retentions(
            subtotal=Decimal("1000000.00"),
            total=Decimal("1190000.00"),
            item_type="service",
            accounting_settings=settings,
            apply_retefuente=True,
            apply_reteica=True,
        )
        assert svc["retefuente_amount"] == Decimal("40000.00")  # 4.0%
        assert svc["reteica_amount"] == Decimal("9660.00")       # 0.966%
        assert svc["total_retentions"] == Decimal("49660.00")
        assert svc["net_to_collect"] == Decimal("1140340.00")

        prod = calculate_invoice_retentions(
            subtotal=Decimal("1000000.00"),
            total=Decimal("1190000.00"),
            item_type="product",
            accounting_settings=settings,
            apply_retefuente=True,
            apply_reteica=False,
        )
        assert prod["retefuente_amount"] == Decimal("25000.00")  # 2.5%
        assert prod["reteica_amount"] == Decimal("0.00")
        assert prod["net_to_collect"] == Decimal("1165000.00")

    def test_accountant_pack_rows_and_csv_bom(self):
        from app.services.tax_retention_service import (
            build_accountant_pack_rows,
            render_accountant_pack_csv,
        )

        class Obj:
            def __init__(self, **kwargs):
                self.__dict__.update(kwargs)

        invoices = [
            Obj(
                id=1,
                invoice_number="SETT-0001",
                contact_id=10,
                subtotal=Decimal("1000000.00"),
                tax=Decimal("190000.00"),
                total=Decimal("1190000.00"),
                retefuente_amount=Decimal("40000.00"),
                reteica_amount=Decimal("9660.00"),
                net_receivable=Decimal("1140340.00"),
                issued_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
            )
        ]
        payments = [
            Obj(
                id=2,
                payment_number="REC-0001",
                contact_id=10,
                invoice_id=1,
                amount=Decimal("500000.00"),
                payment_method="factus_pay",
                payment_date=datetime(2026, 12, 11, tzinfo=timezone.utc),
                notes="Anticipo 50%",
            )
        ]
        expenses = [
            Obj(
                id=3,
                category="servicios",
                amount=Decimal("250000.00"),
                description="Hosting cloud",
                supplier_name="Proveedor SAS",
                supplier_nit="900111222-3",
                retention_amount=Decimal("0.00"),
                entry_date=datetime(2026, 12, 12, tzinfo=timezone.utc),
            )
        ]
        contacts_map = {10: {"name": "Cliente B2B S.A.S.", "nit": "900999888-1"}}

        rows = build_accountant_pack_rows(invoices, payments, expenses, contacts_map)
        assert len(rows) >= 5
        puc_codes = {r["cuenta_puc"] for r in rows}
        assert "130505" in puc_codes  # Clientes
        assert "240805" in puc_codes  # IVA Generado
        assert "135515" in puc_codes  # ReteFuente
        assert "135518" in puc_codes  # ReteICA
        assert "519595" in puc_codes  # Gastos Operativos

        csv_text = render_accountant_pack_csv(rows)
        assert csv_text.startswith("\ufeff")
        assert "SETT-0001" in csv_text
        assert "135515" in csv_text
        assert "900111222-3" in csv_text
