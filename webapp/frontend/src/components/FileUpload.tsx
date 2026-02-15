import { useState, useCallback } from 'react';
import { 
  Upload, 
  AlertCircle, 
  CheckCircle, 
  X, 
  AlertTriangle,
  Sparkles,
  FileCheck,
} from 'lucide-react';
import { scenariosAPI, APIError } from '../api/client';
import type { ValidationResult, ScenarioSummary } from '../types';

interface FileUploadProps {
  onUploadSuccess: (file: { id: string; filename: string; scenarios: ScenarioSummary[]; selectedScenarioIds: number[] | null }) => void;
}

export default function FileUpload({ onUploadSuccess }: FileUploadProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [isValidating, setIsValidating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [validationResult, setValidationResult] = useState<ValidationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());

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
    if (droppedFile) {
      handleFileSelect(droppedFile);
    }
  }, []);

  const handleFileSelect = async (selectedFile: File) => {
    setError(null);
    setValidationResult(null);
    
    if (!selectedFile.name.endsWith('.yaml') && !selectedFile.name.endsWith('.yml')) {
      setError('Please select a YAML file (.yaml or .yml)');
      return;
    }
    
    setFile(selectedFile);
    setIsValidating(true);
    
    try {
      const result = await scenariosAPI.validate(selectedFile);
      setValidationResult(result);
      if (result.valid && result.scenarios.length > 0) {
        setSelectedIds(new Set(result.scenarios.map((s: ScenarioSummary) => s.testrail_id)));
      }
    } catch (err) {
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
        setError('Failed to validate file');
      }
    } finally {
      setIsValidating(false);
    }
  };

  const handleUpload = async () => {
    if (!file || !validationResult?.valid) return;
    
    setIsUploading(true);
    setError(null);
    
    try {
      const result = await scenariosAPI.upload(file);
      const allIds = result.scenarios.map((s: ScenarioSummary) => s.testrail_id);
      const isAllSelected = selectedIds.size === allIds.length;
      onUploadSuccess({
        ...result,
        selectedScenarioIds: isAllSelected ? null : Array.from(selectedIds),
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

  const handleClear = () => {
    setFile(null);
    setValidationResult(null);
    setError(null);
    setSelectedIds(new Set());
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
    <div className="space-y-5">
      {/* Drop Zone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`
          relative rounded-xl transition-all duration-200 overflow-hidden border-2 border-dashed
          ${isDragging 
            ? 'border-primary-400 bg-primary-50' 
            : file 
              ? 'border-emerald-300 bg-emerald-50'
              : 'border-surface-300 hover:border-primary-300 hover:bg-surface-50'
          }
        `}
      >
        {!file ? (
          <div className="py-16 px-8 text-center">
            <Upload className={`
              w-8 h-8 mx-auto mb-4 transition-colors
              ${isDragging ? 'text-primary-500' : 'text-surface-400'}
            `} />
            <p className="text-surface-700 font-medium mb-1">
              Drop your YAML file here
            </p>
            <p className="text-sm text-surface-500">
              or click to browse
            </p>
            <input
              type="file"
              accept=".yaml,.yml"
              onChange={(e) => e.target.files?.[0] && handleFileSelect(e.target.files[0])}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
          </div>
        ) : (
          <div className="py-6 px-6 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <FileCheck className="w-5 h-5 text-emerald-600" />
              <div>
                <p className="font-medium text-surface-900">{file.name}</p>
                <p className="text-sm text-surface-500">{(file.size / 1024).toFixed(1)} KB</p>
              </div>
            </div>
            <button
              onClick={handleClear}
              className="p-1.5 hover:bg-surface-200 rounded-lg transition-colors"
            >
              <X className="w-4 h-4 text-surface-500" />
            </button>
          </div>
        )}
      </div>

      {/* Validation Status */}
      {isValidating && (
        <div className="flex items-center gap-3 p-4 bg-surface-50 rounded-xl animate-fade-in">
          <div className="w-5 h-5 border-2 border-primary-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-surface-600 font-medium">Validating file...</span>
        </div>
      )}

      {/* Error Message */}
      {error && !validationResult && (
        <div className="flex items-start gap-3 p-4 bg-danger-50 border border-danger-200 rounded-xl animate-fade-in">
          <AlertCircle className="w-5 h-5 text-danger-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-medium text-danger-800">Validation Failed</p>
            <p className="text-sm text-danger-600 mt-1">{error}</p>
          </div>
        </div>
      )}

      {/* Validation Results */}
      {validationResult && (
        <div className="space-y-4 animate-fade-in-up">
          {/* Success/Failure Banner */}
          {validationResult.valid ? (
            <div className="flex items-start gap-4 p-5 bg-gradient-to-r from-success-50 to-success-50/50 border border-success-200 rounded-xl">
              <div className="w-10 h-10 bg-success-100 rounded-xl flex items-center justify-center flex-shrink-0">
                <CheckCircle className="w-5 h-5 text-success-600" />
              </div>
              <div>
                <p className="font-semibold text-success-800">File validated successfully</p>
                <p className="text-sm text-success-600 mt-1">
                  {validationResult.scenario_count} scenario{validationResult.scenario_count !== 1 ? 's' : ''} ready to run
                </p>
              </div>
            </div>
          ) : (
            <div className="flex items-start gap-4 p-5 bg-gradient-to-r from-danger-50 to-danger-50/50 border border-danger-200 rounded-xl">
              <div className="w-10 h-10 bg-danger-100 rounded-xl flex items-center justify-center flex-shrink-0">
                <AlertCircle className="w-5 h-5 text-danger-600" />
              </div>
              <div>
                <p className="font-semibold text-danger-800">Validation failed</p>
                <p className="text-sm text-danger-600 mt-1">
                  {validationResult.errors.length} error{validationResult.errors.length !== 1 ? 's' : ''} found
                </p>
              </div>
            </div>
          )}

          {/* Errors */}
          {validationResult.errors.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-5 py-3 bg-danger-50 border-b border-danger-100">
                <h4 className="font-semibold text-danger-800 text-sm">Errors</h4>
              </div>
              <ul className="divide-y divide-surface-100">
                {validationResult.errors.map((err, i) => (
                  <li key={i} className="px-5 py-3">
                    <div className="flex items-start gap-3">
                      <AlertCircle className="w-4 h-4 text-danger-500 flex-shrink-0 mt-0.5" />
                      <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2 mb-1">
                          {err.scenario_name && (
                            <span className="badge badge-danger">{err.scenario_name}</span>
                          )}
                          {err.field && (
                            <span className="font-mono text-xs text-surface-500">{err.field}</span>
                          )}
                        </div>
                        <span className="text-sm text-surface-700">{err.message}</span>
                        {err.line_number && (
                          <span className="text-xs text-surface-400 ml-2">(line {err.line_number})</span>
                        )}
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
              <div className="px-5 py-3 bg-warning-50 border-b border-warning-100">
                <h4 className="font-semibold text-warning-800 text-sm">Warnings</h4>
              </div>
              <ul className="divide-y divide-surface-100">
                {validationResult.warnings.map((warn, i) => (
                  <li key={i} className="px-5 py-3">
                    <div className="flex items-start gap-3">
                      <AlertTriangle className="w-4 h-4 text-warning-500 flex-shrink-0 mt-0.5" />
                      <div>
                        {warn.scenario_name && (
                          <span className="badge badge-warning mr-2">{warn.scenario_name}</span>
                        )}
                        <span className="text-sm text-surface-700">{warn.message}</span>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Scenarios Preview */}
          {validationResult.valid && validationResult.scenarios.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-5 py-4 bg-surface-50 border-b border-surface-200 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <Sparkles className="w-4 h-4 text-primary-500" />
                  <h4 className="font-semibold text-surface-800">Scenarios</h4>
                  <span className="badge badge-info">
                    {selectedIds.size} / {validationResult.scenarios.length}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => toggleAll(validationResult.scenarios)}
                  className="text-sm font-medium text-primary-600 hover:text-primary-700 transition-colors"
                >
                  {selectedIds.size === validationResult.scenarios.length ? 'Clear all' : 'Select all'}
                </button>
              </div>
              <div className="max-h-72 overflow-y-auto scrollbar-thin">
                <table className="w-full text-sm">
                  <thead className="bg-surface-50 sticky top-0 z-10">
                    <tr>
                      <th className="px-5 py-3 w-10"></th>
                      <th className="px-5 py-3 text-left font-semibold text-surface-600 text-xs uppercase tracking-wider">ID</th>
                      <th className="px-5 py-3 text-left font-semibold text-surface-600 text-xs uppercase tracking-wider">Name</th>
                      <th className="px-5 py-3 text-left font-semibold text-surface-600 text-xs uppercase tracking-wider">Markers</th>
                      <th className="px-5 py-3 text-center font-semibold text-surface-600 text-xs uppercase tracking-wider">Turns</th>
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
                        <td className="px-5 py-3">
                          <input
                            type="checkbox"
                            checked={selectedIds.has(scenario.testrail_id)}
                            onChange={() => toggleScenario(scenario.testrail_id)}
                            onClick={e => e.stopPropagation()}
                            className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
                          />
                        </td>
                        <td className="px-5 py-3 text-surface-500 text-sm">
                          {scenario.testrail_id}
                        </td>
                        <td className="px-5 py-3 text-surface-900 font-medium">
                          {scenario.name}
                        </td>
                        <td className="px-5 py-3">
                          <div className="flex flex-wrap gap-1.5">
                            {scenario.markers.slice(0, 3).map((marker) => (
                              <span
                                key={marker}
                                className="badge badge-neutral"
                              >
                                {marker}
                              </span>
                            ))}
                            {scenario.markers.length > 3 && (
                              <span className="text-xs text-surface-400">
                                +{scenario.markers.length - 3}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-5 py-3 text-center text-surface-600">
                          {scenario.max_turns}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Upload Button */}
          {validationResult.valid && (
            <button
              onClick={handleUpload}
              disabled={isUploading || selectedIds.size === 0}
              className="w-full flex items-center justify-center gap-2 py-3.5 text-base font-medium rounded-xl bg-gradient-to-b from-primary-500 to-primary-600 text-white shadow-soft hover:from-primary-600 hover:to-primary-700 hover:shadow-glow active:scale-[0.99] transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isUploading ? (
                <>
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  <span>Uploading...</span>
                </>
              ) : (
                <>
                  <Upload className="w-5 h-5" />
                  <span>
                    {selectedIds.size === validationResult.scenarios.length
                      ? 'Continue with All Scenarios'
                      : `Continue with ${selectedIds.size} Scenario${selectedIds.size !== 1 ? 's' : ''}`
                    }
                  </span>
                </>
              )}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
