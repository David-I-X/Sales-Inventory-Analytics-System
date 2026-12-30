import { useState, useEffect, useCallback } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { quoteService } from '../services/quoteService';
import { catalogService } from '../services/catalogService';
import { moduleService } from '../services/moduleService';
import { api } from '../services/api';
import { tokenManager } from '../services/tokenManager';
import type {
  Quote,
  QuoteItem,
  Contact,
  ConvertToInvoiceResponse,
  Product,
  ModuleSettingValue,
} from '../types';
import { useAuth } from '../context/AuthContext';
import {
  IconPlus,
  IconSearch,
  IconEdit,
  IconFileText,
  IconTrash,
  IconCheck,
  IconX,
  IconSend,
  IconFileInvoice,
  IconAlertCircle,
  IconCalendar,
  IconPackages,
  IconBolt,
  IconBookmarkPlus,
  IconDownload,
  IconLink
} from '@tabler/icons-react';

interface QuoteFormItem {
  description: string;
  quantity: number;
  unit_price: number;
  discount: number;
  item_type: 'service' | 'product';
  sku?: string;
}

export default function Quotes() {
  const { hasModule } = useAuth();
  const [quotes, setQuotes] = useState<Quote[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [catalogItems, setCatalogItems] = useState<Product[]>([]);
  const [quoteDefaults, setQuoteDefaults] = useState<Record<string, ModuleSettingValue>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Modal Catálogo / Tarifario Rápido
  const [isCatalogModalOpen, setIsCatalogModalOpen] = useState(false);
  const [catalogSaving, setCatalogSaving] = useState(false);
  const [newCatalogItem, setNewCatalogItem] = useState({
    name: '',
    sku: '',
    category: '',
    item_type: 'service' as 'service' | 'product',
    unit_measure: 'servicio',
    sale_price: 0,
    description: '',
  });

  // Filtros
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');

  // Modal Crear / Editar
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingQuoteId, setEditingQuoteId] = useState<number | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  // Form State
  const [title, setTitle] = useState('Cotización de Servicios / Productos');
  const [contactId, setContactId] = useState<number | ''>('');
  const [taxRate, setTaxRate] = useState<number>(0.19);
  const [globalDiscount, setGlobalDiscount] = useState<number>(0);
  const [terms, setTerms] = useState('Validez de la oferta: 15 días. Pago: 50% anticipo, 50% entrega.');
  const [notes, setNotes] = useState('');
  const [validUntilDays, setValidUntilDays] = useState<number>(15);
  const [formItems, setFormItems] = useState<QuoteFormItem[]>([
    { description: 'Instalación y Configuración de Equipos', quantity: 1, unit_price: 350000, discount: 0, item_type: 'service' }
  ]);

  // Modal Conversión a Factura DIAN
  const [convertingQuote, setConvertingQuote] = useState<Quote | null>(null);
  const [isConverting, setIsConverting] = useState(false);
  const [convertResult, setConvertResult] = useState<ConvertToInvoiceResponse | null>(null);

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    setError('');
    try {
      const statusParam = statusFilter === 'all' ? undefined : statusFilter;
      const [quotesRes, contactsRes, catalogRes, settingsRes] = await Promise.allSettled([
        quoteService.getQuotes(statusParam),
        api.get<Contact[]>('/contacts'),
        catalogService.getItems(),
        moduleService.getModuleSettings('quotes'),
      ]);
      if (quotesRes.status === 'fulfilled') {
        setQuotes(quotesRes.value || []);
      } else {
        throw quotesRes.reason;
      }
      if (contactsRes.status === 'fulfilled') setContacts(contactsRes.value || []);
      if (catalogRes.status === 'fulfilled') setCatalogItems(catalogRes.value || []);
      if (settingsRes.status === 'fulfilled') setQuoteDefaults(settingsRes.value.settings || {});
    } catch {
      setError('Error al cargar cotizaciones. Verifica tu conexión.');
    } finally {
      setIsLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleDownloadPdf = async (q: Quote) => {
    try {
      const token = tokenManager.getAccessToken();
      const resp = await fetch(`/api/v1/quotes/${q.id}/pdf`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) throw new Error('Error al generar PDF');
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${q.quote_number}-v${q.version || 1}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('No fue posible descargar el PDF de la cotización.');
    }
  };

  const handleCopyApprovalLink = async (q: Quote) => {
    if (!q.approval_url) return;
    const fullUrl = `${window.location.origin}${q.approval_url}`;
    try {
      await navigator.clipboard.writeText(fullUrl);
      setSuccessMsg(`Enlace de aprobación copiado para ${q.quote_number}: ${fullUrl}`);
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch {
      window.prompt('Copia el enlace de aprobación:', fullUrl);
    }
  };

  const handleOpenCreateModal = () => {
    setEditingQuoteId(null);
    setTitle('Cotización de Servicios / Productos');
    setContactId('');
    const defTax = Number(quoteDefaults.default_tax_rate ?? 0.19);
    const defTerms = String(
      quoteDefaults.default_terms ?? 'Validez de la oferta: 15 días. Pago: 50% anticipo, 50% entrega.'
    );
    const defDays = Number(quoteDefaults.default_validity_days ?? 15);
    setTaxRate(Number.isNaN(defTax) ? 0.19 : defTax);
    setGlobalDiscount(0);
    setTerms(defTerms);
    setNotes('');
    setValidUntilDays(Number.isNaN(defDays) ? 15 : defDays);
    setFormItems([
      { description: 'Servicio Profesional / Instalación Tec360', quantity: 1, unit_price: 350000, discount: 0, item_type: 'service' }
    ]);
    setIsModalOpen(true);
  };

  const handleOpenEditModal = (q: Quote) => {
    if (q.status === 'invoiced') {
      alert('Esta cotización ya fue facturada electrónicamente y no puede modificarse.');
      return;
    }
    setEditingQuoteId(q.id);
    setTitle(q.title);
    setContactId(q.contact_id || '');
    setTaxRate(Number(q.tax_rate));
    setGlobalDiscount(Number(q.discount));
    setTerms(q.terms || '');
    setNotes(q.notes || '');
    
    // Mapear ítems existentes
    const itemsMapped: QuoteFormItem[] = (q.items || []).map((it) => ({
      description: it.description || '',
      quantity: Number(it.quantity) || 1,
      unit_price: Number(it.unit_price) || 0,
      discount: Number(it.discount) || 0,
      item_type: (it.item_type as 'service' | 'product') || 'service',
      sku: it.sku || ''
    }));
    setFormItems(itemsMapped.length > 0 ? itemsMapped : [
      { description: 'Línea de Servicio', quantity: 1, unit_price: 0, discount: 0, item_type: 'service' }
    ]);
    setIsModalOpen(true);
  };

  const handleAddItem = () => {
    setFormItems([
      ...formItems,
      { description: '', quantity: 1, unit_price: 0, discount: 0, item_type: 'service' }
    ]);
  };

  const handleRemoveItem = (index: number) => {
    if (formItems.length === 1) return;
    setFormItems(formItems.filter((_, i) => i !== index));
  };

  const handleItemChange = (index: number, field: keyof QuoteFormItem, value: unknown) => {
    const updated = [...formItems];
    updated[index] = { ...updated[index], [field]: value };
    setFormItems(updated);
  };

  const handleInsertCatalogItem = (catalogIdStr: string) => {
    const prod = catalogItems.find(p => String(p.id) === catalogIdStr);
    if (!prod) return;
    const mapped: QuoteFormItem = {
      description: prod.name,
      quantity: 1,
      unit_price: Number(prod.sale_price) || 0,
      discount: 0,
      item_type: prod.item_type === 'product' ? 'product' : 'service',
      sku: prod.sku,
    };
    if (
      formItems.length === 1 &&
      (!formItems[0].description.trim() ||
        formItems[0].description === 'Servicio Profesional / Instalación Tec360') &&
      !formItems[0].sku
    ) {
      setFormItems([mapped]);
    } else {
      setFormItems([...formItems, mapped]);
    }
  };

  const handleApplyCatalogToRow = (index: number, catalogIdStr: string) => {
    const prod = catalogItems.find(p => String(p.id) === catalogIdStr);
    if (!prod) return;
    const updated = [...formItems];
    updated[index] = {
      ...updated[index],
      description: prod.name,
      unit_price: Number(prod.sale_price) || 0,
      item_type: prod.item_type === 'product' ? 'product' : 'service',
      sku: prod.sku,
    };
    setFormItems(updated);
  };

  const handleSaveLineToCatalog = async (item: QuoteFormItem) => {
    if (!item.description.trim()) return;
    try {
      const created = await catalogService.createItem({
        name: item.description.trim(),
        sku: item.sku || undefined,
        item_type: item.item_type,
        unit_measure: item.item_type === 'service' ? 'servicio' : 'unidad',
        sale_price: Number(item.unit_price) || 0,
      });
      setCatalogItems(prev => [...prev, created]);
      setSuccessMsg(`"${created.name}" guardado en el Tarifario (${created.sku}).`);
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch {
      setError('No se pudo guardar el ítem en el catálogo (verifica si el SKU ya existe).');
    }
  };

  const handleCreateCatalogItem = async (e: FormEvent) => {
    e.preventDefault();
    if (!newCatalogItem.name.trim()) return;
    setCatalogSaving(true);
    try {
      const created = await catalogService.createItem({
        name: newCatalogItem.name.trim(),
        sku: newCatalogItem.sku.trim() || undefined,
        category: newCatalogItem.category.trim() || undefined,
        item_type: newCatalogItem.item_type,
        unit_measure: newCatalogItem.unit_measure.trim() || 'servicio',
        sale_price: Number(newCatalogItem.sale_price) || 0,
        description: newCatalogItem.description.trim() || undefined,
      });
      setCatalogItems(prev => [...prev, created]);
      setNewCatalogItem({
        name: '',
        sku: '',
        category: '',
        item_type: 'service',
        unit_measure: 'servicio',
        sale_price: 0,
        description: '',
      });
      setSuccessMsg(`Ítem "${created.name}" (${created.sku}) agregado al catálogo.`);
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch {
      setError('Error al crear ítem en el catálogo.');
    } finally {
      setCatalogSaving(false);
    }
  };

  const handleDeleteCatalogItem = async (id: number) => {
    try {
      await catalogService.deleteItem(id);
      setCatalogItems(prev => prev.filter(p => p.id !== id));
    } catch {
      setError('No se pudo eliminar el ítem del catálogo.');
    }
  };

  // Cálculos en vivo
  const calcSubtotal = formItems.reduce((acc, it) => {
    const lineTotal = (Number(it.quantity) * Number(it.unit_price)) - Number(it.discount || 0);
    return acc + (lineTotal > 0 ? lineTotal : 0);
  }, 0);
  const calcTaxableBase = Math.max(0, calcSubtotal - globalDiscount);
  const calcTax = calcTaxableBase * taxRate;
  const calcTotal = calcTaxableBase + calcTax;

  const handleSaveQuote = async (e: FormEvent) => {
    e.preventDefault();
    if (formItems.some(it => !it.description.trim())) {
      setError('Todos los ítems deben tener una descripción válida.');
      return;
    }

    setIsSaving(true);
    setError('');

    try {
      const itemsPayload: QuoteItem[] = formItems.map(it => ({
        description: it.description,
        quantity: Number(it.quantity),
        unit_price: Number(it.unit_price),
        discount: Number(it.discount || 0),
        item_type: it.item_type,
        sku: it.sku || undefined
      }));

      if (editingQuoteId) {
        // ACTUALIZAR COTIZACIÓN EXISTENTE
        await quoteService.updateQuote(editingQuoteId, {
          title,
          contact_id: contactId ? Number(contactId) : null,
          items: itemsPayload,
          tax_rate: taxRate,
          discount: globalDiscount,
          terms,
          notes
        });
        setSuccessMsg('Cotización actualizada exitosamente con los nuevos términos y precios.');
      } else {
        // CREAR NUEVA COTIZACIÓN
        const expiryDate = new Date();
        expiryDate.setDate(expiryDate.getDate() + validUntilDays);

        await quoteService.createQuote({
          title,
          contact_id: contactId ? Number(contactId) : null,
          items: itemsPayload,
          tax_rate: taxRate,
          discount: globalDiscount,
          terms,
          notes,
          valid_until: expiryDate.toISOString()
        });
        setSuccessMsg('Cotización creada exitosamente con número correlativo.');
      }

      setIsModalOpen(false);
      fetchData();
      setTimeout(() => setSuccessMsg(''), 4000);
    } catch {
      setError('Error al guardar la cotización. Revisa los datos.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleQuickStatus = async (quoteId: number, newStatus: string) => {
    try {
      await quoteService.updateQuoteStatus(quoteId, newStatus);
      fetchData();
    } catch {
      setError(`Error al cambiar el estado a '${newStatus}'.`);
    }
  };

  const handleStartConvert = (q: Quote) => {
    setConvertingQuote(q);
    setConvertResult(null);
    setError('');
  };

  const handleConfirmConvert = async () => {
    if (!convertingQuote) return;
    setIsConverting(true);
    setError('');

    try {
      const res = await quoteService.convertToInvoice(convertingQuote.id);
      setConvertResult(res);
      setSuccessMsg(res.message);
      fetchData();
      setTimeout(() => setSuccessMsg(''), 5000);
    } catch {
      setError('Error al emitir factura electrónica ante la DIAN vía Factus.');
    } finally {
      setIsConverting(false);
    }
  };

  // Filtrado en memoria por búsqueda
  const filteredQuotes = quotes.filter(q => {
    if (!searchQuery) return true;
    const qStr = searchQuery.toLowerCase();
    const matchNum = q.quote_number.toLowerCase().includes(qStr);
    const matchTitle = q.title.toLowerCase().includes(qStr);
    const matchClient = (q.contact_name || '').toLowerCase().includes(qStr);
    return matchNum || matchTitle || matchClient;
  });

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'draft':
        return <span className="badge badge-neutral">Borrador</span>;
      case 'sent':
        return <span className="badge badge-warning">Enviada</span>;
      case 'approved':
        return <span className="badge badge-success">Aprobada</span>;
      case 'rejected':
        return <span className="badge badge-danger">Rechazada</span>;
      case 'invoiced':
        return <span className="badge badge-dian">Facturada DIAN</span>;
      default:
        return <span className="badge badge-neutral">{status}</span>;
    }
  };

  const formatCOP = (amount: number | string) =>
    `$ ${Number(amount || 0).toLocaleString('es-CO')}`;

  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString('es-CO', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    });

  const totalQuotedAmount = quotes.reduce((sum, q) => sum + (Number(q.total) || 0), 0);

  return (
    <div className="space-y-3 sm:space-y-5">
      {/* Encabezado */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 sm:gap-4">
        <div className="flex items-center gap-3">
          <div className="icon-box icon-box-brand hidden sm:inline-flex">
            <IconFileText size={18} />
          </div>
          <div>
            <h1 className="text-xl sm:text-2xl font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
              Cotizaciones &amp; Presupuestos
            </h1>
            <p className="text-[13px] text-[var(--text-secondary)] mt-0.5 hidden sm:block">
              Propuestas comerciales actualizables para servicios y productos con conversión directa a Factura DIAN.
            </p>
            <p className="text-[12px] text-[var(--text-secondary)] mt-0.5 sm:hidden">
              Propuestas comerciales y conversión DIAN.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:flex items-center gap-2 w-full sm:w-auto">
          <button
            type="button"
            onClick={() => setIsCatalogModalOpen(true)}
            className="btn btn-secondary justify-center"
            title="Gestionar Tarifario de Servicios y Productos"
          >
            <IconPackages size={16} className="text-[var(--text-secondary)] shrink-0" />
            <span className="hidden sm:inline">Catálogo / Tarifario ({catalogItems.length})</span>
            <span className="sm:hidden">Tarifario ({catalogItems.length})</span>
          </button>
          <button
            type="button"
            onClick={handleOpenCreateModal}
            className="btn btn-primary justify-center"
          >
            <IconPlus size={16} className="shrink-0" />
            <span className="hidden sm:inline">Nueva Cotización</span>
            <span className="sm:hidden">Nueva</span>
          </button>
        </div>
      </div>

      {/* Alertas */}
      {error && (
        <div className="alert-banner alert-banner-danger text-sm">
          <div className="flex items-center gap-2.5">
            <IconAlertCircle size={18} className="text-[var(--status-danger-text)] shrink-0" />
            <span>{error}</span>
          </div>
        </div>
      )}
      {successMsg && (
        <div className="alert-banner alert-banner-success text-sm">
          <div className="flex items-center gap-2.5">
            <IconCheck size={18} className="text-[var(--status-success-text)] shrink-0" />
            <span>{successMsg}</span>
          </div>
        </div>
      )}

      {/* Tarjetas de Resumen */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-4">
        <div className="stat-card !p-3 sm:!p-4 !gap-1 sm:!gap-2">
          <span className="stat-label">Total Cotizaciones</span>
          <span className="stat-value !text-xl sm:!text-[22px]">{quotes.length}</span>
          <span className="hidden sm:block text-[11px] font-mono tabular-nums text-[var(--text-muted)]">
            {formatCOP(totalQuotedAmount)} COP
          </span>
        </div>
        <div className="stat-card !p-3 sm:!p-4 !gap-1 sm:!gap-2">
          <span className="stat-label">En Negociación</span>
          <span className="stat-value !text-xl sm:!text-[22px] text-[var(--status-warning-text)]">
            {quotes.filter(q => q.status === 'draft' || q.status === 'sent').length}
          </span>
          <span className="hidden sm:block text-[11px] text-[var(--text-muted)]">Borradores y enviadas</span>
        </div>
        <div className="stat-card !p-3 sm:!p-4 !gap-1 sm:!gap-2">
          <span className="stat-label">Aprobadas / Listas</span>
          <span className="stat-value !text-xl sm:!text-[22px] text-[var(--status-success-text)]">
            {quotes.filter(q => q.status === 'approved').length}
          </span>
          <span className="hidden sm:block text-[11px] text-[var(--text-muted)]">Listas para facturar</span>
        </div>
        <div className="stat-card !p-3 sm:!p-4 !gap-1 sm:!gap-2">
          <span className="stat-label">Facturadas DIAN</span>
          <span className="stat-value !text-xl sm:!text-[22px] text-[var(--status-success-text)]">
            {quotes.filter(q => q.status === 'invoiced').length}
          </span>
          <span className="hidden sm:block text-[11px] text-[var(--text-muted)]">CUFE validado en Factus</span>
        </div>
      </div>

      {/* Barra de Filtros y Búsqueda */}
      <div className="flex flex-col md:flex-row gap-2.5 sm:gap-3 justify-between items-stretch md:items-center">
        <div className="relative w-full md:w-auto">
          <div className="segmented-control flex-nowrap overflow-x-auto w-full md:w-auto pr-6 md:pr-1" role="tablist" aria-label="Filtrar cotizaciones por estado">
            {[
              { id: 'all', label: 'Todas', count: quotes.length },
              { id: 'draft', label: 'Borradores', count: quotes.filter(q => q.status === 'draft').length },
              { id: 'sent', label: 'Enviadas', count: quotes.filter(q => q.status === 'sent').length },
              { id: 'approved', label: 'Aprobadas', count: quotes.filter(q => q.status === 'approved').length },
              { id: 'invoiced', label: 'Facturadas', count: quotes.filter(q => q.status === 'invoiced').length },
              { id: 'rejected', label: 'Rechazadas', count: quotes.filter(q => q.status === 'rejected').length }
            ].map(tab => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={statusFilter === tab.id}
                onClick={() => setStatusFilter(tab.id)}
                className={`segmented-item ${statusFilter === tab.id ? 'segmented-item-active' : ''}`}
              >
                <span>{tab.label}</span>
                <span className="segmented-item-badge">{tab.count}</span>
              </button>
            ))}
          </div>
          <div
            aria-hidden="true"
            className="md:hidden pointer-events-none absolute inset-y-0 right-0 w-7 rounded-r-xl"
            style={{ background: 'linear-gradient(to left, var(--bg-surface), transparent)' }}
          />
        </div>

        <div className="relative w-full md:w-72">
          <IconSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)] pointer-events-none" size={16} />
          <input
            type="text"
            placeholder="Buscar número, título o cliente..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="input input-with-icon h-9 text-sm"
          />
        </div>
      </div>

      {/* Tabla / Lista de Cotizaciones */}
      <div className="card">
        <div className="card-header">
          <span className="text-sm font-semibold text-[var(--text-primary)]">Propuestas Recientes</span>
          <span className="font-mono tabular-nums text-xs text-[var(--text-muted)]">Tarifas en COP · IVA 19%</span>
        </div>

        {isLoading ? (
          <div className="py-12 text-center text-[var(--text-secondary)] flex flex-col items-center justify-center gap-3">
            <div className="animate-spin w-8 h-8 border-2 spinner-brand rounded-full" />
            <p className="text-sm">Cargando cotizaciones...</p>
          </div>
        ) : filteredQuotes.length === 0 ? (
          <div className="p-12 text-center flex flex-col items-center">
            <IconFileText size={40} className="text-[var(--text-muted)] mb-3 opacity-70" />
            <h3 className="text-base font-semibold text-[var(--text-primary)]">No hay cotizaciones registradas</h3>
            <p className="text-sm text-[var(--text-secondary)] mt-1 max-w-sm">
              Crea tu primera cotización formal para presentar propuestas de servicios o productos a tus clientes.
            </p>
            <button
              type="button"
              onClick={handleOpenCreateModal}
              className="btn btn-primary mt-4"
            >
              <IconPlus size={16} />
              <span>Crear Cotización</span>
            </button>
          </div>
        ) : (
          <>
            {/* Vista Móvil (Tarjetas sin desbordamiento) */}
            <div className="md:hidden divide-y divide-[var(--border-subtle)]">
              {filteredQuotes.map((q) => (
                <div key={q.id} className="px-3.5 py-2.5 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono tabular-nums text-xs font-semibold text-[var(--text-primary)]">
                      {q.quote_number}
                    </span>
                    {getStatusBadge(q.status)}
                  </div>
                  <div className="text-sm font-semibold text-[var(--text-primary)]">{q.title}</div>
                  <div className="flex items-center justify-between gap-2 text-xs text-[var(--text-secondary)]">
                    <span className="truncate">{q.contact_name || 'Cliente no asignado'}</span>
                    <span className="font-mono tabular-nums font-semibold text-[var(--text-primary)] shrink-0">
                      {formatCOP(q.total)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 pt-1">
                    <span className="inline-flex items-center gap-1 font-mono tabular-nums text-[11px] text-[var(--text-muted)]">
                      <IconCalendar size={12} />
                      {formatDate(q.valid_until)}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {q.status === 'invoiced' && q.invoice_number ? (
                        <Link to="/invoices" className="btn btn-secondary btn-sm">
                          Ver {q.invoice_number}
                        </Link>
                      ) : (
                        <>
                          {q.status !== 'rejected' && (
                            <button
                              type="button"
                              onClick={() => handleOpenEditModal(q)}
                              className="btn btn-secondary btn-sm"
                            >
                              Editar
                            </button>
                          )}
                          {q.status === 'approved' && hasModule('dian_invoicing') && (
                            <button
                              type="button"
                              onClick={() => handleStartConvert(q)}
                              className="btn btn-primary btn-sm"
                            >
                              Facturar
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Vista Desktop (Tabla) */}
            <div className="hidden md:block table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th>Código</th>
                    <th>Título / Cliente</th>
                    <th>Estado</th>
                    <th>Vigencia</th>
                    <th className="text-right">Total COP</th>
                    <th className="text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredQuotes.map((q) => (
                    <tr key={q.id}>
                      <td className="font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                        <div>{q.quote_number}</div>
                        <div className="text-[10px] font-normal text-[var(--text-muted)]">v{q.version || 1}</div>
                      </td>
                      <td>
                        <div className="font-semibold text-[var(--text-primary)]">{q.title}</div>
                        <div className="text-xs text-[var(--text-secondary)] mt-0.5">
                          {q.contact_name ? q.contact_name : 'Cliente no asignado'}
                        </div>
                      </td>
                      <td>{getStatusBadge(q.status)}</td>
                      <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)] whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <IconCalendar size={14} className="text-[var(--text-muted)]" />
                          <span>{formatDate(q.valid_until)}</span>
                        </div>
                      </td>
                      <td className="text-right font-mono tabular-nums font-semibold text-[var(--text-primary)] whitespace-nowrap">
                        {formatCOP(q.total)}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        <div className="flex items-center justify-end gap-1.5">
                          {q.status === 'invoiced' && q.invoice_number ? (
                            <Link to="/invoices" className="btn btn-secondary btn-sm">
                              Ver {q.invoice_number}
                            </Link>
                          ) : q.status === 'rejected' ? (
                            <button
                              type="button"
                              onClick={() => handleOpenEditModal(q)}
                              className="btn btn-secondary btn-sm"
                              title="Ver / Revisar Cotización"
                            >
                              Ver
                            </button>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => handleDownloadPdf(q)}
                                className="btn btn-secondary btn-sm"
                                title="Descargar PDF corporativo"
                                aria-label="Descargar PDF"
                              >
                                <IconDownload size={14} />
                              </button>

                              {q.approval_url && (
                                <button
                                  type="button"
                                  onClick={() => handleCopyApprovalLink(q)}
                                  className="btn btn-secondary btn-sm"
                                  title="Copiar enlace público de aprobación (/aprobar/:token)"
                                  aria-label="Copiar enlace de aprobación"
                                >
                                  <IconLink size={14} />
                                </button>
                              )}

                              <button
                                type="button"
                                onClick={() => handleOpenEditModal(q)}
                                className="btn btn-secondary btn-sm"
                                title="Actualizar / Modificar Cotización"
                              >
                                <IconEdit size={14} />
                                <span>Editar</span>
                              </button>

                              <Link
                                to="/receivables?tab=advances"
                                className="btn btn-secondary btn-sm"
                                title="Registrar anticipo o link Factus Pay"
                              >
                                Anticipo
                              </Link>

                              {q.status === 'draft' && (
                                <button
                                  type="button"
                                  onClick={() => handleQuickStatus(q.id, 'sent')}
                                  className="btn btn-secondary btn-sm"
                                  title="Marcar como Enviada"
                                  aria-label="Marcar como Enviada"
                                >
                                  <IconSend size={14} />
                                </button>
                              )}
                              {(q.status === 'draft' || q.status === 'sent') && (
                                <button
                                  type="button"
                                  onClick={() => handleQuickStatus(q.id, 'approved')}
                                  className="btn btn-success btn-sm"
                                  title="Marcar como Aprobada"
                                  aria-label="Marcar como Aprobada"
                                >
                                  <IconCheck size={14} />
                                </button>
                              )}

                              {q.status === 'approved' && hasModule('dian_invoicing') && (
                                <button
                                  type="button"
                                  onClick={() => handleStartConvert(q)}
                                  className="btn btn-primary btn-sm"
                                  title="Convertir a Factura DIAN"
                                >
                                  <IconFileInvoice size={14} />
                                  <span>Facturar DIAN</span>
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* ======================================================== */}
      {/* MODAL CREAR / ACTUALIZAR COTIZACIÓN                     */}
      {/* ======================================================== */}
      {isModalOpen && (
        <div className="modal-overlay">
          <div className="modal max-w-3xl">
            <div className="modal-header">
              <div className="flex items-center gap-2.5">
                <div className="icon-box icon-box-sm icon-box-brand">
                  <IconFileText size={16} />
                </div>
                <h2 className="text-base font-bold text-[var(--text-primary)]">
                  {editingQuoteId ? 'Actualizar Cotización' : 'Nueva Cotización de Negocio'}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="btn btn-ghost btn-sm"
                aria-label="Cerrar modal"
              >
                <IconX size={18} />
              </button>
            </div>

            <form onSubmit={handleSaveQuote} className="flex flex-col min-h-0 flex-1">
              <div className="modal-body space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="input-group !mb-0">
                    <label className="input-label">Título de la Propuesta *</label>
                    <input
                      type="text"
                      required
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="Ej: Instalación Cámaras de Seguridad IP"
                      className="input"
                    />
                  </div>

                  <div className="input-group !mb-0">
                    <label className="input-label">Cliente / Contacto Asignado</label>
                    <select
                      value={contactId}
                      onChange={(e) => setContactId(e.target.value ? Number(e.target.value) : '')}
                      className="input"
                    >
                      <option value="">-- Seleccionar Contacto --</option>
                      {contacts.map(c => (
                        <option key={c.id} value={c.id}>
                          {c.name} {c.phone ? `(${c.phone})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Lista dinámica de ítems */}
                <div>
                  <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 mb-2">
                    <label className="input-label uppercase tracking-wider">
                      Líneas de Servicios / Productos
                    </label>
                    <div className="flex items-center gap-2 flex-wrap">
                      <div className="inline-flex items-center gap-1.5 bg-[var(--brand-subtle)] border border-[var(--brand-border)] rounded-lg px-2.5 py-1.5">
                        <IconBolt size={14} className="text-[var(--status-success-text)] shrink-0" />
                        <select
                          value=""
                          onChange={(e) => {
                            if (e.target.value) handleInsertCatalogItem(e.target.value);
                          }}
                          className="text-xs bg-transparent text-[var(--status-success-text)] font-medium focus:outline-hidden max-w-[230px]"
                        >
                          <option value="" className="text-[var(--text-primary)] bg-[var(--bg-canvas)]">
                            Agregar desde Catálogo / Tarifario...
                          </option>
                          {catalogItems.some(c => (c.item_type || 'product') === 'service') && (
                            <optgroup label="Servicios" className="text-[var(--text-primary)] bg-[var(--bg-canvas)]">
                              {catalogItems
                                .filter(c => (c.item_type || 'product') === 'service')
                                .map(c => (
                                  <option key={c.id} value={c.id}>
                                    {c.name} — ${Number(c.sale_price).toLocaleString('es-CO')}
                                  </option>
                                ))}
                            </optgroup>
                          )}
                          {catalogItems.some(c => (c.item_type || 'product') !== 'service') && (
                            <optgroup label="Productos" className="text-[var(--text-primary)] bg-[var(--bg-canvas)]">
                              {catalogItems
                                .filter(c => (c.item_type || 'product') !== 'service')
                                .map(c => (
                                  <option key={c.id} value={c.id}>
                                    [{c.sku}] {c.name} — ${Number(c.sale_price).toLocaleString('es-CO')}
                                  </option>
                                ))}
                            </optgroup>
                          )}
                        </select>
                      </div>
                      <button
                        type="button"
                        onClick={handleAddItem}
                        className="btn-link"
                      >
                        <IconPlus size={14} />
                        <span>Línea Manual</span>
                      </button>
                    </div>
                  </div>

                  <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                    {formItems.map((item, idx) => (
                      <div key={idx} className="flex flex-col gap-2 p-3 rounded-lg bg-[var(--bg-surface)] border border-[var(--border-subtle)]">
                        <div className="flex flex-col sm:flex-row gap-2 items-start sm:items-center">
                          <div className="w-full sm:w-28 shrink-0">
                            <select
                              value={item.item_type}
                              onChange={(e) => handleItemChange(idx, 'item_type', e.target.value)}
                              className="input h-8 text-xs"
                            >
                              <option value="service">Servicio</option>
                              <option value="product">Producto</option>
                            </select>
                          </div>

                          <div className="w-full sm:flex-1">
                            <input
                              type="text"
                              required
                              placeholder="Descripción del servicio o producto..."
                              value={item.description}
                              onChange={(e) => handleItemChange(idx, 'description', e.target.value)}
                              className="input h-8 text-xs"
                            />
                          </div>

                          <div className="flex gap-2 w-full sm:w-auto items-center">
                            <div className="w-20">
                              <input
                                type="number"
                                min="1"
                                step="1"
                                placeholder="Cant."
                                value={item.quantity}
                                onChange={(e) => handleItemChange(idx, 'quantity', Number(e.target.value))}
                                className="input h-8 text-xs font-mono tabular-nums text-right"
                              />
                            </div>

                            <div className="w-32">
                              <input
                                type="number"
                                min="0"
                                step="1000"
                                placeholder="Precio Unit."
                                value={item.unit_price}
                                onChange={(e) => handleItemChange(idx, 'unit_price', Number(e.target.value))}
                                className="input h-8 text-xs font-mono tabular-nums text-right"
                              />
                            </div>

                            <button
                              type="button"
                              onClick={() => handleSaveLineToCatalog(item)}
                              className="btn btn-ghost btn-sm px-1.5"
                              title="Guardar esta línea en el Catálogo / Tarifario"
                            >
                              <IconBookmarkPlus size={15} />
                            </button>

                            <button
                              type="button"
                              onClick={() => handleRemoveItem(idx)}
                              disabled={formItems.length === 1}
                              className="btn btn-danger btn-sm px-1.5"
                              title="Eliminar línea"
                            >
                              <IconTrash size={15} />
                            </button>
                          </div>
                        </div>

                        {catalogItems.length > 0 && (
                          <div className="flex items-center justify-between gap-2 text-[11px] text-[var(--text-secondary)]">
                            <select
                              value=""
                              onChange={(e) => {
                                if (e.target.value) handleApplyCatalogToRow(idx, e.target.value);
                              }}
                              className="px-2 py-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] text-[11px] max-w-xs"
                            >
                              <option value="">Rellenar esta fila con ítem del catálogo...</option>
                              {catalogItems.map(c => (
                                <option key={c.id} value={c.id}>
                                  {c.item_type === 'service' ? '[SRV]' : '[PRD]'} {c.name} (${Number(c.sale_price).toLocaleString('es-CO')})
                                </option>
                              ))}
                            </select>
                            {item.sku && (
                              <span className="badge badge-neutral font-mono tabular-nums text-[10px]">
                                SKU: {item.sku}
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Ajustes económicos y vigencia */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-[var(--border-subtle)]">
                  <div className="input-group !mb-0">
                    <label className="input-label">Tasa de IVA</label>
                    <select
                      value={taxRate}
                      onChange={(e) => setTaxRate(Number(e.target.value))}
                      className="input h-9 text-xs"
                    >
                      <option value={0.19}>19% (General)</option>
                      <option value={0.05}>5% (Especial)</option>
                      <option value={0.00}>0% (Exento / Sin IVA)</option>
                    </select>
                  </div>

                  <div className="input-group !mb-0">
                    <label className="input-label">Descuento Global ($ COP)</label>
                    <input
                      type="number"
                      min="0"
                      step="1000"
                      value={globalDiscount}
                      onChange={(e) => setGlobalDiscount(Number(e.target.value))}
                      className="input h-9 text-xs font-mono tabular-nums text-right"
                    />
                  </div>

                  {!editingQuoteId && (
                    <div className="input-group !mb-0">
                      <label className="input-label">Vigencia de la Oferta</label>
                      <select
                        value={validUntilDays}
                        onChange={(e) => setValidUntilDays(Number(e.target.value))}
                        className="input h-9 text-xs"
                      >
                        <option value={7}>7 días</option>
                        <option value={15}>15 días (Estándar)</option>
                        <option value={30}>30 días (1 mes)</option>
                        <option value={60}>60 días</option>
                      </select>
                    </div>
                  )}
                </div>

                {/* Términos y Notas */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="input-group !mb-0">
                    <label className="input-label">Condiciones Comerciales</label>
                    <textarea
                      rows={2}
                      value={terms}
                      onChange={(e) => setTerms(e.target.value)}
                      className="input !h-auto text-xs"
                    />
                  </div>
                  <div className="input-group !mb-0">
                    <label className="input-label">Notas Internas / Para el Cliente</label>
                    <textarea
                      rows={2}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Observaciones de negociación..."
                      className="input !h-auto text-xs"
                    />
                  </div>
                </div>

                {/* Resumen de Totales */}
                <div className="p-3.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl flex flex-col sm:flex-row justify-between sm:items-center gap-1.5">
                  <span className="text-xs font-mono tabular-nums text-[var(--text-secondary)]">
                    Subtotal: ${calcSubtotal.toLocaleString('es-CO')} · IVA: ${calcTax.toLocaleString('es-CO')}
                  </span>
                  <span className="text-base font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                    Total: ${calcTotal.toLocaleString('es-CO')} COP
                  </span>
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="btn btn-secondary"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={isSaving}
                  className="btn btn-primary"
                >
                  {isSaving ? 'Guardando...' : editingQuoteId ? 'Actualizar Cotización' : 'Crear Cotización'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ======================================================== */}
      {/* MODAL CONVERTIR A FACTURA ELECTRÓNICA DIAN              */}
      {/* ======================================================== */}
      {convertingQuote && (
        <div className="modal-overlay">
          <div className="modal max-w-lg">
            <div className="modal-header">
              <div className="flex items-center gap-2.5">
                <div className="icon-box icon-box-sm icon-box-brand">
                  <IconFileInvoice size={16} />
                </div>
                <h3 className="text-base font-bold text-[var(--text-primary)]">
                  Emisión de Factura DIAN
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setConvertingQuote(null)}
                className="btn btn-ghost btn-sm"
                aria-label="Cerrar modal"
              >
                <IconX size={18} />
              </button>
            </div>

            {convertResult ? (
              <>
                <div className="modal-body space-y-4 text-center">
                  <div className="icon-box icon-box-brand w-12 h-12 rounded-xl mx-auto">
                    <IconCheck size={24} />
                  </div>
                  <div>
                    <h4 className="text-base font-bold text-[var(--text-primary)]">Factura DIAN Emitida con Éxito</h4>
                    <p className="text-xs text-[var(--text-secondary)] mt-1">
                      Número oficial asignado:{' '}
                      <span className="font-mono tabular-nums font-semibold text-[var(--status-success-text)]">
                        {convertResult.invoice_number}
                      </span>
                    </p>
                    {convertResult.cufe && (
                      <p className="text-[11px] font-mono text-[var(--text-muted)] break-all mt-3 p-2.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-lg">
                        CUFE: {convertResult.cufe}
                      </p>
                    )}
                  </div>
                </div>
                <div className="modal-footer">
                  <button
                    type="button"
                    onClick={() => setConvertingQuote(null)}
                    className="btn btn-primary w-full"
                  >
                    Cerrar
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="modal-body space-y-4">
                  <p className="text-sm text-[var(--text-secondary)]">
                    ¿Deseas emitir formalmente la Factura Electrónica ante la DIAN para la cotización{' '}
                    <span className="font-semibold font-mono tabular-nums text-[var(--text-primary)]">
                      {convertingQuote.quote_number}
                    </span>?
                  </p>

                  <div className="p-3.5 bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl space-y-2 text-xs">
                    <div className="flex justify-between gap-2">
                      <span className="text-[var(--text-secondary)]">Cliente:</span>
                      <span className="font-semibold text-[var(--text-primary)]">{convertingQuote.contact_name || 'No especificado'}</span>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span className="text-[var(--text-secondary)]">Valor a facturar:</span>
                      <span className="font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                        ${Number(convertingQuote.total).toLocaleString('es-CO')} COP
                      </span>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span className="text-[var(--text-secondary)]">Proveedor Fiscal:</span>
                      <span className="badge badge-dian">Factus API V2 (DIAN)</span>
                    </div>
                  </div>
                </div>

                <div className="modal-footer">
                  <button
                    type="button"
                    onClick={() => setConvertingQuote(null)}
                    disabled={isConverting}
                    className="btn btn-secondary"
                  >
                    Cancelar
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmConvert}
                    disabled={isConverting}
                    className="btn btn-primary"
                  >
                    {isConverting ? (
                      <>
                        <div className="w-4 h-4 border-2 border-[var(--brand-on-primary)] border-t-transparent rounded-full animate-spin" />
                        <span>Emitiendo en DIAN...</span>
                      </>
                    ) : (
                      <>
                        <IconFileInvoice size={16} />
                        <span>Confirmar y Emitir DIAN</span>
                      </>
                    )}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* ======================================================== */}
      {/* MODAL CATÁLOGO / TARIFARIO DE SERVICIOS Y PRODUCTOS      */}
      {/* ======================================================== */}
      {isCatalogModalOpen && (
        <div className="modal-overlay">
          <div className="modal max-w-3xl">
            <div className="modal-header">
              <div className="flex items-center gap-2.5">
                <div className="icon-box icon-box-sm icon-box-brand">
                  <IconPackages size={16} />
                </div>
                <h2 className="text-base font-bold text-[var(--text-primary)]">
                  Catálogo / Tarifario de Servicios y Productos
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setIsCatalogModalOpen(false)}
                className="btn btn-ghost btn-sm"
                aria-label="Cerrar modal"
              >
                <IconX size={18} />
              </button>
            </div>

            <div className="modal-body space-y-5">
              {/* Formulario rápido para agregar al tarifario */}
              <form
                onSubmit={handleCreateCatalogItem}
                className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] space-y-3"
              >
                <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  Agregar Nuevo Servicio o Producto Reutilizable
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
                  <select
                    value={newCatalogItem.item_type}
                    onChange={(e) => {
                      const t = e.target.value as 'service' | 'product';
                      setNewCatalogItem({
                        ...newCatalogItem,
                        item_type: t,
                        unit_measure: t === 'service' ? 'servicio' : 'unidad',
                      });
                    }}
                    className="input h-9 text-xs"
                  >
                    <option value="service">Servicio / Póliza</option>
                    <option value="product">Producto</option>
                  </select>
                  <input
                    type="text"
                    required
                    placeholder="Nombre (Ej: Instalación Cámara IP)"
                    value={newCatalogItem.name}
                    onChange={(e) => setNewCatalogItem({ ...newCatalogItem, name: e.target.value })}
                    className="sm:col-span-2 input h-9 text-xs"
                  />
                  <input
                    type="number"
                    required
                    min={0}
                    step="1000"
                    placeholder="Tarifa ($ COP)"
                    value={newCatalogItem.sale_price}
                    onChange={(e) => setNewCatalogItem({ ...newCatalogItem, sale_price: Number(e.target.value) })}
                    className="input h-9 text-xs font-mono tabular-nums text-right"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
                  <input
                    type="text"
                    placeholder="Código / SKU (Opcional)"
                    value={newCatalogItem.sku}
                    onChange={(e) => setNewCatalogItem({ ...newCatalogItem, sku: e.target.value })}
                    className="input h-9 text-xs font-mono tabular-nums"
                  />
                  <input
                    type="text"
                    placeholder="Categoría (Ej: CCTV, Soporte)"
                    value={newCatalogItem.category}
                    onChange={(e) => setNewCatalogItem({ ...newCatalogItem, category: e.target.value })}
                    className="input h-9 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="Unidad (servicio, hora, mes)"
                    value={newCatalogItem.unit_measure}
                    onChange={(e) => setNewCatalogItem({ ...newCatalogItem, unit_measure: e.target.value })}
                    className="input h-9 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={catalogSaving}
                    className="btn btn-primary h-9 text-xs"
                  >
                    <IconPlus size={14} />
                    <span>{catalogSaving ? 'Guardando...' : 'Guardar en Tarifario'}</span>
                  </button>
                </div>
              </form>

              {/* Listado de ítems */}
              <div className="max-h-72 overflow-y-auto border border-[var(--border-subtle)] rounded-xl">
                {catalogItems.length === 0 ? (
                  <div className="p-8 text-center text-xs text-[var(--text-secondary)]">
                    Aún no hay servicios ni productos registrados en el tarifario.
                  </div>
                ) : (
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Código</th>
                        <th>Tipo</th>
                        <th>Nombre / Unidad</th>
                        <th className="text-right">Tarifa</th>
                        <th className="text-right">Quitar</th>
                      </tr>
                    </thead>
                    <tbody>
                      {catalogItems.map((c) => (
                        <tr key={c.id}>
                          <td className="font-mono tabular-nums font-semibold text-[var(--text-primary)]">{c.sku}</td>
                          <td>
                            <span className={`badge ${(c.item_type || 'product') === 'service' ? 'badge-neutral' : 'badge-info'}`}>
                              {(c.item_type || 'product') === 'service' ? 'Servicio' : 'Producto'}
                            </span>
                          </td>
                          <td className="font-medium text-[var(--text-primary)]">
                            {c.name}{' '}
                            <span className="text-[var(--text-muted)] text-xs">({c.unit_measure})</span>
                          </td>
                          <td className="text-right font-mono tabular-nums font-semibold text-[var(--text-primary)]">
                            ${Number(c.sale_price).toLocaleString('es-CO')}
                          </td>
                          <td className="text-right">
                            <button
                              type="button"
                              onClick={() => handleDeleteCatalogItem(c.id)}
                              className="btn btn-danger btn-sm px-1.5"
                              title="Desactivar del catálogo"
                            >
                              <IconTrash size={14} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
