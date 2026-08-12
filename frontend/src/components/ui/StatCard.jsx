export default function StatCard({ icon: Icon, iconClass = 'stat-icon-indigo', value, label, change, changeType }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${iconClass}`}>
        <Icon size={22} />
      </div>
      <div className="stat-body">
        <div className="stat-value">{value ?? '—'}</div>
        <div className="stat-label">{label}</div>
        {change != null && (
          <div className={`stat-change ${changeType || 'up'}`}>
            {changeType === 'down' ? '↓' : '↑'} {change}
          </div>
        )}
      </div>
    </div>
  );
}
