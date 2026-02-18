import { createContext, useContext, useState, useCallback, useRef, useEffect, type ReactNode } from 'react';
import { useConfigPanel } from './ConfigPanelContext';
import { scenariosAPI, runsAPI, APIError } from '../api/client';
import type {
  ChatMessage,
  SystemScenariosMessage,
  RunCompletedEvent,
} from '../types';
import type { ConfigFormData } from '../components/ConfigForm';

let nextId = 1;
function msgId() {
  return `msg-${nextId++}-${Date.now()}`;
}

interface ChatState {
  messages: ChatMessage[];
  isRunActive: boolean;
  config: ConfigFormData | null;
  handleSendFile: (file: File) => void;
  handleToggleScenario: (messageId: string, scenarioId: number) => void;
  handleToggleAll: (messageId: string) => void;
  handleRun: (messageId: string) => void;
  handleRunComplete: (results: RunCompletedEvent) => void;
  handleConfigChange: (config: ConfigFormData) => void;
  clearMessages: () => void;
}

const ChatContext = createContext<ChatState | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isRunActive, setIsRunActive] = useState(false);
  const [config, setConfig] = useState<ConfigFormData | null>(null);
  const configRef = useRef<ConfigFormData | null>(null);
  const { open: openConfig } = useConfigPanel();

  // Keep configRef in sync
  useEffect(() => {
    configRef.current = config;
  }, [config]);

  // On mount, check for restored active run
  useEffect(() => {
    const storedRunId = sessionStorage.getItem('qagent_active_run');
    const storedTotal = sessionStorage.getItem('qagent_active_run_total');
    if (storedRunId) {
      runsAPI.getStatus(storedRunId)
        .then((status) => {
          if (['completed', 'failed', 'cancelled'].includes(status.status)) {
            sessionStorage.removeItem('qagent_active_run');
            sessionStorage.removeItem('qagent_active_run_total');
            return;
          }
          const total = storedTotal ? parseInt(storedTotal, 10) : 0;
          setMessages([{
            id: msgId(),
            timestamp: Date.now(),
            type: 'system_running',
            runId: storedRunId,
            totalScenarios: total,
          }]);
          setIsRunActive(true);
        })
        .catch(() => {
          sessionStorage.removeItem('qagent_active_run');
          sessionStorage.removeItem('qagent_active_run_total');
        });
    }
  }, []);

  const handleConfigChange = useCallback((newConfig: ConfigFormData) => {
    setConfig(newConfig);
  }, []);

  const clearMessages = useCallback(() => {
    if (isRunActive) return;
    setMessages([]);
  }, [isRunActive]);

  const validateConfig = (): string | null => {
    const c = configRef.current;
    if (!c) return 'Configuration is required — open Settings first';
    if (!c.user_email) return 'Email is required';
    if (!c.password) return 'Password is required';
    if (!c.organization_id) return 'Organization ID is required';
    if (!c.user_id_q4) return 'User ID is required';
    if (!c.llm_api_key) return 'LLM API key is required';
    return null;
  };

  const addMessage = useCallback((msg: ChatMessage) => {
    setMessages(prev => [...prev, msg]);
  }, []);

  const replaceMessage = useCallback((id: string, msg: ChatMessage) => {
    setMessages(prev => prev.map(m => m.id === id ? msg : m));
  }, []);

  const updateScenariosMessage = useCallback((id: string, updater: (msg: SystemScenariosMessage) => SystemScenariosMessage) => {
    setMessages(prev => prev.map(m => {
      if (m.id === id && m.type === 'system_scenarios') return updater(m);
      return m;
    }));
  }, []);

  const handleSendFile = useCallback(async (file: File) => {
    if (isRunActive) return;

    const userMsgId = msgId();
    addMessage({
      id: userMsgId,
      timestamp: Date.now(),
      type: 'user_file',
      filename: file.name,
      fileSize: file.size,
      file,
    });

    const validatingId = msgId();
    addMessage({
      id: validatingId,
      timestamp: Date.now(),
      type: 'system_validating',
      filename: file.name,
    });

    try {
      const result = await scenariosAPI.validate(file);

      if (!result.valid || result.scenarios.length === 0) {
        replaceMessage(validatingId, {
          id: validatingId,
          timestamp: Date.now(),
          type: 'system_validation_error',
          filename: file.name,
          errorText: `${result.errors?.length || 0} error(s) found`,
          errors: result.errors || [],
          warnings: result.warnings || [],
        });
        return;
      }

      const uploaded = await scenariosAPI.upload(file);
      const allIds = new Set<number>(uploaded.scenarios.map((s: { testrail_id: number }) => s.testrail_id));

      replaceMessage(validatingId, {
        id: validatingId,
        timestamp: Date.now(),
        type: 'system_scenarios',
        fileId: uploaded.id,
        filename: file.name,
        scenarios: uploaded.scenarios,
        selectedIds: allIds,
        frozen: false,
      });
    } catch (err) {
      const errorText = err instanceof APIError ? err.message : 'Failed to validate file';
      const errors = err instanceof APIError && err.data?.errors ? err.data.errors : [];
      const warnings = err instanceof APIError && err.data?.warnings ? err.data.warnings : [];

      replaceMessage(validatingId, {
        id: validatingId,
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: file.name,
        errorText,
        errors,
        warnings,
      });
    }
  }, [isRunActive, addMessage, replaceMessage]);

  const handleToggleScenario = useCallback((messageId: string, scenarioId: number) => {
    updateScenariosMessage(messageId, (msg) => {
      const next = new Set(msg.selectedIds);
      if (next.has(scenarioId)) next.delete(scenarioId);
      else next.add(scenarioId);
      return { ...msg, selectedIds: next };
    });
  }, [updateScenariosMessage]);

  const handleToggleAll = useCallback((messageId: string) => {
    updateScenariosMessage(messageId, (msg) => {
      const allSelected = msg.selectedIds.size === msg.scenarios.length;
      const next = allSelected
        ? new Set<number>()
        : new Set(msg.scenarios.map(s => s.testrail_id));
      return { ...msg, selectedIds: next };
    });
  }, [updateScenariosMessage]);

  // Use a ref for messages so handleRun always reads current messages
  const messagesRef = useRef(messages);
  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  const handleRun = useCallback(async (messageId: string) => {
    const scenariosMsg = messagesRef.current.find(
      (m): m is SystemScenariosMessage => m.id === messageId && m.type === 'system_scenarios'
    );
    if (!scenariosMsg) return;

    const err = validateConfig();
    if (err) {
      openConfig();
      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: '',
        errorText: err,
        errors: [],
        warnings: [],
      });
      return;
    }

    const c = configRef.current!;
    const selectedIds = Array.from(scenariosMsg.selectedIds);
    const allIds = scenariosMsg.scenarios.map(s => s.testrail_id);
    const scenarioIds = selectedIds.length === allIds.length ? null : selectedIds;

    updateScenariosMessage(messageId, (msg) => ({ ...msg, frozen: true }));
    setIsRunActive(true);

    try {
      const result = await runsAPI.start({
        scenario_file_id: scenariosMsg.fileId,
        password: c.password,
        llm_api_key: c.llm_api_key,
        environment: c.environment,
        base_url: c.base_url,
        api_url: c.api_url,
        user_email: c.user_email,
        organization_id: c.organization_id,
        user_id_q4: c.user_id_q4,
        organization_name: c.organization_name,
        symbol: c.symbol,
        exchange: c.exchange,
        q4_security_id: c.q4_security_id,
        llm_model: c.llm_model,
        q_agent_version: c.q_agent_version,
        stream_enabled: c.stream_enabled,
        parallel_workers: c.parallel_workers,
        max_retries: c.max_retries,
        timeout_seconds: c.timeout_seconds,
        scenario_ids: scenarioIds,
      });

      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(selectedIds.length));

      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_running',
        runId: result.id,
        totalScenarios: selectedIds.length,
      });
    } catch (err) {
      const errorText = err instanceof APIError ? err.message : 'Failed to start run';
      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: '',
        errorText,
        errors: [],
        warnings: [],
      });
      updateScenariosMessage(messageId, (msg) => ({ ...msg, frozen: false }));
      setIsRunActive(false);
    }
  }, [openConfig, addMessage, updateScenariosMessage]);

  const handleRunComplete = useCallback((results: RunCompletedEvent) => {
    sessionStorage.removeItem('qagent_active_run');
    sessionStorage.removeItem('qagent_active_run_total');
    setIsRunActive(false);

    addMessage({
      id: msgId(),
      timestamp: Date.now(),
      type: 'system_completed',
      runId: results.run_id,
      passed: results.passed,
      failed: results.failed,
      needsReview: results.needs_review,
      skipped: results.skipped,
      durationSeconds: results.duration_seconds,
    });
  }, [addMessage]);

  return (
    <ChatContext.Provider value={{
      messages,
      isRunActive,
      config,
      handleSendFile,
      handleToggleScenario,
      handleToggleAll,
      handleRun,
      handleRunComplete,
      handleConfigChange,
      clearMessages,
    }}>
      {children}
    </ChatContext.Provider>
  );
}

export function useChat() {
  const ctx = useContext(ChatContext);
  if (!ctx) throw new Error('useChat must be used within ChatProvider');
  return ctx;
}
