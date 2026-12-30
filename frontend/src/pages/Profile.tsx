import { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../hooks/useTheme';
import { api } from '../services/api';
import { IconUser, IconMoon, IconSun, IconLock, IconPalette, IconShield, IconCheck, IconAlertCircle } from '@tabler/icons-react';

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
    </div>
  );
}
