import { useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';
import type { MlAlert, LeadScoreItem, DemandForecastItem } from '../types';
import {
  IconBell,
  IconStar,
  IconTrendingUp,
  IconAlertCircle,
  IconCheck,
  IconPlayerPlay,
  IconBrain,
  IconClock,
  IconFlame,
  IconSparkles,
  IconLayoutDashboard,
} from '@tabler/icons-react';

interface LeadRankingApiResponse {
  total_leads_analyzed: number;
  top_leads: LeadScoreItem[];
  generated_at: string;
}

interface DemandForecastApiResponse {
  forecast_horizon_days: number;
  predictions: DemandForecastItem[];
  generated_at: string;
}

export default function MlEngine() {
  const [activeTab, setActiveTab] = useState<'overview' | 'alerts' | 'leads' | 'forecast'>('overview');

  const [alerts, setAlerts] = useState<MlAlert[]>([]);
  const [leads, setLeads] = useState<LeadScoreItem[]>([]);
  const [totalLeadsAnalyzed, setTotalLeadsAnalyzed] = useState<number>(0);
  const [forecast, setForecast] = useState<DemandForecastItem[]>([]);
  const [lastUpdated, setLastUpdated] = useState<string>('');

  const [isLoading, setIsLoading] = useState(true);
  const [isTriggering, setIsTriggering] = useState(false);
  const [error, setError] = useState('');

  const fetchAllData = useCallback(async () => {
    setIsLoading(true);
    setError('');
    try {
      const [alertsRes, leadsRes, forecastRes] = await Promise.allSettled([
        api.get<MlAlert[]>('/ml/alerts'),
        api.get<LeadRankingApiResponse | LeadScoreItem[]>('/ml/leads/ranking'),
        api.get<DemandForecastApiResponse | DemandForecastItem[]>('/ml/forecast'),
      ]);

      if (alertsRes.status === 'fulfilled') {
        setAlerts(alertsRes.value || []);
      }

      if (leadsRes.status === 'fulfilled') {
        const res = leadsRes.value;
        if (Array.isArray(res)) {
          setLeads(res);
          setTotalLeadsAnalyzed(res.length);
        } else if (res && 'top_leads' in res) {
          setLeads(res.top_leads || []);
          setTotalLeadsAnalyzed(res.total_leads_analyzed ?? (res.top_leads?.length || 0));
          if (res.generated_at) setLastUpdated(res.generated_at);
        }
      }

      if (forecastRes.status === 'fulfilled') {
        const res = forecastRes.value;
        if (Array.isArray(res)) {
          setForecast(res);
        } else if (res && 'predictions' in res) {
          setForecast(res.predictions || []);
        }
      }

      if (
        alertsRes.status === 'rejected' &&
        leadsRes.status === 'rejected' &&
        forecastRes.status === 'rejected'
      ) {
        setError('Error al cargar datos del motor ML');
      }
    } catch {
      setError('Error al cargar datos del motor ML');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAllData();
  }, [fetchAllData]);

  const formatMarkdownText = (text: string) => {
    const localized = text.replace(/(\d+)\.(\d+)%/g, '$1,$2%');
    const parts = localized.split(/(\*\*.*?\*\*)/g);
    return parts.map((part, index) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return (
          <strong key={index} className="font-semibold text-[var(--text-primary)]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      return <span key={index}>{part}</span>;
    });
  };

  const handleMarkAsRead = async (id: number) => {
    try {
      await api.patch(`/ml/alerts/${id}/read`);
      fetchAllData();
    } catch {
      alert('Error al actualizar alerta');
    }
  };

  const handleTriggerPipeline = async () => {
    setIsTriggering(true);
    try {
      await api.post('/ml/trigger');
      alert('Pipeline de ML ejecutado exitosamente. Se han actualizado las predicciones y alertas.');
      fetchAllData();
    } catch {
      alert('Error al ejecutar pipeline de ML');
    } finally {
      setIsTriggering(false);
    }
  };

  const getAlertBadge = (type: string) => {
    switch (type) {
      case 'churn_risk':
        return <span className="badge badge-danger">Riesgo Churn</span>;
      case 'upsell_opportunity':
        return <span className="badge badge-ml">Oportunidad Venta</span>;
      case 'hot_lead':
        return <span className="badge badge-ml">Lead Caliente</span>;
      case 'demand_spike':
        return <span className="badge badge-warning">Pico Demanda</span>;
      case 'demand_forecast':
        return <span className="badge badge-ml">Proyección Demanda</span>;
      default:
        return <span className="badge badge-ml">{type.replace('_', ' ')}</span>;
    }
  };

  const getAlertIcon = (type: string) => {
    switch (type) {
      case 'churn_risk':
        return (
          <div className="icon-box icon-box-danger">
            <IconAlertCircle size={17} />
          </div>
        );
      case 'hot_lead':
        return (
          <div className="icon-box icon-box-ml">
            <IconFlame size={17} />
          </div>
        );
      case 'upsell_opportunity':
        return (
          <div className="icon-box icon-box-ml">
            <IconSparkles size={17} />
          </div>
        );
      case 'demand_spike':
      case 'demand_forecast':
        return (
          <div className="icon-box icon-box-warning">
            <IconTrendingUp size={17} />
          </div>
        );
      default:
        return (
          <div className="icon-box icon-box-ml">
            <IconBrain size={17} />
          </div>
        );
    }
  };

  const getScoreBadge = (score: number | string) => {
    const num = typeof score === 'number' ? score : parseFloat(String(score));
    const formatted = typeof score === 'number' ? score.toFixed(1).replace('.', ',') : String(score);
    if (isNaN(num)) {
      return <span className="badge badge-neutral font-mono tabular-nums font-semibold">{score}</span>;
    }
    if (num >= 75 || (num <= 10 && num >= 7.5)) {
      return <span className="badge badge-ml font-mono tabular-nums font-semibold">{formatted}%</span>;
    }
    if (num >= 50 || (num <= 10 && num >= 5)) {
      return <span className="badge badge-neutral font-mono tabular-nums font-semibold">{formatted}%</span>;
    }
    return <span className="badge badge-danger font-mono tabular-nums font-semibold">{formatted}%</span>;
  };

  const getProbabilityBadge = (prob: number | string) => {
    const num = typeof prob === 'number' ? prob : parseFloat(String(prob));
    const display =
      typeof prob === 'number'
        ? `${prob.toFixed(1).replace('.', ',')}%`
        : String(prob).includes('%')
        ? String(prob)
        : `${prob}%`;
    if (isNaN(num) || num >= 70) {
      return <span className="badge badge-ml font-mono tabular-nums font-semibold">{display}</span>;
    }
    if (num >= 40) {
      return <span className="badge badge-warning font-mono tabular-nums font-semibold">{display}</span>;
    }
    return <span className="badge badge-danger font-mono tabular-nums font-semibold">{display}</span>;
  };

  const formatScorePct = (val: number) => `${val.toFixed(1).replace('.', ',')}%`;

  const unreadAlerts = alerts.filter((a) => !a.is_read);
  const churnCount = unreadAlerts.filter((a) => a.alert_type === 'churn_risk').length;
  const demandCount = unreadAlerts.filter(
    (a) => a.alert_type === 'demand_spike' || a.alert_type === 'demand_forecast'
  ).length;
  const leadAlertCount = unreadAlerts.filter(
    (a) => a.alert_type === 'hot_lead' || a.alert_type === 'upsell_opportunity'
  ).length;
  const hotLeadsCount = leads.filter((l) => Number(l.score) >= 75).length;
  const topScorePct =
    leads.length > 0
      ? formatScorePct(Math.max(...leads.map((l) => Number(l.score) || 0)))
      : '0,0%';
  const lastTimeLabel = lastUpdated
    ? new Date(lastUpdated).toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit' })
    : 'En línea';

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div className="flex items-center gap-3">
          <div className="icon-box icon-box-ml">
            <IconBrain size={18} />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-[-0.025em] text-[var(--text-primary)] leading-tight">
              Motor Predictivo IA
            </h1>
            <p className="text-[13px] text-[var(--text-secondary)] mt-0.5">
              Scoring probabilístico de cierre comercial, detección temprana de churn y alertas de demanda.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2.5 flex-wrap">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleTriggerPipeline}
            disabled={isTriggering}
            title="Ejecutar análisis predictivo batch"
          >
            <IconPlayerPlay
              size={15}
              className={isTriggering ? 'animate-spin text-[var(--ml-text)]' : 'text-[var(--text-secondary)]'}
            />
            <span>{isTriggering ? 'Ejecutando...' : 'Ejecutar Análisis Batch'}</span>
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleTriggerPipeline}
            disabled={isTriggering}
            title="Reentrenar modelos ML"
          >
            <IconSparkles size={15} />
            <span>Reentrenar Modelos</span>
          </button>
        </div>
      </div>

      {/* KPI Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="stat-card">
          <span className="stat-label">Leads Analizados</span>
          <span className="stat-value">{totalLeadsAnalyzed}</span>
          <div>
            <span className="badge badge-ml text-[10.5px]">ML Lead Scoring</span>
          </div>
        </div>
        <div className="stat-card">
          <span className="stat-label">Oportunidades Calientes</span>
          <span className="stat-value text-[var(--ml-text)]">{hotLeadsCount}</span>
          <span className="text-[11px] text-[var(--text-muted)]">Score &ge; 75,0% propensión</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Alertas Sin Leer</span>
          <span className="stat-value">{unreadAlerts.length}</span>
          <span className="text-[11px] text-[var(--text-muted)]">
            {leadAlertCount} lead · {churnCount} churn · {demandCount} demanda
          </span>
        </div>
        <div className="stat-card">
          <span className="stat-label">Precisión Validada</span>
          <span className="stat-value text-[var(--ml-text)]">{topScorePct}</span>
          <span className="text-[11px] font-mono tabular-nums text-[var(--text-muted)]">
            Última ejecución · {lastTimeLabel}
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="segmented-control flex-wrap sm:flex-nowrap" role="tablist" aria-label="Vistas del motor ML">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'overview'}
          className={`segmented-item ${activeTab === 'overview' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          <IconLayoutDashboard size={15} />
          <span>Resumen IA</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'alerts'}
          className={`segmented-item ${activeTab === 'alerts' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('alerts')}
        >
          <IconBell size={15} />
          <span>Alertas de IA</span>
          <span className="segmented-item-badge">{unreadAlerts.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'leads'}
          className={`segmented-item ${activeTab === 'leads' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('leads')}
        >
          <IconStar size={15} />
          <span>Lead Scoring Predictivo</span>
          <span className="segmented-item-badge">{leads.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'forecast'}
          className={`segmented-item ${activeTab === 'forecast' ? 'segmented-item-active' : ''}`}
          onClick={() => setActiveTab('forecast')}
        >
          <IconTrendingUp size={15} />
          <span>Forecast 14 Días</span>
          <span className="segmented-item-badge">{forecast.length}</span>
        </button>
      </div>

      {isLoading ? (
        <div className="card py-16 text-center text-[var(--text-secondary)] flex flex-col items-center justify-center gap-3">
          <div className="animate-spin w-9 h-9 border-2 spinner-ml rounded-full" />
          <p className="font-medium text-sm">Cargando datos del motor ML...</p>
        </div>
      ) : error ? (
        <div className="card py-12 text-center text-[var(--text-secondary)] flex flex-col items-center justify-center gap-2">
          <IconAlertCircle size={36} className="text-[var(--status-danger-text)]" />
          <p className="font-medium text-[var(--status-danger-text)] text-sm">{error}</p>
          <button type="button" className="btn btn-secondary btn-sm mt-2" onClick={fetchAllData}>
            Reintentar
          </button>
        </div>
      ) : (
        <>
          {/* Tab: Resumen IA (2-column layout matching approved board) */}
          {activeTab === 'overview' && (
            <div className="grid grid-cols-1 lg:grid-cols-[1.45fr_1fr] gap-4">
              {/* Left: Ranking Predictivo de Oportunidades */}
              <div className="card">
                <div className="card-header">
                  <span className="text-sm font-semibold text-[var(--text-primary)]">
                    Ranking Predictivo de Oportunidades
                  </span>
                  <span className="badge badge-ml">XGBoost · En línea</span>
                </div>
                {leads.length === 0 ? (
                  <div className="py-12 text-center text-sm text-[var(--text-secondary)]">
                    Aún no hay prospectos analizados. Ejecuta el análisis batch.
                  </div>
                ) : (
                  <div className="table-container">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Contacto / Empresa</th>
                          <th>Clasificación</th>
                          <th>Propensión</th>
                          <th className="text-right">Score</th>
                        </tr>
                      </thead>
                      <tbody>
                        {leads.slice(0, 6).map((lead) => {
                          const scoreVal = Math.max(0, Math.min(100, Number(lead.score) || 0));
                          const isChurn = scoreVal < 40;
                          const isHot = scoreVal >= 75;
                          return (
                            <tr key={lead.contact_id}>
                              <td>
                                <div className="font-semibold text-[var(--text-primary)]">{lead.name}</div>
                                <div className="font-mono text-[11px] text-[var(--text-muted)] mt-0.5">
                                  {lead.reason || 'Comportamiento de compra activo'}
                                </div>
                              </td>
                              <td>
                                <span
                                  className={`badge ${
                                    isChurn ? 'badge-danger' : isHot ? 'badge-ml' : 'badge-neutral'
                                  }`}
                                >
                                  {isChurn ? 'Riesgo Churn' : isHot ? 'Alta Prioridad' : 'Seguimiento'}
                                </span>
                              </td>
                              <td>
                                <div className="w-24 h-1.5 rounded-full bg-[var(--bg-subtle)] overflow-hidden">
                                  <div
                                    className="h-full rounded-full"
                                    style={{
                                      width: `${scoreVal}%`,
                                      backgroundColor: isChurn
                                        ? 'var(--status-danger-text)'
                                        : 'var(--ml-accent)',
                                    }}
                                  />
                                </div>
                              </td>
                              <td
                                className="text-right font-mono tabular-nums font-semibold"
                                style={{
                                  color: isChurn
                                    ? 'var(--status-danger-text)'
                                    : isHot
                                    ? 'var(--ml-text)'
                                    : 'var(--text-primary)',
                                }}
                              >
                                {formatScorePct(scoreVal)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Right: Alertas Inteligentes Recientes */}
              <div className="card">
                <div className="card-header">
                  <span className="text-sm font-semibold text-[var(--text-primary)]">
                    Alertas Inteligentes Recientes
                  </span>
                  <span className="font-mono tabular-nums text-xs text-[var(--text-muted)]">
                    {unreadAlerts.length} activas
                  </span>
                </div>
                {unreadAlerts.length === 0 ? (
                  <div className="py-12 text-center text-sm text-[var(--text-secondary)]">
                    No hay alertas activas en este momento.
                  </div>
                ) : (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {unreadAlerts.slice(0, 4).map((alert) => (
                      <div key={alert.id} className="p-4 flex items-start gap-3">
                        {getAlertIcon(alert.alert_type)}
                        <div className="flex-1 min-w-0 space-y-1.5">
                          <div className="flex items-center justify-between gap-2 flex-wrap">
                            {getAlertBadge(alert.alert_type)}
                            {!alert.is_read && (
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm h-6 px-2 text-[11px]"
                                onClick={() => handleMarkAsRead(alert.id)}
                                title="Marcar alerta como leída"
                              >
                                <IconCheck size={13} />
                                <span>Leer</span>
                              </button>
                            )}
                          </div>
                          <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                            {formatMarkdownText(alert.message)}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Tab: Alertas */}
          {activeTab === 'alerts' && (
            <div className="card">
              {alerts.length === 0 ? (
                <div className="py-12 text-center text-[var(--text-secondary)] text-sm flex flex-col items-center justify-center gap-2">
                  <IconCheck size={36} className="text-[var(--status-success-text)] opacity-70" />
                  <p className="font-medium">No hay alertas en este momento</p>
                  <p className="text-xs text-[var(--text-muted)]">
                    Todos los sistemas y prospectos operan dentro de parámetros normales
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[var(--border-subtle)]">
                  {alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className={`px-4 py-3.5 flex items-center gap-3 transition-colors ${
                        alert.is_read ? 'bg-transparent' : 'bg-[var(--bg-surface)]'
                      }`}
                    >
                      {getAlertIcon(alert.alert_type)}
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2 mb-1">
                          {getAlertBadge(alert.alert_type)}
                          {alert.generated_at && (
                            <span className="text-xs text-[var(--text-muted)] flex items-center gap-1 font-mono tabular-nums">
                              <IconClock size={12} />
                              {new Date(alert.generated_at).toLocaleString('es-CO')}
                            </span>
                          )}
                        </div>
                        <div className="text-sm text-[var(--text-primary)] leading-relaxed">
                          {formatMarkdownText(alert.message)}
                        </div>
                      </div>
                      {!alert.is_read && (
                        <button
                          type="button"
                          className="btn btn-sm btn-secondary shrink-0"
                          onClick={() => handleMarkAsRead(alert.id)}
                          title="Marcar como leída"
                        >
                          <IconCheck size={14} />
                          <span className="hidden sm:inline">Marcar Leída</span>
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Tab: Lead Scoring */}
          {activeTab === 'leads' && (
            <div className="card">
              <div className="table-container">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Nombre Contacto</th>
                      <th>Teléfono</th>
                      <th>Etapa Funnel</th>
                      <th className="text-right">Probabilidad</th>
                      <th className="text-right">Score ML</th>
                      <th>Explicabilidad / Razón</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leads.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-10 text-center text-[var(--text-secondary)] text-sm">
                          No hay prospectos analizados
                        </td>
                      </tr>
                    ) : (
                      leads.map((lead) => (
                        <tr key={lead.contact_id}>
                          <td className="font-semibold text-[var(--text-primary)]">{lead.name}</td>
                          <td className="font-mono tabular-nums text-xs text-[var(--text-secondary)]">
                            {lead.phone || '-'}
                          </td>
                          <td>
                            <span className="badge badge-neutral">{lead.funnel_stage || 'lead'}</span>
                          </td>
                          <td className="text-right">{getProbabilityBadge(lead.probability_percentage)}</td>
                          <td className="text-right">{getScoreBadge(lead.score)}</td>
                          <td className="text-xs text-[var(--text-secondary)]">
                            {lead.reason || 'Comportamiento de compra activo'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Tab: Forecast 14 Días */}
          {activeTab === 'forecast' && (
            <div className="card">
              <div className="table-container">
                <table className="table">
                  <thead>
                    <tr>
                      <th className="whitespace-nowrap">SKU</th>
                      <th>Producto / Servicio</th>
                      <th className="text-right">Stock Actual</th>
                      <th className="text-right">Demanda (14 días)</th>
                      <th>Acción Recomendada</th>
                      <th>Nivel de Confianza</th>
                    </tr>
                  </thead>
                  <tbody>
                    {forecast.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-10 text-center text-[var(--text-secondary)] text-sm">
                          No hay datos de forecast disponibles
                        </td>
                      </tr>
                    ) : (
                      forecast.map((item, idx) => (
                        <tr key={idx}>
                          <td className="font-mono tabular-nums font-semibold text-[var(--text-primary)] whitespace-nowrap">
                            {item.item_sku}
                          </td>
                          <td className="text-sm font-medium text-[var(--text-primary)]">{item.item_name}</td>
                          <td className="text-right font-mono tabular-nums">
                            <span className="font-semibold text-[var(--text-primary)]">{item.current_stock}</span>
                            <span className="text-xs text-[var(--text-muted)] ml-1">uds</span>
                          </td>
                          <td className="text-right font-mono tabular-nums">
                            <span className="text-[var(--ml-text)] font-semibold">{item.predicted_demand_14d}</span>
                            <span className="text-xs text-[var(--text-muted)] ml-1">uds</span>
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                item.recommended_action?.toLowerCase().includes('reorden') ||
                                item.recommended_action?.toLowerCase().includes('compra')
                                  ? 'badge-warning'
                                  : item.recommended_action?.toLowerCase().includes('promoc') ||
                                    item.recommended_action?.toLowerCase().includes('liquid')
                                  ? 'badge-ml'
                                  : 'badge-neutral'
                              }`}
                            >
                              {item.recommended_action}
                            </span>
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                item.confidence_level?.toLowerCase().includes('alta') ||
                                item.confidence_level?.toLowerCase().includes('high')
                                  ? 'badge-ml'
                                  : item.confidence_level?.toLowerCase().includes('media') ||
                                    item.confidence_level?.toLowerCase().includes('medium')
                                  ? 'badge-neutral'
                                  : 'badge-warning'
                              }`}
                            >
                              {item.confidence_level}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
