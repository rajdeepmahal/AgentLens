import { useState, useCallback, useEffect, useRef } from 'react';
import {
  Upload,
  AlertCircle,
  CheckCircle,
  X,
  AlertTriangle,
  Sparkles,
  FileCheck,
  Loader2,
} from 'lucide-react';
import { scenariosAPI, APIError } from '../api/client';
import type { ValidationResult, ScenarioSummary } from '../types';

interface RestoredFile {
  id: string;
  filename: string;
  scenarios: ScenarioSummary[];
  selectedScenarioIds: number[] | null;
}

interface FileUploadProps {
  onUploadSuccess: (file: { id: string; filename: string; scenarios: ScenarioSummary[]; selectedScenarioIds: number[] | null }) => void;
  onSelectionChange?: (ids: number[] | null) => void;
  onClear?: () => void;
  restoredFile?: RestoredFile | null;
  /** Slot rendered between the file chip and the scenario table (e.g. Ground Truth upload) */
  afterUploadSlot?: React.ReactNode;
}

export default function FileUpload({ onUploadSuccess, onSelectionChange, onClear, restoredFile, afterUploadSlot }: FileUploadProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [isValidating, setIsValidating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isUploaded, setIsUploaded] = useState(() => !!restoredFile);
  const [validationResult, setValidationResult] = useState<ValidationResult | null>(() => {
    if (restoredFile) {
      return { valid: true, scenario_count: restoredFile.scenarios.length, scenarios: restoredFile.scenarios, warnings: [], errors: [] };
    }
    return null;
  });
  const [error, setError] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => {
    if (restoredFile) {
      if (restoredFile.selectedScenarioIds) {
        return new Set(restoredFile.selectedScenarioIds);
      }
      return new Set(restoredFile.scenarios.map(s => s.testrail_id));
    }
    return new Set();
  });
  const allScenariosRef = useRef<ScenarioSummary[]>(restoredFile?.scenarios ?? []);
  const restoredRef = useRef(false);
  // Abort in-flight validate/upload if user selects a new file or component unmounts
  const abortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // On mount, notify parent of restored state; on unmount, abort in-flight requests
  useEffect(() => {
    if (restoredFile && !restoredRef.current) {
      restoredRef.current = true;
      onUploadSuccess({
        id: restoredFile.id,
        filename: restoredFile.filename,
        scenarios: restoredFile.scenarios,
        selectedScenarioIds: restoredFile.selectedScenarioIds,
      });
    }
    return () => { abortRef.current?.abort(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile) handleFileSelect(droppedFile);
  }, []);

  // Notify parent when selection changes (only after upload is done)
  useEffect(() => {
    if (!isUploaded || !validationResult?.valid || allScenariosRef.current.length === 0) return;
    if (onSelectionChange) {
      const allIds = allScenariosRef.current.map(s => s.testrail_id);
      const isAll = selectedIds.size === allIds.length;
      onSelectionChange(isAll ? null : Array.from(selectedIds));
    }
  }, [selectedIds, isUploaded]);

  const doUpload = async (uploadFile: File, _scenarios: ScenarioSummary[], initialIds: Set<number>, signal?: AbortSignal) => {
    setIsUploading(true);
    try {
      const result = await scenariosAPI.upload(uploadFile, signal);
      allScenariosRef.current = result.scenarios;
      setIsUploaded(true);
      const allIds = result.scenarios.map((s: ScenarioSummary) => s.testrail_id);
      const isAll = initialIds.size === allIds.length;
      onUploadSuccess({
        ...result,
        selectedScenarioIds: isAll ? null : Array.from(initialIds),
      });
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to upload file');
      }
    } finally {
      setIsUploading(false);
    }
  };

  const handleFileSelect = async (selectedFile: File) => {
    // Abort any in-flight validate/upload from a previous file selection
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    // Auto-timeout after 30 seconds to prevent infinite hangs
    const timeout = setTimeout(() => controller.abort(), 30_000);

    setError(null);
    setValidationResult(null);
    setIsUploaded(false);
    setSelectedIds(new Set());
    allScenariosRef.current = [];

    if (!selectedFile.name.endsWith('.yaml') && !selectedFile.name.endsWith('.yml') && !selectedFile.name.endsWith('.csv')) {
      setError('Please select a YAML (.yaml, .yml) or CSV (.csv) file');
      clearTimeout(timeout);
      return;
    }

    setFile(selectedFile);
    setIsValidating(true);

    try {
      const result = await scenariosAPI.validate(selectedFile, controller.signal);
      setValidationResult(result);
      if (result.valid && result.scenarios.length > 0) {
        const ids = new Set<number>(result.scenarios.map((s: ScenarioSummary) => s.testrail_id));
        setSelectedIds(ids);
        // Auto-upload — the user's only job is to pick scenarios, not manage uploads
        await doUpload(selectedFile, result.scenarios, ids, controller.signal);
      }
    } catch (err) {
      // Ignore aborted requests (user selected a new file or component unmounted)
      if (controller.signal.aborted) return;
      if (err instanceof APIError) {
        setError(err.message);
        if (err.data?.errors) {
          setValidationResult({
            valid: false,
            scenario_count: 0,
            errors: err.data.errors,
            warnings: err.data.warnings || [],
            scenarios: [],
          });
        }
      } else {
        setError('Failed to validate file. The server may be busy — please try again.');
      }
    } finally {
      clearTimeout(timeout);
      // Only clear isValidating if this controller is still the active one
      // (prevents a stale callback from hiding a newer validation's spinner)
      if (abortRef.current === controller) {
        setIsValidating(false);
      }
    }
  };

  const handleClear = () => {
    abortRef.current?.abort();
    setFile(null);
    setIsValidating(false);
    setValidationResult(null);
    setError(null);
    setSelectedIds(new Set());
    setIsUploaded(false);
    allScenariosRef.current = [];
    onClear?.();
  };

  const toggleScenario = (id: number) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = (scenarios: ScenarioSummary[]) => {
    if (selectedIds.size === scenarios.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(scenarios.map(s => s.testrail_id)));
    }
  };

  return (
    <div className="space-y-4">
      {/* Drop Zone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => !file && fileInputRef.current?.click()}
        className={`
          relative rounded-xl transition-all duration-200 overflow-hidden border-2 border-dashed cursor-pointer
          ${isDragging
            ? 'border-primary-400 bg-primary-50/80 shadow-lg shadow-primary-200/30'
            : file
              ? 'border-emerald-400 bg-gradient-to-br from-emerald-50 to-teal-50/50'
              : 'border-primary-200/60 bg-white/60 hover:border-primary-300 hover:bg-primary-50/40 hover:shadow-md hover:shadow-primary-100/20'
          }
        `}
      >
        {!file ? (
          <div className="py-12 px-8 text-center">
            <Upload className={`
              w-8 h-8 mx-auto mb-4 transition-colors
              ${isDragging ? 'text-primary-500' : 'text-primary-300'}
            `} />
            <p className="text-surface-700 font-medium mb-1">Drop your YAML or CSV file here</p>
            <p className="text-sm text-surface-500">or click to browse</p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".yaml,.yml,.csv"
              onChange={(e) => e.target.files?.[0] && handleFileSelect(e.target.files[0])}
              className="hidden"
            />
          </div>
        ) : (
          <div className="py-4 px-5 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <FileCheck className="w-5 h-5 text-emerald-600 flex-shrink-0" />
              <div>
                <p className="font-medium text-surface-900 text-sm">{file.name}</p>
                <p className="text-xs text-surface-500">{(file.size / 1024).toFixed(1)} KB</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {isUploading && (
                <div className="flex items-center gap-1.5 text-xs text-surface-400">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Saving...</span>
                </div>
              )}
              {isUploaded && (
                <div className="flex items-center gap-1.5 text-xs text-emerald-600">
                  <CheckCircle className="w-3.5 h-3.5" />
                  <span>Ready</span>
                </div>
              )}
              <button
                onClick={handleClear}
                className="p-1.5 hover:bg-surface-200 rounded-lg transition-colors ml-1"
              >
                <X className="w-4 h-4 text-surface-500" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Validating */}
      {isValidating && (
        <div className="flex items-center gap-3 p-4 bg-surface-50 dark:bg-surface-800 rounded-xl animate-fade-in">
          <div className="w-4 h-4 border-2 border-primary-500 border-t-transparent rounded-full animate-spin flex-shrink-0" />
          <span className="text-surface-600 dark:text-surface-400 text-sm">
            Validating {file ? <strong>{file.name}</strong> : 'file'}…
          </span>
        </div>
      )}

      {/* Error */}
      {error && !validationResult && (
        <div className="flex items-start gap-3 p-4 bg-danger-50 border border-danger-200 rounded-xl animate-fade-in">
          <AlertCircle className="w-5 h-5 text-danger-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-medium text-danger-800 text-sm">Validation Failed</p>
            <p className="text-sm text-danger-600 mt-0.5">{error}</p>
          </div>
        </div>
      )}

      {/* Validation Results */}
      {validationResult && (
        <div className="space-y-3 animate-fade-in-up">
          {/* Error banner — only shown when validation fails */}
          {!validationResult.valid && (
            <div className="flex items-start gap-3 p-4 bg-danger-50 border border-danger-200 rounded-xl">
              <AlertCircle className="w-4 h-4 text-danger-500 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-danger-800 text-sm">Validation failed</p>
                <p className="text-sm text-danger-600">{validationResult.errors.length} error{validationResult.errors.length !== 1 ? 's' : ''} found</p>
              </div>
            </div>
          )}

          {/* Errors */}
          {validationResult.errors.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-4 py-2.5 bg-danger-50 border-b border-danger-100">
                <h4 className="font-semibold text-danger-800 text-xs uppercase tracking-wider">Errors</h4>
              </div>
              <ul className="divide-y divide-surface-100">
                {validationResult.errors.map((err, i) => (
                  <li key={i} className="px-4 py-3">
                    <div className="flex items-start gap-2.5">
                      <AlertCircle className="w-3.5 h-3.5 text-danger-500 flex-shrink-0 mt-0.5" />
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                          {err.scenario_name && <span className="badge badge-danger">{err.scenario_name}</span>}
                          {err.field && <span className="font-mono text-xs text-surface-500">{err.field}</span>}
                        </div>
                        <span className="text-sm text-surface-700">{err.message}</span>
                        {err.line_number && <span className="text-xs text-surface-400 ml-1">(line {err.line_number})</span>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Warnings */}
          {validationResult.warnings.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-4 py-2.5 bg-warning-50 border-b border-warning-100">
                <h4 className="font-semibold text-warning-800 text-xs uppercase tracking-wider">Warnings</h4>
              </div>
              <ul className="divide-y divide-surface-100">
                {validationResult.warnings.map((warn, i) => (
                  <li key={i} className="px-4 py-3">
                    <div className="flex items-start gap-2.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-warning-500 flex-shrink-0 mt-0.5" />
                      <div>
                        {warn.scenario_name && <span className="badge badge-warning mr-2">{warn.scenario_name}</span>}
                        <span className="text-sm text-surface-700">{warn.message}</span>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Slot: Ground Truth upload (or other content between file info and scenario table) */}
          {validationResult.valid && afterUploadSlot}

          {/* Scenario Selection Table */}
          {validationResult.valid && validationResult.scenarios.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-4 py-3 bg-gradient-to-r from-primary-50 to-indigo-50 border-b border-primary-100/50 flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <Sparkles className="w-4 h-4 text-primary-500" />
                  <span className="font-semibold text-surface-800 text-sm">Scenarios</span>
                  <span className="badge badge-info">
                    {selectedIds.size} / {validationResult.scenarios.length}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => toggleAll(validationResult.scenarios)}
                  className="text-xs font-medium text-primary-600 hover:text-primary-700 transition-colors"
                >
                  {selectedIds.size === validationResult.scenarios.length ? 'Clear all' : 'Select all'}
                </button>
              </div>
              <div className="overflow-y-auto scrollbar-thin">
                <table className="w-full text-sm">
                  <thead className="bg-surface-50 sticky top-0 z-10">
                    <tr>
                      <th className="px-4 py-2.5 w-8"></th>
                      <th className="px-4 py-2.5 text-left font-semibold text-surface-500 text-xs uppercase tracking-wider w-8">#</th>
                      <th className="px-4 py-2.5 text-left font-semibold text-surface-500 text-xs uppercase tracking-wider">Name</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-surface-100">
                    {validationResult.scenarios.map((scenario) => (
                      <tr
                        key={scenario.testrail_id}
                        onClick={() => toggleScenario(scenario.testrail_id)}
                        className={`cursor-pointer transition-colors duration-150 ${
                          selectedIds.has(scenario.testrail_id)
                            ? 'bg-primary-50/70 hover:bg-primary-100/70'
                            : 'hover:bg-surface-50'
                        }`}
                      >
                        <td className="px-4 py-2.5">
                          <input
                            type="checkbox"
                            checked={selectedIds.has(scenario.testrail_id)}
                            onChange={() => toggleScenario(scenario.testrail_id)}
                            onClick={e => e.stopPropagation()}
                            className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
                          />
                        </td>
                        <td className="px-4 py-2.5 text-surface-400 text-xs">{validationResult.scenarios.indexOf(scenario) + 1}</td>
                        <td className="px-4 py-2.5 text-surface-900 font-medium">{scenario.name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
