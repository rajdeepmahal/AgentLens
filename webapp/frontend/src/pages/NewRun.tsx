import { useState, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { 
  Upload, 
  Settings, 
  Check,
  AlertCircle,
  ArrowRight,
  ArrowLeft,
  Rocket,
  Zap,
} from 'lucide-react';
import FileUpload from '../components/FileUpload';
import ConfigForm, { ConfigFormData } from '../components/ConfigForm';
import ProgressTracker from '../components/ProgressTracker';
import { runsAPI, APIError } from '../api/client';
import type { ScenarioSummary, RunCompletedEvent } from '../types';

type Step = 'upload' | 'config' | 'run';

interface UploadedFile {
  id: string;
  filename: string;
  scenarios: ScenarioSummary[];
  selectedScenarioIds: number[] | null;
}

const steps = [
  { id: 'upload' as const, label: 'Upload', description: 'Add scenarios', icon: Upload },
  { id: 'config' as const, label: 'Configure', description: 'Set parameters', icon: Settings },
  { id: 'run' as const, label: 'Execute', description: 'Run tests', icon: Rocket },
];

// Check if saved config exists with non-sensitive fields populated
function hasSavedConfig(): boolean {
  try {
    const saved = localStorage.getItem('qagent_config');
    if (!saved) return false;
    
    const config = JSON.parse(saved) as Partial<ConfigFormData>;
    // Check if at least some key fields are saved (excluding password/api key which are never saved)
    return !!(config.user_email && config.organization_id && config.base_url);
  } catch {
    return false;
  }
}

export default function NewRun() {
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState<Step>('upload');
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [config, setConfig] = useState<ConfigFormData | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasSavedSettings, setHasSavedSettings] = useState(false);

  const currentStepIndex = steps.findIndex(s => s.id === currentStep);

  // Check for saved config on mount
  useEffect(() => {
    setHasSavedSettings(hasSavedConfig());
  }, []);

  const handleUploadSuccess = (file: UploadedFile) => {
    setUploadedFile(file);
    setCurrentStep('config');
  };

  const handleConfigChange = useCallback((newConfig: ConfigFormData) => {
    setConfig(newConfig);
  }, []);

  const validateConfig = (): string | null => {
    if (!config) return 'Configuration is required';
    if (!config.user_email) return 'Email is required';
    if (!config.password) return 'Password is required';
    if (!config.organization_id) return 'Organization ID is required';
    if (!config.user_id_q4) return 'User ID is required';
    if (!config.llm_api_key) return 'LLM API key is required';
    return null;
  };

  const handleStartRun = async () => {
    if (!uploadedFile || !config) return;

    const validationError = validateConfig();
    if (validationError) {
      setError(validationError);
      return;
    }

    setIsStarting(true);
    setError(null);

    try {
      const result = await runsAPI.start({
        scenario_file_id: uploadedFile.id,
        password: config.password,
        llm_api_key: config.llm_api_key,
        environment: config.environment,
        base_url: config.base_url,
        api_url: config.api_url,
        user_email: config.user_email,
        organization_id: config.organization_id,
        user_id_q4: config.user_id_q4,
        organization_name: config.organization_name,
        symbol: config.symbol,
        exchange: config.exchange,
        q4_security_id: config.q4_security_id,
        llm_model: config.llm_model,
        q_agent_version: config.q_agent_version,
        stream_enabled: config.stream_enabled,
        parallel_workers: config.parallel_workers,
        max_retries: config.max_retries,
        timeout_seconds: config.timeout_seconds,
        scenario_ids: uploadedFile.selectedScenarioIds,
      });

      setRunId(result.id);
      setCurrentStep('run');
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to start test run');
      }
    } finally {
      setIsStarting(false);
    }
  };

  const handleRunComplete = (results: RunCompletedEvent) => {
    console.log('Run completed:', results);
  };

  const canProceed = () => {
    switch (currentStep) {
      case 'upload':
        return !!uploadedFile;
      case 'config':
        return validateConfig() === null;
      default:
        return false;
    }
  };

  return (
    <div className="max-w-4xl mx-auto animate-fade-in">
      {/* Modern Step Indicator */}
      <div className="mb-8">
        {/* Step Pills */}
        <div className="flex items-center justify-center gap-2">
          {steps.map((step, index) => {
            const Icon = step.icon;
            const isActive = currentStep === step.id;
            const isPast = currentStepIndex > index;
            const isFuture = currentStepIndex < index;
            
            return (
              <div key={step.id} className="flex items-center">
                {/* Step Pill */}
                <button
                  onClick={() => {
                    if (isPast) {
                      setCurrentStep(step.id);
                    }
                  }}
                  disabled={isFuture}
                  className={`
                    flex items-center gap-3 px-5 py-3 rounded-2xl transition-all duration-300
                    ${isActive 
                      ? 'bg-primary-600 text-white shadow-glow scale-105' 
                      : isPast 
                        ? 'bg-success-100 text-success-700 hover:bg-success-200 cursor-pointer'
                        : 'bg-surface-100 text-surface-400 cursor-not-allowed'
                    }
                  `}
                >
                  <div className={`
                    w-8 h-8 rounded-xl flex items-center justify-center transition-colors
                    ${isActive 
                      ? 'bg-white/20' 
                      : isPast 
                        ? 'bg-success-200'
                        : 'bg-surface-200'
                    }
                  `}>
                    {isPast ? (
                      <Check className="w-4 h-4" />
                    ) : (
                      <Icon className="w-4 h-4" />
                    )}
                  </div>
                  <div className="text-left hidden sm:block">
                    <div className="text-sm font-semibold">{step.label}</div>
                    <div className={`text-xs ${isActive ? 'text-white/70' : isPast ? 'text-success-600' : 'text-surface-400'}`}>
                      {step.description}
                    </div>
                  </div>
                </button>

                {/* Connector */}
                {index < steps.length - 1 && (
                  <div className={`
                    w-8 h-0.5 mx-1 transition-colors duration-300
                    ${isPast ? 'bg-success-300' : 'bg-surface-200'}
                  `} />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Step Content */}
      <div className="card-elevated p-8 animate-fade-in-up">
        {/* Upload Step */}
        {currentStep === 'upload' && (
          <FileUpload onUploadSuccess={handleUploadSuccess} />
        )}

        {/* Config Step */}
        {currentStep === 'config' && (
          <div className="space-y-6">
            {/* Saved Config Notice */}
            {hasSavedSettings && (
              <div className="flex items-center gap-3 p-3 bg-blue-50 border border-blue-200 rounded-lg">
                <Zap className="w-4 h-4 text-blue-600 flex-shrink-0" />
                <p className="text-sm text-blue-700">
                  Settings loaded from last session. Enter your <strong>password</strong> and <strong>API key</strong> to continue.
                </p>
              </div>
            )}

            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-xl font-semibold text-surface-900 mb-1">
                  {hasSavedSettings ? 'Review Configuration' : 'Configure Your Run'}
                </h2>
                <p className="text-sm text-surface-500">
                  {uploadedFile?.selectedScenarioIds
                    ? `${uploadedFile.selectedScenarioIds.length} of ${uploadedFile.scenarios.length} scenarios`
                    : `${uploadedFile?.scenarios.length} scenarios`
                  }
                  <span className="text-surface-300 mx-1">•</span>
                  <span className="text-surface-400">{uploadedFile?.filename}</span>
                </p>
              </div>
            </div>

            <ConfigForm 
              onConfigChange={handleConfigChange}
              initialConfig={config || undefined}
            />

            {error && (
              <div className="flex items-start gap-3 p-4 bg-danger-50 border border-danger-200 rounded-xl animate-fade-in">
                <AlertCircle className="w-5 h-5 text-danger-500 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium text-danger-800">Configuration Error</p>
                  <p className="text-sm text-danger-600 mt-1">{error}</p>
                </div>
              </div>
            )}

            {/* Action Bar */}
            <div className="flex items-center justify-between pt-6 border-t border-surface-200">
              <button
                onClick={() => setCurrentStep('upload')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-surface-600 hover:text-surface-900 hover:bg-surface-100 rounded-xl font-medium text-sm transition-all"
              >
                <ArrowLeft className="w-4 h-4 flex-shrink-0" />
                <span>Back</span>
              </button>
              <button
                onClick={handleStartRun}
                disabled={isStarting || !canProceed()}
                className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-b from-primary-500 to-primary-600 text-white font-medium text-sm rounded-xl shadow-soft hover:from-primary-600 hover:to-primary-700 hover:shadow-glow active:scale-[0.98] transition-all disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isStarting ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin flex-shrink-0" />
                    <span>Starting...</span>
                  </>
                ) : (
                  <>
                    <span>Start Test Run</span>
                    <ArrowRight className="w-4 h-4 flex-shrink-0" />
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Run Step */}
        {currentStep === 'run' && runId && uploadedFile && (
          <div className="space-y-6">
            <div className="flex items-center justify-end mb-4">
              <button
                onClick={() => navigate(`/runs/${runId}`)}
                className="btn-secondary"
              >
                View Full Details
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>

            <ProgressTracker
              runId={runId}
              totalScenarios={uploadedFile.selectedScenarioIds?.length ?? uploadedFile.scenarios.length}
              onComplete={handleRunComplete}
            />
          </div>
        )}
      </div>
    </div>
  );
}
