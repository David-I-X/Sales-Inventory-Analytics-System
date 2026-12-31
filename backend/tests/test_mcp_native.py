"""
Pruebas TDD del servidor MCP nativo de FastAPI (`app.mcp("/mcp", auth=...)`),
autogestión y endurecimiento de API Keys, y aislamiento multi-tenant.
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.mcp_auth import VerticalApiKeyVerifier, authenticate_mcp_token_sync
from app.main import app


EXPECTED_TOOLS = {
    "get_company_overview",
    "search_contacts",
    "search_catalog",
    "list_quotes",
    "get_receivables_summary",
    "list_invoices",
    "get_invoice_xml",
    "get_fiscal_and_accounting_summary",
    "create_contact",
    "create_quote_from_text",
    "create_payment_link",
    "issue_dian_invoice_from_quote",
}


class _FakeExecResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class TestMcpAuthUnit:
    def test_authenticate_valid_api_key(self):
        session = MagicMock()
        api_key = SimpleNamespace(
            id=7, tenant_id=3, key="sk_live_abc123", label="Claude", is_active=True
        )
        tenant = SimpleNamespace(
            id=3,
            schema_name="emp_test",
            name="PyME Test",
            enabled_modules=["quotes", "dian_invoicing"],
            is_active=True,
        )
        session.exec.return_value = _FakeExecResult(api_key)
        session.get.return_value = tenant

        info = authenticate_mcp_token_sync("sk_live_abc123", session)
        assert info is not None
        assert info["tenant_id"] == 3
        assert info["schema_name"] == "emp_test"
        assert info["auth_type"] == "api_key"
        assert info["enabled_modules"] == ["quotes", "dian_invoicing"]

    def test_authenticate_revoked_or_missing_api_key(self):
        session = MagicMock()
        session.exec.return_value = _FakeExecResult(None)
        assert authenticate_mcp_token_sync("sk_live_revoked", session) is None
        assert authenticate_mcp_token_sync("", session) is None
        assert authenticate_mcp_token_sync("not-a-valid-jwt", session) is None

    def test_authenticate_inactive_tenant_rejected(self):
        session = MagicMock()
        api_key = SimpleNamespace(
            id=8, tenant_id=4, key="sk_live_inactive", label="Bot", is_active=True
        )
        tenant = SimpleNamespace(
            id=4,
            schema_name="emp_old",
            name="Inactiva",
            enabled_modules=[],
            is_active=False,
        )
        session.exec.return_value = _FakeExecResult(api_key)
        session.get.return_value = tenant
        assert authenticate_mcp_token_sync("sk_live_inactive", session) is None


class TestNativeMcpProtocol:
    """Verifica el endpoint /mcp real vía ASGI + FastAPI native app.mcp()."""

    @staticmethod
    def _parse_mcp_response(resp: httpx.Response) -> dict:
        ctype = resp.headers.get("content-type", "")
        if "text/event-stream" in ctype:
            for line in resp.text.splitlines():
                if line.startswith("data:"):
                    return json.loads(line[5:].strip())
            raise AssertionError(f"SSE sin payload data: {resp.text[:300]}")
        return resp.json()

    @staticmethod
    async def _run_mcp_session(fn):
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://localhost",
                timeout=20.0,
            ) as client:
                return await fn(client)

    def test_mcp_rejects_missing_and_invalid_tokens(self):
        async def _check(client: httpx.AsyncClient):
            headers = {
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            }
            payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            }
            r_no_auth = await client.post("/mcp", json=payload, headers=headers)
            assert r_no_auth.status_code == 401

            r_bad = await client.post(
                "/mcp",
                json=payload,
                headers={**headers, "Authorization": "Bearer sk_live_invalid_token"},
            )
            assert r_bad.status_code == 401

        with patch("app.main._run_startup_init", return_value=None), patch(
            "app.core.mcp_auth.authenticate_mcp_token_sync", return_value=None
        ):
            asyncio.run(self._run_mcp_session(_check))

    def test_mcp_initialize_lists_all_12_tools_without_internal_params(self):
        fake_info = {
            "tenant_id": 99,
            "schema_name": "emp_fake",
            "tenant_name": "Demo MCP",
            "enabled_modules": ["quotes", "dian_invoicing", "accounting", "crm_whatsapp"],
            "auth_type": "api_key",
            "api_key_id": 1,
            "label": "pytest",
        }

        async def _check(client: httpx.AsyncClient):
            headers = {
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "Authorization": "Bearer sk_live_valid_test",
            }
            r_init = await client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "pytest", "version": "1.0"},
                    },
                },
                headers=headers,
            )
            assert r_init.status_code == 200, r_init.text
            init_data = self._parse_mcp_response(r_init)
            assert init_data["result"]["serverInfo"]["name"] == "Vertical ERP Colombia"

            r_list = await client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                headers=headers,
            )
            assert r_list.status_code == 200, r_list.text
            tools = self._parse_mcp_response(r_list)["result"]["tools"]
            names = {t["name"] for t in tools}
            assert names == EXPECTED_TOOLS
            for tool in tools:
                props = (tool.get("inputSchema") or {}).get("properties") or {}
                assert "session" not in props, f"{tool['name']} expone session"
                assert "tenant" not in props, f"{tool['name']} expone tenant"
                assert "token" not in props, f"{tool['name']} expone token"

        with patch("app.main._run_startup_init", return_value=None), patch(
            "app.core.mcp_auth.authenticate_mcp_token_sync", return_value=fake_info
        ):
            asyncio.run(self._run_mcp_session(_check))

    def test_mcp_routes_not_swallowed_by_spa_and_openapi_clean(self):
        route_paths = {getattr(r, "path", "") for r in app.routes}
        assert "/mcp" in route_paths
        # /mcp must appear BEFORE catch-all /{full_path:path}
        ordered = [getattr(r, "path", "") for r in app.routes]
        assert ordered.index("/mcp") < ordered.index("/{full_path:path}")

    def test_mcp_issue_invoice_rejects_unapproved_quote(self):
        fake_info = {
            "tenant_id": 77,
            "schema_name": "emp_t77",
            "tenant_name": "PyME Factura",
            "enabled_modules": ["quotes", "dian_invoicing"],
            "auth_type": "api_key",
            "api_key_id": 2,
            "label": "pytest",
        }
        fake_tenant = SimpleNamespace(
            id=77,
            schema_name="emp_t77",
            name="PyME Factura",
            enabled_modules=["quotes", "dian_invoicing"],
            module_settings={},
            is_active=True,
            webhook_url=None,
            webhook_secret=None,
        )
        draft_quote = SimpleNamespace(id=5, status="draft", invoice_number=None)
        fake_session = MagicMock()
        fake_session.get.return_value = draft_quote

        from contextlib import contextmanager

        @contextmanager
        def _fake_ctx(required_module=None, required_modules=None):
            yield fake_tenant, fake_session

        async def _check(client: httpx.AsyncClient):
            headers = {
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "Authorization": "Bearer sk_live_t77",
            }
            r_call = await client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "issue_dian_invoice_from_quote",
                        "arguments": {"quote_id": 5},
                    },
                },
                headers=headers,
            )
            assert r_call.status_code == 200, r_call.text
            res = self._parse_mcp_response(r_call)["result"]
            text_out = "".join(c.get("text", "") for c in res.get("content", []))
            assert "approved" in text_out.lower()

        with patch("app.main._run_startup_init", return_value=None), patch(
            "app.core.mcp_auth.authenticate_mcp_token_sync", return_value=fake_info
        ), patch("app.mcp.server.tenant_mcp_session", _fake_ctx):
            asyncio.run(self._run_mcp_session(_check))


class TestApiKeysEndpointHardening:
    def test_legacy_api_key_endpoint_blocks_unauthenticated_when_tenant_has_users(self):
        from fastapi.testclient import TestClient
        from app.core.database import get_session

        fake_session = MagicMock()
        fake_session.get.return_value = SimpleNamespace(id=1, name="ConUsuarios")
        fake_session.exec.return_value = _FakeExecResult(SimpleNamespace(id=10))

        def _override_session():
            yield fake_session

        app.dependency_overrides[get_session] = _override_session
        try:
            with patch("app.main._run_startup_init", return_value=None):
                client = TestClient(app)
                resp = client.post("/api/v1/tenants/1/api-keys", params={"label": "intruder"})
                assert resp.status_code == 401
        finally:
            app.dependency_overrides.clear()

    def test_me_api_keys_requires_admin(self):
        from fastapi.testclient import TestClient

        with patch("app.main._run_startup_init", return_value=None):
            client = TestClient(app)
            assert client.get("/api/v1/tenants/me/api-keys").status_code == 401
            assert client.post("/api/v1/tenants/me/api-keys", json={"label": "x"}).status_code == 401
            assert client.delete("/api/v1/tenants/me/api-keys/1").status_code == 401

    def test_mcp_auth_uses_expire_on_commit_false(self):
        src = (BACKEND_DIR / "app" / "core" / "mcp_auth.py").read_text(encoding="utf-8")
        assert "Session(engine)" not in src
        assert "Session(engine, expire_on_commit=False)" in src
