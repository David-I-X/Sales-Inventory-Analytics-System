import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  IconHome,
  IconBrandWhatsapp,
  IconUsers,
  IconFileText,
  IconCash,
  IconMenu2,
} from '@tabler/icons-react';
import { useAuth } from '../../context/AuthContext';

interface MobileBottomNavProps {
  onOpenMenu: () => void;
}

export const MobileBottomNav: React.FC<MobileBottomNavProps> = ({ onOpenMenu }) => {
  const { hasModule } = useAuth();

  const itemClass = ({ isActive }: { isActive: boolean }) =>
    `mobile-bottom-item ${isActive ? 'mobile-bottom-item-active' : ''}`;

  return (
    <nav
      className="mobile-bottom-nav md:hidden"
      aria-label="Navegación rápida móvil"
    >
      <NavLink to="/" end className={itemClass}>
        <IconHome size={19} stroke={1.8} />
        <span>Hoy</span>
      </NavLink>

      {hasModule('crm_whatsapp') ? (
        <NavLink to="/inbox" className={itemClass}>
          <IconBrandWhatsapp size={19} stroke={1.8} />
          <span>WhatsApp</span>
        </NavLink>
      ) : (
        <NavLink to="/contacts" className={itemClass}>
          <IconUsers size={19} stroke={1.8} />
          <span>Clientes</span>
        </NavLink>
      )}

      {hasModule('quotes') ? (
        <NavLink to="/quotes" className={itemClass}>
          <IconFileText size={19} stroke={1.8} />
          <span>Cotizar</span>
        </NavLink>
      ) : (
        <NavLink to="/contacts" className={itemClass}>
          <IconUsers size={19} stroke={1.8} />
          <span>Clientes</span>
        </NavLink>
      )}

      <NavLink to="/receivables" className={itemClass}>
        <IconCash size={19} stroke={1.8} />
        <span>Cobrar</span>
      </NavLink>

      <button
        type="button"
        onClick={onOpenMenu}
        className="mobile-bottom-item"
        aria-label="Abrir menú completo"
      >
        <IconMenu2 size={19} stroke={1.8} />
        <span>Menú</span>
      </button>
    </nav>
  );
};
