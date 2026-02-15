import { useState, useEffect, useCallback } from 'react';
import { ChevronDown, Eye, EyeOff } from 'lucide-react';
import { configAPI } from '../api/client';
import type { AvailableOptions } from '../types';

interface ConfigFormProps {
  onConfigChange: (config: ConfigFormData) => void;
  initialConfig?: Partial<ConfigFormData>;
}

export interface ConfigFormData {
  environment: string;
  base_url: string;
  api_url: string;
  user_email: string;
  password: string;
  organization_id: string;
  user_id_q4: string;
  organization_name: string;
  symbol: string;
  exchange: string;
  q4_security_id: string;
  llm_model: string;
  llm_api_key: string;
  q_agent_version: string;
  stream_enabled: boolean;
  parallel_workers: number;
  max_retries: number;
  timeout_seconds: number;
}

const defaultConfig: ConfigFormData = {
  environment: 'feature',
  base_url: '',
  api_url: '',
  user_email: '',
  password: '',
  organization_id: '',
  user_id_q4: '',
  organization_name: '',
  symbol: '',
  exchange: '',
  q4_security_id: '',
  llm_model: 'gpt-4o-mini',
  llm_api_key: '',
  q_agent_version: 'sidecar-v1',
  stream_enabled: false,
  parallel_workers: 3,
  max_retries: 0,
  timeout_seconds: 300,
};

// Input styles
const inputClassName = "w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none transition-shadow disabled:bg-slate-50 disabled:text-slate-500 disabled:cursor-not-allowed";
const selectClassName = "w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500 outline-none transition-shadow bg-white disabled:bg-slate-50 disabled:text-slate-500 disabled:cursor-not-allowed";
const readOnlyInputClassName = "w-full px-3 py-2 border border-slate-200 rounded-lg bg-slate-50 text-slate-500 cursor-not-allowed font-mono text-xs";

export default function ConfigForm({ onConfigChange, initialConfig }: ConfigFormProps) {
  const [config, setConfig] = useState<ConfigFormData>(() => {
    // Try to load from localStorage first
    const saved = localStorage.getItem('qagent_config');
    if (saved) {
      try {
        return { ...defaultConfig, ...JSON.parse(saved), ...initialConfig };
      } catch (e) {
        console.error('Failed to parse saved config:', e);
      }
    }
    return { ...defaultConfig, ...initialConfig };
  });
  
  const [options, setOptions] = useState<AvailableOptions | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);
  const [isLocked, setIsLocked] = useState(false);
  const [expandedSections, setExpandedSections] = useState({
    environment: true,
    credentials: true,
    organization: false,
    llm: true,
    execution: false,
  });

  useEffect(() => {
    loadOptions();
  }, []);

  // Use useCallback to memoize onConfigChange call
  const stableOnConfigChange = useCallback(onConfigChange, [onConfigChange]);
  
  useEffect(() => {
    stableOnConfigChange(config);
  }, [config, stableOnConfigChange]);

  const loadOptions = async () => {
    try {
      const opts = await configAPI.getOptions();
      setOptions(opts);
      
      // Always sync URLs to match the selected environment's preset values
      if (opts.environments.length > 0) {
        const selectedEnv = opts.environments.find((e: { id: string }) => e.id === config.environment);
        if (selectedEnv) {
          setConfig(prev => ({
            ...prev,
            base_url: selectedEnv.base_url,
            api_url: selectedEnv.api_url,
          }));
        }
      }
    } catch (err: unknown) {
      console.error('Failed to load options:', err);
    }
  };

  const handleSave = () => {
    // Save to localStorage (excluding sensitive data)
    const configToSave = {
      ...config,
      password: '', // Don't save password
      llm_api_key: '', // Don't save API key
    };
    localStorage.setItem('qagent_config', JSON.stringify(configToSave));
    setIsLocked(true);
  };

  const handleEdit = () => {
    setIsLocked(false);
  };

  const handleEnvironmentChange = (envId: string) => {
    // Find environment from loaded options
    const envInfo = options?.environments.find(e => e.id === envId);
    if (envInfo) {
      setConfig(prev => ({
        ...prev,
        environment: envId,
        base_url: envInfo.base_url,
        api_url: envInfo.api_url,
      }));
    } else {
      // Fallback if options not loaded yet
      setConfig(prev => ({
        ...prev,
        environment: envId,
      }));
    }
  };

  const updateConfig = (field: keyof ConfigFormData, value: string | number | boolean) => {
    setConfig(prev => ({ ...prev, [field]: value }));
  };

  const toggleSection = (section: keyof typeof expandedSections) => {
    setExpandedSections(prev => ({ ...prev, [section]: !prev[section] }));
  };

  // URLs are auto-set and read-only when a known environment with preset URLs is selected
  const urlsArePreset = !!(options?.environments.find(e => e.id === config.environment)?.base_url);

  return (
    <div className="space-y-4">
      {/* Save/Edit Controls */}
      <div className="flex items-center justify-between p-4 bg-slate-50 rounded-lg border border-slate-200">
        <div className="flex items-center gap-3">
          {isLocked ? (
            <>
              <div className="w-2 h-2 bg-green-500 rounded-full"></div>
              <span className="text-sm font-medium text-slate-700">Configuration Saved</span>
            </>
          ) : (
            <>
              <div className="w-2 h-2 bg-amber-500 rounded-full animate-pulse"></div>
              <span className="text-sm font-medium text-slate-700">Unsaved Changes</span>
            </>
          )}
        </div>
        {isLocked ? (
          <button
            onClick={handleEdit}
            className="flex items-center gap-2 px-4 py-2 text-primary-600 hover:bg-primary-50 rounded-lg transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
            </svg>
            Edit
          </button>
        ) : (
          <button
            onClick={handleSave}
            className="flex items-center gap-2 px-4 py-2 bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
            Save Configuration
          </button>
        )}
      </div>

      {/* Environment Section */}
      <div className="border border-slate-200 rounded-lg overflow-hidden">
        <button
          type="button"
          onClick={() => toggleSection('environment')}
          className="w-full px-4 py-3 bg-slate-50 flex items-center justify-between hover:bg-slate-100 transition-colors"
        >
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-800">Environment</span>
            <span className="text-xs text-red-500">Required</span>
          </div>
          <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${expandedSections.environment ? 'rotate-180' : ''}`} />
        </button>
        {expandedSections.environment && (
          <div className="p-4 space-y-4 bg-white">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Target Environment <span className="text-red-500">*</span>
              </label>
              <select
                value={config.environment}
                onChange={(e) => handleEnvironmentChange(e.target.value)}
                disabled={isLocked}
                className={selectClassName}
              >
                {(options?.environments.map(e => ({
                  value: e.id,
                  label: `${e.name}${e.is_production ? ' (Production)' : ''}`,
                })) || [
                  { value: 'feature', label: 'Feature' },
                  { value: 'dev', label: 'Dev' },
                  { value: 'stage', label: 'Stage' },
                  { value: 'prod', label: 'Prod (Production)' },
                ]).map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-sm font-medium text-slate-700">Base URL</label>
                  {urlsArePreset && (
                    <span className="text-xs text-slate-400 flex items-center gap-1">
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                      </svg>
                      Auto-set
                    </span>
                  )}
                </div>
                <input
                  type="text"
                  value={config.base_url}
                  onChange={(e) => updateConfig('base_url', e.target.value)}
                  placeholder=""
                  readOnly={urlsArePreset || isLocked}
                  disabled={isLocked}
                  className={urlsArePreset ? readOnlyInputClassName : inputClassName}
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-sm font-medium text-slate-700">API URL</label>
                  {urlsArePreset && (
                    <span className="text-xs text-slate-400 flex items-center gap-1">
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                      </svg>
                      Auto-set
                    </span>
                  )}
                </div>
                <input
                  type="text"
                  value={config.api_url}
                  onChange={(e) => updateConfig('api_url', e.target.value)}
                  placeholder=""
                  readOnly={urlsArePreset || isLocked}
                  disabled={isLocked}
                  className={urlsArePreset ? readOnlyInputClassName : inputClassName}
                />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Credentials Section */}
      <div className="border border-slate-200 rounded-lg overflow-hidden">
        <button
          type="button"
          onClick={() => toggleSection('credentials')}
          className="w-full px-4 py-3 bg-slate-50 flex items-center justify-between hover:bg-slate-100 transition-colors"
        >
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-800">Q4 Platform Credentials</span>
            <span className="text-xs text-red-500">Required</span>
          </div>
          <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${expandedSections.credentials ? 'rotate-180' : ''}`} />
        </button>
        {expandedSections.credentials && (
          <div className="p-4 space-y-4 bg-white">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Email <span className="text-red-500">*</span>
              </label>
              <input
                type="email"
                value={config.user_email}
                onChange={(e) => updateConfig('user_email', e.target.value)}
                placeholder="user@company.com"
                disabled={isLocked}
                className={inputClassName}
              />
            </div>
            
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Password <span className="text-red-500">*</span>
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={config.password}
                  onChange={(e) => updateConfig('password', e.target.value)}
                  disabled={isLocked}
                  className={`${inputClassName} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 hover:bg-slate-100 rounded"
                >
                  {showPassword ? (
                    <EyeOff className="w-4 h-4 text-slate-500" />
                  ) : (
                    <Eye className="w-4 h-4 text-slate-500" />
                  )}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Organization ID <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={config.organization_id}
                  onChange={(e) => updateConfig('organization_id', e.target.value)}
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  User ID <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={config.user_id_q4}
                  onChange={(e) => updateConfig('user_id_q4', e.target.value)}
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Organization Metadata Section */}
      <div className="border border-slate-200 rounded-lg overflow-hidden">
        <button
          type="button"
          onClick={() => toggleSection('organization')}
          className="w-full px-4 py-3 bg-slate-50 flex items-center justify-between hover:bg-slate-100 transition-colors"
        >
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-800">Organization Metadata</span>
          </div>
          <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${expandedSections.organization ? 'rotate-180' : ''}`} />
        </button>
        {expandedSections.organization && (
          <div className="p-4 space-y-4 bg-white">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Organization Name</label>
                <input
                  type="text"
                  value={config.organization_name}
                  onChange={(e) => updateConfig('organization_name', e.target.value)}
                  placeholder="Nvidia Corporation"
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Symbol</label>
                <input
                  type="text"
                  value={config.symbol}
                  onChange={(e) => updateConfig('symbol', e.target.value)}
                  placeholder="NVDA"
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
            </div>
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Exchange</label>
                <input
                  type="text"
                  value={config.exchange}
                  onChange={(e) => updateConfig('exchange', e.target.value)}
                  placeholder="NASDAQ"
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Q4 Security ID</label>
                <input
                  type="text"
                  value={config.q4_security_id}
                  onChange={(e) => updateConfig('q4_security_id', e.target.value)}
                  disabled={isLocked}
                  className={inputClassName}
                />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* LLM Judge Section */}
      <div className="border border-slate-200 rounded-lg overflow-hidden">
        <button
          type="button"
          onClick={() => toggleSection('llm')}
          className="w-full px-4 py-3 bg-slate-50 flex items-center justify-between hover:bg-slate-100 transition-colors"
        >
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-800">LLM Judge Configuration</span>
            <span className="text-xs text-red-500">Required</span>
          </div>
          <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${expandedSections.llm ? 'rotate-180' : ''}`} />
        </button>
        {expandedSections.llm && (
          <div className="p-4 space-y-4 bg-white">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Judge Model <span className="text-red-500">*</span>
              </label>
              <select
                value={config.llm_model}
                onChange={(e) => updateConfig('llm_model', e.target.value)}
                disabled={isLocked}
                className={selectClassName}
              >
                {(options?.llm_models.map(m => ({
                  value: m.id,
                  label: `${m.display_name} - ${m.description}`,
                })) || [
                  { value: 'gpt-4o-mini', label: 'GPT-4o Mini - Fast and cost-effective' },
                  { value: 'gpt-4o', label: 'GPT-4o - Highest quality judgments' },
                  { value: 'claude-3-5-haiku-20241022', label: 'Claude 3.5 Haiku - Fast and cost-effective' },
                  { value: 'claude-sonnet-4-20250514', label: 'Claude Sonnet 4 - Balanced quality and speed' },
                ]).map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
            
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                API Key <span className="text-red-500">*</span>
              </label>
              <div className="relative">
                <input
                  type={showApiKey ? 'text' : 'password'}
                  value={config.llm_api_key}
                  onChange={(e) => updateConfig('llm_api_key', e.target.value)}
                  placeholder={config.llm_model.includes('claude') ? 'sk-ant-...' : 'sk-...'}
                  disabled={isLocked}
                  className={`${inputClassName} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowApiKey(!showApiKey)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 hover:bg-slate-100 rounded"
                >
                  {showApiKey ? (
                    <EyeOff className="w-4 h-4 text-slate-500" />
                  ) : (
                    <Eye className="w-4 h-4 text-slate-500" />
                  )}
                </button>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {config.llm_model.includes('claude') 
                  ? 'Enter your Anthropic API key'
                  : 'Enter your OpenAI API key'
                }
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Execution Settings Section */}
      <div className="border border-slate-200 rounded-lg overflow-hidden">
        <button
          type="button"
          onClick={() => toggleSection('execution')}
          className="w-full px-4 py-3 bg-slate-50 flex items-center justify-between hover:bg-slate-100 transition-colors"
        >
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-800">Execution Settings</span>
          </div>
          <ChevronDown className={`w-5 h-5 text-slate-500 transition-transform ${expandedSections.execution ? 'rotate-180' : ''}`} />
        </button>
        {expandedSections.execution && (
          <div className="p-4 space-y-4 bg-white">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">QAgent Version</label>
              <select
                value={config.q_agent_version}
                onChange={(e) => updateConfig('q_agent_version', e.target.value)}
                disabled={isLocked}
                className={selectClassName}
              >
                {(options?.q_agent_versions.map(v => ({
                  value: v,
                  label: v,
                })) || [
                  { value: 'sidecar-v1', label: 'sidecar-v1' },
                  { value: 'sidecar-v1-memory', label: 'sidecar-v1-memory' },
                  { value: 'legacy', label: 'legacy' },
                ]).map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
            
            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Parallel Workers</label>
                <input
                  type="number"
                  value={config.parallel_workers}
                  onChange={(e) => updateConfig('parallel_workers', parseInt(e.target.value) || 1)}
                  disabled={isLocked}
                  className={inputClassName}
                />
                <p className="mt-1 text-xs text-slate-500">1-10 workers</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Max Retries</label>
                <input
                  type="number"
                  value={config.max_retries}
                  onChange={(e) => updateConfig('max_retries', parseInt(e.target.value) || 0)}
                  disabled={isLocked}
                  className={inputClassName}
                />
                <p className="mt-1 text-xs text-slate-500">0-5 retries</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Timeout (sec)</label>
                <input
                  type="number"
                  value={config.timeout_seconds}
                  onChange={(e) => updateConfig('timeout_seconds', parseInt(e.target.value) || 300)}
                  disabled={isLocked}
                  className={inputClassName}
                />
                <p className="mt-1 text-xs text-slate-500">60-1800 seconds</p>
              </div>
            </div>
            
            <div className="flex items-center gap-3">
              <input
                type="checkbox"
                id="stream_enabled"
                checked={config.stream_enabled}
                onChange={(e) => updateConfig('stream_enabled', e.target.checked)}
                disabled={isLocked}
                className="w-4 h-4 text-primary-600 border-slate-300 rounded focus:ring-primary-500"
              />
              <label htmlFor="stream_enabled" className="text-sm text-slate-700">
                Enable streaming responses
              </label>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
