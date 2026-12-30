import { useState, useEffect, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  IconBrandWhatsapp,
  IconSearch,
  IconSend,
  IconSparkles,
  IconReceipt2,
  IconPlayerPause,
  IconPlayerPlay,
  IconMicrophone,
  IconExternalLink,
  IconX,
  IconCheck,
  IconAlertCircle,
  IconFileText,
  IconFlask,
  IconPhoto,
} from '@tabler/icons-react';
import { api } from '../services/api';

interface ConversationThread {
  contact_id: number;
  name: string;
  phone: string | null;
  funnel_stage: string;
  last_message: string | null;
  last_direction: string | null;
  last_sender_type: string | null;
  last_intent: string | null;
  last_message_at: string | null;
  message_count: number;
  ai_paused: boolean;
  ai_paused_until: string | null;
  open_quotes_count: number;
  pending_balance_cop: number;
}

interface ConversationsResponse {
  mode: 'meta_cloud' | 'sandbox';
  coexistence_enabled: boolean;
  conversations: ConversationThread[];
}

interface ChatMessage {
  id: number;
  contact_id: number;
  phone_number: string;
  direction: 'inbound' | 'outbound';
  sender_type: 'customer' | 'agent' | 'human_phone' | 'ai_bot';
  message_type: string;
  body: string;
  intent: string | null;
  confidence: number | null;
  delivery_mode: string;
  status: string;
  created_at: string | null;
}

interface MessagesResponse {
  contact: {
    id: number;
    name: string;
    phone: string | null;
    funnel_stage: string;
    ai_paused: boolean;
    ai_paused_until: string | null;
  };
  messages: ChatMessage[];
}

interface ParsedQuoteItem {
  product_id: number | null;
  sku: string | null;
  description: string;
  quantity: number;
  unit_measure: string;
  unit_price: number;
  total: number;
  matched_from_catalog: boolean;
  needs_price_review: boolean;
}

interface DraftQuoteAiResponse {
  transcript: string;
  transcript_provider: string;
  engine_mode?: string;
  quota?: { used: number; limit: number; remaining: number };
  parsed: {
    items: ParsedQuoteItem[];
    subtotal: number;
    tax_rate: number;
    tax: number;
    total: number;
    matched_count: number;
    unmatched_count: number;
  };
  quote_id: number | null;
  quote_number: string | null;
  approval_token: string | null;
}

interface ParseReceiptAiResponse {
  mode: string;
  provider?: string;
  used_external_api?: boolean;
  raw_text?: string;
  quota?: { used: number; limit: number; remaining: number };
  extracted: {
    amount: number;
    nit: string | null;
    reference: string | null;
    supplier_name: string | null;
    payment_method: string;
    currency: string;
    confidence: number;
  };
  expense_id: number | null;
}

interface AiUsageSummary {
  provider: string;
  gemini_configured: boolean;
  used_this_month: number;
  monthly_limit: number;
  remaining: number;
  estimated_cost_usd: number;
}

interface BrowserSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function getSpeechRecognitionCtor(): (new () => BrowserSpeechRecognition) | null {
  const w = window as unknown as {
    SpeechRecognition?: new () => BrowserSpeechRecognition;
    webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

function engineLabel(provider?: string): string {
  if (!provider || provider === 'local_deterministic' || provider === 'text') return 'Motor local $0';
  if (provider === 'local_text') return 'Texto local $0';
  if (provider === 'tesseract_local') return 'OCR local $0';
  if (provider === 'cache') return 'Caché $0';
  return `Gemini (${provider})`;
}

const formatCOP = (amount: number) =>
  new Intl.NumberFormat('es-CO', {
    style: 'currency',
    currency: 'COP',
    maximumFractionDigits: 0,
  }).format(amount);

const INTENT_LABELS: Record<string, string> = {
  sales_inquiry: 'Venta',
  invoice_request: 'Factura',
  support: 'Soporte',
  greeting: 'Saludo',
  general: 'General',
};

export default function Inbox() {
  const [mode, setMode] = useState<'meta_cloud' | 'sandbox'>('sandbox');
  const [coexistenceEnabled, setCoexistenceEnabled] = useState(true);
  const [conversations, setConversations] = useState<ConversationThread[]>([]);
  const [selectedContactId, setSelectedContactId] = useState<number | null>(null);
  const [threadDetail, setThreadDetail] = useState<MessagesResponse | null>(null);
  const [search, setSearch] = useState('');
  const [composerText, setComposerText] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [lastWaMeUrl, setLastWaMeUrl] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Modales IA Operativa
  const [showQuoteModal, setShowQuoteModal] = useState(false);
  const [quoteText, setQuoteText] = useState('');
  const [audioFileName, setAudioFileName] = useState('');
  const [audioBase64, setAudioBase64] = useState<string | null>(null);
  const [audioMimeType, setAudioMimeType] = useState('audio/ogg');
  const [aiQuoteLoading, setAiQuoteLoading] = useState(false);
  const [aiQuoteResult, setAiQuoteResult] = useState<DraftQuoteAiResponse | null>(null);

  const [showReceiptModal, setShowReceiptModal] = useState(false);
  const [receiptText, setReceiptText] = useState('');
  const [receiptImageBase64, setReceiptImageBase64] = useState<string | null>(null);
  const [receiptImageMimeType, setReceiptImageMimeType] = useState('image/jpeg');
  const [receiptImageName, setReceiptImageName] = useState('');
  const [receiptMode, setReceiptMode] = useState<'payment_proof' | 'expense'>('payment_proof');
  const [receiptLoading, setReceiptLoading] = useState(false);
  const [receiptResult, setReceiptResult] = useState<ParseReceiptAiResponse | null>(null);

  const [aiUsage, setAiUsage] = useState<AiUsageSummary | null>(null);
  const [isDictating, setIsDictating] = useState(false);
  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const speechSupported = useMemo(() => Boolean(getSpeechRecognitionCtor()), []);

  const [showSimModal, setShowSimModal] = useState(false);
  const [simText, setSimText] = useState('');
  const [simSender, setSimSender] = useState<'customer' | 'human_phone'>('customer');
  const [simLoading, setSimLoading] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const fetchConversations = async (preserveSelection = true) => {
    try {
      setLoadingList(true);
      const res = await api.get<ConversationsResponse>('/crm/conversations');
      setMode(res.mode);
      setCoexistenceEnabled(res.coexistence_enabled);
      setConversations(res.conversations || []);
      if ((!preserveSelection || !selectedContactId) && res.conversations.length > 0) {
        setSelectedContactId(res.conversations[0].contact_id);
      }
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo cargar la bandeja de WhatsApp.',
      });
    } finally {
      setLoadingList(false);
    }
  };

  const fetchMessages = async (contactId: number) => {
    try {
      setLoadingThread(true);
      const res = await api.get<MessagesResponse>(`/crm/conversations/${contactId}/messages`);
      setThreadDetail(res);
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo cargar la conversación.',
      });
    } finally {
      setLoadingThread(false);
    }
  };

  const fetchAiUsage = async () => {
    try {
      const res = await api.get<AiUsageSummary>('/crm/ai/usage');
      setAiUsage(res);
    } catch {
      // Silencioso si no aplica
    }
  };

  useEffect(() => {
    fetchConversations(false);
    fetchAiUsage();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (selectedContactId) {
      fetchMessages(selectedContactId);
      setLastWaMeUrl(null);
    }
  }, [selectedContactId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [threadDetail?.messages.length]);

  const filteredConversations = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        (c.phone || '').toLowerCase().includes(q) ||
        (c.last_message || '').toLowerCase().includes(q)
    );
  }, [conversations, search]);

  const selectedThread = conversations.find((c) => c.contact_id === selectedContactId) || null;

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedContactId || !composerText.trim()) return;
    setSending(true);
    setFeedback(null);
    try {
      const res = await api.post<{
        delivery_mode: string;
        wa_me_url?: string;
      }>('/crm/whatsapp/send', {
        contact_id: selectedContactId,
        text: composerText.trim(),
        pause_ai: true,
      });
      setComposerText('');
      if (res.delivery_mode === 'sandbox' && res.wa_me_url) {
        setLastWaMeUrl(res.wa_me_url);
      }
      setFeedback({
        type: 'success',
        message:
          res.delivery_mode === 'meta_cloud'
            ? 'Mensaje enviado por Meta WhatsApp Cloud API.'
            : 'Guardado en modo sandbox. Puedes abrir wa.me para enviarlo desde tu teléfono.',
      });
      await Promise.all([fetchMessages(selectedContactId), fetchConversations(true)]);
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error al enviar el mensaje.',
      });
    } finally {
      setSending(false);
    }
  };

  const handleTogglePauseAi = async () => {
    if (!selectedContactId || !threadDetail) return;
    const nextPaused = !threadDetail.contact.ai_paused;
    try {
      await api.post(`/crm/conversations/${selectedContactId}/pause-ai`, {
        paused: nextPaused,
        minutes: 30,
      });
      await Promise.all([fetchMessages(selectedContactId), fetchConversations(true)]);
      setFeedback({
        type: 'success',
        message: nextPaused
          ? 'IA pausada por 30 min (Modo Coexistencia).'
          : 'IA reanudada para este contacto.',
      });
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo cambiar el estado de la IA.',
      });
    }
  };

  const openQuoteModal = () => {
    const lastInbound = [...(threadDetail?.messages || [])]
      .reverse()
      .find((m) => m.direction === 'inbound');
    setQuoteText(lastInbound?.body || '');
    setAudioBase64(null);
    setAudioFileName('');
    setAiQuoteResult(null);
    setShowQuoteModal(true);
  };

  const handleAudioChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAudioFileName(file.name);
    setAudioMimeType(file.type || 'audio/ogg');
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setAudioBase64(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const toggleDictation = () => {
    if (isDictating) {
      recognitionRef.current?.stop();
      setIsDictating(false);
      return;
    }
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) return;
    const rec = new Ctor();
    rec.lang = 'es-CO';
    rec.continuous = false;
    rec.interimResults = false;
    rec.onresult = (ev) => {
      const chunk = ev.results?.[0]?.[0]?.transcript || '';
      if (chunk) {
        setQuoteText((prev) => (prev.trim() ? `${prev.trim()} ${chunk}` : chunk));
      }
    };
    rec.onerror = () => setIsDictating(false);
    rec.onend = () => setIsDictating(false);
    recognitionRef.current = rec;
    setIsDictating(true);
    rec.start();
  };

  const handleReceiptImageChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setReceiptImageName(file.name);
    setReceiptImageMimeType(file.type || 'image/jpeg');
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setReceiptImageBase64(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const runAiQuote = async (createQuote: boolean) => {
    if (!quoteText.trim() && !audioBase64) return;
    setAiQuoteLoading(true);
    setFeedback(null);
    try {
      const res = await api.post<DraftQuoteAiResponse>('/crm/ai/draft-quote', {
        contact_id: selectedContactId,
        text: quoteText.trim() || undefined,
        audio_base64: !quoteText.trim() ? audioBase64 : undefined,
        audio_mime_type: audioMimeType,
        create_quote: createQuote,
      });
      setAiQuoteResult(res);
      if (res.quota) {
        fetchAiUsage();
      }
      if (createQuote && res.quote_number) {
        setFeedback({
          type: 'success',
          message: `Borrador ${res.quote_number} creado desde IA.`,
        });
        fetchConversations(true);
      }
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo procesar el mensaje con IA.',
      });
    } finally {
      setAiQuoteLoading(false);
    }
  };

  const runAiReceipt = async (autoCreateExpense: boolean) => {
    if (!receiptText.trim() && !receiptImageBase64) return;
    setReceiptLoading(true);
    setFeedback(null);
    try {
      const res = await api.post<ParseReceiptAiResponse>('/crm/ai/parse-receipt', {
        text: receiptText.trim() || undefined,
        image_base64: !receiptText.trim() ? receiptImageBase64 : undefined,
        image_mime_type: receiptImageMimeType,
        mode: receiptMode,
        auto_create_expense: autoCreateExpense,
      });
      setReceiptResult(res);
      if (res.quota) {
        fetchAiUsage();
      }
      if (autoCreateExpense && res.expense_id) {
        setFeedback({
          type: 'success',
          message: `Gasto #${res.expense_id} registrado en Contabilidad.`,
        });
      }
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'No se pudo analizar el comprobante.',
      });
    } finally {
      setReceiptLoading(false);
    }
  };

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedContactId || !simText.trim()) return;
    setSimLoading(true);
    try {
      await api.post(`/crm/conversations/${selectedContactId}/simulate-inbound`, {
        text: simText.trim(),
        sender_type: simSender,
      });
      setSimText('');
      setShowSimModal(false);
      await Promise.all([fetchMessages(selectedContactId), fetchConversations(true)]);
      setFeedback({
        type: 'success',
        message:
          simSender === 'human_phone'
            ? 'Eco de teléfono humano simulado: IA pausada automáticamente.'
            : 'Mensaje entrante simulado y clasificado con NLP.',
      });
    } catch (err) {
      setFeedback({
        type: 'error',
        message: err instanceof Error ? err.message : 'Error simulando evento.',
      });
    } finally {
      setSimLoading(false);
    }
  };

  return (
    <div className="space-y-4 max-w-[1440px]">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-end gap-3">
        <div>
          <h1 className="text-[22px] font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
            Bandeja WhatsApp &amp; IA Operativa
          </h1>
          <p className="text-[13px] text-[var(--text-secondary)] mt-1">
            Conversaciones en Modo Coexistencia, cotizaciones desde mensajes/audio y lectura de comprobantes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className={`badge ${mode === 'meta_cloud' ? 'badge-dian' : 'badge-warning'}`}>
            <IconBrandWhatsapp size={13} />
            <span>{mode === 'meta_cloud' ? 'Meta Cloud API' : 'Modo Sandbox'}</span>
          </span>
          {coexistenceEnabled && (
            <span className="badge badge-neutral">Coexistencia activa</span>
          )}
          {aiUsage && (
            <span
              className="badge badge-neutral mono-num"
              title={`Respaldo único: ${aiUsage.provider} (${aiUsage.gemini_configured ? 'configurado' : 'modo 100% local'})`}
            >
              IA ext: {aiUsage.used_this_month}/{aiUsage.monthly_limit} mes
            </span>
          )}
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setReceiptText('');
              setReceiptImageBase64(null);
              setReceiptImageName('');
              setReceiptResult(null);
              setShowReceiptModal(true);
            }}
          >
            <IconReceipt2 size={15} />
            <span>IA: Comprobante</span>
          </button>
        </div>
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
            aria-label="Cerrar alerta"
          >
            <IconX size={14} />
          </button>
        </div>
      )}

      {/* Split Inbox */}
      <div className="card overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[600px]">
        {/* Lista de conversaciones */}
        <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-[var(--border-subtle)] flex flex-col">
          <div className="p-3 border-b border-[var(--border-subtle)]">
            <div className="relative">
              <IconSearch
                size={15}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar contacto o mensaje..."
                className="input pl-9 text-xs"
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-[var(--border-subtle)] max-h-[540px]">
            {loadingList ? (
              <div className="p-6 text-center text-xs text-[var(--text-muted)]">
                Cargando conversaciones...
              </div>
            ) : filteredConversations.length === 0 ? (
              <div className="p-6 text-center text-xs text-[var(--text-muted)]">
                No hay contactos con teléfono registrados. Crea uno en Contactos CRM.
              </div>
            ) : (
              filteredConversations.map((conv) => {
                const isSelected = conv.contact_id === selectedContactId;
                return (
                  <button
                    key={conv.contact_id}
                    type="button"
                    onClick={() => setSelectedContactId(conv.contact_id)}
                    className={`w-full text-left px-4 py-3 transition-colors ${
                      isSelected
                        ? 'bg-[var(--bg-subtle)]'
                        : 'hover:bg-[var(--bg-subtle)]/60'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[13px] font-semibold text-[var(--text-primary)] truncate">
                        {conv.name}
                      </span>
                      {conv.last_message_at && (
                        <span className="mono-num text-[10.5px] text-[var(--text-muted)] shrink-0">
                          {new Date(conv.last_message_at).toLocaleTimeString('es-CO', {
                            hour: '2-digit',
                            minute: '2-digit',
                          })}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] truncate mt-0.5">
                      {conv.last_message || conv.phone || 'Sin mensajes aún'}
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5 mt-2">
                      {conv.ai_paused ? (
                        <span className="badge badge-warning text-[10px]">IA pausada</span>
                      ) : (
                        <span className="badge badge-ml text-[10px]">IA activa</span>
                      )}
                      {conv.last_intent && (
                        <span className="badge badge-neutral text-[10px]">
                          {INTENT_LABELS[conv.last_intent] || conv.last_intent}
                        </span>
                      )}
                      {conv.pending_balance_cop > 0 && (
                        <span className="badge badge-danger text-[10px] mono-num">
                          {formatCOP(conv.pending_balance_cop)}
                        </span>
                      )}
                      {conv.open_quotes_count > 0 && (
                        <span className="badge badge-neutral text-[10px] mono-num">
                          {conv.open_quotes_count} cot.
                        </span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Hilo activo */}
        <div className="lg:col-span-8 flex flex-col bg-[var(--bg-canvas)]">
          {!selectedContactId || !threadDetail ? (
            <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-[var(--text-muted)] gap-2">
              <IconBrandWhatsapp size={36} stroke={1.4} />
              <p className="text-sm font-medium text-[var(--text-secondary)]">
                Selecciona una conversación para responder o usar IA Operativa.
              </p>
            </div>
          ) : (
            <>
              {/* Header del hilo */}
              <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-[14px] font-semibold text-[var(--text-primary)]">
                      {threadDetail.contact.name}
                    </h2>
                    {threadDetail.contact.ai_paused ? (
                      <span className="badge badge-warning text-[10.5px]">
                        IA pausada por humano
                      </span>
                    ) : (
                      <span className="badge badge-ml text-[10.5px]">IA lista</span>
                    )}
                  </div>
                  <p className="mono-num text-[11.5px] text-[var(--text-muted)]">
                    {threadDetail.contact.phone || 'Sin teléfono'}
                    {selectedThread && selectedThread.pending_balance_cop > 0
                      ? ` · Saldo por cobrar: ${formatCOP(selectedThread.pending_balance_cop)}`
                      : ''}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handleTogglePauseAi}
                    className="btn btn-secondary btn-sm"
                  >
                    {threadDetail.contact.ai_paused ? (
                      <>
                        <IconPlayerPlay size={14} />
                        <span>Reanudar IA</span>
                      </>
                    ) : (
                      <>
                        <IconPlayerPause size={14} />
                        <span>Pausar IA (30m)</span>
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={openQuoteModal}
                    className="btn btn-primary btn-sm"
                  >
                    <IconSparkles size={14} />
                    <span>IA: Cotizar</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setShowSimModal(true)}
                    className="btn btn-ghost btn-sm"
                    title="Simular mensaje de cliente o eco del teléfono"
                  >
                    <IconFlask size={14} />
                  </button>
                </div>
              </div>

              {/* Mensajes */}
              <div className="flex-1 overflow-y-auto p-4 space-y-3 max-h-[420px]">
                {loadingThread ? (
                  <div className="text-center text-xs text-[var(--text-muted)] py-8">
                    Cargando historial...
                  </div>
                ) : threadDetail.messages.length === 0 ? (
                  <div className="text-center text-xs text-[var(--text-muted)] py-10 space-y-2">
                    <p>No hay mensajes registrados con este contacto todavía.</p>
                    <p>
                      Escribe una respuesta abajo o usa{' '}
                      <strong className="text-[var(--text-primary)]">Simular</strong> para probar
                      flujo de cliente y Modo Coexistencia.
                    </p>
                  </div>
                ) : (
                  threadDetail.messages.map((m) => {
                    const isOut = m.direction === 'outbound';
                    const senderTag =
                      m.sender_type === 'human_phone'
                        ? 'Eco teléfono dueño'
                        : m.sender_type === 'ai_bot'
                        ? 'IA Cobranza'
                        : m.sender_type === 'agent'
                        ? 'Asesor'
                        : 'Cliente';
                    return (
                      <div
                        key={m.id}
                        className={`flex ${isOut ? 'justify-end' : 'justify-start'}`}
                      >
                        <div
                          className={`max-w-[82%] rounded-lg px-3.5 py-2.5 border text-[13px] ${
                            isOut
                              ? 'bg-[var(--brand-subtle)] border-[var(--brand-primary)]/30 text-[var(--text-primary)]'
                              : 'bg-[var(--bg-surface)] border-[var(--border-subtle)] text-[var(--text-primary)]'
                          }`}
                        >
                          <div className="flex items-center gap-2 text-[10.5px] text-[var(--text-muted)] mb-1">
                            <span className="font-semibold">{senderTag}</span>
                            {m.intent && (
                              <span className="badge badge-neutral text-[9.5px]">
                                {INTENT_LABELS[m.intent] || m.intent}
                              </span>
                            )}
                            {m.created_at && (
                              <span className="mono-num">
                                {new Date(m.created_at).toLocaleTimeString('es-CO', {
                                  hour: '2-digit',
                                  minute: '2-digit',
                                })}
                              </span>
                            )}
                          </div>
                          <p className="whitespace-pre-wrap leading-relaxed">{m.body}</p>
                        </div>
                      </div>
                    );
                  })
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Composer */}
              <div className="p-3 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] space-y-2">
                {lastWaMeUrl && (
                  <div className="flex items-center justify-between text-xs px-3 py-1.5 rounded bg-[var(--bg-subtle)] border border-[var(--border-subtle)]">
                    <span className="text-[var(--text-secondary)]">
                      Modo sandbox: abre WhatsApp para enviarlo directo al cliente.
                    </span>
                    <a
                      href={lastWaMeUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-[var(--brand-primary)] hover:underline"
                    >
                      <span>Abrir wa.me</span>
                      <IconExternalLink size={13} />
                    </a>
                  </div>
                )}
                <form onSubmit={handleSend} className="flex gap-2">
                  <input
                    type="text"
                    value={composerText}
                    onChange={(e) => setComposerText(e.target.value)}
                    placeholder="Escribe un mensaje por WhatsApp..."
                    className="input flex-1 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={sending || !composerText.trim()}
                    className="btn btn-primary"
                  >
                    <IconSend size={15} />
                    <span>{sending ? 'Enviando...' : 'Enviar'}</span>
                  </button>
                </form>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Modal: IA Cotizar desde mensaje o audio */}
      {showQuoteModal && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <div className="modal-content max-w-2xl">
            <div className="modal-header">
              <div className="flex items-center gap-2">
                <IconSparkles size={18} style={{ color: 'var(--ml-accent)' }} />
                <h3 className="text-[15px] font-semibold">IA: Convertir Mensaje / Audio a Cotización</h3>
              </div>
              <button
                type="button"
                className="btn-ghost p-1 rounded"
                onClick={() => setShowQuoteModal(false)}
              >
                <IconX size={16} />
              </button>
            </div>
            <div className="modal-body space-y-4">
              <div>
                <label className="input-label block mb-1.5">
                  Texto del cliente (WhatsApp o nota transcrita)
                </label>
                <textarea
                  rows={3}
                  value={quoteText}
                  onChange={(e) => setQuoteText(e.target.value)}
                  placeholder="Ej: Hola, necesito 4 cámaras IP exterior y 2 instalaciones técnicas..."
                  className="input !h-auto py-2 text-xs"
                />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {speechSupported && (
                  <button
                    type="button"
                    onClick={toggleDictation}
                    className={`btn btn-sm ${isDictating ? 'btn-primary' : 'btn-secondary'}`}
                  >
                    <IconMicrophone size={14} />
                    <span>{isDictating ? 'Detener dictado' : 'Dictar (Gratis)'}</span>
                  </button>
                )}
                <label className="btn btn-secondary btn-sm cursor-pointer inline-flex">
                  <IconMicrophone size={14} />
                  <span>{audioFileName || 'Audio WhatsApp (Gemini)'}</span>
                  <input
                    type="file"
                    accept="audio/*"
                    onChange={handleAudioChange}
                    className="hidden"
                  />
                </label>
              </div>

              {aiQuoteResult && (
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">
                        Vista previa ({aiQuoteResult.parsed.matched_count} del catálogo,{' '}
                        {aiQuoteResult.parsed.unmatched_count} por revisar)
                      </span>
                      <span className="badge badge-neutral text-[10px]">
                        {engineLabel(aiQuoteResult.engine_mode || aiQuoteResult.transcript_provider)}
                      </span>
                    </div>
                    <span className="mono-num font-semibold text-[var(--text-primary)]">
                      Total: {formatCOP(aiQuoteResult.parsed.total)}
                    </span>
                  </div>
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {aiQuoteResult.parsed.items.map((item, idx) => (
                      <div key={idx} className="py-2 flex items-center justify-between gap-2 text-xs">
                        <div>
                          <div className="font-medium text-[var(--text-primary)]">
                            {item.quantity}x {item.description}
                          </div>
                          <div className="text-[11px] text-[var(--text-muted)]">
                            {item.matched_from_catalog
                              ? `SKU ${item.sku} · ${formatCOP(item.unit_price)} c/u`
                              : 'Sin match en catálogo — revisar precio manualmente'}
                          </div>
                        </div>
                        <span className="mono-num font-semibold">
                          {formatCOP(item.total)}
                        </span>
                      </div>
                    ))}
                  </div>
                  {aiQuoteResult.quote_number && (
                    <div className="flex items-center justify-between pt-2 border-t border-[var(--border-subtle)] text-xs">
                      <span className="badge badge-dian">
                        <IconFileText size={12} />
                        <span>Borrador {aiQuoteResult.quote_number} creado</span>
                      </span>
                      <Link
                        to="/quotes"
                        className="font-semibold text-[var(--brand-primary)] hover:underline"
                      >
                        Ir a Cotizaciones →
                      </Link>
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowQuoteModal(false)}
              >
                Cerrar
              </button>
              <button
                type="button"
                disabled={aiQuoteLoading || (!quoteText.trim() && !audioBase64)}
                onClick={() => runAiQuote(false)}
                className="btn btn-secondary"
              >
                {aiQuoteLoading ? 'Analizando...' : 'Previsualizar'}
              </button>
              <button
                type="button"
                disabled={aiQuoteLoading || (!quoteText.trim() && !audioBase64)}
                onClick={() => runAiQuote(true)}
                className="btn btn-primary"
              >
                {aiQuoteLoading ? 'Creando...' : 'Crear Borrador'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: IA Comprobantes / Recibos */}
      {showReceiptModal && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <div className="modal-content max-w-lg">
            <div className="modal-header">
              <div className="flex items-center gap-2">
                <IconReceipt2 size={18} />
                <h3 className="text-[15px] font-semibold">IA: Leer Comprobante / Recibo</h3>
              </div>
              <button
                type="button"
                className="btn-ghost p-1 rounded"
                onClick={() => setShowReceiptModal(false)}
              >
                <IconX size={16} />
              </button>
            </div>
            <div className="modal-body space-y-3">
              <div>
                <label className="input-label block mb-1.5">Tipo de análisis</label>
                <select
                  className="input text-xs"
                  value={receiptMode}
                  onChange={(e) => setReceiptMode(e.target.value as 'payment_proof' | 'expense')}
                >
                  <option value="payment_proof">Comprobante de pago recibido (cliente)</option>
                  <option value="expense">Recibo de gasto operativo (proveedor)</option>
                </select>
              </div>
              <div>
                <label className="input-label block mb-1.5">
                  Pega el texto del comprobante (Bancolombia, Nequi, Bre-B, PSE)
                </label>
                <textarea
                  rows={4}
                  value={receiptText}
                  onChange={(e) => setReceiptText(e.target.value)}
                  placeholder="Ej: Comprobante Bancolombia\nValor: $1.250.000\nReferencia: CUS-884422\nNIT: 900.123.456-7"
                  className="input !h-auto py-2 text-xs"
                />
              </div>

              <div>
                <label className="input-label block mb-1.5">
                  O sube una foto del comprobante (OCR local gratis → Gemini solo si está borroso)
                </label>
                <label className="btn btn-secondary btn-sm cursor-pointer inline-flex">
                  <IconPhoto size={14} />
                  <span>{receiptImageName || 'Subir foto de comprobante'}</span>
                  <input
                    type="file"
                    accept="image/*"
                    onChange={handleReceiptImageChange}
                    className="hidden"
                  />
                </label>
              </div>

              {receiptResult && (
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3 text-xs space-y-1.5">
                  <div className="flex justify-between items-center pb-1 border-b border-[var(--border-subtle)]">
                    <span className="text-[var(--text-muted)]">Procesado con:</span>
                    <span className={`badge text-[10px] ${receiptResult.used_external_api ? 'badge-warning' : 'badge-dian'}`}>
                      {engineLabel(receiptResult.provider)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">Monto detectado:</span>
                    <strong className="mono-num">
                      {formatCOP(receiptResult.extracted.amount)}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">Método:</span>
                    <strong className="uppercase">{receiptResult.extracted.payment_method}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">Referencia:</span>
                    <span className="mono-num">{receiptResult.extracted.reference || '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">NIT:</span>
                    <span className="mono-num">{receiptResult.extracted.nit || '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">Proveedor / Comercio:</span>
                    <span>{receiptResult.extracted.supplier_name || '—'}</span>
                  </div>
                </div>
              )}
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowReceiptModal(false)}
              >
                Cerrar
              </button>
              <button
                type="button"
                disabled={receiptLoading || (!receiptText.trim() && !receiptImageBase64)}
                onClick={() => runAiReceipt(false)}
                className="btn btn-secondary"
              >
                {receiptLoading ? 'Analizando...' : 'Extraer datos'}
              </button>
              {receiptMode === 'expense' && (
                <button
                  type="button"
                  disabled={receiptLoading || (!receiptText.trim() && !receiptImageBase64)}
                  onClick={() => runAiReceipt(true)}
                  className="btn btn-primary"
                >
                  Registrar como Gasto
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Modal: Simular entrada o eco (Coexistencia) */}
      {showSimModal && (
        <div className="modal-overlay" role="dialog" aria-modal="true">
          <form onSubmit={handleSimulate} className="modal-content max-w-md">
            <div className="modal-header">
              <h3 className="text-[15px] font-semibold">Simular Evento WhatsApp</h3>
              <button
                type="button"
                className="btn-ghost p-1 rounded"
                onClick={() => setShowSimModal(false)}
              >
                <IconX size={16} />
              </button>
            </div>
            <div className="modal-body space-y-3">
              <div>
                <label className="input-label block mb-1.5">Origen del evento</label>
                <select
                  className="input text-xs"
                  value={simSender}
                  onChange={(e) => setSimSender(e.target.value as 'customer' | 'human_phone')}
                >
                  <option value="customer">Cliente escribe (inbound + NLP)</option>
                  <option value="human_phone">Dueño responde desde celular (eco Coexistencia)</option>
                </select>
              </div>
              <div>
                <label className="input-label block mb-1.5">Mensaje</label>
                <textarea
                  rows={3}
                  value={simText}
                  onChange={(e) => setSimText(e.target.value)}
                  placeholder={
                    simSender === 'customer'
                      ? 'Ej: Necesito 2 cámaras IP y 1 instalación'
                      : 'Ej: Tranquilo ya mismo te llamo personalmente'
                  }
                  className="input !h-auto py-2 text-xs"
                  required
                />
              </div>
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowSimModal(false)}
              >
                Cancelar
              </button>
              <button type="submit" disabled={simLoading} className="btn btn-primary">
                {simLoading ? 'Simulando...' : 'Simular'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
