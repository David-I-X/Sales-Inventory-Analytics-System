import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  IconCheck,
  IconAlertCircle,
  IconDownload,
  IconLock,
  IconArrowRight,
  IconFileText,
} from '@tabler/icons-react';
import { BrandLogo } from '../components/brand/BrandLogo';
import type { PublicQuoteData } from '../types';

export default function PublicQuoteApproval() {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const [quote, setQuote] = useState<PublicQuoteData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [approverName, setApproverName] = useState('');
  const [approving, setApproving] = useState(false);

  useEffect(() => {
    if (!token) return;
    setLoading(true);
    fetch(`/api/v1/quotes/public/${encodeURIComponent(token)}`)
      .then(async (resp) => {
        if (!resp.ok) throw new Error('Cotización no encontrada o enlace inválido.');
        return resp.json() as Promise<PublicQuoteData>;
      })
      .then((data) => {
        setQuote(data);
        if (data.contact_name) setApproverName(data.contact_name);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : 'No se pudo cargar la cotización.')
      )
      .finally(() => setLoading(false));
  }, [token]);

  const handleApprove = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !approverName.trim()) return;
    setApproving(true);
    setError('');
    try {
      const resp = await fetch(`/api/v1/quotes/public/${encodeURIComponent(token)}/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          approved_by_name: approverName.trim(),
          generate_advance_link: true,
          advance_percentage: 50,
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: 'No fue posible aprobar la cotización.' }));
        throw new Error(err.detail || 'No fue posible aprobar la cotización.');
      }
      const res = (await resp.json()) as {
        status: string;
        approved_by_name: string;
        approved_at: string;
        payment_reference?: string;
        payment_url?: string;
      };
      if (res.payment_reference) {
        navigate(`/pagar/${res.payment_reference}`);
        return;
      }
      setQuote((prev) =>
        prev
          ? {
              ...prev,
              status: res.status,
              approved_by_name: res.approved_by_name,
              approved_at: res.approved_at,
            }
          : prev
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Error al aprobar cotización.');
    } finally {
      setApproving(false);
    }
  };

  const formatCOP = (val: number) => `$ ${Math.round(val || 0).toLocaleString('es-CO')}`;

  return (
    <div className="min-h-screen bg-[var(--bg-surface)] flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-2xl space-y-5">
        <div className="flex items-center justify-between gap-2">
          <BrandLogo variant="full" size="md" />
          <span className="badge badge-info">Propuesta Comercial</span>
        </div>

        <div className="card">
          <div className="card-body space-y-5">
            {loading ? (
              <div className="py-12 flex flex-col items-center gap-3 text-[var(--text-secondary)]">
                <div className="animate-spin w-7 h-7 border-2 spinner-brand rounded-full" />
                <p className="text-sm">Cargando cotización...</p>
              </div>
            ) : error && !quote ? (
              <div className="py-10 text-center space-y-2">
                <div className="icon-box icon-box-danger mx-auto">
                  <IconAlertCircle size={18} />
                </div>
                <p className="text-sm font-semibold text-[var(--text-primary)]">{error}</p>
              </div>
            ) : quote ? (
              <>
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono font-bold text-sm text-[var(--text-primary)]">
                        {quote.quote_number}
                      </span>
                      <span className="badge badge-neutral font-mono">v{quote.version}</span>
                      <span
                        className={`badge ${
                          quote.status === 'approved' || quote.status === 'invoiced'
                            ? 'badge-success'
                            : 'badge-warning'
                        }`}
                      >
                        {quote.status === 'approved'
                          ? 'Aprobada'
                          : quote.status === 'invoiced'
                          ? 'Facturada'
                          : 'Pendiente de Aprobación'}
                      </span>
                    </div>
                    <h1 className="text-xl font-bold text-[var(--text-primary)]">{quote.title}</h1>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Emitida por <strong>{quote.tenant_name}</strong>
                      {quote.company_nit ? ` · NIT ${quote.company_nit}` : ''}
                      {quote.contact_name ? ` · Para ${quote.contact_name}` : ''}
                    </p>
                  </div>
                  <a
                    href={quote.pdf_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-secondary btn-sm shrink-0"
                  >
                    <IconDownload size={15} />
                    <span>Descargar PDF</span>
                  </a>
                </div>

                <div className="table-container border border-[var(--border-subtle)] rounded-xl overflow-hidden">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Descripción</th>
                        <th className="text-right">Cant.</th>
                        <th className="text-right">V. Unit.</th>
                        <th className="text-right">Subtotal</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(quote.items || []).map((it, idx) => (
                        <tr key={idx}>
                          <td className="text-sm text-[var(--text-primary)]">{it.description}</td>
                          <td className="text-right font-mono tabular-nums text-xs">{it.quantity}</td>
                          <td className="text-right font-mono tabular-nums text-xs">
                            {formatCOP(it.unit_price)}
                          </td>
                          <td className="text-right font-mono tabular-nums font-semibold text-sm">
                            {formatCOP(it.subtotal ?? it.quantity * it.unit_price)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="flex flex-col sm:flex-row justify-between gap-4 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-4">
                  <div className="space-y-1.5 text-xs text-[var(--text-secondary)] max-w-sm">
                    {quote.terms && (
                      <p>
                        <strong className="text-[var(--text-primary)]">Condiciones:</strong> {quote.terms}
                      </p>
                    )}
                    {quote.notes && (
                      <p>
                        <strong className="text-[var(--text-primary)]">Notas:</strong> {quote.notes}
                      </p>
                    )}
                    <p className="font-mono text-[11px] text-[var(--text-muted)]">
                      Válida hasta:{' '}
                      {new Date(quote.valid_until).toLocaleDateString('es-CO', {
                        day: '2-digit',
                        month: '2-digit',
                        year: 'numeric',
                      })}
                    </p>
                  </div>
                  <div className="space-y-1 text-right min-w-[180px]">
                    <div className="text-xs text-[var(--text-secondary)] flex justify-between gap-4">
                      <span>Subtotal</span>
                      <span className="font-mono tabular-nums">{formatCOP(quote.subtotal)}</span>
                    </div>
                    {quote.discount > 0 && (
                      <div className="text-xs text-[var(--text-secondary)] flex justify-between gap-4">
                        <span>Descuento</span>
                        <span className="font-mono tabular-nums">-{formatCOP(quote.discount)}</span>
                      </div>
                    )}
                    <div className="text-xs text-[var(--text-secondary)] flex justify-between gap-4">
                      <span>IVA ({Math.round((quote.tax_rate || 0) * 100)}%)</span>
                      <span className="font-mono tabular-nums">{formatCOP(quote.tax)}</span>
                    </div>
                    <div className="text-lg font-bold font-mono tabular-nums text-[var(--text-primary)] pt-1.5 border-t border-[var(--border-subtle)] flex justify-between gap-4">
                      <span>Total</span>
                      <span>{formatCOP(quote.total)}</span>
                    </div>
                  </div>
                </div>

                {error && (
                  <div className="alert-banner alert-banner-danger text-xs">
                    <span>{error}</span>
                  </div>
                )}

                {quote.status === 'approved' || quote.status === 'invoiced' ? (
                  <div className="p-4 rounded-xl bg-[var(--status-success-bg)] border border-[var(--status-success-border)] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <IconCheck size={18} className="text-[var(--status-success-text)] shrink-0" />
                      <div className="text-xs">
                        <p className="font-semibold text-[var(--status-success-text)]">
                          Cotización aprobada{quote.approved_by_name ? ` por ${quote.approved_by_name}` : ''}
                        </p>
                        <p className="text-[var(--text-secondary)]">
                          Puedes descargar el PDF o continuar al pago del anticipo.
                        </p>
                      </div>
                    </div>
                    {quote.advance_payment_reference && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm shrink-0"
                        onClick={() => navigate(`/pagar/${quote.advance_payment_reference}`)}
                      >
                        <span>Pagar Anticipo 50%</span>
                        <IconArrowRight size={14} />
                      </button>
                    )}
                  </div>
                ) : (
                  <form onSubmit={handleApprove} className="space-y-3 pt-1">
                    <div className="input-group !mb-0">
                      <label className="input-label">Nombre de quien aprueba la propuesta</label>
                      <input
                        type="text"
                        required
                        className="input"
                        value={approverName}
                        onChange={(e) => setApproverName(e.target.value)}
                        placeholder="Ej. María Rodríguez — Compras"
                      />
                    </div>
                    <button
                      type="submit"
                      className="btn btn-primary w-full btn-lg"
                      disabled={approving}
                    >
                      <IconFileText size={18} />
                      <span>
                        {approving
                          ? 'Aprobando y generando orden de anticipo...'
                          : `Aprobar y pagar anticipo 50% (${formatCOP(quote.total * 0.5)})`}
                      </span>
                    </button>
                  </form>
                )}

                <div className="flex items-center justify-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                  <IconLock size={13} />
                  <span>Enlace seguro de aprobación · Vertical B2B</span>
                </div>
              </>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
