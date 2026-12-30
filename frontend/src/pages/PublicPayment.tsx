import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { IconCheck, IconAlertCircle, IconCreditCard, IconLock, IconQrcode, IconBuildingBank } from '@tabler/icons-react';
import { BrandLogo } from '../components/brand/BrandLogo';
import { paymentService } from '../services/paymentService';
import type { PublicPaymentLink } from '../types';

export default function PublicPayment() {
  const { reference } = useParams<{ reference: string }>();
  const [link, setLink] = useState<PublicPaymentLink | null>(null);
  const [loading, setLoading] = useState(true);
  const [generatingQr, setGeneratingQr] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!reference) return;
    setLoading(true);
    paymentService
      .getPublicPaymentLink(reference)
      .then((data) => setLink(data))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : 'Enlace de pago no encontrado.')
      )
      .finally(() => setLoading(false));
  }, [reference]);

  const handleGenerateQr = async () => {
    if (!link) return;
    setGeneratingQr(true);
    setError('');
    try {
      const updated = await paymentService.generateLazyQr(link.reference);
      setLink(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'No fue posible generar el QR.');
    } finally {
      setGeneratingQr(false);
    }
  };

  const handlePaySandbox = async () => {
    if (!link) return;
    setProcessing(true);
    setError('');
    try {
      await paymentService.confirmPublicWebhookDemo(link.reference, link.amount);
      const updated = await paymentService.getPublicPaymentLink(link.reference);
      setLink(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'No fue posible procesar el pago.');
    } finally {
      setProcessing(false);
    }
  };

  const formatCOP = (val: number) => `$ ${Math.round(val || 0).toLocaleString('es-CO')}`;
  const supportsQr = link?.supports_qr !== false;

  return (
    <div className="min-h-screen bg-[var(--bg-surface)] flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center justify-between">
          <BrandLogo variant="full" size="md" />
          <span className="badge badge-dian">Factus Pay · Bre-B</span>
        </div>

        <div className="card">
          <div className="card-body space-y-5">
            {loading ? (
              <div className="py-12 flex flex-col items-center gap-3 text-[var(--text-secondary)]">
                <div className="animate-spin w-7 h-7 border-2 spinner-brand rounded-full" />
                <p className="text-sm">Consultando orden de pago...</p>
              </div>
            ) : error && !link ? (
              <div className="py-8 text-center space-y-2">
                <div className="icon-box icon-box-danger mx-auto">
                  <IconAlertCircle size={18} />
                </div>
                <p className="text-sm font-semibold text-[var(--text-primary)]">{error}</p>
              </div>
            ) : link ? (
              <>
                <div className="space-y-1">
                  <p className="text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                    Orden de Pago para
                  </p>
                  <h1 className="text-lg font-bold text-[var(--text-primary)]">{link.tenant_name}</h1>
                  <p className="text-sm text-[var(--text-secondary)]">{link.description}</p>
                </div>

                <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] space-y-2">
                  <div className="flex items-center justify-between text-xs text-[var(--text-muted)]">
                    <span className="font-mono">{link.reference}</span>
                    <span className={`badge ${link.status === 'paid' ? 'badge-success' : 'badge-warning'}`}>
                      {link.status === 'paid' ? 'Pagado' : 'Pendiente de Pago'}
                    </span>
                  </div>
                  <div className="text-3xl font-mono tabular-nums font-bold text-[var(--text-primary)]">
                    {formatCOP(link.amount)} <span className="text-sm font-normal text-[var(--text-muted)]">COP</span>
                  </div>
                  <div className="text-xs text-[var(--text-muted)] font-mono tabular-nums">
                    Vigencia:{' '}
                    {new Date(link.expires_at).toLocaleDateString('es-CO', {
                      day: '2-digit',
                      month: '2-digit',
                      year: 'numeric',
                    })}
                  </div>
                </div>

                {error && (
                  <div className="alert-banner alert-banner-danger text-xs">
                    <span>{error}</span>
                  </div>
                )}

                {link.status === 'paid' ? (
                  <div className="p-4 rounded-xl bg-[var(--status-success-bg)] border border-[var(--status-success-border)] text-center space-y-1">
                    <div className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-[var(--brand-solid)] text-[var(--brand-on-primary)] mx-auto mb-1">
                      <IconCheck size={18} />
                    </div>
                    <p className="text-sm font-semibold text-[var(--status-success-text)]">
                      Pago confirmado y registrado
                    </p>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Gracias por tu pago. Tu comprobante fue conciliado automáticamente.
                    </p>
                  </div>
                ) : !supportsQr ? (
                  <div className="p-4 rounded-xl bg-[var(--bg-subtle)] border border-[var(--border-strong)] space-y-2.5 text-xs">
                    <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
                      <IconBuildingBank size={16} />
                      <span>Transferencia Empresarial o Pago Fraccionado</span>
                    </div>
                    <p className="text-[var(--text-secondary)]">
                      {link.rail_message ||
                        `Este monto supera el tope Bre-B de ${formatCOP(link.max_qr_amount || 12100000)} COP.`}
                    </p>
                    {link.bank_account_info && (
                      <div className="p-2.5 rounded-lg bg-[var(--bg-canvas)] border border-[var(--border-subtle)] font-mono text-[11px] text-[var(--text-primary)]">
                        {link.bank_account_info}
                      </div>
                    )}
                    <button
                      type="button"
                      className="btn btn-secondary w-full btn-sm"
                      disabled={processing}
                      onClick={handlePaySandbox}
                    >
                      {processing ? 'Registrando...' : 'Reportar transferencia recibida (Demo)'}
                    </button>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {link.qr_payload ? (
                      <div className="p-4 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-strong)] text-center space-y-2">
                        <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-[var(--bg-subtle)] text-[var(--text-primary)] mx-auto">
                          <IconQrcode size={28} />
                        </div>
                        <p className="text-xs font-semibold text-[var(--text-primary)]">
                          QR Factus Pay (Bre-B) generado y activo
                        </p>
                        <p className="font-mono text-[10px] text-[var(--text-muted)] break-all">
                          {link.qr_payload}
                        </p>
                      </div>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-secondary w-full"
                        disabled={generatingQr}
                        onClick={handleGenerateQr}
                      >
                        <IconQrcode size={17} />
                        <span>
                          {generatingQr ? 'Generando QR Bre-B...' : 'Generar QR para pagar (Bre-B)'}
                        </span>
                      </button>
                    )}

                    <button
                      type="button"
                      className="btn btn-primary w-full btn-lg"
                      disabled={processing}
                      onClick={handlePaySandbox}
                    >
                      <IconCreditCard size={18} />
                      <span>
                        {processing
                          ? 'Procesando en Factus Pay...'
                          : link.environment === 'sandbox'
                          ? 'Confirmar pago Factus Pay (Sandbox)'
                          : 'Continuar a Factus Pay'}
                      </span>
                    </button>
                  </div>
                )}

                <div className="flex items-center justify-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                  <IconLock size={13} />
                  <span>Pago seguro cifrado por TLS · Factus Pay (Tarifa plana Bre-B)</span>
                </div>
              </>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
