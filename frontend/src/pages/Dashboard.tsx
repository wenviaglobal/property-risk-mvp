import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { listCases, getDashboardStats, PropertyCase, DashboardStats } from '../services/api';
import { FileText, AlertTriangle, ShieldCheck, ShieldAlert, Clock, XCircle, TrendingUp, BarChart3 } from 'lucide-react';
import { useToast } from '../components/ui/Toast';

function StatCard({ label, value, sub, icon: Icon, color }: {
  label: string; value: number | string; sub?: string; icon: React.ElementType; color: string;
}) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 sm:p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-slate-500">{label}</p>
          <p className="text-2xl sm:text-3xl font-bold mt-1">{value}</p>
          {sub && <p className="text-xs text-slate-400 mt-0.5">{sub}</p>}
        </div>
        <div className={`p-2.5 sm:p-3 rounded-lg ${color}`}>
          <Icon className="h-5 w-5 sm:h-6 sm:w-6 text-white" />
        </div>
      </div>
    </div>
  );
}

function DonutChart({ high, medium, low }: { high: number; medium: number; low: number }) {
  const total = high + medium + low;
  if (total === 0) {
    return (
      <div className="flex items-center justify-center h-48 text-slate-400 text-sm">
        No completed cases yet
      </div>
    );
  }

  const radius = 70;
  const strokeWidth = 20;
  const cx = 100;
  const cy = 100;
  const circumference = 2 * Math.PI * radius;

  const segments = [
    { value: high, color: '#ef4444', label: 'High' },
    { value: medium, color: '#eab308', label: 'Medium' },
    { value: low, color: '#22c55e', label: 'Low' },
  ].filter(s => s.value > 0);

  let offset = 0;
  const paths = segments.map((seg) => {
    const pct = seg.value / total;
    const dashLen = pct * circumference;
    const dashGap = circumference - dashLen;
    const el = (
      <circle
        key={seg.label}
        cx={cx}
        cy={cy}
        r={radius}
        fill="none"
        stroke={seg.color}
        strokeWidth={strokeWidth}
        strokeDasharray={`${dashLen} ${dashGap}`}
        strokeDashoffset={-offset}
        strokeLinecap="butt"
        transform={`rotate(-90 ${cx} ${cy})`}
      />
    );
    offset += dashLen;
    return el;
  });

  return (
    <div className="flex flex-col sm:flex-row items-center gap-4 sm:gap-6">
      <svg width="200" height="200" viewBox="0 0 200 200" className="shrink-0">
        <circle cx={cx} cy={cy} r={radius} fill="none" stroke="#f1f5f9" strokeWidth={strokeWidth} />
        {paths}
        <text x={cx} y={cy - 8} textAnchor="middle" className="text-2xl font-bold" fill="#1e293b" fontSize="28">
          {total}
        </text>
        <text x={cx} y={cy + 14} textAnchor="middle" fill="#94a3b8" fontSize="12">
          cases
        </text>
      </svg>
      <div className="flex sm:flex-col gap-3 sm:gap-2">
        {segments.map(seg => (
          <div key={seg.label} className="flex items-center gap-2">
            <div className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: seg.color }} />
            <span className="text-sm text-slate-600">
              {seg.label}: <span className="font-semibold">{seg.value}</span>
              <span className="text-slate-400 ml-1">({Math.round(seg.value / total * 100)}%)</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function TrendChart({ trend }: { trend: DashboardStats['monthly_trend'] }) {
  if (trend.length === 0) return null;

  const maxTotal = Math.max(...trend.map(t => t.total), 1);
  const barMaxHeight = 100;

  return (
    <div>
      <div className="flex items-end gap-2 sm:gap-3" style={{ height: barMaxHeight + 30 }}>
        {trend.map(t => {
          const h = (t.total / maxTotal) * barMaxHeight;
          const hHigh = t.total > 0 ? (t.high / t.total) * h : 0;
          const hMed = t.total > 0 ? (t.medium / t.total) * h : 0;
          const hLow = h - hHigh - hMed;
          const monthLabel = t.month.split('-')[1];
          const monthNames: Record<string, string> = {
            '01': 'Jan', '02': 'Feb', '03': 'Mar', '04': 'Apr',
            '05': 'May', '06': 'Jun', '07': 'Jul', '08': 'Aug',
            '09': 'Sep', '10': 'Oct', '11': 'Nov', '12': 'Dec',
          };
          return (
            <div key={t.month} className="flex flex-col items-center flex-1">
              <span className="text-xs text-slate-500 mb-1">{t.total}</span>
              <div className="w-full flex flex-col rounded-t overflow-hidden" style={{ height: Math.max(h, 2) }}>
                {hHigh > 0 && <div className="bg-red-400" style={{ height: hHigh }} />}
                {hMed > 0 && <div className="bg-yellow-400" style={{ height: hMed }} />}
                {hLow > 0 && <div className="bg-green-400" style={{ height: hLow }} />}
              </div>
              <span className="text-xs text-slate-400 mt-1">{monthNames[monthLabel] || monthLabel}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function RiskBadge({ level }: { level: string }) {
  const styles: Record<string, string> = {
    low: 'bg-green-100 text-green-700',
    medium: 'bg-yellow-100 text-yellow-700',
    high: 'bg-red-100 text-red-700',
    unknown: 'bg-slate-100 text-slate-500',
  };
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${styles[level] || styles.unknown}`}>
      {level.toUpperCase()}
    </span>
  );
}

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: 'bg-green-100 text-green-700',
    processing: 'bg-blue-100 text-blue-700',
    pending: 'bg-slate-100 text-slate-500',
    failed: 'bg-red-100 text-red-700',
  };
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${styles[status] || styles.pending}`}>
      {status.toUpperCase()}
    </span>
  );
}

export default function Dashboard() {
  const { addToast } = useToast();
  const [cases, setCases] = useState<PropertyCase[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    Promise.all([
      listCases(0, 10),
      getDashboardStats(),
    ]).then(([caseData, statsData]) => {
      if (!mounted) return;
      setCases(caseData.cases);
      setStats(statsData);
      setLoading(false);
    }).catch((err) => {
      if (!mounted) return;
      const msg = err?.response?.data?.detail || err?.message || 'Failed to load dashboard';
      setError(msg);
      addToast(msg, 'error');
      setLoading(false);
    });
    return () => { mounted = false; };
  }, []);

  const rd = stats?.risk_distribution || { high: 0, medium: 0, low: 0 };

  return (
    <div>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="text-slate-500 mt-1">Property risk analysis overview</p>
        </div>
        <Link
          to="/upload"
          className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-blue-700 transition-colors text-center"
        >
          + New Analysis
        </Link>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-20" role="status" aria-label="Loading dashboard">
          <Clock className="h-5 w-5 animate-spin text-slate-400 mr-2" />
          <span className="text-slate-500">Loading dashboard...</span>
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center py-20" role="alert">
          <XCircle className="h-10 w-10 text-red-400 mb-3" />
          <p className="text-red-600 font-medium">Failed to load dashboard</p>
          <p className="text-sm text-slate-500 mt-1">{error}</p>
          <button onClick={() => window.location.reload()} className="mt-3 text-sm text-blue-600 hover:underline">
            Try again
          </button>
        </div>
      ) : (
        <>
          {/* Stats Grid */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-6">
            <StatCard
              label="Total Cases"
              value={stats?.total_cases || 0}
              icon={FileText}
              color="bg-blue-500"
            />
            <StatCard
              label="High Risk"
              value={rd.high}
              sub={stats?.completed ? `${Math.round(rd.high / stats.completed * 100)}% of completed` : undefined}
              icon={ShieldAlert}
              color="bg-red-500"
            />
            <StatCard
              label="Medium Risk"
              value={rd.medium}
              sub={stats?.completed ? `${Math.round(rd.medium / stats.completed * 100)}% of completed` : undefined}
              icon={AlertTriangle}
              color="bg-yellow-500"
            />
            <StatCard
              label="Low Risk"
              value={rd.low}
              sub={stats?.completed ? `${Math.round(rd.low / stats.completed * 100)}% of completed` : undefined}
              icon={ShieldCheck}
              color="bg-green-500"
            />
          </div>

          {/* Charts Row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6 mb-6">
            {/* Risk Distribution Donut */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
              <h3 className="text-sm font-semibold text-slate-900 mb-4 flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-slate-400" /> Risk Distribution
              </h3>
              <DonutChart high={rd.high} medium={rd.medium} low={rd.low} />
            </div>

            {/* Monthly Trend */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
              <h3 className="text-sm font-semibold text-slate-900 mb-4 flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-slate-400" /> Monthly Trend
              </h3>
              {stats?.monthly_trend && stats.monthly_trend.length > 0 ? (
                <TrendChart trend={stats.monthly_trend} />
              ) : (
                <div className="flex items-center justify-center h-32 text-slate-400 text-sm">
                  Not enough data yet
                </div>
              )}
              {stats && (
                <div className="flex flex-wrap gap-4 mt-4 pt-3 border-t border-slate-100">
                  <div className="text-center">
                    <p className="text-lg font-bold text-slate-900">{stats.avg_score}</p>
                    <p className="text-xs text-slate-500">Avg Score</p>
                  </div>
                  <div className="text-center">
                    <p className="text-lg font-bold text-slate-900">{stats.avg_confidence}%</p>
                    <p className="text-xs text-slate-500">Avg OCR Confidence</p>
                  </div>
                  <div className="text-center">
                    <p className="text-lg font-bold text-slate-900">{stats.completed}</p>
                    <p className="text-xs text-slate-500">Completed</p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Recent Cases */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 sm:px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-900">Recent Cases</h2>
              <Link to="/cases" className="text-sm text-blue-600 hover:underline">View All</Link>
            </div>

            {cases.length === 0 ? (
              <div className="text-center py-12">
                <FileText className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                <p className="text-slate-500">No cases yet. Upload documents to get started.</p>
                <Link to="/upload" className="text-blue-600 text-sm font-medium hover:underline mt-2 inline-block">
                  Upload Documents
                </Link>
              </div>
            ) : (
              <>
                {/* Mobile card view */}
                <div className="sm:hidden divide-y divide-slate-200">
                  {cases.map(c => (
                    <Link key={c.id} to={`/cases/${c.id}`} className="block p-4 hover:bg-slate-50">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-mono font-medium text-slate-900">#{c.id}</span>
                        <RiskBadge level={c.risk_level} />
                      </div>
                      <div className="flex items-center justify-between text-sm">
                        <StatusBadge status={c.status} />
                        <span className="font-medium">{c.risk_score}/100</span>
                      </div>
                      {c.created_at && (
                        <p className="text-xs text-slate-400 mt-2">
                          {new Date(c.created_at).toLocaleDateString()}
                        </p>
                      )}
                    </Link>
                  ))}
                </div>

                {/* Desktop table view */}
                <div className="hidden sm:block overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-slate-50">
                      <tr>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">ID</th>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Status</th>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Risk Level</th>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Score</th>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Created</th>
                        <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase"><span className="sr-only">Actions</span></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {cases.map(c => (
                        <tr key={c.id} className="hover:bg-slate-50">
                          <td className="px-4 lg:px-6 py-4 text-sm font-mono text-slate-900">#{c.id}</td>
                          <td className="px-4 lg:px-6 py-4"><StatusBadge status={c.status} /></td>
                          <td className="px-4 lg:px-6 py-4"><RiskBadge level={c.risk_level} /></td>
                          <td className="px-4 lg:px-6 py-4 text-sm text-slate-700">{c.risk_score}/100</td>
                          <td className="px-4 lg:px-6 py-4 text-sm text-slate-500">
                            {c.created_at ? new Date(c.created_at).toLocaleDateString() : '-'}
                          </td>
                          <td className="px-4 lg:px-6 py-4">
                            <Link to={`/cases/${c.id}`} className="text-blue-600 text-sm font-medium hover:underline">
                              View Report
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
