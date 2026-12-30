import React, { useState, useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  IconHome,
  IconUsers,
  IconFileInvoice,
  IconPackages,
  IconShoppingCart,
  IconReceipt2,
  IconBrain,
  IconUserPlus,
  IconUser,
  IconLogout,
  IconLayoutSidebarLeftCollapse,
  IconLayoutSidebarLeftExpand,
  IconApps,
  IconFileText,
  IconX,
  IconCash,
  IconBrandWhatsapp,
  IconShieldCheck,
} from '@tabler/icons-react';
import { useAuth } from '../../context/AuthContext';
import { ThemeToggle } from '../ui/ThemeToggle';
import { BrandLogo } from '../brand/BrandLogo';

interface SidebarProps {
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  mobileOpen = false,
  onCloseMobile,
}) => {
  const { user, logout, hasModule } = useAuth();
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    return localStorage.getItem('sidebar_collapsed') === 'true';
  });

  useEffect(() => {
    localStorage.setItem('sidebar_collapsed', String(collapsed));
  }, [collapsed]);

  const toggleSidebar = () => {
    setCollapsed(!collapsed);
  };

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `sidebar-item ${isActive ? 'sidebar-item-active' : ''}`;

  const handleLinkClick = () => {
    if (onCloseMobile) onCloseMobile();
  };

  const showFiscalSection = hasModule('dian_invoicing') || hasModule('accounting');
  const showBodegaSection = hasModule('inventory') || hasModule('purchases');
  const showMlSection = hasModule('ml_leads') || hasModule('ml_inventory');

  return (
    <aside
      className={`sidebar ${collapsed ? 'sidebar-collapsed' : ''} ${
        mobileOpen ? 'sidebar-mobile-open' : ''
      }`}
    >
      <div className="sidebar-header">
        {!collapsed ? (
          <div className="sidebar-brand">
            <BrandLogo variant="full" size="md" />
            {user?.tenant_id && (
              <span className="sidebar-tenant-name">
                <span
                  className="inline-block w-1.5 h-1.5 rounded-full shrink-0"
                  style={{ backgroundColor: 'var(--brand-primary)' }}
                />
                <span>{user.tenant_name || `Empresa #${user.tenant_id}`}</span>
              </span>
            )}
          </div>
        ) : (
          <div className="mx-auto">
            <BrandLogo variant="mark" size="md" />
          </div>
        )}

        <button
          className="btn-ghost p-1.5 rounded-md hidden md:inline-flex"
          onClick={toggleSidebar}
          aria-label="Alternar barra lateral"
          title={collapsed ? 'Expandir' : 'Colapsar'}
        >
          {collapsed ? (
            <IconLayoutSidebarLeftExpand size={17} />
          ) : (
            <IconLayoutSidebarLeftCollapse size={17} />
          )}
        </button>

        {onCloseMobile && (
          <button
            className="btn-ghost p-1.5 rounded-md md:hidden"
            onClick={onCloseMobile}
            aria-label="Cerrar menú"
          >
            <IconX size={18} />
          </button>
        )}
      </div>

      <nav className="sidebar-nav" aria-label="Navegación principal">
        {/* 1. Comercial & Cobro (Uso diario — Cuarteto Ganador) */}
        <div className="sidebar-section">
          {!collapsed && <div className="sidebar-section-title">Comercial &amp; Cobro</div>}

          <NavLink to="/" className={navClass} end onClick={handleLinkClick}>
            <IconHome size={17} className="sidebar-icon shrink-0" />
            {!collapsed && <span className="sidebar-text">Hoy</span>}
          </NavLink>

          {hasModule('crm_whatsapp') && (
            <NavLink to="/inbox" className={navClass} onClick={handleLinkClick}>
              <IconBrandWhatsapp size={17} className="sidebar-icon shrink-0" />
              {!collapsed && <span className="sidebar-text">WhatsApp &amp; IA</span>}
            </NavLink>
          )}

          {hasModule('quotes') && (
            <NavLink to="/quotes" className={navClass} onClick={handleLinkClick}>
              <IconFileText size={17} className="sidebar-icon shrink-0" />
              {!collapsed && <span className="sidebar-text">Cotizaciones</span>}
            </NavLink>
          )}

          {(hasModule('dian_invoicing') || hasModule('quotes') || hasModule('accounting')) && (
            <NavLink to="/receivables" className={navClass} onClick={handleLinkClick}>
              <IconCash size={17} className="sidebar-icon shrink-0" />
              {!collapsed && <span className="sidebar-text">Cartera y Cobros</span>}
            </NavLink>
          )}

          <NavLink to="/contacts" className={navClass} onClick={handleLinkClick}>
            <IconUsers size={17} className="sidebar-icon shrink-0" />
            {!collapsed && <span className="sidebar-text">Clientes</span>}
          </NavLink>
        </div>

        {/* 2. Fiscal & Contable (Cumplimiento DIAN / Contador) */}
        {showFiscalSection && (
          <div className="sidebar-section">
            {!collapsed && <div className="sidebar-section-title">Fiscal &amp; Contable</div>}

            {hasModule('dian_invoicing') && (
              <NavLink to="/invoices" className={navClass} onClick={handleLinkClick}>
                <IconFileInvoice size={17} className="sidebar-icon shrink-0" />
                {!collapsed && <span className="sidebar-text">Facturas DIAN</span>}
              </NavLink>
            )}

            {hasModule('dian_invoicing') && (
              <NavLink to="/fiscal" className={navClass} onClick={handleLinkClick}>
                <IconShieldCheck size={17} className="sidebar-icon shrink-0" />
                {!collapsed && <span className="sidebar-text">Centro Fiscal</span>}
              </NavLink>
            )}

            {hasModule('accounting') && (
              <NavLink to="/accounting" className={navClass} onClick={handleLinkClick}>
                <IconReceipt2 size={17} className="sidebar-icon shrink-0" />
                {!collapsed && <span className="sidebar-text">Contabilidad</span>}
              </NavLink>
            )}
          </div>
        )}

        {/* 3. Bodega & Stock (Solo visible si el tenant usa inventario físico) */}
        {showBodegaSection && (
          <div className="sidebar-section">
            {!collapsed && <div className="sidebar-section-title">Bodega &amp; Stock</div>}

            {hasModule('inventory') && (
              <NavLink to="/inventory" className={navClass} onClick={handleLinkClick}>
                <IconPackages size={17} className="sidebar-icon shrink-0" />
                {!collapsed && <span className="sidebar-text">Inventario</span>}
              </NavLink>
            )}

            {hasModule('purchases') && (
              <NavLink to="/purchases" className={navClass} onClick={handleLinkClick}>
                <IconShoppingCart size={17} className="sidebar-icon shrink-0" />
                {!collapsed && <span className="sidebar-text">Compras</span>}
              </NavLink>
            )}
          </div>
        )}

        {/* 4. Inteligencia (ML Predictivo — separado de administración de sistema) */}
        {showMlSection && (
          <div className="sidebar-section">
            {!collapsed && <div className="sidebar-section-title">Inteligencia</div>}

            <NavLink to="/ml" className={navClass} onClick={handleLinkClick}>
              <IconBrain size={17} className="sidebar-icon shrink-0" />
              {!collapsed && <span className="sidebar-text">Motor Predictivo IA</span>}
            </NavLink>
          </div>
        )}

        {/* 5. Sistema */}
        <div className="sidebar-section">
          {!collapsed && <div className="sidebar-section-title">Sistema</div>}

          <NavLink to="/modules" className={navClass} onClick={handleLinkClick}>
            <IconApps size={17} className="sidebar-icon shrink-0" />
            {!collapsed && <span className="sidebar-text">Paquetes y Módulos</span>}
          </NavLink>

          {user?.role === 'admin' && (
            <NavLink to="/users" className={navClass} onClick={handleLinkClick}>
              <IconUserPlus size={17} className="sidebar-icon shrink-0" />
              {!collapsed && <span className="sidebar-text">Usuarios y Roles</span>}
            </NavLink>
          )}
        </div>
      </nav>

      <div className="sidebar-footer">
        <NavLink to="/profile" className={navClass} onClick={handleLinkClick}>
          <IconUser size={17} className="sidebar-icon shrink-0" />
          {!collapsed && <span className="sidebar-text">Mi Perfil</span>}
        </NavLink>

        <div className="sm:hidden">
          <ThemeToggle collapsed={collapsed} />
        </div>

        <button
          onClick={logout}
          className="sidebar-item w-full text-left hover:!text-[var(--status-danger-text)]"
          aria-label="Cerrar sesión"
        >
          <IconLogout size={17} className="sidebar-icon shrink-0" />
          {!collapsed && <span className="sidebar-text">Cerrar Sesión</span>}
        </button>
      </div>
    </aside>
  );
};
