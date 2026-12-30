import { api } from './api';
import type {
  PaymentCreatePayload,
  PaymentItem,
  PaymentLinkCreatePayload,
  PaymentLinkItem,
  PublicPaymentLink,
  ReceivablesSummary,
} from '../types';

export const paymentService = {
  getReceivablesSummary: () =>
    api.get<ReceivablesSummary>('/payments/receivables/summary'),

  getPayments: (params?: { payment_type?: string; invoice_id?: number; quote_id?: number }) => {
    const query = new URLSearchParams();
    if (params?.payment_type) query.set('payment_type', params.payment_type);
    if (params?.invoice_id !== undefined) query.set('invoice_id', String(params.invoice_id));
    if (params?.quote_id !== undefined) query.set('quote_id', String(params.quote_id));
    const qs = query.toString();
    return api.get<PaymentItem[]>(`/payments${qs ? `?${qs}` : ''}`);
  },

  createPayment: (payload: PaymentCreatePayload) =>
    api.post<PaymentItem>('/payments', payload),

  getPaymentLinks: (status?: string) =>
    api.get<PaymentLinkItem[]>(`/payments/links${status ? `?status=${encodeURIComponent(status)}` : ''}`),

  createPaymentLink: (payload: PaymentLinkCreatePayload) =>
    api.post<PaymentLinkItem>('/payments/links', payload),

  confirmPaymentLink: (linkId: number, payload?: { payment_method?: string; transaction_reference?: string; notes?: string }) =>
    api.post<PaymentLinkItem>(`/payments/links/${linkId}/confirm`, payload || {}),

  getPublicPaymentLink: async (reference: string): Promise<PublicPaymentLink> => {
    const resp = await fetch(`/api/v1/payments/public/links/${encodeURIComponent(reference)}`);
    if (!resp.ok) {
      throw new Error('Enlace de pago no encontrado o expirado.');
    }
    return resp.json();
  },

  generateLazyQr: async (reference: string): Promise<PublicPaymentLink> => {
    const resp = await fetch(`/api/v1/payments/public/links/${encodeURIComponent(reference)}/generate-qr`, {
      method: 'POST',
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: 'No se pudo generar el QR Bre-B.' }));
      throw new Error(err.detail || 'No se pudo generar el QR Bre-B.');
    }
    return resp.json();
  },

  confirmPublicWebhookDemo: async (reference: string, amount: number): Promise<{ status: string }> => {
    const resp = await fetch('/api/v1/payments/factus-pay/webhook', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        reference,
        status: 'approved',
        transaction_id: `FP-TX-${Date.now()}`,
        paid_amount: amount,
      }),
    });
    if (!resp.ok) {
      throw new Error('No fue posible confirmar el pago en Factus Pay.');
    }
    return resp.json();
  },
};
