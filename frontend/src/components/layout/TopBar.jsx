import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Sun, Moon, Wifi, WifiOff } from 'lucide-react';
import { useTheme } from '../../store/theme';
import client from '../../api/client';

const ROUTE_LABELS = {
  '/':            'Dashboard',
  '/tenders':     'Tenders',
  '/inventory':   'Inventory',
  '/analytics':   'Analytics',
  '/scanner':     'Scanner',
  '/settings':    'Settings',
  '/notifications':'Notifications',
};

export default function TopBar() {
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const [backendOnline, setBackendOnline] = useState(null);

  useEffect(() => {
    const check = () =>
      client.get('/health', { baseURL: 'http://localhost:8000' })
        .then(() => setBackendOnline(true))
        .catch(() => setBackendOnline(false));
    check();
    const id = setInterval(check, 30000);
    return () => clearInterval(id);
  }, []);

  const pageName = ROUTE_LABELS[location.pathname] || 'Page';

  return (
    <header className="topbar">
      <div className="topbar-breadcrumb">
        <span className="breadcrumb-item">GTIS</span>
        <span className="breadcrumb-sep">/</span>
        <span className="breadcrumb-item active">{pageName}</span>
      </div>

      <div className="topbar-actions">
        {/* Backend status */}
        <div className="flex items-center gap-2" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
          {backendOnline === null ? (
            <span className="spinner" style={{ width: 10, height: 10 }} />
          ) : backendOnline ? (
            <><span className="status-dot online" /><span>Backend online</span></>
          ) : (
            <><span className="status-dot offline" /><span style={{ color: 'var(--color-danger-400)' }}>Backend offline</span></>
          )}
        </div>

        {/* Theme toggle */}
        <button
          className="btn btn-ghost btn-sm"
          onClick={toggleTheme}
          title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          id="theme-toggle"
        >
          {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
        </button>
      </div>
    </header>
  );
}
