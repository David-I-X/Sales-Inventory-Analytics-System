import { useState, useEffect } from 'react';
import type { FormEvent } from 'react';
import {
  IconShieldCheck,
  IconFileCode,
  IconReceiptTax,
  IconUsers,
  IconCheck,
  IconAlertCircle,
  IconX,
  IconDownload,
  IconPlus,
  IconCalculator,
} from '@tabler/icons-react';
import { api, API_BASE } from '../services/api';
import { tokenManager } from '../services/tokenManager';
import type { Invoice } from '../types';

interface FiscalSummary {
  credit_notes: { count: number; total_cop: number };
  support_documents: { count: number; total_cop: number };
  radian_received: {
    count: number;
    total_cop: number;
    counts: { pending: number; in_progress: number; accepted: number; rejected: number };
  };
  payroll: { count: number; total_net_cop: number };
  credit_note_concepts: Record<string, string>;
  radian_event_labels: Record<string, string>;
}

interface CreditNoteItem {
  id: number;
  credit_note_number: string;
  invoice_number: string;
  correction_concept_code: string;
  reason: string;
  total: number;
  cude: string | null;
  dian_status: string;
  issued_at: string;
}

interface SupportDocumentItem {
  id: number;
  document_number: string;
  supplier_name: string;
  supplier_nit: string;
  subtotal: number;
  retefuente_amount: number;
  total: number;
  cuds: string | null;
  dian_status: string;
  issued_at: string;
}

interface RadianEventLog {
  code: string;
  label: string;
  cude?: string;
  reason?: string;
  emitted_at: string;
}

interface ReceivedInvoiceItem {
  id: number;
  supplier_name: string;
  supplier_nit: string;
  invoice_number: string;
  total: number;
  is_credit: boolean;
  events: RadianEventLog[];
  radian_status: string;
  accounting_entry_id: number | null;
  created_at: string;
}

interface PayrollItem {
  id: number;
  payroll_number: string;
  period_month: string;
  employee_name: string;
  employee_document: string;
  base_salary: number;
  days_worked: number;
  transport_allowance: number;
  total_accrued: number;
  total_deductions: number;
  net_pay: number;
  cune: string | null;
  dian_status: string;
}

interface PayrollPreview {
  earned_salary: number;
  transport_allowance: number;
  ibc: number;
  health_deduction: number;
  pension_deduction: number;
  total_accrued: number;
  total_deductions: number;
  net_pay: number;
}

type TabKey = 'credit_notes' | 'dse' | 'radian' | 'payroll';

const formatCOP = (val: number) =>
  new Intl.NumberFormat('es-CO', {
    style: 'currency',
    currency: 'COP',
    maximumFractionDigits: 0,
  }).format(Number(val) || 0);

const RADIAN_BADGE: Record<string, { label: string; cls: string }> = {
  pending: { label: 'Pendiente acuse', cls: 'badge-warning' },
  '030_received': { label: '030 Acuse recibido', cls: 'badge-neutral' },
  '032_goods_received': { label: '032 Bien recibido', cls: 'badge-neutral' },
  '033_accepted': { label: '033 Aceptada', cls: 'badge-dian' },
  '031_rejected': { label: '031 Rechazada', cls: 'badge-danger' },
};

export default function FiscalCenter() {
  const [activeTab, setActiveTab] = useState<TabKey>('credit_notes');
  const [summary, setSummary] = useState<FiscalSummary | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [creditNotes, setCreditNotes] = useState<CreditNoteItem[]>([]);
  const [supportDocs, setSupportDocs] = useState<SupportDocumentItem[]>([]);
  const [receivedInvoices, setReceivedInvoices] = useState<ReceivedInvoiceItem[]>([]);
  const [payrolls, setPayrolls] = useState<PayrollItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Nota Crédito form
  const [cnInvoiceId, setCnInvoiceId] = useState<string>('');
  const [cnConcept, setCnConcept] = useState<string>('1');
  const [cnAmount, setCnAmount] = useState<string>('');
  const [cnReason, setCnReason] = useState<string>('Devolución / ajuste comercial');

  // Documento Soporte form
  const [dseName, setDseName] = useState('');
  const [dseNit, setDseNit] = useState('');
  const [dseDesc, setDseDesc] = useState('');
  const [dsePrice, setDsePrice] = useState('');
  const [dseRetePct, setDseRetePct] = useState('0');

  // RADIAN form
  const [radSupplier, setRadSupplier] = useState('');
  const [radNit, setRadNit] = useState('');
  const [radNumber, setRadNumber] = useState('');
  const [radTotal, setRadTotal] = useState('');

  // Nómina form
  const [payPeriod, setPayPeriod] = useState(() => new Date().toISOString().slice(0, 7));
  const [payEmpName, setPayEmpName] = useState('');
  const [payEmpDoc, setPayEmpDoc] = useState('');
  const [paySalary, setPaySalary] = useState('1500000');
  const [payDays, setPayDays] = useState('30');
  const [payOvertime, setPayOvertime] = useState('0');
  const [payBonuses, setPayBonuses] = useState('0');
  const [payOtherDed, setPayOtherDed] = useState('0');
  const [payTransport, setPayTransport] = useState(true);
  const [payPreview, setPayPreview] = useState<PayrollPreview | null>(null);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [sumRes, invRes, cnRes, dseRes, radRes, payRes] = await Promise.all([
        api.get<FiscalSummary>('/fiscal/summary'),
        api.get<Invoice[]>('/dian/invoices').catch(() => []),
        api.get<CreditNoteItem[]>('/fiscal/credit-notes'),
        api.get<SupportDocumentItem[]>('/fiscal/support-documents'),
        api.get<ReceivedInvoiceItem[]>('/fiscal/radian/received'),
        api.get<PayrollItem[]>('/fiscal/payroll'),
      ]);
      setSummary(sumRes);
      setInvoices(invRes || []);
      setCreditNotes(cnRes || []);
      setSupportDocs(dseRes || []);
      setReceivedInvoices(radRes || []);
      setPayrolls(payRes || []);
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo cargar el Centro Fiscal DIAN.',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleDownloadXml = async (inv: Invoice) => {
    try {
      const token = tokenManager.getAccessToken();
      const resp = await fetch(`${API_BASE}/fiscal/invoices/${inv.id}/xml`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) throw new Error('No se pudo descargar el XML.');
      const xmlText = await resp.text();
      const source = resp.headers.get('X-XML-Source') || 'ubl';
      const blob = new Blob([xmlText], { type: 'application/xml' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${inv.invoice_number}.xml`;
      a.click();
      URL.revokeObjectURL(url);
      setFeedback({
        type: 'success',
        message: `XML descargado para ${inv.invoice_number} (${source === 'factus_v2' ? 'Oficial Factus V2' : 'Vista previa UBL 2.1'}).`,
      });
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error descargando XML.',
      });
    }
  };

  const handleCreateCreditNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!cnInvoiceId || !cnAmount) return;
    setBusy(true);
    setFeedback(null);
    try {
      await api.post('/fiscal/credit-notes', {
        invoice_id: Number(cnInvoiceId),
        correction_concept_code: cnConcept,
        reason: cnReason.trim() || 'Ajuste comercial',
        amount: Number(cnAmount),
        auto_accounting: true,
      });
      setCnAmount('');
      setFeedback({ type: 'success', message: 'Nota Crédito emitida y aplicada a cartera.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error emitiendo Nota Crédito.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleCreateDse = async (e: FormEvent) => {
    e.preventDefault();
    if (!dseName.trim() || !dseNit.trim() || !dseDesc.trim() || !dsePrice) return;
    setBusy(true);
    setFeedback(null);
    try {
      await api.post('/fiscal/support-documents', {
        supplier_name: dseName.trim(),
        supplier_nit: dseNit.trim(),
        retefuente_pct: Number(dseRetePct || 0),
        items: [{ description: dseDesc.trim(), quantity: 1, unit_price: Number(dsePrice) }],
        auto_accounting: true,
      });
      setDseName('');
      setDseNit('');
      setDseDesc('');
      setDsePrice('');
      setFeedback({ type: 'success', message: 'Documento Soporte Electrónico (DSE) emitido.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error emitiendo Documento Soporte.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleRegisterReceived = async (e: FormEvent) => {
    e.preventDefault();
    if (!radSupplier.trim() || !radNit.trim() || !radNumber.trim() || !radTotal) return;
    setBusy(true);
    setFeedback(null);
    try {
      await api.post('/fiscal/radian/received', {
        supplier_name: radSupplier.trim(),
        supplier_nit: radNit.trim(),
        invoice_number: radNumber.trim(),
        total: Number(radTotal),
        is_credit: true,
      });
      setRadSupplier('');
      setRadNit('');
      setRadNumber('');
      setRadTotal('');
      setFeedback({ type: 'success', message: 'Factura recibida registrada. Lista para evento 030.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error registrando factura recibida.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleEmitRadian = async (docId: number, eventCode: string) => {
    setBusy(true);
    setFeedback(null);
    try {
      await api.post(`/fiscal/radian/received/${docId}/events`, {
        event_code: eventCode,
        auto_accounting: true,
      });
      setFeedback({
        type: 'success',
        message: `Evento RADIAN ${eventCode} emitido correctamente.${eventCode === '033' ? ' Gasto deducible causado en Contabilidad.' : ''}`,
      });
      await loadAll();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error emitiendo evento RADIAN.',
      });
    } finally {
      setBusy(false);
    }
  };

  const buildPayrollPayload = () => ({
    period_month: payPeriod,
    employee_name: payEmpName.trim() || 'Empleado Demo',
    employee_document: payEmpDoc.trim() || '1000000000',
    base_salary: Number(paySalary || 0),
    days_worked: Number(payDays || 30),
    overtime_amount: Number(payOvertime || 0),
    bonuses: Number(payBonuses || 0),
    other_deductions: Number(payOtherDed || 0),
    include_transport_allowance: payTransport,
    auto_accounting: true,
  });

  const handlePreviewPayroll = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await api.post<PayrollPreview>('/fiscal/payroll/preview', buildPayrollPayload());
      setPayPreview(res);
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo calcular la nómina.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleEmitPayroll = async (e: FormEvent) => {
    e.preventDefault();
    if (!payEmpName.trim() || !payEmpDoc.trim()) return;
    setBusy(true);
    setFeedback(null);
    try {
      await api.post('/fiscal/payroll', buildPayrollPayload());
      setPayEmpName('');
      setPayEmpDoc('');
      setPayPreview(null);
      setFeedback({ type: 'success', message: 'Nómina Electrónica emitida con CUNE y causada en Contabilidad.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error emitiendo Nómina Electrónica.',
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5 max-w-[1440px]">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-end gap-3">
        <div>
          <h1 className="text-[22px] font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
            Centro Fiscal DIAN / Factus V2
          </h1>
          <p className="text-[13px] text-[var(--text-secondary)] mt-1">
            Notas Crédito, XML UBL 2.1, Documento Soporte (DSE), Acuses RADIAN (030–033) y Nómina Electrónica.
          </p>
        </div>
        <span className="badge badge-dian">
          <IconShieldCheck size={13} />
          <span>Ecosistema Factus V2</span>
        </span>
      </div>

      {feedback && (
        <div
          className={`alert-banner ${
            feedback.type === 'success' ? 'alert-banner-info' : 'alert-banner-danger'
          }`}
        >
          <div className="flex items-center gap-2 text-xs font-medium">
            {feedback.type === 'success' ? (
              <IconCheck size={15} />
            ) : (
              <IconAlertCircle size={15} style={{ color: 'var(--status-danger-text)' }} />
            )}
            <span>{feedback.message}</span>
          </div>
          <button
            type="button"
            className="btn-ghost p-1 rounded"
            onClick={() => setFeedback(null)}
          >
            <IconX size={14} />
          </button>
        </div>
      )}

      {/* KPI Strip */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="stat-card">
          <div className="stat-label">Notas Crédito</div>
          <div className="stat-value mono-num">{formatCOP(summary?.credit_notes.total_cop ?? 0)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)] mono-num">
            {summary?.credit_notes.count ?? 0} emitidas
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Documento Soporte (DSE)</div>
          <div className="stat-value mono-num">{formatCOP(summary?.support_documents.total_cop ?? 0)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)] mono-num">
            {summary?.support_documents.count ?? 0} emitidos
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Acuses RADIAN</div>
          <div className="stat-value mono-num">{summary?.radian_received.counts.accepted ?? 0}</div>
          <div className="text-[11.5px] text-[var(--text-muted)] mono-num">
            {summary?.radian_received.counts.pending ?? 0} pendientes · {summary?.radian_received.counts.in_progress ?? 0} en curso
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Nómina Electrónica</div>
          <div className="stat-value mono-num">{formatCOP(summary?.payroll.total_net_cop ?? 0)}</div>
          <div className="text-[11.5px] text-[var(--text-muted)] mono-num">
            {summary?.payroll.count ?? 0} desprendibles
          </div>
        </div>
      </section>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2">
        {(
          [
            { key: 'credit_notes', label: 'Notas Crédito & XML', icon: IconFileCode },
            { key: 'dse', label: 'Documento Soporte (DSE)', icon: IconReceiptTax },
            { key: 'radian', label: 'Acuses RADIAN (030–033)', icon: IconShieldCheck },
            { key: 'payroll', label: 'Nómina Electrónica', icon: IconUsers },
          ] as const
        ).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key)}
            className={`btn btn-sm ${activeTab === key ? 'btn-primary' : 'btn-secondary'}`}
          >
            <Icon size={15} />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="card p-10 text-center text-xs text-[var(--text-muted)]">
          Cargando documentos fiscales...
        </div>
      ) : (
        <>
          {/* TAB 1: Notas Crédito & XML */}
          {activeTab === 'credit_notes' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <form onSubmit={handleCreateCreditNote} className="card p-4 lg:col-span-4 space-y-3 h-fit">
                <h2 className="text-[14px] font-semibold">Emitir Nota Crédito</h2>
                <div>
                  <label className="input-label block mb-1">Factura origen</label>
                  <select
                    className="input text-xs"
                    value={cnInvoiceId}
                    onChange={(e) => setCnInvoiceId(e.target.value)}
                    required
                  >
                    <option value="">Seleccionar factura...</option>
                    {invoices.map((inv) => (
                      <option key={inv.id} value={inv.id}>
                        {inv.invoice_number} — {formatCOP(inv.total)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="input-label block mb-1">Concepto DIAN</label>
                  <select
                    className="input text-xs"
                    value={cnConcept}
                    onChange={(e) => setCnConcept(e.target.value)}
                  >
                    <option value="1">1 — Devolución parcial</option>
                    <option value="2">2 — Anulación total</option>
                    <option value="3">3 — Rebaja o descuento</option>
                    <option value="4">4 — Ajuste de precio</option>
                    <option value="5">5 — Otros</option>
                  </select>
                </div>
                <div>
                  <label className="input-label block mb-1">Monto a acreditar (COP, IVA inc.)</label>
                  <input
                    type="number"
                    min="1"
                    step="any"
                    className="input mono-num text-xs"
                    value={cnAmount}
                    onChange={(e) => setCnAmount(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">Motivo</label>
                  <input
                    type="text"
                    className="input text-xs"
                    value={cnReason}
                    onChange={(e) => setCnReason(e.target.value)}
                  />
                </div>
                <button type="submit" disabled={busy} className="btn btn-primary w-full">
                  <IconPlus size={15} />
                  <span>{busy ? 'Emitiendo...' : 'Emitir Nota Crédito'}</span>
                </button>
              </form>

              <div className="lg:col-span-8 space-y-4">
                <div className="card">
                  <div className="card-header">
                    <h2 className="text-[14px] font-semibold">Notas Crédito Emitidas</h2>
                  </div>
                  <div className="table-container">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>NC</th>
                          <th>Factura</th>
                          <th>Motivo</th>
                          <th>CUDE</th>
                          <th className="text-right">Total</th>
                        </tr>
                      </thead>
                      <tbody>
                        {creditNotes.length === 0 ? (
                          <tr>
                            <td colSpan={5} className="text-center py-6 text-xs text-[var(--text-muted)]">
                              Sin notas crédito emitidas todavía.
                            </td>
                          </tr>
                        ) : (
                          creditNotes.map((cn) => (
                            <tr key={cn.id}>
                              <td className="mono-num font-semibold">{cn.credit_note_number}</td>
                              <td className="mono-num text-xs">{cn.invoice_number}</td>
                              <td className="text-xs">{cn.reason}</td>
                              <td className="mono-num text-[11px] text-[var(--text-muted)]">
                                {cn.cude ? `${cn.cude.slice(0, 14)}...` : '—'}
                              </td>
                              <td className="text-right mono-num font-semibold">{formatCOP(cn.total)}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="card">
                  <div className="card-header">
                    <h2 className="text-[14px] font-semibold">Descarga XML UBL 2.1 de Facturas</h2>
                  </div>
                  <div className="divide-y divide-[var(--border-subtle)] max-h-[260px] overflow-y-auto">
                    {invoices.slice(0, 8).map((inv) => (
                      <div key={inv.id} className="px-4 py-2.5 flex items-center justify-between gap-2 text-xs">
                        <div>
                          <span className="mono-num font-semibold">{inv.invoice_number}</span>
                          <span className="text-[var(--text-muted)] ml-2 mono-num">
                            {formatCOP(inv.total)}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDownloadXml(inv)}
                          className="btn btn-secondary btn-sm"
                        >
                          <IconDownload size={14} />
                          <span>XML</span>
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: Documento Soporte (DSE) */}
          {activeTab === 'dse' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <form onSubmit={handleCreateDse} className="card p-4 lg:col-span-4 space-y-3 h-fit">
                <h2 className="text-[14px] font-semibold">Nuevo Documento Soporte</h2>
                <p className="text-[11.5px] text-[var(--text-muted)]">
                  Para compras a personas/proveedores no obligados a facturar electrónicamente (sin IVA).
                </p>
                <div>
                  <label className="input-label block mb-1">Nombre del proveedor</label>
                  <input
                    type="text"
                    className="input text-xs"
                    value={dseName}
                    onChange={(e) => setDseName(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">Cédula o NIT</label>
                  <input
                    type="text"
                    className="input mono-num text-xs"
                    value={dseNit}
                    onChange={(e) => setDseNit(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">Concepto / Servicio</label>
                  <input
                    type="text"
                    className="input text-xs"
                    value={dseDesc}
                    onChange={(e) => setDseDesc(e.target.value)}
                    required
                  />
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="input-label block mb-1">Valor (COP)</label>
                    <input
                      type="number"
                      min="1"
                      className="input mono-num text-xs"
                      value={dsePrice}
                      onChange={(e) => setDsePrice(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="input-label block mb-1">ReteFuente %</label>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="0.5"
                      className="input mono-num text-xs"
                      value={dseRetePct}
                      onChange={(e) => setDseRetePct(e.target.value)}
                    />
                  </div>
                </div>
                <button type="submit" disabled={busy} className="btn btn-primary w-full">
                  <IconPlus size={15} />
                  <span>{busy ? 'Emitiendo...' : 'Emitir DSE'}</span>
                </button>
              </form>

              <div className="card lg:col-span-8">
                <div className="card-header">
                  <h2 className="text-[14px] font-semibold">Documentos Soporte Emitidos</h2>
                </div>
                <div className="table-container">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>N° DSE</th>
                        <th>Proveedor</th>
                        <th>NIT/CC</th>
                        <th className="text-right">ReteFuente</th>
                        <th className="text-right">Neto</th>
                        <th>CUDS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {supportDocs.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-xs text-[var(--text-muted)]">
                            Aún no hay documentos soporte emitidos.
                          </td>
                        </tr>
                      ) : (
                        supportDocs.map((d) => (
                          <tr key={d.id}>
                            <td className="mono-num font-semibold">{d.document_number}</td>
                            <td className="text-xs font-medium">{d.supplier_name}</td>
                            <td className="mono-num text-xs">{d.supplier_nit}</td>
                            <td className="text-right mono-num text-xs">{formatCOP(d.retefuente_amount)}</td>
                            <td className="text-right mono-num font-semibold">{formatCOP(d.total)}</td>
                            <td className="mono-num text-[11px] text-[var(--text-muted)]">
                              {d.cuds ? `${d.cuds.slice(0, 12)}...` : '—'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: Acuses RADIAN */}
          {activeTab === 'radian' && (
            <div className="space-y-4">
              <form
                onSubmit={handleRegisterReceived}
                className="card p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end"
              >
                <div>
                  <label className="input-label block mb-1">Proveedor</label>
                  <input
                    type="text"
                    className="input text-xs"
                    value={radSupplier}
                    onChange={(e) => setRadSupplier(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">NIT</label>
                  <input
                    type="text"
                    className="input mono-num text-xs"
                    value={radNit}
                    onChange={(e) => setRadNit(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">N° Factura</label>
                  <input
                    type="text"
                    className="input mono-num text-xs"
                    value={radNumber}
                    onChange={(e) => setRadNumber(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="input-label block mb-1">Total (COP)</label>
                  <input
                    type="number"
                    min="1"
                    className="input mono-num text-xs"
                    value={radTotal}
                    onChange={(e) => setRadTotal(e.target.value)}
                    required
                  />
                </div>
                <button type="submit" disabled={busy} className="btn btn-primary w-full">
                  <IconPlus size={15} />
                  <span>Registrar</span>
                </button>
              </form>

              <div className="card">
                <div className="card-header">
                  <div>
                    <h2 className="text-[14px] font-semibold">Facturas Recibidas — Flujo Legal RADIAN</h2>
                    <p className="text-[11.5px] text-[var(--text-muted)]">
                      Secuencia obligatoria DIAN: 030 Acuse → 032 Recibo Bien → 033 Aceptar (causa gasto deducible) / 031 Rechazar.
                    </p>
                  </div>
                </div>
                <div className="table-container">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Factura</th>
                        <th>Proveedor</th>
                        <th className="text-right">Total</th>
                        <th>Estado RADIAN</th>
                        <th className="text-right">Siguiente Evento</th>
                      </tr>
                    </thead>
                    <tbody>
                      {receivedInvoices.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="text-center py-6 text-xs text-[var(--text-muted)]">
                            No hay facturas a crédito recibidas registradas.
                          </td>
                        </tr>
                      ) : (
                        receivedInvoices.map((r) => {
                          const badge = RADIAN_BADGE[r.radian_status] || RADIAN_BADGE.pending;
                          return (
                            <tr key={r.id}>
                              <td className="mono-num font-semibold">{r.invoice_number}</td>
                              <td className="text-xs">
                                <div className="font-medium">{r.supplier_name}</div>
                                <div className="mono-num text-[11px] text-[var(--text-muted)]">
                                  NIT {r.supplier_nit}
                                </div>
                              </td>
                              <td className="text-right mono-num font-semibold">{formatCOP(r.total)}</td>
                              <td>
                                <span className={`badge ${badge.cls}`}>{badge.label}</span>
                              </td>
                              <td className="text-right">
                                <div className="inline-flex gap-1.5 justify-end">
                                  {r.radian_status === 'pending' && (
                                    <button
                                      type="button"
                                      disabled={busy}
                                      onClick={() => handleEmitRadian(r.id, '030')}
                                      className="btn btn-primary btn-sm"
                                    >
                                      030 Acuse
                                    </button>
                                  )}
                                  {r.radian_status === '030_received' && (
                                    <button
                                      type="button"
                                      disabled={busy}
                                      onClick={() => handleEmitRadian(r.id, '032')}
                                      className="btn btn-primary btn-sm"
                                    >
                                      032 Recibo Bien
                                    </button>
                                  )}
                                  {r.radian_status === '032_goods_received' && (
                                    <>
                                      <button
                                        type="button"
                                        disabled={busy}
                                        onClick={() => handleEmitRadian(r.id, '033')}
                                        className="btn btn-primary btn-sm"
                                      >
                                        033 Aceptar
                                      </button>
                                      <button
                                        type="button"
                                        disabled={busy}
                                        onClick={() => handleEmitRadian(r.id, '031')}
                                        className="btn btn-secondary btn-sm"
                                      >
                                        031 Rechazar
                                      </button>
                                    </>
                                  )}
                                  {(r.radian_status === '033_accepted' || r.radian_status === '031_rejected') && (
                                    <span className="text-[11px] text-[var(--text-muted)]">Cerrada</span>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: Nómina Electrónica */}
          {activeTab === 'payroll' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <form onSubmit={handleEmitPayroll} className="card p-4 lg:col-span-5 space-y-3 h-fit">
                <h2 className="text-[14px] font-semibold">Liquidar Nómina Electrónica</h2>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="input-label block mb-1">Periodo (YYYY-MM)</label>
                    <input
                      type="month"
                      className="input mono-num text-xs"
                      value={payPeriod}
                      onChange={(e) => setPayPeriod(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="input-label block mb-1">Días trabajados</label>
                    <input
                      type="number"
                      min="1"
                      max="30"
                      className="input mono-num text-xs"
                      value={payDays}
                      onChange={(e) => setPayDays(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="input-label block mb-1">Empleado</label>
                    <input
                      type="text"
                      className="input text-xs"
                      value={payEmpName}
                      onChange={(e) => setPayEmpName(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="input-label block mb-1">Cédula</label>
                    <input
                      type="text"
                      className="input mono-num text-xs"
                      value={payEmpDoc}
                      onChange={(e) => setPayEmpDoc(e.target.value)}
                      required
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="input-label block mb-1">Salario base (COP)</label>
                    <input
                      type="number"
                      min="1"
                      className="input mono-num text-xs"
                      value={paySalary}
                      onChange={(e) => setPaySalary(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="input-label block mb-1">Horas extra (COP)</label>
                    <input
                      type="number"
                      min="0"
                      className="input mono-num text-xs"
                      value={payOvertime}
                      onChange={(e) => setPayOvertime(e.target.value)}
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="input-label block mb-1">Bonos salariales</label>
                    <input
                      type="number"
                      min="0"
                      className="input mono-num text-xs"
                      value={payBonuses}
                      onChange={(e) => setPayBonuses(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="input-label block mb-1">Otras deducciones</label>
                    <input
                      type="number"
                      min="0"
                      className="input mono-num text-xs"
                      value={payOtherDed}
                      onChange={(e) => setPayOtherDed(e.target.value)}
                    />
                  </div>
                </div>
                <label className="flex items-center gap-2 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={payTransport}
                    onChange={(e) => setPayTransport(e.target.checked)}
                    className="accent-[var(--brand-solid)]"
                  />
                  <span>Incluir auxilio de transporte (automático si &le; 2 SMMLV)</span>
                </label>

                {payPreview && (
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 text-xs space-y-1">
                    <div className="flex justify-between">
                      <span className="text-[var(--text-muted)]">Devengado (incl. aux. transp.):</span>
                      <span className="mono-num font-semibold">{formatCOP(payPreview.total_accrued)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[var(--text-muted)]">IBC (Salud 4% / Pensión 4%):</span>
                      <span className="mono-num">
                        {formatCOP(payPreview.ibc)} (-{formatCOP(payPreview.health_deduction + payPreview.pension_deduction)})
                      </span>
                    </div>
                    <div className="flex justify-between pt-1 border-t border-[var(--border-subtle)] font-semibold">
                      <span>Neto a pagar:</span>
                      <span className="mono-num text-[var(--status-success-text)]">
                        {formatCOP(payPreview.net_pay)}
                      </span>
                    </div>
                  </div>
                )}

                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handlePreviewPayroll}
                    className="btn btn-secondary flex-1"
                  >
                    <IconCalculator size={15} />
                    <span>Calcular</span>
                  </button>
                  <button type="submit" disabled={busy} className="btn btn-primary flex-1">
                    <IconPlus size={15} />
                    <span>Emitir</span>
                  </button>
                </div>
              </form>

              <div className="card lg:col-span-7">
                <div className="card-header">
                  <h2 className="text-[14px] font-semibold">Desprendibles de Nómina Emitidos</h2>
                </div>
                <div className="table-container">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>N°</th>
                        <th>Periodo</th>
                        <th>Empleado</th>
                        <th className="text-right">Devengado</th>
                        <th className="text-right">Neto</th>
                        <th>CUNE</th>
                      </tr>
                    </thead>
                    <tbody>
                      {payrolls.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-xs text-[var(--text-muted)]">
                            Aún no hay nóminas electrónicas emitidas.
                          </td>
                        </tr>
                      ) : (
                        payrolls.map((p) => (
                          <tr key={p.id}>
                            <td className="mono-num font-semibold">{p.payroll_number}</td>
                            <td className="mono-num text-xs">{p.period_month}</td>
                            <td className="text-xs font-medium">{p.employee_name}</td>
                            <td className="text-right mono-num text-xs">{formatCOP(p.total_accrued)}</td>
                            <td className="text-right mono-num font-semibold">{formatCOP(p.net_pay)}</td>
                            <td className="mono-num text-[11px] text-[var(--text-muted)]">
                              {p.cune ? `${p.cune.slice(0, 12)}...` : '—'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
