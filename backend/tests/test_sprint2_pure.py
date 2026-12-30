"""
test_sprint2_pure.py — Pruebas TDD unitarias puras del Sprint 2 (codework):
- Slice 2.1: Meta WhatsApp Cloud API real (HMAC-SHA256, Coexistence echoes, pausa IA, wa.me).
- Slice 2.2: IA Operativa #1 (parser determinístico de cotizaciones vs catálogo + comprobantes/recibos + no whisper-1).
- Slice 2.3: IA Operativa #2 (Centro de Acciones de Hoy + mensajes de cobranza automática / dunning).
"""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]


class TestSlice21WhatsAppCoexistence:
    def test_verify_meta_signature_valid_and_invalid(self):
        from app.services.whatsapp_service import verify_meta_signature

        secret = "meta_test_secret_2026"
        raw_body = b'{"entry":[{"id":"123"}]}'
        digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

        assert verify_meta_signature(raw_body, f"sha256={digest}", secret) is True
        assert verify_meta_signature(raw_body, f"sha256={'0' * 64}", secret) is False
        assert verify_meta_signature(raw_body, None, secret) is False
        assert verify_meta_signature(raw_body, "invalid", secret) is False
        # En sandbox sin app secret configurado no bloquea
        assert verify_meta_signature(raw_body, None, "") is True

    def test_parse_meta_webhook_inbound_text_and_audio(self):
        from app.services.whatsapp_service import parse_meta_webhook_events

        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "1099887766"},
                                "contacts": [
                                    {"wa_id": "573001112233", "profile": {"name": "Carlos Ruiz"}}
                                ],
                                "messages": [
                                    {
                                        "from": "573001112233",
                                        "id": "wamid.text1",
                                        "type": "text",
                                        "text": {"body": "Hola necesito 4 camaras IP"},
                                    },
                                    {
                                        "from": "573001112233",
                                        "id": "wamid.audio1",
                                        "type": "audio",
                                        "audio": {"id": "media_999", "mime_type": "audio/ogg"},
                                    },
                                ],
                            },
                        }
                    ]
                }
            ]
        }

        events = parse_meta_webhook_events(payload)
        assert len(events) == 2

        text_ev = events[0]
        assert text_ev["event_type"] == "inbound"
        assert text_ev["phone_number_id"] == "1099887766"
        assert text_ev["phone_number"] == "573001112233"
        assert text_ev["contact_name"] == "Carlos Ruiz"
        assert text_ev["message_type"] == "text"
        assert text_ev["body"] == "Hola necesito 4 camaras IP"
        assert text_ev["meta_message_id"] == "wamid.text1"

        audio_ev = events[1]
        assert audio_ev["event_type"] == "inbound"
        assert audio_ev["message_type"] == "audio"
        assert audio_ev["media_id"] == "media_999"

    def test_parse_meta_webhook_coexistence_echo(self):
        from app.services.whatsapp_service import parse_meta_webhook_events

        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "field": "smb_message_echoes",
                            "value": {
                                "metadata": {"phone_number_id": "1099887766"},
                                "message_echoes": [
                                    {
                                        "from": "573009998877",
                                        "to": "573001112233",
                                        "id": "wamid.echo1",
                                        "type": "text",
                                        "text": {"body": "Ya mismo te llamo Carlos"},
                                    }
                                ],
                            },
                        }
                    ]
                }
            ]
        }

        events = parse_meta_webhook_events(payload)
        assert len(events) == 1
        echo = events[0]
        assert echo["event_type"] == "coexistence_echo"
        assert echo["phone_number_id"] == "1099887766"
        assert echo["phone_number"] == "573001112233"
        assert echo["body"] == "Ya mismo te llamo Carlos"
        assert echo["meta_message_id"] == "wamid.echo1"

    def test_is_ai_paused_for_contact_utc_safe(self):
        from app.services.whatsapp_service import is_ai_paused_for_contact

        now = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
        assert is_ai_paused_for_contact(None, now) is False
        # Datetime naive en el futuro -> pausado
        assert is_ai_paused_for_contact(datetime(2026, 12, 30, 12, 25, 0), now) is True
        # Datetime aware en el pasado -> no pausado
        assert is_ai_paused_for_contact(now - timedelta(minutes=1), now) is False

    def test_build_wa_me_url_colombian_phone(self):
        from app.services.whatsapp_service import build_wa_me_url, normalize_co_phone

        assert normalize_co_phone("3001234567") == "573001234567"
        assert normalize_co_phone("+57 310-555-1234") == "573105551234"
        url = build_wa_me_url("3001234567", "Hola Juan, tu factura vence hoy")
        assert url.startswith("https://wa.me/573001234567?text=")
        assert "Hola" in url


class TestSlice22AiOpsQuotesAndReceipts:
    def test_parse_quote_request_to_items_matches_catalog(self):
        from app.services.ai_ops_service import parse_quote_request_to_items

        catalog = [
            {
                "id": 1,
                "sku": "CAM-IP-4MP",
                "name": "Cámara IP 4MP Exterior",
                "sale_price": 180000,
                "unit_measure": "unidad",
                "item_type": "product",
            },
            {
                "id": 2,
                "sku": "CABLE-UTP-C6",
                "name": "Cable UTP Cat6",
                "sale_price": 3500,
                "unit_measure": "metro",
                "item_type": "product",
            },
            {
                "id": 3,
                "sku": "SERV-INST",
                "name": "Instalación técnica CCTV",
                "sale_price": 120000,
                "unit_measure": "servicio",
                "item_type": "service",
            },
        ]

        text = "Necesito 4 cámaras IP y 2 instalaciones más 1 soporte especial"
        result = parse_quote_request_to_items(text, catalog, tax_rate=0.19)

        items = result["items"]
        assert len(items) == 3

        cam = next(i for i in items if i.get("sku") == "CAM-IP-4MP")
        assert cam["quantity"] == 4
        assert cam["unit_price"] == 180000.0
        assert cam["matched_from_catalog"] is True

        inst = next(i for i in items if i.get("sku") == "SERV-INST")
        assert inst["quantity"] == 2
        assert inst["unit_price"] == 120000.0
        assert inst["matched_from_catalog"] is True

        unmatched = next(i for i in items if not i["matched_from_catalog"])
        assert unmatched["quantity"] == 1
        assert unmatched["needs_price_review"] is True

        expected_sub = 4 * 180000.0 + 2 * 120000.0
        assert result["subtotal"] == expected_sub
        assert result["tax"] == round(expected_sub * 0.19, 2)
        assert result["total"] == round(expected_sub * 1.19, 2)

    def test_parse_receipt_text_colombian_formats(self):
        from app.services.ai_ops_service import parse_receipt_text

        sample = (
            "Comprobante Bancolombia exitoso\n"
            "Valor: $1.250.000 COP\n"
            "Referencia: CUS-88442211\n"
            "NIT: 900.123.456-7\n"
            "Comercio: Ferreteria El Tornillo"
        )
        parsed = parse_receipt_text(sample)
        assert parsed["amount"] == 1250000.0
        assert parsed["nit"] == "900123456-7"
        assert "88442211" in (parsed["reference"] or "")
        assert parsed["payment_method"] == "bancolombia"

        nequi_sample = "Pago Nequi por 850 mil pesos ref 991122"
        parsed_nequi = parse_receipt_text(nequi_sample)
        assert parsed_nequi["amount"] == 850000.0
        assert parsed_nequi["payment_method"] == "nequi"

        breb_sample = "Transferencia Bre-B recibida $320.000"
        parsed_breb = parse_receipt_text(breb_sample)
        assert parsed_breb["amount"] == 320000.0
        assert parsed_breb["payment_method"] == "breb"

    def test_no_deprecated_whisper1_in_ai_ops(self):
        src_path = ROOT_DIR / "backend" / "app" / "services" / "ai_ops_service.py"
        src = src_path.read_text(encoding="utf-8")
        assert "whisper-1" not in src


class TestSlice23ActionCenterAndDunning:
    def test_evaluate_action_center_and_dunning_messages(self):
        from app.services.dunning_service import (
            build_dunning_whatsapp_message,
            evaluate_action_center,
        )

        now = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
        contacts_map = {
            1: {"name": "Constructora Andes", "phone": "3001112233"},
            2: {"name": "Taller El Rayo", "phone": "3104445566"},
        }
        invoices = [
            SimpleNamespace(
                id=10,
                invoice_number="SETT-101",
                contact_id=1,
                total=Decimal("1000000.00"),
                net_receivable=Decimal("950000.00"),
                amount_paid=Decimal("200000.00"),
                payment_status="partial",
                dian_status="validated",
                due_date=now - timedelta(days=5),
            ),
            SimpleNamespace(
                id=11,
                invoice_number="SETT-102",
                contact_id=2,
                total=Decimal("400000.00"),
                net_receivable=None,
                amount_paid=Decimal("0.00"),
                payment_status="pending",
                dian_status="validated",
                due_date=now + timedelta(days=2),
            ),
            SimpleNamespace(
                id=12,
                invoice_number="SETT-103",
                contact_id=2,
                total=Decimal("300000.00"),
                net_receivable=None,
                amount_paid=Decimal("300000.00"),
                payment_status="paid",
                dian_status="validated",
                due_date=now - timedelta(days=10),
            ),
        ]
        quotes = [
            SimpleNamespace(
                id=20,
                quote_number="COT-0020",
                contact_id=1,
                title="Mantenimiento HVAC",
                status="sent",
                total=Decimal("600000.00"),
                updated_at=now - timedelta(days=4),
                approval_token="APR-1-abcdef",
            ),
            SimpleNamespace(
                id=21,
                quote_number="COT-0021",
                contact_id=2,
                title="Reciente",
                status="draft",
                total=Decimal("500000.00"),
                updated_at=now - timedelta(days=1),
                approval_token="APR-1-xyz123",
            ),
        ]

        summary = evaluate_action_center(
            invoices=invoices,
            quotes=quotes,
            contacts_map=contacts_map,
            now=now,
            app_base_url="https://vertical-co.duckdns.org",
        )

        assert summary["overdue_cop"] == 750000.0
        assert summary["stalled_quotes_cop"] == 600000.0
        assert summary["due_soon_cop"] == 400000.0
        assert summary["money_at_stake_cop"] == 1750000.0
        assert summary["counts"]["overdue"] == 1
        assert summary["counts"]["stalled_quotes"] == 1
        assert summary["counts"]["due_soon"] == 1

        actions = summary["actions"]
        assert len(actions) == 3
        assert actions[0]["action_type"] == "overdue_invoice"
        assert actions[1]["action_type"] == "stalled_quote"
        assert actions[2]["action_type"] == "due_soon_invoice"
        assert "APR-1-abcdef" in (actions[1]["approval_url"] or "")

        msg = build_dunning_whatsapp_message(
            action_type="overdue_invoice",
            contact_name="Constructora Andes",
            document_number="SETT-101",
            amount_cop=750000,
            days_delta=5,
            payment_url="https://vertical-co.duckdns.org/pagar/FP-1",
            company_name="Tec360",
        )
        assert "Constructora Andes" in msg
        assert "SETT-101" in msg
        assert "https://vertical-co.duckdns.org/pagar/FP-1" in msg


class TestLocalFirstZeroBurnAiOps:
    def test_parse_quote_handles_whatsapp_typos_with_rapidfuzz(self):
        from app.services.ai_ops_service import parse_quote_request_to_items

        catalog = [
            {
                "id": 1,
                "sku": "CAM-IP-4MP",
                "name": "Cámara IP 4MP Exterior",
                "sale_price": 180000,
                "unit_measure": "unidad",
                "item_type": "product",
            },
            {
                "id": 3,
                "sku": "SERV-INST",
                "name": "Instalación técnica CCTV",
                "sale_price": 120000,
                "unit_measure": "servicio",
                "item_type": "service",
            },
        ]
        # Errores ortográficos reales de WhatsApp ("camras", "instalasiones")
        text = "Necesito 3 camras ip exterior y 2 instalasiones cctv"
        result = parse_quote_request_to_items(text, catalog, tax_rate=0.19)
        items = result["items"]
        assert len(items) == 2

        cam = next(i for i in items if i.get("sku") == "CAM-IP-4MP")
        assert cam["quantity"] == 3
        assert cam["matched_from_catalog"] is True

        inst = next(i for i in items if i.get("sku") == "SERV-INST")
        assert inst["quantity"] == 2
        assert inst["matched_from_catalog"] is True

    def test_media_hash_and_cache_deduplication(self):
        from app.services.ai_ops_service import compute_media_hash

        h1 = compute_media_hash(b"comprobante-bancolombia-123")
        h2 = compute_media_hash(b"comprobante-bancolombia-123")
        h3 = compute_media_hash(b"comprobante-nequi-456")

        assert len(h1) == 64
        assert h1 == h2
        assert h1 != h3

    def test_should_escalate_receipt_to_gemini_policy(self):
        from app.services.ai_ops_service import should_escalate_receipt_to_gemini

        # Caso 1: OCR local exitoso con monto y confianza suficiente -> NO escalar ($0)
        good = {"amount": 950000.0, "confidence": 0.61}
        assert should_escalate_receipt_to_gemini(good, "Bancolombia $950.000 Ref 12345") is False

        # Caso 2: OCR local sin monto -> SÍ escalar
        no_amount = {"amount": 0.0, "confidence": 0.25}
        assert should_escalate_receipt_to_gemini(no_amount, "texto borroso sin cifras") is True

        # Caso 3: OCR local vacío -> SÍ escalar
        assert should_escalate_receipt_to_gemini({"amount": 0.0, "confidence": 0.0}, "") is True

        # Caso 4: Baja confianza aunque haya número suelto -> SÍ escalar
        low_conf = {"amount": 50000.0, "confidence": 0.43}
        assert should_escalate_receipt_to_gemini(low_conf, "50.000") is True

    def test_check_monthly_quota_enforces_limit(self):
        from app.services.ai_ops_service import evaluate_monthly_quota

        ok = evaluate_monthly_quota(used_calls=12, monthly_limit=50)
        assert ok["allowed"] is True
        assert ok["remaining"] == 38

        blocked = evaluate_monthly_quota(used_calls=50, monthly_limit=50)
        assert blocked["allowed"] is False
        assert blocked["remaining"] == 0

        zero_quota = evaluate_monthly_quota(used_calls=0, monthly_limit=0)
        assert zero_quota["allowed"] is False
        assert zero_quota["remaining"] == 0

    def test_ai_ops_uses_single_external_provider_gemini_only(self):
        src_path = ROOT_DIR / "backend" / "app" / "services" / "ai_ops_service.py"
        src = src_path.read_text(encoding="utf-8")
        assert "whisper-1" not in src
        assert "groq" not in src.lower()
        assert "api.openai.com" not in src
        assert "GEMINI_MODEL" in src

