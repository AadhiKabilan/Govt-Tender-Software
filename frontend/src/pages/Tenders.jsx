import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { Search, RefreshCw, Star, Trash2, Filter, RotateCcw, CheckSquare, Sparkles } from 'lucide-react';
import toast from 'react-hot-toast';
import DataTable from '../components/ui/DataTable';
import Pagination from '../components/ui/Pagination';
import { StatusBadge, ScoreBadge } from '../components/ui/Badge';
import AutoScanBanner from '../components/ui/AutoScanBanner';
import client from '../api/client';
import { format } from 'date-fns';

const STATUS_OPTIONS = ['', 'open', 'closed', 'awarded', 'cancelled'];

export default function Tenders() {
  const [tenders, setTenders] = useState([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(25);
  const [filters, setFilters] = useState({
    keyword: '',
    status: '',
    is_starred: '',
    manufacturer_id: '',
    product_id: '',
    closing_date_from: '',
    closing_date_to: '',
    scraped_date_from: '',
    scraped_date_to: '',
  });
  const [activeTab, setActiveTab] = useState('all');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState('desc');

  // Advanced UI states
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [manufacturers, setManufacturers] = useState([]);
  const [products, setProducts] = useState([]);

  useEffect(() => {
    client.get('/manufacturers').then(res => setManufacturers(res.data?.items || res.data || [])).catch(() => {});
    client.get('/inventory?page_size=200').then(res => setProducts(res.data?.items || [])).catch(() => {});
  }, []);

  const fetchTenders = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, page_size: pageSize, sort_by: sortBy, sort_order: sortOrder };
      if (filters.keyword) params.keyword = filters.keyword;
      if (filters.status) params.status = filters.status;
      if (filters.is_starred === 'true') params.is_starred = true;
      if (filters.manufacturer_id) params.manufacturer_id = filters.manufacturer_id;
      if (filters.product_id) params.product_id = filters.product_id;
      if (filters.closing_date_from) params.closing_date_from = filters.closing_date_from;
      if (filters.closing_date_to) params.closing_date_to = filters.closing_date_to;
      if (filters.scraped_date_from) params.scraped_date_from = filters.scraped_date_from;
      if (filters.scraped_date_to) params.scraped_date_to = filters.scraped_date_to;

      if (activeTab === 'starred') {
        const r = await client.get('/tenders/starred');
        const items = Array.isArray(r.data) ? r.data : (r.data?.items ?? []);
        setTenders(items); setTotal(items.length); setTotalPages(1);
      } else {
        const r = await client.get('/tenders', { params });
        setTenders(r.data?.items ?? []);
        setTotal(r.data?.total ?? 0);
        setTotalPages(r.data?.total_pages ?? 1);
      }
    } catch (e) {
      toast.error('Failed to load tenders');
      setTenders([]);
    } finally {
      setLoading(false);
    }
  }, [
    page,
    pageSize,
    filters.keyword,
    filters.status,
    filters.is_starred,
    filters.manufacturer_id,
    filters.product_id,
    filters.closing_date_from,
    filters.closing_date_to,
    filters.scraped_date_from,
    filters.scraped_date_to,
    activeTab,
    sortBy,
    sortOrder,
  ]);

  useEffect(() => { fetchTenders(); }, [fetchTenders]);
  useEffect(() => { setPage(1); }, [activeTab, filters, sortBy, sortOrder]);

  const handleStar = async (id, e) => {
    e.stopPropagation();
    try {
      await client.patch(`/tenders/${id}/star`);
      fetchTenders();
    } catch { toast.error('Failed to update star'); }
  };

  const handleDelete = async (id, e) => {
    e.stopPropagation();
    if (!confirm('Are you sure you want to delete this scanned tender? This will also remove the downloaded document.')) return;
    try {
      await client.delete(`/tenders/${id}`);
      toast.success('Tender deleted');
      fetchTenders();
    } catch (err) {
      toast.error('Failed to delete tender');
    }
  };

  const toggleSelect = (id) => {
    setSelectedIds(prev =>
      prev.includes(id) ? prev.filter(i => i !== id) : [...prev, id]
    );
  };

  const handleBulkDelete = async () => {
    if (!selectedIds.length) return;
    if (!confirm(`Are you sure you want to delete ${selectedIds.length} selected tenders?`)) return;
    try {
      const res = await client.delete('/tenders/bulk', { data: { tender_ids: selectedIds } });
      toast.success(res.data?.message || `Deleted ${selectedIds.length} tenders`);
      setSelectedIds([]);
      fetchTenders();
    } catch {
      toast.error('Failed to delete selected tenders');
    }
  };

  const handleCleanupExpired = async () => {
    try {
      const res = await client.post('/tenders/cleanup-expired');
      toast.success(res.data?.message || 'Cleaned up expired tenders');
      fetchTenders();
    } catch {
      toast.error('Failed to clean up expired tenders');
    }
  };

  const resetFilters = () => {
    setFilters({
      keyword: '',
      status: '',
      is_starred: '',
      manufacturer_id: '',
      product_id: '',
      closing_date_from: '',
      closing_date_to: '',
      scraped_date_from: '',
      scraped_date_to: '',
    });
  };

  const columns = [
    {
      key: 'select',
      label: (
        <input
          type="checkbox"
          checked={tenders.length > 0 && tenders.every(t => selectedIds.includes(t.id))}
          onChange={(e) => {
            if (e.target.checked) {
              const allIds = tenders.map(t => t.id);
              setSelectedIds(allIds);
            } else {
              setSelectedIds([]);
            }
          }}
          style={{ cursor: 'pointer' }}
        />
      ),
      render: (_, row) => (
        <input
          type="checkbox"
          checked={selectedIds.includes(row.id)}
          onChange={() => toggleSelect(row.id)}
          onClick={(e) => e.stopPropagation()}
          style={{ cursor: 'pointer' }}
        />
      ),
    },
    {
      key: 'title', label: 'Tender Title',
      render: (val, row) => (
        <div style={{ maxWidth: 450 }}>
          <Link to={`/tenders/${row.id}`} style={{ color: 'var(--color-primary-300)', textDecoration: 'none', fontWeight: 600, fontSize: 13 }}>
            {val}
          </Link>
          <div className="text-xs text-muted" style={{ marginTop: 2 }}>
            {row.bid_number ? <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>{row.bid_number} • </span> : null}
            {row.ministry ? `${row.ministry} (${row.department || '—'})` : (row.department || '—')} {row.state ? `• ${row.state}` : ''}
            {row.quantity ? ` • Qty: ${row.quantity.toLocaleString('en-IN')}` : ''}
          </div>
        </div>
      ),
    },
    {
      key: 'source_name', label: 'Portal',
      render: val => <span className="text-sm text-secondary">{val || '—'}</span>,
    },
    {
      key: 'status', label: 'Status',
      render: val => <StatusBadge status={val} />,
    },
    {
      key: 'analysis', label: 'AI Score',
      render: (val) => <ScoreBadge score={val?.suitability_score} />,
    },
    {
      key: 'closing_date', label: 'Closing Date',
      render: val => val ? (
        <span className="text-sm">{format(new Date(val), 'dd MMM yyyy')}</span>
      ) : '—',
    },
    {
      key: 'actions', label: '',
      render: (_, row) => (
        <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }} onClick={e => e.stopPropagation()}>
          <button
            className="btn btn-ghost btn-sm"
            onClick={e => handleStar(row.id, e)}
            title="Toggle starred"
            style={{ padding: 4 }}
          >
            <Star size={14} fill={row.is_starred ? 'var(--color-warning-400)' : 'none'} color={row.is_starred ? 'var(--color-warning-400)' : 'var(--text-tertiary)'} />
          </button>
          <button
            className="btn btn-ghost btn-sm text-danger"
            onClick={e => handleDelete(row.id, e)}
            title="Delete tender"
            style={{ padding: 4 }}
          >
            <Trash2 size={14} />
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <div className="page-header" style={{ marginBottom: 20 }}>
        <div>
          <h1 className="page-title">Tenders</h1>
          <p className="page-subtitle">{total.toLocaleString()} total tenders collected</p>
        </div>
        <div className="page-actions" style={{ display: 'flex', gap: 8 }}>
          <button
            className="btn btn-ghost btn-sm"
            onClick={handleCleanupExpired}
            title="Clean up tenders expired >3 days ago"
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6, border: '1px solid var(--border-color)' }}
          >
            <Sparkles size={14} />
            <span>Cleanup Expired</span>
          </button>
          <button className="btn btn-ghost btn-sm" onClick={fetchTenders} title="Refresh">
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      <AutoScanBanner onScanCompleted={fetchTenders} />

      {/* Floating/Inline Bulk Actions Bar */}
      {selectedIds.length > 0 && (
        <div
          style={{
            marginBottom: 16,
            padding: '12px 18px',
            borderRadius: 12,
            background: 'linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%)',
            border: '1px solid rgba(59, 130, 246, 0.4)',
            color: '#ffffff',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.25)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <CheckSquare size={18} color="#60a5fa" />
            <span style={{ fontWeight: 600, fontSize: '0.95rem' }}>
              {selectedIds.length} tender{selectedIds.length > 1 ? 's' : ''} selected
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <button
              className="btn btn-sm"
              onClick={handleBulkDelete}
              style={{
                backgroundColor: '#ef4444',
                color: '#ffffff',
                fontWeight: 600,
                border: 'none',
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
              }}
            >
              <Trash2 size={14} />
              <span>Delete Selected ({selectedIds.length})</span>
            </button>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setSelectedIds([])}
              style={{ color: '#94a3b8' }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Simplified Tabs */}
      <div className="tabs mb-4" style={{ maxWidth: 300 }}>
        {[
          { key: 'all', label: 'All Collected' },
          { key: 'starred', label: 'Starred' },
        ].map(t => (
          <button key={t.key} className={`tab ${activeTab === t.key ? 'active' : ''}`} onClick={() => setActiveTab(t.key)}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Filter and Search Bar */}
      {activeTab === 'all' && (
        <div className="card mb-4" style={{ padding: 16 }}>
          <div className="flex gap-3 flex-wrap" style={{ alignItems: 'center' }}>
            <div className="search-input-wrapper" style={{ flex: 1, minWidth: 260 }}>
              <Search size={14} className="search-icon" />
              <input
                className="form-input"
                placeholder="Search tenders by title or department..."
                value={filters.keyword}
                onChange={e => setFilters(f => ({ ...f, keyword: e.target.value }))}
              />
            </div>
            <select
              className="form-input form-select"
              style={{ width: 140 }}
              value={filters.status}
              onChange={e => setFilters(f => ({ ...f, status: e.target.value }))}
            >
              <option value="">All Statuses</option>
              {STATUS_OPTIONS.filter(Boolean).map(s => (
                <option key={s} value={s}>{s.charAt(0).toUpperCase() + s.slice(1)}</option>
              ))}
            </select>
            <select
              className="form-input form-select"
              style={{ width: 170 }}
              value={`${sortBy}:${sortOrder}`}
              onChange={e => {
                const [sb, so] = e.target.value.split(':');
                setSortBy(sb);
                setSortOrder(so);
              }}
              title="Sort Tenders"
            >
              <option value="created_at:desc">Newest Scraped</option>
              <option value="created_at:asc">Oldest Scraped</option>
              <option value="final_end_date_sort:asc">Closing Soonest</option>
              <option value="final_end_date_sort:desc">Closing Latest</option>
              <option value="title:asc">Title (A - Z)</option>
            </select>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setShowAdvanced(!showAdvanced)}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 14px',
                borderRadius: 8,
                border: showAdvanced ? '1px solid var(--color-primary-400)' : '1px solid var(--border-color)',
                backgroundColor: showAdvanced ? 'rgba(59, 130, 246, 0.1)' : 'transparent',
              }}
            >
              <Filter size={15} />
              <span>Advanced Filters</span>
            </button>
          </div>

          {/* Collapsible Advanced Filters Bar */}
          {showAdvanced && (
            <div
              style={{
                marginTop: 14,
                paddingTop: 14,
                borderTop: '1px solid var(--border-color)',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                gap: 12,
              }}
            >
              <div>
                <label className="text-xs text-muted block mb-1">Manufacturer</label>
                <select
                  className="form-input form-select w-full"
                  value={filters.manufacturer_id}
                  onChange={e => setFilters(f => ({ ...f, manufacturer_id: e.target.value }))}
                >
                  <option value="">All Manufacturers</option>
                  {manufacturers.map(m => (
                    <option key={m.id} value={m.id}>{m.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-muted block mb-1">Product</label>
                <select
                  className="form-input form-select w-full"
                  value={filters.product_id}
                  onChange={e => setFilters(f => ({ ...f, product_id: e.target.value }))}
                >
                  <option value="">All Products</option>
                  {products.map(p => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-muted block mb-1">Deadline From</label>
                <input
                  type="date"
                  className="form-input w-full"
                  value={filters.closing_date_from}
                  onChange={e => setFilters(f => ({ ...f, closing_date_from: e.target.value }))}
                />
              </div>

              <div>
                <label className="text-xs text-muted block mb-1">Deadline To</label>
                <input
                  type="date"
                  className="form-input w-full"
                  value={filters.closing_date_to}
                  onChange={e => setFilters(f => ({ ...f, closing_date_to: e.target.value }))}
                />
              </div>

              <div>
                <label className="text-xs text-muted block mb-1">Scraped From</label>
                <input
                  type="date"
                  className="form-input w-full"
                  value={filters.scraped_date_from}
                  onChange={e => setFilters(f => ({ ...f, scraped_date_from: e.target.value }))}
                />
              </div>

              <div>
                <label className="text-xs text-muted block mb-1">Scraped To</label>
                <input
                  type="date"
                  className="form-input w-full"
                  value={filters.scraped_date_to}
                  onChange={e => setFilters(f => ({ ...f, scraped_date_to: e.target.value }))}
                />
              </div>

              <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8 }}>
                <button
                  className="btn btn-ghost btn-sm"
                  onClick={resetFilters}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6, height: 38 }}
                >
                  <RotateCcw size={14} />
                  <span>Reset Filters</span>
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* DataTable */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <DataTable
          columns={columns}
          data={tenders}
          loading={loading}
          emptyMessage="No tenders found. Run portal scans to gather new tenders."
        />
        {activeTab === 'all' && (
          <Pagination
            page={page}
            totalPages={totalPages}
            total={total}
            pageSize={pageSize}
            onPageChange={setPage}
          />
        )}
      </div>
    </>
  );
}
