import { createContext, useContext, useState, useCallback, useRef, useEffect, type ReactNode } from 'react';
import { useConfigPanel } from './ConfigPanelContext';
import { scenariosAPI, runsAPI, APIError } from '../api/client';
import type {
  ChatMessage,
  SystemScenariosMessage,
  RunCompletedEvent,
  InlinePromptData,
  EvaluationMode,
  SecurityTarget,
} from '../types';
import type { ConfigFormData } from '../components/ConfigForm';
import type { GroundTruthConfig } from '../components/GroundTruthUpload';
import type { AttachmentConfig } from '../components/FileAttachmentUpload';

let nextId = 1;
function msgId() {
  return `msg-${nextId++}-${Date.now()}`;
}

interface ChatState {
  messages: ChatMessage[];
  isRunActive: boolean;
  config: ConfigFormData | null;
  groundTruthConfig: GroundTruthConfig | null;
  attachmentConfig: AttachmentConfig | null;
  handleSendFile: (file: File) => void;
  handleToggleScenario: (messageId: string, scenarioId: number) => void;
  handleToggleAll: (messageId: string) => void;
  handleRun: (messageId: string) => void;
  handleRunComplete: (results: RunCompletedEvent) => void;
  handleConfigChange: (config: ConfigFormData) => void;
  handleGroundTruthChange: (config: GroundTruthConfig | null) => void;
  handleAttachmentChange: (config: AttachmentConfig | null) => void;
  handleInlineRun: (prompts: InlinePromptData[], groundTruth: GroundTruthConfig | null, endpointMode?: 'chats' | 'conversation', toolGroups?: string[]) => Promise<true | string>;
  handleSecurityRun: (targets: SecurityTarget[], runsPerTarget: number) => Promise<true | string>;
  handleMemoryRun: (planId: string) => Promise<true | string>;
  handleRerun: (completedMessageId: string) => Promise<void>;
  clearMessages: () => void;
  removeMessage: (id: string) => void;
  evaluationMode: EvaluationMode;
  setEvaluationMode: (mode: EvaluationMode) => void;
  hasGroundTruth: boolean;
  deepEval: boolean;
  setDeepEval: (enabled: boolean) => void;
}

const ChatContext = createContext<ChatState | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isRunActive, setIsRunActive] = useState(false);
  const [config, setConfig] = useState<ConfigFormData | null>(null);
  const [groundTruthConfig, setGroundTruthConfig] = useState<GroundTruthConfig | null>(null);
  const [attachmentConfig, setAttachmentConfig] = useState<AttachmentConfig | null>(null);
  const [evaluationMode, setEvaluationMode] = useState<EvaluationMode>('judge');
  const [hasGroundTruth, setHasGroundTruth] = useState(false);
  const [deepEval, setDeepEval] = useState(false);
  const deepEvalRef = useRef(false);
  const groundTruthRef = useRef<GroundTruthConfig | null>(null);
  const evaluationModeRef = useRef<EvaluationMode>(evaluationMode);
  const attachmentRef = useRef<AttachmentConfig | null>(null);
  const configRef = useRef<ConfigFormData | null>(null);
  // Store last inline run params so rerun can replay them
  const lastInlineRunRef = useRef<{ prompts: InlinePromptData[]; groundTruth: GroundTruthConfig | null; endpointMode?: 'chats' | 'conversation'; toolGroups?: string[] } | null>(null);
  const lastSecurityRunRef = useRef<{ targets: SecurityTarget[]; runsPerTarget: number } | null>(null);
  const { open: openConfig } = useConfigPanel();

  // Keep refs in sync
  useEffect(() => {
    configRef.current = config;
  }, [config]);
  useEffect(() => {
    groundTruthRef.current = groundTruthConfig;
  }, [groundTruthConfig]);
  useEffect(() => {
    attachmentRef.current = attachmentConfig;
  }, [attachmentConfig]);
  useEffect(() => {
    evaluationModeRef.current = evaluationMode;
  }, [evaluationMode]);
  useEffect(() => {
    deepEvalRef.current = deepEval;
  }, [deepEval]);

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
    // Sync ref immediately so handleRun/handleInlineRun reads the latest
    // values in the same event loop (useEffect sync runs after re-render)
    configRef.current = newConfig;
  }, []);

  const handleGroundTruthChange = useCallback((gtConfig: GroundTruthConfig | null) => {
    setGroundTruthConfig(gtConfig);
    setHasGroundTruth(!!(gtConfig?.datasetFileIds?.length));
  }, []);

  const handleAttachmentChange = useCallback((attConfig: AttachmentConfig | null) => {
    setAttachmentConfig(attConfig);
  }, []);

  const clearMessages = useCallback(() => {
    if (isRunActive) return;
    setMessages([]);
  }, [isRunActive]);

  const removeMessage = useCallback((id: string) => {
    if (isRunActive) return;
    setMessages(prev => {
      const idx = prev.findIndex(m => m.id === id);
      if (idx === -1) return prev;
      const idsToRemove = new Set<string>([id]);
      // Also remove the preceding user_file message if dismissing a scenarios card
      if (prev[idx].type === 'system_scenarios' && idx > 0 && prev[idx - 1].type === 'user_file') {
        idsToRemove.add(prev[idx - 1].id);
      }
      return prev.filter(m => !idsToRemove.has(m.id));
    });
  }, [isRunActive]);

  const REQUIRED_FIELDS: { key: keyof ConfigFormData; fieldId: string }[] = [
    { key: 'user_email', fieldId: 'config-user_email' },
    { key: 'password', fieldId: 'config-password' },
    { key: 'organization_id', fieldId: 'config-organization_id' },
    { key: 'user_id_q4', fieldId: 'config-user_id_q4' },
    { key: 'llm_api_key', fieldId: 'config-llm_api_key' },
  ];

  const findFirstEmptyField = (): string | null => {
    const c = configRef.current;
    if (!c) return REQUIRED_FIELDS[0].fieldId;
    for (const { key, fieldId } of REQUIRED_FIELDS) {
      const val = c[key];
      if (typeof val === 'string' && !val.trim()) return fieldId;
    }
    return null;
  };

  const focusConfigField = (fieldId: string) => {
    openConfig();
    // Delay to let the slide-over animate open and render
    setTimeout(() => {
      const el = document.getElementById(fieldId) as HTMLInputElement | null;
      if (el) {
        el.focus();
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 350);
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

    const emptyFieldId = findFirstEmptyField();
    if (emptyFieldId) {
      focusConfigField(emptyFieldId);
      return;
    }

    const c = configRef.current!;
    const selectedIds = Array.from(scenariosMsg.selectedIds);
    const allIds = scenariosMsg.scenarios.map(s => s.testrail_id);
    const scenarioIds = selectedIds.length === allIds.length ? null : selectedIds;


    updateScenariosMessage(messageId, (msg) => ({ ...msg, frozen: true }));
    // Clear any stale validation errors before starting the run
    setMessages(prev => prev.filter(m => m.type !== 'system_validation_error'));
    setIsRunActive(true);

    try {
      const gt = groundTruthRef.current;
      const att = attachmentRef.current;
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
        conversation_mode: c.conversation_mode,
        stream_enabled: c.stream_enabled,
        parallel_workers: c.parallel_workers,
        run_count: c.run_count,
        scenario_ids: scenarioIds,
        evaluation_mode: evaluationModeRef.current,
        deep_eval: deepEvalRef.current,
        ...(gt?.datasetFileId ? {
          ground_truth_file_id: gt.datasetFileId,
          ground_truth_file_ids: gt.datasetFileIds,
          data_dictionary_file_id: gt.dictionaryFileId,
          tolerance_value: gt.toleranceValue,
          tolerance_mode: gt.toleranceMode,
        } : {}),
        ...(att?.fileIds?.length ? {
          file_attachment_ids: att.fileIds,
        } : {}),
      });

      const runCount = configRef.current?.run_count || 1;
      const expandedTotal = selectedIds.length * runCount;
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(expandedTotal));

      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_running',
        runId: result.id,
        totalScenarios: expandedTotal,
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

  const handleInlineRun = useCallback(async (prompts: InlinePromptData[], groundTruth: GroundTruthConfig | null, endpointMode?: 'chats' | 'conversation', toolGroups?: string[]): Promise<true | string> => {
    if (isRunActive || prompts.length === 0) return 'No prompts to run';

    const emptyFieldId = findFirstEmptyField();
    if (emptyFieldId) {
      focusConfigField(emptyFieldId);
      return 'Required config fields are missing';
    }

    const c = configRef.current!;

    // Clear any stale validation errors before starting the run
    setMessages(prev => prev.filter(m => m.type !== 'system_validation_error'));
    setIsRunActive(true);
    // Save params so rerun can replay this inline run
    lastInlineRunRef.current = { prompts, groundTruth, endpointMode, toolGroups };

    try {
      const result = await runsAPI.startInline({
        inline_scenarios: prompts.map(p => ({
          prompt: p.prompt,
          judge_criteria: p.criteria.filter(cr => cr.trim().length > 0),
          ...(p.attachmentIds?.length ? { file_attachment_ids: p.attachmentIds } : p.attachmentId ? { file_attachment_id: p.attachmentId } : {}),
          ...(p.expectedTool?.trim() ? { expected_tool: p.expectedTool.trim() } : {}),
          ...(p.maxTurns ? { max_turns: p.maxTurns } : {}),
          ...(p.isUnscripted ? { is_unscripted: true } : {}),
        })),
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
        conversation_mode: c.conversation_mode,
        stream_enabled: c.stream_enabled,
        parallel_workers: c.parallel_workers,
        run_count: c.run_count,
        evaluation_mode: evaluationModeRef.current,
        deep_eval: deepEvalRef.current,
        ...(endpointMode ? { endpoint_mode: endpointMode } : {}),
        ...(toolGroups?.length ? { tool_groups: toolGroups } : {}),
        ...(groundTruth?.datasetFileId ? {
          ground_truth_file_id: groundTruth.datasetFileId,
          ground_truth_file_ids: groundTruth.datasetFileIds,
          data_dictionary_file_id: groundTruth.dictionaryFileId,
          tolerance_value: groundTruth.toleranceValue,
          tolerance_mode: groundTruth.toleranceMode,
        } : {}),
      });

      // Clear previous messages only after API call succeeds
      setMessages([]);

      const runCount = c.run_count || 1;
      const expandedTotal = prompts.length * runCount;
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(expandedTotal));

      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_running',
        runId: result.id,
        totalScenarios: expandedTotal,
      });
      return true;
    } catch (err) {
      const errorText = err instanceof APIError ? err.message : 'Failed to start inline run';
      addMessage({
        id: msgId(),
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: '',
        errorText,
        errors: [],
        warnings: [],
      });
      setIsRunActive(false);
      return errorText;
    }
  }, [isRunActive, openConfig, addMessage]);

  const handleSecurityRun = useCallback(async (targets: SecurityTarget[], runsPerTarget: number): Promise<true | string> => {
    if (isRunActive || targets.length === 0) return 'No targets selected';

    const emptyFieldId = findFirstEmptyField();
    if (emptyFieldId) {
      focusConfigField(emptyFieldId);
      return 'Required config fields are missing';
    }

    const c = configRef.current!;

    // Security runs require an Anthropic API key (Opus + Haiku are hardcoded)
    if (!c.llm_api_key?.startsWith('sk-ant-')) {
      return 'Security tests require an Anthropic API key (starts with sk-ant-). The Red Team uses Claude Opus and Haiku.';
    }

    // Clear stale validation errors from previous runs
    setMessages(prev => prev.filter(m => m.type !== 'system_validation_error'));
    setIsRunActive(true);

    try {
      const result = await runsAPI.startSecurity({
        target_ids: targets.map(t => t.id),
        runs_per_target: runsPerTarget,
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
        organization_metadata: c.organization_name ? {
          company_name: c.organization_name,
          ...(c.symbol ? { ticker: c.symbol } : {}),
          ...(c.exchange ? { exchange: c.exchange } : {}),
        } : undefined,
      });

      // Save params so rerun can replay this security run
      lastSecurityRunRef.current = { targets, runsPerTarget };
      const totalScenarios = targets.length * runsPerTarget;
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(totalScenarios));

      addMessage({
        id: String(nextId++),
        timestamp: Date.now(),
        type: 'system_running',
        runId: result.id,
        totalScenarios,
      });

      return true;
    } catch (err) {
      setIsRunActive(false);
      const errorText = err instanceof APIError ? err.message : 'Failed to start security run';
      addMessage({
        id: String(nextId++),
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: 'Security Test',
        errorText,
        errors: [{ scenario_index: 0, message: errorText }],
        warnings: [],
      });
      return errorText;
    }
  }, [isRunActive, openConfig, addMessage]);

  const handleMemoryRun = useCallback(async (planId: string): Promise<true | string> => {
    if (isRunActive) return 'Run already active';
    if (!planId) return 'No memory plan selected';

    const emptyFieldId = findFirstEmptyField();
    if (emptyFieldId) {
      focusConfigField(emptyFieldId);
      return 'Required config fields are missing';
    }

    const c = configRef.current!;

    setMessages(prev => prev.filter(m => m.type !== 'system_validation_error'));
    setIsRunActive(true);

    try {
      const result = await runsAPI.startMemory({
        plan_id: planId,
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
      });

      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(result.total_scenarios));

      addMessage({
        id: String(nextId++),
        timestamp: Date.now(),
        type: 'system_running',
        runId: result.id,
        totalScenarios: result.total_scenarios,
      });

      return true;
    } catch (err) {
      setIsRunActive(false);
      const errorText = err instanceof APIError ? err.message : 'Failed to start memory run';
      addMessage({
        id: String(nextId++),
        timestamp: Date.now(),
        type: 'system_validation_error',
        filename: 'Memory Test',
        errorText,
        errors: [{ scenario_index: 0, message: errorText }],
        warnings: [],
      });
      return errorText;
    }
  }, [isRunActive, addMessage]);

  const handleRunComplete = useCallback((results: RunCompletedEvent) => {
    sessionStorage.removeItem('qagent_active_run');
    sessionStorage.removeItem('qagent_active_run_total');
    setIsRunActive(false);
    // Replace the system_running message with a lightweight completed summary
    // so the ProgressTracker doesn't re-mount and show "Preparing run..."
    setMessages(prev => prev.map(m => {
      if (m.type === 'system_running') {
        return {
          id: m.id,
          timestamp: Date.now(),
          type: 'system_completed' as const,
          runId: m.runId,
          status: results.status,
          passed: results.passed,
          failed: results.failed,
          needsReview: results.needs_review,
          totalScenarios: results.total_scenarios,
          durationSeconds: results.duration_seconds,
        };
      }
      return m;
    }));
  }, []);

  const handleRerun = useCallback(async (completedMessageId: string) => {
    if (isRunActive) return;

    const currentMessages = messagesRef.current;
    const idx = currentMessages.findIndex(m => m.id === completedMessageId);
    if (idx === -1) return;

    // Check if there's a scenarios message (file-based run) or saved inline params
    let scenariosMessageId: string | null = null;
    const next = currentMessages.filter(m => m.id !== completedMessageId);
    for (let i = Math.min(idx - 1, next.length - 1); i >= 0; i--) {
      if (next[i].type === 'system_scenarios') {
        next[i] = { ...(next[i] as SystemScenariosMessage), frozen: false };
        scenariosMessageId = next[i].id;
        break;
      }
    }

    // Remove the old completed message before starting a new run
    messagesRef.current = next;
    setMessages(next);

    if (scenariosMessageId) {
      // File-based run: unfreeze scenarios and trigger handleRun
      handleRun(scenariosMessageId);
    } else if (lastSecurityRunRef.current) {
      // Security run: replay with saved targets and runs per target
      const { targets, runsPerTarget } = lastSecurityRunRef.current;
      await handleSecurityRun(targets, runsPerTarget);
    } else if (lastInlineRunRef.current) {
      // Inline run: replay with saved prompts and ground truth.
      // handleInlineRun displays its own errors in the chat feed,
      // so we don't need to add a duplicate message here.
      const { prompts, groundTruth, endpointMode, toolGroups } = lastInlineRunRef.current;
      await handleInlineRun(prompts, groundTruth, endpointMode, toolGroups);
    }
  }, [isRunActive, handleRun, handleInlineRun, handleSecurityRun, addMessage]);

  return (
    <ChatContext.Provider value={{
      messages,
      isRunActive,
      config,
      groundTruthConfig,
      attachmentConfig,
      handleSendFile,
      handleToggleScenario,
      handleToggleAll,
      handleRun,
      handleRunComplete,
      handleConfigChange,
      handleGroundTruthChange,
      handleAttachmentChange,
      handleInlineRun,
      handleSecurityRun,
      handleMemoryRun,
      handleRerun,
      clearMessages,
      removeMessage,
      evaluationMode,
      setEvaluationMode,
      hasGroundTruth,
      deepEval,
      setDeepEval,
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
