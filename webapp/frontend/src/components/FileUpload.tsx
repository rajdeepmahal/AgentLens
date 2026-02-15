import { useState, useCallback } from 'react';
import { Upload, FileText, AlertCircle, CheckCircle, X, AlertTriangle } from 'lucide-react';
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
    // Reset state
    setError(null);
    setValidationResult(null);
    
    // Check file type
    if (!selectedFile.name.endsWith('.yaml') && !selectedFile.name.endsWith('.yml')) {
      setError('Please select a YAML file (.yaml or .yml)');
      return;
    }
    
    setFile(selectedFile);
    setIsValidating(true);
    
    try {
      const result = await scenariosAPI.validate(selectedFile);
      setValidationResult(result);
      // Select all scenarios by default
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
    <div className="space-y-4">
      {/* Drop Zone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`
          relative border-2 border-dashed rounded-xl p-8 text-center transition-all
          ${isDragging 
            ? 'border-primary-500 bg-primary-50' 
            : 'border-slate-300 hover:border-slate-400 bg-white'
          }
          ${file ? 'border-solid' : ''}
        `}
      >
        {!file ? (
          <>
            <Upload className={`w-12 h-12 mx-auto mb-4 ${isDragging ? 'text-primary-500' : 'text-slate-400'}`} />
            <p className="text-lg font-medium text-slate-700 mb-1">
              Drop your scenarios.yaml file here
            </p>
            <p className="text-sm text-slate-500 mb-4">
              or click to browse
            </p>
            <input
              type="file"
              accept=".yaml,.yml"
              onChange={(e) => e.target.files?.[0] && handleFileSelect(e.target.files[0])}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
          </>
        ) : (
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-slate-100 rounded-lg flex items-center justify-center">
                <FileText className="w-5 h-5 text-slate-600" />
              </div>
              <div className="text-left">
                <p className="font-medium text-slate-900">{file.name}</p>
                <p className="text-sm text-slate-500">
                  {(file.size / 1024).toFixed(1)} KB
                </p>
              </div>
            </div>
            <button
              onClick={handleClear}
              className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
            >
              <X className="w-5 h-5 text-slate-500" />
            </button>
          </div>
        )}
      </div>

      {/* Validation Status */}
      {isValidating && (
        <div className="flex items-center gap-3 p-4 bg-slate-50 rounded-lg">
          <div className="w-5 h-5 border-2 border-primary-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-slate-600">Validating file...</span>
        </div>
      )}

      {/* Error Message */}
      {error && !validationResult && (
        <div className="flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-lg">
          <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-medium text-red-800">Validation Failed</p>
            <p className="text-sm text-red-600">{error}</p>
          </div>
        </div>
      )}

      {/* Validation Results */}
      {validationResult && (
        <div className="space-y-4">
          {/* Success/Failure Banner */}
          {validationResult.valid ? (
            <div className="flex items-start gap-3 p-4 bg-green-50 border border-green-200 rounded-lg">
              <CheckCircle className="w-5 h-5 text-green-500 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-medium text-green-800">File validated successfully</p>
                <p className="text-sm text-green-600">
                  {validationResult.scenario_count} scenario{validationResult.scenario_count !== 1 ? 's' : ''} found
                </p>
              </div>
            </div>
          ) : (
            <div className="flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-lg">
              <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-medium text-red-800">Validation failed</p>
                <p className="text-sm text-red-600">
                  {validationResult.errors.length} error{validationResult.errors.length !== 1 ? 's' : ''} found
                </p>
              </div>
            </div>
          )}

          {/* Errors */}
          {validationResult.errors.length > 0 && (
            <div className="bg-white border border-red-200 rounded-lg overflow-hidden">
              <div className="px-4 py-3 bg-red-50 border-b border-red-200">
                <h4 className="font-medium text-red-800">Errors</h4>
              </div>
              <ul className="divide-y divide-red-100">
                {validationResult.errors.map((err, i) => (
                  <li key={i} className="px-4 py-3">
                    <div className="flex items-start gap-2">
                      <AlertCircle className="w-4 h-4 text-red-500 flex-shrink-0 mt-0.5" />
                      <div>
                        {err.scenario_name && (
                          <span className="text-xs font-medium text-red-600 bg-red-100 px-2 py-0.5 rounded mr-2">
                            {err.scenario_name}
                          </span>
                        )}
                        {err.field && (
                          <span className="text-xs font-mono text-slate-500 mr-2">
                            {err.field}:
                          </span>
                        )}
                        <span className="text-sm text-slate-700">{err.message}</span>
                        {err.line_number && (
                          <span className="text-xs text-slate-400 ml-2">
                            (line {err.line_number})
                          </span>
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
            <div className="bg-white border border-amber-200 rounded-lg overflow-hidden">
              <div className="px-4 py-3 bg-amber-50 border-b border-amber-200">
                <h4 className="font-medium text-amber-800">Warnings</h4>
              </div>
              <ul className="divide-y divide-amber-100">
                {validationResult.warnings.map((warn, i) => (
                  <li key={i} className="px-4 py-3">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0 mt-0.5" />
                      <div>
                        {warn.scenario_name && (
                          <span className="text-xs font-medium text-amber-600 bg-amber-100 px-2 py-0.5 rounded mr-2">
                            {warn.scenario_name}
                          </span>
                        )}
                        <span className="text-sm text-slate-700">{warn.message}</span>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Scenarios Preview */}
          {validationResult.valid && validationResult.scenarios.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <h4 className="font-medium text-slate-800">Scenarios</h4>
                  <span className="text-xs text-slate-500">
                    {selectedIds.size} of {validationResult.scenarios.length} selected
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
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 sticky top-0">
                    <tr>
                      <th className="px-4 py-2 w-8"></th>
                      <th className="px-4 py-2 text-left font-medium text-slate-600">ID</th>
                      <th className="px-4 py-2 text-left font-medium text-slate-600">Name</th>
                      <th className="px-4 py-2 text-left font-medium text-slate-600">Markers</th>
                      <th className="px-4 py-2 text-center font-medium text-slate-600">Turns</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {validationResult.scenarios.map((scenario) => (
                      <tr
                        key={scenario.testrail_id}
                        onClick={() => toggleScenario(scenario.testrail_id)}
                        className={`cursor-pointer transition-colors ${
                          selectedIds.has(scenario.testrail_id)
                            ? 'bg-primary-50 hover:bg-primary-100'
                            : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-4 py-2">
                          <input
                            type="checkbox"
                            checked={selectedIds.has(scenario.testrail_id)}
                            onChange={() => toggleScenario(scenario.testrail_id)}
                            onClick={e => e.stopPropagation()}
                            className="w-4 h-4 text-primary-600 border-slate-300 rounded focus:ring-primary-500"
                          />
                        </td>
                        <td className="px-4 py-2 font-mono text-slate-600">
                          {scenario.testrail_id}
                        </td>
                        <td className="px-4 py-2 text-slate-900">
                          {scenario.name}
                        </td>
                        <td className="px-4 py-2">
                          <div className="flex flex-wrap gap-1">
                            {scenario.markers.slice(0, 3).map((marker) => (
                              <span
                                key={marker}
                                className="text-xs bg-slate-100 text-slate-600 px-2 py-0.5 rounded"
                              >
                                {marker}
                              </span>
                            ))}
                            {scenario.markers.length > 3 && (
                              <span className="text-xs text-slate-400">
                                +{scenario.markers.length - 3}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-2 text-center text-slate-600">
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
              className="w-full py-3 bg-primary-600 hover:bg-primary-700 disabled:bg-primary-400 text-white font-medium rounded-lg transition-colors flex items-center justify-center gap-2"
            >
              {isUploading ? (
                <>
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Uploading...
                </>
              ) : (
                <>
                  <Upload className="w-5 h-5" />
                  {selectedIds.size === validationResult.scenarios.length
                    ? 'Upload and Continue'
                    : `Upload and Run ${selectedIds.size} Scenario${selectedIds.size !== 1 ? 's' : ''}`
                  }
                </>
              )}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
