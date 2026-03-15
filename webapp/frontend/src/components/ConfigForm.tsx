import { useState, useEffect, useCallback, useRef } from 'react';
import {
  Eye,
  EyeOff,
  Server,
  User,
  Building2,
  Brain,
  Cog,
  Lock,
  MessageSquare,
} from 'lucide-react';
import { configAPI } from '../api/client';
import type { AvailableOptions } from '../types';

interface ConfigFormProps {
  onConfigChange: (config: ConfigFormData) => void;
  initialConfig?: Partial<ConfigFormData>;
  rememberSettings?: boolean;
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
  conversation_mode: 'isolated' | 'shared';
  stream_enabled: boolean;
  parallel_workers: number;
  run_count: number;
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
  q_agent_version: 'sidecar-v1-memory',
  conversation_mode: 'isolated',
  stream_enabled: false,
  parallel_workers: 2,
  run_count: 1,
};

function SectionHeader({
  icon: Icon,
  title,
  required,
}: {
  icon: React.ElementType;
  title: string;
  required?: boolean;
}) {
  return (
    <div className="flex items-center gap-2 mb-3">
      <div className="w-7 h-7 bg-gradient-to-br from-primary-500 to-indigo-500 dark:from-surface-600 dark:to-surface-500 rounded-lg flex items-center justify-center flex-shrink-0 shadow-sm shadow-primary-200/40 dark:shadow-none">
        <Icon className="w-3.5 h-3.5 text-white dark:text-surface-200" />
      </div>
      <span className="font-f1 text-sm font-semibold text-surface-800 dark:text-surface-200">{title}</span>
      {required && (
        <span className="text-xs font-medium text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950 px-1.5 py-0.5 rounded">
          Required
        </span>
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
        <label className="font-f1 text-sm font-medium text-warning-700 dark:text-warning-500/80">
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
      {hint && <p className="mt-1.5 text-xs text-warning-600 dark:text-warning-400">{hint}</p>}
    </div>
  );
}

export default function ConfigForm({ onConfigChange, initialConfig, rememberSettings = true }: ConfigFormProps) {
  const [config, setConfig] = useState<ConfigFormData>(() => {
    let base = { ...defaultConfig };

    // Migrate old flat key → per-environment profiles
    const oldFlat = localStorage.getItem('qagent_config');
    if (oldFlat) {
      try {
        const parsed = JSON.parse(oldFlat) as Partial<ConfigFormData>;
        const envId = parsed.environment || defaultConfig.environment;
        const existing = localStorage.getItem('qagent_config_profiles');
        const profiles: Record<string, Partial<ConfigFormData>> = existing ? JSON.parse(existing) : {};
        profiles[envId] = { ...parsed };
        localStorage.setItem('qagent_config_profiles', JSON.stringify(profiles));
        localStorage.setItem('qagent_last_environment', envId);
      } catch { /* ignore bad data */ }
      localStorage.removeItem('qagent_config');
    }

    // Restore last active environment so the dropdown picks up where the user left off
    const lastEnv = localStorage.getItem('qagent_last_environment');
    if (lastEnv) {
      base.environment = lastEnv;
    }

    // Load saved profile for the active environment
    const profilesRaw = localStorage.getItem('qagent_config_profiles');
    if (profilesRaw) {
      try {
        const profiles: Record<string, Partial<ConfigFormData>> = JSON.parse(profilesRaw);
        const envProfile = profiles[base.environment];
        if (envProfile) {
          base = { ...base, ...envProfile };
          // Migrate removed q_agent_version values to default
          if (base.q_agent_version === 'legacy') {
            base.q_agent_version = defaultConfig.q_agent_version;
          }
        }
      } catch (e) {
        console.error('Failed to parse saved config profiles:', e);
      }
    }

    // Restore password & API key from sessionStorage (tab-scoped, keyed per environment)
    const secrets = sessionStorage.getItem(`qagent_config_secrets_${base.environment}`);
    if (secrets) {
      try {
        const parsed = JSON.parse(secrets);
        if (parsed.password) base.password = parsed.password;
        if (parsed.llm_api_key) base.llm_api_key = parsed.llm_api_key;
      } catch { /* ignore */ }
    }
    return { ...base, ...initialConfig };
  });

  const [options, setOptions] = useState<AvailableOptions | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);
  // Stash the user's parallel_workers value so we can restore it when switching
  // back from shared → isolated conversation mode.
  const savedWorkersRef = useRef<number>(config.parallel_workers);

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

      setConfig(prev => {
        const updates: Partial<ConfigFormData> = {};

        if (opts.environments.length > 0) {
          const selectedEnv = opts.environments.find((e: { id: string }) => e.id === prev.environment);
          if (selectedEnv) {
            // Only override with backend values if they're preset (non-empty).
            // For feature environments (empty URLs), preserve user-entered values from localStorage.
            if (selectedEnv.base_url) {
              updates.base_url = selectedEnv.base_url;
            }
            if (selectedEnv.api_url) {
              updates.api_url = selectedEnv.api_url;
            }
          }
        }

        if (opts.llm_models && opts.llm_models.length > 0) {
          const validIds = opts.llm_models.map((m: { id: string }) => m.id);
          if (!validIds.includes(prev.llm_model)) {
            updates.llm_model = defaultConfig.llm_model;
          }
        }

        return Object.keys(updates).length > 0 ? { ...prev, ...updates } : prev;
      });
    } catch (err: unknown) {
      console.error('Failed to load options:', err);
    }
  };

  // Auto-save config when it changes (respects rememberSettings from parent)
  useEffect(() => {
    if (rememberSettings) {
      const configToSave = {
        ...config,
        password: '',
        llm_api_key: '',
      };
      const profilesRaw = localStorage.getItem('qagent_config_profiles');
      const profiles: Record<string, Partial<ConfigFormData>> = profilesRaw ? JSON.parse(profilesRaw) : {};
      profiles[config.environment] = configToSave;
      localStorage.setItem('qagent_config_profiles', JSON.stringify(profiles));
      localStorage.setItem('qagent_last_environment', config.environment);
    } else {
      localStorage.removeItem('qagent_config_profiles');
      localStorage.removeItem('qagent_last_environment');
    }
    // Always save secrets to sessionStorage (tab-scoped, keyed per environment)
    sessionStorage.setItem(`qagent_config_secrets_${config.environment}`, JSON.stringify({
      password: config.password,
      llm_api_key: config.llm_api_key,
    }));
  }, [config, rememberSettings]);

  const handleEnvironmentChange = (envId: string) => {
    setConfig(prev => {
      const oldEnvId = prev.environment;

      // 1. Save current config to the OLD environment's profile slot
      if (rememberSettings) {
        const profilesRaw = localStorage.getItem('qagent_config_profiles');
        const profiles: Record<string, Partial<ConfigFormData>> = profilesRaw ? JSON.parse(profilesRaw) : {};
        profiles[oldEnvId] = { ...prev, password: '', llm_api_key: '' };
        localStorage.setItem('qagent_config_profiles', JSON.stringify(profiles));
      }
      // Save secrets keyed by the OLD environment
      sessionStorage.setItem(`qagent_config_secrets_${oldEnvId}`, JSON.stringify({
        password: prev.password,
        llm_api_key: prev.llm_api_key,
      }));

      // 2. Try to load the saved profile for the NEW environment
      const profilesRaw = localStorage.getItem('qagent_config_profiles');
      const profiles: Record<string, Partial<ConfigFormData>> = profilesRaw ? JSON.parse(profilesRaw) : {};
      const savedProfile = profiles[envId];

      let next: ConfigFormData;
      const envInfo = options?.environments.find(e => e.id === envId);
      if (savedProfile) {
        // Restore saved profile
        next = { ...defaultConfig, ...savedProfile, environment: envId };
      } else {
        // No saved profile — reset credential/org fields, keep execution/LLM defaults
        next = {
          ...defaultConfig,
          environment: envId,
          base_url: envInfo?.base_url ?? '',
          api_url: envInfo?.api_url ?? '',
        };
      }

      // Always override URLs with preset values for non-feature environments
      if (envInfo?.base_url) {
        next.base_url = envInfo.base_url;
        next.api_url = envInfo.api_url;
      }

      // 3. Restore secrets for the NEW environment
      const newSecrets = sessionStorage.getItem(`qagent_config_secrets_${envId}`);
      if (newSecrets) {
        try {
          const parsed = JSON.parse(newSecrets);
          if (parsed.password) next.password = parsed.password;
          if (parsed.llm_api_key) next.llm_api_key = parsed.llm_api_key;
        } catch { /* ignore */ }
      }

      return next;
    });
  };

  const updateConfig = (field: keyof ConfigFormData, value: string | number | boolean) => {
    setConfig(prev => {
      const next = { ...prev, [field]: value };
      if (field === 'conversation_mode') {
        if (value === 'shared') {
          // Save current values before overwriting
          savedWorkersRef.current = prev.parallel_workers;
          next.parallel_workers = 1;
          next.run_count = 1;
        } else if (value === 'isolated') {
          // Restore the saved value
          next.parallel_workers = savedWorkersRef.current;
        }
      } else if (next.conversation_mode === 'shared') {
        // Keep workers and run_count at 1 regardless of other field changes
        next.parallel_workers = 1;
        next.run_count = 1;
      }
      return next;
    });
  };

  const urlsArePreset = !!(options?.environments.find(e => e.id === config.environment)?.base_url);

  // Returns 'input' normally, adds red border classes when a required field is empty
  const inputClass = (value: string) =>
    value.trim() ? 'input' : 'input input-error';

  return (
    <div className="space-y-5">
      {/* Environment */}
      <div>
        <SectionHeader icon={Server} title="Environment" required />
        <div className="space-y-3">
          <InputField label="Target Environment" required>
            <select
              value={config.environment}
              onChange={(e) => handleEnvironmentChange(e.target.value)}
              className="select"
            >
              {(options?.environments.map(e => ({
                value: e.id,
                label: e.name,
              })) || [
                { value: 'feature', label: 'Feature' },
                { value: 'dev', label: 'Development' },
                { value: 'stage', label: 'Staging' },
                { value: 'prod', label: 'Production' },
              ]).map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </InputField>

          {!urlsArePreset && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <InputField label="Base URL" required>
                <input
                  type="text"
                  value={config.base_url}
                  onChange={(e) => updateConfig('base_url', e.target.value)}
                  className="input"
                />
              </InputField>
              <InputField label="API URL" required>
                <input
                  type="text"
                  value={config.api_url}
                  onChange={(e) => updateConfig('api_url', e.target.value)}
                  className="input"
                />
              </InputField>
            </div>
          )}
        </div>
      </div>

      <div className="h-px bg-gradient-to-r from-transparent via-primary-200/40 to-transparent dark:bg-surface-700 dark:bg-none" />

      {/* Platform Credentials */}
      <div>
        <SectionHeader icon={User} title="Platform Credentials" required />
        <div className="space-y-3">
          <InputField label="Email" required>
            <input
              id="config-user_email"
              type="email"
              value={config.user_email}
              onChange={(e) => updateConfig('user_email', e.target.value)}
              placeholder="user@company.com"
              className={inputClass(config.user_email)}
            />
          </InputField>

          <InputField label="Password" required>
            <div className="relative">
              <input
                id="config-password"
                type={showPassword ? 'text' : 'password'}
                value={config.password}
                onChange={(e) => updateConfig('password', e.target.value)}
                className={`${inputClass(config.password)} pr-10`}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-1 hover:bg-surface-100 dark:hover:bg-surface-700 rounded-lg transition-colors"
              >
                {showPassword ? (
                  <EyeOff className="w-4 h-4 text-surface-400" />
                ) : (
                  <Eye className="w-4 h-4 text-surface-400" />
                )}
              </button>
            </div>
          </InputField>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <InputField label="Organization ID" required>
              <input
                id="config-organization_id"
                type="text"
                value={config.organization_id}
                onChange={(e) => updateConfig('organization_id', e.target.value)}
                className={inputClass(config.organization_id)}
              />
            </InputField>
            <InputField label="User ID" required>
              <input
                id="config-user_id_q4"
                type="text"
                value={config.user_id_q4}
                onChange={(e) => updateConfig('user_id_q4', e.target.value)}
                className={inputClass(config.user_id_q4)}
              />
            </InputField>
          </div>
        </div>
      </div>

      <div className="h-px bg-gradient-to-r from-transparent via-primary-200/40 to-transparent dark:bg-surface-700 dark:bg-none" />

      {/* Organization Metadata */}
      <div>
        <SectionHeader icon={Building2} title="Organization Metadata" required />
        <div className="space-y-3">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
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

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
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
        </div>
      </div>

      <div className="h-px bg-gradient-to-r from-transparent via-primary-200/40 to-transparent dark:bg-surface-700 dark:bg-none" />

      {/* LLM Judge */}
      <div>
        <SectionHeader icon={Brain} title="LLM Judge" required />
        <div className="space-y-3">
          <InputField label="Judge Model" required>
            <select
              value={config.llm_model}
              onChange={(e) => updateConfig('llm_model', e.target.value)}
              className="select"
            >
              {(options?.llm_models.map(m => ({
                value: m.id,
                label: m.display_name,
              })) || [
                { value: 'claude-haiku-4-5-20251001', label: 'Claude 4.5 Haiku' },
                { value: 'claude-sonnet-4-6', label: 'Claude Sonnet 4.6' },
                { value: 'claude-opus-4-6', label: 'Claude Opus 4.6' },
                { value: 'gpt-4o-mini', label: 'GPT-4o Mini' },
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
                id="config-llm_api_key"
                type={showApiKey ? 'text' : 'password'}
                value={config.llm_api_key}
                onChange={(e) => updateConfig('llm_api_key', e.target.value)}
                placeholder={config.llm_model.includes('claude') ? 'sk-ant-...' : 'sk-...'}
                className={`${inputClass(config.llm_api_key)} pr-10`}
              />
              <button
                type="button"
                onClick={() => setShowApiKey(!showApiKey)}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-1 hover:bg-surface-100 dark:hover:bg-surface-700 rounded-lg transition-colors"
              >
                {showApiKey ? (
                  <EyeOff className="w-4 h-4 text-surface-400" />
                ) : (
                  <Eye className="w-4 h-4 text-surface-400" />
                )}
              </button>
            </div>
          </InputField>
        </div>
      </div>

      <div className="h-px bg-gradient-to-r from-transparent via-primary-200/40 to-transparent dark:bg-surface-700 dark:bg-none" />

      {/* Execution Settings */}
      <div>
        <SectionHeader icon={Cog} title="Execution Settings" />
        <div className="space-y-3">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <InputField
              label="Parallel Runs"
              hint={config.conversation_mode === 'shared' ? 'Only 1 run allowed in single chat mode' : 'Number of concurrent scenario runs'}
            >
              <input
                type="number"
                value={config.conversation_mode === 'shared' ? 1 : config.parallel_workers}
                onChange={(e) => updateConfig('parallel_workers', parseInt(e.target.value) || 1)}
                min={1}
                max={10}
                className="input"
                disabled={config.conversation_mode === 'shared'}
              />
            </InputField>
            <InputField
              label="Run Count"
              hint={config.conversation_mode === 'shared' ? 'Only 1 run in single chat mode' : 'Repeat each scenario 1–10 times'}
            >
              <input
                type="number"
                value={config.conversation_mode === 'shared' ? 1 : config.run_count}
                onChange={(e) => updateConfig('run_count', parseInt(e.target.value) || 1)}
                min={1}
                max={10}
                className="input"
                disabled={config.conversation_mode === 'shared'}
              />
            </InputField>
          </div>

          <div className="flex items-center gap-4">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="radio"
                name="q_agent_version"
                checked={config.q_agent_version === 'sidecar-v1-memory'}
                onChange={() => updateConfig('q_agent_version', 'sidecar-v1-memory')}
                className="w-4 h-4 text-primary-600 border-surface-300 focus:ring-primary-500 transition-colors"
              />
              <span className="font-f1 text-sm text-warning-700 dark:text-warning-500/80">Sidecar V1 Memory</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="radio"
                name="q_agent_version"
                checked={config.q_agent_version === 'sidecar-v1'}
                onChange={() => updateConfig('q_agent_version', 'sidecar-v1')}
                className="w-4 h-4 text-primary-600 border-surface-300 focus:ring-primary-500 transition-colors"
              />
              <span className="font-f1 text-sm text-warning-700 dark:text-warning-500/80">Sidecar V1</span>
            </label>
          </div>

          <div className="flex items-center gap-2.5">
            <input
              type="checkbox"
              id="stream_enabled"
              checked={config.stream_enabled}
              onChange={(e) => updateConfig('stream_enabled', e.target.checked)}
              className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
            />
            <label htmlFor="stream_enabled" className="font-f1 text-sm text-warning-700 dark:text-warning-500/80 cursor-pointer">
              Enable streaming responses
            </label>
          </div>
        </div>
      </div>

      <div className="h-px bg-gradient-to-r from-transparent via-primary-200/40 to-transparent dark:bg-surface-700 dark:bg-none" />

      {/* Conversation Mode */}
      <div>
        <SectionHeader icon={MessageSquare} title="Conversation Mode" />
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => updateConfig('conversation_mode', 'isolated')}
              className={`p-3 rounded-xl border-2 text-left transition-all ${
                config.conversation_mode === 'isolated'
                  ? 'border-primary-500 bg-primary-50/50 dark:bg-primary-950/30'
                  : 'border-surface-200 dark:border-surface-700 bg-surface-50/50 dark:bg-surface-800/40 hover:border-surface-300 dark:hover:border-surface-600'
              }`}
            >
              <div className={`font-f1 text-sm font-semibold mb-0.5 ${
                config.conversation_mode === 'isolated'
                  ? 'text-warning-700 dark:text-warning-400'
                  : 'text-warning-700/60 dark:text-warning-500/60'
              }`}>
                Separate chats
              </div>
              <div className="text-xs text-surface-500 dark:text-surface-400">
                Each prompt starts a fresh conversation
              </div>
            </button>
            <button
              type="button"
              onClick={() => updateConfig('conversation_mode', 'shared')}
              className={`p-3 rounded-xl border-2 text-left transition-all ${
                config.conversation_mode === 'shared'
                  ? 'border-primary-500 bg-primary-50/50 dark:bg-primary-950/30'
                  : 'border-surface-200 dark:border-surface-700 bg-surface-50/50 dark:bg-surface-800/40 hover:border-surface-300 dark:hover:border-surface-600'
              }`}
            >
              <div className={`font-f1 text-sm font-semibold mb-0.5 ${
                config.conversation_mode === 'shared'
                  ? 'text-warning-700 dark:text-warning-400'
                  : 'text-warning-700/60 dark:text-warning-500/60'
              }`}>
                Single chat session
              </div>
              <div className="text-xs text-surface-500 dark:text-surface-400">
                All prompts sent back-to-back in one conversation
              </div>
            </button>
          </div>
          {config.conversation_mode === 'isolated' ? (
            <div className="flex items-start gap-2 p-2.5 bg-warning-50 dark:bg-warning-950/40 border border-warning-200 dark:border-warning-800 rounded-lg">
              <span className="text-xs text-warning-700 dark:text-warning-400">
                Each prompt runs in its own chat session. Faster with parallel execution but no shared context between prompts.
              </span>
            </div>
          ) : (
            <div className="flex items-start gap-2 p-2.5 bg-warning-50 dark:bg-warning-950/40 border border-warning-200 dark:border-warning-800 rounded-lg">
              <span className="text-xs text-warning-700 dark:text-warning-400">
                Prompts will run sequentially in a single chat thread. This is slower but preserves conversation context between prompts.
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
