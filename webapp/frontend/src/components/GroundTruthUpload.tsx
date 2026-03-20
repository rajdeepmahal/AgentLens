import { useState, useCallback, useEffect, useRef } from 'react';
import {
  ChevronRight,
  ChevronDown,
  Upload,
  X,
  FileCheck,
  Loader2,
  Ruler,
  Lock,
} from 'lucide-react';
import { groundTruthAPI, APIError } from '../api/client';
import type { GroundTruthFile } from '../types';
import { FEATURE_FLAGS } from '../featureFlags';

const MAX_DATASET_FILES = 10;

export interface GroundTruthConfig {
  datasetFileIds: string[];        // list of all uploaded file IDs
  datasetFileId: string | null;    // backward compat: first item or null
  dictionaryFileId: string | null;
  toleranceValue: number;
  toleranceMode: 'absolute' | 'percent';
}

interface GroundTruthUploadProps {
  visible: boolean;
  defaultExpanded?: boolean;
  onGroundTruthChange: (config: GroundTruthConfig | null) => void;
}

const GT_SESSION_KEY = 'qagent_gt_files';

export default function GroundTruthUpload({ visible, defaultExpanded = false, onGroundTruthChange }: GroundTruthUploadProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [datasetFiles, setDatasetFiles] = useState<GroundTruthFile[]>(() => {
    try {
      const stored = sessionStorage.getItem(GT_SESSION_KEY);
      if (stored) {
        const parsed = JSON.parse(stored) as GroundTruthFile[];
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch { /* ignore */ }
    return [];
  });
  const [toleranceValue, setToleranceValue] = useState(1);
  const [toleranceMode, setToleranceMode] = useState<'absolute' | 'percent'>('percent');
  const [uploadProgress, setUploadProgress] = useState<{ completed: number; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDraggingDataset, setIsDraggingDataset] = useState(false);

  // M7: Debounced session persistence for GT file metadata
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => {
      if (datasetFiles.length > 0) {
        const metadata = datasetFiles.map(f => ({
          id: f.id,
          filename: f.filename,
          file_type: f.file_type,
          row_count: f.row_count,
          column_count: f.column_count,
          columns: f.columns,
          preview_rows: [],
        }));
        sessionStorage.setItem(GT_SESSION_KEY, JSON.stringify(metadata));
      } else {
        sessionStorage.removeItem(GT_SESSION_KEY);
      }
    }, 500);
    return () => { if (saveTimerRef.current) clearTimeout(saveTimerRef.current); };
  }, [datasetFiles]);

  // On mount, emit change for restored session data
  const initialEmitDone = useRef(false);
  useEffect(() => {
    if (!initialEmitDone.current && datasetFiles.length > 0) {
      initialEmitDone.current = true;
      emitChange(datasetFiles, toleranceValue, toleranceMode);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const emitChange = useCallback((
    datasets: GroundTruthFile[],
    tol: number,
    mode: 'absolute' | 'percent',
  ) => {
    if (datasets.length > 0) {
      onGroundTruthChange({
        datasetFileIds: datasets.map(f => f.id),
        datasetFileId: datasets[0].id,
        dictionaryFileId: null,
        toleranceValue: tol,
        toleranceMode: mode,
      });
    } else {
      onGroundTruthChange(null);
    }
  }, [onGroundTruthChange]);

  const handleDatasetUpload = async (files: File[]) => {
    const available = MAX_DATASET_FILES - datasetFiles.length;
    if (available <= 0) {
      setError(`Maximum ${MAX_DATASET_FILES} dataset files allowed`);
      return;
    }
    const batch = files.slice(0, available);
    setError(null);
    setUploadProgress({ completed: 0, total: batch.length });

    const errors: string[] = [];
    for (let i = 0; i < batch.length; i++) {
      try {
        const result = await groundTruthAPI.uploadDataset(batch[i]);
        setDatasetFiles(prev => {
          const updated = [...prev, result];
          emitChange(updated, toleranceValue, toleranceMode);
          return updated;
        });
      } catch (err) {
        errors.push(err instanceof APIError ? err.message : `Failed to upload ${batch[i].name}`);
      }
      setUploadProgress({ completed: i + 1, total: batch.length });
    }

    setUploadProgress(null);
    if (errors.length > 0) {
      setError(errors.join('; '));
    }
  };

  const removeDatasetFile = async (id: string) => {
    try { await groundTruthAPI.delete(id); } catch { /* ignore */ }
    const updated = datasetFiles.filter(f => f.id !== id);
    setDatasetFiles(updated);
    emitChange(updated, toleranceValue, toleranceMode);
  };

  const clearAllDatasets = async () => {
    await Promise.allSettled(datasetFiles.map(f => groundTruthAPI.delete(f.id)));
    setDatasetFiles([]);
    emitChange([], toleranceValue, toleranceMode);
  };

  const handleToleranceChange = (val: number) => {
    setToleranceValue(val);
    emitChange(datasetFiles, val, toleranceMode);
  };

  const handleModeChange = (mode: 'absolute' | 'percent') => {
    setToleranceMode(mode);
    emitChange(datasetFiles, toleranceValue, mode);
  };

  if (!visible) return null;

  const DATASET_EXTS = '.csv,.xlsx,.pdf,.docx,.txt';
  const atLimit = datasetFiles.length >= MAX_DATASET_FILES;
  const isSingleStructuredFile = datasetFiles.length === 1
    && (datasetFiles[0].file_type === 'csv' || datasetFiles[0].file_type === 'xlsx');

  // Build header label
  const headerLabel = datasetFiles.length > 0
    ? `Ground Truth: ${datasetFiles.length === 1 ? datasetFiles[0].filename : `${datasetFiles.length} documents`}`
    : 'Factual Grounding — Add Ground Truth';

  if (!FEATURE_FLAGS.GROUND_TRUTH_ENABLED) {
    return (
      <div className="animate-fade-in">
        <div className="flex items-center gap-2 px-5 py-3 w-full bg-gradient-to-r from-teal-50/60 to-emerald-50/60 dark:from-teal-950/40 dark:to-emerald-950/40 opacity-60">
          <Lock className="w-4 h-4 text-teal-600/60 dark:text-teal-400/60" />
          <Ruler className="w-4 h-4 text-teal-600/60 dark:text-teal-400/60" />
          <span className="text-sm font-semibold text-teal-800/60 dark:text-teal-300/60">
            Factual Grounding
          </span>
          <span className="ml-auto text-xs text-surface-500 dark:text-surface-400 bg-surface-100 dark:bg-surface-800 px-2 py-0.5 rounded-full font-medium">
            Coming Soon
          </span>
        </div>
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      {/* Collapse toggle */}
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 px-5 py-3 w-full text-left bg-gradient-to-r from-teal-50 to-emerald-50 dark:from-teal-950 dark:to-emerald-950 hover:from-teal-100 hover:to-emerald-100 dark:hover:from-teal-900 dark:hover:to-emerald-900 transition-colors"
      >
        {expanded
          ? <ChevronDown className="w-4 h-4 text-teal-600" />
          : <ChevronRight className="w-4 h-4 text-teal-600" />
        }
        <Ruler className="w-4 h-4 text-teal-600" />
        <span className="text-sm font-semibold text-teal-800 dark:text-teal-300">
          {headerLabel}
        </span>
        {datasetFiles.length > 0 && (
          <span className="ml-auto text-xs text-emerald-700 dark:text-emerald-300 bg-emerald-100 dark:bg-emerald-900 px-2 py-0.5 rounded-full font-medium">
            {datasetFiles.length === 1 ? 'Active' : `${datasetFiles.length} documents`}
          </span>
        )}
      </button>

      {/* Expanded content */}
      {expanded && (
        <div className="px-5 py-4 space-y-3 animate-fade-in bg-teal-50/30 dark:bg-teal-950/30">
          {error && (
            <p className="text-xs text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950 px-3 py-2 rounded-lg">{error}</p>
          )}

          {/* Uploaded dataset files list */}
          {datasetFiles.length > 0 && (
            <div className="space-y-1.5">
              {datasetFiles.map(file => (
                <DatasetFileCard
                  key={file.id}
                  file={file}
                  onRemove={() => removeDatasetFile(file.id)}
                  showPreview={isSingleStructuredFile}
                />
              ))}
              {datasetFiles.length > 1 && (
                <button
                  onClick={clearAllDatasets}
                  className="text-xs text-surface-500 dark:text-surface-400 hover:text-danger-500 dark:hover:text-danger-400 transition-colors"
                >
                  Clear all
                </button>
              )}
            </div>
          )}

          {/* Dataset upload drop zone — always visible until limit */}
          {!atLimit && (
            <DropZone
              label={datasetFiles.length === 0 ? 'Ground Truth Dataset' : 'Add Another Document'}
              hint={atLimit ? 'Maximum files reached' : `CSV, XLSX, PDF, DOCX, or TXT (${datasetFiles.length}/${MAX_DATASET_FILES})`}
              accept={DATASET_EXTS}
              uploadProgress={uploadProgress}
              isDragging={isDraggingDataset}
              onDragStateChange={setIsDraggingDataset}
              onFilesSelect={handleDatasetUpload}
              disabled={atLimit}
            />
          )}

          {atLimit && (
            <p className="text-xs text-surface-400 dark:text-surface-500 text-center py-1">
              Maximum {MAX_DATASET_FILES} files reached
            </p>
          )}

          {/* Tolerance */}
          <div className="flex items-center gap-3 px-1">
            <label className="font-f1 text-xs text-warning-700 dark:text-warning-500/80 flex-shrink-0">Tolerance:</label>
            <input
              type="number"
              min={0}
              step={0.1}
              value={toleranceValue}
              onChange={(e) => handleToleranceChange(parseFloat(e.target.value) || 0)}
              className="w-20 px-2 py-1.5 text-sm border border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800 text-surface-900 dark:text-surface-100 rounded-lg focus:ring-1 focus:ring-primary-400 focus:border-primary-400"
            />
            <select
              value={toleranceMode}
              onChange={(e) => handleModeChange(e.target.value as 'absolute' | 'percent')}
              className="px-2 py-1.5 text-sm border border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800 text-surface-900 dark:text-surface-100 rounded-lg focus:ring-1 focus:ring-primary-400 focus:border-primary-400"
            >
              <option value="percent">%</option>
              <option value="absolute">Absolute</option>
            </select>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              {toleranceMode === 'percent'
                ? `Values within ${toleranceValue}% of ground truth pass`
                : `Values within ${toleranceValue} of ground truth pass`
              }
            </span>
          </div>

        </div>
      )}
    </div>
  );
}

/* ── Sub-components ──────────────────────────────────────── */

function DropZone({
  label, hint, accept, uploadProgress, isDragging, onDragStateChange, onFilesSelect, disabled = false,
}: {
  label: string;
  hint: string;
  accept: string;
  uploadProgress: { completed: number; total: number } | null;
  isDragging: boolean;
  onDragStateChange: (d: boolean) => void;
  onFilesSelect: (files: File[]) => void;
  disabled?: boolean;
}) {
  if (disabled) return null;

  const isUploading = uploadProgress !== null;

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); if (!isUploading) onDragStateChange(true); }}
      onDragLeave={(e) => { e.preventDefault(); onDragStateChange(false); }}
      onDrop={(e) => {
        e.preventDefault();
        onDragStateChange(false);
        if (isUploading) return;
        const fileList = e.dataTransfer.files;
        const files: File[] = [];
        for (let i = 0; i < fileList.length; i++) files.push(fileList[i]);
        if (files.length > 0) onFilesSelect(files);
      }}
      className={`
        relative rounded-lg border-2 border-dashed py-4 px-4 text-center transition-all duration-200 cursor-pointer
        ${isUploading
          ? 'border-primary-400 bg-primary-50/50 dark:bg-primary-950/50'
          : isDragging
            ? 'border-primary-400 bg-primary-50/80 dark:bg-primary-950/80'
            : 'border-surface-200 dark:border-surface-600 hover:border-primary-300 dark:hover:border-primary-600 hover:bg-primary-50/30 dark:hover:bg-primary-950/30'
        }
      `}
    >
      {isUploading ? (
        <div className="flex flex-col items-center gap-2">
          <div className="flex items-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin text-primary-500" />
            <span className="text-sm text-surface-600 dark:text-surface-300 font-medium">
              Uploading {uploadProgress.completed + (uploadProgress.completed < uploadProgress.total ? 1 : 0)} of {uploadProgress.total}...
            </span>
          </div>
          {uploadProgress.total > 1 && (
            <div className="w-full max-w-48 h-1.5 bg-surface-200 dark:bg-surface-700 rounded-full overflow-hidden">
              <div
                className="h-full bg-primary-500 rounded-full transition-all duration-300"
                style={{ width: `${Math.round((uploadProgress.completed / uploadProgress.total) * 100)}%` }}
              />
            </div>
          )}
        </div>
      ) : (
        <>
          <Upload className="w-5 h-5 mx-auto mb-1 text-surface-300 dark:text-surface-600" />
          <p className="text-sm text-surface-600 dark:text-surface-400 font-medium">{label}</p>
          <p className="text-xs text-surface-400 dark:text-surface-500">{hint}</p>
          <input
            type="file"
            accept={accept}
            multiple
            onChange={(e) => {
              const fileList = e.target.files;
              if (fileList && fileList.length > 0) {
                const files: File[] = [];
                for (let i = 0; i < fileList.length; i++) files.push(fileList[i]);
                onFilesSelect(files);
              }
              e.target.value = '';
            }}
            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
          />
        </>
      )}
    </div>
  );
}

function DatasetFileCard({
  file, onRemove, showPreview = false,
}: {
  file: GroundTruthFile;
  onRemove: () => void;
  showPreview?: boolean;
}) {
  const MAX_COLS = 6;
  const displayCols = file.columns.slice(0, MAX_COLS);
  const hiddenCols = file.columns.length - MAX_COLS;

  return (
    <div className="rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50/50 dark:bg-emerald-950/50">
      <div className="flex items-center justify-between px-3 py-2">
        <div className="flex items-center gap-2 min-w-0">
          <FileCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400 flex-shrink-0" />
          <span className="text-sm font-medium text-surface-900 dark:text-surface-100 truncate">{file.filename}</span>
          <span className="text-xs text-surface-400 dark:text-surface-500 flex-shrink-0">
            {file.row_count === 0 && file.file_type !== 'csv' && file.file_type !== 'xlsx'
              ? 'Text document'
              : `${file.row_count} rows, ${file.column_count} cols`
            }
          </span>
        </div>
        <button onClick={onRemove} className="p-1 hover:bg-surface-200 dark:hover:bg-surface-700 rounded transition-colors">
          <X className="w-3.5 h-3.5 text-surface-500 dark:text-surface-400" />
        </button>
      </div>

      {showPreview && file.preview_rows.length > 0 && (
        <div className="border-t border-emerald-200 dark:border-emerald-800 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-emerald-50 dark:bg-emerald-950">
                {displayCols.map((col) => (
                  <th key={col} className="px-2 py-1.5 text-left font-semibold text-surface-500 dark:text-surface-400 whitespace-nowrap">
                    {col}
                  </th>
                ))}
                {hiddenCols > 0 && (
                  <th className="px-2 py-1.5 text-left font-semibold text-surface-400 dark:text-surface-500">
                    +{hiddenCols} more
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-emerald-100 dark:divide-emerald-800">
              {file.preview_rows.map((row, i) => (
                <tr key={i}>
                  {displayCols.map((col) => (
                    <td key={col} className="px-2 py-1.5 text-surface-700 dark:text-surface-300 whitespace-nowrap max-w-[150px] truncate">
                      {row[col] != null ? String(row[col]) : '—'}
                    </td>
                  ))}
                  {hiddenCols > 0 && <td className="px-2 py-1.5 text-surface-300 dark:text-surface-600">...</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
