import { useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { 
  Upload, 
  Settings, 
  PlayCircle, 
  ChevronRight,
  ChevronLeft,
  Check,
  AlertCircle,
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

export default function NewRun() {
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState<Step>('upload');
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [config, setConfig] = useState<ConfigFormData | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const steps = [
    { id: 'upload', label: 'Upload Scenarios', icon: Upload },
    { id: 'config', label: 'Configure', icon: Settings },
    { id: 'run', label: 'Run Tests', icon: PlayCircle },
  ] as const;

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
    // Could show a completion modal or navigate to results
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
    <div className="max-w-4xl mx-auto">
      {/* Steps Header */}
      <div className="mb-8">
        <div className="flex items-center justify-between">
          {steps.map((step, index) => {
            const Icon = step.icon;
            const isActive = currentStep === step.id;
            const isPast = steps.findIndex(s => s.id === currentStep) > index;
            
            return (
              <div key={step.id} className="flex items-center">
                <div className="flex items-center gap-3">
                  <div className={`
                    w-10 h-10 rounded-full flex items-center justify-center transition-colors
                    ${isActive 
                      ? 'bg-primary-600 text-white' 
                      : isPast 
                        ? 'bg-green-500 text-white'
                        : 'bg-slate-200 text-slate-500'
                    }
                  `}>
                    {isPast ? (
                      <Check className="w-5 h-5" />
                    ) : (
                      <Icon className="w-5 h-5" />
                    )}
                  </div>
                  <span className={`font-medium ${isActive ? 'text-slate-900' : 'text-slate-500'}`}>
                    {step.label}
                  </span>
                </div>
                {index < steps.length - 1 && (
                  <div className={`w-24 h-0.5 mx-4 ${isPast ? 'bg-green-500' : 'bg-slate-200'}`} />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Step Content */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        {/* Upload Step */}
        {currentStep === 'upload' && (
          <div>
            <h2 className="text-xl font-semibold text-slate-900 mb-2">
              Upload Scenario File
            </h2>
            <p className="text-slate-500 mb-6">
              Upload your scenarios.yaml file to begin
            </p>
            <FileUpload onUploadSuccess={handleUploadSuccess} />
          </div>
        )}

        {/* Config Step */}
        {currentStep === 'config' && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-semibold text-slate-900 mb-1">
                  Configure Test Run
                </h2>
                <p className="text-slate-500">
                  {uploadedFile?.selectedScenarioIds
                    ? `${uploadedFile.selectedScenarioIds.length} of ${uploadedFile.scenarios.length} scenarios selected from ${uploadedFile.filename}`
                    : `${uploadedFile?.scenarios.length} scenarios from ${uploadedFile?.filename}`
                  }
                </p>
              </div>
            </div>

            <ConfigForm 
              onConfigChange={handleConfigChange}
              initialConfig={config || undefined}
            />

            {error && (
              <div className="mt-4 flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-lg">
                <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
                <p className="text-red-700">{error}</p>
              </div>
            )}

            <div className="flex items-center justify-between mt-6 pt-6 border-t border-slate-200">
              <button
                onClick={() => setCurrentStep('upload')}
                className="flex items-center gap-2 px-4 py-2 text-slate-600 hover:text-slate-900 transition-colors"
              >
                <ChevronLeft className="w-5 h-5" />
                Back
              </button>
              <button
                onClick={handleStartRun}
                disabled={isStarting || !canProceed()}
                className="flex items-center gap-2 px-6 py-2 bg-primary-600 hover:bg-primary-700 disabled:bg-primary-400 text-white font-medium rounded-lg transition-colors"
              >
                {isStarting ? (
                  <>
                    <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    Starting...
                  </>
                ) : (
                  <>
                    <PlayCircle className="w-5 h-5" />
                    Start Test Run
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Run Step */}
        {currentStep === 'run' && runId && uploadedFile && (
          <div>
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-semibold text-slate-900 mb-1">
                  Test Run in Progress
                </h2>
                <p className="text-slate-500">
                  Running {uploadedFile.selectedScenarioIds
                    ? `${uploadedFile.selectedScenarioIds.length} of ${uploadedFile.scenarios.length}`
                    : uploadedFile.scenarios.length
                  } scenarios
                </p>
              </div>
              <button
                onClick={() => navigate(`/runs/${runId}`)}
                className="flex items-center gap-2 px-4 py-2 text-primary-600 hover:text-primary-700 font-medium transition-colors"
              >
                View Details
                <ChevronRight className="w-5 h-5" />
              </button>
            </div>

            <ProgressTracker
              runId={runId}
              totalScenarios={uploadedFile.scenarios.length}
              onComplete={handleRunComplete}
            />
          </div>
        )}
      </div>
    </div>
  );
}
