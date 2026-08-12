import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Star, ExternalLink, Brain, Loader, CheckCircle, FileText, Trash2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { StatusBadge, ScoreBadge } from '../components/ui/Badge';
import client from '../api/client';
import { format } from 'date-fns';

export default function TenderDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [tender, setTender] = useState(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [deleting, setDeleting] = useState(false);

  // Manual analysis states
  const [manualNotes, setManualNotes] = useState('');
  const [userScore, setUserScore] = useState('');
  const [savingManual, setSavingManual] = useState(false);

  const load = async () => {
    try {
      const r = await client.get(`/tenders/${id}`);
      setTender(r.data);
      if (r.data.analysis) {
        setManualNotes(r.data.analysis.manual_notes || '');
        setUserScore(r.data.analysis.user_score != null ? r.data.analysis.user_score.toString() : '');
      }
    } catch {
      toast.error('Tender not found');
      navigate('/tenders');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [id]);

  const handleAnalyze = async () => {
    setAnalyzing(true);
    try {
      const r = await client.post(`/tenders/${id}/analyze`);
      setTender(r.data);
      toast.success('Local AI analysis completed');
    } catch (e) {
      toast.error(e.message || 'Analysis failed');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleDelete = async () => {
    if (!confirm('Are you sure you want to delete this scanned tender? This will also remove the downloaded document.')) return;
    setDeleting(true);
    try {
      await client.delete(`/tenders/${id}`);
      toast.success('Tender deleted');
      navigate('/tenders');
    } catch (err) {
      toast.error('Failed to delete tender');
      setDeleting(false);
    }
  };

  const handleSaveManual = async () => {
    setSavingManual(true);
    try {
      const payload = {
        manual_notes: manualNotes,
        user_score: userScore !== '' ? parseFloat(userScore) : null
      };
      const r = await client.put(`/tenders/${id}/analysis/manual`, payload);
      setTender(r.data);
      toast.success('Observation saved');
    } catch (e) {
      toast.error('Failed to save notes');
    } finally {
      setSavingManual(false);
    }
  };

  const handleStar = async () => {
    try {
      await client.patch(`/tenders/${id}/star`);
      load();
    } catch {
      toast.error('Failed to update starred status');
    }
  };

  if (loading) return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {[1, 2, 3, 4].map(i => (
        <div key={i} className="skeleton" style={{ height: 48, borderRadius: 8 }} />
      ))}
    </div>
  );

  if (!tender) return null;
  const analysis = tender.analysis;

  return (
    <>
      {/* Header */}
      <div className="page-header" style={{ marginBottom: 20 }}>
        <div>
          <div className="flex items-center gap-3 mb-2">
            <button className="btn btn-ghost btn-sm" onClick={() => navigate('/tenders')} style={{ paddingLeft: 0 }}>
              <ArrowLeft size={14} /> Back to Tenders
            </button>
            <StatusBadge status={tender.status} />
            <button className="btn btn-ghost btn-sm" onClick={handleStar} style={{ padding: 4 }}>
              <Star size={14} fill={tender.is_starred ? 'var(--color-warning-400)' : 'none'} color={tender.is_starred ? 'var(--color-warning-400)' : 'var(--text-muted)'} />
            </button>
          </div>
          <h1 className="page-title" style={{ fontSize: 18, fontWeight: 700 }}>{tender.title}</h1>
          <p className="page-subtitle" style={{ fontSize: 13, color: 'var(--text-muted)' }}>
            {tender.source_name || 'Portal Source'} · {tender.department || 'No department listed'}
          </p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost btn-sm text-danger" onClick={handleDelete} disabled={deleting} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, paddingRight: 10 }}>
            {deleting ? <Loader size={13} className="spinner" /> : <Trash2 size={13} />}
            Delete Tender
          </button>
          <a href={tender.tender_url} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <ExternalLink size={13} /> Original Link
          </a>
          <button className="btn btn-primary btn-sm" onClick={handleAnalyze} disabled={analyzing} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            {analyzing ? <Loader size={13} className="spinner" /> : <Brain size={13} />}
            Run AI Analysis
          </button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20, alignItems: 'start' }}>
        {/* Left Side: General Tender Specs */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 15, marginBottom: 14 }}>Tender Information</div>
            
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">Bid Number / ID</span>
                <span className="font-medium">{tender.bid_number || tender.external_id || '—'}</span>
              </div>
              {tender.ministry && (
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                  <span className="text-secondary">Ministry</span>
                  <span className="font-medium">{tender.ministry}</span>
                </div>
              )}
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">Department</span>
                <span className="font-medium">{tender.department || '—'}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">State/Location</span>
                <span className="font-medium">{tender.state || '—'}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">Category</span>
                <span className="font-medium">{tender.category || '—'}</span>
              </div>
              {tender.quantity > 0 && (
                <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                  <span className="text-secondary">Quantity</span>
                  <span className="font-medium">{tender.quantity.toLocaleString('en-IN')}</span>
                </div>
              )}
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">Estimated Value</span>
                <span className="font-medium">{tender.estimated_value ? `₹${tender.estimated_value.toLocaleString('en-IN')}` : '—'}</span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 8, fontSize: 13 }}>
                <span className="text-secondary">End Date / Closing</span>
                <span className="font-medium" style={{ color: 'var(--color-danger-400)' }}>
                  {(tender.end_date || tender.closing_date) ? format(new Date(tender.end_date || tender.closing_date), 'dd MMM yyyy, HH:mm') : '—'}
                </span>
              </div>
            </div>

            {tender.description && (
              <div style={{ marginTop: 16 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-muted)', marginBottom: 6, textTransform: 'uppercase' }}>Description</div>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.6, whiteSpace: 'pre-wrap' }}>
                  {tender.description}
                </div>
              </div>
            )}
          </div>

          {/* Document Content View */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 15, marginBottom: 14 }}>Tender Specifications Text</div>
            {tender.tender_document_text ? (
              <div style={{
                maxHeight: 240, overflowY: 'auto', fontSize: 12, lineHeight: 1.6,
                padding: 12, background: 'var(--bg-secondary)', borderRadius: 8,
                border: '1px solid var(--border-subtle)', whiteSpace: 'pre-wrap', color: 'var(--text-secondary)'
              }}>
                {tender.tender_document_text}
              </div>
            ) : (
              <div className="empty-state" style={{ padding: '24px 0', textAlign: 'center' }}>
                <FileText size={24} style={{ color: 'var(--text-tertiary)', marginBottom: 8 }} />
                <p className="text-secondary text-sm">No specs text extracted. Scanner pulls PDF text during collection.</p>
              </div>
            )}
          </div>
        </div>

        {/* Right Side: AI Analysis Panel */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          {/* AI Analysis Summary */}
          <div className="card" style={{ padding: 20 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <div className="card-title" style={{ fontSize: 15, margin: 0 }}>AI Compatibility Assessment</div>
              {analysis && <ScoreBadge score={analysis.suitability_score} />}
            </div>

            {!analysis ? (
              <div className="empty-state" style={{ padding: '32px 0', textAlign: 'center' }}>
                <Brain size={32} style={{ color: 'var(--text-tertiary)', marginBottom: 12, opacity: 0.5 }} />
                <p className="text-secondary text-sm">Tender has not been analyzed yet.</p>
                <button className="btn btn-secondary btn-sm mt-3" onClick={handleAnalyze} disabled={analyzing}>
                  {analyzing ? <Loader size={12} className="spinner" /> : <Brain size={12} />} Run AI Analysis
                </button>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                {analysis.summary && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>Executive Summary</div>
                    <p style={{ fontSize: 13, lineHeight: 1.6, color: 'var(--text-primary)', margin: 0 }}>{analysis.summary}</p>
                  </div>
                )}

                {analysis.matching_products?.length > 0 && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 6 }}>Matched Products</div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {analysis.matching_products.map((p, i) => (
                        <span key={i} style={{ fontSize: 12, padding: '3px 8px', borderRadius: 4, background: 'rgba(16,185,129,0.12)', color: 'var(--color-success-400)', border: '1px solid rgba(16,185,129,0.2)' }}>
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {analysis.eligibility && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>Key Qualifications</div>
                    <p style={{ fontSize: 13, lineHeight: 1.5, color: 'var(--text-secondary)', margin: 0 }}>{analysis.eligibility}</p>
                  </div>
                )}

                {analysis.risk_analysis && (
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 4 }}>Gap & Risk Assessment</div>
                    <p style={{ fontSize: 13, lineHeight: 1.5, color: 'var(--text-secondary)', margin: 0 }}>{analysis.risk_analysis}</p>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Simple Notes and Observations */}
          <div className="card" style={{ padding: 20 }}>
            <div className="card-title" style={{ fontSize: 15, marginBottom: 12 }}>Internal Observations</div>
            <form onSubmit={e => { e.preventDefault(); handleSaveManual(); }} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 11 }}>Internal Suitability Rating (0 - 100)</label>
                <input
                  type="number"
                  className="form-input"
                  placeholder="e.g. 90"
                  value={userScore}
                  onChange={e => setUserScore(e.target.value)}
                  style={{ fontSize: 12 }}
                />
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" style={{ fontSize: 11 }}>Notes / Actions Required</label>
                <textarea
                  className="form-input"
                  rows={3}
                  placeholder="Enter comments, target team member, or follow-ups..."
                  value={manualNotes}
                  onChange={e => setManualNotes(e.target.value)}
                  style={{ fontSize: 12 }}
                />
              </div>
              <button type="submit" className="btn btn-secondary btn-sm" disabled={savingManual} style={{ alignSelf: 'flex-end' }}>
                {savingManual ? <Loader size={12} className="spinner" /> : <CheckCircle size={12} />} Save Observation
              </button>
            </form>
          </div>
        </div>
      </div>
    </>
  );
}
