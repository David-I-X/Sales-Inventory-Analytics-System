import sys
from pathlib import Path

from app.services.nlp_service import NLPService

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"


class TestNLPServiceLightFallback:
    def test_keyword_rules_fast_path(self):
        svc = NLPService()
        intent, score = svc.classify_intent("necesito una factura")
        assert intent == "invoice_request"
        assert score >= 0.9

        intent, score = svc.classify_intent("cuánto cuesta el gps")
        assert intent == "sales_inquiry"
        assert score >= 0.9

        intent, score = svc.classify_intent("tengo un problema con la alarma")
        assert intent == "support"
        assert score >= 0.85

    def test_tfidf_fallback_when_sentence_transformers_missing(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "sentence_transformers", None)
        svc = NLPService()

        intent, score = svc.classify_intent("como descargo el documento")
        assert svc._backend == "tfidf"
        assert intent == "invoice_request"
        assert score > 0.35

        intent, score = svc.classify_intent("la alarma no esta funcionando")
        assert intent == "support"
        assert score > 0.35

        intent, score = svc.classify_intent("deseo adquirir informacion del servicio")
        assert intent == "sales_inquiry"
        assert score > 0.35

    def test_tfidf_fallback_unknown_for_irrelevant_text(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "sentence_transformers", None)
        svc = NLPService()

        intent, score = svc.classify_intent("zzzz qqqq xxxxx 99999")
        assert intent == "unknown"
        assert score < 0.35


class TestDockerAndDependenciesContract:
    def test_requirements_slim_and_optional_nlp_split(self):
        req = (BACKEND_DIR / "requirements.txt").read_text(encoding="utf-8")
        assert "sentence-transformers" not in req
        assert "torch" not in req
        assert "scikit-learn" in req

        req_nlp_path = BACKEND_DIR / "requirements-nlp.txt"
        assert req_nlp_path.exists()
        req_nlp = req_nlp_path.read_text(encoding="utf-8")
        assert "sentence-transformers" in req_nlp

    def test_dockerfile_multistage_and_healthcheck(self):
        dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
        for marker in (
            "# syntax=docker/dockerfile:1.7",
            "AS builder",
            "AS runtime",
            "--mount=type=cache,target=/root/.cache/pip",
            "/opt/venv",
            "HEALTHCHECK",
            "--proxy-headers",
            "--forwarded-allow-ips",
        ):
            assert marker in dockerfile, f"Falta {marker} en backend/Dockerfile"

    def test_compose_prod_healthchecks(self):
        compose = (ROOT_DIR / "docker-compose.prod.yml").read_text(encoding="utf-8")
        assert compose.count("healthcheck:") >= 2
        assert "http://127.0.0.1:8080/health" in compose
        assert "pg_isready" in compose


class TestBackupScriptsContract:
    def test_scripts_exist_and_use_lf_only(self):
        for name in ("backup_postgres.sh", "restore_postgres.sh"):
            path = ROOT_DIR / "scripts" / name
            assert path.exists(), f"Falta scripts/{name}"
            raw = path.read_bytes()
            assert b"\r\n" not in raw, f"scripts/{name} contiene CRLF"

    def test_backup_script_safety_markers(self):
        content = (ROOT_DIR / "scripts" / "backup_postgres.sh").read_text(encoding="utf-8")
        for marker in (
            "set -euo pipefail",
            "pg_dump",
            "--no-owner",
            "--no-privileges",
            "gzip -t",
            "sha256sum",
            "RETENTION_DAYS",
        ):
            assert marker in content, f"Falta {marker} en scripts/backup_postgres.sh"

    def test_restore_script_safety_markers(self):
        content = (ROOT_DIR / "scripts" / "restore_postgres.sh").read_text(encoding="utf-8")
        for marker in (
            "set -euo pipefail",
            "--yes",
            "sha256sum",
            "gzip -t",
            "psql",
            "ON_ERROR_STOP=1",
        ):
            assert marker in content, f"Falta {marker} en scripts/restore_postgres.sh"


class TestCICDWorkflowContract:
    def test_deploy_workflow_gates_and_healthcheck(self):
        wf = (ROOT_DIR / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        for marker in (
            "pull_request",
            "npm run lint",
            "npm run build",
            "compileall",
            "pytest",
            "test_auth.py",
            "test_https_config.py",
            "test_modules_pure.py",
            "test_quotes_pure.py",
            "test_payments_pure.py",
            "test_ops_and_nlp.py",
            "up -d --build backend caddy",
            "/health",
            "docker image prune -f",
        ):
            assert marker in wf, f"Falta {marker} en .github/workflows/deploy.yml"


class TestMLFeatureEngineeringTimezones:
    def test_extract_contact_features_handles_aware_and_naive_datetimes(self):
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from app.ml.feature_engineering import FeatureExtractor

        now_utc = datetime.now(timezone.utc)
        contacts = [
            SimpleNamespace(
                id=1, name="Aware", phone="+573001111111", funnel_stage="lead",
                lead_score=10, updated_at=now_utc - timedelta(days=2),
            ),
            SimpleNamespace(
                id=2, name="Naive", phone="+573002222222", funnel_stage="lead",
                lead_score=5, updated_at=(now_utc - timedelta(days=5)).replace(tzinfo=None),
            ),
            SimpleNamespace(
                id=3, name="Missing", phone="+573003333333", funnel_stage="lead",
                lead_score=0, updated_at=None,
            ),
        ]

        session = MagicMock()
        mock_contacts = MagicMock()
        mock_contacts.all.return_value = contacts
        mock_invoices = MagicMock()
        mock_invoices.all.return_value = []
        session.exec.side_effect = [mock_contacts, mock_invoices, mock_invoices, mock_invoices]

        features = FeatureExtractor().extract_contact_features(session)
        assert len(features) == 3
        assert all(f["recency_days"] >= 0 for f in features)
        assert features[2]["recency_days"] == 30

    def test_extract_demand_features_handles_aware_and_naive_datetimes(self):
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from app.ml.feature_engineering import FeatureExtractor

        now_utc = datetime.now(timezone.utc)
        invoices = [
            SimpleNamespace(
                dian_status="accepted",
                issued_at=now_utc - timedelta(days=2),
                line_items=[{"sku": "gps_1", "description": "GPS", "quantity": 3, "unit_price": 100.0}],
            ),
            SimpleNamespace(
                dian_status="accepted",
                issued_at=(now_utc - timedelta(days=3)).replace(tzinfo=None),
                line_items=[{"sku": "gps_1", "description": "GPS", "quantity": 2, "unit_price": 100.0}],
            ),
        ]

        session = MagicMock()
        mock_invoices = MagicMock()
        mock_invoices.all.return_value = invoices
        session.exec.return_value = mock_invoices

        features = FeatureExtractor().extract_demand_features(session)
        assert len(features) == 1
        assert features[0]["sku"] == "gps_1"
        assert features[0]["sales_7d"] == 5
        assert features[0]["sales_30d"] == 5
