import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileText, Zap, CheckCircle, Building, Brain
} from 'lucide-react';
import toast from 'react-hot-toast';
import StatCard from '../components/ui/StatCard';
import { StatusBadge } from '../components/ui/Badge';
import AutoScanBanner from '../components/ui/AutoScanBanner';
import client from '../api/client';
import { format } from 'date-fns';

function SkeletonCard() {
  return (
    <div className="stat-card" style={{ opacity: 0.5 }}>
      <div className="stat-body">
        <div className="skeleton" style={{ height: 28, width: 60, marginBottom: 8 }} />
        <div className="skeleton" style={{ height: 12, width: 100 }} />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const [recentTenders, setRecentTenders] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [s, r, src] = await Promise.all([
          client.get('/dashboard/stats'),
          client.get('/dashboard/recent-activity'),
          client.get('/scrapers/sources'),
        ]);

        const activeSourcesCount = (src.data || []).filter(item => item.is_active).length;
        
        setStats({
          ...s.data,
          active_sources: activeSourcesCount
        });
        setRecentTenders(r.data?.recent_tenders || []);
      } catch (e) {
        toast.error('Failed to load dashboard data');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  return (
    <>
      <div className="page-header" style={{ marginBottom: 24 }}>
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Simple, real-time overview of your tender intelligence system</p>
        </div>
        <div className="page-actions">
          <Link to="/scanner" className="btn btn-primary" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Zap size={14} /> Scan Tenders
          </Link>
        </div>
      </div>

      <AutoScanBanner />

      {/* Simplified 4-Card Stats Grid */}
      <div className="grid-cols-4 mb-6" style={{ gap: 16 }}>
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} />)
        ) : stats ? (
          <>
            <StatCard icon={FileText} iconClass="stat-icon-indigo" value={stats.total_tenders ?? 0} label="Total Tenders" />
            <StatCard icon={Zap} iconClass="stat-icon-cyan" value={stats.active_sources ?? 0} label="Active Sources" />
            <StatCard icon={Building} iconClass="stat-icon-green" value={stats.inventory_count ?? 0} label="Manufacturers" />
            <StatCard icon={Brain} iconClass="stat-icon-purple" value={stats.total_analyses ?? 0} label="AI-Analyzed Tenders" />
          </>
        ) : (
          <div className="empty-state" style={{ gridColumn: '1 / -1', padding: '20px 0' }}>
            <p className="text-secondary text-sm">Failed to retrieve status stats.</p>
          </div>
        )}
      </div>

      {/* Main Content Area: Simplified Recent Tenders Table */}
      <div className="card" style={{ padding: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <h2 style={{ fontSize: 16, fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>Recent Tenders</h2>
          <Link to="/tenders" className="btn btn-ghost btn-sm" style={{ fontSize: 12 }}>View all tenders →</Link>
        </div>

        {loading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {[1, 2, 3].map(i => <div key={i} className="skeleton" style={{ height: 48, borderRadius: 8 }} />)}
          </div>
        ) : recentTenders.length === 0 ? (
          <div className="empty-state" style={{ padding: '32px 0', textAlign: 'center' }}>
            <p className="text-secondary text-sm">No tenders gathered yet. Go to Scanner to run a scan.</p>
          </div>
        ) : (
          <div className="data-table-wrapper" style={{ margin: '0 -20px -20px -20px', borderBottomLeftRadius: 10, borderBottomRightRadius: 10 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ paddingLeft: 20 }}>Tender Title</th>
                  <th>Date Gathered</th>
                  <th>Status</th>
                  <th style={{ width: 120, paddingRight: 20, textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {recentTenders.slice(0, 5).map(tender => (
                  <tr key={tender.id}>
                    <td style={{ paddingLeft: 20 }}>
                      <Link to={`/tenders/${tender.id}`} style={{ color: 'var(--color-primary-300)', textDecoration: 'none', fontWeight: 500, fontSize: 13 }} className="truncate block" title={tender.title}>
                        {tender.title}
                      </Link>
                    </td>
                    <td style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                      {tender.created_at ? format(new Date(tender.created_at), 'dd MMM yyyy') : '—'}
                    </td>
                    <td>
                      <StatusBadge status={tender.status} />
                    </td>
                    <td style={{ paddingRight: 20, textAlign: 'right' }}>
                      <Link to={`/tenders/${tender.id}`} className="btn btn-ghost btn-xs" style={{ fontSize: 11 }}>
                        View Details
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
