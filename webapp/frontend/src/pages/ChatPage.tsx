import { useState, useCallback, useEffect, useRef } from 'react';
import ChatFeed from '../components/ChatFeed';
import ChatInput from '../components/ChatInput';
import PromptComposerModal from '../components/PromptComposerModal';
import TestPlansModal from '../components/TestPlansModal';
import SecurityPlansModal from '../components/SecurityPlansModal';
import MemoryPlansModal from '../components/MemoryPlansModal';
import AgentTemplateModal from '../components/AgentTemplateModal';
import ConfigSlideOver from '../components/ConfigSlideOver';
import { useChat } from '../contexts/ChatContext';
import { FEATURE_FLAGS } from '../featureFlags';
import type { AgentTemplate } from '../data/agentTemplates';
import type { InlinePromptData } from '../types';
import type { GroundTruthConfig } from '../components/GroundTruthUpload';
type ComposerMode = 'inline' | 'build_agents' | null;

async function promptHash(text: string): Promise<string> {
  const normalized = text.trim().toLowerCase();
  const encoded = new TextEncoder().encode(normalized);
  const buf = await crypto.subtle.digest('SHA-256', encoded);
  return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
}

export default function ChatPage(): JSX.Element {
  const {
    messages,
    isRunActive,
    handleSendFile,
    handleToggleScenario,
    handleToggleAll,
    handleRun,
    handleRunComplete,
    handleConfigChange,
    handleInlineRun,
    handleSecurityRun,
    handleMemoryRun,
    removeMessage,
    config,
    evaluationMode,
    setEvaluationMode,
    hasGroundTruth,
    deepEval,
    setDeepEval,
  } = useChat();

  const [composerMode, setComposerMode] = useState<ComposerMode>(null);
  const [testPlansOpen, setTestPlansOpen] = useState(false);
  const [securityPlansOpen, setSecurityPlansOpen] = useState(false);
  const [memoryPlansOpen, setMemoryPlansOpen] = useState(false);
  const [agentTemplatePickerOpen, setAgentTemplatePickerOpen] = useState(false);
  const [composerKey, setComposerKey] = useState(0);
  const [openedFromTestPlans, setOpenedFromTestPlans] = useState(false);
  const [testPlanFilename, setTestPlanFilename] = useState<string | null>(null);
  const [openedFromTemplates, setOpenedFromTemplates] = useState(false);
  const [inlinePrompts, setInlinePrompts] = useState<InlinePromptData[]>([]);
  const [inlineGroundTruth, setInlineGroundTruth] = useState<GroundTruthConfig | null>(null);
  const [composerError, setComposerError] = useState<string | null>(null);

  const gtAvailable = hasGroundTruth || !!(inlineGroundTruth?.datasetFileIds?.length);
  const [gtHint, setGtHint] = useState(false);
  const gtHintTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Cleanup hint timer on unmount
  useEffect(() => {
    return () => { if (gtHintTimer.current) clearTimeout(gtHintTimer.current); };
  }, []);

  const handleGtClick = (): void => {
    if (!gtAvailable) {
      setGtHint(true);
      if (gtHintTimer.current) clearTimeout(gtHintTimer.current);
      gtHintTimer.current = setTimeout(() => setGtHint(false), 3000);
    }
    // GT is now additive — it runs alongside judge whenever GT files are uploaded.
    // No mode switch needed; the button is purely a visual indicator of GT availability.
  };

  const handleInlinePromptsChange = useCallback((prompts: InlinePromptData[]): void => {
    setInlinePrompts(prompts);
  }, []);

  const handleRunFromModal = async (runCount: number): Promise<void> => {
    const validPrompts = inlinePrompts.filter(
      p => p.selected !== false && p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
    );
    if (validPrompts.length === 0) return;
    setComposerError(null);
    // Update config run_count before triggering the run
    if (config) {
      handleConfigChange({ ...config, run_count: runCount });
    }
    const endpointMode = composerMode === 'build_agents' ? 'conversation' : undefined;
    const toolGroups = composerMode === 'build_agents' ? ['standard', 'dashboardPresentation'] : undefined;
    const result = await handleInlineRun(validPrompts, inlineGroundTruth, endpointMode, toolGroups);
    // Only close the modal if the run actually started — if config is
    // incomplete, the config panel opens ON TOP of the modal (higher z-index)
    // so the user can fill it in without losing their prompts.
    if (result === true) {
      setComposerMode(null);
    } else {
      setComposerError(result);
    }
  };

  const selectedPrompts = inlinePrompts.filter(p => p.selected !== false);
  const hasValidPrompt = selectedPrompts.some(
    p => p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
  );
  const hasMissingAttachments = selectedPrompts.some(
    p => p.requiresAttachment && (!p.attachmentIds || p.attachmentIds.length === 0)
  );
  const inlineReady = hasValidPrompt && !hasMissingAttachments;

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      <ChatFeed
        messages={messages}
        onToggleScenario={handleToggleScenario}
        onToggleAll={handleToggleAll}
        onRun={handleRun}
        onRunComplete={handleRunComplete}
        onRemoveMessage={removeMessage}
        isRunActive={isRunActive}
      />

      {/* Input area — always shows landing buttons */}
      <div className="border-t border-surface-300 dark:border-surface-600 bg-white dark:bg-surface-900 shadow-[0_-2px_8px_rgba(0,0,0,0.06)] dark:shadow-[0_-2px_8px_rgba(0,0,0,0.2)]">
        <div className="min-h-[72px]">
          <ChatInput
            onSendFile={handleSendFile}
            onSwitchToInline={() => { setComposerError(null); setComposerMode('inline'); }}
            onSwitchToAgentBuilder={() => { setComposerError(null); setAgentTemplatePickerOpen(true); }}
            onOpenTestPlans={() => setTestPlansOpen(true)}
            onOpenSecurityPlans={() => setSecurityPlansOpen(true)}
            onOpenMemoryPlans={() => setMemoryPlansOpen(true)}
            disabled={isRunActive}
          />
        </div>
      </div>

      {/* Prompt composer modal */}
      {composerMode && (
        <PromptComposerModal
          key={composerKey}
          mode={composerMode}
          conversationMode={config?.conversation_mode ?? 'isolated'}
          onPromptsChange={handleInlinePromptsChange}
          onGroundTruthChange={setInlineGroundTruth}
          onRun={handleRunFromModal}
          errorMessage={composerError}
          onClose={() => {
            setComposerMode(null);
            setTestPlanFilename(null);
            if (openedFromTestPlans) {
              setOpenedFromTestPlans(false);
              setTestPlansOpen(true);
            } else if (openedFromTemplates) {
              setOpenedFromTemplates(false);
              setAgentTemplatePickerOpen(true);
            }
          }}
          runReady={inlineReady}
          missingAttachmentCount={selectedPrompts.filter(p => p.requiresAttachment && (!p.attachmentIds || p.attachmentIds.length === 0)).length}
          isRunActive={isRunActive}
          llmModel={config?.llm_model}
          llmApiKey={config?.llm_api_key}
          orgContext={{
            organization_name: config?.organization_name,
            symbol: config?.symbol,
            exchange: config?.exchange,
          }}
          evaluationMode={evaluationMode}
          setEvaluationMode={setEvaluationMode}
          gtAvailable={gtAvailable}
          onGtClick={handleGtClick}
          gtHint={gtHint}
          parallelWorkers={config?.parallel_workers ?? 1}
          onParallelWorkersChange={(value) => config && handleConfigChange({ ...config, parallel_workers: value })}
          storageKey={openedFromTestPlans ? 'qagent_testplan_prompts' : undefined}
          deepEval={deepEval}
          onDeepEvalChange={setDeepEval}
          fromTestPlans={openedFromTestPlans}
          testPlanFilename={testPlanFilename}
        />
      )}

      {/* Test Plans modal */}
      {testPlansOpen && (
        <TestPlansModal
          onSelect={(prompts, filename) => {
            // Write to a SEPARATE key so test plan data never leaks into Write Prompts
            sessionStorage.setItem('qagent_testplan_prompts', JSON.stringify(prompts));
            setInlinePrompts(prompts);
            setTestPlansOpen(false);
            setOpenedFromTestPlans(true);
            setTestPlanFilename(filename);
            if (composerMode) {
              // Composer already open — bump key to force remount so it
              // re-reads the new prompts from sessionStorage
              setComposerKey(k => k + 1);
            } else {
              setComposerMode('inline');
            }
          }}
          onClose={() => setTestPlansOpen(false)}
        />
      )}

      {/* Agent Template picker — opens before Build Agents editor */}
      {agentTemplatePickerOpen && (
        <AgentTemplateModal
          onSelect={async (template: AgentTemplate) => {
            // Single click — load one template, fetch saved criteria, open editor
            const key = '__agent_templates__';
            let overrides: Record<string, { criteria: string[]; expected_tool?: string }> = {};
            try {
              const resp = await fetch(`/api/criteria-overrides/${encodeURIComponent(key)}`);
              if (resp.ok) overrides = (await resp.json()).overrides || {};
            } catch { /* ignore — fresh criteria */ }
            const hash = await promptHash(template.prompt);
            const ov = overrides[hash];
            const newPrompt: InlinePromptData = {
              id: crypto.randomUUID(),
              prompt: template.prompt,
              criteria: ov?.criteria || [''],
              expectedTool: ov?.expected_tool || '',
              attachmentId: null,
              attachmentName: null,
              attachmentIds: [],
              attachmentNames: [],
              promptLocked: true,
              hasOverride: !!ov,
            };
            sessionStorage.setItem('qagent_agent_prompts', JSON.stringify([newPrompt]));
            setInlinePrompts([newPrompt]);
            setAgentTemplatePickerOpen(false);
            setOpenedFromTemplates(true);
            setTestPlanFilename(key);
            setComposerMode('build_agents');
            setComposerKey(k => k + 1);
          }}
          onSelectMultiple={async (templates: AgentTemplate[]) => {
            // Multi-select — load all selected templates, fetch saved criteria, open editor
            const key = '__agent_templates__';
            let overrides: Record<string, { criteria: string[]; expected_tool?: string }> = {};
            try {
              const resp = await fetch(`/api/criteria-overrides/${encodeURIComponent(key)}`);
              if (resp.ok) overrides = (await resp.json()).overrides || {};
            } catch { /* ignore */ }
            const newPrompts: InlinePromptData[] = await Promise.all(templates.map(async t => {
              const hash = await promptHash(t.prompt);
              const ov = overrides[hash];
              return {
                id: crypto.randomUUID(),
                prompt: t.prompt,
                criteria: ov?.criteria || [''],
                expectedTool: ov?.expected_tool || '',
                attachmentId: null,
                attachmentName: null,
                attachmentIds: [],
                attachmentNames: [],
                promptLocked: true,
                hasOverride: !!ov,
              };
            }));
            sessionStorage.setItem('qagent_agent_prompts', JSON.stringify(newPrompts));
            setInlinePrompts(newPrompts);
            setAgentTemplatePickerOpen(false);
            setOpenedFromTemplates(true);
            setTestPlanFilename(key);
            setComposerMode('build_agents');
            setComposerKey(k => k + 1);
          }}
          onClose={() => setAgentTemplatePickerOpen(false)}
        />
      )}

      {/* Security Plans modal */}
      {FEATURE_FLAGS.SECURITY_TEST_PLANS_ENABLED && securityPlansOpen && (
        <SecurityPlansModal
          onClose={() => setSecurityPlansOpen(false)}
          onRun={async (targets, runsPerTarget) => {
            const result = await handleSecurityRun(targets, runsPerTarget);
            if (result === true) {
              setSecurityPlansOpen(false);
            }
          }}
        />
      )}

      {/* Memory Plans modal */}
      {memoryPlansOpen && (
        <MemoryPlansModal
          onClose={() => setMemoryPlansOpen(false)}
          onRun={async (planId) => {
            const result = await handleMemoryRun(planId);
            if (result === true) {
              setMemoryPlansOpen(false);
            }
          }}
        />
      )}

      <ConfigSlideOver onConfigChange={handleConfigChange} />
    </div>
  );
}
