import React from 'react';
import { Link } from 'react-router-dom';
import { IconMenu2, IconMoon, IconSun } from '@tabler/icons-react';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../hooks/useTheme';
import { BrandLogo } from '../brand/BrandLogo';

interface HeaderProps {
  title: string;
  onOpenMobileMenu?: () => void;
}

export const Header: React.FC<HeaderProps> = ({ title, onOpenMobileMenu }) => {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const getInitials = (name: string = '') => {
    return name
      .split(' ')
      .filter(Boolean)
      .map((n) => n[0])
      .join('')
      .toUpperCase()
      .substring(0, 2);
  };

  return (
    <header className="header">
      <div className="flex items-center gap-3 min-w-0">
        {onOpenMobileMenu && (
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="btn-ghost p-1.5 rounded-md md:hidden"
            aria-label="Abrir navegación"
          >
            <IconMenu2 size={20} />
          </button>
        )}

        <Link to="/" className="md:hidden shrink-0" style={{ color: 'var(--text-primary)' }}>
          <BrandLogo variant="full" size="sm" />
        </Link>

        <div className="hidden md:flex items-center gap-2 text-[13px] min-w-0">
          <span style={{ color: 'var(--text-muted)' }}>Vertical</span>
          <span style={{ color: 'var(--text-muted)' }}>/</span>
          <span className="header-title truncate">{title}</span>
        </div>
      </div>

      <div className="flex items-center gap-2.5 shrink-0">
        <button
          type="button"
          onClick={toggleTheme}
          className="btn btn-secondary btn-sm hidden sm:inline-flex"
          aria-label="Alternar tema visual"
          title={theme === 'light' ? 'Cambiar a Modo Oscuro' : 'Cambiar a Modo Claro'}
        >
          {theme === 'light' ? <IconMoon size={14} /> : <IconSun size={14} />}
          <span>{theme === 'light' ? 'Modo Oscuro' : 'Modo Claro'}</span>
        </button>

        <div className="flex items-center gap-2.5 sm:pl-2 sm:border-l sm:border-[var(--border-subtle)]">
          <div className="hidden sm:flex text-right flex-col leading-tight">
            <span className="text-[12.5px] font-semibold text-[var(--text-primary)]">
              {user?.full_name || 'Usuario'}
            </span>
            <span className="text-[11px] font-mono text-[var(--text-muted)]">
              {user?.role === 'admin'
                ? 'Admin'
                : user?.role === 'accountant'
                ? 'Contador'
                : user?.role === 'operator'
                ? 'Operador'
                : 'Visualizador'}
            </span>
          </div>
          <Link to="/profile" className="avatar hover:opacity-90 transition-opacity" title={user?.full_name || user?.email}>
            {getInitials(user?.full_name || user?.email || 'U')}
          </Link>
        </div>
      </div>
    </header>
  );
};
