import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

export interface PropertyCase {
  id: number;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  risk_level: 'low' | 'medium' | 'high' | 'unknown';
  risk_score: number;
  risk_explanation: string | null;
  processing_time_ms: number | null;
  ocr_confidence: number | null;
  languages: string;
  created_at: string;
}

export interface Document {
  id: number;
  case_id: number;
  doc_type: 'sale_deed' | 'encumbrance_certificate';
  filename: string;
  page_count: number;
  extracted_fields: Record<string, unknown> | null;
  sections: Record<string, unknown> | null;
  ocr_confidence: number | null;
  created_at: string;
}

export interface RiskFinding {
  id: number;
  case_id: number;
  document_id: number | null;
  finding_type: 'keyword' | 'inconsistency' | 'chain_gap' | 'missing_field';
  severity: 'low' | 'medium' | 'high';
  title: string;
  description: string | null;
  recommendation: string | null;
  page_number: number | null;
  clause_text: string | null;
  metadata: Record<string, unknown> | null;
}

export interface Verdict {
  verdict: 'proceed' | 'hold' | 'reject';
  label: string;
  reasoning: string;
  high_count: number;
  medium_count: number;
  low_count: number;
}

export interface CompletenessItem {
  key: string;
  label: string;
  description: string;
}

export interface Completeness {
  uploaded: CompletenessItem[];
  missing_mandatory: CompletenessItem[];
  missing_recommended: CompletenessItem[];
}

export interface TimelineEntry {
  date: string | null;
  nature: string;
  executed_by: string | null;
  in_favor_of: string | null;
  document_number: string | null;
  consideration_amount: number | null;
  remarks: string | null;
}

export interface ECTimelineData {
  case_id: number;
  timeline: TimelineEntry[];
  active_encumbrances: Array<{
    type: string | null;
    details: string | null;
    date: string | null;
    in_favor_of: string | null;
  }>;
  total_transactions: number;
}

export interface CaseReport extends PropertyCase {
  documents: Document[];
  findings: RiskFinding[];
  verdict?: Verdict;
  completeness?: Completeness;
}

export interface ChainLink {
  document_id: number;
  filename: string;
  seller: string;
  buyer: string;
  date: string | null;
  registration_number: string | null;
}

export interface ChainData {
  case_id: number;
  chain: ChainLink[];
  gaps: Array<{
    between: string[];
    expected_seller: string;
    actual_seller: string;
  }>;
  has_gaps: boolean;
}

// Dashboard stats
export interface DashboardStats {
  total_cases: number;
  completed: number;
  risk_distribution: { high: number; medium: number; low: number };
  status_distribution: Record<string, number>;
  avg_score: number;
  avg_confidence: number;
  monthly_trend: Array<{ month: string; high: number; medium: number; low: number; total: number }>;
}

export async function getDashboardStats() {
  const { data } = await api.get<DashboardStats>('/dashboard/stats');
  return data;
}

// API Functions
export async function createCase(
  formData: FormData,
  onProgress?: (percent: number) => void,
) {
  const { data } = await api.post('/cases', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 600000, // 10 min — sync processing includes OCR + AI extraction
    onUploadProgress: (e) => {
      if (onProgress && e.total) {
        onProgress(Math.round((e.loaded * 100) / e.total));
      }
    },
  });
  return data;
}

/**
 * Poll a case status until completed/failed, with exponential backoff.
 * Returns the final case data or throws on timeout/failure.
 */
export function pollCaseStatus(
  caseId: number,
  opts: {
    onStatus?: (status: string) => void;
    maxWaitMs?: number;
    initialIntervalMs?: number;
  } = {},
): { promise: Promise<CaseReport>; cancel: () => void } {
  const { onStatus, maxWaitMs = 300000, initialIntervalMs = 2000 } = opts;
  let cancelled = false;

  const cancel = () => { cancelled = true; };

  const promise = new Promise<CaseReport>((resolve, reject) => {
    const startTime = Date.now();
    let interval = initialIntervalMs;

    const tick = async () => {
      if (cancelled) return reject(new Error('Polling cancelled'));
      if (Date.now() - startTime > maxWaitMs) {
        return reject(new Error('Processing timed out. Check the case status later.'));
      }

      try {
        const data = await getCase(caseId);
        onStatus?.(data.status);

        if (data.status === 'completed') return resolve(data);
        if (data.status === 'failed') {
          return reject(new Error(data.risk_explanation || 'Processing failed'));
        }
      } catch {
        // Network error — keep polling
      }

      // Backoff: 2s → 3s → 4.5s → capped at 10s
      interval = Math.min(interval * 1.5, 10000);
      setTimeout(tick, interval);
    };

    setTimeout(tick, interval);
  });

  return { promise, cancel };
}

export async function listCases(
  skip = 0,
  limit = 20,
  filters?: { risk_level?: string; status?: string; search?: string },
) {
  const { data } = await api.get<{ total: number; cases: PropertyCase[] }>(
    '/cases', { params: { skip, limit, ...filters } }
  );
  return data;
}

export async function getCase(caseId: number) {
  const { data } = await api.get<CaseReport>(`/cases/${caseId}`);
  return data;
}

export async function getChain(caseId: number) {
  const { data } = await api.get<ChainData>(`/cases/${caseId}/chain`);
  return data;
}

export async function getECTimeline(caseId: number) {
  const { data } = await api.get<ECTimelineData>(`/cases/${caseId}/ec-timeline`);
  return data;
}

export function getExportUrl(caseId: number, format: 'excel' | 'json' | 'pdf') {
  return `/api/cases/${caseId}/export/${format}`;
}

// ── Settings ──────────────────────────────────────────────────────────

export interface AppSettings {
  processing_mode: string;
  gemini_api_key_set: boolean;
  gemini_model: string;
  surya_ocr_url: string;
  surya_ocr_api_key_set: boolean;
  surya_ocr_timeout: number;
  indictrans_url: string;
  indictrans_api_key_set: boolean;
  indictrans_timeout: number;
  tesseract_cmd: string;
  ocr_dpi: number;
  max_ocr_pages: number;
  surya_ocr_available: boolean;
  indictrans_available: boolean;
}

export interface SettingsUpdatePayload {
  processing_mode?: string;
  gemini_api_key?: string;
  gemini_model?: string;
  surya_ocr_url?: string;
  surya_ocr_api_key?: string;
  surya_ocr_timeout?: number;
  indictrans_url?: string;
  indictrans_api_key?: string;
  indictrans_timeout?: number;
  tesseract_cmd?: string;
  ocr_dpi?: number;
  max_ocr_pages?: number;
}

export interface ConnectionTestResult {
  surya_ocr: { available: boolean; status_code?: number; detail?: unknown; error?: string };
  indictrans: { available: boolean; status_code?: number; detail?: unknown; error?: string };
}

export async function getSettings() {
  const { data } = await api.get<AppSettings>('/settings');
  return data;
}

export async function updateSettings(payload: SettingsUpdatePayload) {
  const { data } = await api.put<AppSettings>('/settings', payload);
  return data;
}

export async function testConnections() {
  const { data } = await api.post<ConnectionTestResult>('/settings/test-connection');
  return data;
}

export default api;
