import { useState, useRef, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { createCase, getCase, pollCaseStatus } from '../services/api';
import { Upload as UploadIcon, FileText, X, Loader2, CheckCircle } from 'lucide-react';
import { useToast } from '../components/ui/Toast';
import axios from 'axios';

type UploadState = 'idle' | 'uploading' | 'processing' | 'done' | 'error';

export default function Upload() {
  const navigate = useNavigate();
  const { addToast } = useToast();
  const [saleDeed, setSaleDeed] = useState<File | null>(null);
  const [ec, setEc] = useState<File | null>(null);
  const [selectedLangs, setSelectedLangs] = useState<Set<string>>(new Set(['eng']));
  const [state, setState] = useState<UploadState>('idle');
  const [error, setError] = useState('');
  const [caseId, setCaseId] = useState<number | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const saleDeedRef = useRef<HTMLInputElement>(null);
  const ecRef = useRef<HTMLInputElement>(null);
  const cancelPollRef = useRef<(() => void) | null>(null);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => { cancelPollRef.current?.(); };
  }, []);

  const handleSubmit = useCallback(async () => {
    if (!saleDeed && !ec) {
      setError('Please upload at least one document');
      addToast('Please upload at least one document', 'warning');
      return;
    }

    setError('');
    setState('uploading');
    setUploadProgress(0);

    const formData = new FormData();
    if (saleDeed) formData.append('sale_deed', saleDeed);
    if (ec) formData.append('encumbrance_certificate', ec);
    formData.append('languages', Array.from(selectedLangs).join(','));

    try {
      setState('processing');
      const result = await createCase(formData, setUploadProgress);
      setCaseId(result.id);

      // Check if already completed (sync processing mode)
      const caseData = await getCase(result.id);
      if (caseData.status === 'completed') {
        setState('done');
        addToast('Analysis complete! View the risk report.', 'success');
      } else if (caseData.status === 'failed') {
        throw new Error(caseData.risk_explanation || 'Processing failed');
      } else {
        // Async mode — poll until done
        const { promise, cancel } = pollCaseStatus(result.id);
        cancelPollRef.current = cancel;
        await promise;
        setState('done');
        addToast('Analysis complete! View the risk report.', 'success');
      }
    } catch (err: unknown) {
      setState('error');
      let msg = 'Upload failed';
      if (axios.isAxiosError(err)) {
        msg = err.response?.data?.detail || err.message;
      } else if (err instanceof Error) {
        msg = err.message;
      }
      setError(msg);
      addToast(msg, 'error');
    } finally {
      cancelPollRef.current = null;
    }
  }, [saleDeed, ec, selectedLangs]);

  const LANGUAGES = [
    { value: 'eng', label: 'English', native: '' },
    { value: 'kan', label: 'Kannada', native: 'ಕನ್ನಡ' },
    { value: 'hin', label: 'Hindi', native: 'हिन्दी' },
    { value: 'tam', label: 'Tamil', native: 'தமிழ்' },
    { value: 'tel', label: 'Telugu', native: 'తెలుగు' },
  ];

  const toggleLang = (value: string) => {
    if (value === 'eng') return; // English is always selected
    setSelectedLangs(prev => {
      const next = new Set(prev);
      if (next.has(value)) next.delete(value);
      else next.add(value);
      return next;
    });
  };

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-2xl font-bold text-slate-900 mb-2">Upload Documents</h1>
      <p className="text-slate-500 mb-8">
        Upload property documents for AI-powered risk analysis
      </p>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 sm:p-6 space-y-6">
        {/* Sale Deed Upload */}
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-2">
            Sale Deed <span className="text-slate-400">(recommended)</span>
          </label>
          <input
            ref={saleDeedRef}
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={e => setSaleDeed(e.target.files?.[0] || null)}
          />
          {saleDeed ? (
            <div className="flex items-center justify-between bg-blue-50 border border-blue-200 rounded-lg px-4 py-3">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-blue-600" />
                <span className="text-sm text-blue-900">{saleDeed.name}</span>
                <span className="text-xs text-blue-500">
                  ({(saleDeed.size / 1024 / 1024).toFixed(1)} MB)
                </span>
              </div>
              <button onClick={() => setSaleDeed(null)} className="text-blue-400 hover:text-blue-600">
                <X className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <button
              onClick={() => saleDeedRef.current?.click()}
              className="w-full border-2 border-dashed border-slate-300 rounded-lg p-6 sm:p-8 text-center hover:border-blue-400 hover:bg-blue-50 transition-colors"
            >
              <UploadIcon className="h-8 w-8 mx-auto text-slate-400 mb-2" />
              <p className="text-sm text-slate-600">Click to upload Sale Deed PDF</p>
            </button>
          )}
        </div>

        {/* EC Upload */}
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-2">
            Encumbrance Certificate <span className="text-slate-400">(optional)</span>
          </label>
          <input
            ref={ecRef}
            type="file"
            accept=".pdf"
            className="hidden"
            onChange={e => setEc(e.target.files?.[0] || null)}
          />
          {ec ? (
            <div className="flex items-center justify-between bg-green-50 border border-green-200 rounded-lg px-4 py-3">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-green-600" />
                <span className="text-sm text-green-900">{ec.name}</span>
                <span className="text-xs text-green-500">
                  ({(ec.size / 1024 / 1024).toFixed(1)} MB)
                </span>
              </div>
              <button onClick={() => setEc(null)} className="text-green-400 hover:text-green-600">
                <X className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <button
              onClick={() => ecRef.current?.click()}
              className="w-full border-2 border-dashed border-slate-300 rounded-lg p-6 sm:p-8 text-center hover:border-green-400 hover:bg-green-50 transition-colors"
            >
              <UploadIcon className="h-8 w-8 mx-auto text-slate-400 mb-2" />
              <p className="text-sm text-slate-600">Click to upload EC PDF</p>
            </button>
          )}
        </div>

        {/* Language Selector */}
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-2">
            Document Languages
          </label>
          <p className="text-xs text-slate-400 mb-3">
            Select all languages present in the documents for better OCR accuracy
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {LANGUAGES.map(l => (
              <label
                key={l.value}
                className={`flex items-center gap-2 border rounded-lg px-3 py-2.5 cursor-pointer transition-colors ${
                  selectedLangs.has(l.value)
                    ? 'border-blue-400 bg-blue-50'
                    : 'border-slate-200 hover:border-slate-300'
                } ${l.value === 'eng' ? 'opacity-90' : ''}`}
              >
                <input
                  type="checkbox"
                  checked={selectedLangs.has(l.value)}
                  onChange={() => toggleLang(l.value)}
                  disabled={l.value === 'eng'}
                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                <span className="text-sm text-slate-700">{l.label}</span>
                {l.native && (
                  <span className="text-xs text-slate-400">{l.native}</span>
                )}
              </label>
            ))}
          </div>
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-lg px-4 py-3 text-sm">
            {error}
          </div>
        )}

        {/* Upload Progress */}
        {state === 'uploading' && uploadProgress > 0 && (
          <div>
            <div className="flex items-center justify-between text-xs text-slate-500 mb-1">
              <span>Uploading...</span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="w-full bg-slate-200 rounded-full h-2">
              <div
                className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {/* Processing State */}
        {state === 'processing' && (
          <div className="bg-blue-50 border border-blue-200 rounded-lg px-4 py-4">
            <div className="flex items-center gap-3">
              <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
              <div>
                <p className="text-sm font-medium text-blue-900">Processing documents...</p>
                <p className="text-xs text-blue-600 mt-1">
                  OCR extraction and risk analysis in progress. This may take 30-60 seconds.
                </p>
              </div>
            </div>
          </div>
        )}

        {state === 'done' && caseId && (
          <div className="bg-green-50 border border-green-200 rounded-lg px-4 py-4">
            <div className="flex items-center gap-3">
              <CheckCircle className="h-5 w-5 text-green-600" />
              <div>
                <p className="text-sm font-medium text-green-900">Analysis complete!</p>
                <button
                  onClick={() => navigate(`/cases/${caseId}`)}
                  className="text-green-700 text-sm font-medium hover:underline mt-1"
                >
                  View Risk Report
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Submit Button */}
        <button
          onClick={handleSubmit}
          disabled={state === 'uploading' || state === 'processing'}
          className="w-full bg-blue-600 text-white py-3 rounded-lg font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {state === 'uploading' ? (
            <span className="flex items-center justify-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" /> Uploading...
            </span>
          ) : state === 'processing' ? (
            'Processing...'
          ) : (
            'Analyze Documents'
          )}
        </button>
      </div>
    </div>
  );
}
