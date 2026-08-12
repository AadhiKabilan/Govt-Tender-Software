import { NavLink, useLocation } from 'react-router-dom';
import {
  BarChart3, FileText, Package, Radio, Settings,
  Bell, TrendingUp, Zap, Shield, Building, Users
} from 'lucide-react';

const NAV_SECTIONS = [
  {
    label: 'Main Menu',
    items: [
      { to: '/',              icon: BarChart3,  label: 'Dashboard' },
      { to: '/tenders',       icon: FileText,   label: 'Tenders' },
      { to: '/manufacturers', icon: Building,   label: 'Manufacturers' },
      { to: '/scanner',       icon: Radio,      label: 'Scanner' },
    ],
  },
];

export default function Sidebar() {
  const location = useLocation();

  return (
    <aside className="sidebar">
      {/* Logo */}
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon">
          <Shield size={18} color="white" />
        </div>
        <div>
          <div className="sidebar-logo-text">GTIS</div>
          <div className="sidebar-logo-subtitle">Tender Intelligence</div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="sidebar-nav">
        {NAV_SECTIONS.map(section => (
          <div key={section.label}>
            <div className="sidebar-section-label">{section.label}</div>
            {section.items.map(({ to, icon: Icon, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
              >
                <Icon size={16} />
                {label}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="sidebar-footer">
        <div className="nav-item" style={{ cursor: 'default', color: 'var(--text-tertiary)', fontSize: 11 }}>
          <Zap size={12} />
          GTIS v2.0.0 — Local Mode
        </div>
      </div>
    </aside>
  );
}