import { useState, useEffect, useCallback } from 'react';
import { X, Settings, CheckCircle, XCircle, Loader2, RefreshCw } from 'lucide-react';
import { getSettings, updateSettings, testConnections, type AppSettings, type SettingsUpdatePayload } from '../services/api';

const MODES = [
  { value: 'ocr+ai+translate', label: 'OCR + AI + Translate', desc: 'Surya OCR → Gemini AI → IndicTrans2 (full pipeline)' },
  { value: 'ocr+ai', label: 'OCR + AI', desc: 'Surya OCR → Gemini AI (no translation)' },
  { value: 'ai', label: 'AI Only', desc: 'PDF text → Gemini AI (for digital PDFs)' },
] as const;

interface Props {
  open: boolean;
  onClose: () => void;
}

export default function SettingsModal({ open, onClose }: Props) {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  // Form state
  const [mode, setMode] = useState('ocr+ai+translate');
  const [geminiKey, setGeminiKey] = useState('');
  const [geminiModel, setGeminiModel] = useState('');
  const [suryaUrl, setSuryaUrl] = useState('');
  const [suryaKey, setSuryaKey] = useState('');
  const [suryaTimeout, setSuryaTimeout] = useState(120);
  const [indictransUrl, setIndictransUrl] = useState('');
  const [indictransKey, setIndictransKey] = useState('');
  const [indictransTimeout, setIndictransTimeout] = useState(60);
  const [ocrDpi, setOcrDpi] = useState(300);
  const [maxOcrPages, setMaxOcrPages] = useState(50);

  // Service status
  const [suryaOk, setSuryaOk] = useState(false);
  const [indictransOk, setIndictransOk] = useState(false);
  const [testResult, setTestResult] = useState<Record<string, unknown> | null>(null);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    try {
      const s = await getSettings();
      setMode(s.processing_mode);
      setGeminiModel(s.gemini_model);
      setSuryaUrl(s.surya_ocr_url);
      setSuryaTimeout(s.surya_ocr_timeout);
      setIndictransUrl(s.indictrans_url);
      setIndictransTimeout(s.indictrans_timeout);
      setOcrDpi(s.ocr_dpi);
      setMaxOcrPages(s.max_ocr_pages);
      setSuryaOk(s.surya_ocr_available);
      setIndictransOk(s.indictrans_available);
      // Don't prefill API keys — they're secrets
      setGeminiKey('');
      setSuryaKey('');
      setIndictransKey('');
    } catch {
      setError('Failed to load settings');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      loadSettings();
      setSaved(false);
      setError('');
      setTestResult(null);
    }
  }, [open, loadSettings]);

  const handleSave = async () => {
    setSaving(true);
    setError('');
    setSaved(false);
    try {
      const payload: SettingsUpdatePayload = { processing_mode: mode };

      if (geminiKey) payload.gemini_api_key = geminiKey;
      if (geminiModel) payload.gemini_model = geminiModel;
      if (suryaUrl) payload.surya_ocr_url = suryaUrl;
      if (suryaKey) payload.surya_ocr_api_key = suryaKey;
      if (suryaTimeout) payload.surya_ocr_timeout = suryaTimeout;
      if (indictransUrl) payload.indictrans_url = indictransUrl;
      if (indictransKey) payload.indictrans_api_key = indictransKey;
      if (indictransTimeout) payload.indictrans_timeout = indictransTimeout;
      payload.ocr_dpi = ocrDpi;
      payload.max_ocr_pages = maxOcrPages;

      const updated = await updateSettings(payload);
      setSuryaOk(updated.surya_ocr_available);
      setIndictransOk(updated.indictrans_available);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Save failed';
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const result = await testConnections();
      setTestResult(result);
      setSuryaOk(!!result.surya_ocr?.available);
      setIndictransOk(!!result.indictrans?.available);
    } catch {
      setTestResult({ error: 'Connection test failed' });
    } finally {
      setTesting(false);
    }
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto mx-4">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <div className="flex items-center gap-2">
            <Settings className="h-5 w-5 text-blue-600" />
            <h2 className="text-lg font-semibold text-slate-900">Settings</h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-600">
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
          </div>
        ) : (
          <div className="px-6 py-5 space-y-6">

            {/* Processing Mode */}
            <Section title="Processing Mode">
              <div className="space-y-2">
                {MODES.map(m => (
                  <label
                    key={m.value}
                    className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                      mode === m.value
                        ? 'border-blue-500 bg-blue-50'
                        : 'border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <input
                      type="radio"
                      name="mode"
                      value={m.value}
                      checked={mode === m.value}
                      onChange={() => setMode(m.value)}
                      className="mt-0.5"
                    />
                    <div>
                      <div className="font-medium text-sm text-slate-900">{m.label}</div>
                      <div className="text-xs text-slate-500">{m.desc}</div>
                    </div>
                  </label>
                ))}
              </div>
            </Section>

            {/* Service Status */}
            <Section title="Service Status">
              <div className="flex items-center gap-4 text-sm">
                <StatusBadge label="Surya OCR" ok={suryaOk} />
                <StatusBadge label="IndicTrans2" ok={indictransOk} />
                <button
                  onClick={handleTest}
                  disabled={testing}
                  className="ml-auto flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-50"
                >
                  {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Test Connections
                </button>
              </div>
              {testResult && (
                <pre className="mt-2 text-xs bg-slate-50 rounded-lg p-3 overflow-x-auto text-slate-600">
                  {JSON.stringify(testResult, null, 2)}
                </pre>
              )}
            </Section>

            {/* Gemini AI */}
            <Section title="Gemini AI">
              <div className="grid grid-cols-2 gap-3">
                <Input label="API Key" value={geminiKey} onChange={setGeminiKey} type="password" placeholder="(unchanged)" />
                <Input label="Model" value={geminiModel} onChange={setGeminiModel} placeholder="gemini-2.0-flash" />
              </div>
            </Section>

            {/* Surya OCR */}
            <Section title="Surya OCR GPU Server">
              <div className="grid grid-cols-2 gap-3">
                <Input label="URL" value={suryaUrl} onChange={setSuryaUrl} placeholder="http://139.84.144.69:8010" />
                <Input label="API Key" value={suryaKey} onChange={setSuryaKey} type="password" placeholder="(unchanged)" />
                <Input label="Timeout (sec)" value={String(suryaTimeout)} onChange={v => setSuryaTimeout(Number(v) || 120)} type="number" />
              </div>
            </Section>

            {/* IndicTrans2 */}
            <Section title="IndicTrans2 Translation Server">
              <div className="grid grid-cols-2 gap-3">
                <Input label="URL" value={indictransUrl} onChange={setIndictransUrl} placeholder="http://139.84.144.69:8011" />
                <Input label="API Key" value={indictransKey} onChange={setIndictransKey} type="password" placeholder="(unchanged)" />
                <Input label="Timeout (sec)" value={String(indictransTimeout)} onChange={v => setIndictransTimeout(Number(v) || 60)} type="number" />
              </div>
            </Section>

            {/* OCR Settings */}
            <Section title="OCR Settings">
              <div className="grid grid-cols-2 gap-3">
                <Input label="DPI" value={String(ocrDpi)} onChange={v => setOcrDpi(Number(v) || 300)} type="number" />
                <Input label="Max Pages" value={String(maxOcrPages)} onChange={v => setMaxOcrPages(Number(v) || 50)} type="number" />
              </div>
            </Section>

            {/* Error / Success */}
            {error && (
              <div className="bg-red-50 text-red-700 text-sm px-4 py-2 rounded-lg">{error}</div>
            )}
            {saved && (
              <div className="bg-green-50 text-green-700 text-sm px-4 py-2 rounded-lg flex items-center gap-2">
                <CheckCircle className="h-4 w-4" /> Settings saved successfully
              </div>
            )}
          </div>
        )}

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-slate-200">
          <button onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 rounded-lg">
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={saving || loading}
            className="px-5 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
          >
            {saving && <Loader2 className="h-4 w-4 animate-spin" />}
            Save Changes
          </button>
        </div>
      </div>
    </div>
  );
}


// ── Sub-components ────────────────────────────────────────────────────

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-slate-700 mb-2">{title}</h3>
      {children}
    </div>
  );
}

function StatusBadge({ label, ok }: { label: string; ok: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full ${
      ok ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-600'
    }`}>
      {ok ? <CheckCircle className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
      {label}
    </span>
  );
}

function Input({
  label, value, onChange, type = 'text', placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  placeholder?: string;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-500 mb-1">{label}</label>
      <input
        type={type}
        value={value}
        onChange={e => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
      />
    </div>
  );
}
