import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from app.core.config import settings
from app.api import tenants
from app.api import invoices
from app.api import crm
from app.api import contacts
from app.api import ml
from app.api import inventory
from app.api import suppliers
from app.api import purchases
from app.api import accounting
from app.api import auth
from app.api import modules
from app.api import quotes
from app.api import catalog
from app.api import payments
from app.api import fiscal
from app.core.database import engine
from app.mcp import mount_vertical_mcp


def _run_startup_init():
    """
    Al arrancar el servidor:
    1. Adquirir advisory lock para evitar deadlocks entre workers concurrentes.
    2. Crear tablas de autenticación y migraciones multi-tenant si no existen.
    3. Cargar blacklist de tokens desde PostgreSQL a la caché en memoria.
    """
    from sqlmodel import Session
    from sqlalchemy import text
    from app.core.token_blacklist import token_blacklist

    with Session(engine) as session:
        session.execute(text("SELECT pg_advisory_lock(74829103)"))
        try:
            _run_startup_ddl(session, token_blacklist)
        except Exception:
            session.rollback()
            raise
        finally:
            session.execute(text("SELECT pg_advisory_unlock(74829103)"))
            session.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _run_startup_init()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="SaaS Vertical B2B Backend API — Facturación DIAN, CRM WhatsApp, Motor ML, Inventario, Contabilidad y MCP Nativo",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(tenants.router, prefix=f"{settings.API_V1_STR}/tenants", tags=["Tenants"])
app.include_router(contacts.router, prefix=f"{settings.API_V1_STR}/contacts", tags=["Contacts"])
app.include_router(invoices.router, prefix=f"{settings.API_V1_STR}/dian/invoices", tags=["DIAN Invoices"])
app.include_router(inventory.router, prefix=f"{settings.API_V1_STR}/inventory", tags=["Inventory"])
app.include_router(suppliers.router, prefix=f"{settings.API_V1_STR}/suppliers", tags=["Suppliers"])
app.include_router(purchases.router, prefix=f"{settings.API_V1_STR}/purchases", tags=["Purchases"])
app.include_router(accounting.router, prefix=f"{settings.API_V1_STR}/accounting", tags=["Accounting"])
app.include_router(crm.router, prefix=f"{settings.API_V1_STR}/crm", tags=["CRM"])
app.include_router(ml.router, prefix=f"{settings.API_V1_STR}/ml", tags=["Machine Learning Engine"])
app.include_router(modules.router, prefix=f"{settings.API_V1_STR}/modules", tags=["Tools & Modules"])
app.include_router(quotes.router, prefix=f"{settings.API_V1_STR}/quotes", tags=["Quotes"])
app.include_router(catalog.router, prefix=f"{settings.API_V1_STR}/catalog", tags=["Catalog"])
app.include_router(payments.router, prefix=f"{settings.API_V1_STR}/payments", tags=["Payments & Receivables"])
app.include_router(fiscal.router, prefix=f"{settings.API_V1_STR}/fiscal", tags=["Fiscal V2 (DIAN / Factus)"])
app.include_router(auth.router, prefix=f"{settings.API_V1_STR}/auth", tags=["Authentication"])

# Mount native FastAPI MCP server BEFORE static/SPA catch-all routes
if settings.MCP_ENABLED:
    mount_vertical_mcp(app)


def _run_startup_ddl(session, token_blacklist):
    """Ejecuta migraciones DDL idempotentes bajo advisory lock de PostgreSQL."""
    from sqlalchemy import text
    if True:
        # Asegurar columnas modulares en public.tenants
        session.execute(text("ALTER TABLE public.tenants ADD COLUMN IF NOT EXISTS webhook_secret VARCHAR;"))
        session.execute(text("ALTER TABLE public.tenants ADD COLUMN IF NOT EXISTS enabled_modules JSONB DEFAULT '[\"dian_invoicing\", \"accounting\", \"ml_leads\"]'::jsonb;"))
        session.execute(text("ALTER TABLE public.tenants ADD COLUMN IF NOT EXISTS module_settings JSONB DEFAULT '{}'::jsonb;"))
        session.execute(text("UPDATE public.tenants SET enabled_modules = '[\"dian_invoicing\", \"accounting\", \"ml_leads\"]'::jsonb WHERE enabled_modules IS NULL;"))
        session.execute(text("UPDATE public.tenants SET module_settings = '{}'::jsonb WHERE module_settings IS NULL;"))
        session.commit()
        
        # Crear tablas de auth en public schema
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.users (
                id SERIAL PRIMARY KEY,
                email VARCHAR UNIQUE NOT NULL,
                hashed_password VARCHAR NOT NULL,
                full_name VARCHAR NOT NULL,
                role VARCHAR DEFAULT 'viewer',
                tenant_id INTEGER REFERENCES public.tenants(id),
                is_active BOOLEAN DEFAULT TRUE,
                failed_login_attempts INTEGER DEFAULT 0,
                locked_until TIMESTAMP,
                created_at TIMESTAMP DEFAULT NOW()
            )
        '''))
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.refresh_tokens (
                id SERIAL PRIMARY KEY,
                token_hash VARCHAR NOT NULL,
                user_id INTEGER REFERENCES public.users(id),
                family_id VARCHAR NOT NULL,
                is_revoked BOOLEAN DEFAULT FALSE,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )
        '''))
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.token_blacklist (
                id SERIAL PRIMARY KEY,
                jti VARCHAR UNIQUE NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                blacklisted_at TIMESTAMP DEFAULT NOW()
            )
        '''))
        # Crear índices
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_users_email ON public.users(email)'))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_users_tenant ON public.users(tenant_id)'))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_refresh_tokens_hash ON public.refresh_tokens(token_hash)'))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_refresh_tokens_family ON public.refresh_tokens(family_id)'))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user ON public.refresh_tokens(user_id)'))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_token_blacklist_jti ON public.token_blacklist(jti)'))
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.password_reset_tokens (
                id SERIAL PRIMARY KEY,
                user_id INTEGER REFERENCES public.users(id),
                token_hash VARCHAR UNIQUE NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                used_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT NOW()
            )
        '''))
        session.execute(text('CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_hash ON public.password_reset_tokens(token_hash)'))
        
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.quotes (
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
            );
            CREATE INDEX IF NOT EXISTS idx_public_quotes_number ON public.quotes(quote_number);
            CREATE INDEX IF NOT EXISTS idx_public_quotes_status ON public.quotes(status);
            CREATE INDEX IF NOT EXISTS idx_public_quotes_contact ON public.quotes(contact_id);
        '''))
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.products (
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
            );
            ALTER TABLE public.products ADD COLUMN IF NOT EXISTS item_type VARCHAR DEFAULT 'product';
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS due_date TIMESTAMP;
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(12,2) DEFAULT 0;
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS payment_status VARCHAR DEFAULT 'pending';
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS retefuente_amount NUMERIC(12,2) DEFAULT 0;
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS reteica_amount NUMERIC(12,2) DEFAULT 0;
            ALTER TABLE IF EXISTS public.invoices ADD COLUMN IF NOT EXISTS net_receivable NUMERIC(12,2);
            ALTER TABLE IF EXISTS public.quotes ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;
            ALTER TABLE IF EXISTS public.quotes ADD COLUMN IF NOT EXISTS approval_token VARCHAR;
            ALTER TABLE IF EXISTS public.quotes ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP;
            ALTER TABLE IF EXISTS public.quotes ADD COLUMN IF NOT EXISTS approved_by_name VARCHAR;
        '''))
        session.execute(text('''
            CREATE TABLE IF NOT EXISTS public.payments (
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
            CREATE TABLE IF NOT EXISTS public.payment_links (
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
            ALTER TABLE IF EXISTS public.payment_links ADD COLUMN IF NOT EXISTS qr_payload TEXT;
            ALTER TABLE IF EXISTS public.payment_links ADD COLUMN IF NOT EXISTS qr_generated_at TIMESTAMP;
            ALTER TABLE IF EXISTS public.contacts ADD COLUMN IF NOT EXISTS ai_paused_until TIMESTAMP;

            CREATE TABLE IF NOT EXISTS public.whatsapp_messages (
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
            CREATE INDEX IF NOT EXISTS idx_public_wa_messages_contact ON public.whatsapp_messages(contact_id);
            CREATE INDEX IF NOT EXISTS idx_public_wa_messages_phone ON public.whatsapp_messages(phone_number);
            CREATE INDEX IF NOT EXISTS idx_public_wa_messages_meta_id ON public.whatsapp_messages(meta_message_id);

            CREATE TABLE IF NOT EXISTS public.ai_usage_logs (
                id SERIAL PRIMARY KEY,
                operation VARCHAR NOT NULL,
                media_hash VARCHAR NOT NULL,
                provider VARCHAR DEFAULT 'tesseract_local',
                cached_text TEXT,
                estimated_cost_usd DOUBLE PRECISION DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW()
            );
            CREATE INDEX IF NOT EXISTS idx_public_ai_usage_hash ON public.ai_usage_logs(media_hash);
            CREATE INDEX IF NOT EXISTS idx_public_ai_usage_created ON public.ai_usage_logs(created_at);

            CREATE TABLE IF NOT EXISTS public.credit_notes (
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
            CREATE TABLE IF NOT EXISTS public.support_documents (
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
            CREATE TABLE IF NOT EXISTS public.received_invoices (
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
            CREATE TABLE IF NOT EXISTS public.payroll_documents (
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
        '''))
        session.commit()
        
        # Cargar blacklist en caché
        token_blacklist.load_from_db(session)
        
        # Auto-migrar tablas en todos los schemas de tenants existentes
        tenants_res = session.execute(text("SELECT schema_name FROM public.tenants;")).fetchall()
        for row in tenants_res:
            schema = row[0]
            session.execute(text(f'''
                CREATE SCHEMA IF NOT EXISTS "{schema}";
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
                );
                ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS description TEXT;
                ALTER TABLE "{schema}".products ADD COLUMN IF NOT EXISTS item_type VARCHAR DEFAULT 'product';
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
                );
                
                CREATE INDEX IF NOT EXISTS idx_{schema}_products_sku ON "{schema}".products(sku);
                CREATE INDEX IF NOT EXISTS idx_{schema}_suppliers_nit ON "{schema}".suppliers(nit);
                CREATE INDEX IF NOT EXISTS idx_{schema}_movements_product ON "{schema}".inventory_movements(product_id);
                CREATE INDEX IF NOT EXISTS idx_{schema}_purchases_number ON "{schema}".purchases(purchase_number);
                CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_type ON "{schema}".accounting_entries(entry_type);
                CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_category ON "{schema}".accounting_entries(category);
                CREATE INDEX IF NOT EXISTS idx_{schema}_accounting_date ON "{schema}".accounting_entries(entry_date);
                CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_number ON "{schema}".quotes(quote_number);
                CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_status ON "{schema}".quotes(status);
                CREATE INDEX IF NOT EXISTS idx_{schema}_quotes_contact ON "{schema}".quotes(contact_id);

                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS due_date TIMESTAMP;
                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS amount_paid NUMERIC(12,2) DEFAULT 0;
                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS payment_status VARCHAR DEFAULT 'pending';
                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS retefuente_amount NUMERIC(12,2) DEFAULT 0;
                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS reteica_amount NUMERIC(12,2) DEFAULT 0;
                ALTER TABLE IF EXISTS "{schema}".invoices ADD COLUMN IF NOT EXISTS net_receivable NUMERIC(12,2);
                ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;
                ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approval_token VARCHAR;
                ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP;
                ALTER TABLE IF EXISTS "{schema}".quotes ADD COLUMN IF NOT EXISTS approved_by_name VARCHAR;
                ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS reference_number VARCHAR;
                ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS supplier_name VARCHAR;
                ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS supplier_nit VARCHAR;
                ALTER TABLE IF EXISTS "{schema}".accounting_entries ADD COLUMN IF NOT EXISTS retention_amount NUMERIC(12,2) DEFAULT 0;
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
                    created_at TIMESTAMP DEFAULT NOW()
                );

                CREATE INDEX IF NOT EXISTS idx_{schema}_payments_invoice ON "{schema}".payments(invoice_id);
                CREATE INDEX IF NOT EXISTS idx_{schema}_payments_quote ON "{schema}".payments(quote_id);
                CREATE INDEX IF NOT EXISTS idx_{schema}_payments_date ON "{schema}".payments(payment_date);
                CREATE INDEX IF NOT EXISTS idx_{schema}_payment_links_ref ON "{schema}".payment_links(reference);
                CREATE INDEX IF NOT EXISTS idx_{schema}_payment_links_status ON "{schema}".payment_links(status);
            '''))
        session.commit()

@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "version": settings.VERSION}

@app.get("/dev-dashboard", tags=["Dev Dashboard"], response_class=HTMLResponse)
def get_dev_dashboard():
    """
    Interfaz Gráfica Pedagógica de Aprendizaje para visualizar y probar el Motor ML y Backend.
    (Movido a /dev-dashboard para no colisionar con el SPA)
    """
    dashboard_path = os.path.join(os.path.dirname(__file__), "static", "dashboard.html")
    with open(dashboard_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

# ─── SPA Serving (Monorepo) ─────────────────────────────────────────────
# En producción, FastAPI sirve el build de React desde app/static/spa/.
# El frontend se construye con: cd frontend && npm run build
# Los archivos estáticos (JS, CSS, assets) se montan primero,
# y luego un catch-all devuelve index.html para client-side routing.
SPA_DIR = os.path.join(os.path.dirname(__file__), "static", "spa")

if os.path.isdir(SPA_DIR):
    from fastapi.staticfiles import StaticFiles
    
    # Montar assets estáticos del SPA (JS, CSS, images)
    assets_dir = os.path.join(SPA_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="spa-assets")
    
    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    @app.get("/{full_path:path}", response_class=HTMLResponse, include_in_schema=False)
    def serve_spa(full_path: str = ""):
        """
        Sirve el index.html del SPA para la raíz y cualquier ruta del cliente
        (React Router) excepto /api, /health, /docs, /dev-dashboard.
        """
        # Si la petición era para la API o MCP pero no hizo match con ningún router, retornar 404 JSON
        if (
            full_path.startswith("api/")
            or full_path == "api"
            or full_path == "mcp"
            or full_path.startswith("mcp/")
        ):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="API endpoint not found")

        if full_path:
            spa_root = os.path.realpath(SPA_DIR)
            candidate = os.path.realpath(os.path.join(SPA_DIR, full_path))
            if (candidate == spa_root or candidate.startswith(spa_root + os.sep)) and os.path.isfile(candidate):
                return FileResponse(candidate)

        index_path = os.path.join(SPA_DIR, "index.html")
        if os.path.isfile(index_path):
            with open(index_path, "r", encoding="utf-8") as f:
                return HTMLResponse(content=f.read())
        return HTMLResponse(content="<h1>SPA not built yet. Run: cd frontend && npm run build</h1>", status_code=503)
