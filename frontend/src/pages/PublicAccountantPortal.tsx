import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import { IconDownload, IconAlertCircle, IconFileSpreadsheet, IconLock } from '@tabler/icons-react';
import { BrandLogo } from '../components/brand/BrandLogo';
import type { AccountantPackResponse } from '../types';

export default function PublicAccountantPortal() {
  const { token } = useParams<{ token: string }>();
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [pack, setPack] = useState<AccountantPackResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchPack = useCallback(() => {
    if (!token) return;
    setLoading(true);
    setError('');
    fetch(
      `/api/v1/accounting/public/accountant-portal/${encodeURIComponent(token)}?month=${encodeURIComponent(month)}`
    )
      .then(async (resp) => {
        if (!resp.ok) throw new Error('Enlace del portal contador inválido o revocado.');
        return resp.json() as Promise<AccountantPackResponse>;
      })
      .then((data) => setPack(data))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : 'No fue posible cargar la información contable.')
      )
      .finally(() => setLoading(false));
  }, [token, month]);

  useEffect(() => {
    fetchPack();
  }, [fetchPack]);

  const formatCOP = (val: number) => `$ ${Math.round(val || 0).toLocaleString('es-CO')}`;

  return (
    <div className="min-h-screen bg-[var(--bg-surface)] p-4 sm:p-8">
      <div className="max-w-6xl mx-auto space-y-5">
        <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <BrandLogo variant="full" size="md" />
            <span className="badge badge-info">Portal Contador (Solo Lectura)</span>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="month"
              className="input font-mono text-xs h-9"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
            />
            {pack?.csv_url && (
              <a href={pack.csv_url} className="btn btn-primary btn-sm shrink-0">
                <IconDownload size={15} />
                <span>Descargar CSV PUC</span>
              </a>
            )}
          </div>
        </header>

        {loading ? (
          <div className="card">
            <div className="card-body py-12 flex flex-col items-center gap-3 text-[var(--text-secondary)]">
              <div className="animate-spin w-7 h-7 border-2 spinner-brand rounded-full" />
              <p className="text-sm">Preparando paquete contable...</p>
            </div>
          </div>
        ) : error ? (
          <div className="card">
            <div className="card-body py-10 text-center space-y-2">
              <div className="icon-box icon-box-danger mx-auto">
                <IconAlertCircle size={18} />
              </div>
              <p className="text-sm font-semibold text-[var(--text-primary)]">{error}</p>
            </div>
          </div>
        ) : pack ? (
          <>
            <div className="card">
              <div className="card-body flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h1 className="text-lg font-bold text-[var(--text-primary)]">{pack.tenant_name}</h1>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Periodo <span className="font-mono">{pack.month}</span> · Listo para importar en Siigo / World Office / Excel
                  </p>
                </div>
                <span className="badge badge-success font-mono">{pack.summary.rows_count} líneas PUC</span>
              </div>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
              <div className="stat-card">
                <div className="stat-label">Ventas Base</div>
                <div className="stat-value text-lg font-mono">{formatCOP(pack.summary.sales_subtotal)}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">IVA Generado</div>
                <div className="stat-value text-lg font-mono">{formatCOP(pack.summary.iva_generated)}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">ReteFuente</div>
                <div className="stat-value text-lg font-mono">{formatCOP(pack.summary.retefuente)}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">ReteICA</div>
                <div className="stat-value text-lg font-mono">{formatCOP(pack.summary.reteica)}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Gastos</div>
                <div className="stat-value text-lg font-mono">{formatCOP(pack.summary.expenses)}</div>
              </div>
            </div>

            <div className="card">
              <div className="card-header flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <IconFileSpreadsheet size={16} className="text-[var(--text-secondary)]" />
                  <h2 className="text-sm font-semibold text-[var(--text-primary)]">Asientos PUC del Periodo</h2>
                </div>
              </div>
              <div className="card-body p-0">
                <div className="table-container">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Fecha</th>
                        <th>Doc.</th>
                        <th>PUC</th>
                        <th>Tercero / NIT</th>
                        <th>Descripción</th>
                        <th className="text-right">Débito</th>
                        <th className="text-right">Crédito</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pack.rows.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="text-center py-8 text-sm text-[var(--text-secondary)]">
                            Sin movimientos contables registrados en {pack.month}.
                          </td>
                        </tr>
                      ) : (
                        pack.rows.map((r, i) => (
                          <tr key={i}>
                            <td className="font-mono text-xs whitespace-nowrap">{r.fecha}</td>
                            <td className="font-mono text-xs whitespace-nowrap">
                              {r.tipo_comprobante} · {r.numero_documento}
                            </td>
                            <td className="font-mono font-semibold text-xs">{r.cuenta_puc}</td>
                            <td className="text-xs">
                              <div>{r.tercero_nombre}</div>
                              {r.tercero_nit && (
                                <div className="font-mono text-[10px] text-[var(--text-muted)]">{r.tercero_nit}</div>
                              )}
                            </td>
                            <td className="text-xs text-[var(--text-secondary)]">{r.descripcion}</td>
                            <td className="text-right font-mono tabular-nums text-xs">
                              {r.debito > 0 ? formatCOP(r.debito) : '-'}
                            </td>
                            <td className="text-right font-mono tabular-nums text-xs">
                              {r.credito > 0 ? formatCOP(r.credito) : '-'}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            <div className="flex items-center justify-center gap-1.5 text-[11px] text-[var(--text-muted)]">
              <IconLock size={13} />
              <span>Acceso seguro de solo lectura · Paquete Contador Universal Vertical</span>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
