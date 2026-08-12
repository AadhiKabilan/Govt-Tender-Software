import { useEffect, useState } from 'react';
import { Play, Loader, Plus, Trash2, RefreshCw, StopCircle, Search, CheckSquare, Square, AlertCircle, CheckCircle, XCircle } from 'lucide-react';
import toast from 'react-hot-toast';
import client from '../api/client';
import { format } from 'date-fns';
import AutoScanBanner from '../components/ui/AutoScanBanner';

const GOV_PORTALS = [
  { name: 'GeM (Government e-Marketplace)', url: 'https://gem.gov.in', portalKey: 'gem', description: 'Central government marketplace' },
  { name: 'CPP Portal', url: 'https://eprocure.gov.in', portalKey: 'cppp', description: 'Central Public Procurement Portal' },
  { name: 'Tamil Nadu eProcurement', url: 'https://tntenders.gov.in', portalKey: 'tamilnadu', description: 'State tenders portal' },
  { name: 'Puducherry eProcurement', url: 'https://pudutenders.gov.in', portalKey: 'puducherry', description: 'UT tenders portal' },
  { name: 'Maharashtra eTender', url: 'https://mahatenders.gov.in', portalKey: 'maharashtra', description: 'Maharashtra state tenders' },
  { name: 'Karnataka eProcurement', url: 'https://eproc.karnataka.gov.in', portalKey: 'karnataka', description: 'Karnataka state tenders' },
];

export default function Scanner() {
  const [sources, setSources] = useState([]);
  const [activeScanners, setActiveScanners] = useState([]);
  const [history, setHistory] = useState([]);
  const [autoScanHistory, setAutoScanHistory] = useState([]);
  const [maxPages, setMaxPages] = useState(3);
  
  // Custom manual test state
  const [testKeyword, setTestKeyword] = useState('');
  const [testingKeyword, setTestingKeyword] = useState(false);
  const [testPortal, setTestPortal] = useState('gem');

  // Product catalog loading states
  const [products, setProducts] = useState([]);
  const [productSearch, setProductSearch] = useState('');
  const [selectedProducts, setSelectedProducts] = useState({});
  const [loadingProducts, setLoadingProducts] = useState(true);
  const [runningMultiScan, setRunningMultiScan] = useState(false);

  // Form for custom/dropdown sources
  const [form, setForm] = useState({ name: '', url: '', portal_key: '', description: '' });
  const [selectedPortalKey, setSelectedPortalKey] = useState('');
  const [addingCustom, setAddingCustom] = useState(false);
  const [loading, setLoading] = useState(true);

  // Load everything
  const loadAll = async () => {
    try {
      const [s, st, h, ash] = await Promise.all([
        client.get('/scrapers/sources'),
        client.get('/scrapers/status'),
        client.get('/scrapers/history', { params: { limit: 10 } }),
        client.get('/tenders/auto-scan/history', { params: { limit: 15 } }).catch(() => ({ data: [] })),
      ]);
      setSources(s.data || []);
      setActiveScanners(st.data?.active || []);
      setHistory(h.data || []);
      setAutoScanHistory(ash.data || []);
    } catch (e) {
      toast.error('Failed to load scanner data');
    } finally {
      setLoading(false);
    }
  };

  // Load manufacturer products
  const loadProducts = async () => {
    setLoadingProducts(true);
    try {
      const res = await client.get('/manufacturers/products', { params: { page_size: 500 } });
      setProducts(res.data?.items || []);
    } catch {
      toast.error('Failed to load products from manufacturers catalog');
    } finally {
      setLoadingProducts(false);
    }
  };

  useEffect(() => {
    loadAll();
    loadProducts();
    const interval = setInterval(loadAll, 3000); // Poll every 3 seconds to keep status in sync
    return () => clearInterval(interval);
  }, []);

  // Live Manual Test Scraper call
  const handleTestKeyword = async () => {
    if (!testKeyword.trim()) {
      toast.error('Enter a keyword to test search');
      return;
    }
    setTestingKeyword(true);
    const testId = toast.loading('Testing search query on live portal...', { id: 'test-loader' });
    try {
      const res = await client.post('/scrapers/run/sync', null, {
        params: { portal: testPortal, keyword: testKeyword.trim(), max_pages: 1 }
      });
      const found = res.data?.total_found ?? 0;
      toast.success(`Success! Live test scan completed. Found ${found} matching tenders. Documents queued for extraction.`, { id: 'test-loader', duration: 6000 });
      loadAll();
    } catch (e) {
      toast.error(`Keyword test failed: ${e.message || 'Check connection'}`, { id: 'test-loader' });
    } finally {
      setTestingKeyword(false);
    }
  };

  // Multi-Product scan triggers
  const handleRunMultiScan = async () => {
    const selectedNames = Object.keys(selectedProducts).filter(k => selectedProducts[k]);
    if (selectedNames.length === 0) {
      toast.error('Please select at least one product to run scan.');
      return;
    }
    setRunningMultiScan(true);
    const keywordsParam = selectedNames.join(',');
    try {
      await client.post('/scrapers/run', null, {
        params: { portal: 'gem', keyword: keywordsParam, max_pages: maxPages }
      });
      toast.success(`Scanning initiated sequentially for ${selectedNames.length} products on GeM!`);
      setSelectedProducts({});
    } catch (e) {
      toast.error(e.message || 'Scraper run failed');
    } finally {
      setRunningMultiScan(false);
      loadAll();
    }
  };

  const handleStopScan = async (portalKey) => {
    try {
      await client.post('/scrapers/cancel', null, { params: { portal: portalKey } });
      toast.success(`Cancel request sent to ${portalKey.toUpperCase()} scraper.`);
      loadAll();
    } catch {
      toast.error('Failed to halt scraper execution');
    }
  };

  // Standard Scraper trigger
  const handleScan = async (portalKey) => {
    // Check if any products are selected
    const selectedNames = Object.keys(selectedProducts).filter(k => selectedProducts[k]);
    let activeKeyword = '';
    
    if (selectedNames.length > 0) {
      activeKeyword = selectedNames.join(',');
    } else if (testKeyword.trim()) {
      activeKeyword = testKeyword.trim();
    }

    if (!activeKeyword) {
      toast.error('Please enter a test keyword or select products from the checklist first.');
      return;
    }

    try {
      await client.post('/scrapers/run', null, {
        params: { portal: portalKey, keyword: activeKeyword, max_pages: maxPages }
      });
      toast.success(`Background scan triggered for ${portalKey ? portalKey.toUpperCase() : 'all portals'} matching your search criteria.`);
    } catch (e) {
      toast.error(e.message || 'Scan failed');
    } finally {
      loadAll();
    }
  };

  const handleAddSource = async (e) => {
    e.preventDefault();
    if (!form.name || !form.url || !form.portal_key) {
      toast.error('Please fill in Name, URL and Portal Key.');
      return;
    }
    setAddingCustom(true);
    try {
      await client.post('/scrapers/sources', {
        ...form,
        is_active: true
      });
      toast.success(`${form.name} added to sources`);
      setForm({ name: '', url: '', portal_key: '', description: '' });
      setSelectedPortalKey('');
      loadAll();
    } catch (e) {
      toast.error(e.message || 'Failed to add source');
    } finally {
      setAddingCustom(false);
    }
  };

  const handleDeleteSource = async (id) => {
    if (!confirm('Are you sure you want to delete this tender source?')) return;
    try {
      await client.delete(`/scrapers/sources/${id}`);
      toast.success('Source deleted');
      loadAll();
    } catch (e) {
      toast.error('Failed to delete source');
    }
  };

  const handlePortalSelectChange = (key) => {
    setSelectedPortalKey(key);
    if (key) {
      const portal = GOV_PORTALS.find(p => p.portalKey === key);
      if (portal) {
        setForm({
          name: portal.name,
          url: portal.url,
          portal_key: portal.portalKey,
          description: portal.description
        });
      }
    } else {
      setForm({ name: '', url: '', portal_key: '', description: '' });
    }
  };

  // Filter products list locally
  const filteredProducts = products.filter(p =>
    p.name.toLowerCase().includes(productSearch.toLowerCase()) ||
    (p.category && p.category.toLowerCase().includes(productSearch.toLowerCase()))
  );

  return (
    <>
      <div className="page-header" style={{ marginBottom: 24 }}>
        <div>
          <h1 className="page-title">Scanner Control</h1>
          <p className="page-subtitle">Test keywords, scan products catalog and oversee active scrapers</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost btn-sm" onClick={loadAll}>
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      <AutoScanBanner onScanCompleted={loadAll} />

      {/* 1. Live Scrapers Status Dashboard */}
      {activeScanners.length > 0 && (
        <div className="card mb-5" style={{ borderLeft: '4px solid var(--color-warning-500)', padding: 16, background: 'rgba(245,158,11,0.05)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span className="spinner" style={{ width: 14, height: 14 }} />
              <span style={{ fontWeight: 600, color: 'var(--color-warning-500)', fontSize: 14 }}>
                Active Scraper Running: {activeScanners.map(s => s.toUpperCase()).join(', ')}
              </span>
            </div>
            <div className="flex gap-2">
              {activeScanners.map(s => (
                <button
                  key={s}
                  className="btn btn-sm btn-secondary"
                  style={{ color: 'var(--color-danger-400)', borderColor: 'var(--color-danger-400)', display: 'inline-flex', alignItems: 'center', gap: 6 }}
                  onClick={() => handleStopScan(s)}
                >
                  <StopCircle size={13} /> Stop {s.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr', gap: 20, alignItems: 'start' }}>
        
        {/* Left Side: Verification & Inventory Scan */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          
          {/* A. Manual Keyword Search Verification */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>1. Manual Keyword Search verification</div>
            <div className="card-subtitle" style={{ marginBottom: 14 }}>
              Manually search the portal with a custom term to verify the query filters results correctly.
            </div>
            
            <div style={{ display: 'flex', gap: 10 }}>
              <select
                className="form-input form-select"
                style={{ width: 120, fontSize: 12 }}
                value={testPortal}
                onChange={e => setTestPortal(e.target.value)}
              >
                <option value="gem">GeM</option>
                <option value="cppp">CPPP</option>
              </select>
              <input
                className="form-input"
                style={{ flex: 1, fontSize: 12 }}
                placeholder="Enter test keyword (e.g. wheelchair, UPS, Solar)..."
                value={testKeyword}
                onChange={e => setTestKeyword(e.target.value)}
                disabled={testingKeyword}
              />
              <button
                className="btn btn-primary"
                onClick={handleTestKeyword}
                disabled={testingKeyword}
                style={{ fontSize: 12, padding: '0 16px' }}
              >
                {testingKeyword ? <Loader size={12} className="spinner" /> : <Search size={12} />}
                Test Search
              </button>
            </div>
          </div>

          {/* B. Inventory Product Selection & Scanning */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>2. Manufacturers Products Multi-Product Scan</div>
            <div className="card-subtitle" style={{ marginBottom: 14 }}>
              Select products loaded from your Manufacturers catalog. The crawler will search all chosen terms on GeM.
            </div>

            <div style={{ display: 'flex', gap: 10, marginBottom: 12 }}>
              <div className="search-input-wrapper" style={{ flex: 1 }}>
                <Search size={13} className="search-icon" />
                <input
                  className="form-input"
                  style={{ fontSize: 12 }}
                  placeholder="Filter manufacturer products..."
                  value={productSearch}
                  onChange={e => setProductSearch(e.target.value)}
                />
              </div>
              
              <div style={{ display: 'flex', gap: 6 }}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ fontSize: 11 }}
                  onClick={() => {
                    const next = {};
                    filteredProducts.forEach(p => { next[p.name] = true; });
                    setSelectedProducts(next);
                  }}
                >
                  Select All
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ fontSize: 11 }}
                  onClick={() => setSelectedProducts({})}
                >
                  Clear
                </button>
              </div>
            </div>

            {/* Product selection list */}
            {loadingProducts ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, margin: '10px 0' }}>
                {[1, 2, 3].map(i => <div key={i} className="skeleton" style={{ height: 28, borderRadius: 6 }} />)}
              </div>
            ) : filteredProducts.length === 0 ? (
              <div style={{ padding: '20px 0', textAlign: 'center', fontSize: 12, color: 'var(--text-muted)' }}>
                No products found in manufacturers catalog. Go to Manufacturers to add products.
              </div>
            ) : (
              <div style={{
                maxHeight: 200, overflowY: 'auto', border: '1px solid var(--border-subtle)',
                borderRadius: 8, padding: 8, display: 'flex', flexDirection: 'column', gap: 4,
                background: 'var(--bg-secondary)', marginBottom: 16
              }}>
                {filteredProducts.map(p => {
                  const isChecked = !!selectedProducts[p.name];
                  return (
                    <div
                      key={p.id}
                      onClick={() => setSelectedProducts(prev => ({ ...prev, [p.name]: !isChecked }))}
                      style={{
                        display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px',
                        borderRadius: 6, cursor: 'pointer', transition: 'background 0.1s',
                        background: isChecked ? 'rgba(99,102,241,0.08)' : 'transparent',
                      }}
                      className="hover-bg"
                    >
                      {isChecked ? (
                        <CheckSquare size={14} className="text-primary" />
                      ) : (
                        <Square size={14} className="text-muted" />
                      )}
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 12, fontWeight: 500, color: 'var(--text-primary)' }} className="truncate">{p.name}</div>
                        {p.brand && <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>Brand: {p.brand} · Mfr: {p.manufacturer_name}</div>}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                Pages per scan:
                <select
                  style={{ marginLeft: 6, padding: '2px 8px', borderRadius: 4, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
                  value={maxPages}
                  onChange={e => setMaxPages(Number(e.target.value))}
                >
                  <option value={1}>1 page</option>
                  <option value={2}>2 pages</option>
                  <option value={3}>3 pages</option>
                  <option value={5}>5 pages</option>
                </select>
              </div>
              <button
                className="btn btn-primary"
                onClick={handleRunMultiScan}
                disabled={runningMultiScan || Object.values(selectedProducts).filter(Boolean).length === 0}
                style={{ fontSize: 12 }}
              >
                {runningMultiScan ? <Loader size={12} className="spinner" /> : <Play size={12} />}
                Run Scan ({Object.values(selectedProducts).filter(Boolean).length} selected)
              </button>
            </div>
          </div>

          {/* C. Live Scraper Monitor & Executions List */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 12 }}>Scraper Monitor & Recent Executions</div>
            {history.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center', padding: '16px 0' }}>No scrape history.</div>
            ) : (
              <div className="data-table-wrapper" style={{ margin: '0 -20px -20px -20px' }}>
                <table className="data-table" style={{ fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th style={{ paddingLeft: 20 }}>Portal</th>
                      <th>Status</th>
                      <th>Found / New</th>
                      <th>Date</th>
                      <th style={{ width: 90, paddingRight: 20, textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map(item => {
                      const isRunning = item.status === 'running';
                      return (
                        <tr key={item.id}>
                          <td style={{ paddingLeft: 20 }}>
                            <div style={{ fontWeight: 600 }}>{item.portal_name}</div>
                            <code style={{ fontSize: 10 }}>{item.portal_key}</code>
                          </td>
                          <td>
                            {isRunning ? (
                              <span style={{ color: 'var(--color-warning-500)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <Loader size={11} className="spinner" /> Running
                              </span>
                            ) : item.status === 'success' ? (
                              <span style={{ color: 'var(--color-success-400)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <CheckCircle size={11} /> Success
                              </span>
                            ) : item.status === 'cancelled' ? (
                              <span style={{ color: 'var(--text-muted)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <XCircle size={11} /> Cancelled
                              </span>
                            ) : (
                              <span style={{ color: 'var(--color-danger-400)', display: 'inline-flex', alignItems: 'center', gap: 4 }} title={item.error_message}>
                                <AlertCircle size={11} /> Failed
                              </span>
                            )}
                          </td>
                          <td>
                            {item.tenders_found} found / {item.tenders_new} new
                          </td>
                          <td style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                            {item.started_at ? format(new Date(item.started_at), 'dd MMM, HH:mm') : '—'}
                          </td>
                          <td style={{ paddingRight: 20, textAlign: 'right' }}>
                            {isRunning && (
                              <button
                                className="btn btn-ghost btn-xs text-danger"
                                onClick={() => handleStopScan(item.portal_key)}
                                style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                                title="Stop Scraper Execution"
                              >
                                <StopCircle size={11} /> Stop
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* D. Auto-Scan Catalog History */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 12 }}>Auto-Scan Catalog History</div>
            {autoScanHistory.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center', padding: '16px 0' }}>No auto-scan history found.</div>
            ) : (
              <div className="data-table-wrapper" style={{ margin: '0 -20px -20px -20px' }}>
                <table className="data-table" style={{ fontSize: 12 }}>
                  <thead>
                    <tr>
                      <th style={{ paddingLeft: 20 }}>Date / Time</th>
                      <th>Selected Manufacturers</th>
                      <th>Pages Scanned</th>
                      <th>Tenders Found</th>
                      <th style={{ paddingRight: 20, textAlign: 'right' }}>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {autoScanHistory.map(item => {
                      const isRunning = item.status === 'running';
                      return (
                        <tr key={item.id}>
                          <td style={{ paddingLeft: 20, color: 'var(--text-muted)', fontSize: 11 }}>
                            {item.start_time ? format(new Date(item.start_time), 'dd MMM, HH:mm') : '—'}
                          </td>
                          <td style={{ fontWeight: 600 }}>
                            {item.scanned_by_manufacturer || 'All'}
                          </td>
                          <td>
                            {item.pages_scanned || 0}
                          </td>
                          <td>
                            <span style={{ fontWeight: 600, color: 'var(--color-primary-400)' }}>
                              {item.tenders_found_count || 0}
                            </span>
                          </td>
                          <td style={{ paddingRight: 20, textAlign: 'right' }}>
                            {isRunning ? (
                              <span style={{ color: 'var(--color-warning-500)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <Loader size={11} className="spinner" /> Running
                              </span>
                            ) : item.status === 'completed' || item.status === 'success' ? (
                              <span style={{ color: 'var(--color-success-400)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <CheckCircle size={11} /> Completed
                              </span>
                            ) : item.status === 'cancelled' ? (
                              <span style={{ color: 'var(--text-muted)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                <XCircle size={11} /> Cancelled
                              </span>
                            ) : (
                              <span style={{ color: 'var(--color-danger-400)', display: 'inline-flex', alignItems: 'center', gap: 4 }} title={item.error_message}>
                                <AlertCircle size={11} /> Failed
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Right Side: Portal Sources & Preset Add */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          
          {/* Custom Presets Card */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 12 }}>Configure Target Portals</div>
            <form onSubmit={handleAddSource} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 10 }}>Choose Preset Portal</label>
                <select
                  className="form-input form-select"
                  value={selectedPortalKey}
                  onChange={e => handlePortalSelectChange(e.target.value)}
                  style={{ fontSize: 12 }}
                >
                  <option value="">-- Custom URL --</option>
                  {GOV_PORTALS.map(portal => (
                    <option key={portal.portalKey} value={portal.portalKey}>
                      {portal.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 10 }}>Portal Name</label>
                <input
                  className="form-input"
                  value={form.name}
                  onChange={e => setForm(fm => ({ ...fm, name: e.target.value }))}
                  placeholder="e.g. GeM"
                  required
                  style={{ fontSize: 12 }}
                />
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 10 }}>Portal Key</label>
                <input
                  className="form-input"
                  value={form.portal_key}
                  onChange={e => setForm(fm => ({ ...fm, portal_key: e.target.value }))}
                  placeholder="e.g. gem"
                  required
                  disabled={!!selectedPortalKey}
                  style={{ fontSize: 12 }}
                />
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 10 }}>Portal URL</label>
                <input
                  className="form-input"
                  type="url"
                  value={form.url}
                  onChange={e => setForm(fm => ({ ...fm, url: e.target.value }))}
                  placeholder="https://gem.gov.in"
                  required
                  style={{ fontSize: 12 }}
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary"
                disabled={addingCustom}
                style={{ marginTop: 6, justifyContent: 'center', fontSize: 12 }}
              >
                {addingCustom ? <Loader size={12} className="spinner" /> : <Plus size={12} />}
                Register Portal Source
              </button>
            </form>
          </div>

          {/* Registered Portals List */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 14, fontWeight: 700, marginBottom: 12 }}>Configured Sources</div>
            {loading ? (
              <div className="skeleton" style={{ height: 60 }} />
            ) : sources.length === 0 ? (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center' }}>No sources configured.</div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {sources.map(source => (
                  <div
                    key={source.id}
                    style={{
                      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                      padding: 10, background: 'var(--bg-secondary)', borderRadius: 8,
                      border: '1px solid var(--border-subtle)'
                    }}
                  >
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div style={{ fontSize: 12, fontWeight: 600 }} className="truncate">{source.name}</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>Key: <code>{source.portal_key}</code> · Bids: {source.total_scraped || 0}</div>
                    </div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        className="btn btn-secondary btn-sm"
                        style={{ padding: '4px 8px', fontSize: 11 }}
                        onClick={() => handleScan(source.portal_key)}
                        disabled={activeScanners.includes(source.portal_key)}
                      >
                        Scan
                      </button>
                      <button
                        className="btn btn-ghost btn-sm text-danger"
                        style={{ padding: 4 }}
                        onClick={() => handleDeleteSource(source.id)}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
