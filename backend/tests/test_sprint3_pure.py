"""
test_sprint3_pure.py — Pruebas TDD unitarias puras del Sprint 3 (codework):
Ecosistema Fiscal Factus V2 Completo:
- Notas Crédito (validación de monto/saldo y payload DIAN operación 20)
- Consulta/fallback XML UBL 2.1
- Documento Soporte Electrónico (DSE sin IVA + ReteFuente opcional)
- Máquina de estados legal RADIAN (030 -> 032 -> 033 | 031)
- Nómina Electrónica colombiana (SMMLV, auxilio transporte <= 2 SMMLV, IBC, salud 4%, pensión 4%)
"""
from datetime import datetime, timezone
from decimal import Decimal
import pytest


class TestCreditNotesAndXml:
    def test_credit_note_validation_and_payload(self):
        from app.services.fiscal_v2_service import (
            validate_credit_note_amount,
            build_credit_note_payload,
        )

        # Rechazar monto <= 0
        with pytest.raises(ValueError):
            validate_credit_note_amount(Decimal("1000000"), Decimal("0"), Decimal("0"))
        with pytest.raises(ValueError):
            validate_credit_note_amount(Decimal("1000000"), Decimal("0"), Decimal("-5000"))

        # Rechazar monto que supera el saldo disponible (total - ya acreditado)
        with pytest.raises(ValueError):
            validate_credit_note_amount(Decimal("1000000"), Decimal("600000"), Decimal("450000"))

        # Aceptar monto exacto o parcial válido
        ok = validate_credit_note_amount(Decimal("1000000"), Decimal("600000"), Decimal("400000"))
        assert ok == Decimal("400000.00")

        payload = build_credit_note_payload(
            credit_note_number="NC-0001",
            invoice_number="SETT-0010",
            correction_concept_code="1",
            reason="Devolución parcial de equipos",
            items=[
                {"sku": "CAM-1", "description": "Cámara IP", "quantity": 1, "unit_price": 200000, "tax_rate": 0.19}
            ],
            customer={"name": "Empresa Demo", "email": "demo@test.co"},
        )
        assert payload["operation_type"] == "20"
        assert payload["correction_concept_code"] == "1"
        assert payload["reference_invoice_number"] == "SETT-0010"
        assert payload["credit_note_number"] == "NC-0001"
        assert len(payload["items"]) == 1

    def test_build_simulated_ubl_xml_contains_cufe_and_number(self):
        from app.services.fiscal_v2_service import build_simulated_ubl_xml

        xml_str = build_simulated_ubl_xml(
            invoice_number="SETP990018938",
            cufe="abc123def456",
            total=Decimal("1190000.00"),
            issued_at=datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc),
            customer_name="Cliente Demo SAS",
        )
        assert "<Invoice" in xml_str
        assert "SETP990018938" in xml_str
        assert "abc123def456" in xml_str
        assert "Cliente Demo SAS" in xml_str


class TestSupportDocumentDSE:
    def test_support_document_payload_and_retefuente(self):
        from app.services.fiscal_v2_service import (
            calculate_support_document_totals,
            build_support_document_payload,
        )

        items = [
            {"description": "Servicio de pintura oficina", "quantity": 1, "unit_price": 500000},
            {"description": "Aseo técnico", "quantity": 2, "unit_price": 150000},
        ]
        totals = calculate_support_document_totals(items, retefuente_pct=Decimal("4"))
        assert totals["subtotal"] == Decimal("800000.00")
        assert totals["tax"] == Decimal("0.00")  # Proveedor no obligado: sin IVA
        assert totals["retefuente_amount"] == Decimal("32000.00")
        assert totals["net_payable"] == Decimal("768000.00")

        payload = build_support_document_payload(
            document_number="DSE-0001",
            supplier={"name": "Pedro Gómez", "nit": "71234567", "email": "pedro@mail.co"},
            items=items,
            payment_method_code="10",
        )
        assert payload["document"] == "05"
        assert payload["document_number"] == "DSE-0001"
        assert payload["supplier"]["identification"] == "71234567"
        assert len(payload["items"]) == 2


class TestRadianStateMachine:
    def test_radian_event_state_machine(self):
        from app.services.fiscal_v2_service import validate_radian_transition

        # Inicial [] -> solo permite 030
        assert validate_radian_transition([], "030") == "030_received"
        for invalid in ("032", "033", "031", "999"):
            with pytest.raises(ValueError):
                validate_radian_transition([], invalid)

        # Con ["030"] -> solo permite 032
        assert validate_radian_transition(["030"], "032") == "032_goods_received"
        for invalid in ("030", "033", "031"):
            with pytest.raises(ValueError):
                validate_radian_transition(["030"], invalid)

        # Con ["030", "032"] -> permite 033 o 031
        assert validate_radian_transition(["030", "032"], "033") == "033_accepted"
        assert validate_radian_transition(["030", "032"], "031") == "031_rejected"

        # Estados terminales: rechaza cualquier evento adicional
        for terminal in (["030", "032", "033"], ["030", "032", "031"]):
            for code in ("030", "032", "033", "031"):
                with pytest.raises(ValueError):
                    validate_radian_transition(terminal, code)


class TestColombianPayroll:
    def test_colombian_payroll_calculation_with_and_without_transport(self):
        from app.services.fiscal_v2_service import calculate_colombian_payroll

        # Caso 1: Salario <= 2 SMMLV (con auxilio de transporte)
        p1 = calculate_colombian_payroll(
            base_salary=Decimal("1500000"),
            days_worked=30,
            overtime_amount=Decimal("100000"),
            bonuses=Decimal("0"),
            other_deductions=Decimal("0"),
            include_transport_allowance=True,
        )
        assert p1["transport_allowance"] == Decimal("200000.00")
        assert p1["ibc"] == Decimal("1600000.00")  # Excluye auxilio de transporte
        assert p1["health_deduction"] == Decimal("64000.00")
        assert p1["pension_deduction"] == Decimal("64000.00")
        assert p1["total_accrued"] == Decimal("1800000.00")
        assert p1["total_deductions"] == Decimal("128000.00")
        assert p1["net_pay"] == Decimal("1672000.00")

        # Caso 2: Salario > 2 SMMLV, 15 días (sin auxilio de transporte)
        p2 = calculate_colombian_payroll(
            base_salary=Decimal("3500000"),
            days_worked=15,
            overtime_amount=Decimal("0"),
            bonuses=Decimal("0"),
            other_deductions=Decimal("0"),
            include_transport_allowance=True,
        )
        assert p2["transport_allowance"] == Decimal("0.00")
        assert p2["earned_salary"] == Decimal("1750000.00")
        assert p2["ibc"] == Decimal("1750000.00")
        assert p2["health_deduction"] == Decimal("70000.00")
        assert p2["pension_deduction"] == Decimal("70000.00")
        assert p2["net_pay"] == Decimal("1610000.00")
