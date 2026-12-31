import { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../hooks/useTheme';
import { api } from '../services/api';
import {
  IconUser,
  IconMoon,
  IconSun,
  IconLock,
  IconPalette,
  IconShield,
  IconCheck,
  IconAlertCircle,
  IconKey,
  IconCopy,
  IconTrash,
  IconPlus,
  IconPlugConnected,
} from '@tabler/icons-react';

interface ApiKeyListItem {
  id: number;
  label: string;
  key_preview: string;
  is_active: boolean;
  created_at: string;
}

interface ApiKeyCreatedResponse {
  id?: number;
  key: string;
  label: string;
  created_at?: string;
}

export default function Profile() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [showPwdForm, setShowPwdForm] = useState(false);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [pwdSaving, setPwdSaving] = useState(false);
  const [pwdError, setPwdError] = useState('');
  const [pwdSuccess, setPwdSuccess] = useState('');

  // API & MCP Keys (solo admin)
  const [apiKeys, setApiKeys] = useState<ApiKeyListItem[]>([]);
  const [keysLoading, setKeysLoading] = useState(false);
  const [newKeyLabel, setNewKeyLabel] = useState('');
  const [creatingKey, setCreatingKey] = useState(false);
  const [revokingId, setRevokingId] = useState<number | null>(null);
  const [createdKey, setCreatedKey] = useState<ApiKeyCreatedResponse | null>(null);
  const [keysError, setKeysError] = useState('');
  const [copiedField, setCopiedField] = useState<string>('');

  const isAdmin = user?.role === 'admin';
  const mcpEndpoint =
    typeof window !== 'undefined' ? `${window.location.origin}/mcp` : 'https://vertical-co.duckdns.org/mcp';

  const loadApiKeys = async () => {
    if (!isAdmin) return;
    setKeysLoading(true);
    setKeysError('');
    try {
      const data = await api.get<ApiKeyListItem[]>('/tenants/me/api-keys');
      setApiKeys(Array.isArray(data) ? data : []);
    } catch (err: unknown) {
      setKeysError(err instanceof Error ? err.message : 'No fue posible cargar las API Keys.');
    } finally {
      setKeysLoading(false);
    }
  };

  useEffect(() => {
    if (isAdmin) {
      void loadApiKeys();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin]);

  const handleCreateApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingKey(true);
    setKeysError('');
    try {
      const res = await api.post<ApiKeyCreatedResponse>('/tenants/me/api-keys', {
        label: newKeyLabel.trim() || 'Integración MCP / API',
      });
      setCreatedKey(res);
      setNewKeyLabel('');
      await loadApiKeys();
    } catch (err: unknown) {
      setKeysError(err instanceof Error ? err.message : 'No fue posible generar la API Key.');
    } finally {
      setCreatingKey(false);
    }
  };

  const handleRevokeApiKey = async (keyId: number) => {
    setRevokingId(keyId);
    setKeysError('');
    try {
      await api.delete(`/tenants/me/api-keys/${keyId}`);
      await loadApiKeys();
    } catch (err: unknown) {
      setKeysError(err instanceof Error ? err.message : 'No fue posible revocar la API Key.');
    } finally {
      setRevokingId(null);
    }
  };

  const copyText = async (value: string, field: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
      setTimeout(() => setCopiedField((prev) => (prev === field ? '' : prev)), 2000);
    } catch {
      setKeysError('No se pudo copiar al portapapeles.');
    }
  };

  const buildMcpConfigSnippet = (tokenValue: string) =>
    JSON.stringify(
      {
        mcpServers: {
          vertical: {
            url: mcpEndpoint,
            headers: {
              Authorization: `Bearer ${tokenValue}`,
            },
          },
        },
      },
      null,
      2
    );

  const formatDateCO = (iso?: string) => {
    if (!iso) return '—';
    const dt = new Date(iso);
    if (Number.isNaN(dt.getTime())) return '—';
    const dd = String(dt.getDate()).padStart(2, '0');
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const yyyy = dt.getFullYear();
    return `${dd}/${mm}/${yyyy}`;
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdError('');
    setPwdSuccess('');
    if (newPassword.length < 8) {
      setPwdError('La nueva contraseña debe tener al menos 8 caracteres.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdError('Las contraseñas nuevas no coinciden.');
      return;
    }
    setPwdSaving(true);
    try {
      const res = await api.post<{ message: string }>('/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setPwdSuccess(res.message);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setShowPwdForm(false);
    } catch (err: unknown) {
      setPwdError(err instanceof Error ? err.message : 'No fue posible cambiar la contraseña.');
    } finally {
      setPwdSaving(false);
    }
  };

  const getInitials = (name?: string) => {
    if (!name) return 'U';
    const parts = name.trim().split(/\s+/);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    }
    return parts[0].slice(0, 2).toUpperCase();
  };

  if (!user) return null;

  return (
    <div className="max-w-4xl space-y-6">
      {/* Page Header */}
      <div className="flex items-center gap-3">
        <div className="icon-box">
          <IconUser size={18} />
        </div>
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">Mi Perfil</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Información de usuario, organización y preferencias del sistema
          </p>
        </div>
      </div>

      {/* User Information Card */}
      <div className="card">
        <div className="card-header">
          <div className="flex items-center gap-2">
            <div className="icon-box icon-box-sm">
              <IconUser size={16} />
            </div>
            <h3 className="text-sm font-semibold text-primary">Información de la Cuenta</h3>
          </div>
        </div>
        <div className="card-body space-y-6">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 rounded-xl bg-[var(--bg-subtle)] border border-[var(--border-strong)] text-[var(--text-primary)] flex items-center justify-center font-bold text-xl shrink-0">
              {getInitials(user.full_name)}
            </div>
            <div className="min-w-0 flex-1">
              <h2 className="text-lg font-bold text-primary truncate">{user.full_name || 'Usuario'}</h2>
              <p className="text-sm text-secondary truncate">{user.email}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-4 border-t border-[var(--border-subtle)]">
            <div>
              <span className="text-xs font-medium uppercase tracking-wider text-secondary block mb-1">
                Rol Asignado
              </span>
              <span className={`badge ${user.role === 'admin' ? 'badge-success' : user.role === 'accountant' ? 'badge-info' : 'badge-neutral'}`}>
                {user.role === 'admin'
                  ? 'Administrador'
                  : user.role === 'accountant'
                  ? 'Contador (Gratis)'
                  : user.role === 'operator'
                  ? 'Operador'
                  : 'Visualizador'}
              </span>
            </div>

            <div>
              <span className="text-xs font-medium uppercase tracking-wider text-secondary block mb-1">
                Inquilino / Tenant
              </span>
              <span className="font-medium text-sm text-[var(--text-primary)]">
                {user.tenant_name || <span className="font-mono tabular-nums">Tenant #{user.tenant_id}</span>}
              </span>
            </div>

            <div>
              <span className="text-xs font-medium uppercase tracking-wider text-secondary block mb-1">
                Estado
              </span>
              <span className="badge badge-success">Activo</span>
            </div>

            <div>
              <span className="text-xs font-medium uppercase tracking-wider text-secondary block mb-1">
                Fecha de Registro
              </span>
              <span className="text-sm font-mono tabular-nums text-[var(--text-primary)]">
                {user.created_at
                  ? new Date(user.created_at).toLocaleDateString('es-CO', {
                      day: '2-digit',
                      month: '2-digit',
                      year: 'numeric',
                    })
                  : '-'}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* UI Preferences Card */}
      <div className="card">
        <div className="card-header">
          <div className="flex items-center gap-2">
            <div className="icon-box icon-box-sm">
              <IconPalette size={16} />
            </div>
            <h3 className="text-sm font-semibold text-primary">Preferencias de Interfaz</h3>
          </div>
        </div>
        <div className="card-body">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="font-medium text-sm text-primary">Tema Visual</p>
              <p className="text-xs text-secondary mt-0.5">Alterna entre Modo Claro y Modo Oscuro</p>
            </div>
            <button className="btn btn-secondary btn-sm flex items-center gap-1.5 shrink-0" onClick={toggleTheme}>
              {theme === 'light' ? (
                <>
                  <IconMoon size={16} />
                  <span>Modo Oscuro</span>
                </>
              ) : (
                <>
                  <IconSun size={16} />
                  <span>Modo Claro</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Security Card */}
      <div className="card">
        <div className="card-header">
          <div className="flex items-center gap-2">
            <div className="icon-box icon-box-sm">
              <IconShield size={16} />
            </div>
            <h3 className="text-sm font-semibold text-primary">Seguridad</h3>
          </div>
        </div>
        <div className="card-body space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="font-medium text-sm text-primary">Contraseña &amp; Tokens</p>
              <p className="text-xs text-secondary mt-0.5">Protegido con JWT, Rotación y Anti Brute-force</p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm flex items-center gap-1.5 shrink-0"
              onClick={() => {
                setShowPwdForm((v) => !v);
                setPwdError('');
              }}
            >
              <IconLock size={15} />
              <span>{showPwdForm ? 'Cerrar' : 'Cambiar clave'}</span>
            </button>
          </div>

          {pwdSuccess && (
            <div className="alert-banner alert-banner-success text-xs flex items-center gap-2">
              <IconCheck size={15} className="shrink-0" />
              <span>{pwdSuccess}</span>
            </div>
          )}
          {pwdError && (
            <div className="alert-banner alert-banner-danger text-xs flex items-center gap-2">
              <IconAlertCircle size={15} className="shrink-0" />
              <span>{pwdError}</span>
            </div>
          )}

          {showPwdForm && (
            <form onSubmit={handleChangePassword} className="space-y-3 pt-2 border-t border-[var(--border-subtle)]">
              <div className="input-group !mb-0">
                <label className="input-label">Contraseña actual</label>
                <input
                  type="password"
                  required
                  className="input h-9 text-sm"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
              </div>
              <div className="input-group !mb-0">
                <label className="input-label">Nueva contraseña (mín. 8 caracteres)</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  className="input h-9 text-sm"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
              </div>
              <div className="input-group !mb-0">
                <label className="input-label">Confirmar nueva contraseña</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  className="input h-9 text-sm"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </div>
              <button type="submit" className="btn btn-primary btn-sm w-full" disabled={pwdSaving}>
                {pwdSaving ? 'Actualizando...' : 'Guardar nueva contraseña'}
              </button>
            </form>
          )}
        </div>
      </div>
      </div>

      {/* API & MCP Integration Card (solo administradores) */}
      {isAdmin && (
        <div className="card">
          <div className="card-header flex-wrap gap-2">
            <div className="flex items-center gap-2">
              <div className="icon-box icon-box-sm">
                <IconPlugConnected size={16} />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-primary">Integración API &amp; MCP</h3>
                <p className="text-[11.5px] text-[var(--text-muted)]">
                  Conecta Claude, Cursor, ChatGPT o n8n a tu empresa usando el estándar nativo MCP.
                </p>
              </div>
            </div>
            <span className="badge badge-neutral font-mono tabular-nums text-[11px]">
              {mcpEndpoint}
            </span>
          </div>

          <div className="card-body space-y-5">
            {keysError && (
              <div className="alert-banner alert-banner-danger text-xs flex items-center gap-2">
                <IconAlertCircle size={15} className="shrink-0" />
                <span>{keysError}</span>
              </div>
            )}

            {/* Generar nueva llave */}
            <form onSubmit={handleCreateApiKey} className="flex flex-col sm:flex-row gap-2.5">
              <input
                type="text"
                className="input h-9 text-sm flex-1"
                placeholder="Etiqueta (ej. Agente Claude, Cursor o n8n)"
                maxLength={80}
                value={newKeyLabel}
                onChange={(e) => setNewKeyLabel(e.target.value)}
              />
              <button type="submit" className="btn btn-primary btn-sm h-9 shrink-0" disabled={creatingKey}>
                <IconPlus size={15} />
                <span>{creatingKey ? 'Generando...' : 'Generar API Key'}</span>
              </button>
            </form>

            {/* Llave recién creada (se muestra una sola vez) */}
            {createdKey && (
              <div className="p-3.5 rounded-lg border border-[var(--status-success-border)] bg-[var(--status-success-bg)] space-y-2.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2 text-xs font-semibold" style={{ color: 'var(--status-success-text)' }}>
                    <IconKey size={15} />
                    <span>Llave creada ({createdKey.label}) — cópiala ahora, no volverá a mostrarse</span>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => void copyText(createdKey.key, 'raw_key')}
                  >
                    <IconCopy size={13} />
                    <span>{copiedField === 'raw_key' ? 'Copiada' : 'Copiar llave'}</span>
                  </button>
                </div>
                <div className="font-mono tabular-nums text-xs px-3 py-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-primary)] break-all">
                  {createdKey.key}
                </div>
              </div>
            )}

            {/* Snippet mcp.json listo en 1 clic */}
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[var(--text-secondary)]">
                  Configuración lista para clientes MCP (Streamable HTTP)
                </span>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() =>
                    void copyText(
                      buildMcpConfigSnippet(createdKey?.key || '<TU_API_KEY>'),
                      'mcp_json'
                    )
                  }
                >
                  <IconCopy size={13} />
                  <span>{copiedField === 'mcp_json' ? 'Copiada' : 'Copiar config MCP'}</span>
                </button>
              </div>
              <pre className="font-mono tabular-nums text-[11.5px] leading-relaxed p-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-primary)] overflow-x-auto">
                {buildMcpConfigSnippet(createdKey?.key || '<TU_API_KEY>')}
              </pre>
            </div>

            {/* Lista de API Keys */}
            <div className="border-t border-[var(--border-subtle)] pt-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[var(--text-secondary)]">
                  API Keys registradas
                </span>
                <span className="text-[11px] font-mono tabular-nums text-[var(--text-muted)]">
                  {apiKeys.filter((k) => k.is_active).length} activas
                </span>
              </div>

              {keysLoading ? (
                <p className="text-xs text-[var(--text-muted)] py-2">Cargando llaves...</p>
              ) : apiKeys.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)] py-2">
                  Aún no has creado API Keys para conectar agentes externos o integraciones.
                </p>
              ) : (
                <div className="divide-y divide-[var(--border-subtle)] border border-[var(--border-subtle)] rounded-lg overflow-hidden">
                  {apiKeys.map((k) => (
                    <div
                      key={k.id}
                      className="px-3.5 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 bg-[var(--bg-canvas)]"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-semibold text-[var(--text-primary)]">
                            {k.label}
                          </span>
                          <span className={`badge ${k.is_active ? 'badge-success' : 'badge-neutral'}`}>
                            {k.is_active ? 'Activa' : 'Revocada'}
                          </span>
                        </div>
                        <div className="text-[11.5px] font-mono tabular-nums text-[var(--text-muted)] mt-0.5">
                          {k.key_preview} · Creada {formatDateCO(k.created_at)}
                        </div>
                      </div>

                      {k.is_active && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm shrink-0 hover:!text-[var(--status-danger-text)]"
                          disabled={revokingId === k.id}
                          onClick={() => void handleRevokeApiKey(k.id)}
                        >
                          <IconTrash size={13} />
                          <span>{revokingId === k.id ? 'Revocando...' : 'Revocar'}</span>
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
