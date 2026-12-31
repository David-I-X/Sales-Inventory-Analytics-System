from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Header, status
from jose import JWTError, jwt
from sqlmodel import Session, select
from sqlalchemy import text
from app.core.config import settings
from app.core.database import get_session, engine
from app.core.auth import get_current_admin
from app.core.token_blacklist import token_blacklist
from app.models.tenant import Tenant, ApiKey
from app.models.user import User
from app.schemas.tenant import (
    TenantCreate,
    TenantResponse,
    ApiKeyCreate,
    ApiKeyListItem,
    ApiKeyResponse,
    WebhookUpdate,
)
from app.core.tenant import get_tenant_by_api_key
from sqlmodel import SQLModel
import secrets

router = APIRouter()

@router.post("/register", response_model=TenantResponse)
def register_tenant(tenant_in: TenantCreate, session: Session = Depends(get_session)):
    """
    Registers a new tenant and creates their isolated schema with all business tables.
    """
    # Validate schema_name is alphanumeric (prevent SQL injection)
    if not tenant_in.schema_name.replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Schema name must be alphanumeric (underscores allowed)")
    
    # Check if schema exists
    statement = select(Tenant).where(Tenant.schema_name == tenant_in.schema_name)
    if session.exec(statement).first():
        raise HTTPException(status_code=400, detail="Schema name already in use")
    
    # Create tenant in public schema
    webhook_secret = secrets.token_urlsafe(32)
    init_modules = tenant_in.enabled_modules or ["dian_invoicing", "accounting", "ml_leads"]
    tenant = Tenant(
        name=tenant_in.name,
        schema_name=tenant_in.schema_name,
        plan=tenant_in.plan,
        webhook_secret=webhook_secret,
        enabled_modules=init_modules
    )
    session.add(tenant)
    session.flush()
    session.commit()
    
    # Create PostgreSQL schema for tenant isolation
    session.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{tenant.schema_name}"'))
    session.commit()
    
    # Create tenant-specific tables using raw DDL
    # This is more reliable than SQLModel.metadata.create_all with search_path tricks
    schema = tenant.schema_name
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".contacts (
            id SERIAL PRIMARY KEY,
            name VARCHAR NOT NULL,
            phone VARCHAR UNIQUE,
            email VARCHAR,
            whatsapp_id VARCHAR,
            funnel_stage VARCHAR DEFAULT 'new',
            lead_score FLOAT DEFAULT 0.0,
            metadata JSONB,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".products (
            id SERIAL PRIMARY KEY,
            sku VARCHAR UNIQUE NOT NULL,
            name VARCHAR NOT NULL,
            description TEXT,
            category VARCHAR,
            item_type VARCHAR DEFAULT 'product',
            unit_measure VARCHAR DEFAULT 'unidad',
            sale_price NUMERIC(12,2) DEFAULT 0,
            cost_price NUMERIC(12,2) DEFAULT 0,
            current_stock INTEGER DEFAULT 0,
            min_stock INTEGER DEFAULT 5,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".suppliers (
            id SERIAL PRIMARY KEY,
            name VARCHAR NOT NULL,
            nit VARCHAR,
            phone VARCHAR,
            email VARCHAR,
            address VARCHAR,
            contact_person VARCHAR,
            notes TEXT,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".inventory_movements (
            id SERIAL PRIMARY KEY,
            product_id INTEGER REFERENCES "{schema}".products(id),
            movement_type VARCHAR NOT NULL,
            quantity INTEGER NOT NULL,
            unit_cost NUMERIC(12,2) DEFAULT 0,
            reference_type VARCHAR DEFAULT 'manual',
            reference_id INTEGER,
            notes TEXT,
            created_by VARCHAR,
            created_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".purchases (
            id SERIAL PRIMARY KEY,
            supplier_id INTEGER REFERENCES "{schema}".suppliers(id),
            purchase_number VARCHAR NOT NULL,
            items JSONB DEFAULT '[]',
            subtotal NUMERIC(12,2) DEFAULT 0,
            tax NUMERIC(12,2) DEFAULT 0,
            total NUMERIC(12,2) DEFAULT 0,
            notes TEXT,
            created_by VARCHAR,
            created_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".accounting_entries (
            id SERIAL PRIMARY KEY,
            entry_type VARCHAR NOT NULL,
            amount NUMERIC(12,2) NOT NULL,
            category VARCHAR NOT NULL,
            description TEXT NOT NULL,
            reference_type VARCHAR,
            reference_id INTEGER,
            entry_date TIMESTAMP DEFAULT NOW(),
            created_by VARCHAR,
            created_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".quotes (
            id SERIAL PRIMARY KEY,
            quote_number VARCHAR NOT NULL,
            contact_id INTEGER,
            title VARCHAR DEFAULT 'Cotización de Servicios / Productos',
            status VARCHAR DEFAULT 'draft',
            subtotal NUMERIC(12,2) DEFAULT 0,
            tax_rate NUMERIC(5,2) DEFAULT 0.19,
            tax NUMERIC(12,2) DEFAULT 0,
            discount NUMERIC(12,2) DEFAULT 0,
            total NUMERIC(12,2) DEFAULT 0,
            items JSONB DEFAULT '[]',
            terms TEXT,
            notes TEXT,
            issued_at TIMESTAMP DEFAULT NOW(),
            valid_until TIMESTAMP DEFAULT (NOW() + INTERVAL '15 days'),
            updated_at TIMESTAMP DEFAULT NOW(),
            invoice_id INTEGER,
            invoice_number VARCHAR
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".invoices (
            id SERIAL PRIMARY KEY,
            contact_id INTEGER REFERENCES "{schema}".contacts(id),
            invoice_number VARCHAR NOT NULL,
            cufe VARCHAR,
            dian_status VARCHAR DEFAULT 'draft',
            subtotal NUMERIC(12,2) DEFAULT 0,
            tax NUMERIC(12,2) DEFAULT 0,
            total NUMERIC(12,2) DEFAULT 0,
            line_items JSONB DEFAULT '[]',
            dian_response JSONB,
            issued_at TIMESTAMP DEFAULT NOW(),
            dian_responded_at TIMESTAMP
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".transactions (
            id SERIAL PRIMARY KEY,
            invoice_id INTEGER REFERENCES "{schema}".invoices(id),
            contact_id INTEGER REFERENCES "{schema}".contacts(id),
            type VARCHAR DEFAULT 'sale',
            amount NUMERIC(12,2) DEFAULT 0,
            payment_method VARCHAR DEFAULT 'cash',
            date TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".ml_alerts (
            id SERIAL PRIMARY KEY,
            alert_type VARCHAR NOT NULL,
            message TEXT NOT NULL,
            data JSONB DEFAULT '{{}}',
            is_read BOOLEAN DEFAULT FALSE,
            generated_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS "{schema}".ml_model_registry (
            id SERIAL PRIMARY KEY,
            model_name VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            file_path VARCHAR NOT NULL,
            metrics JSONB DEFAULT '{{}}',
            status VARCHAR DEFAULT 'active',
            trained_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # Create indexes
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_contacts_phone ON "{schema}".contacts(phone)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_invoices_number ON "{schema}".invoices(invoice_number)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_invoices_cufe ON "{schema}".invoices(cufe)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_products_sku ON "{schema}".products(sku)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_suppliers_nit ON "{schema}".suppliers(nit)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_movements_product ON "{schema}".inventory_movements(product_id)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_purchases_number ON "{schema}".purchases(purchase_number)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_type ON "{schema}".accounting_entries(entry_type)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_category ON "{schema}".accounting_entries(category)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_date ON "{schema}".accounting_entries(entry_date)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_number ON "{schema}".quotes(quote_number)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_status ON "{schema}".quotes(status)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_contact ON "{schema}".quotes(contact_id)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_ml_alerts_type ON "{schema}".ml_alerts(alert_type)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS idx_{schema}_ml_alerts_is_read ON "{schema}".ml_alerts(is_read)'))
    
    session.commit()
    
    return tenant

def _mask_api_key(raw_key: str) -> str:
    if len(raw_key) <= 16:
        return f"{raw_key[:6]}••••"
    return f"{raw_key[:12]}••••{raw_key[-4:]}"


def _require_tenant_admin_bearer(
    authorization: Optional[str],
    tenant_id: int,
    session: Session,
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Este tenant ya tiene usuarios registrados. Autentícate como admin con Bearer Token.",
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        email = payload.get("sub")
        jti = payload.get("jti")
        if not email or not jti:
            raise HTTPException(status_code=401, detail="Token inválido")
        if token_blacklist.is_blacklisted(jti, session):
            raise HTTPException(status_code=401, detail="Token revocado")
    except JWTError:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    user = session.exec(select(User).where(User.email == email)).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Usuario inactivo o no encontrado")
    if user.tenant_id != tenant_id or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un administrador de este tenant puede generar API Keys.",
        )
    return user


@router.get("/me/api-keys", response_model=List[ApiKeyListItem])
def list_my_api_keys(
    current_user: User = Depends(get_current_admin),
    session: Session = Depends(get_session),
):
    """Lista las API Keys del tenant actual (enmascaradas) para autogestión de integraciones y MCP."""
    rows = session.exec(
        select(ApiKey)
        .where(ApiKey.tenant_id == current_user.tenant_id)
        .order_by(ApiKey.created_at.desc())
    ).all()
    return [
        ApiKeyListItem(
            id=k.id,
            label=k.label,
            key_preview=_mask_api_key(k.key),
            is_active=bool(k.is_active),
            created_at=k.created_at,
        )
        for k in rows
        if k.id is not None
    ]


@router.post("/me/api-keys", response_model=ApiKeyResponse)
def create_my_api_key(
    payload: ApiKeyCreate,
    current_user: User = Depends(get_current_admin),
    session: Session = Depends(get_session),
):
    """Genera una nueva API Key `sk_live_...` para el tenant del admin autenticado."""
    label = (payload.label or "Integración MCP / API").strip()[:80]
    raw_key = f"sk_live_{secrets.token_urlsafe(24)}"
    api_key = ApiKey(
        tenant_id=current_user.tenant_id,
        key=raw_key,
        label=label,
    )
    session.add(api_key)
    session.flush()
    session.commit()
    return ApiKeyResponse(
        id=api_key.id,
        key=raw_key,
        label=api_key.label,
        created_at=api_key.created_at,
    )


@router.delete("/me/api-keys/{key_id}")
def revoke_my_api_key(
    key_id: int,
    current_user: User = Depends(get_current_admin),
    session: Session = Depends(get_session),
):
    """Revoca inmediatamente una API Key perteneciente al tenant del admin autenticado."""
    api_key = session.exec(
        select(ApiKey).where(
            ApiKey.id == key_id,
            ApiKey.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not api_key:
        raise HTTPException(status_code=404, detail="API Key no encontrada.")
    api_key.is_active = False
    session.add(api_key)
    session.commit()
    return {"status": "revoked", "id": key_id}


@router.post("/{tenant_id}/api-keys", response_model=ApiKeyResponse)
def generate_api_key(
    tenant_id: int,
    label: str = "default",
    authorization: Optional[str] = Header(default=None),
    session: Session = Depends(get_session),
):
    """
    Generates a new API Key for a tenant.
    Bootstrap allowed only when the tenant has no users yet; otherwise requires
    an admin Bearer token belonging to the same tenant.
    """
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    existing_user = session.exec(
        select(User).where(User.tenant_id == tenant_id)
    ).first()
    if existing_user is not None:
        _require_tenant_admin_bearer(authorization, tenant_id, session)

    raw_key = f"sk_live_{secrets.token_urlsafe(24)}"
    api_key = ApiKey(tenant_id=tenant.id, key=raw_key, label=label)
    session.add(api_key)
    session.flush()
    session.commit()

    return ApiKeyResponse(
        id=api_key.id,
        key=raw_key,
        label=api_key.label,
        created_at=api_key.created_at,
    )

@router.get("/me", response_model=TenantResponse)
def get_current_tenant(tenant: Tenant = Depends(get_tenant_by_api_key)):
    """
    Gets information about the current tenant, authenticated by API Key.
    """
    return tenant

@router.patch("/me/webhook", response_model=TenantResponse)
def update_webhook(webhook_in: WebhookUpdate, tenant: Tenant = Depends(get_tenant_by_api_key), session: Session = Depends(get_session)):
    """
    Updates the webhook URL for the current tenant.
    """
    tenant.webhook_url = webhook_in.webhook_url
    session.add(tenant)
    session.flush()
    session.commit()
    return tenant
