import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity,
  LayoutDashboard,
  Server,
  History,
  ChartNoAxesCombined,
  HeartPulse,
  PanelLeftClose,
  PanelLeftOpen,
  Moon,
  Sun,
  Menu,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
const links = [
  { to: '/', title: 'Overview', icon: LayoutDashboard },
  { to: '/services', title: 'Services', icon: Server },
  { to: '/history', title: 'Monitoring history', icon: History },
  { to: '/analytics', title: 'Analytics', icon: ChartNoAxesCombined },
  { to: '/system', title: 'System status', icon: HeartPulse },
];
export function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [dark, setDark] = useState(() =>
    document.documentElement.classList.contains('dark'),
  );
  const location = useLocation();
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    try {
      localStorage.setItem('signal-theme', dark ? 'dark' : 'light');
    } catch {
      /* Storage may be disabled. */
    }
  }, [dark]);
  useEffect(() => {
    document.title = `${links.find((link) => link.to === location.pathname)?.title || 'Service details'} · Signal`;
  }, [location.pathname]);
  useEffect(() => {
    if (!mobile) return;
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobile(false);
    };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [mobile]);
  return (
    <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      {mobile && (
        <button
          className="mobile-overlay"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside
        className={`sidebar ${mobile ? 'mobile-open' : ''}`}
        aria-label="Primary navigation"
      >
        <NavLink to="/" className="brand" onClick={() => setMobile(false)}>
          <span className="brand-mark">
            <Activity size={22} />
          </span>
          <span className="sidebar-text">
            signal<span className="brand-dot">.</span>
          </span>
        </NavLink>
        <div className="workspace">
          <span className="workspace-mark">SM</span>
          <div className="sidebar-text">
            <strong>Service Monitor</strong>
            <small>Infrastructure workspace</small>
          </div>
        </div>
        <p className="nav-caption sidebar-text">WORKSPACE</p>
        <nav>
          {links.map(({ to, title, icon: Icon }) => (
            <NavLink
              end={to === '/'}
              key={to}
              to={to}
              title={collapsed ? title : undefined}
              onClick={() => setMobile(false)}
              className={({ isActive }) =>
                `nav-link ${isActive ? 'active' : ''}`
              }
            >
              <Icon size={18} />
              <span className="sidebar-text">{title}</span>
              {collapsed && <span className="sr-only">{title}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-text environment">
            <span />
            Local workspace
          </div>
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? (
              <PanelLeftOpen size={18} />
            ) : (
              <PanelLeftClose size={18} />
            )}
            <span className="sidebar-text">Collapse sidebar</span>
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="hidden max-[760px]:inline-flex"
              aria-label={mobile ? 'Close navigation' : 'Open navigation'}
              aria-expanded={mobile}
              onClick={() => setMobile(!mobile)}
            >
              {mobile ? <X /> : <Menu />}
            </Button>
            <span className="topbar-title">
              Infrastructure <span>/</span>{' '}
              {links.find((link) => link.to === location.pathname)?.title ||
                'Service details'}
            </span>
          </div>
          <div className="flex items-center gap-4">
            <span className="topbar-tag">SERVICE MONITOR</span>
            <Button
              variant="ghost"
              size="icon"
              aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </Button>
            <span className="avatar" aria-label="Local workspace">
              SM
            </span>
          </div>
        </header>
        <main id="main" tabIndex={-1}>
          <Outlet />
        </main>
        <footer>
          <span>Signal / Service monitoring & analytics</span>
          <span>Times shown in your local timezone</span>
        </footer>
      </div>
    </div>
  );
}
