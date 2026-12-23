import { useState, useEffect, useCallback } from 'react';
import type { FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  IconCash,
  IconRefresh,
  IconAlertCircle,
  IconCheck,
  IconLink,
  IconCopy,
  IconBrandWhatsapp,
  IconX,
  IconCreditCard,
  IconReceipt2,
  IconClock,
} from '@tabler/icons-react';
import { paymentService } from '../services/paymentService';
import type {
  PaymentItem,
  PaymentLinkItem,
  QuoteAdvanceItem,
  ReceivableItem,
  ReceivablesSummary,
} from '../types';

type TabId = 'receivables' | 'advances' | 'links' | 'history';

const METHOD_LABELS: Record<string, string> = {
  factus_pay: 'Factus Pay',
  pse: 'PSE',
  transfer: 'Transferencia Bancaria',
  cash: 'Efectivo',
  card: 'Tarjeta',
};

export default function Receivables() {
  const [searchParams] = useSearchParams();
  const initialTab = (searchParams.get('tab') as TabId) || 'receivables';
  const [activeTab, setActiveTab] = useState<TabId>(
    ['receivables', 'advances', 'links', 'history'].includes(initialTab) ? initialTab : 'receivables'
  );

  const [summary, setSummary] = useState<ReceivablesSummary | null>(null);
  const [links, setLinks] = useState<PaymentLinkItem[]>([]);
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Modal Registrar Abono / Anticipo
  const [payTarget, setPayTarget] = useState<{
    kind: 'invoice' | 'quote';
    id: number;
    code: string;
    label: string;
    total: number;
    balance: number;
  } | null>(null);
  const [payAmount, setPayAmount] = useState<string>('');
  const [payMethod, setPayMethod] = useState<string>('factus_pay');
  const [payRef, setPayRef] = useState<string>('');
  const [payNotes, setPayNotes] = useState<string>('');
  const [isSavingPayment, setIsSavingPayment] = useState(false);

  // Modal Generar Link Factus Pay
  const [linkTarget, setLinkTarget] = useState<{
    kind: 'invoice' | 'quote';
    id: number;
    code: string;
    label: string;
    phone?: string | null;
    total: number;
    balance: number;
  } | null>(null);
  const [linkAmount, setLinkAmount] = useState<string>('');
  const [linkDesc, setLinkDesc] = useState<string>('');
  const [linkHours, setLinkHours] = useState<number>(72);
  const [isCreatingLink, setIsCreatingLink] = useState(false);
  const [createdLink, setCreatedLink] = useState<PaymentLinkItem | null>(null);
  const [confirmingLinkId, setConfirmingLinkId] = useState<number | null>(null);
  const [copiedRef, setCopiedRef] = useState<string | null>(null);

  const formatCOP = (val: number) => `$ ${Math.round(val || 0).toLocaleString('es-CO')}`;

  const formatDateCO = (iso?: string | null) => {
    if (!iso) return '-';
    return new Date(iso).toLocaleDateString('es-CO', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    });
  };

  const fetchAll = useCallback(async () => {
    setIsLoading(true);
    try {
      const [sumRes, linksRes, payRes] = await Promise.allSettled([
        paymentService.getReceivablesSummary(),
        paymentService.getPaymentLinks(),
        paymentService.getPayments(),
      ]);
      if (sumRes.status === 'fulfilled') setSummary(sumRes.value);
      if (linksRes.status === 'fulfilled') setLinks(linksRes.value || []);
      if (payRes.status === 'fulfilled') setPayments(payRes.value || []);
      if (sumRes.status === 'rejected') {
        setFeedback({ type: 'error', message: 'No fue posible cargar la cartera de cuentas por cobrar.' });
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const openPaymentModalForInvoice = (item: ReceivableItem) => {
    setFeedback(null);
    setPayTarget({
      kind: 'invoice',
      id: item.invoice_id,
      code: item.invoice_number,
      label: item.contact_name || 'Cliente',
      total: item.total,
      balance: item.balance_due,
    });
    setPayAmount(String(Math.round(item.balance_due)));
    setPayMethod('transfer');
    setPayRef('');
    setPayNotes('');
  };

  const openPaymentModalForQuote = (q: QuoteAdvanceItem) => {
    const suggested = Math.min(q.balance_due, Math.round(q.total * 0.5));
    setFeedback(null);
    setPayTarget({
      kind: 'quote',
      id: q.quote_id,
      code: q.quote_number,
      label: q.contact_name || q.title,
      total: q.total,
      balance: q.balance_due,
    });
    setPayAmount(String(suggested > 0 ? suggested : Math.round(q.balance_due)));
    setPayMethod('factus_pay');
    setPayRef('');
    setPayNotes('Anticipo 50% para inicio de obra / servicio');
  };

  const openLinkModalForInvoice = (item: ReceivableItem) => {
    setFeedback(null);
    setCreatedLink(null);
    setLinkTarget({
      kind: 'invoice',
      id: item.invoice_id,
      code: item.invoice_number,
      label: item.contact_name || 'Cliente',
      phone: item.contact_phone,
      total: item.total,
      balance: item.balance_due,
    });
    setLinkAmount(String(Math.round(item.balance_due)));
    setLinkDesc(`Pago Factura DIAN ${item.invoice_number}`);
    setLinkHours(72);
  };

  const openLinkModalForQuote = (q: QuoteAdvanceItem) => {
    const suggested = Math.min(q.balance_due, Math.round(q.total * 0.5));
    setFeedback(null);
    setCreatedLink(null);
    setLinkTarget({
      kind: 'quote',
      id: q.quote_id,
      code: q.quote_number,
      label: q.contact_name || q.title,
      phone: q.contact_phone,
      total: q.total,
      balance: q.balance_due,
    });
    setLinkAmount(String(suggested > 0 ? suggested : Math.round(q.balance_due)));
    setLinkDesc(`Anticipo Cotización ${q.quote_number} — ${q.title}`);
    setLinkHours(72);
  };

  const handleSubmitPayment = async (e: FormEvent) => {
    e.preventDefault();
    if (!payTarget) return;
    const numericAmount = Number(payAmount);
    if (!numericAmount || numericAmount <= 0) {
      setFeedback({ type: 'error', message: 'Ingresa un monto válido mayor a cero.' });
      return;
    }
    setIsSavingPayment(true);
    try {
      const receipt = await paymentService.createPayment({
        invoice_id: payTarget.kind === 'invoice' ? payTarget.id : undefined,
        quote_id: payTarget.kind === 'quote' ? payTarget.id : undefined,
        amount: numericAmount,
        payment_method: payMethod,
        reference: payRef.trim() || undefined,
        notes: payNotes.trim() || undefined,
      });
      setPayTarget(null);
      setFeedback({
        type: 'success',
        message: `Recibo ${receipt.payment_number} registrado por ${formatCOP(receipt.amount)}.`,
      });
      await fetchAll();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error al registrar el pago.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setIsSavingPayment(false);
    }
  };

  const handleCreateLink = async (e: FormEvent) => {
    e.preventDefault();
    if (!linkTarget) return;
    setIsCreatingLink(true);
    try {
      const link = await paymentService.createPaymentLink({
        invoice_id: linkTarget.kind === 'invoice' ? linkTarget.id : undefined,
        quote_id: linkTarget.kind === 'quote' ? linkTarget.id : undefined,
        amount: Number(linkAmount) || undefined,
        description: linkDesc.trim() || undefined,
        expires_in_hours: linkHours,
      });
      setCreatedLink(link);
      setFeedback({ type: 'success', message: `Link Factus Pay ${link.reference} generado correctamente.` });
      await fetchAll();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'No fue posible generar el link Factus Pay.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setIsCreatingLink(false);
    }
  };

  const handleConfirmLink = async (linkId: number) => {
    setConfirmingLinkId(linkId);
    try {
      const confirmed = await paymentService.confirmPaymentLink(linkId, { payment_method: 'factus_pay' });
      if (createdLink?.id === linkId) {
        setCreatedLink(confirmed);
      }
      setFeedback({
        type: 'success',
        message: `Pago Factus Pay ${confirmed.reference} conciliado y aplicado a cartera.`,
      });
      await fetchAll();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error al conciliar el link de pago.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setConfirmingLinkId(null);
    }
  };

  const handleCopy = async (text: string, ref: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedRef(ref);
      setTimeout(() => setCopiedRef(null), 1800);
    } catch {
      setFeedback({ type: 'error', message: 'No fue posible copiar el enlace al portapapeles.' });
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'paid':
        return <span className="badge badge-success">Pagada</span>;
      case 'partial':
        return <span className="badge badge-warning">Parcial</span>;
      case 'overdue':
        return <span className="badge badge-danger">Vencida</span>;
      case 'cancelled':
      case 'expired':
        return <span className="badge badge-neutral">{status === 'expired' ? 'Expirado' : 'Cancelado'}</span>;
      default:
        return <span className="badge badge-neutral">Pendiente</span>;
    }
  };

  const aging = summary?.aging_buckets || { current: 0, days_1_30: 0, days_31_60: 0, days_60_plus: 0 };
  const totalAging = Math.max(1, aging.current + aging.days_1_30 + aging.days_31_60 + aging.days_60_plus);

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div className="flex items-center gap-3">
          <div className="icon-box icon-box-brand">
            <IconCash size={18} />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
              Cartera &amp; Factus Pay
            </h1>
            <p className="text-[13px] text-[var(--text-secondary)] mt-0.5">
              Anticipos sobre cotizaciones, cuentas por cobrar (CxC) y links de recaudo en línea con Factus Pay.
            </p>
          </div>
        </div>
        <button type="button" className="btn btn-secondary" onClick={fetchAll}>
          <IconRefresh size={16} />
          <span>Actualizar</span>
        </button>
      </div>

      {/* Feedback Banner */}
      {feedback && (
        <div
          className={`alert-banner text-sm ${
            feedback.type === 'success' ? 'alert-banner-success' : 'alert-banner-danger'
          }`}
        >
          <div className="flex items-center gap-2.5">
            {feedback.type === 'success' ? (
              <IconCheck size={18} className="text-[var(--status-success-text)] shrink-0" />
            ) : (
              <IconAlertCircle size={18} className="text-[var(--status-danger-text)] shrink-0" />
            )}
            <span>{feedback.message}</span>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFeedback(null)}>
            Cerrar
          </button>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="stat-card">
          <span className="stat-label">Por Cobrar Total</span>
          <span className="stat-value">{formatCOP(summary?.total_receivable || 0)}</span>
          <span className="text-[11px] text-[var(--text-muted)]">
            {summary?.open_invoices_count || 0} facturas abiertas
          </span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Cartera Vencida</span>
          <span className="stat-value text-[var(--status-danger-text)]">
            {formatCOP(summary?.overdue_amount || 0)}
          </span>
          <span className="text-[11px] text-[var(--text-muted)]">
            {summary?.overdue_invoices_count || 0} vencidas
          </span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Recaudado este Mes</span>
          <span className="stat-value text-[var(--status-success-text)]">
            {formatCOP(summary?.collected_month || 0)}
          </span>
          <span className="text-[11px] text-[var(--text-muted)]">Pagos y anticipos confirmados</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Anticipos Vigentes</span>
          <span className="stat-value">{formatCOP(summary?.advances_held || 0)}</span>
          <span className="text-[11px] text-[var(--text-muted)]">En cotizaciones activas</span>
        </div>
      </div>

      {/* Edades de Cartera (Aging Bar) */}
      {summary && summary.total_receivable > 0 && (
        <div className="card">
          <div className="card-header">
            <span className="text-sm font-semibold text-[var(--text-primary)]">Edades de Cartera (Aging CxC)</span>
            <span className="font-mono tabular-nums text-xs text-[var(--text-muted)]">
              Total abierto: {formatCOP(summary.total_receivable)} COP
            </span>
          </div>
          <div className="card-body space-y-3">
            <div className="w-full h-2.5 rounded-full bg-[var(--bg-subtle)] overflow-hidden flex">
              <div
                className="h-full bg-[var(--brand-solid)]"
                style={{ width: `${(aging.current / totalAging) * 100}%` }}
                title={`Al día: ${formatCOP(aging.current)}`}
              />
              <div
                className="h-full"
                style={{ width: `${(aging.days_1_30 / totalAging) * 100}%`, backgroundColor: 'var(--accent-warning)' }}
                title={`1-30 días: ${formatCOP(aging.days_1_30)}`}
              />
              <div
                className="h-full"
                style={{ width: `${(aging.days_31_60 / totalAging) * 100}%`, backgroundColor: 'var(--status-danger-text)' }}
                title={`31-60 días: ${formatCOP(aging.days_31_60)}`}
              />
              <div
                className="h-full"
                style={{ width: `${(aging.days_60_plus / totalAging) * 100}%`, backgroundColor: 'var(--accent-danger)' }}
                title={`+60 días: ${formatCOP(aging.days_60_plus)}`}
              />
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div>
                <span className="text-[var(--text-muted)] block">Al día</span>
                <span className="font-mono tabular-nums font-semibold text-[var(--status-success-text)]">
                  {formatCOP(aging.current)}
                </span>
              </div>
              <div>
                <span className="text-[var(--text-muted)] block">1–30 días mora</span>
                <span className="font-mono tabular-nums font-semibold text-[var(--status-warning-text)]">
                  {formatCOP(aging.days_1_30)}
                </span>
              </div>
              <div>
                <span className="text-[var(--text-muted)] block">31–60 días mora</span>
                <span className="font-mono tabular-nums font-semibold text-[var(--status-danger-text)]">
                  {formatCOP(aging.days_31_60)}
                </span>
              </div>
              <div>
                <span className="text-[var(--text-muted)] block">+60 días mora</span>
                <span className="font-mono tabular-nums font-semibold text-[var(--status-danger-text)]">
                  {formatCOP(aging.days_60_plus)}
                </span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tabs */}
      <div className="segmented-control flex-nowrap overflow-x-auto w-full md:w-auto" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'receivables'}
          className={`segmented-item ${activeTab === 'receivables' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('receivables')}
        >
          <IconReceipt2 size={15} />
          <span>Cartera CxC</span>
          <span className="segmented-item-badge">{summary?.items.length || 0}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'advances'}
          className={`segmented-item ${activeTab === 'advances' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('advances')}
        >
          <IconClock size={15} />
          <span>Anticipos</span>
          <span className="segmented-item-badge">{summary?.quote_advances.length || 0}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'links'}
          className={`segmented-item ${activeTab === 'links' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('links')}
        >
          <IconLink size={15} />
          <span>Links Factus Pay</span>
          <span className="segmented-item-badge">{links.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'history'}
          className={`segmented-item ${activeTab === 'history' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('history')}
        >
          <IconCreditCard size={15} />
          <span>Recibos</span>
          <span className="segmented-item-badge">{payments.length}</span>
        </button>
      </div>

      {/* Main Content Card */}
      <div className="card">
        {isLoading ? (
          <div className="py-16 flex flex-col items-center justify-center gap-3 text-[var(--text-secondary)]">
            <div className="animate-spin w-8 h-8 border-2 spinner-brand rounded-full" />
            <p className="text-sm">Cargando cartera y pagos...</p>
          </div>
        ) : activeTab === 'receivables' ? (
          <div className="table-container">
            <table className="table">
              <thead>
                <tr>
                  <th>Factura</th>
                  <th>Cliente</th>
                  <th>Estado</th>
                  <th>Vencimiento</th>
                  <th className="text-right">Total</th>
                  <th className="text-right">Abonado</th>
                  <th className="text-right">Saldo</th>
                  <th className="text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {!summary || summary.items.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="text-center py-12 text-[var(--text-secondary)] text-sm">
                      No hay facturas registradas en cartera.
                    </td>
                  </tr>
                ) : (
                  summary.items.map((item) => (
                    <tr key={item.invoice_id}>
                      <td className="font-mono tabular-nums font-semibold whitespace-nowrap">{item.invoice_number}</td>
                      <td className="font-medium text-[var(--text-primary)]">{item.contact_name || 'Consumidor Final'}</td>
                      <td>{getStatusBadge(item.payment_status)}</td>
                      <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        {formatDateCO(item.due_date || item.issued_at)}
                      </td>
                      <td className="text-right font-mono tabular-nums">{formatCOP(item.total)}</td>
                      <td className="text-right font-mono tabular-nums text-[var(--status-success-text)]">
                        {formatCOP(item.amount_paid)}
                      </td>
                      <td className="text-right font-mono tabular-nums font-semibold">
                        {formatCOP(item.balance_due)}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        {item.balance_due > 0 ? (
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openPaymentModalForInvoice(item)}
                            >
                              Registrar Abono
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => openLinkModalForInvoice(item)}
                            >
                              <IconLink size={13} />
                              <span>Factus Pay</span>
                            </button>
                          </div>
                        ) : (
                          <span className="badge badge-dian">Saldo en $ 0</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : activeTab === 'advances' ? (
          <div className="table-container">
            <table className="table">
              <thead>
                <tr>
                  <th>Cotización</th>
                  <th>Propuesta / Cliente</th>
                  <th>Vigencia</th>
                  <th className="text-right">Total</th>
                  <th className="text-right">Anticipo</th>
                  <th className="text-right">Saldo</th>
                  <th className="text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {!summary || summary.quote_advances.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="text-center py-12 text-[var(--text-secondary)] text-sm">
                      No hay cotizaciones activas disponibles para anticipos.
                    </td>
                  </tr>
                ) : (
                  summary.quote_advances.map((q) => (
                    <tr key={q.quote_id}>
                      <td className="font-mono tabular-nums font-semibold whitespace-nowrap">{q.quote_number}</td>
                      <td>
                        <div className="font-semibold text-[var(--text-primary)]">{q.title}</div>
                        <div className="text-xs text-[var(--text-secondary)]">{q.contact_name || 'Sin cliente'}</div>
                      </td>
                      <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        {formatDateCO(q.valid_until)}
                      </td>
                      <td className="text-right font-mono tabular-nums">{formatCOP(q.total)}</td>
                      <td className="text-right font-mono tabular-nums text-[var(--status-success-text)]">
                        {formatCOP(q.advance_paid)}
                      </td>
                      <td className="text-right font-mono tabular-nums font-semibold">
                        {formatCOP(q.balance_due)}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        {q.balance_due > 0 ? (
                          <div className="flex items-center justify-end gap-1.5">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openPaymentModalForQuote(q)}
                            >
                              Registrar Anticipo
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => openLinkModalForQuote(q)}
                            >
                              <IconLink size={13} />
                              <span>Link 50%</span>
                            </button>
                          </div>
                        ) : (
                          <span className="badge badge-success">Cubierta 100%</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : activeTab === 'links' ? (
          <div className="table-container">
            <table className="table">
              <thead>
                <tr>
                  <th>Referencia</th>
                  <th>Documento</th>
                  <th>Cliente</th>
                  <th>Estado</th>
                  <th>Expira</th>
                  <th className="text-right">Monto</th>
                  <th className="text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {links.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="text-center py-12 text-[var(--text-secondary)] text-sm">
                      Aún no has generado links de pago con Factus Pay.
                    </td>
                  </tr>
                ) : (
                  links.map((lnk) => (
                    <tr key={lnk.id}>
                      <td className="font-mono tabular-nums text-xs font-semibold whitespace-nowrap">{lnk.reference}</td>
                      <td className="font-mono tabular-nums text-xs whitespace-nowrap">
                        {lnk.invoice_number || lnk.quote_number || '-'}
                      </td>
                      <td>{lnk.contact_name || '-'}</td>
                      <td>{getStatusBadge(lnk.status)}</td>
                      <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        {formatDateCO(lnk.expires_at)}
                      </td>
                      <td className="text-right font-mono tabular-nums font-semibold">{formatCOP(lnk.amount)}</td>
                      <td className="text-right whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleCopy(lnk.payment_url, lnk.reference)}
                            title="Copiar enlace"
                          >
                            <IconCopy size={13} />
                            <span>{copiedRef === lnk.reference ? 'Copiado' : 'Copiar'}</span>
                          </button>
                          {lnk.status === 'pending' && (
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              disabled={confirmingLinkId === lnk.id}
                              onClick={() => handleConfirmLink(lnk.id)}
                            >
                              {confirmingLinkId === lnk.id ? 'Conciliando...' : 'Confirmar Pago'}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="table-container">
            <table className="table">
              <thead>
                <tr>
                  <th>Recibo</th>
                  <th>Fecha</th>
                  <th>Tipo</th>
                  <th>Documento</th>
                  <th>Cliente</th>
                  <th>Método</th>
                  <th className="text-right">Monto</th>
                </tr>
              </thead>
              <tbody>
                {payments.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="text-center py-12 text-[var(--text-secondary)] text-sm">
                      No hay pagos o anticipos registrados aún.
                    </td>
                  </tr>
                ) : (
                  payments.map((p) => (
                    <tr key={p.id}>
                      <td className="font-mono tabular-nums font-semibold whitespace-nowrap">{p.payment_number}</td>
                      <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        {formatDateCO(p.payment_date)}
                      </td>
                      <td>
                        <span className={`badge ${p.payment_type === 'advance' ? 'badge-warning' : 'badge-success'}`}>
                          {p.payment_type === 'advance' ? 'Anticipo' : 'Abono CxC'}
                        </span>
                      </td>
                      <td className="font-mono tabular-nums text-xs whitespace-nowrap">
                        {p.invoice_number || p.quote_number || '-'}
                      </td>
                      <td>{p.contact_name || '-'}</td>
                      <td>{METHOD_LABELS[p.payment_method] || p.payment_method}</td>
                      <td className="text-right font-mono tabular-nums font-semibold text-[var(--status-success-text)]">
                        + {formatCOP(p.amount)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal: Registrar Abono / Anticipo */}
      {payTarget && (
        <div className="modal-overlay">
          <div className="modal max-w-md">
            <div className="modal-header">
              <div className="flex items-center gap-2.5">
                <div className="icon-box icon-box-sm icon-box-brand">
                  <IconCash size={16} />
                </div>
                <div>
                  <h3 className="text-base font-bold text-[var(--text-primary)]">
                    {payTarget.kind === 'quote' ? 'Registrar Anticipo' : 'Registrar Abono'}
                  </h3>
                  <p className="text-xs font-mono tabular-nums text-[var(--text-muted)]">
                    {payTarget.code} · {payTarget.label}
                  </p>
                </div>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPayTarget(null)}>
                <IconX size={18} />
              </button>
            </div>
            <form onSubmit={handleSubmitPayment}>
              <div className="modal-body space-y-4">
                <div className="p-3 rounded-lg bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex justify-between text-xs">
                  <span className="text-[var(--text-secondary)]">Saldo pendiente</span>
                  <span className="font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                    {formatCOP(payTarget.balance)} COP
                  </span>
                </div>

                <div className="input-group !mb-0">
                  <label className="input-label">Monto a recibir (COP) *</label>
                  <input
                    type="number"
                    required
                    min={1}
                    max={payTarget.balance}
                    className="input font-mono tabular-nums text-right"
                    value={payAmount}
                    onChange={(e) => setPayAmount(e.target.value)}
                  />
                  <div className="flex gap-2 mt-1.5">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setPayAmount(String(Math.min(payTarget.balance, Math.round(payTarget.total * 0.5))))}
                    >
                      50%
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setPayAmount(String(Math.round(payTarget.balance)))}
                    >
                      100% Saldo
                    </button>
                  </div>
                </div>

                <div className="input-group !mb-0">
                  <label className="input-label">Medio de Pago</label>
                  <select className="input" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    <option value="factus_pay">Factus Pay</option>
                    <option value="pse">PSE</option>
                    <option value="transfer">Transferencia Bancaria</option>
                    <option value="cash">Efectivo</option>
                    <option value="card">Tarjeta</option>
                  </select>
                </div>

                <div className="input-group !mb-0">
                  <label className="input-label">Referencia / Comprobante</label>
                  <input
                    type="text"
                    className="input font-mono"
                    placeholder="Ej: TRF-994021"
                    value={payRef}
                    onChange={(e) => setPayRef(e.target.value)}
                  />
                </div>

                <div className="input-group !mb-0">
                  <label className="input-label">Notas</label>
                  <input
                    type="text"
                    className="input"
                    placeholder="Observaciones del recaudo..."
                    value={payNotes}
                    onChange={(e) => setPayNotes(e.target.value)}
                  />
                </div>
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setPayTarget(null)}>
                  Cancelar
                </button>
                <button type="submit" className="btn btn-primary" disabled={isSavingPayment}>
                  {isSavingPayment ? 'Guardando...' : 'Guardar Recibo'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Generar Link Factus Pay */}
      {linkTarget && (
        <div className="modal-overlay">
          <div className="modal max-w-md">
            <div className="modal-header">
              <div className="flex items-center gap-2.5">
                <div className="icon-box icon-box-sm icon-box-brand">
                  <IconLink size={16} />
                </div>
                <div>
                  <h3 className="text-base font-bold text-[var(--text-primary)]">Link de Pago Factus Pay</h3>
                  <p className="text-xs font-mono tabular-nums text-[var(--text-muted)]">
                    {linkTarget.code} · {linkTarget.label}
                  </p>
                </div>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setLinkTarget(null)}>
                <IconX size={18} />
              </button>
            </div>

            {createdLink ? (
              <>
                <div className="modal-body space-y-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-[var(--text-secondary)]">Estado del link</span>
                    {getStatusBadge(createdLink.status)}
                  </div>
                  <div className="p-3 rounded-lg bg-[var(--bg-surface)] border border-[var(--border-subtle)] space-y-1.5">
                    <div className="text-xs font-mono text-[var(--text-muted)]">{createdLink.reference}</div>
                    <div className="text-xl font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                      {formatCOP(createdLink.amount)} COP
                    </div>
                    <div className="text-xs font-mono break-all text-[var(--status-success-text)] pt-1">
                      {createdLink.payment_url}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      className="btn btn-secondary justify-center"
                      onClick={() => handleCopy(createdLink.payment_url, createdLink.reference)}
                    >
                      <IconCopy size={15} />
                      <span>{copiedRef === createdLink.reference ? 'Copiado' : 'Copiar Link'}</span>
                    </button>
                    <a
                      className="btn btn-secondary justify-center"
                      href={`https://wa.me/${(linkTarget.phone || '').replace(/\D/g, '')}?text=${encodeURIComponent(
                        `Hola, te compartimos tu enlace seguro de pago Factus Pay por ${formatCOP(
                          createdLink.amount
                        )} COP (${createdLink.description}): ${createdLink.payment_url}`
                      )}`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <IconBrandWhatsapp size={15} />
                      <span>WhatsApp</span>
                    </a>
                  </div>
                </div>
                <div className="modal-footer">
                  <button type="button" className="btn btn-secondary" onClick={() => setLinkTarget(null)}>
                    Cerrar
                  </button>
                  {createdLink.status === 'pending' && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={confirmingLinkId === createdLink.id}
                      onClick={() => handleConfirmLink(createdLink.id)}
                    >
                      {confirmingLinkId === createdLink.id ? 'Conciliando...' : 'Confirmar Pago (Sandbox)'}
                    </button>
                  )}
                </div>
              </>
            ) : (
              <form onSubmit={handleCreateLink}>
                <div className="modal-body space-y-4">
                  <div className="input-group !mb-0">
                    <label className="input-label">Monto a cobrar (COP) *</label>
                    <input
                      type="number"
                      required
                      min={1}
                      max={linkTarget.balance}
                      className="input font-mono tabular-nums text-right"
                      value={linkAmount}
                      onChange={(e) => setLinkAmount(e.target.value)}
                    />
                  </div>
                  <div className="input-group !mb-0">
                    <label className="input-label">Concepto visible para el cliente</label>
                    <input
                      type="text"
                      required
                      className="input"
                      value={linkDesc}
                      onChange={(e) => setLinkDesc(e.target.value)}
                    />
                  </div>
                  <div className="input-group !mb-0">
                    <label className="input-label">Vigencia del enlace</label>
                    <select className="input" value={linkHours} onChange={(e) => setLinkHours(Number(e.target.value))}>
                      <option value={24}>24 horas</option>
                      <option value={72}>72 horas (Estándar)</option>
                      <option value={168}>7 días</option>
                    </select>
                  </div>
                </div>
                <div className="modal-footer">
                  <button type="button" className="btn btn-secondary" onClick={() => setLinkTarget(null)}>
                    Cancelar
                  </button>
                  <button type="submit" className="btn btn-primary" disabled={isCreatingLink}>
                    {isCreatingLink ? 'Generando...' : 'Generar Link Factus Pay'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
