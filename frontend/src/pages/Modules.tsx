import { useState, useEffect } from 'react';
import type { FormEvent } from 'react';
import {
  IconFileInvoice,
  IconFileText,
  IconReceipt2,
  IconPackages,
  IconShoppingCart,
  IconBrandWhatsapp,
  IconFlame,
  IconTrendingUp,
  IconCheck,
  IconAlertCircle,
  IconApps,
  IconSparkles,
  IconRefresh,
  IconSettings,
  IconX,
  IconCreditCard,
} from '@tabler/icons-react';
import { moduleService } from '../services/moduleService';
import { useAuth } from '../context/AuthContext';
import type { ModuleStatus, ModuleSettingValue } from '../types';

function isMlModule(mod: ModuleStatus): boolean {
  return mod.slug.startsWith('ml_') || mod.category === 'Inteligencia Artificial';
}

interface VerticalPackPreset {
  id: string;
  name: string;
  badge: string;
  description: string;
  targetModules: string[];
}

const VERTICAL_PACK_PRESETS: VerticalPackPreset[] = [
  {
    id: 'commercial_layer',
    name: 'Capa Comercial (Coexistencia)',
    badge: 'Siigo / Alegra / WO',
    description:
      'Conserva tu software contable actual. Activa WhatsApp + IA, Cotizaciones, Cartera Factus Pay y Puente Contador PUC.',
    targetModules: ['crm_whatsapp', 'quotes', 'accounting'],
  },
  {
    id: 'field_services_agency',
    name: 'Servicios Técnicos & Agencias',
    badge: 'Recomendado',
    description:
      'Ciclo completo sin ruido de bodega: WhatsApp + IA, Cotizaciones, Facturación DIAN, Centro Fiscal V2 y Contabilidad.',
    targetModules: ['crm_whatsapp', 'quotes', 'dian_invoicing', 'accounting'],
  },
  {
    id: 'wholesale_inventory',
    name: 'Distribuidora & Bodega B2B',
    badge: 'Suite Completa',
    description:
      'Operación comercial + fiscal + control de stock físico y compras a proveedores.',
    targetModules: ['crm_whatsapp', 'quotes', 'dian_invoicing', 'accounting', 'inventory', 'purchases'],
  },
];

export default function Modules() {
  const { updateEnabledModules } = useAuth();
  const [modules, setModules] = useState<ModuleStatus[]>([]);
  const [totalActive, setTotalActive] = useState<number>(0);
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [loading, setLoading] = useState<boolean>(true);
  const [togglingSlug, setTogglingSlug] = useState<string | null>(null);
  const [applyingPackId, setApplyingPackId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Configuración por módulo (module_settings)
  const [configuringModule, setConfiguringModule] = useState<ModuleStatus | null>(null);
  const [formSettings, setFormSettings] = useState<Record<string, ModuleSettingValue>>({});
  const [savingSettings, setSavingSettings] = useState<boolean>(false);

  const fetchModules = async () => {
    try {
      setLoading(true);
      const res = await moduleService.getModules();
      setModules(res.modules);
      setTotalActive(res.total_active);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'No se pudo cargar el catálogo de módulos.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchModules();
  }, []);

  useEffect(() => {
    if (!configuringModule) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setConfiguringModule(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [configuringModule]);

  const handleToggle = async (mod: ModuleStatus) => {
    setTogglingSlug(mod.slug);
    setFeedback(null);
    try {
      const res = await moduleService.toggleModule(mod.slug, !mod.is_enabled);
      setFeedback({ type: 'success', message: res.message });
      // Actualizar inmediatamente el AuthContext para que el Sidebar responda sin recargar
      updateEnabledModules(res.enabled_modules);
      await fetchModules();
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : 'Error al cambiar el estado del módulo.';
      setFeedback({ type: 'error', message: errMsg });
    } finally {
      setTogglingSlug(null);
    }
  };

  const handleOpenConfig = async (mod: ModuleStatus) => {
    setConfiguringModule(mod);
    setFormSettings({ ...(mod.settings || {}) });
    try {
      const res = await moduleService.getModuleSettings(mod.slug);
      setFormSettings(res.settings || {});
    } catch {
      // Usa settings precargados del catálogo si falla recarga puntual
    }
  };

  const handleSaveSettings = async (e: FormEvent) => {
    e.preventDefault();
    if (!configuringModule) return;
    setSavingSettings(true);
    setFeedback(null);
    try {
      const res = await moduleService.updateModuleSettings(configuringModule.slug, formSettings);
      setFeedback({ type: 'success', message: res.message });
      setConfiguringModule(null);
      await fetchModules();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error al guardar la configuración del módulo.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setSavingSettings(false);
    }
  };

  const handleApplyPack = async (pack: VerticalPackPreset) => {
    setApplyingPackId(pack.id);
    setFeedback(null);
    try {
      const targetSet = new Set(pack.targetModules);
      const currentMap = new Map(modules.map((m) => [m.slug, m.is_enabled]));

      const toEnable = modules
        .filter((m) => targetSet.has(m.slug) && !currentMap.get(m.slug))
        .sort((a, b) => a.dependencies.length - b.dependencies.length);

      const toDisable = modules
        .filter((m) => !targetSet.has(m.slug) && currentMap.get(m.slug))
        .sort((a, b) => b.dependencies.length - a.dependencies.length);

      let latestEnabled: string[] | null = null;
      for (const mod of toEnable) {
        const res = await moduleService.toggleModule(mod.slug, true);
        latestEnabled = res.enabled_modules;
      }
      for (const mod of toDisable) {
        const res = await moduleService.toggleModule(mod.slug, false);
        latestEnabled = res.enabled_modules;
      }

      if (latestEnabled) {
        updateEnabledModules(latestEnabled);
      }
      await fetchModules();
      setFeedback({
        type: 'success',
        message: `Perfil "${pack.name}" aplicado. Tu barra lateral ya muestra solo lo que tu equipo usa.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'No se pudo aplicar el paquete vertical.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setApplyingPackId(null);
    }
  };

  const setSettingVal = (key: string, value: ModuleSettingValue) => {
    setFormSettings((prev) => ({ ...prev, [key]: value }));
  };

  const getModuleIcon = (iconName: string) => {
    const props = { size: 22, className: 'shrink-0' };
    switch (iconName) {
      case 'IconFileInvoice':
        return <IconFileInvoice {...props} />;
      case 'IconFileText':
        return <IconFileText {...props} />;
      case 'IconReceipt2':
        return <IconReceipt2 {...props} />;
      case 'IconPackages':
        return <IconPackages {...props} />;
      case 'IconShoppingCart':
        return <IconShoppingCart {...props} />;
      case 'IconBrandWhatsapp':
        return <IconBrandWhatsapp {...props} />;
      case 'IconFlame':
        return <IconFlame {...props} />;
      case 'IconTrendingUp':
        return <IconTrendingUp {...props} />;
      default:
        return <IconApps {...props} />;
    }
  };

  const categories = ['all', ...Array.from(new Set(modules.map((m) => m.category)))];

  const filteredModules =
    selectedCategory === 'all'
      ? modules
      : modules.filter((m) => m.category === selectedCategory);

  const settingsEntries = Object.entries(formSettings);

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-12">
      {/* Header Banner */}
      <div className="bg-[var(--bg-surface)] border border-[var(--border-subtle)] rounded-xl p-6 sm:p-7">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="badge badge-success">
              <IconSparkles size={13} />
              <span>Personalización Visual sin Cobros Extra</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[var(--text-primary)]">
              Paquetes Verticales y Módulos
            </h1>
            <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
              Elige un perfil listo para tu tipo de empresa en 1 clic o ajusta manualmente cada interruptor para mantener tu espacio limpio y enfocado.
            </p>
          </div>

          <div className="flex items-center gap-4 bg-[var(--bg-canvas)] px-4 py-3.5 rounded-lg border border-[var(--border-subtle)] shrink-0">
            <div className="text-center px-3">
              <span className="block font-mono tabular-nums text-2xl font-bold text-[var(--brand-solid)]">
                {totalActive}
              </span>
              <span className="text-xs font-medium text-[var(--text-muted)]">Activas</span>
            </div>
            <div className="w-px h-8 bg-[var(--border-subtle)]" />
            <div className="text-center px-3">
              <span className="block font-mono tabular-nums text-2xl font-bold text-[var(--text-primary)]">
                {modules.length}
              </span>
              <span className="text-xs font-medium text-[var(--text-muted)]">Disponibles</span>
            </div>
          </div>
        </div>
      </div>

      {/* Alertas de Feedback */}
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
            <span className="font-medium text-[var(--text-primary)]">{feedback.message}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="btn btn-ghost btn-sm"
          >
            Cerrar
          </button>
        </div>
      )}

      {/* Paquetes Verticales (Configuración en 1 clic según perfil PyME) */}
      <section className="space-y-3">
        <div>
          <h2 className="text-[15px] font-semibold text-[var(--text-primary)]">
            Paquetes Verticales (Configuración rápida en 1 clic)
          </h2>
          <p className="text-xs text-[var(--text-muted)] mt-0.5">
            Personaliza el menú sin cobro &ldquo;taxímetro&rdquo; por módulo.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
          {VERTICAL_PACK_PRESETS.map((pack) => {
            const activeSlugs = new Set(modules.filter((m) => m.is_enabled).map((m) => m.slug));
            const isExactMatch =
              modules.length > 0 &&
              pack.targetModules.length === activeSlugs.size &&
              pack.targetModules.every((slug) => activeSlugs.has(slug));
            return (
              <div
                key={pack.id}
                className="card p-4 flex flex-col justify-between gap-3"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">
                      {pack.name}
                    </h3>
                    <span className={`badge text-[10.5px] ${isExactMatch ? 'badge-dian' : 'badge-neutral'}`}>
                      {isExactMatch ? 'Activo' : pack.badge}
                    </span>
                  </div>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    {pack.description}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={Boolean(applyingPackId) || isExactMatch}
                  onClick={() => handleApplyPack(pack)}
                  className={`btn btn-sm w-full ${isExactMatch ? 'btn-secondary' : 'btn-primary'}`}
                >
                  {applyingPackId === pack.id
                    ? 'Aplicando perfil...'
                    : isExactMatch
                    ? 'Perfil activo'
                    : 'Aplicar perfil'}
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* Filtros de Categoría */}
      <div className="segmented-control" role="tablist" aria-label="Categorías de módulos">
        {categories.map((cat) => {
          const count = cat === 'all' ? modules.length : modules.filter((m) => m.category === cat).length;
          const isActive = selectedCategory === cat;
          return (
            <button
              key={cat}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setSelectedCategory(cat)}
              className={`segmented-item ${isActive ? 'segmented-item-active' : ''}`}
            >
              <span>{cat === 'all' ? 'Todos los Módulos' : cat}</span>
              <span className="segmented-item-badge">{count}</span>
            </button>
          );
        })}
      </div>

      {/* Grid de Tarjetas de Módulos */}
      {loading ? (
        <div className="flex flex-col items-center justify-center py-20 text-[var(--text-secondary)] gap-3">
          <IconRefresh size={28} className="animate-spin text-[var(--brand-primary)]" />
          <p className="text-sm">Cargando herramientas...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredModules.map((mod) => {
            const isToggling = togglingSlug === mod.slug;
            const isMl = isMlModule(mod);

            const iconBoxClasses = mod.is_enabled
              ? isMl
                ? 'bg-[var(--ml-subtle)] text-[var(--ml-text)] border border-[var(--ml-border)]'
                : 'bg-[var(--brand-subtle)] text-[var(--status-success-text)] border border-[var(--brand-border)]'
              : 'bg-[var(--bg-subtle)] text-[var(--text-muted)] border border-[var(--border-subtle)]';

            return (
              <div
                key={mod.slug}
                className={`rounded-xl border p-5 flex flex-col justify-between transition-colors ${
                  mod.is_enabled
                    ? 'bg-[var(--bg-canvas)] border-[var(--border-strong)]'
                    : 'bg-[var(--bg-surface)] border-[var(--border-subtle)]'
                }`}
              >
                <div>
                  {/* Top Bar: Icono + Categoría + Estado */}
                  <div className="flex items-start justify-between gap-3 mb-3.5">
                    <div className={`p-2.5 rounded-lg ${iconBoxClasses}`}>
                      {getModuleIcon(mod.icon)}
                    </div>

                    <div className="flex items-center flex-wrap justify-end gap-1.5">
                      <span className={`badge ${isMl ? 'badge-ml' : 'badge-neutral'}`}>
                        {mod.category}
                      </span>
                      <span className={`badge ${mod.is_enabled ? 'badge-success' : 'badge-neutral'}`}>
                        {mod.is_enabled ? 'Activo' : 'Inactivo'}
                      </span>
                    </div>
                  </div>

                  {/* Nombre y Descripción */}
                  <h3 className="font-semibold text-base text-[var(--text-primary)] mb-1.5">
                    {mod.name}
                  </h3>
                  <p className="text-xs sm:text-sm text-[var(--text-secondary)] leading-relaxed mb-4">
                    {mod.description}
                  </p>
                </div>

                {/* Footer: Dependencias y Switch Toggle */}
                <div className="pt-4 border-t border-[var(--border-subtle)] space-y-3">
                  {mod.dependencies.length > 0 && (
                    <div className="px-2.5 py-2 rounded-md border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] text-[var(--status-warning-text)] text-xs flex items-center gap-1.5">
                      <IconAlertCircle size={14} className="shrink-0" />
                      <span>
                        Requiere:{' '}
                        <strong>
                          {mod.dependencies
                            .map((d) => modules.find((m) => m.slug === d)?.name || d)
                            .join(', ')}
                        </strong>
                      </span>
                    </div>
                  )}

                  <div className="flex items-center justify-between pt-0.5 gap-2">
                    <button
                      type="button"
                      onClick={() => handleOpenConfig(mod)}
                      className="btn btn-secondary btn-sm"
                      title={`Configurar ajustes de ${mod.name}`}
                    >
                      <IconSettings size={14} className="text-[var(--text-secondary)]" />
                      <span>Configurar</span>
                    </button>

                    <button
                      type="button"
                      role="switch"
                      aria-checked={mod.is_enabled}
                      onClick={() => handleToggle(mod)}
                      disabled={isToggling}
                      className={`toggle-switch ${mod.is_enabled ? 'toggle-switch-on' : ''}`}
                      aria-label={`Alternar ${mod.name}`}
                    >
                      <span className="toggle-switch-thumb" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Modal Configuración de Módulo (module_settings) */}
      {configuringModule && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setConfiguringModule(null);
            }
          }}
        >
          <div
            className="modal max-w-xl"
            role="dialog"
            aria-modal="true"
            aria-labelledby="module-config-title"
          >
            <div className="modal-header">
              <div className="flex items-center gap-3">
                <div
                  className={`p-2 rounded-lg border ${
                    isMlModule(configuringModule)
                      ? 'bg-[var(--ml-subtle)] text-[var(--ml-text)] border-[var(--ml-border)]'
                      : 'bg-[var(--brand-subtle)] text-[var(--status-success-text)] border-[var(--brand-border)]'
                  }`}
                >
                  {getModuleIcon(configuringModule.icon)}
                </div>
                <div>
                  <h2 id="module-config-title" className="text-base font-bold text-[var(--text-primary)]">
                    Configurar: {configuringModule.name}
                  </h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    Ajustes independientes por empresa guardados en{' '}
                    <span className="font-mono">module_settings</span>
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setConfiguringModule(null)}
                className="btn btn-ghost btn-sm"
                aria-label="Cerrar modal de configuración"
              >
                <IconX size={18} />
              </button>
            </div>

            <div className="modal-body">
              <form id="module-config-form" onSubmit={handleSaveSettings} className="space-y-4 text-sm">
                {configuringModule.slug === 'dian_invoicing' && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">Prefijo Autorizado DIAN</label>
                        <input
                          type="text"
                          className="input font-mono tabular-nums text-xs"
                          value={String(formSettings.prefix ?? 'SETT')}
                          onChange={(e) => setSettingVal('prefix', e.target.value.toUpperCase())}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">Resolución DIAN #</label>
                        <input
                          type="text"
                          className="input font-mono tabular-nums text-xs"
                          value={String(formSettings.resolution_number ?? '')}
                          onChange={(e) => setSettingVal('resolution_number', e.target.value)}
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">Rango Desde</label>
                        <input
                          type="number"
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.numbering_range_from ?? 1)}
                          onChange={(e) => setSettingVal('numbering_range_from', Number(e.target.value))}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">Rango Hasta</label>
                        <input
                          type="number"
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.numbering_range_to ?? 5000)}
                          onChange={(e) => setSettingVal('numbering_range_to', Number(e.target.value))}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">Ambiente Factus</label>
                        <select
                          className="input text-xs"
                          value={String(formSettings.environment ?? 'sandbox')}
                          onChange={(e) => setSettingVal('environment', e.target.value)}
                        >
                          <option value="sandbox">Sandbox (Pruebas)</option>
                          <option value="production">Producción DIAN</option>
                        </select>
                      </div>
                    </div>

                    {/* Sección Factus Pay */}
                    <div className="p-3.5 rounded-lg bg-[var(--bg-surface)] border border-[var(--border-subtle)] space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-[var(--text-primary)] font-semibold text-xs">
                          <IconCreditCard size={16} className="text-[var(--brand-primary)]" />
                          <span>Factus Pay — Pasarela y Links de Pago</span>
                        </div>
                        <label className="inline-flex items-center gap-2 text-xs text-[var(--text-secondary)] cursor-pointer">
                          <input
                            type="checkbox"
                            checked={Boolean(formSettings.factus_pay_enabled ?? true)}
                            onChange={(e) => setSettingVal('factus_pay_enabled', e.target.checked)}
                            className="accent-[var(--brand-solid)]"
                          />
                          <span>Habilitado</span>
                        </label>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="input-label block mb-1">Merchant / Comercio ID</label>
                          <input
                            type="text"
                            placeholder="Ej: fpay_merchant_..."
                            className="input font-mono text-xs"
                            value={String(formSettings.factus_pay_merchant_id ?? '')}
                            onChange={(e) => setSettingVal('factus_pay_merchant_id', e.target.value)}
                          />
                        </div>
                        <div>
                          <label className="input-label block mb-1">Método de Recaudo Preferido</label>
                          <select
                            className="input text-xs"
                            value={String(formSettings.default_payment_method ?? 'factus_pay')}
                            onChange={(e) => setSettingVal('default_payment_method', e.target.value)}
                          >
                            <option value="factus_pay">Factus Pay (Links / PSE / Tarjeta)</option>
                            <option value="transfer">Transferencia Bancaria</option>
                            <option value="cash">Efectivo / Caja</option>
                          </select>
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {configuringModule.slug === 'quotes' && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">Vigencia por Defecto (días)</label>
                        <input
                          type="number"
                          min={1}
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.default_validity_days ?? 15)}
                          onChange={(e) => setSettingVal('default_validity_days', Number(e.target.value))}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">IVA por Defecto</label>
                        <select
                          className="input text-xs"
                          value={Number(formSettings.default_tax_rate ?? 0.19)}
                          onChange={(e) => setSettingVal('default_tax_rate', Number(e.target.value))}
                        >
                          <option value={0.19}>19% (General)</option>
                          <option value={0.05}>5% (Especial)</option>
                          <option value={0}>0% (Exento)</option>
                        </select>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">NIT de la Empresa</label>
                        <input
                          type="text"
                          placeholder="900.123.456-7"
                          className="input font-mono tabular-nums text-xs"
                          value={String(formSettings.company_nit ?? '')}
                          onChange={(e) => setSettingVal('company_nit', e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">Teléfono Comercial</label>
                        <input
                          type="text"
                          placeholder="+57 300 000 0000"
                          className="input font-mono tabular-nums text-xs"
                          value={String(formSettings.company_phone ?? '')}
                          onChange={(e) => setSettingVal('company_phone', e.target.value)}
                        />
                      </div>
                    </div>
                    <div>
                      <label className="input-label block mb-1.5">Términos y Condiciones Predeterminados</label>
                      <textarea
                        rows={2}
                        className="input !h-auto py-2 text-xs"
                        value={String(formSettings.default_terms ?? '')}
                        onChange={(e) => setSettingVal('default_terms', e.target.value)}
                      />
                    </div>
                    <div>
                      <label className="input-label block mb-1.5">Información de Pago / Factus Pay</label>
                      <input
                        type="text"
                        className="input text-xs"
                        value={String(formSettings.bank_account_info ?? '')}
                        onChange={(e) => setSettingVal('bank_account_info', e.target.value)}
                      />
                    </div>
                  </div>
                )}

                {configuringModule.slug === 'accounting' && (
                  <div className="space-y-3">
                    <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(formSettings.auto_accounting_invoices ?? true)}
                        onChange={(e) => setSettingVal('auto_accounting_invoices', e.target.checked)}
                        className="accent-[var(--brand-solid)]"
                      />
                      <span>Registrar ingreso automáticamente al emitir Facturas DIAN</span>
                    </label>
                    <div>
                      <label className="input-label block mb-1.5">Régimen Tributario</label>
                      <select
                        className="input text-xs"
                        value={String(formSettings.fiscal_regime ?? 'responsable_iva')}
                        onChange={(e) => setSettingVal('fiscal_regime', e.target.value)}
                      >
                        <option value="responsable_iva">Responsable de IVA</option>
                        <option value="no_responsable">No Responsable de IVA</option>
                        <option value="regimen_simple">Régimen Simple (RST)</option>
                      </select>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">ReteFuente Serv. (%)</label>
                        <input
                          type="number"
                          step="0.1"
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.retefuente_services_pct ?? 4)}
                          onChange={(e) => setSettingVal('retefuente_services_pct', Number(e.target.value))}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">ReteFuente Prod. (%)</label>
                        <input
                          type="number"
                          step="0.1"
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.retefuente_products_pct ?? 2.5)}
                          onChange={(e) => setSettingVal('retefuente_products_pct', Number(e.target.value))}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">ReteICA (%)</label>
                        <input
                          type="number"
                          step="0.001"
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.reteica_pct ?? 0.966)}
                          onChange={(e) => setSettingVal('reteica_pct', Number(e.target.value))}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {configuringModule.slug === 'crm_whatsapp' && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="input-label block mb-1.5">Phone Number ID (Meta)</label>
                        <input
                          type="text"
                          placeholder="Ej: 109988776655443"
                          className="input font-mono text-xs"
                          value={String(formSettings.whatsapp_phone_number_id ?? '')}
                          onChange={(e) => setSettingVal('whatsapp_phone_number_id', e.target.value)}
                        />
                      </div>
                      <div>
                        <label className="input-label block mb-1.5">WABA ID (WhatsApp Business)</label>
                        <input
                          type="text"
                          placeholder="Ej: 204455667788990"
                          className="input font-mono text-xs"
                          value={String(formSettings.whatsapp_business_account_id ?? '')}
                          onChange={(e) =>
                            setSettingVal('whatsapp_business_account_id', e.target.value)
                          }
                        />
                      </div>
                    </div>
                    <div>
                      <label className="input-label block mb-1.5">
                        Access Token de Meta Cloud API
                      </label>
                      <input
                        type="password"
                        autoComplete="off"
                        placeholder="Dejar vacío para operar en Modo Sandbox seguro"
                        className="input font-mono text-xs"
                        value={String(formSettings.whatsapp_access_token ?? '')}
                        onChange={(e) => setSettingVal('whatsapp_access_token', e.target.value)}
                      />
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
                      <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.coexistence_enabled ?? true)}
                          onChange={(e) => setSettingVal('coexistence_enabled', e.target.checked)}
                          className="accent-[var(--brand-solid)]"
                        />
                        <span>Modo Coexistencia (pausar IA al responder humano)</span>
                      </label>
                      <div>
                        <label className="input-label block mb-1">Pausa automática (minutos)</label>
                        <input
                          type="number"
                          min={1}
                          max={1440}
                          className="input font-mono tabular-nums text-xs"
                          value={Number(formSettings.coexistence_pause_minutes ?? 30)}
                          onChange={(e) =>
                            setSettingVal('coexistence_pause_minutes', Number(e.target.value))
                          }
                        />
                      </div>
                    </div>
                    <div>
                      <label className="input-label block mb-1.5">
                        Cuota mensual IA externa (Gemini Flash-Lite — audios/fotos difíciles)
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={5000}
                        className="input font-mono tabular-nums text-xs"
                        value={Number(formSettings.ai_monthly_api_quota ?? 50)}
                        onChange={(e) =>
                          setSettingVal('ai_monthly_api_quota', Number(e.target.value))
                        }
                      />
                    </div>
                    <div className="flex flex-wrap gap-4">
                      <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.ai_ops_enabled ?? true)}
                          onChange={(e) => setSettingVal('ai_ops_enabled', e.target.checked)}
                          className="accent-[var(--brand-solid)]"
                        />
                        <span>IA Operativa (cotizar mensajes y leer comprobantes)</span>
                      </label>
                      <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(formSettings.auto_reply_enabled ?? true)}
                          onChange={(e) => setSettingVal('auto_reply_enabled', e.target.checked)}
                          className="accent-[var(--brand-solid)]"
                        />
                        <span>Auto-respuesta activa</span>
                      </label>
                    </div>
                    <div>
                      <label className="input-label block mb-1.5">Mensaje de bienvenida</label>
                      <textarea
                        rows={2}
                        className="input !h-auto py-2 text-xs"
                        value={String(formSettings.welcome_message ?? '')}
                        onChange={(e) => setSettingVal('welcome_message', e.target.value)}
                      />
                    </div>
                  </div>
                )}

                {configuringModule.slug !== 'dian_invoicing' &&
                  configuringModule.slug !== 'quotes' &&
                  configuringModule.slug !== 'accounting' &&
                  configuringModule.slug !== 'crm_whatsapp' && (
                    <div className="space-y-3">
                      {settingsEntries.length === 0 ? (
                        <p className="text-xs text-[var(--text-muted)] py-4 text-center border border-dashed border-[var(--border-subtle)] rounded-lg">
                          Este módulo no tiene parámetros configurables adicionales.
                        </p>
                      ) : (
                        settingsEntries.map(([key, val]) => (
                          <div key={key}>
                            {typeof val === 'boolean' ? (
                              <label className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer py-1">
                                <input
                                  type="checkbox"
                                  checked={val}
                                  onChange={(e) => setSettingVal(key, e.target.checked)}
                                  className="accent-[var(--brand-solid)]"
                                />
                                <span className="font-mono text-[var(--text-secondary)]">{key}</span>
                              </label>
                            ) : typeof val === 'number' ? (
                              <div>
                                <label className="input-label block mb-1.5 font-mono">{key}</label>
                                <input
                                  type="number"
                                  step="any"
                                  className="input font-mono tabular-nums text-xs"
                                  value={val}
                                  onChange={(e) => setSettingVal(key, Number(e.target.value))}
                                />
                              </div>
                            ) : (
                              <div>
                                <label className="input-label block mb-1.5 font-mono">{key}</label>
                                <input
                                  type="text"
                                  className="input text-xs"
                                  value={String(val ?? '')}
                                  onChange={(e) => setSettingVal(key, e.target.value)}
                                />
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}
              </form>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                onClick={() => setConfiguringModule(null)}
                className="btn btn-secondary"
              >
                Cancelar
              </button>
              <button
                type="submit"
                form="module-config-form"
                disabled={savingSettings}
                className="btn btn-primary"
              >
                {savingSettings ? 'Guardando...' : 'Guardar Configuración'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
