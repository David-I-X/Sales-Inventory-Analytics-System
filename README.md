# Vertical

[![CI/CD Pipeline](https://github.com/David-I-X/Sales-Inventory-Analytics-System/actions/workflows/deploy.yml/badge.svg)](https://github.com/David-I-X/Sales-Inventory-Analytics-System/actions/workflows/deploy.yml)

**Vertical** (*Vertical OS / Vertical ERP*) es una plataforma SaaS multi-tenant diseñada para PyMEs colombianas en crecimiento (comercio, distribución, retail y servicios técnicos). Unifica CRM, cotizaciones, inventarios, compras, contabilidad, facturación electrónica DIAN (Factus API v2) y analítica predictiva con Machine Learning en una sola arquitectura modular.

---

## Caso de Estudio — Resumen para Reclutadores

- **Problema de negocio:** Las PyMEs y marketplaces colombianos suelen operar con hojas de cálculo aisladas para inventario, CRM y facturación, y en modelos de intermediación corren el riesgo de inflar contablemente sus ingresos con dinero de terceros.
- **Rol y contribuciones (Andrés David Aguirre — Economía + Ciencia de Datos):**
  - Diseño de la arquitectura funcional multi-tenant y catálogo de **10 módulos configurables por empresa** ([`backend/app/core/modules.py`](backend/app/core/modules.py)).
  - Definición del modelo contable y tributario DIAN (Factus API v2): separación explícita entre **mandato sin ingreso propio** (`auto_accounting=False`) y **comisión de plataforma** (`auto_accounting=True`), más anticipos bajo Concepto 1061/2020 DIAN.
  - Diseño de las reglas analíticas baseline de **Lead Scoring (RFM + estacionalidad de quincena)**, **pronóstico de demanda a 14 días** y clasificación NLP híbrida, dirigiendo la implementación asistida por agentes de IA y la validación de integración E2E con **ORVA / Tec360 Seguridad**.
- **Habilidades demostradas:** Modelado de datos relacional (`PostgreSQL 15` / `SQLModel`), lógica económica/DIAN, analítica comercial en Python, NLP (`sentence-transformers`), APIs REST (`FastAPI`), Docker/Caddy SSL y CI/CD en Oracle Cloud.
- **Transparencia técnica:** Los módulos `ml_leads` y `ml_inventory` operan hoy como baselines heurísticos determinísticos diseñados para generar valor sin histórico previo y listos para reentrenamiento conforme crece el volumen transaccional.

---

## Módulos y Capacidades

Vertical opera bajo un catálogo modular configurable por tenant ([`backend/app/core/modules.py`](backend/app/core/modules.py)), permitiendo activar o desactivar herramientas según la operación de cada empresa:

| Módulo | Slug | Capacidades principales | Rutas UI / API |
| :--- | :--- | :--- | :--- |
| **Dashboard Ejecutivo** | Core | KPIs financieros, flujo operativo, alertas predictivas e historial de facturación | `/` |
| **Facturación Electrónica DIAN** | `dian_invoicing` | Emisión fiscal vía Factus API v2, CUFE, código QR y descarga de PDF oficial | `/invoices` · `/api/v1/dian/invoices` |
| **Cotizaciones y Presupuestos** | `quotes` | Propuestas comerciales, actualización de ítems y conversión directa a factura DIAN | `/quotes` · `/api/v1/quotes` |
| **Contabilidad y Caja** | `accounting` | Control de flujo de caja, asientos automáticos de ingresos/gastos y balance mensual | `/accounting` · `/api/v1/accounting` |
| **Inventario y Stock Físico** | `inventory` | Catálogo de productos, existencias en bodega, alertas de stock mínimo y kardex | `/inventory` · `/api/v1/inventory` |
| **Compras a Proveedores** | `purchases` | Órdenes de compra, entradas a almacén, proveedores y cuentas por pagar *(requiere `inventory`)* | `/purchases` · `/api/v1/purchases` |
| **CRM WhatsApp Conversacional** | `crm_whatsapp` | Bandeja multicanal, clasificación de intenciones con NLP y embudo de contactos | `/contacts` · `/api/v1/crm` |
| **IA: Scoring de Oportunidades** | `ml_leads` | Modelo predictivo de propensión de compra para priorizar cierre de contactos | `/ml` · `/api/v1/ml` |
| **IA: Pronóstico de Demanda** | `ml_inventory` | Proyección matemática de demanda a 14 días y sugerencias de reabastecimiento *(requiere `inventory`)* | `/ml` · `/api/v1/ml` |
| **Administración y Módulos** | Core | Gestión de tenants, usuarios, seguridad JWT/RBAC, perfil y activación de módulos | `/modules`, `/users`, `/profile` |

---

## Stack Tecnológico

- **Backend:** Python 3.11, FastAPI, SQLModel, Alembic, PostgreSQL 15, Uvicorn, APScheduler.
- **Seguridad:** JWT (`python-jose`), hashing `bcrypt` (`passlib`), rotación de refresh tokens, blacklist en caché/PostgreSQL y bloqueo por intentos fallidos.
- **Machine Learning & NLP:** `scikit-learn`, `sentence-transformers`, `httpx`.
- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS v4 (`@tailwindcss/vite`), React Router v7, Tabler Icons, `oxlint`.
- **Infraestructura y Proxy:** Docker Compose, Caddy 2 (HTTPS automático con Let's Encrypt, cabeceras de seguridad, compresión `zstd`/`gzip`).
- **Integraciones:** Factus API v2 (DIAN Colombia — sandbox, producción y simulación).
- **CI/CD:** GitHub Actions ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)) con build/lint y despliegue automático vía SSH a Oracle Cloud.

---

## Identidad Visual y Sistema de Diseño

La interfaz de **Vertical** sigue la especificación documentada en [`DESIGN.md`](DESIGN.md) y los tokens de [`brand-workspace/brand-tokens.json`](brand-workspace/brand-tokens.json):

- **Enfoque Bimodal Equilibrado:** Light Mode (`#FFFFFF` / `#FAFAFA`) como base operativa para tablas y facturación, y Dark Mode (`#09090B` / `#111114`) con bordes finos de `1px` y paleta neutra **Zinc**.
- **Regla cromática `85 / 10 / 5`:** 85% superficies neutras, 10% tipografía/bordes y máximo 5% entre **Verde Esmeralda** (acciones primarias) y **Violeta Índigo** (`#7C3AED` / `#8B5CF6`, reservado para proyecciones y scoring ML).
- **Validaciones DIAN:** Badges sutiles con borde fino e ícono de verificación para no competir visualmente con los botones primarios.
- **Tipografía y precisión numérica:** `Geist` para interfaz y `Geist Mono` con `font-variant-numeric: tabular-nums` para cifras en COP, SKUs, códigos CUFE y métricas predictivas.
- **Activos y auditoría:** Isotipo y logotipos oficiales en [`frontend/public/brand/`](frontend/public/brand) y [`brand-workspace/assets-in/`](brand-workspace/assets-in); boards, capturas y reporte EGM en [`brand-workspace/deliverables/`](brand-workspace/deliverables).

---

## Estructura del Repositorio

```text
sas-vertical/
├── .github/workflows/deploy.yml   # Pipeline CI/CD (validación + deploy Oracle Cloud)
├── backend/
│   ├── app/
│   │   ├── api/                   # Endpoints FastAPI (auth, tenants, dian, crm, ml, inventory, etc.)
│   │   ├── core/                  # Config, DB pool, JWT, blacklist, catálogo de módulos y seguridad
│   │   ├── ml/                    # Feature engineering, lead scoring y demand forecast
│   │   ├── models/                # Modelos SQLModel (multi-tenant por schema)
│   │   ├── services/              # Integración DIAN/Factus, ML, NLP y webhooks
│   │   └── static/spa/            # Destino del build productivo del frontend (Vite)
│   ├── migrations/                # Migraciones Alembic
│   ├── tests/                     # Suite de pruebas con pytest
│   ├── docker-compose.yml         # PostgreSQL 15 local (puerto 5433)
│   ├── Dockerfile                 # Imagen Python 3.11 + Uvicorn (puerto 8080)
│   └── seed_demo.py               # Semilla de datos demo iniciales
├── frontend/
│   ├── public/brand/              # Logotipos, isotipos y favicon SVG oficiales
│   └── src/
│       ├── components/            # Layout, brand logo, theme toggle y UI compartida
│       ├── pages/                 # Vistas de módulos (Dashboard, Invoices, Quotes, ML, etc.)
│       ├── services/              # Clientes HTTP hacia /api/v1
│       └── styles/                # Tokens CSS y estilos base/componentes
├── brand-workspace/               # Tokens JSON, SVG maestros, boards y auditoría EGM
├── Caddyfile                      # Proxy inverso, SSL automático y headers de seguridad
├── DESIGN.md                      # Fuente de verdad del sistema de diseño de Vertical
├── deploy.sh                      # Script de despliegue en servidor Docker
└── docker-compose.prod.yml        # Orquestación producción (Caddy + Backend + PostgreSQL 15)
```

---

## Desarrollo Local

### Requisitos previos
- Python `3.11+`
- Node.js `20+` y `npm`
- Docker & Docker Compose (para PostgreSQL local)

### 1. Base de datos (PostgreSQL 15)

El [`backend/docker-compose.yml`](backend/docker-compose.yml) expone PostgreSQL en el puerto **`5433`** para evitar colisiones con instancias locales en `5432`:

```bash
docker compose -f backend/docker-compose.yml up -d
```

### 2. Backend (FastAPI)

```bash
cd backend
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
python seed_demo.py
uvicorn app.main:app --reload --port 8000
```

> [!NOTE]
> Por defecto, [`backend/app/core/config.py`](backend/app/core/config.py) apunta a `postgresql://sasadmin:saspassword@127.0.0.1:5433/sas_vertical` y al entorno sandbox de Factus. Puedes sobrescribir cualquier variable mediante `backend/.env`.

### 3. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Vite inicia en `http://localhost:5173` y redirige automáticamente `/api` y `/health` hacia `http://localhost:8000` ([`frontend/vite.config.ts`](frontend/vite.config.ts)).

Para generar el bundle productivo dentro de `backend/app/static/spa`:

```bash
cd frontend
npm run lint
npm run build
```

---

## Pruebas y Validación

### Backend (`pytest`)
```bash
cd backend
pytest
```

### Frontend (`oxlint` + TypeScript + Vite)
```bash
cd frontend
npm run lint
npm run build
```

---

## Despliegue en Producción

### Orquestación Docker (`docker-compose.prod.yml`)
1. Configura [`backend/.env.production`](backend/.env.production.example) con tus credenciales reales de base de datos, `JWT_SECRET_KEY`, Factus y `APP_DOMAIN`.
2. Ejecuta el script de despliegue o levanta los contenedores directamente:

```bash
./deploy.sh
# o manualmente:
docker compose -f docker-compose.prod.yml up -d --build
```

- **Caddy** escucha en `80`/`443`, gestiona certificados SSL automáticos cuando `APP_DOMAIN` está definido y hace proxy inverso hacia `backend:8080`.
- **FastAPI** sirve tanto la API (`/api/v1/*`) como la SPA compilada (`backend/app/static/spa`).

### Pipeline CI/CD (GitHub Actions)
Cada `git push` a `main` ejecuta en [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml):
1. **Build & Validate:** instala dependencias en `frontend/`, ejecuta `npm run build` (`tsc -b && vite build`) y valida sintaxis Python (`python -m py_compile backend/app/main.py`).
2. **Deploy to Production:** se conecta vía SSH al servidor Oracle Cloud, actualiza la rama `main` y reconstruye el servicio `backend` con `docker compose -f docker-compose.prod.yml up -d --build backend`.
