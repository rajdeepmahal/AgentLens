import { useState, useCallback, useEffect, useRef } from 'react';
import { Sparkles } from 'lucide-react';
import ChatFeed from '../components/ChatFeed';
import ChatInput from '../components/ChatInput';
import Tooltip from '../components/Tooltip';
import PromptComposerModal from '../components/PromptComposerModal';
import TestPlansModal from '../components/TestPlansModal';
import ConfigSlideOver from '../components/ConfigSlideOver';
import { useChat } from '../contexts/ChatContext';
import type { InlinePromptData } from '../types';
import type { GroundTruthConfig } from '../components/GroundTruthUpload';
import { FEATURE_FLAGS } from '../featureFlags';

type ComposerMode = 'inline' | 'build_agents' | null;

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
  const [composerKey, setComposerKey] = useState(0);
  const [openedFromTestPlans, setOpenedFromTestPlans] = useState(false);
  const [inlinePrompts, setInlinePrompts] = useState<InlinePromptData[]>([]);
  const [inlineGroundTruth, setInlineGroundTruth] = useState<GroundTruthConfig | null>(null);

  const gtAvailable = hasGroundTruth || !!(inlineGroundTruth?.datasetFileIds?.length);
  const [gtHint, setGtHint] = useState(false);
  const gtHintTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Cleanup hint timer on unmount
  useEffect(() => {
    return () => { if (gtHintTimer.current) clearTimeout(gtHintTimer.current); };
  }, []);

  const handleGtClick = (): void => {
    if (gtAvailable) {
      setEvaluationMode('ground_truth');
      setGtHint(false);
    } else {
      setGtHint(true);
      if (gtHintTimer.current) clearTimeout(gtHintTimer.current);
      gtHintTimer.current = setTimeout(() => setGtHint(false), 3000);
    }
  };

  useEffect(() => {
    if (gtAvailable && evaluationMode === 'judge') {
      setEvaluationMode('ground_truth');
    } else if (!gtAvailable && evaluationMode === 'ground_truth') {
      setEvaluationMode('judge');
    }
  }, [gtAvailable, evaluationMode, setEvaluationMode]);

  const handleInlinePromptsChange = useCallback((prompts: InlinePromptData[]): void => {
    setInlinePrompts(prompts);
  }, []);

  const handleRunFromModal = async (runCount: number): Promise<void> => {
    const validPrompts = inlinePrompts.filter(
      p => p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
    );
    if (validPrompts.length === 0) return;
    // Update config run_count before triggering the run
    if (config) {
      handleConfigChange({ ...config, run_count: runCount });
    }
    const endpointMode = composerMode === 'build_agents' ? 'conversation' : undefined;
    const toolGroups = composerMode === 'build_agents' ? ['standard', 'dashboardPresentation'] : undefined;
    const started = await handleInlineRun(validPrompts, inlineGroundTruth, endpointMode, toolGroups);
    // Only close the modal if the run actually started — if config is
    // incomplete, the config panel opens ON TOP of the modal (higher z-index)
    // so the user can fill it in without losing their prompts.
    if (started) {
      setComposerMode(null);
    }
  };

  const inlineReady = inlinePrompts.some(
    p => p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
  );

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

      {/* Evaluation mode bar — visible when file-upload runs have loaded scenarios, hidden during active runs */}
      {messages.length > 0 && !isRunActive && (
        <div className="border-t border-surface-200 dark:border-surface-700 bg-surface-50/50 dark:bg-surface-800/50 animate-fade-in">
          <div className="max-w-5xl mx-auto px-4 py-2 flex items-center gap-2">
            <span className="text-xs font-medium text-surface-400 dark:text-surface-500">Verify with:</span>
            <button
              onClick={() => setEvaluationMode('judge')}
              disabled={isRunActive}
              className={`font-f1 px-3 py-1 text-xs font-semibold rounded-lg transition-colors border
                ${evaluationMode === 'judge'
                  ? 'border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50'
                  : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              &#9878;&#65039; Judge
            </button>
            {FEATURE_FLAGS.GROUND_TRUTH_ENABLED && (
              <button
                onClick={handleGtClick}
                disabled={isRunActive}
                className={`font-f1 px-3 py-1 text-xs font-semibold rounded-lg transition-colors border
                  ${evaluationMode === 'ground_truth'
                    ? 'border-teal-300 dark:border-teal-700 text-teal-600 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/50'
                    : gtAvailable
                      ? 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                      : 'border-surface-200/50 dark:border-surface-700/50 text-surface-300 dark:text-surface-600 cursor-pointer'
                  } disabled:opacity-50 disabled:cursor-not-allowed`}
              >
                &#128202; Ground Truth
              </button>
            )}
            {FEATURE_FLAGS.DEEP_EVAL_ENABLED && evaluationMode === 'judge' && (
              <Tooltip text="Auto-CoT Deep Evaluation: generates detailed sub-steps for each criterion before judging, improving accuracy for complex criteria (~5-10s extra)">
                <button
                  onClick={() => setDeepEval(!deepEval)}
                  disabled={isRunActive}
                  className={`font-f1 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border flex items-center gap-1
                    ${deepEval
                      ? 'border-amber-300 dark:border-amber-700 text-amber-600 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/50'
                      : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                >
                  <Sparkles className="w-3 h-3" />
                  Deep Eval
                </button>
              </Tooltip>
            )}
          </div>
        </div>
      )}

      {/* Input area — always shows landing buttons */}
      <div className="border-t border-surface-300 dark:border-surface-600 bg-white dark:bg-surface-900 shadow-[0_-2px_8px_rgba(0,0,0,0.06)] dark:shadow-[0_-2px_8px_rgba(0,0,0,0.2)]">
        <div className="min-h-[72px]">
          <ChatInput
            onSendFile={handleSendFile}
            onSwitchToInline={() => setComposerMode('inline')}
            onSwitchToAgentBuilder={() => setComposerMode('build_agents')}
            onOpenTestPlans={() => setTestPlansOpen(true)}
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
          onClose={() => {
            setComposerMode(null);
            if (openedFromTestPlans) {
              setOpenedFromTestPlans(false);
              setTestPlansOpen(true);
            }
          }}
          runReady={inlineReady}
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
        />
      )}

      {/* Test Plans modal */}
      {testPlansOpen && (
        <TestPlansModal
          onSelect={(prompts) => {
            // Write to a SEPARATE key so test plan data never leaks into Write Prompts
            sessionStorage.setItem('qagent_testplan_prompts', JSON.stringify(prompts));
            setInlinePrompts(prompts);
            setTestPlansOpen(false);
            setOpenedFromTestPlans(true);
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

      <ConfigSlideOver onConfigChange={handleConfigChange} />
    </div>
  );
}
