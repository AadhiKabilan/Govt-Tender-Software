import { useEffect, useState, useCallback, useRef } from 'react';
import { Play, Loader, CheckCircle, StopCircle, Zap, Settings2 } from 'lucide-react';
import toast from 'react-hot-toast';
import client from '../../api/client';

export default function AutoScanBanner({ onScanCompleted }) {
  const [status, setStatus] = useState({
    is_scanning: false,
    current_product: '',
    total_scanned: 0,
    total_products: 0,
    new_tenders_found: 0,
    updated_tenders: 0,
    status: 'idle',
    error: null,
  });
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [showConfig, setShowConfig] = useState(false);

  // Scan controls
  const [scanScope, setScanScope] = useState('all'); // 'all' | 'specific'
  const [manufacturers, setManufacturers] = useState([]);
  const [selectedManufacturers, setSelectedManufacturers] = useState([]);
  const [maxPages, setMaxPages] = useState('3'); // '3' | '5' | '0' (0 = All Pages)

  const prevScanningRef = useRef(false);
  const onScanCompletedRef = useRef(onScanCompleted);

  useEffect(() => {
    onScanCompletedRef.current = onScanCompleted;
  }, [onScanCompleted]);

  useEffect(() => {
    client.get('/manufacturers').then(res => {
      setManufacturers(res.data?.items || res.data || []);
    }).catch(() => {});
  }, []);

  const fetchStatus = useCallback(async () => {
    try {
      const res = await client.get('/tenders/auto-scan/status');
      if (res.data) {
        const wasScanning = prevScanningRef.current;
        const isNowScanning = Boolean(res.data.is_scanning);
        prevScanningRef.current = isNowScanning;

        setStatus(res.data);

        // Only trigger callback ONCE when scan transitions from active (true) to completed (false)
        if (wasScanning && !isNowScanning && onScanCompletedRef.current) {
          onScanCompletedRef.current();
        }
      }
    } catch {
      // silently ignore polling errors
    }
  }, []);

  useEffect(() => {
    fetchStatus();
  }, [fetchStatus]);

  useEffect(() => {
    if (!status.is_scanning) {
      return undefined;
    }

    const interval = setInterval(() => {
      fetchStatus();
    }, 3000);

    return () => clearInterval(interval);
  }, [status.is_scanning, fetchStatus]);

  const handleStart = async () => {
    if (scanScope === 'specific' && selectedManufacturers.length === 0) {
      toast.error('Please select at least one manufacturer');
      return;
    }
    setStarting(true);
    try {
      const payload = {
        max_pages: maxPages === '0' ? null : parseInt(maxPages, 10),
        manufacturer_ids: scanScope === 'specific' ? selectedManufacturers : null,
      };
      const res = await client.post('/tenders/auto-scan/start', payload);
      toast.success('Auto-scan started in background');
      if (res.data?.current_status) {
        setStatus(res.data.current_status);
      } else {
        await fetchStatus();
      }
      setShowConfig(false);
    } catch (err) {
      toast.error(err.message || 'Failed to start auto-scan');
    } finally {
      setStarting(false);
    }
  };

  const handleStop = async () => {
    setStopping(true);
    try {
      await client.post('/tenders/auto-scan/stop');
      toast.success('Stopping auto-scan...');
      await fetchStatus();
    } catch (err) {
      toast.error('Failed to stop auto-scan');
    } finally {
      setStopping(false);
    }
  };

  const toggleManufacturer = (id) => {
    setSelectedManufacturers(prev =>
      prev.includes(id) ? prev.filter(item => item !== id) : [...prev, id]
    );
  };

  const isScanning = status.is_scanning;
  const currentNum = Math.min(
    status.total_scanned + 1,
    Math.max(1, status.total_products)
  );
  const progressPct =
    status.total_products > 0
      ? Math.min(100, Math.round((status.total_scanned / status.total_products) * 100))
      : 0;

  return (
    <div style={{ marginBottom: 20 }}>
      {/* Top Banner Control Row */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <button
            className="btn btn-primary"
            onClick={handleStart}
            disabled={isScanning || starting}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '8px 16px',
              borderRadius: 8,
              fontWeight: 600,
              background: isScanning
                ? 'var(--bg-tertiary)'
                : 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)',
              color: '#ffffff',
              boxShadow: isScanning ? 'none' : '0 4px 12px rgba(37, 99, 235, 0.25)',
              cursor: isScanning ? 'not-allowed' : 'pointer',
              border: 'none',
              transition: 'all 0.2s ease',
            }}
          >
            {isScanning || starting ? (
              <>
                <Loader size={16} className="animate-spin" />
                <span>Scanning Catalog...</span>
              </>
            ) : (
              <>
                <Play size={16} fill="currentColor" />
                <span>Start Auto-Scan</span>
              </>
            )}
          </button>

          {!isScanning && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => setShowConfig(!showConfig)}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '6px 12px',
                borderRadius: 8,
                border: '1px solid var(--border-color)',
              }}
            >
              <Settings2 size={15} />
              <span>
                Scope: {scanScope === 'all' ? 'All Mfrs' : `${selectedManufacturers.length} Mfrs`} •{' '}
                {maxPages === '0' ? 'All Pages' : `${maxPages} Pages`}
              </span>
            </button>
          )}

          {isScanning && (
            <button
              className="btn"
              onClick={handleStop}
              disabled={stopping}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                backgroundColor: '#ef4444',
                color: '#ffffff',
                fontWeight: 600,
                padding: '6px 14px',
                borderRadius: 8,
                border: 'none',
              }}
            >
              <StopCircle size={16} />
              <span>{stopping ? 'Stopping...' : 'Stop/Cancel Scan'}</span>
            </button>
          )}
        </div>

        {/* Completion Summary Badge */}
        {!isScanning && status.status === 'complete' && (
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '6px 12px',
              borderRadius: 20,
              backgroundColor: 'rgba(16, 185, 129, 0.12)',
              color: '#10b981',
              fontSize: '0.825rem',
              fontWeight: 600,
              border: '1px solid rgba(16, 185, 129, 0.25)',
            }}
          >
            <CheckCircle size={14} />
            <span>
              Last Auto-Scan Complete: {status.new_tenders_found} new tenders, {status.updated_tenders} updated
            </span>
          </div>
        )}
      </div>

      {/* Config Panel */}
      {showConfig && !isScanning && (
        <div
          style={{
            marginTop: 12,
            padding: 16,
            borderRadius: 12,
            backgroundColor: 'var(--bg-secondary)',
            border: '1px solid var(--border-color)',
            display: 'flex',
            flexDirection: 'column',
            gap: 14,
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 24 }}>
            {/* Scan Scope Radio */}
            <div>
              <div style={{ fontWeight: 600, fontSize: '0.85rem', marginBottom: 8 }}>
                1. Scan Scope
              </div>
              <div style={{ display: 'flex', gap: 14 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.85rem', cursor: 'pointer' }}>
                  <input
                    type="radio"
                    name="scanScope"
                    checked={scanScope === 'all'}
                    onChange={() => setScanScope('all')}
                  />
                  All Manufacturers
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.85rem', cursor: 'pointer' }}>
                  <input
                    type="radio"
                    name="scanScope"
                    checked={scanScope === 'specific'}
                    onChange={() => setScanScope('specific')}
                  />
                  Specific Manufacturers
                </label>
              </div>

              {scanScope === 'specific' && (
                <div
                  style={{
                    marginTop: 10,
                    maxHeight: 120,
                    overflowY: 'auto',
                    border: '1px solid var(--border-color)',
                    borderRadius: 8,
                    padding: 8,
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: 8,
                  }}
                >
                  {manufacturers.length === 0 ? (
                    <span className="text-xs text-muted">No manufacturers loaded</span>
                  ) : (
                    manufacturers.map(m => (
                      <label
                        key={m.id}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          fontSize: '0.8rem',
                          padding: '4px 8px',
                          borderRadius: 6,
                          backgroundColor: selectedManufacturers.includes(m.id)
                            ? 'rgba(59, 130, 246, 0.15)'
                            : 'transparent',
                          cursor: 'pointer',
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={selectedManufacturers.includes(m.id)}
                          onChange={() => toggleManufacturer(m.id)}
                        />
                        {m.name}
                      </label>
                    ))
                  )}
                </div>
              )}
            </div>

            {/* Page Limit Selector */}
            <div>
              <div style={{ fontWeight: 600, fontSize: '0.85rem', marginBottom: 8 }}>
                2. Page Limit Per Product
              </div>
              <div style={{ display: 'flex', gap: 14 }}>
                {[
                  { value: '3', label: '3 Pages (Fast)' },
                  { value: '5', label: '5 Pages' },
                  { value: '0', label: 'All Pages (Slow)' },
                ].map(opt => (
                  <label
                    key={opt.value}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: '0.85rem',
                      cursor: 'pointer',
                    }}
                  >
                    <input
                      type="radio"
                      name="maxPages"
                      checked={maxPages === opt.value}
                      onChange={() => setMaxPages(opt.value)}
                    />
                    {opt.label}
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Active Progress Card while Auto-Scan is running */}
      {isScanning && (
        <div
          style={{
            marginTop: 14,
            padding: 16,
            borderRadius: 12,
            background: 'linear-gradient(135deg, rgba(30, 41, 59, 0.85) 0%, rgba(15, 23, 42, 0.95) 100%)',
            border: '1px solid rgba(59, 130, 246, 0.3)',
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.25)',
            color: '#ffffff',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: 8,
              marginBottom: 10,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div
                style={{
                  width: 32,
                  height: 32,
                  borderRadius: 8,
                  backgroundColor: 'rgba(59, 130, 246, 0.2)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Zap size={18} color="#60a5fa" />
              </div>
              <div>
                <div style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                  Scanning product {currentNum} of {status.total_products || '...'}: {status.current_product || 'Loading...'}
                </div>
                <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
                  Live GeM direct API catalog scan in progress...
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              <button
                className="btn btn-sm"
                onClick={handleStop}
                disabled={stopping}
                style={{
                  backgroundColor: '#ef4444',
                  color: '#ffffff',
                  fontWeight: 600,
                  border: 'none',
                  borderRadius: 6,
                  padding: '4px 10px',
                }}
              >
                <StopCircle size={14} style={{ marginRight: 4 }} />
                {stopping ? 'Stopping...' : 'Stop/Cancel Scan'}
              </button>
              <div style={{ textAlign: 'right' }}>
                <div style={{ fontSize: '0.85rem', fontWeight: 600, color: '#34d399' }}>
                  +{status.new_tenders_found} New Tenders
                </div>
                <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
                  {status.updated_tenders} Updated
                </div>
              </div>
              <div
                style={{
                  padding: '4px 10px',
                  borderRadius: 12,
                  background: 'rgba(59, 130, 246, 0.2)',
                  color: '#60a5fa',
                  fontSize: '0.75rem',
                  fontWeight: 700,
                }}
              >
                {progressPct}%
              </div>
            </div>
          </div>

          {/* Progress Bar */}
          <div
            style={{
              width: '100%',
              height: 8,
              backgroundColor: 'rgba(255, 255, 255, 0.1)',
              borderRadius: 999,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: `${progressPct}%`,
                height: '100%',
                background: 'linear-gradient(90deg, #3b82f6 0%, #10b981 100%)',
                borderRadius: 999,
                transition: 'width 0.4s ease',
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
