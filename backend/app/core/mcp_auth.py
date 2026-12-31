"""
mcp_auth.py — Autenticación multi-tenant para el servidor MCP nativo de FastAPI (app.mcp()).

Soporta:
- API Keys persistentes (`sk_live_...`) en `public.api_keys` (recomendado para agentes/n8n/empresas).
- JWT Bearer válidos (verificando `token_blacklist`).

Nota de seguridad:
Las dependencias `Depends()` de FastAPI NO se ejecutan en llamadas `@mcp.tool`.
Todo aislamiento multi-tenant (`SET search_path`) y validación de `enabled_modules`
se aplica explícitamente mediante `tenant_mcp_session(...)` en cada herramienta.
"""
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional, Tuple

from jose import JWTError, jwt
from sqlalchemy import text
from sqlmodel import Session, select

from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token

from app.core.config import settings
from app.core.database import engine
from app.core.tenant import ensure_tenant_schema_tables
from app.core.token_blacklist import token_blacklist
from app.models.tenant import ApiKey, Tenant


def authenticate_mcp_token_sync(token: str, session: Session) -> Optional[Dict[str, Any]]:
    """
    Valida un token Bearer (`sk_live_...` o JWT) y retorna los claims del tenant activo.
    Retorna `None` si el token es inválido, revocado o pertenece a un tenant inactivo.
    """
    raw = (token or "").strip()
    if not raw:
        return None

    # 1. API Key de empresa (sistema-a-sistema / agentes IA / MCP)
    if raw.startswith("sk_live_"):
        api_key = session.exec(
            select(ApiKey).where(ApiKey.key == raw, ApiKey.is_active == True)
        ).first()
        if not api_key:
            return None
        tenant = session.get(Tenant, api_key.tenant_id)
        if not tenant or not tenant.is_active:
            return None
        return {
            "tenant_id": int(tenant.id),
            "schema_name": tenant.schema_name,
            "tenant_name": tenant.name,
            "enabled_modules": list(tenant.enabled_modules or []),
            "auth_type": "api_key",
            "api_key_id": api_key.id,
            "label": api_key.label,
        }

    # 2. JWT Bearer de usuario humano
    try:
        payload = jwt.decode(
            raw, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        email = payload.get("sub")
        jti = payload.get("jti")
        tenant_id = payload.get("tenant_id")
        if not email or not jti or not tenant_id:
            return None
        if token_blacklist.is_blacklisted(jti, session):
            return None
        tenant = session.get(Tenant, int(tenant_id))
        if not tenant or not tenant.is_active:
            return None
        return {
            "tenant_id": int(tenant.id),
            "schema_name": tenant.schema_name,
            "tenant_name": tenant.name,
            "enabled_modules": list(tenant.enabled_modules or []),
            "auth_type": "jwt",
            "user_email": email,
        }
    except (JWTError, ValueError, TypeError):
        return None


class VerticalApiKeyVerifier(TokenVerifier):
    """Verificador Bearer nativo de FastMCP para Vertical SaaS multi-tenant."""

    async def verify_token(self, token: str) -> Optional[AccessToken]:
        with Session(engine, expire_on_commit=False) as session:
            info = authenticate_mcp_token_sync(token, session)
            if not info:
                return None
            return AccessToken(
                token=token,
                client_id=f"tenant:{info['tenant_id']}",
                scopes=list(info["enabled_modules"]),
                subject=str(info.get("user_email") or info.get("label") or f"tenant:{info['tenant_id']}"),
                claims=info,
            )


@contextmanager
def tenant_mcp_session(
    required_module: Optional[str] = None,
    required_modules: Optional[list[str]] = None,
) -> Iterator[Tuple[Tenant, Session]]:
    """
    Abre una sesión SQLModel aislada en el schema PostgreSQL del tenant autenticado vía MCP.
    Siempre re-lee `enabled_modules` frescos de BD para que activar/desactivar módulos
    surta efecto inmediato sin rotar la API Key.
    """
    access_token = get_access_token()
    if access_token is None or not access_token.claims:
        raise ValueError("No hay contexto de autenticación MCP válido.")

    tenant_id = access_token.claims.get("tenant_id")
    if not tenant_id:
        raise ValueError("El token MCP no contiene un tenant_id válido.")

    with Session(engine, expire_on_commit=False) as session:
        tenant = session.get(Tenant, int(tenant_id))
        if not tenant or not tenant.is_active:
            raise ValueError("La empresa asociada a esta API Key no existe o está inactiva.")

        enabled = set(tenant.enabled_modules or [])
        checks: list[str] = []
        if required_module:
            checks.append(required_module)
        if required_modules:
            checks.extend(required_modules)

        for mod in checks:
            if mod not in enabled:
                raise ValueError(
                    f"El módulo '{mod}' no está activo para {tenant.name}. "
                    "Actívalo en Paquetes y Módulos antes de usar esta herramienta."
                )

        ensure_tenant_schema_tables(tenant.schema_name, session)
        session.execute(text(f'SET search_path TO "{tenant.schema_name}", public'))
        try:
            yield tenant, session
        finally:
            try:
                session.execute(text("SET search_path TO public"))
            except Exception:
                pass
