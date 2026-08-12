export default function Badge({ children, variant = 'open' }) {
  return <span className={`badge badge-${variant}`}>{children}</span>;
}

export function StatusBadge({ status }) {
  const map = {
    open:      { label: 'Open',      variant: 'open' },
    closed:    { label: 'Closed',    variant: 'closed' },
    awarded:   { label: 'Awarded',   variant: 'awarded' },
    cancelled: { label: 'Cancelled', variant: 'closed' },
  };
  const { label, variant } = map[status?.toLowerCase()] || { label: status || 'Unknown', variant: 'open' };
  return <Badge variant={variant}>{label}</Badge>;
}

export function RiskBadge({ level }) {
  const map = {
    low:    { label: 'Low Risk',    variant: 'low' },
    medium: { label: 'Medium Risk', variant: 'medium' },
    high:   { label: 'High Risk',   variant: 'high' },
  };
  const { label, variant } = map[level?.toLowerCase()] || { label: level || 'Unknown', variant: 'medium' };
  return <Badge variant={variant}>{label}</Badge>;
}

export function ScoreBadge({ score }) {
  if (score == null) return <span className="text-muted text-xs">—</span>;
  // Normalise: Ollama stores 0-100 integers; legacy AI uses 0.0-1.0 floats
  const pct = score > 1 ? Math.round(score) : Math.round(score * 100);
  const variant = pct >= 70 ? 'open' : pct >= 40 ? 'medium' : 'closed';
  return <Badge variant={variant}>{pct}%</Badge>;
}
