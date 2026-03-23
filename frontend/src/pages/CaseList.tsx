import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { listCases, PropertyCase } from '../services/api';
import { Clock, FileText, XCircle, Filter, Search } from 'lucide-react';
import { useToast } from '../components/ui/Toast';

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

const RISK_OPTIONS = [
  { value: '', label: 'All Risks' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
];

const STATUS_OPTIONS = [
  { value: '', label: 'All Statuses' },
  { value: 'completed', label: 'Completed' },
  { value: 'processing', label: 'Processing' },
  { value: 'pending', label: 'Pending' },
  { value: 'failed', label: 'Failed' },
];

export default function CaseList() {
  const { addToast } = useToast();
  const [cases, setCases] = useState<PropertyCase[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [riskFilter, setRiskFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const pageSize = 20;

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError(null);

    const filters: { risk_level?: string; status?: string; search?: string } = {};
    if (riskFilter) filters.risk_level = riskFilter;
    if (statusFilter) filters.status = statusFilter;
    if (searchQuery) filters.search = searchQuery;

    listCases(page * pageSize, pageSize, filters).then(data => {
      if (!mounted) return;
      setCases(data.cases);
      setTotal(data.total);
      setLoading(false);
    }).catch((err) => {
      if (!mounted) return;
      const msg = err?.response?.data?.detail || err?.message || 'Failed to load cases';
      setError(msg);
      addToast(msg, 'error');
      setLoading(false);
    });
    return () => { mounted = false; };
  }, [page, riskFilter, statusFilter, searchQuery]);

  const totalPages = Math.ceil(total / pageSize);

  // Reset to page 0 when filters change
  const handleRiskChange = (v: string) => { setRiskFilter(v); setPage(0); };
  const handleStatusChange = (v: string) => { setStatusFilter(v); setPage(0); };
  const handleSearch = () => { setSearchQuery(searchInput.trim()); setPage(0); };

  return (
    <div>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">All Cases</h1>
          <p className="text-slate-500 mt-1">{total} total cases</p>
        </div>
        <Link
          to="/upload"
          className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-blue-700 transition-colors text-center"
        >
          + New Analysis
        </Link>
      </div>

      {/* Search & Filters */}
      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={searchInput}
            onChange={e => setSearchInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') handleSearch(); }}
            placeholder="Search by owner name, survey number, location..."
            aria-label="Search cases"
            className="w-full pl-9 pr-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white text-slate-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 placeholder:text-slate-400"
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Filter className="h-4 w-4 text-slate-400" />
          <select
            value={riskFilter}
            onChange={e => handleRiskChange(e.target.value)}
            aria-label="Filter by risk level"
            className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white text-slate-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {RISK_OPTIONS.map(o => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={e => handleStatusChange(e.target.value)}
            aria-label="Filter by status"
            className="text-sm border border-slate-300 rounded-lg px-3 py-1.5 bg-white text-slate-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {STATUS_OPTIONS.map(o => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
          {(riskFilter || statusFilter || searchQuery) && (
            <button
              onClick={() => { setRiskFilter(''); setStatusFilter(''); setSearchInput(''); setSearchQuery(''); setPage(0); }}
              className="text-xs text-slate-500 hover:text-slate-700 underline"
            >
              Clear all
            </button>
          )}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center py-16" role="status" aria-label="Loading cases">
            <Clock className="h-5 w-5 animate-spin text-slate-400 mr-2" />
            <span className="text-slate-500">Loading cases...</span>
          </div>
        ) : error ? (
          <div className="flex flex-col items-center justify-center py-16" role="alert">
            <XCircle className="h-10 w-10 text-red-400 mb-3" />
            <p className="text-red-600 font-medium">Failed to load cases</p>
            <p className="text-sm text-slate-500 mt-1">{error}</p>
            <button
              onClick={() => { setError(null); setLoading(true); setPage(0); }}
              className="mt-3 text-sm text-blue-600 hover:underline"
            >
              Try again
            </button>
          </div>
        ) : cases.length === 0 ? (
          <div className="text-center py-16">
            <FileText className="h-12 w-12 mx-auto text-slate-300 mb-3" />
            <p className="text-slate-500">
              {riskFilter || statusFilter ? 'No cases match your filters.' : 'No cases found.'}
            </p>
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
                    <span className="text-slate-500 capitalize">{c.status}</span>
                    <span className="font-medium">{c.risk_score}/100</span>
                  </div>
                  {c.created_at && (
                    <p className="text-xs text-slate-400 mt-1">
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
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Case ID</th>
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Status</th>
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Risk</th>
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Score</th>
                    <th scope="col" className="hidden lg:table-cell px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Confidence</th>
                    <th scope="col" className="hidden lg:table-cell px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Time</th>
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Created</th>
                    <th scope="col" className="px-4 lg:px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {cases.map(c => (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="px-4 lg:px-6 py-4 text-sm font-mono">#{c.id}</td>
                      <td className="px-4 lg:px-6 py-4 text-sm capitalize">{c.status}</td>
                      <td className="px-4 lg:px-6 py-4"><RiskBadge level={c.risk_level} /></td>
                      <td className="px-4 lg:px-6 py-4 text-sm">{c.risk_score}/100</td>
                      <td className="hidden lg:table-cell px-6 py-4 text-sm">
                        {c.ocr_confidence ? `${(c.ocr_confidence * 100).toFixed(0)}%` : '-'}
                      </td>
                      <td className="hidden lg:table-cell px-6 py-4 text-sm text-slate-500">
                        {c.processing_time_ms ? `${(c.processing_time_ms / 1000).toFixed(1)}s` : '-'}
                      </td>
                      <td className="px-4 lg:px-6 py-4 text-sm text-slate-500">
                        {c.created_at ? new Date(c.created_at).toLocaleDateString() : '-'}
                      </td>
                      <td className="px-4 lg:px-6 py-4">
                        <Link to={`/cases/${c.id}`} className="text-blue-600 text-sm font-medium hover:underline">
                          View
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between px-4 sm:px-6 py-3 bg-slate-50 border-t">
                <button
                  onClick={() => setPage(p => Math.max(0, p - 1))}
                  disabled={page === 0}
                  className="text-sm text-slate-600 disabled:opacity-50"
                >
                  Previous
                </button>
                <span className="text-sm text-slate-500">
                  Page {page + 1} of {totalPages}
                </span>
                <button
                  onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
                  disabled={page >= totalPages - 1}
                  className="text-sm text-slate-600 disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
