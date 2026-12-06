import { Suspense, useCallback, useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { TENANT_NAME } from '../../lib/config';
import { roleLabel } from '../../lib/labels';
import { preloadPage, type PageKey } from '../../pages/loaders';
import { Icon, type IconName } from '../Icon';
import { PageLoading } from '../ui/States';

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  page: PageKey;
  end?: boolean;
}

const NAV: NavItem[] = [
  { to: '/', label: 'Panel', icon: 'panel', page: 'dashboard', end: true },
  { to: '/ordenes', label: 'Órdenes de producción', icon: 'orders', page: 'orders' },
  { to: '/lotes', label: 'Lotes', icon: 'batches', page: 'batches' },
  { to: '/recetas', label: 'Recetas', icon: 'recipes', page: 'recipes' },
  { to: '/inventario', label: 'Inventario', icon: 'inventory', page: 'inventory' },
  { to: '/calidad', label: 'Calidad', icon: 'quality', page: 'quality' },
  { to: '/alarmas', label: 'Alarmas', icon: 'alarms', page: 'alarms' },
  { to: '/reportes', label: 'Reportes', icon: 'reports', page: 'reports' },
  { to: '/configuracion', label: 'Configuración', icon: 'settings', page: 'settings' },
];

const COLLAPSE_KEY = 'cremia-mes:v1:sidebar-collapsed';

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === '1';
  } catch {
    return false;
  }
}

export function AppShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleCollapsed = useCallback(() => {
    setCollapsed((c) => {
      const next = !c;
      try {
        window.localStorage.setItem(COLLAPSE_KEY, next ? '1' : '0');
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  // Close the mobile drawer after navigating.
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileOpen]);

  return (
    <div className="app-shell" data-collapsed={collapsed} data-mobile-open={mobileOpen}>
      <a className="skip-link" href="#contenido">
        Saltar al contenido
      </a>

      <aside className="sidebar" id="menu-principal" aria-label="Menú principal">
        <div className="sidebar__head">
          <span className="sidebar__mark">
            <img src="/brand/isotipo.svg" alt="Cremia Automations" width={36} height={36} />
          </span>
          <span className="sidebar__product" translate="no">
            <strong>Cremia MES</strong>
            <span>Gestión de planta</span>
          </span>
        </div>
        <nav aria-label="Secciones">
          <ul className="nav-list">
            {NAV.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className="nav-link"
                  title={collapsed ? item.label : undefined}
                  onMouseEnter={() => preloadPage(item.page)}
                  onFocus={() => preloadPage(item.page)}
                >
                  <Icon name={item.icon} />
                  <span className="nav-link__label">{item.label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="sidebar__foot">
          <button
            type="button"
            className="btn btn--on-dark sidebar__toggle"
            onClick={toggleCollapsed}
            aria-expanded={!collapsed}
            aria-controls="menu-principal"
            aria-label={collapsed ? 'Expandir menú' : 'Contraer menú'}
          >
            <Icon name="chevronLeft" />
            <span className="nav-link__label">Contraer menú</span>
          </button>
        </div>
      </aside>
      <button
        type="button"
        className="sidebar-backdrop"
        onClick={() => setMobileOpen(false)}
        aria-label="Cerrar menú"
        tabIndex={-1}
      />

      <div className="workspace">
        <header className="topbar">
          <button
            type="button"
            className="btn btn--quiet btn--icon topbar__menu"
            onClick={() => setMobileOpen((o) => !o)}
            aria-expanded={mobileOpen}
            aria-controls="menu-principal"
            aria-label="Abrir menú"
          >
            <Icon name="menu" />
          </button>
          <Link to="/" className="brand" aria-label={`Cremia MES, ${TENANT_NAME}: ir al panel`}>
            <img className="brand__logo" src="/brand/logo_horizontal.svg" alt="Cremia Automations" width={127} height={44} />
            <span className="site">
              <span className="site__name" translate="no">{TENANT_NAME}</span>
              <span className="site__role">Sitio operativo</span>
            </span>
          </Link>
          <span className="topbar__spacer" />
          {user ? (
            <div className="user-chip">
              <span className="user-chip__text">
                <span className="user-chip__name truncate">{user.name || user.email}</span>
                <span className="user-chip__role">{roleLabel(user.role)}</span>
              </span>
              <button type="button" className="btn btn--small" onClick={logout}>
                <Icon name="logout" />
                Cerrar sesión
              </button>
            </div>
          ) : null}
        </header>

        <main className="main" id="contenido" tabIndex={-1}>
          <Suspense fallback={<PageLoading />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
