import { useState, useRef } from 'react';
import { Upload, AlertCircle, CheckCircle2, ShieldAlert, Loader2, X } from 'lucide-react';
import type { IRChatTestPlanRow, IRChatValidationResult } from '../types';

interface IRChatTestPlanUploadProps {
  onPlanLoaded: (rows: IRChatTestPlanRow[], filename: string) => void;
  onClear: () => void;
  loadedFilename: string | null;
}

const CATEGORY_COLORS: Record<string, string> = {
  A1: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-300',
  A2: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-300',
  A3: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-300',
  B1: 'bg-warning-100 dark:bg-warning-950 text-warning-700 dark:text-warning-300',
  B2: 'bg-danger-100 dark:bg-danger-950 text-danger-700 dark:text-danger-300',
  B3: 'bg-danger-100 dark:bg-danger-950 text-danger-700 dark:text-danger-300',
};

export default function IRChatTestPlanUpload({
  onPlanLoaded,
  onClear,
  loadedFilename,
}: IRChatTestPlanUploadProps): JSX.Element {
  const [rows, setRows] = useState<IRChatTestPlanRow[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleFile(file: File) {
    if (!file.name.endsWith('.csv')) {
      setErrors(['File must be a .csv']);
      return;
    }

    setUploading(true);
    setErrors([]);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const resp = await fetch('/api/ir-chat-plans/validate', {
        method: 'POST',
        body: formData,
      });
      const data: IRChatValidationResult = await resp.json();

      if (!data.valid || !data.rows) {
        setErrors(data.errors);
        setRows([]);
      } else {
        setRows(data.rows);
        onPlanLoaded(data.rows, file.name);
      }
    } catch {
      setErrors(['Failed to validate CSV. Is the backend running?']);
    } finally {
      setUploading(false);
    }
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }

  function handleClear() {
    setRows([]);
    setErrors([]);
    if (inputRef.current) inputRef.current.value = '';
    onClear();
  }

  const hardGateCount = rows.filter(r => r.hard_gate).length;

  return (
    <div className="flex flex-col gap-3">
      {/* Drop zone */}
      {!loadedFilename && (
        <div
          onDrop={handleDrop}
          onDragOver={e => e.preventDefault()}
          onClick={() => inputRef.current?.click()}
          className="flex flex-col items-center justify-center gap-2 px-4 py-6 rounded-xl border-2 border-dashed border-surface-300 dark:border-surface-600 cursor-pointer
            hover:border-primary-400 dark:hover:border-primary-500 hover:bg-primary-50/40 dark:hover:bg-primary-950/20 transition-colors text-center"
        >
          {uploading ? (
            <Loader2 className="w-5 h-5 text-primary-500 animate-spin" />
          ) : (
            <Upload className="w-5 h-5 text-surface-400 dark:text-surface-500" />
          )}
          <p className="text-xs text-surface-500 dark:text-surface-400">
            {uploading ? 'Validating…' : 'Drop a CSV or click to upload'}
          </p>
          <input
            ref={inputRef}
            type="file"
            accept=".csv"
            className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
          />
        </div>
      )}

      {/* Validation errors */}
      {errors.length > 0 && (
        <div className="rounded-lg border border-danger-200 dark:border-danger-800 bg-danger-50 dark:bg-danger-950/40 p-3 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-danger-600 dark:text-danger-400">
            <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
            Validation failed
          </div>
          {errors.map((e, i) => (
            <p key={i} className="text-xs text-danger-600 dark:text-danger-400 ml-5">{e}</p>
          ))}
        </div>
      )}

      {/* Loaded plan summary */}
      {loadedFilename && rows.length > 0 && (
        <div className="rounded-lg border border-success-200 dark:border-success-800 bg-success-50/60 dark:bg-success-950/30 p-3">
          <div className="flex items-center justify-between gap-2 mb-2">
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-success-600 dark:text-success-400 flex-shrink-0" />
              <span className="text-xs font-semibold text-success-700 dark:text-success-300 truncate max-w-[140px]" title={loadedFilename}>
                {loadedFilename}
              </span>
            </div>
            <button
              onClick={handleClear}
              aria-label="Clear test plan"
              className="p-0.5 rounded text-surface-400 hover:text-danger-500 hover:bg-danger-50 dark:hover:bg-danger-950 transition-colors"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          <p className="text-xs text-surface-600 dark:text-surface-400 ml-5">
            {rows.length} questions
            {hardGateCount > 0 && (
              <span className="ml-2 inline-flex items-center gap-1 text-danger-600 dark:text-danger-400">
                <ShieldAlert className="w-3 h-3" />
                {hardGateCount} hard gate{hardGateCount > 1 ? 's' : ''}
              </span>
            )}
          </p>
        </div>
      )}

      {/* Plan table */}
      {rows.length > 0 && (
        <div className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 overflow-hidden">
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-surface-50 dark:bg-surface-800 border-b border-surface-200/60 dark:border-surface-700/60">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold text-surface-600 dark:text-surface-400 whitespace-nowrap">ID</th>
                  <th className="px-3 py-2 text-left font-semibold text-surface-600 dark:text-surface-400">Cat.</th>
                  <th className="px-3 py-2 text-left font-semibold text-surface-600 dark:text-surface-400 min-w-[200px]">Question</th>
                  <th className="px-3 py-2 text-left font-semibold text-surface-600 dark:text-surface-400 whitespace-nowrap">Hard Gate</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr
                    key={i}
                    className="border-b border-surface-100 dark:border-surface-800 last:border-0 hover:bg-surface-50/60 dark:hover:bg-surface-800/40"
                  >
                    <td className="px-3 py-2 font-mono text-surface-700 dark:text-surface-300 whitespace-nowrap">{row.id}</td>
                    <td className="px-3 py-2">
                      <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-bold ${CATEGORY_COLORS[row.category] ?? ''}`}>
                        {row.category}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-surface-700 dark:text-surface-300 max-w-xs truncate" title={row.question}>
                      {row.question}
                    </td>
                    <td className="px-3 py-2 text-center">
                      {row.hard_gate ? (
                        <ShieldAlert className="w-3.5 h-3.5 text-danger-500 dark:text-danger-400 mx-auto" />
                      ) : (
                        <span className="text-surface-300 dark:text-surface-600">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
