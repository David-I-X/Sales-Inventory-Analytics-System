# Entrega `brandingwork`: Rediseño de Organización e IA — Vertical

- **Fecha:** 2026-12-30
- **Documento estratégico base:** `Estrategia_SaaS_Vertical_PyME_Colombia.docx`
- **Constitución de diseño:** [DESIGN.md](../../DESIGN.md)
- **Veredicto Goldfish (`egm-brand-visual` Ronda 4):** **`[PASS]`** (`BLOCKER: 0 | MAJOR: 0 | MINOR: 3`) — conversación `cc1ce4ab-8166-484c-af09-41c63b3ba8b5`
- **URL en producción verificada:** `https://vertical-co.duckdns.org` (commit `75edb0d`)

---

## 1. Motivación desde el Documento Estratégico
El informe estratégico para PyMEs en Colombia plantea que el usuario dueño o administrador no entra al ERP para mirar gráficos históricos: entra cada mañana a **destrabar plata en juego** (mensajes de WhatsApp, cotizaciones quietas, cartera vencida y cumplimiento DIAN / contador). La organización anterior dispersaba esas tareas en un menú plano y daba protagonismo prematuro a módulos de inventario `$ 0` o analítica ML incluso en empresas de servicios.

## 2. Nueva Arquitectura de Información Implementada

### Navegación Lateral (`frontend/src/components/layout/Sidebar.tsx`)
1. **Comercial & Cobro** *(flujo diario — Cuarteto Ganador)*: `Hoy`, `WhatsApp & IA`, `Cotizaciones`, `Cartera y Cobros`, `Clientes`.
2. **Fiscal & Contable** *(cumplimiento DIAN y contador externo)*: `Facturas DIAN`, `Centro Fiscal`, `Contabilidad`.
3. **Bodega & Stock** *(condicional a `inventory` / `purchases`)*: `Inventario`, `Compras`.
4. **Inteligencia** *(condicional a `ml_leads` / `ml_inventory`, separado de Sistema)*: `Motor Predictivo IA`.
5. **Sistema**: `Paquetes y Módulos`, `Usuarios y Roles`.

### Navegación Rápida Móvil (`frontend/src/components/layout/MobileBottomNav.tsx`)
- Bottom nav fija de 5 ítems (`Hoy`, `WhatsApp` / `Clientes`, `Cotizar`, `Cobrar`, `Menú`) con fondo sólido y drawer móvil en `z-index: 50` sobre scrim `z-40`.

### Panel Principal Action-First (`frontend/src/pages/Dashboard.tsx`)
- Encabezado **`Hoy en tu negocio`** con 4 acciones rápidas en 1 sola fila en desktop y grilla simétrica `2×2` en móvil (`WhatsApp + IA`, `Nueva Cotización`, `Cobrar Cartera`, `Facturar DIAN`).
- **Bloque 1 (Protagonista):** `Centro de Acciones de Hoy` — muestra la plata en juego hoy, desglose neutro cuando un rubro es `$ 0`, seguimiento por WhatsApp y cobranza directa con link Factus Pay (QR lazy).
- **Bloque 2 (KPI Strip adaptativo):** `Plata por Cobrar`, `Ingresos Facturados` (`facturas en dic.` en neutro si es `0`), `Utilidad Neta` (`Sin movimiento` neutro cuando es `0`, `Flujo positivo` si `> 0`, `Déficit operativo` si `< 0`) y `Operación Fiscal V2` (o `Valor en Bodega` si el módulo `inventory` está activo).
- **Bloque 3 (Simétrico en `1440×900`):** `Últimas Facturas Electrónicas (DIAN)` (4 filas con fechas `DD/MM/YYYY` en `font-mono tabular-nums`) y `Coexistencia & Cumplimiento` (`Puente Contador Universal`, `Centro Fiscal Factus V2`, `Paquetes Verticales`, `IA Operativa Local-First · $ 0/mes`).
- **Bloque 4 (Condicional):** Analítica predictiva ML (`#7C3AED` / `#8B5CF6`) visible únicamente si el tenant tiene activo `ml_leads` o `ml_inventory`.

### Paquetes Verticales (`frontend/src/pages/Modules.tsx`)
- Presets en 1 clic (`Capa Comercial`, `Servicios Técnicos & Agencias`, `Distribuidora & Bodega B2B`) para adaptar el menú a cada sector sin cobros ocultos.

### Fixes Transversales de Calidad Visual
- `frontend/src/hooks/useTheme.ts`: sincronización cross-component de tema (`vertical-theme-change`).
- `frontend/src/components/layout/Header.tsx`: mapeo completo de roles (`Admin`, `Contador`, `Operador`, `Visualizador`).
- `backend/app/services/dunning_service.py`: reemplazo de `"Cliente #—"` por `"Cliente por asignar"`.
- `frontend/src/styles/components.css`: avatar circular `rounded-full`, drawer `z-50` y `.mobile-bottom-nav`.

## 3. Evidencia Visual: Boards Aprobados vs. Producción Nativas sRGB

| Vista | Board Aprobado (`Source of Truth`) | Producción Real Ronda 4 (`75edb0d`) | Veredicto |
| :--- | :--- | :--- | :---: |
| Desktop Light `1440×900` | [board-ia-desktop-light-1440x900.png](audit/board-ia-desktop-light-1440x900.png) | [real-ia-r4-desktop-light-1440x900.png](audit/real-ia-r4-desktop-light-1440x900.png) | **`PASS`** |
| Desktop Dark `1440×900` | [board-ia-desktop-dark-1440x900.png](audit/board-ia-desktop-dark-1440x900.png) | [real-ia-r4-desktop-dark-1440x900.png](audit/real-ia-r4-desktop-dark-1440x900.png) | **`PASS`** |
| Mobile Light `390×844` | [board-ia-mobile-light-390x844.png](audit/board-ia-mobile-light-390x844.png) | [real-ia-r4-mobile-light-390x844.png](audit/real-ia-r4-mobile-light-390x844.png) | **`PASS`** |
| Mobile Dark `390×844` | Paridad vs. Desktop Dark / Mobile Light | [real-ia-r4-mobile-dark-390x844.png](audit/real-ia-r4-mobile-dark-390x844.png) | **`PASS`** |

- **Board HTML interactivo:** [vertical-ia-redesign-board.html](boards/vertical-ia-redesign-board.html)
- **Registro completo de auditoría:** [EGM_DRIFT_REPORT.md](EGM_DRIFT_REPORT.md)

## 4. Valores Computados Verificados en DOM (`https://vertical-co.duckdns.org`)
- **Light Mode:** `body=#FFFFFF`, `.btn-primary` `#047857` / `#FFFFFF` (**5.48:1 AA**), `.sidebar-section-title` `#63636E` (**5.40:1–5.93:1 AA**).
- **Dark Mode:** `body=#09090B`, `.btn-primary` `#10B981` / `#09090B` (**7.84:1 AAA**), `.sidebar-section-title` `#8E8E98` (**5.46:1–6.13:1 AA**).
- **Minor nitpicks no bloqueantes dejados para backlog futuro:** baseline KPI móvil por subtítulo de 2 líneas, alineación izquierda de `PLATA EN JUEGO HOY` en móvil y ancho extra para evitar elipsis en `CLIENTE` desktop.
