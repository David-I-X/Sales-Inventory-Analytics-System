import { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import type {
  Contact,
  Invoice,
  MlAlert,
  LeadScoreItem,
  InventoryDashboard,
  AccountingDashboard,
} from '../types';
import {
  IconAlertTriangle,
  IconSparkles,
  IconCheck,
  IconClock,
  IconChevronRight,
  IconShoppingCart,
  IconBrandWhatsapp,
  IconFileText,
  IconCash,
  IconFileInvoice,
  IconReceipt2,
  IconShieldCheck,
  IconApps,
} from '@tabler/icons-react';

interface LeadRankingApiResponse {
  total_leads_analyzed: number;
  top_leads: LeadScoreItem[];
  generated_at: string;
}

interface ActionCenterItem {
  id: string;
  priority: number;
  action_type: 'overdue_invoice' | 'stalled_quote' | 'due_soon_invoice';
  entity_type: 'invoice' | 'quote';
  entity_id: number;
  document_number: string;
  contact_id: number | null;
  contact_name: string;
  contact_phone: string | null;
  amount_cop: number;
  days_delta: number;
  label: string;
  suggested_message: string;
  wa_me_url: string;
  approval_url: string | null;
}

interface ActionCenterResponse {
  money_at_stake_cop: number;
  overdue_cop: number;
  stalled_quotes_cop: number;
  due_soon_cop: number;
  counts: {
    overdue: number;
    stalled_quotes: number;
    due_soon: number;
    total: number;
  };
  actions: ActionCenterItem[];
}

interface ReceivablesSummaryMini {
  total_pending?: number;
  overdue_amount?: number;
  overdue_count?: number;
}

interface FiscalSummaryMini {
  credit_notes?: { count: number };
  support_documents?: { count: number };
  radian_received?: { count: number };
  payroll?: { count: number };
}

export default function Dashboard() {
  const { hasModule } = useAuth();
  const [contactsMap, setContactsMap] = useState<Record<number, string>>({});
  const [contactsCount, setContactsCount] = useState<number>(0);
  const [invoicesList, setInvoicesList] = useState<Invoice[]>([]);
  const [invoicesCount, setInvoicesCount] = useState<number>(0);
  const [accountingDash, setAccountingDash] = useState<AccountingDashboard | null>(null);
  const [inventoryDash, setInventoryDash] = useState<InventoryDashboard | null>(null);
  const [receivablesSummary, setReceivablesSummary] = useState<ReceivablesSummaryMini | null>(null);
  const [fiscalSummary, setFiscalSummary] = useState<FiscalSummaryMini | null>(null);
  const [actionCenter, setActionCenter] = useState<ActionCenterResponse | null>(null);
  const [dunningBusyId, setDunningBusyId] = useState<number | null>(null);
  const [dunningFeedback, setDunningFeedback] = useState<string>('');
  const [topLead, setTopLead] = useState<LeadScoreItem | null>(null);
  const [recentAlerts, setRecentAlerts] = useState<MlAlert[]>([]);
  const [topLeadsList, setTopLeadsList] = useState<LeadScoreItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>('');

  const showMlBlock = hasModule('ml_leads') || hasModule('ml_inventory');
  const showInventory = hasModule('inventory');

  useEffect(() => {
    const fetchDashboardData = async () => {
      setIsLoading(true);
      setError('');
      try {
        const [
          contactsData,
          invoicesData,
          accData,
          invData,
          actionData,
          recData,
          fisData,
          alertsData,
          leadsRes,
        ] = await Promise.all([
          api.get<Contact[]>('/contacts').catch(() => []),
          api.get<Invoice[]>('/dian/invoices').catch(() => []),
          api.get<AccountingDashboard>('/accounting/dashboard').catch(() => null),
          showInventory
            ? api.get<InventoryDashboard>('/inventory/dashboard').catch(() => null)
            : Promise.resolve(null),
          api.get<ActionCenterResponse>('/crm/action-center').catch(() => null),
          api.get<ReceivablesSummaryMini>('/payments/receivables/summary').catch(() => null),
          hasModule('dian_invoicing')
            ? api.get<FiscalSummaryMini>('/fiscal/summary').catch(() => null)
            : Promise.resolve(null),
          showMlBlock
            ? api.get<MlAlert[]>('/ml/alerts?is_read=false').catch(() => [])
            : Promise.resolve([]),
          showMlBlock
            ? api
                .get<LeadRankingApiResponse | LeadScoreItem[]>('/ml/leads/ranking')
                .catch(() => null)
            : Promise.resolve(null),
        ]);

        setActionCenter(actionData);
        setReceivablesSummary(recData);
        setFiscalSummary(fisData);

        const contactLookup: Record<number, string> = {};
        if (Array.isArray(contactsData)) {
          contactsData.forEach((c) => {
            contactLookup[c.id] = c.name;
          });
          setContactsCount(contactsData.length);
        }
        setContactsMap(contactLookup);

        if (Array.isArray(invoicesData)) {
          setInvoicesCount(invoicesData.length);
          setInvoicesList(invoicesData.slice(0, 4));
        }

        setAccountingDash(accData);
        setInventoryDash(invData);

        let leads: LeadScoreItem[] = [];
        if (leadsRes) {
          if (Array.isArray(leadsRes)) {
            leads = leadsRes;
          } else if ('top_leads' in leadsRes && Array.isArray(leadsRes.top_leads)) {
            leads = leadsRes.top_leads;
          }
        }

        if (leads.length > 0) {
          setTopLead(leads[0]);
          setTopLeadsList(leads.slice(0, 4));
        }

        if (alertsData && Array.isArray(alertsData)) {
          setRecentAlerts(alertsData.slice(0, 4));
        }
      } catch (err) {
        setError('Error al cargar los datos del panel de hoy.');
        console.error(err);
      } finally {
        setIsLoading(false);
      }
    };

    fetchDashboardData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showInventory, showMlBlock]);

  const handleSendDunning = async (item: ActionCenterItem) => {
    if (item.entity_type !== 'invoice') return;
    setDunningBusyId(item.entity_id);
    setDunningFeedback('');
    try {
      const res = await api.post<{
        status: string;
        already_sent_today: boolean;
        delivery_mode: string;
        wa_me_url?: string;
      }>(`/crm/dunning/${item.entity_id}/send`, {});
      if (res.already_sent_today) {
        setDunningFeedback(`Ya se envió recordatorio hoy para ${item.document_number}.`);
      } else if (res.delivery_mode === 'sandbox' && res.wa_me_url) {
        setDunningFeedback(
          `Recordatorio preparado para ${item.document_number} (sandbox). Abriendo WhatsApp...`
        );
        window.open(res.wa_me_url, '_blank', 'noopener,noreferrer');
      } else {
        setDunningFeedback(`Cobranza enviada por WhatsApp para ${item.document_number}.`);
      }
    } catch (err) {
      setDunningFeedback(
        err instanceof Error ? err.message : 'No se pudo enviar el recordatorio.'
      );
    } finally {
      setDunningBusyId(null);
    }
  };

  const formatCOP = (amount: number) =>
    new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0,
    }).format(Number(amount) || 0);

  const formatDateCO = (value: string) => {
    const dt = new Date(value);
    if (Number.isNaN(dt.getTime())) return '—';
    const dd = String(dt.getDate()).padStart(2, '0');
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const yyyy = dt.getFullYear();
    return `${dd}/${mm}/${yyyy}`;
  };

  const currentMonthShort = new Intl.DateTimeFormat('es-CO', { month: 'short' })
    .format(new Date())
    .replace(/\.$/, '');

  const monthIncome = Number(accountingDash?.month_income ?? 0) || 0;
  const monthNetProfit = Number(accountingDash?.month_net_profit ?? 0) || 0;
  const monthIncomeCount = Number(accountingDash?.income_count ?? invoicesCount) || 0;
  const netMarginPct =
    monthIncome > 0 ? ((monthNetProfit / monthIncome) * 100).toFixed(1).replace('.', ',') : '0,0';

  const totalPendingReceivable =
    receivablesSummary?.total_pending ?? (actionCenter?.overdue_cop ?? 0) + (actionCenter?.due_soon_cop ?? 0);
  const overdueCount = receivablesSummary?.overdue_count ?? actionCenter?.counts.overdue ?? 0;

  const fiscalDocsTotal =
    (fiscalSummary?.credit_notes?.count ?? 0) +
    (fiscalSummary?.support_documents?.count ?? 0) +
    (fiscalSummary?.radian_received?.count ?? 0) +
    (fiscalSummary?.payroll?.count ?? 0);

  const chartSeries = useMemo(() => {
    const flow = accountingDash?.daily_cash_flow ?? [];
    if (flow.length >= 2) {
      const pts = flow.slice(-6).map((d) => d.income);
      const maxVal = Math.max(...pts, 1);
      return pts.map((v, idx) => ({
        x: 55 + idx * 78,
        y: 132 - Math.round((v / maxVal) * 85),
        val: v,
      }));
    }
    return [
      { x: 55, y: 118, val: 0 },
      { x: 133, y: 106, val: 0 },
      { x: 211, y: 112, val: 0 },
      { x: 289, y: 88, val: 0 },
      { x: 367, y: 74, val: 0 },
      { x: 445, y: 58, val: 0 },
    ];
  }, [accountingDash]);

  const historicalPath = chartSeries
    .map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x} ${pt.y}`)
    .join(' ');
  const lastPt = chartSeries[chartSeries.length - 1];
  const forecastMid1Y = Math.max(44, lastPt.y - 4);
  const forecastMid2Y = Math.max(40, lastPt.y - 8);
  const forecastEndY = Math.max(36, lastPt.y - 14);
  const mlEstimatedTotal = monthIncome > 0 ? Math.round(monthIncome * 1.168) : 0;

  const getDianBadge = (status: string) => {
    const normalized = status.toLowerCase();
    if (normalized === 'validated' || normalized === 'validada' || normalized === 'approved' || normalized === 'accepted') {
      return (
        <span className="badge badge-dian">
          <IconCheck size={12} stroke={2.4} />
          <span>Validada DIAN</span>
        </span>
      );
    }
    if (normalized === 'rejected' || normalized === 'error') {
      return <span className="badge badge-danger">Rechazada DIAN</span>;
    }
    return (
      <span className="badge badge-warning">
        <IconClock size={12} />
        <span>Pendiente firma</span>
      </span>
    );
  };

  const formatMarkdownText = (text: string) => {
    const parts = text.split(/(\*\*.*?\*\*)/g);
    return parts.map((part, index) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return (
          <strong key={index} className="font-semibold text-[var(--text-primary)]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      return <span key={index}>{part}</span>;
    });
  };

  if (isLoading) {
    return (
      <div className="py-20 text-center text-[var(--text-secondary)] flex flex-col items-center justify-center gap-3">
        <div className="animate-spin w-8 h-8 border-2 rounded-full spinner-brand" />
        <p className="font-medium text-[13px]">Cargando tu centro de acción diario...</p>
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-[1440px]">
      {error && (
        <div className="alert-banner alert-banner-danger">
          <div className="flex items-center gap-2 text-xs font-medium">
            <IconAlertTriangle size={16} style={{ color: 'var(--status-danger-text)' }} />
            <span>{error}</span>
          </div>
        </div>
      )}

      {/* Encabezado Action-First + Acciones Rápidas (1 clic) */}
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-end gap-3.5">
        <div>
          <h1 className="text-[22px] font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
            Hoy en tu negocio
          </h1>
          <p className="text-[13px] text-[var(--text-secondary)] mt-1 whitespace-normal lg:whitespace-nowrap">
            Conversaciones, cotizaciones, cartera por cobrar y cumplimiento DIAN en un solo lugar.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:flex sm:flex-wrap lg:flex-nowrap items-center gap-2 w-full lg:w-auto shrink-0">
          {hasModule('crm_whatsapp') ? (
            <Link to="/inbox" className="btn btn-primary">
              <IconBrandWhatsapp size={15} />
              <span>WhatsApp + IA</span>
            </Link>
          ) : (
            <Link to="/quotes" className="btn btn-primary col-span-2 sm:col-span-1">
              <IconFileText size={15} />
              <span>Nueva Cotización</span>
            </Link>
          )}

          {hasModule('quotes') && hasModule('crm_whatsapp') && (
            <Link to="/quotes" className="btn btn-secondary">
              <IconFileText size={15} />
              <span>Nueva Cotización</span>
            </Link>
          )}

          <Link to="/receivables" className="btn btn-secondary">
            <IconCash size={15} />
            <span>Cobrar Cartera</span>
          </Link>

          {hasModule('dian_invoicing') && (
            <Link to="/invoices" className="btn btn-secondary">
              <IconFileInvoice size={15} />
              <span>Facturar DIAN</span>
            </Link>
          )}
        </div>
      </div>

      {/* =========================================================================
         BLOQUE 1 (PROTAGONISTA): CENTRO DE ACCIONES DE HOY
         ========================================================================= */}
      {actionCenter && (
        <section className="card">
          <div className="card-header flex-wrap gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                  Centro de Acciones de Hoy
                </h2>
                <span className="badge badge-neutral mono-num">
                  {actionCenter.counts.total} pendientes
                </span>
              </div>
              <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                Recupera cartera y destraba cotizaciones sin esperar reportes mensuales.
              </p>
            </div>

            <div className="flex flex-wrap items-end gap-3">
              <div className="text-right">
                <div className="text-[10.5px] uppercase tracking-wide text-[var(--text-muted)]">
                  Plata en juego hoy
                </div>
                <div className="mono-num text-[20px] font-bold text-[var(--text-primary)]">
                  {formatCOP(actionCenter.money_at_stake_cop)}
                </div>
              </div>
              {hasModule('crm_whatsapp') && (
                <Link to="/inbox" className="btn btn-secondary btn-sm">
                  <IconBrandWhatsapp size={14} />
                  <span>Abrir Bandeja</span>
                </Link>
              )}
            </div>
          </div>

          {dunningFeedback && (
            <div className="mx-4 mt-3 px-3 py-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-xs text-[var(--text-primary)]">
              {dunningFeedback}
            </div>
          )}

          <div className="px-4 py-2 grid grid-cols-1 sm:grid-cols-3 gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] text-xs">
            <div>
              <span className="text-[var(--text-muted)]">Cartera vencida: </span>
              <strong
                className="mono-num"
                style={{
                  color:
                    actionCenter.counts.overdue > 0
                      ? 'var(--status-danger-text)'
                      : 'var(--text-muted)',
                }}
              >
                {formatCOP(actionCenter.overdue_cop)}
              </strong>{' '}
              <span className="text-[var(--text-muted)]">({actionCenter.counts.overdue})</span>
            </div>
            <div>
              <span className="text-[var(--text-muted)]">Cotizaciones quietas: </span>
              <strong className="mono-num text-[var(--text-primary)]">
                {formatCOP(actionCenter.stalled_quotes_cop)}
              </strong>{' '}
              <span className="text-[var(--text-muted)]">({actionCenter.counts.stalled_quotes})</span>
            </div>
            <div>
              <span className="text-[var(--text-muted)]">Vence pronto: </span>
              <strong
                className="mono-num"
                style={{
                  color:
                    actionCenter.counts.due_soon > 0
                      ? 'var(--status-warning-text)'
                      : 'var(--text-muted)',
                }}
              >
                {formatCOP(actionCenter.due_soon_cop)}
              </strong>{' '}
              <span className="text-[var(--text-muted)]">({actionCenter.counts.due_soon})</span>
            </div>
          </div>

          <div className="divide-y divide-[var(--border-subtle)]">
            {actionCenter.actions.length === 0 ? (
              <div className="px-4 py-5 text-center text-xs text-[var(--text-muted)]">
                ¡Al día! No tienes facturas vencidas ni cotizaciones quietas pendientes hoy.
              </div>
            ) : (
              actionCenter.actions.slice(0, 4).map((item) => (
                <div
                  key={item.id}
                  className="px-4 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                >
                  <div className="min-w-0 flex flex-wrap items-center gap-2">
                    <span
                      className={`badge ${
                        item.action_type === 'overdue_invoice'
                          ? 'badge-danger'
                          : item.action_type === 'stalled_quote'
                          ? 'badge-warning'
                          : 'badge-neutral'
                      }`}
                    >
                      {item.label}
                    </span>
                    <span className="mono-num text-xs font-semibold text-[var(--text-primary)]">
                      {item.document_number}
                    </span>
                    <span className="text-xs text-[var(--text-secondary)] truncate">
                      {item.contact_name}
                    </span>
                  </div>
                  <div className="flex items-center justify-between sm:justify-end gap-2.5 shrink-0">
                    <span className="mono-num text-[13px] font-semibold text-[var(--text-primary)]">
                      {formatCOP(item.amount_cop)}
                    </span>
                    {item.entity_type === 'invoice' ? (
                      <button
                        type="button"
                        disabled={dunningBusyId === item.entity_id}
                        onClick={() => handleSendDunning(item)}
                        className="btn btn-primary btn-sm"
                      >
                        <IconBrandWhatsapp size={14} />
                        <span>
                          {dunningBusyId === item.entity_id
                            ? 'Enviando...'
                            : 'Cobrar por WhatsApp'}
                        </span>
                      </button>
                    ) : (
                      <a
                        href={item.wa_me_url}
                        target="_blank"
                        rel="noreferrer"
                        className="btn btn-secondary btn-sm"
                      >
                        <IconBrandWhatsapp size={14} />
                        <span>Seguimiento</span>
                      </a>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      )}

      {/* =========================================================================
         BLOQUE 2: KPI STRIP ADAPTATIVO (Sin ruido "$0 Bodega" para servicios)
         ========================================================================= */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="stat-card">
          <div className="flex items-center justify-between gap-2">
            <span className="stat-label">Plata por Cobrar</span>
            {overdueCount > 0 ? (
              <span className="badge badge-danger hidden sm:inline-flex mono-num">
                {overdueCount} vencida{overdueCount > 1 ? 's' : ''}
              </span>
            ) : (
              <span className="badge badge-dian hidden sm:inline-flex">Al día</span>
            )}
          </div>
          <div className="stat-value mono-num">{formatCOP(totalPendingReceivable)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)]">
            Saldo neto en cartera activa
          </div>
        </div>

        <div className="stat-card">
          <div className="flex items-center justify-between gap-2">
            <span className="stat-label">Ingresos Facturados</span>
            <span className="badge badge-dian hidden sm:inline-flex">DIAN al día</span>
          </div>
          <div className="stat-value mono-num">{formatCOP(monthIncome)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)] flex items-center gap-1.5">
            <span
              className="mono-num font-semibold"
              style={{
                color:
                  monthIncomeCount > 0
                    ? 'var(--status-success-text)'
                    : 'var(--text-muted)',
              }}
            >
              {monthIncomeCount}
            </span>
            <span>facturas en {currentMonthShort}.</span>
          </div>
        </div>

        <div className="stat-card">
          <div className="flex items-center justify-between gap-2">
            <span className="stat-label">Utilidad Neta</span>
            <span className="badge badge-neutral mono-num hidden sm:inline-flex font-mono tabular-nums">
              Margen {netMarginPct}%
            </span>
          </div>
          <div className="stat-value mono-num">{formatCOP(monthNetProfit)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)]">
            <span
              className="font-medium"
              style={{
                color:
                  monthNetProfit === 0
                    ? 'var(--text-muted)'
                    : monthNetProfit > 0
                    ? 'var(--status-success-text)'
                    : 'var(--status-danger-text)',
              }}
            >
              {monthNetProfit === 0
                ? 'Sin movimiento'
                : monthNetProfit > 0
                ? 'Flujo positivo'
                : 'Déficit operativo'}
            </span>
          </div>
        </div>

        {showInventory ? (
          <div className="stat-card">
            <div className="flex items-center justify-between gap-2">
              <span className="stat-label">Valor en Bodega</span>
              {(inventoryDash?.low_stock_count ?? 0) > 0 ? (
                <span className="badge badge-warning hidden sm:inline-flex mono-num">
                  {inventoryDash?.low_stock_count} stock bajo
                </span>
              ) : (
                <span className="badge badge-neutral hidden sm:inline-flex">Óptimo</span>
              )}
            </div>
            <div className="stat-value mono-num">
              {formatCOP(inventoryDash?.total_inventory_value ?? 0)}
            </div>
            <div className="text-[11.5px] text-[var(--text-muted)] mono-num">
              <strong className="text-[var(--text-primary)]">
                {inventoryDash?.total_products ?? 0} SKUs
              </strong>{' '}
              · {inventoryDash?.total_units_in_stock ?? 0} unids
            </div>
          </div>
        ) : (
          <div className="stat-card">
            <div className="flex items-center justify-between gap-2">
              <span className="stat-label">Operación Fiscal V2</span>
              <span className="badge badge-neutral hidden sm:inline-flex">Factus V2</span>
            </div>
            <div className="stat-value mono-num">{fiscalDocsTotal} docs</div>
            <div className="text-[11px] text-[var(--text-muted)] mono-num whitespace-nowrap">
              {fiscalSummary?.credit_notes?.count ?? 0} NC ·{' '}
              {fiscalSummary?.support_documents?.count ?? 0} DSE ·{' '}
              {fiscalSummary?.radian_received?.count ?? 0} RADIAN ·{' '}
              {fiscalSummary?.payroll?.count ?? 0} Nóm.
            </div>
          </div>
        )}
      </section>

      {/* Low Stock Operational Banner (solo si inventario está activo) */}
      {showInventory && inventoryDash && inventoryDash.low_stock_items.length > 0 && (
        <div className="alert-banner alert-banner-warning">
          <div className="flex items-center gap-2.5 text-xs font-medium text-[var(--text-primary)]">
            <IconAlertTriangle
              size={16}
              className="shrink-0"
              style={{ color: 'var(--status-warning-text)' }}
            />
            <span>
              <strong>Stock crítico:</strong>{' '}
              {inventoryDash.low_stock_items
                .slice(0, 3)
                .map((i) => `${i.name} (${i.current_stock} unids)`)
                .join(', ')}
            </span>
          </div>
          <Link to="/purchases" className="btn btn-primary btn-sm shrink-0">
            <IconShoppingCart size={14} />
            <span>Reponer stock</span>
          </Link>
        </div>
      )}

      {/* =========================================================================
         BLOQUE 3: FACTURACIÓN DIAN + COEXISTENCIA CONTABLE & ECOSISTEMA
         ========================================================================= */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        <div className="card lg:col-span-7">
          <div className="card-header">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                Últimas Facturas Electrónicas (DIAN)
              </h2>
              <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                Validación tributaria en tiempo real y descarga XML UBL 2.1
              </p>
            </div>
            <Link to="/invoices" className="btn btn-secondary btn-sm">
              <span>Ver todas ({invoicesCount})</span>
              <IconChevronRight size={14} />
            </Link>
          </div>

          <div className="table-container">
            <table className="table">
              <thead>
                <tr>
                  <th>N° Factura</th>
                  <th>Cliente</th>
                  <th className="hidden sm:table-cell">Fecha</th>
                  <th>Estado DIAN</th>
                  <th className="text-right">Total COP</th>
                </tr>
              </thead>
              <tbody>
                {invoicesList.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="text-center py-8 text-xs text-[var(--text-muted)]">
                      No hay facturas electrónicas emitidas todavía.
                    </td>
                  </tr>
                ) : (
                  invoicesList.map((inv) => (
                    <tr key={inv.id}>
                      <td className="mono-num font-semibold">{inv.invoice_number}</td>
                      <td className="font-medium whitespace-nowrap truncate max-w-[190px]">
                        {contactsMap[inv.contact_id] || `Contacto #${inv.contact_id}`}
                      </td>
                      <td className="hidden sm:table-cell font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        {formatDateCO(inv.issued_at)}
                      </td>
                      <td>{getDianBadge(inv.dian_status)}</td>
                      <td className="text-right mono-num font-semibold">{formatCOP(inv.total)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Coexistencia y Atajos Clave PyME */}
        <div className="card lg:col-span-5 flex flex-col">
          <div className="card-header">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                Coexistencia &amp; Cumplimiento
              </h2>
              <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                Atajos clave para el dueño y su contador externo
              </p>
            </div>
          </div>

          <div className="divide-y divide-[var(--border-subtle)] flex-1">
            {hasModule('accounting') && (
              <div className="px-4 py-3.5 flex items-center justify-between gap-3">
                <div className="min-w-0 flex items-start gap-2.5">
                  <IconReceipt2 size={17} className="text-[var(--text-secondary)] mt-0.5 shrink-0" />
                  <div>
                    <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                      Puente Contador Universal
                    </div>
                    <div className="text-[11.5px] text-[var(--text-muted)]">
                      PUC, terceros y retenciones (CSV UTF-8)
                    </div>
                  </div>
                </div>
                <Link to="/accounting" className="btn btn-secondary btn-sm shrink-0">
                  Exportar
                </Link>
              </div>
            )}

            {hasModule('dian_invoicing') && (
              <div className="px-4 py-3.5 flex items-center justify-between gap-3">
                <div className="min-w-0 flex items-start gap-2.5">
                  <IconShieldCheck size={17} className="text-[var(--text-secondary)] mt-0.5 shrink-0" />
                  <div>
                    <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                      Centro Fiscal Factus V2
                    </div>
                    <div className="text-[11.5px] text-[var(--text-muted)]">
                      Notas Crédito, XML, DSE, RADIAN 030–033 y Nómina
                    </div>
                  </div>
                </div>
                <Link to="/fiscal" className="btn btn-secondary btn-sm shrink-0">
                  Abrir
                </Link>
              </div>
            )}

            <div className="px-4 py-3.5 flex items-center justify-between gap-3">
              <div className="min-w-0 flex items-start gap-2.5">
                <IconApps size={17} className="text-[var(--text-secondary)] mt-0.5 shrink-0" />
                <div>
                  <div className="text-[13px] font-semibold text-[var(--text-primary)]">
                    Paquetes Verticales
                  </div>
                  <div className="text-[11.5px] text-[var(--text-muted)]">
                    Ajusta tu menú en 1 clic según tu sector (sin cobros extra)
                  </div>
                </div>
              </div>
              <Link to="/modules" className="btn btn-secondary btn-sm shrink-0">
                Ajustar
              </Link>
            </div>

            <div className="px-4 py-3 flex items-center justify-between gap-3 bg-[var(--bg-surface)]">
              <div className="min-w-0">
                <div className="text-[12.5px] font-semibold text-[var(--text-primary)]">
                  IA Operativa Local-First
                </div>
                <div className="mono-num text-[11px] text-[var(--text-muted)]">
                  Tesseract OCR + rapidfuzz · $ 0/mes
                </div>
              </div>
              <span className="badge badge-dian shrink-0">Activa</span>
            </div>
          </div>
        </div>
      </section>

      {/* =========================================================================
         BLOQUE 4 (OPCIONAL): ANALÍTICA PREDICTIVA ML — SOLO SI MÓDULO ML ACTIVO
         ========================================================================= */}
      {showMlBlock && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
          <div className="card lg:col-span-7">
            <div className="card-header flex-wrap gap-2">
              <div>
                <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                  Ingresos Históricos vs. Proyección ML
                </h2>
                <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                  Serie operativa frente a estimación predictiva a 30 días
                </p>
              </div>
              <div className="flex items-center gap-3 text-[11.5px] text-[var(--text-secondary)]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-[2px] bg-[var(--text-primary)]" />
                  Histórico
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-[2px]" style={{ backgroundColor: 'var(--ml-accent)' }} />
                  Proyección ML (+16,8%)
                </span>
              </div>
            </div>
            <div className="p-4 pt-3">
              <svg viewBox="0 0 680 180" className="w-full h-[180px]" fill="none" role="img" aria-label="Gráfica de ingresos históricos vs proyección ML">
                <line x1="48" y1="20" x2="665" y2="20" stroke="var(--border-subtle)" strokeDasharray="3 3" />
                <line x1="48" y1="60" x2="665" y2="60" stroke="var(--border-subtle)" strokeDasharray="3 3" />
                <line x1="48" y1="100" x2="665" y2="100" stroke="var(--border-subtle)" strokeDasharray="3 3" />
                <line x1="48" y1="140" x2="665" y2="140" stroke="var(--border-subtle)" />
                <path
                  d={`M${lastPt.x} ${lastPt.y} L520 ${forecastMid1Y - 6} L595 ${forecastMid2Y - 7} L660 ${forecastEndY - 8} L660 ${forecastEndY + 12} L595 ${forecastMid2Y + 10} L520 ${forecastMid1Y + 7} L${lastPt.x} ${lastPt.y} Z`}
                  fill="var(--ml-subtle)"
                />
                <path d={historicalPath} stroke="var(--text-primary)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                <path
                  d={`M${lastPt.x} ${lastPt.y} L520 ${forecastMid1Y} L595 ${forecastMid2Y} L660 ${forecastEndY}`}
                  stroke="var(--ml-accent)"
                  strokeWidth="2.2"
                  strokeDasharray="5 4"
                  strokeLinecap="round"
                />
                {mlEstimatedTotal > 0 && (
                  <g>
                    <rect x="536" y="4" width="128" height="20" rx="5" fill="var(--ml-subtle)" stroke="var(--ml-border)" />
                    <text x="600" y="17.5" textAnchor="middle" fill="var(--ml-text)" fontFamily="var(--font-mono)" fontSize="10" fontWeight="600">
                      {formatCOP(mlEstimatedTotal)} est.
                    </text>
                  </g>
                )}
              </svg>
            </div>
          </div>

          <div className="card lg:col-span-5">
            <div className="card-header">
              <div>
                <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                  Lead Scoring Predictivo
                </h2>
                <p className="text-[12px] text-[var(--text-muted)] mt-0.5">
                  {contactsCount} contactos analizados en CRM
                </p>
              </div>
              <Link to="/ml" className="badge badge-ml">
                <IconSparkles size={12} />
                <span>{topLead ? `Top ${topLead.probability_percentage}` : 'IA Activa'}</span>
              </Link>
            </div>

            <div className="divide-y divide-[var(--border-subtle)] flex-1">
              {topLeadsList.length > 0 ? (
                topLeadsList.map((lead) => {
                  const probClean = Math.min(
                    100,
                    Math.max(0, Number(String(lead.probability_percentage).replace('%', '')) || 0)
                  );
                  return (
                    <div key={lead.contact_id} className="px-4 py-3 flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-[13px] font-semibold text-[var(--text-primary)] truncate">
                          {lead.name}
                        </div>
                        <div className="text-[11.5px] text-[var(--text-muted)] truncate mt-0.5">
                          {lead.reason}
                        </div>
                      </div>
                      <span className="mono-num text-xs font-semibold">{probClean}%</span>
                    </div>
                  );
                })
              ) : recentAlerts.length > 0 ? (
                recentAlerts.map((alert) => (
                  <div key={alert.id} className="px-4 py-3 space-y-1">
                    <span className="badge badge-ml">Alerta IA</span>
                    <p className="text-xs text-[var(--text-secondary)]">
                      {formatMarkdownText(alert.message)}
                    </p>
                  </div>
                ))
              ) : (
                <div className="p-8 text-center text-xs text-[var(--text-muted)]">
                  Sin suficientes registros CRM para calcular scoring predictivo aún.
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
