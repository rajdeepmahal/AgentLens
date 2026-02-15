import { useState, useEffect, useCallback } from 'react';
import { 
  ChevronDown, 
  Eye, 
  EyeOff, 
  Server, 
  User, 
  Building2, 
  Brain, 
  Cog,
  Lock,
} from 'lucide-react';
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

interface SectionProps {
  id: string;
  title: string;
  icon: React.ElementType;
  required?: boolean;
  expanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}

function Section({ title, icon: Icon, required, expanded, onToggle, children }: SectionProps) {
  return (
    <div className={`border rounded-xl overflow-hidden transition-all duration-200 ${expanded ? 'border-primary-200 bg-white' : 'border-surface-200 bg-surface-50'}`}>
      <button
        type="button"
        onClick={onToggle}
        className="w-full px-4 py-3.5 flex items-center justify-between hover:bg-surface-100/50 transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 ${expanded ? 'bg-primary-100' : 'bg-surface-200'}`}>
            <Icon className={`w-4 h-4 ${expanded ? 'text-primary-600' : 'text-surface-500'}`} />
          </div>
          <div className="flex items-center gap-2">
            <span className={`text-sm font-semibold ${expanded ? 'text-surface-900' : 'text-surface-700'}`}>
              {title}
            </span>
            {required && (
              <span className="text-xs font-medium text-red-600 bg-red-50 px-1.5 py-0.5 rounded">
                Required
              </span>
            )}
          </div>
        </div>
        <ChevronDown className={`w-5 h-5 text-surface-400 transition-transform duration-200 flex-shrink-0 ${expanded ? 'rotate-180' : ''}`} />
      </button>
      {expanded && (
        <div className="px-4 pb-4 pt-2 space-y-4 border-t border-surface-100">
          {children}
        </div>
      )}
    </div>
  );
}

interface InputFieldProps {
  label: string;
  required?: boolean;
  hint?: string;
  autoSet?: boolean;
  children: React.ReactNode;
}

function InputField({ label, required, hint, autoSet, children }: InputFieldProps) {
  return (
    <div>
      <div className="flex items-center justify-between mb-1.5">
        <label className="text-sm font-medium text-surface-700">
          {label}
          {required && <span className="text-red-500 ml-0.5">*</span>}
        </label>
        {autoSet && (
          <span className="inline-flex items-center gap-1 text-xs text-surface-400">
            <Lock className="w-3 h-3 flex-shrink-0" />
            <span>Auto-set</span>
          </span>
        )}
      </div>
      {children}
      {hint && <p className="mt-1.5 text-xs text-surface-500">{hint}</p>}
    </div>
  );
}

export default function ConfigForm({ onConfigChange, initialConfig }: ConfigFormProps) {
  const [config, setConfig] = useState<ConfigFormData>(() => {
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
  const [rememberSettings, setRememberSettings] = useState(() => {
    return localStorage.getItem('qagent_remember_settings') !== 'false';
  });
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

  const stableOnConfigChange = useCallback(onConfigChange, [onConfigChange]);
  
  useEffect(() => {
    stableOnConfigChange(config);
  }, [config, stableOnConfigChange]);

  const loadOptions = async () => {
    try {
      const opts = await configAPI.getOptions();
      setOptions(opts);
      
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

  // Auto-save config when it changes (if remember settings is enabled)
  useEffect(() => {
    if (rememberSettings) {
      const configToSave = {
        ...config,
        password: '', // Never save sensitive data
        llm_api_key: '',
      };
      localStorage.setItem('qagent_config', JSON.stringify(configToSave));
    }
  }, [config, rememberSettings]);

  const handleRememberSettingsChange = (checked: boolean) => {
    setRememberSettings(checked);
    localStorage.setItem('qagent_remember_settings', String(checked));
    if (!checked) {
      localStorage.removeItem('qagent_config');
    }
  };

  const handleEnvironmentChange = (envId: string) => {
    const envInfo = options?.environments.find(e => e.id === envId);
    if (envInfo) {
      setConfig(prev => ({
        ...prev,
        environment: envId,
        base_url: envInfo.base_url,
        api_url: envInfo.api_url,
      }));
    } else {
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

  const urlsArePreset = !!(options?.environments.find(e => e.id === config.environment)?.base_url);

  return (
    <div className="space-y-4">
      {/* Environment Section */}
      <Section
        id="environment"
        title="Environment"
        icon={Server}
        required
        expanded={expandedSections.environment}
        onToggle={() => toggleSection('environment')}
      >
        <InputField label="Target Environment" required>
          <select
            value={config.environment}
            onChange={(e) => handleEnvironmentChange(e.target.value)}
            className="select"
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
        </InputField>
        
        <div className="grid grid-cols-2 gap-4">
          <InputField label="Base URL" required autoSet={urlsArePreset}>
            <input
              type="text"
              value={config.base_url}
              onChange={(e) => updateConfig('base_url', e.target.value)}
              readOnly={urlsArePreset}
              className="input"
            />
          </InputField>
          <InputField label="API URL" required autoSet={urlsArePreset}>
            <input
              type="text"
              value={config.api_url}
              onChange={(e) => updateConfig('api_url', e.target.value)}
              readOnly={urlsArePreset}
              className="input"
            />
          </InputField>
        </div>
      </Section>

      {/* Credentials Section */}
      <Section
        id="credentials"
        title="Platform Credentials"
        icon={User}
        required
        expanded={expandedSections.credentials}
        onToggle={() => toggleSection('credentials')}
      >
        <InputField label="Email" required>
          <input
            type="email"
            value={config.user_email}
            onChange={(e) => updateConfig('user_email', e.target.value)}
            placeholder="user@company.com"
            className="input"
          />
        </InputField>
        
        <InputField label="Password" required>
          <div className="relative">
            <input
              type={showPassword ? 'text' : 'password'}
              value={config.password}
              onChange={(e) => updateConfig('password', e.target.value)}
              className="input pr-10"
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 p-1 hover:bg-surface-100 rounded-lg transition-colors"
            >
              {showPassword ? (
                <EyeOff className="w-4 h-4 text-surface-400" />
              ) : (
                <Eye className="w-4 h-4 text-surface-400" />
              )}
            </button>
          </div>
        </InputField>

        <div className="grid grid-cols-2 gap-4">
          <InputField label="Organization ID" required>
            <input
              type="text"
              value={config.organization_id}
              onChange={(e) => updateConfig('organization_id', e.target.value)}
              className="input"
            />
          </InputField>
          <InputField label="User ID" required>
            <input
              type="text"
              value={config.user_id_q4}
              onChange={(e) => updateConfig('user_id_q4', e.target.value)}
              className="input"
            />
          </InputField>
        </div>
      </Section>

      {/* Organization Metadata Section */}
      <Section
        id="organization"
        title="Organization Metadata"
        icon={Building2}
        required
        expanded={expandedSections.organization}
        onToggle={() => toggleSection('organization')}
      >
        <div className="grid grid-cols-2 gap-4">
          <InputField label="Organization Name" required>
            <input
              type="text"
              value={config.organization_name}
              onChange={(e) => updateConfig('organization_name', e.target.value)}
              className="input"
            />
          </InputField>
          <InputField label="Symbol" required>
            <input
              type="text"
              value={config.symbol}
              onChange={(e) => updateConfig('symbol', e.target.value)}
              className="input uppercase"
            />
          </InputField>
        </div>
        
        <div className="grid grid-cols-2 gap-4">
          <InputField label="Exchange" required>
            <input
              type="text"
              value={config.exchange}
              onChange={(e) => updateConfig('exchange', e.target.value)}
              className="input uppercase"
            />
          </InputField>
          <InputField label="Q4 Security ID" required>
            <input
              type="text"
              value={config.q4_security_id}
              onChange={(e) => updateConfig('q4_security_id', e.target.value)}
              className="input"
            />
          </InputField>
        </div>
      </Section>

      {/* LLM Judge Section */}
      <Section
        id="llm"
        title="LLM Judge"
        icon={Brain}
        required
        expanded={expandedSections.llm}
        onToggle={() => toggleSection('llm')}
      >
        <InputField label="Judge Model" required>
          <select
            value={config.llm_model}
            onChange={(e) => updateConfig('llm_model', e.target.value)}
            className="select"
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
        </InputField>
        
        <InputField 
          label="API Key" 
          required
          hint={config.llm_model.includes('claude') 
            ? 'Enter your Anthropic API key'
            : 'Enter your OpenAI API key'
          }
        >
          <div className="relative">
            <input
              type={showApiKey ? 'text' : 'password'}
              value={config.llm_api_key}
              onChange={(e) => updateConfig('llm_api_key', e.target.value)}
              placeholder={config.llm_model.includes('claude') ? 'sk-ant-...' : 'sk-...'}
              className="input pr-10"
            />
            <button
              type="button"
              onClick={() => setShowApiKey(!showApiKey)}
              className="absolute right-3 top-1/2 -translate-y-1/2 p-1 hover:bg-surface-100 rounded-lg transition-colors"
            >
              {showApiKey ? (
                <EyeOff className="w-4 h-4 text-surface-400" />
              ) : (
                <Eye className="w-4 h-4 text-surface-400" />
              )}
            </button>
          </div>
        </InputField>
      </Section>

      {/* Execution Settings Section */}
      <Section
        id="execution"
        title="Execution Settings"
        icon={Cog}
        expanded={expandedSections.execution}
        onToggle={() => toggleSection('execution')}
      >
        <InputField label="Q-Agent Version">
          <select
            value={config.q_agent_version}
            onChange={(e) => updateConfig('q_agent_version', e.target.value)}
            className="select"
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
        </InputField>
        
        <div className="grid grid-cols-3 gap-4">
          <InputField label="Parallel Workers" hint="1-10 workers">
            <input
              type="number"
              value={config.parallel_workers}
              onChange={(e) => updateConfig('parallel_workers', parseInt(e.target.value) || 1)}
              min={1}
              max={10}
              className="input"
            />
          </InputField>
          <InputField label="Max Retries" hint="0-5 retries">
            <input
              type="number"
              value={config.max_retries}
              onChange={(e) => updateConfig('max_retries', parseInt(e.target.value) || 0)}
              min={0}
              max={5}
              className="input"
            />
          </InputField>
          <InputField label="Timeout" hint="60-1800 seconds">
            <input
              type="number"
              value={config.timeout_seconds}
              onChange={(e) => updateConfig('timeout_seconds', parseInt(e.target.value) || 300)}
              min={60}
              max={1800}
              className="input"
            />
          </InputField>
        </div>
        
        <div className="flex items-center gap-3 p-3 bg-surface-50 rounded-xl">
          <input
            type="checkbox"
            id="stream_enabled"
            checked={config.stream_enabled}
            onChange={(e) => updateConfig('stream_enabled', e.target.checked)}
            className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
          />
          <label htmlFor="stream_enabled" className="text-sm text-surface-700 cursor-pointer">
            Enable streaming responses
          </label>
        </div>
      </Section>

      {/* Remember Settings Toggle */}
      <div className="flex items-center justify-between pt-2">
        <label htmlFor="remember_settings" className="flex items-center gap-2 text-sm text-surface-600 cursor-pointer">
          <input
            type="checkbox"
            id="remember_settings"
            checked={rememberSettings}
            onChange={(e) => handleRememberSettingsChange(e.target.checked)}
            className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
          />
          <span>Remember my settings for next time</span>
        </label>
        <span className="text-xs text-surface-400">Passwords are never saved</span>
      </div>
    </div>
  );
}
