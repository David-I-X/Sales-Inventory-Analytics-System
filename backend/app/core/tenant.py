from typing import Optional
from fastapi import Header, HTTPException, Depends, Security
from fastapi.security import APIKeyHeader
from sqlmodel import Session, select
from sqlalchemy import text
from app.core.database import get_session
from app.models.tenant import Tenant, ApiKey
from app.core.auth import oauth2_scheme, get_current_user
from app.models.user import User
from jose import jwt, JWTError
from app.core.config import settings
from app.core.token_blacklist import token_blacklist

api_key_header = APIKeyHeader(name="x-api-key", auto_error=True)

_verified_schemas = set()

def ensure_tenant_schema_tables(schema: str, session: Session):
    if schema in _verified_schemas:
        return
    session.execute(text(f'''
        CREATE SCHEMA IF NOT EXISTS "{schema}";
        CREATE TABLE IF NOT EXISTS "{schema}".products (
            id SERIAL PRIMARY KEY,
            sku VARCHAR UNIQUE NOT NULL,
            name VARCHAR NOT NULL,
            description TEXT,
            category VARCHAR,
            unit_measure VARCHAR DEFAULT 'unidad',
            sale_price NUMERIC(12,2) DEFAULT 0,
            cost_price NUMERIC(12,2) DEFAULT 0,
            current_stock INTEGER DEFAULT 0,
            min_stock INTEGER DEFAULT 5,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS description TEXT;
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS unit_measure VARCHAR DEFAULT 'unidad';
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS sale_price NUMERIC(12,2) DEFAULT 0;
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS cost_price NUMERIC(12,2) DEFAULT 0;
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS current_stock INTEGER DEFAULT 0;
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS min_stock INTEGER DEFAULT 5;
        ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();
        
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
        );
        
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
        );
        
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
        );
        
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
        );

        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS due_date TIMESTAMP;
        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(12,2) DEFAULT 0;
        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS payment_status VARCHAR DEFAULT 'pending';
        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS retefuente_amount NUMERIC(12,2) DEFAULT 0;
        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS reteica_amount NUMERIC(12,2) DEFAULT 0;
        ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS net_receivable NUMERIC(12,2);
        ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS reference_number VARCHAR;
        ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS supplier_name VARCHAR;
        ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS supplier_nit VARCHAR;
        ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS retention_amount NUMERIC(12,2) DEFAULT 0;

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
            invoice_number VARCHAR,
            version INTEGER DEFAULT 1,
            approval_token VARCHAR,
            approved_at TIMESTAMP,
            approved_by_name VARCHAR
        );
        ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;
        ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approval_token VARCHAR;
        ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP;
        ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approved_by_name VARCHAR;

        CREATE TABLE IF NOT EXISTS "{schema}".payments (
            id SERIAL PRIMARY KEY,
            payment_number VARCHAR NOT NULL,
            contact_id INTEGER,
            quote_id INTEGER,
            invoice_id INTEGER,
            payment_type VARCHAR DEFAULT 'payment',
            amount NUMERIC(12,2) NOT NULL,
            payment_method VARCHAR DEFAULT 'factus_pay',
            status VARCHAR DEFAULT 'confirmed',
            reference VARCHAR,
            notes TEXT,
            payment_date TIMESTAMP DEFAULT NOW(),
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS "{schema}".payment_links (
            id SERIAL PRIMARY KEY,
            reference VARCHAR UNIQUE NOT NULL,
            provider VARCHAR DEFAULT 'factus_pay',
            contact_id INTEGER,
            quote_id INTEGER,
            invoice_id INTEGER,
            amount NUMERIC(12,2) NOT NULL,
            currency VARCHAR DEFAULT 'COP',
            description TEXT NOT NULL,
            payment_url TEXT NOT NULL,
            status VARCHAR DEFAULT 'pending',
            expires_at TIMESTAMP NOT NULL,
            paid_at TIMESTAMP,
            payment_id INTEGER,
            qr_payload TEXT,
            qr_generated_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW()
        );
        ALTER TABLE IF EXISTS "{schema}".payment_links ADD COLUMN IF NOT EXISTS qr_payload TEXT;
        ALTER TABLE IF EXISTS "{schema}".payment_links ADD COLUMN IF NOT EXISTS qr_generated_at TIMESTAMP;
        ALTER TABLE IF EXISTS "{schema}".contacts ADD COLUMN IF NOT EXISTS ai_paused_until TIMESTAMP;

        CREATE TABLE IF NOT EXISTS "{schema}".whatsapp_messages (
            id SERIAL PRIMARY KEY,
            contact_id INTEGER,
            phone_number VARCHAR NOT NULL,
            direction VARCHAR NOT NULL,
            sender_type VARCHAR DEFAULT 'customer',
            message_type VARCHAR DEFAULT 'text',
            body TEXT NOT NULL,
            media_url TEXT,
            meta_message_id VARCHAR,
            intent VARCHAR,
            confidence DOUBLE PRECISION,
            delivery_mode VARCHAR DEFAULT 'sandbox',
            status VARCHAR DEFAULT 'received',
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_{schema}_payments_invoice ON "{schema}".payments(invoice_id);
        CREATE INDEX IF NOT EXISTS idx_{schema}_payments_quote ON "{schema}".payments(quote_id);
        CREATE INDEX IF NOT EXISTS idx_{schema}_payments_date ON "{schema}".payments(payment_date);
        CREATE INDEX IF NOT EXISTS idx_{schema}_payment_links_ref ON "{schema}".payment_links(reference);
        CREATE INDEX IF NOT EXISTS idx_{schema}_payment_links_status ON "{schema}".payment_links(status);
        CREATE INDEX IF NOT EXISTS idx_{schema}_wa_messages_contact ON "{schema}".whatsapp_messages(contact_id);
        CREATE INDEX IF NOT EXISTS idx_{schema}_wa_messages_phone ON "{schema}".whatsapp_messages(phone_number);
        CREATE INDEX IF NOT EXISTS idx_{schema}_wa_messages_meta_id ON "{schema}".whatsapp_messages(meta_message_id);

        CREATE TABLE IF NOT EXISTS "{schema}".ai_usage_logs (
            id SERIAL PRIMARY KEY,
            operation VARCHAR NOT NULL,
            media_hash VARCHAR NOT NULL,
            provider VARCHAR DEFAULT 'tesseract_local',
            cached_text TEXT,
            estimated_cost_usd DOUBLE PRECISION DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_{schema}_ai_usage_hash ON "{schema}".ai_usage_logs(media_hash);
        CREATE INDEX IF NOT EXISTS idx_{schema}_ai_usage_created ON "{schema}".ai_usage_logs(created_at);

        CREATE TABLE IF NOT EXISTS "{schema}".credit_notes (
            id SERIAL PRIMARY KEY,
            credit_note_number VARCHAR NOT NULL,
            invoice_id INTEGER NOT NULL,
            invoice_number VARCHAR NOT NULL,
            contact_id INTEGER,
            correction_concept_code VARCHAR DEFAULT '1',
            reason TEXT NOT NULL,
            subtotal NUMERIC(12,2) DEFAULT 0,
            tax NUMERIC(12,2) DEFAULT 0,
            total NUMERIC(12,2) DEFAULT 0,
            items JSONB DEFAULT '[]',
            cude VARCHAR,
            dian_status VARCHAR DEFAULT 'accepted',
            dian_response JSONB,
            issued_at TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "{schema}".support_documents (
            id SERIAL PRIMARY KEY,
            document_number VARCHAR NOT NULL,
            supplier_name VARCHAR NOT NULL,
            supplier_nit VARCHAR NOT NULL,
            supplier_email VARCHAR,
            supplier_phone VARCHAR,
            payment_method_code VARCHAR DEFAULT '10',
            subtotal NUMERIC(12,2) DEFAULT 0,
            retefuente_amount NUMERIC(12,2) DEFAULT 0,
            total NUMERIC(12,2) DEFAULT 0,
            items JSONB DEFAULT '[]',
            cuds VARCHAR,
            dian_status VARCHAR DEFAULT 'accepted',
            dian_response JSONB,
            accounting_entry_id INTEGER,
            issued_at TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "{schema}".received_invoices (
            id SERIAL PRIMARY KEY,
            supplier_name VARCHAR NOT NULL,
            supplier_nit VARCHAR NOT NULL,
            invoice_number VARCHAR NOT NULL,
            cufe VARCHAR,
            issue_date TIMESTAMP DEFAULT NOW(),
            due_date TIMESTAMP,
            total NUMERIC(12,2) DEFAULT 0,
            is_credit BOOLEAN DEFAULT TRUE,
            events JSONB DEFAULT '[]',
            radian_status VARCHAR DEFAULT 'pending',
            accounting_entry_id INTEGER,
            created_at TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "{schema}".payroll_documents (
            id SERIAL PRIMARY KEY,
            payroll_number VARCHAR NOT NULL,
            period_month VARCHAR NOT NULL,
            employee_name VARCHAR NOT NULL,
            employee_document VARCHAR NOT NULL,
            employee_email VARCHAR,
            contract_type VARCHAR DEFAULT 'indefinido',
            base_salary NUMERIC(12,2) DEFAULT 0,
            days_worked INTEGER DEFAULT 30,
            transport_allowance NUMERIC(12,2) DEFAULT 0,
            overtime_amount NUMERIC(12,2) DEFAULT 0,
            bonuses NUMERIC(12,2) DEFAULT 0,
            health_deduction NUMERIC(12,2) DEFAULT 0,
            pension_deduction NUMERIC(12,2) DEFAULT 0,
            other_deductions NUMERIC(12,2) DEFAULT 0,
            total_accrued NUMERIC(12,2) DEFAULT 0,
            total_deductions NUMERIC(12,2) DEFAULT 0,
            net_pay NUMERIC(12,2) DEFAULT 0,
            cune VARCHAR,
            dian_status VARCHAR DEFAULT 'accepted',
            dian_response JSONB,
            accounting_entry_id INTEGER,
            issued_at TIMESTAMP DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_{schema}_cn_invoice ON "{schema}".credit_notes(invoice_id);
        CREATE INDEX IF NOT EXISTS idx_{schema}_dse_nit ON "{schema}".support_documents(supplier_nit);
        CREATE INDEX IF NOT EXISTS idx_{schema}_radian_status ON "{schema}".received_invoices(radian_status);
        CREATE INDEX IF NOT EXISTS idx_{schema}_payroll_period ON "{schema}".payroll_documents(period_month);
    '''))
    session.commit()
    _verified_schemas.add(schema)

def get_tenant_by_api_key_sync(
    x_api_key: str,
    session: Session
) -> Tenant:
    # First find the api key
    statement = select(ApiKey).where(ApiKey.key == x_api_key, ApiKey.is_active == True)
    api_key = session.exec(statement).first()
    
    if not api_key:
        raise HTTPException(status_code=401, detail="Invalid API Key")
        
    # Get tenant
    tenant = session.get(Tenant, api_key.tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=401, detail="Tenant inactive or not found")
        
    # Ensure schema tables exist
    ensure_tenant_schema_tables(tenant.schema_name, session)
        
    # Set search_path for this connection context
    session.execute(text(f"SET search_path TO {tenant.schema_name}, public"))
    
    return tenant

def get_tenant_flexible(
    x_api_key: Optional[str] = Security(APIKeyHeader(name="x-api-key", auto_error=False)),
    token: Optional[str] = Depends(oauth2_scheme),
    session: Session = Depends(get_session)
) -> Tenant:
    """
    Dependency compuesta: acepta autenticación por API Key O JWT.
    - API Key: para integraciones sistema-a-sistema (ej: Tec360)
    - JWT: para usuarios humanos desde la UI
    """
    # Opción 1: API Key
    if x_api_key:
        return get_tenant_by_api_key_sync(x_api_key, session)
    
    # Opción 2: JWT Bearer Token
    if token:
        try:
            payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
            email = payload.get("sub")
            jti = payload.get("jti")
            tenant_id = payload.get("tenant_id")
            
            if not email or not jti or not tenant_id:
                raise HTTPException(status_code=401, detail="Token inválido")
            
            # Verificar blacklist
            if token_blacklist.is_blacklisted(jti, session):
                raise HTTPException(status_code=401, detail="Token revocado")
            
            tenant = session.get(Tenant, tenant_id)
            if not tenant or not tenant.is_active:
                raise HTTPException(status_code=401, detail="Tenant inactivo o no encontrado")
            
            ensure_tenant_schema_tables(tenant.schema_name, session)
            session.execute(text(f"SET search_path TO {tenant.schema_name}, public"))
            return tenant
        except JWTError:
            raise HTTPException(status_code=401, detail="Token inválido o expirado")
    
    raise HTTPException(
        status_code=401,
        detail="Se requiere autenticación: API Key (x-api-key) o Bearer Token"
    )

def get_tenant_by_api_key(
    tenant: Tenant = Depends(get_tenant_flexible)
) -> Tenant:
    return tenant
