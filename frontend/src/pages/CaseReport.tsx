import { useEffect, useState, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  getCase, getChain, getECTimeline, getExportUrl,
  CaseReport as CaseReportType, ChainData, ECTimelineData,
  Verdict, Completeness,
} from '../services/api';
import {
  Shield, ShieldAlert, ShieldCheck, AlertTriangle,
  FileText, Download, Clock, ChevronDown, ChevronRight,
  ArrowRight, XCircle, CheckCircle2, Info,
} from 'lucide-react';
import { useToast } from '../components/ui/Toast';

function RiskHeader({ caseData, onExportError }: { caseData: CaseReportType; onExportError: (msg: string) => void }) {
  const colors: Record<string, { bg: string; border: string; text: string; icon: typeof Shield }> = {
    low: { bg: 'bg-green-50', border: 'border-green-200', text: 'text-green-700', icon: ShieldCheck },
    medium: { bg: 'bg-yellow-50', border: 'border-yellow-200', text: 'text-yellow-700', icon: AlertTriangle },
    high: { bg: 'bg-red-50', border: 'border-red-200', text: 'text-red-700', icon: ShieldAlert },
    unknown: { bg: 'bg-slate-50', border: 'border-slate-200', text: 'text-slate-500', icon: Shield },
  };
  const style = colors[caseData.risk_level] || colors.unknown;
  const Icon = style.icon;

  return (
    <div className={`${style.bg} ${style.border} border rounded-xl p-4 sm:p-6`}>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3 sm:gap-4">
          <div className={`p-3 sm:p-4 rounded-full ${style.bg}`}>
            <Icon className={`h-8 w-8 sm:h-10 sm:w-10 ${style.text}`} />
          </div>
          <div>
            <h2 className={`text-2xl sm:text-3xl font-bold ${style.text}`}>
              {caseData.risk_level.toUpperCase()} RISK
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 mt-1">
              Score: <span className="font-semibold">{caseData.risk_score}/100</span>
              {caseData.ocr_confidence != null && (
                <> | Confidence: <span className="font-semibold">{(caseData.ocr_confidence * 100).toFixed(0)}%</span></>
              )}
              {caseData.processing_time_ms && (
                <span className="hidden sm:inline">
                  {' '}| Processed in <span className="font-semibold">{(caseData.processing_time_ms / 1000).toFixed(1)}s</span>
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={async () => {
              try {
                const url = getExportUrl(caseData.id, 'excel');
                const res = await fetch(url);
                if (!res.ok) throw new Error(`Export failed (${res.status})`);
                const blob = await res.blob();
                const a = document.createElement('a');
                a.href = URL.createObjectURL(blob);
                a.download = `case_${caseData.id}_report.xlsx`;
                a.click();
                URL.revokeObjectURL(a.href);
              } catch (e) {
                onExportError(e instanceof Error ? e.message : 'Excel export failed');
              }
            }}
            className="flex items-center gap-1 bg-white border border-slate-300 text-slate-700 px-3 py-2 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="h-4 w-4" /> Excel
          </button>
          <button
            onClick={async () => {
              try {
                const url = getExportUrl(caseData.id, 'json');
                const res = await fetch(url);
                if (!res.ok) throw new Error(`Export failed (${res.status})`);
                const blob = await res.blob();
                const a = document.createElement('a');
                a.href = URL.createObjectURL(blob);
                a.download = `case_${caseData.id}_report.json`;
                a.click();
                URL.revokeObjectURL(a.href);
              } catch (e) {
                onExportError(e instanceof Error ? e.message : 'JSON export failed');
              }
            }}
            className="flex items-center gap-1 bg-white border border-slate-300 text-slate-700 px-3 py-2 rounded-lg text-sm hover:bg-slate-50"
          >
            <Download className="h-4 w-4" /> JSON
          </button>
          <button
            onClick={async () => {
              try {
                const url = getExportUrl(caseData.id, 'pdf');
                const res = await fetch(url);
                if (!res.ok) throw new Error(`Export failed (${res.status})`);
                const blob = await res.blob();
                const a = document.createElement('a');
                a.href = URL.createObjectURL(blob);
                a.download = `case_${caseData.id}_report.pdf`;
                a.click();
                URL.revokeObjectURL(a.href);
              } catch (e) {
                onExportError(e instanceof Error ? e.message : 'PDF export failed');
              }
            }}
            className="flex items-center gap-1 bg-blue-600 text-white px-3 py-2 rounded-lg text-sm hover:bg-blue-700"
          >
            <Download className="h-4 w-4" /> PDF
          </button>
        </div>
      </div>
      {caseData.risk_explanation && (
        <p className="mt-4 text-sm text-slate-700">{caseData.risk_explanation}</p>
      )}
    </div>
  );
}

function FieldsSection({ title, fields }: { title: string; fields: Record<string, unknown> | null }) {
  const [open, setOpen] = useState(true);
  if (!fields || Object.keys(fields).length === 0) return null;

  return (
    <div className="border border-slate-200 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-4 py-3 bg-slate-50 hover:bg-slate-100 transition-colors"
      >
        <span className="text-sm font-semibold text-slate-700">{title}</span>
        {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
      </button>
      {open && (
        <div className="px-3 sm:px-4 py-3 space-y-2">
          {Object.entries(fields).map(([key, value]) => {
            if (value && typeof value === 'object' && !Array.isArray(value)) {
              return (
                <div key={key} className="ml-1 sm:ml-2">
                  <p className="text-xs font-medium text-slate-500 uppercase mb-1">
                    {key.replace(/_/g, ' ')}
                  </p>
                  {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
                    <div key={k} className="flex flex-col sm:flex-row py-1">
                      <span className="text-xs text-slate-500 sm:w-40 sm:shrink-0">{k.replace(/_/g, ' ')}</span>
                      <span className="text-sm text-slate-900 break-words">{String(v ?? '-')}</span>
                    </div>
                  ))}
                </div>
              );
            }
            return (
              <div key={key} className="flex flex-col sm:flex-row py-1">
                <span className="text-xs text-slate-500 sm:w-40 sm:shrink-0">{key.replace(/_/g, ' ')}</span>
                <span className="text-sm text-slate-900 break-words">{String(value ?? '-')}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function FindingsList({ findings }: { findings: CaseReportType['findings'] }) {
  if (findings.length === 0) {
    return (
      <div className="text-center py-8 text-slate-500 text-sm">
        No risk findings detected.
      </div>
    );
  }

  const severityStyles: Record<string, string> = {
    high: 'border-l-red-500 bg-red-50',
    medium: 'border-l-yellow-500 bg-yellow-50',
    low: 'border-l-green-500 bg-green-50',
  };

  return (
    <div className="space-y-3">
      {findings.map(f => (
        <div key={f.id} className={`border-l-4 rounded-r-lg p-3 sm:p-4 ${severityStyles[f.severity] || ''}`}>
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className={`px-2 py-0.5 rounded text-xs font-semibold uppercase ${
                  f.severity === 'high' ? 'bg-red-200 text-red-800' :
                  f.severity === 'medium' ? 'bg-yellow-200 text-yellow-800' :
                  'bg-green-200 text-green-800'
                }`}>
                  {f.severity}
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-600 text-xs">
                  {f.finding_type.replace('_', ' ')}
                </span>
              </div>
              <h4 className="text-sm font-semibold text-slate-900 mt-2">{f.title}</h4>
              {f.description && <p className="text-sm text-slate-600 mt-1">{f.description}</p>}
            </div>
            {f.page_number && (
              <span className="text-xs text-slate-400 shrink-0">Page {f.page_number}</span>
            )}
          </div>
          {f.recommendation && (
            <div className="mt-3 bg-white border border-slate-200 rounded p-3">
              <p className="text-xs font-medium text-slate-500 mb-1">Recommendation:</p>
              <p className="text-sm text-slate-800">{f.recommendation}</p>
            </div>
          )}
          {f.clause_text && (
            <div className="mt-3 bg-white border border-slate-200 rounded p-3">
              <p className="text-xs text-slate-500 mb-1">Clause text:</p>
              <p className="text-sm text-slate-700 italic break-words">"{f.clause_text}"</p>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function OwnershipChain({ chainData }: { chainData: ChainData | null }) {
  if (!chainData || chainData.chain.length === 0) {
    return <p className="text-sm text-slate-500 py-4">No ownership chain data available.</p>;
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 mb-4">
        {chainData.chain.map((link, i) => (
          <div key={link.document_id} className="flex items-center gap-2">
            <div className="bg-blue-50 border border-blue-200 rounded-lg p-2.5 sm:p-3 text-center min-w-[100px] sm:min-w-[120px]">
              <p className="text-xs text-blue-500">Seller</p>
              <p className="text-xs sm:text-sm font-semibold text-blue-900">{link.seller}</p>
              <ArrowRight className="h-3 w-3 mx-auto my-1 text-blue-400" />
              <p className="text-xs text-blue-500">Buyer</p>
              <p className="text-xs sm:text-sm font-semibold text-blue-900">{link.buyer}</p>
              {link.date && <p className="text-xs text-blue-400 mt-1">{link.date}</p>}
            </div>
            {i < chainData.chain.length - 1 && (
              <ArrowRight className="h-4 w-4 sm:h-5 sm:w-5 text-slate-400 shrink-0" />
            )}
          </div>
        ))}
      </div>

      {chainData.has_gaps && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-3 sm:p-4 mt-4">
          <h4 className="text-sm font-semibold text-red-800 mb-2">Chain Gaps Detected</h4>
          {chainData.gaps.map((gap, i) => (
            <p key={i} className="text-sm text-red-700">
              Between "{gap.between[0]}" and "{gap.between[1]}":
              Expected seller "{gap.expected_seller}" but found "{gap.actual_seller}"
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function PropertySummary({ documents }: { documents: CaseReportType['documents'] }) {
  const saleDeed = documents.find(d => d.doc_type === 'sale_deed');
  const fields = (saleDeed?.extracted_fields || {}) as Record<string, Record<string, unknown>>;

  const parties = fields.parties || {};
  const property = fields.property || {};
  const registration = fields.registration || {};

  const items: Array<{ label: string; value: string | null }> = [
    { label: 'Seller', value: (parties.seller_name as string) || null },
    { label: 'Buyer', value: (parties.buyer_name as string) || null },
    { label: 'Survey No.', value: (property.survey_number as string) || null },
    { label: 'Location', value: [
        property.village as string,
        property.taluk as string,
        property.district as string,
      ].filter(Boolean).join(', ') || null
    },
    { label: 'Extent', value: (property.extent as string) || (property.area as string) || null },
    { label: 'Reg. Date', value: (registration.date as string) || null },
    { label: 'Reg. No.', value: (registration.registration_number as string) || null },
    { label: 'Consideration', value: registration.consideration_amount
        ? `Rs. ${Number(registration.consideration_amount).toLocaleString('en-IN')}`
        : null
    },
  ];

  const hasData = items.some(i => i.value);
  if (!hasData) return null;

  return (
    <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 sm:p-6 print-section">
      <h3 className="text-sm font-semibold text-blue-900 mb-3 flex items-center gap-2">
        <FileText className="h-4 w-4 text-blue-500" /> Property Summary
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-2">
        {items.filter(i => i.value).map(i => (
          <div key={i.label}>
            <p className="text-xs text-blue-600">{i.label}</p>
            <p className="text-sm font-medium text-blue-900 break-words">{i.value}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function VerdictBanner({ verdict }: { verdict?: Verdict }) {
  if (!verdict) return null;

  const styles: Record<string, { bg: string; border: string; text: string; icon: typeof ShieldCheck }> = {
    proceed: { bg: 'bg-green-50', border: 'border-green-400', text: 'text-green-800', icon: ShieldCheck },
    hold: { bg: 'bg-amber-50', border: 'border-amber-400', text: 'text-amber-800', icon: AlertTriangle },
    reject: { bg: 'bg-red-50', border: 'border-red-400', text: 'text-red-800', icon: ShieldAlert },
  };
  const s = styles[verdict.verdict] || styles.hold;
  const Icon = s.icon;

  return (
    <div className={`${s.bg} ${s.border} border-2 rounded-xl p-4 sm:p-5 flex items-center gap-3 sm:gap-4`}>
      <Icon className={`h-7 w-7 sm:h-8 sm:w-8 ${s.text} shrink-0`} />
      <div className="min-w-0">
        <span className={`text-lg sm:text-xl font-bold ${s.text}`}>{verdict.label}</span>
        <p className={`text-sm ${s.text} mt-1`}>{verdict.reasoning}</p>
      </div>
    </div>
  );
}

function DocumentChecklist({ completeness }: { completeness?: Completeness }) {
  if (!completeness) return null;

  return (
    <div className="space-y-2">
      {completeness.uploaded.map(item => (
        <div key={item.key} className="flex items-center gap-3 p-3 bg-green-50 border border-green-200 rounded-lg">
          <CheckCircle2 className="h-5 w-5 text-green-600 shrink-0" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-green-800">{item.label}</p>
            <p className="text-xs text-green-600 break-words">{item.description}</p>
          </div>
        </div>
      ))}
      {completeness.missing_mandatory.map(item => (
        <div key={item.key} className="flex items-center gap-3 p-3 bg-red-50 border border-red-200 rounded-lg">
          <XCircle className="h-5 w-5 text-red-600 shrink-0" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-red-800">{item.label} (Required)</p>
            <p className="text-xs text-red-600 break-words">{item.description}</p>
          </div>
        </div>
      ))}
      {completeness.missing_recommended.map(item => (
        <div key={item.key} className="flex items-center gap-3 p-3 bg-slate-50 border border-slate-200 rounded-lg">
          <Info className="h-5 w-5 text-slate-400 shrink-0" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-slate-600">{item.label} (Recommended)</p>
            <p className="text-xs text-slate-500 break-words">{item.description}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

const NATURE_COLORS: Record<string, { dot: string; bg: string; text: string }> = {
  sale: { dot: 'bg-blue-500', bg: 'bg-blue-50', text: 'text-blue-700' },
  mortgage: { dot: 'bg-red-500', bg: 'bg-red-50', text: 'text-red-700' },
  release: { dot: 'bg-green-500', bg: 'bg-green-50', text: 'text-green-700' },
  gift: { dot: 'bg-purple-500', bg: 'bg-purple-50', text: 'text-purple-700' },
  partition: { dot: 'bg-orange-500', bg: 'bg-orange-50', text: 'text-orange-700' },
  lease: { dot: 'bg-teal-500', bg: 'bg-teal-50', text: 'text-teal-700' },
};

function getNatureColor(nature: string) {
  const key = nature.toLowerCase();
  for (const [k, v] of Object.entries(NATURE_COLORS)) {
    if (key.includes(k)) return v;
  }
  return { dot: 'bg-slate-400', bg: 'bg-slate-50', text: 'text-slate-700' };
}

function ECTimeline({ data }: { data: ECTimelineData | null }) {
  if (!data || data.timeline.length === 0) {
    return <p className="text-sm text-slate-500 py-4">No EC transaction data available.</p>;
  }

  return (
    <div>
      {data.active_encumbrances.length > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-3 sm:p-4 mb-4">
          <h4 className="text-sm font-semibold text-red-800 mb-2">
            Active Encumbrances ({data.active_encumbrances.length})
          </h4>
          {data.active_encumbrances.map((enc, i) => (
            <p key={i} className="text-sm text-red-700 break-words">
              {enc.type?.toUpperCase() || 'UNKNOWN'} — {enc.details || 'No details'}
              {enc.in_favor_of && ` (in favor of: ${enc.in_favor_of})`}
            </p>
          ))}
        </div>
      )}

      <div className="relative ml-2 sm:ml-4">
        <div className="absolute left-3 top-0 bottom-0 w-0.5 bg-slate-200" />
        {data.timeline.map((entry, i) => {
          const color = getNatureColor(entry.nature);
          return (
            <div key={i} className="relative pl-8 sm:pl-10 pb-6 last:pb-0">
              <div className={`absolute left-1.5 top-1 h-4 w-4 rounded-full ${color.dot} border-2 border-white shadow`} />
              <div className={`${color.bg} rounded-lg p-2.5 sm:p-3 border border-slate-100`}>
                <div className="flex flex-wrap items-center justify-between gap-1 mb-1">
                  <span className={`text-xs font-semibold uppercase ${color.text}`}>
                    {entry.nature}
                  </span>
                  {entry.date && (
                    <span className="text-xs text-slate-500">{entry.date}</span>
                  )}
                </div>
                <div className="text-sm text-slate-700 flex flex-wrap gap-x-3 gap-y-0.5">
                  {entry.executed_by && <span>By: {entry.executed_by}</span>}
                  {entry.in_favor_of && <span>To: {entry.in_favor_of}</span>}
                </div>
                {entry.consideration_amount && (
                  <p className="text-xs text-slate-500 mt-1">
                    Amount: Rs. {Number(entry.consideration_amount).toLocaleString('en-IN')}
                  </p>
                )}
                {entry.document_number && (
                  <p className="text-xs text-slate-400 mt-1">Doc: {entry.document_number}</p>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function CaseReport() {
  const { id } = useParams<{ id: string }>();
  const { addToast } = useToast();
  const [caseData, setCaseData] = useState<CaseReportType | null>(null);
  const [chainData, setChainData] = useState<ChainData | null>(null);
  const [timelineData, setTimelineData] = useState<ECTimelineData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const handleExportError = useCallback((msg: string) => {
    addToast(msg, 'error');
  }, [addToast]);

  useEffect(() => {
    if (!id) return;
    let mounted = true;
    const caseId = parseInt(id);

    Promise.all([
      getCase(caseId),
      getChain(caseId).catch(() => null),
      getECTimeline(caseId).catch(() => null),
    ]).then(([caseResult, chainResult, timelineResult]) => {
      if (!mounted) return;
      setCaseData(caseResult);
      setChainData(chainResult);
      setTimelineData(timelineResult);
      setLoading(false);
    }).catch((err) => {
      if (!mounted) return;
      setError(err?.response?.data?.detail || err?.message || 'Failed to load report');
      setLoading(false);
    });

    return () => { mounted = false; };
  }, [id]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20" role="status" aria-label="Loading report">
        <Clock className="h-6 w-6 animate-spin text-slate-400 mr-2" />
        <span className="text-slate-500">Loading report...</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center py-20 px-4" role="alert">
        <XCircle className="h-10 w-10 text-red-400 mb-3" />
        <p className="text-red-600 font-medium">Failed to load report</p>
        <p className="text-sm text-slate-500 mt-1 text-center">{error}</p>
        <div className="flex gap-3 mt-4">
          <button
            onClick={() => window.location.reload()}
            className="text-sm text-blue-600 hover:underline"
          >
            Try again
          </button>
          <Link to="/cases" className="text-sm text-slate-600 hover:underline">
            Back to Cases
          </Link>
        </div>
      </div>
    );
  }

  if (!caseData) {
    return (
      <div className="text-center py-20">
        <p className="text-slate-500">Case not found.</p>
        <Link to="/cases" className="text-blue-600 text-sm hover:underline mt-2 inline-block">
          Back to Cases
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Back Link */}
      <Link to="/cases" className="text-sm text-blue-600 hover:underline">
        &larr; Back to Cases
      </Link>

      {/* Verdict Banner */}
      <VerdictBanner verdict={caseData.verdict} />

      {/* Property Summary */}
      <PropertySummary documents={caseData.documents} />

      {/* Risk Score Header */}
      <RiskHeader caseData={caseData} onExportError={handleExportError} />

      {/* Document Completeness */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
        <h3 className="text-base sm:text-lg font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <CheckCircle2 className="h-5 w-5 text-slate-400 shrink-0" /> Document Checklist
        </h3>
        <DocumentChecklist completeness={caseData.completeness} />
      </div>

      {/* Extracted Fields */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
        <h3 className="text-base sm:text-lg font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <FileText className="h-5 w-5 text-slate-400 shrink-0" /> Extracted Fields
        </h3>
        <div className="space-y-3">
          {caseData.documents.map(doc => (
            <div key={doc.id}>
              <p className="text-sm font-medium text-slate-500 mb-2">
                {doc.doc_type === 'sale_deed' ? 'Sale Deed' : 'Encumbrance Certificate'}: {doc.filename}
                {doc.ocr_confidence != null && (
                  <span className="text-xs text-slate-400 ml-2">
                    (confidence: {(doc.ocr_confidence * 100).toFixed(0)}%)
                  </span>
                )}
              </p>
              {doc.extracted_fields && typeof doc.extracted_fields === 'object' && (
                <>
                  {Object.entries(doc.extracted_fields).map(([section, data]) => (
                    <FieldsSection
                      key={section}
                      title={section.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                      fields={data && typeof data === 'object' && !Array.isArray(data) ? data as Record<string, unknown> : null}
                    />
                  ))}
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Risk Findings */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
        <h3 className="text-base sm:text-lg font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-slate-400 shrink-0" /> Risk Findings ({caseData.findings.length})
        </h3>
        <FindingsList findings={caseData.findings} />
      </div>

      {/* Ownership Chain */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
        <h3 className="text-base sm:text-lg font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <ArrowRight className="h-5 w-5 text-slate-400 shrink-0" /> Ownership Chain
        </h3>
        <OwnershipChain chainData={chainData} />
      </div>

      {/* EC Timeline */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6">
        <h3 className="text-base sm:text-lg font-semibold text-slate-900 mb-4 flex items-center gap-2">
          <Clock className="h-5 w-5 text-slate-400 shrink-0" /> EC Transaction Timeline
        </h3>
        <ECTimeline data={timelineData} />
      </div>

      {/* Disclaimer */}
      <div className="bg-slate-100 border border-slate-200 rounded-lg p-3 sm:p-4 text-center">
        <p className="text-xs text-slate-500 italic">
          This system provides AI-assisted document screening.
          Final legal opinion remains with authorized legal personnel.
        </p>
      </div>
    </div>
  );
}
