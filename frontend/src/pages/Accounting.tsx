import React, { useState, useEffect } from 'react';
import { 
  IconPlus, 
  IconCash, 
  IconArrowUpRight, 
  IconArrowDownLeft, 
  IconAlertTriangle, 
  IconFileSpreadsheet,
  IconReceipt2,
  IconLink
} from '@tabler/icons-react';
import { api } from '../services/api';
import { tokenManager } from '../services/tokenManager';
import type { AccountingDashboard, AccountingEntry } from '../types';

export const Accounting: React.FC = () => {
  const [dashboard, setDashboard] = useState<AccountingDashboard | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<'all' | 'income' | 'expense'>('all');

  // Modal states
  const [showExpenseModal, setShowExpenseModal] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);

  // Expense Form
  const [expenseData, setExpenseData] = useState({
    category: 'arriendo',
    amount: 0,
    description: '',
    supplier_name: '',
    supplier_nit: '',
    reference_number: '',
    entry_date: new Date().toISOString().split('T')[0]
  });
  const [portalCopied, setPortalCopied] = useState(false);

  const fetchData = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.get<AccountingDashboard>('/accounting/dashboard');
      setDashboard(data);
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : 'Error al cargar contabilidad';
      setError(errorMsg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleCreateExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (expenseData.amount <= 0 || !expenseData.description) {
      setError('Por favor ingresa un monto válido y una descripción.');
      return;
    }

    try {
      setSaving(true);
      setError(null);
      await api.post<AccountingEntry>('/accounting/expenses', {
        category: expenseData.category,
        amount: Number(expenseData.amount),
        description: expenseData.description,
        supplier_name: expenseData.supplier_name.trim() || undefined,
        supplier_nit: expenseData.supplier_nit.trim() || undefined,
        reference_number: expenseData.reference_number.trim() || undefined,
        entry_date: new Date(expenseData.entry_date).toISOString()
      });
      setShowExpenseModal(false);
      setExpenseData({
        category: 'arriendo',
        amount: 0,
        description: '',
        supplier_name: '',
        supplier_nit: '',
        reference_number: '',
        entry_date: new Date().toISOString().split('T')[0]
      });
      await fetchData();
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : 'Error al registrar el gasto';
      setError(errorMsg);
    } finally {
      setSaving(false);
    }
  };

  const handleExportCSV = async () => {
    try {
      const token = tokenManager.getAccessToken();
      const response = await fetch(`/api/v1/accounting/accountant-pack?format=csv&month=${dashboard?.current_month || ''}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) throw new Error('Error al exportar');
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `paquete_contador_puc_${dashboard?.current_month || 'mes'}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('Error al descargar el Paquete Contador (CSV PUC).');
    }
  };

  const handleCopyAccountantPortal = async () => {
    try {
      const res = await api.post<{ portal_url: string }>('/accounting/accountant-portal-link', {});
      const fullUrl = `${window.location.origin}${res.portal_url}`;
      await navigator.clipboard.writeText(fullUrl);
      setPortalCopied(true);
      setTimeout(() => setPortalCopied(false), 2500);
    } catch {
      alert('No fue posible generar el enlace del Portal Contador.');
    }
  };

  const formatCOP = (amount: number) => {
    return new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 }).format(amount);
  };

  const formatDateCO = (value: string) => {
    const isoDay = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    if (isoDay) return `${isoDay[3]}/${isoDay[2]}/${isoDay[1]}`;
    return new Date(value).toLocaleDateString('es-CO', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    });
  };

  const formatPeriodCO = (value: string) => {
    const isoMonth = /^(\d{4})-(\d{2})$/.exec(value);
    if (isoMonth) return `${isoMonth[2]}/${isoMonth[1]}`;
    return value;
  };

  const formatRefLabel = (refType?: string | null, refId?: number | null) => {
    if (!refType) return '-';
    const labels: Record<string, string> = {
      invoice: 'Factura',
      purchase: 'Compra',
      expense: 'Gasto',
      quote: 'Cotización',
      payment: 'Recibo',
    };
    const label = labels[refType.toLowerCase()] || refType;
    return refId ? `${label} #${refId}` : label;
  };

  const formatCategoryLabel = (cat: string) => {
    const labels: Record<string, string> = {
      nomina: 'Nómina',
      arriendo: 'Arriendo',
      proveedores: 'Proveedores',
      servicios: 'Servicios',
      ventas: 'Ventas',
      anticipos: 'Anticipos',
      recaudo_cartera: 'Recaudo Cartera',
      transporte: 'Transporte',
      impuestos: 'Impuestos',
      otros: 'Otros',
    };
    return labels[cat.toLowerCase()] || cat;
  };

  const formatPctCO = (val: number) => `${Number(val).toFixed(1).replace('.', ',')}%`;

  const filteredEntries = dashboard?.recent_entries.filter(e => {
    if (typeFilter === 'all') return true;
    return e.entry_type === typeFilter;
  }) || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div className="flex items-center gap-3">
          <div className="icon-box icon-box-brand">
            <IconReceipt2 size={18} />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">Contabilidad &amp; Flujo de Caja</h1>
            <p className="text-xs text-[var(--text-secondary)] mt-0.5">
              Visibilidad financiera en tiempo real. Sincronización automática de facturas DIAN y compras.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-secondary flex items-center gap-1.5" onClick={handleCopyAccountantPortal}>
            <IconLink size={16} />
            <span>{portalCopied ? 'Link copiado' : 'Portal Contador'}</span>
          </button>
          <button type="button" className="btn btn-secondary flex items-center gap-1.5" onClick={handleExportCSV}>
            <IconFileSpreadsheet size={16} className="text-[var(--status-success-text)]" />
            <span>Paquete PUC (CSV)</span>
          </button>
          <button type="button" className="btn btn-primary flex items-center gap-1.5" onClick={() => setShowExpenseModal(true)}>
            <IconPlus size={16} />
            <span>Registrar Gasto</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="alert-banner alert-banner-danger">
          <div className="flex items-center gap-2">
            <IconAlertTriangle size={18} className="text-[var(--status-danger-text)] shrink-0" />
            <span>{error}</span>
          </div>
        </div>
      )}

      {/* Financial KPIs Banner */}
      {dashboard && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="stat-card">
            <div className="flex items-center justify-between">
              <div>
                <div className="stat-label">Ingresos del Mes ({dashboard.income_count} ventas)</div>
                <div className="stat-value text-[var(--status-success-text)]">{formatCOP(dashboard.month_income)}</div>
              </div>
              <div className="icon-box icon-box-brand">
                <IconArrowDownLeft size={20} />
              </div>
            </div>
            <div className="text-[11px] text-muted">100% sincronizado con facturas DIAN</div>
          </div>

          <div className="stat-card">
            <div className="flex items-center justify-between">
              <div>
                <div className="stat-label">Gastos del Mes ({dashboard.expense_count} registros)</div>
                <div className="stat-value text-[var(--status-danger-text)]">{formatCOP(dashboard.month_expenses)}</div>
              </div>
              <div className="icon-box icon-box-danger">
                <IconArrowUpRight size={20} />
              </div>
            </div>
            <div className="text-[11px] text-muted">Compras a proveedores + Gastos fijos</div>
          </div>

          <div className="stat-card">
            <div className="flex items-center justify-between">
              <div>
                <div className="stat-label">Utilidad Neta del Mes</div>
                <div className={`stat-value ${dashboard.is_profitable ? 'text-[var(--text-primary)]' : 'text-[var(--status-warning-text)]'}`}>
                  {formatCOP(dashboard.month_net_profit)}
                </div>
              </div>
              <div className={`icon-box ${dashboard.is_profitable ? '' : 'icon-box-warning'}`}>
                <IconCash size={20} />
              </div>
            </div>
            <div>
              <span className={`badge ${dashboard.is_profitable ? 'badge-success' : 'badge-danger'}`}>
                {dashboard.is_profitable ? 'Operación Rentable' : 'Operación en Déficit'}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Two Column Layout: Daily Cashflow & Category Breakdown */}
      {dashboard && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Daily Cash Flow */}
          <div className="card">
            <div className="card-header flex justify-between items-center">
              <h3 className="font-bold text-sm text-primary">Flujo de Caja Diario</h3>
              <span className="text-xs text-muted font-mono tabular-nums">{formatPeriodCO(dashboard.current_month)}</span>
            </div>
            <div className="card-body">
              {dashboard.daily_cash_flow.length === 0 ? (
                <div className="text-center py-8 text-secondary text-sm">Sin movimientos registrados este mes.</div>
              ) : (
                <div className="space-y-3">
                  {dashboard.daily_cash_flow.map((flow) => {
                    const incWidth = Math.min(100, Math.round((flow.income / (flow.income + flow.expense || 1)) * 100));
                    return (
                      <div key={flow.date} className="p-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-xs space-y-1.5">
                        <div className="flex justify-between items-center">
                          <span className="font-mono tabular-nums font-semibold text-[var(--text-primary)]">{formatDateCO(flow.date)}</span>
                          <span className={`font-mono tabular-nums font-semibold ${flow.net >= 0 ? 'text-[var(--status-success-text)]' : 'text-[var(--status-danger-text)]'}`}>
                            Neto: {formatCOP(flow.net)}
                          </span>
                        </div>
                        <div className="flex justify-between text-[11px] font-mono tabular-nums">
                          <span className="text-[var(--status-success-text)]">Ingresos: +{formatCOP(flow.income)}</span>
                          <span className="text-[var(--status-danger-text)]">Gastos: -{formatCOP(flow.expense)}</span>
                        </div>
                        {/* Visual bar */}
                        <div className="w-full bg-[var(--bg-subtle)] h-2 rounded-full overflow-hidden flex">
                          <div className="bg-[var(--brand-solid)] h-full" style={{ width: `${incWidth}%` }}></div>
                          <div className="bg-[var(--accent-danger)] h-full" style={{ width: `${100 - incWidth}%` }}></div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Expenses by Category */}
          <div className="card">
            <div className="card-header">
              <h3 className="font-bold text-sm text-primary">Desglose de Gastos por Categoría</h3>
            </div>
            <div className="card-body">
              {dashboard.expenses_by_category.length === 0 ? (
                <div className="text-center py-8 text-secondary text-sm">No hay gastos registrados aún.</div>
              ) : (
                <div className="space-y-4">
                  {dashboard.expenses_by_category.map((cat) => (
                    <div key={cat.category} className="space-y-1.5">
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-semibold text-[var(--text-primary)]">{formatCategoryLabel(cat.category)}</span>
                        <div className="text-right">
                          <span className="font-semibold font-mono tabular-nums mr-2 text-[var(--text-primary)]">{formatCOP(cat.total)}</span>
                          <span className="text-[var(--text-muted)] font-mono tabular-nums">({formatPctCO(cat.percentage)})</span>
                        </div>
                      </div>
                      <div className="w-full bg-[var(--bg-subtle)] h-2 rounded-full overflow-hidden">
                        <div 
                          className="bg-[var(--text-secondary)] h-full rounded-full transition-all" 
                          style={{ width: `${Math.min(100, cat.percentage)}%` }}
                        ></div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Accounting Entries Table */}
      <div className="card">
        <div className="card-header flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
          <h3 className="font-bold text-sm text-primary">Movimientos del Mes</h3>
          <div className="segmented-control">
            <button
              className={`segmented-item ${typeFilter === 'all' ? 'segmented-item-active' : ''}`}
              onClick={() => setTypeFilter('all')}
            >
              <span>Todos</span>
              <span className="segmented-item-badge">{dashboard?.recent_entries.length || 0}</span>
            </button>
            <button
              className={`segmented-item ${typeFilter === 'income' ? 'segmented-item-active' : ''}`}
              onClick={() => setTypeFilter('income')}
            >
              <IconArrowDownLeft size={14} className={typeFilter === 'income' ? '' : 'text-[var(--status-success-text)]'} />
              <span>Ingresos</span>
              <span className="segmented-item-badge">
                {dashboard?.recent_entries.filter(e => e.entry_type === 'income').length || 0}
              </span>
            </button>
            <button
              className={`segmented-item ${typeFilter === 'expense' ? 'segmented-item-active' : ''}`}
              onClick={() => setTypeFilter('expense')}
            >
              <IconArrowUpRight size={14} className={typeFilter === 'expense' ? '' : 'text-[var(--status-danger-text)]'} />
              <span>Gastos</span>
              <span className="segmented-item-badge">
                {dashboard?.recent_entries.filter(e => e.entry_type === 'expense').length || 0}
              </span>
            </button>
          </div>
        </div>
        <div className="table-container">
          <table className="table">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Tipo</th>
                <th>Categoría</th>
                <th>Descripción</th>
                <th>Referencia</th>
                <th className="text-right">Monto</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="text-center py-10 text-secondary">Cargando movimientos...</td>
                </tr>
              ) : filteredEntries.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-10 text-secondary">
                    No se encontraron registros contables.
                  </td>
                </tr>
              ) : (
                filteredEntries.map((e) => (
                  <tr key={e.id}>
                    <td className="text-xs text-[var(--text-muted)] font-mono tabular-nums">
                      {new Date(e.entry_date).toLocaleDateString('es-CO', {
                        day: '2-digit',
                        month: '2-digit',
                        year: 'numeric',
                      })}
                    </td>
                    <td>
                      <span className={`badge ${e.entry_type === 'income' ? 'badge-success' : 'badge-danger'}`}>
                        {e.entry_type === 'income' ? (
                          <>
                            <IconArrowDownLeft size={13} className="inline mr-1" />
                            Ingreso
                          </>
                        ) : (
                          <>
                            <IconArrowUpRight size={13} className="inline mr-1" />
                            Gasto
                          </>
                        )}
                      </span>
                    </td>
                    <td>
                      <span className="badge badge-neutral">
                        {formatCategoryLabel(e.category)}
                      </span>
                    </td>
                    <td className="font-medium text-[var(--text-primary)]">{e.description}</td>
                    <td className="text-xs text-[var(--text-muted)] font-mono tabular-nums">
                      {formatRefLabel(e.reference_type, e.reference_id)}
                    </td>
                    <td className={`text-right font-semibold font-mono tabular-nums ${e.entry_type === 'income' ? 'text-[var(--status-success-text)]' : 'text-[var(--status-danger-text)]'}`}>
                      {e.entry_type === 'income' ? '+' : '-'}{formatCOP(e.amount)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* MODAL: REGISTRAR GASTO */}
      {showExpenseModal && (
        <div className="modal-overlay">
          <div className="modal">
            <div className="modal-header">
              <h3 className="font-bold text-base text-primary">Registrar Nuevo Gasto Operativo</h3>
              <button className="btn-ghost p-1 rounded text-muted hover:text-primary" onClick={() => setShowExpenseModal(false)}>✕</button>
            </div>
            <form onSubmit={handleCreateExpense}>
              <div className="modal-body space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div className="input-group">
                    <label className="input-label">Categoría *</label>
                    <select
                      className="input"
                      value={expenseData.category}
                      onChange={(e) => setExpenseData({ ...expenseData, category: e.target.value })}
                    >
                      <option value="arriendo">Arriendo</option>
                      <option value="nomina">Nómina / Salarios</option>
                      <option value="servicios">Servicios Públicos / Internet</option>
                      <option value="transporte">Transporte / Gasolina</option>
                      <option value="impuestos">Impuestos / Tasas</option>
                      <option value="proveedores">Proveedores / Materiales</option>
                      <option value="otros">Otros Gastos</option>
                    </select>
                  </div>
                  <div className="input-group">
                    <label className="input-label">Monto (COP) *</label>
                    <input
                      type="number"
                      required
                      min={100}
                      className="input font-mono font-bold"
                      placeholder="ej: 350000"
                      value={expenseData.amount || ''}
                      onChange={(e) => setExpenseData({ ...expenseData, amount: Number(e.target.value) })}
                    />
                  </div>
                </div>

                <div className="input-group">
                  <label className="input-label">Descripción del Gasto *</label>
                  <input
                    type="text"
                    required
                    className="input"
                    placeholder="ej: Pago de internet fibra óptica oficina"
                    value={expenseData.description}
                    onChange={(e) => setExpenseData({ ...expenseData, description: e.target.value })}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="input-group">
                    <label className="input-label">Proveedor / Tercero (Opcional)</label>
                    <input
                      type="text"
                      className="input"
                      placeholder="Ej. Juan Pérez / AWS"
                      value={expenseData.supplier_name}
                      onChange={(e) => setExpenseData({ ...expenseData, supplier_name: e.target.value })}
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label">NIT / Cédula (Opcional)</label>
                    <input
                      type="text"
                      className="input font-mono"
                      placeholder="Ej. 901234567-1"
                      value={expenseData.supplier_nit}
                      onChange={(e) => setExpenseData({ ...expenseData, supplier_nit: e.target.value })}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="input-group">
                    <label className="input-label">Fecha del Gasto</label>
                    <input
                      type="date"
                      required
                      className="input font-mono"
                      value={expenseData.entry_date}
                      onChange={(e) => setExpenseData({ ...expenseData, entry_date: e.target.value })}
                    />
                  </div>
                  <div className="input-group">
                    <label className="input-label">No. Soporte / Factura (Opcional)</label>
                    <input
                      type="text"
                      className="input font-mono"
                      placeholder="Ej. FE-1024"
                      value={expenseData.reference_number}
                      onChange={(e) => setExpenseData({ ...expenseData, reference_number: e.target.value })}
                    />
                  </div>
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setShowExpenseModal(false)}>
                  Cancelar
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Guardando...' : 'Guardar Gasto'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Accounting;
