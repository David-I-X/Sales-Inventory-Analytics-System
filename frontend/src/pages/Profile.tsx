import { useAuth } from '../context/AuthContext';
import { useTheme } from '../hooks/useTheme';
import { IconUser, IconMoon, IconSun, IconLock, IconPalette, IconShield } from '@tabler/icons-react';

export default function Profile() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();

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
              <span className={`badge ${user.role === 'admin' ? 'badge-success' : 'badge-neutral'}`}>
                {user.role === 'admin' ? 'Administrador' : 'Visualizador'}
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
        <div className="card-body">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="font-medium text-sm text-primary">Contraseña & Tokens</p>
              <p className="text-xs text-secondary mt-0.5">Protegido con JWT, Rotación y Anti Brute-force</p>
            </div>
            <button 
              className="btn btn-secondary btn-sm flex items-center gap-1.5 shrink-0"
              onClick={() => alert('Para cambiar contraseña contacte al administrador o utilice el flujo de recuperación.')}
            >
              <IconLock size={15} />
              <span>Gestionar</span>
            </button>
          </div>
        </div>
      </div>
      </div>
    </div>
  );
}
