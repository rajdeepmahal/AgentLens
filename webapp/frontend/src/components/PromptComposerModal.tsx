import { useState, useEffect, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { X, Repeat, ChevronUp, ChevronDown, Cpu, Sparkles, PenLine, Blocks, ClipboardList, Save, Loader2 } from 'lucide-react';
import InlinePromptComposer from './InlinePromptComposer';
import Tooltip from './Tooltip';
import type { InlinePromptData, EvaluationMode } from '../types';
import type { GroundTruthConfig } from './GroundTruthUpload';
import { FEATURE_FLAGS } from '../featureFlags';
import { useConfigPanel } from '../contexts/ConfigPanelContext';

interface PromptComposerModalProps {
  mode: 'inline' | 'build_agents';
  conversationMode: 'isolated' | 'shared';
  onPromptsChange: (prompts: InlinePromptData[]) => void;
  onGroundTruthChange: (config: GroundTruthConfig | null) => void;
  onRun: (runCount: number) => void;
  onClose: () => void;
  errorMessage?: string | null;
  runReady: boolean;
  isRunActive: boolean;
  llmModel?: string;
  llmApiKey?: string;
  evaluationMode: EvaluationMode;
  setEvaluationMode: (mode: EvaluationMode) => void;
  gtAvailable: boolean;
  onGtClick: () => void;
  gtHint: boolean;
  parallelWorkers: number;
  onParallelWorkersChange: (value: number) => void;
  orgContext?: { organization_name?: string; symbol?: string; exchange?: string };
  storageKey?: string;
  deepEval?: boolean;
  onDeepEvalChange?: (enabled: boolean) => void;
  /** When true, uses teal accent (opened from Test Plans) */
  fromTestPlans?: boolean;
  /** The filename of the loaded test plan (used for saving criteria overrides) */
  testPlanFilename?: string | null;
  /** Number of prompts that require file attachments but don't have any */
  missingAttachmentCount?: number;
}

export default function PromptComposerModal({
  mode,
  conversationMode,
  onPromptsChange,
  onGroundTruthChange,
  onRun,
  onClose,
  errorMessage,
  runReady,
  isRunActive,
  llmModel,
  llmApiKey,
  evaluationMode,
  setEvaluationMode,
  gtAvailable,
  onGtClick,
  gtHint,
  parallelWorkers,
  onParallelWorkersChange,
  orgContext,
  storageKey: storageKeyProp,
  deepEval = false,
  onDeepEvalChange,
  fromTestPlans = false,
  testPlanFilename = null,
  missingAttachmentCount = 0,
}: PromptComposerModalProps): JSX.Element {
  const { isOpen: isConfigOpen } = useConfigPanel();
  const title = fromTestPlans ? 'Test Plans' : mode === 'build_agents' ? 'Test Agents' : 'Write Prompts';
  const isIsolated = conversationMode === 'isolated';

  // Accent color scheme — matches the modal border color
  const accent = fromTestPlans ? {
    border: 'border-teal-300 dark:border-teal-700',
    borderOuter: 'border-teal-200 dark:border-teal-800',
    bg: 'bg-teal-50 dark:bg-teal-950/50',
    text: 'text-teal-600 dark:text-teal-400',
    textBold: 'text-teal-700 dark:text-teal-300',
    hover: 'hover:text-teal-800 dark:hover:text-teal-200',
    btnBg: 'bg-teal-600 hover:bg-teal-700 shadow-md shadow-teal-300/30 dark:shadow-teal-900/30',
  } : mode === 'build_agents' ? {
    border: 'border-primary-300 dark:border-primary-700',
    borderOuter: 'border-primary-200 dark:border-primary-800',
    bg: 'bg-primary-50 dark:bg-primary-950/50',
    text: 'text-primary-600 dark:text-primary-400',
    textBold: 'text-primary-700 dark:text-primary-300',
    hover: 'hover:text-primary-800 dark:hover:text-primary-200',
    btnBg: 'bg-primary-600 hover:bg-primary-700 shadow-md shadow-primary-300/30 dark:shadow-primary-900/30',
  } : {
    border: 'border-warning-300 dark:border-warning-700',
    borderOuter: 'border-warning-200 dark:border-warning-800',
    bg: 'bg-warning-50 dark:bg-warning-950/50',
    text: 'text-warning-600 dark:text-warning-400',
    textBold: 'text-warning-700 dark:text-warning-300',
    hover: 'hover:text-warning-800 dark:hover:text-warning-200',
    btnBg: 'bg-warning-600 hover:bg-warning-700 shadow-md shadow-warning-300/30 dark:shadow-warning-900/30',
  };
  const [runCount, setRunCount] = useState(1);
  // Track latest prompts + original criteria snapshot for dirty detection
  const promptsRef = useRef<InlinePromptData[]>([]);
  const originalCriteriaRef = useRef<Map<string, string>>(new Map());
  const wrappedOnPromptsChange = useCallback((prompts: InlinePromptData[]) => {
    promptsRef.current = prompts;
    // Snapshot original criteria + expectedTool on first load (empty map = not yet captured)
    if (originalCriteriaRef.current.size === 0 && prompts.length > 0) {
      const snap = new Map<string, string>();
      prompts.forEach(p => snap.set(p.id, JSON.stringify({ c: p.criteria, t: p.expectedTool })));
      originalCriteriaRef.current = snap;
    }
    onPromptsChange(prompts);
  }, [onPromptsChange]);
  const [savingCriteria, setSavingCriteria] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  // Save criteria overrides for test plan prompts — only sends dirty ones
  const handleSaveCriteria = async (prompts: InlinePromptData[]) => {
    if (!testPlanFilename || !prompts.length) return;
    setSavingCriteria(true);
    setSaveMessage(null);
    try {
      // Filter to only prompts whose criteria or expectedTool changed since load
      const dirtyPrompts = prompts.filter(p => {
        if (!p.prompt.trim()) return false;
        const original = originalCriteriaRef.current.get(p.id);
        const current = JSON.stringify({ c: p.criteria, t: p.expectedTool });
        return original !== current;
      });

      if (!dirtyPrompts.length) {
        setSaveMessage('No changes to save');
        setTimeout(() => setSaveMessage(null), 3000);
        setSavingCriteria(false);
        return;
      }

      // Compute SHA-256 hashes and build payload for dirty prompts only.
      // Include ALL dirty prompts even if criteria are empty — an empty
      // criteria array means the user intentionally cleared them.
      const overrides = await Promise.all(
        dirtyPrompts.map(async (p) => {
          const normalized = p.prompt.trim().toLowerCase();
          const encoded = new TextEncoder().encode(normalized);
          const hashBuffer = await crypto.subtle.digest('SHA-256', encoded);
          const hashHex = Array.from(new Uint8Array(hashBuffer))
            .map(b => b.toString(16).padStart(2, '0'))
            .join('');
          const filtered = p.criteria.filter(c => c.trim());
          return {
            prompt_hash: hashHex,
            prompt_text: p.prompt.trim(),
            // If all criteria cleared, save [""] so the backend accepts it
            // (Pydantic requires min_length=1 on the list). This matches
            // the CSV baseline for "no criteria".
            criteria: filtered.length > 0 ? filtered : [''],
            expected_tool: p.expectedTool?.trim() || '',
            updated_by: '',
          };
        })
      );
      const resp = await fetch(`/api/criteria-overrides/${encodeURIComponent(testPlanFilename)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ overrides }),
      });
      if (!resp.ok) throw new Error(`Save failed: ${resp.statusText}`);
      const data = await resp.json();
      setSaveMessage(`Saved criteria for ${data.saved} prompt${data.saved !== 1 ? 's' : ''}`);
      // Update snapshot so saved changes are no longer considered dirty
      dirtyPrompts.forEach(p => {
        originalCriteriaRef.current.set(p.id, JSON.stringify({ c: p.criteria, t: p.expectedTool }));
      });
      setTimeout(() => setSaveMessage(null), 3000);
    } catch (err) {
      setSaveMessage(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setSavingCriteria(false);
    }
  };

  // Close on Escape key — but not while the config panel is open above us
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape' && !isConfigOpen) onClose();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [onClose, isConfigOpen]);

  return createPortal(
    <div
      className="fixed inset-0 z-[45] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      {/* Backdrop — don't close the modal if the config panel is open above us */}
      <div
        data-testid="modal-backdrop"
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={isConfigOpen ? undefined : onClose}
      />

      {/* Modal panel */}
      <div className={`relative z-10 w-full max-w-[90vw] max-h-[85vh] flex flex-col rounded-2xl border bg-white dark:bg-surface-900 shadow-2xl ${accent.borderOuter}`}>
        {/* Header */}
        <div className={`flex items-center justify-between px-6 py-3 border-b flex-shrink-0 rounded-t-2xl ${accent.borderOuter}`}>
          <div className="flex items-center gap-2">
            <span
              className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100"
              style={{ transform: 'scaleY(1.15)', transformOrigin: 'center', display: 'inline-block' }}
            >
              {title}
            </span>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              {fromTestPlans
                ? 'Test preloaded plans'
                : mode === 'build_agents'
                  ? 'Test preloaded agents'
                  : 'Test custom prompts with judge criteria'}
            </span>
          </div>
          <div className="flex items-center gap-2">
            {/* Evaluation mode toggle */}
            <div className="flex items-center gap-2 mr-3">
              <span className="text-xs font-medium text-surface-400 dark:text-surface-500">Verify with:</span>
              <Tooltip text="AI reviews the agent's response against your judge criteria for relevance, completeness, and faithfulness">
                <button
                  onClick={() => setEvaluationMode('judge')}
                  disabled={isRunActive}
                  className={`font-f1 px-3 py-1 text-xs font-semibold rounded-lg transition-colors border
                    ${evaluationMode === 'judge'
                      ? `${accent.border} ${accent.text} ${accent.bg}`
                      : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                >
                  &#9878;&#65039; Judge
                </button>
              </Tooltip>
              {FEATURE_FLAGS.GROUND_TRUTH_ENABLED && (
                <>
                  <Tooltip text={gtAvailable
                    ? 'Extracts factual claims from the agent\'s response and verifies each one against your uploaded data files.'
                    : 'Upload ground truth files in the Factual Grounding section above to enable this mode.'}>
                    <button
                      onClick={onGtClick}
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
                  </Tooltip>
                  {gtHint && (
                    <span className="text-xs text-amber-600 dark:text-amber-400 animate-fade-in">
                      Add ground truth files first
                    </span>
                  )}
                </>
              )}
            </div>

            {/* Deep Eval toggle — always visible, disabled when flag is off or not in Judge mode */}
            <Tooltip text={FEATURE_FLAGS.DEEP_EVAL_ENABLED
              ? 'Auto-CoT Deep Evaluation: generates detailed sub-steps for each criterion before judging, improving accuracy for complex criteria (~5-10s extra)'
              : 'Deep Eval — coming soon'}>
              <button
                onClick={() => FEATURE_FLAGS.DEEP_EVAL_ENABLED && evaluationMode === 'judge' && onDeepEvalChange?.(!deepEval)}
                disabled={isRunActive || !FEATURE_FLAGS.DEEP_EVAL_ENABLED || evaluationMode !== 'judge'}
                className={`font-f1 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border flex items-center gap-1
                  ${!FEATURE_FLAGS.DEEP_EVAL_ENABLED || evaluationMode !== 'judge'
                    ? 'border-surface-200/50 dark:border-surface-700/50 text-surface-300 dark:text-surface-600 cursor-not-allowed'
                    : deepEval
                      ? 'border-pink-300 dark:border-pink-700 text-pink-600 dark:text-pink-300 bg-pink-50 dark:bg-pink-950/50'
                      : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                  } disabled:opacity-50 disabled:cursor-not-allowed`}
              >
                <Sparkles className="w-3 h-3" />
                Deep Eval
              </button>
            </Tooltip>

            {/* Parallel workers — only in isolated mode */}
            {isIsolated && (
              <Tooltip text="Parallel workers: 1–4 concurrent requests">
                <div className={`flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border ${accent.border} ${accent.bg}`}>
                  <Cpu className={`w-3 h-3 ${accent.text}`} />
                  <span data-testid="parallel-workers-value" className={`text-xs font-bold ${accent.textBold} w-4 text-center select-none`}>
                    {parallelWorkers}
                  </span>
                  <div className="flex flex-col">
                    <button
                      onClick={() => onParallelWorkersChange(Math.min(4, parallelWorkers + 1))}
                      disabled={isRunActive || parallelWorkers >= 4}
                      className={`p-0 leading-none ${accent.text} ${accent.hover} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                      aria-label="Increase parallel workers"
                    >
                      <ChevronUp className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => onParallelWorkersChange(Math.max(1, parallelWorkers - 1))}
                      disabled={isRunActive || parallelWorkers <= 1}
                      className={`p-0 leading-none ${accent.text} ${accent.hover} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                      aria-label="Decrease parallel workers"
                    >
                      <ChevronDown className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </Tooltip>
            )}

            {/* Run count — only in isolated mode */}
            {isIsolated && (
              <Tooltip text="Run count: 1–10 times per scenario">
                <div className={`flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border ${accent.border} ${accent.bg}`}>
                  <Repeat className={`w-3 h-3 ${accent.text}`} />
                  <span data-testid="run-count-value" className={`text-xs font-bold ${accent.textBold} w-4 text-center select-none`}>
                    {runCount}
                  </span>
                  <div className="flex flex-col">
                    <button
                      onClick={() => setRunCount(prev => Math.min(10, prev + 1))}
                      disabled={isRunActive || runCount >= 10}
                      className={`p-0 leading-none ${accent.text} ${accent.hover} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                      aria-label="Increase run count"
                    >
                      <ChevronUp className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => setRunCount(prev => Math.max(1, prev - 1))}
                      disabled={isRunActive || runCount <= 1}
                      className={`p-0 leading-none ${accent.text} ${accent.hover} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                      aria-label="Decrease run count"
                    >
                      <ChevronDown className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </Tooltip>
            )}

            {/* Run button */}
            <button
              onClick={() => onRun(isIsolated ? runCount : 1)}
              disabled={isRunActive || !runReady}
              title={missingAttachmentCount > 0 ? `${missingAttachmentCount} prompt(s) need file attachments` : fromTestPlans ? 'Run test plans' : mode === 'build_agents' ? 'Test agents' : 'Run prompts'}
              className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold rounded-xl ${accent.btnBg} text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed`}
            >
              {fromTestPlans ? <ClipboardList className="w-4 h-4" /> : mode === 'build_agents' ? <Blocks className="w-4 h-4" /> : <PenLine className="w-4 h-4" />}
              Run
            </button>

            {/* Close button */}
            <button
              onClick={onClose}
              disabled={isRunActive}
              title="Close"
              className="p-2 rounded-lg transition-all
                text-surface-400 dark:text-surface-500
                hover:text-surface-700 dark:hover:text-surface-200
                hover:bg-surface-100 dark:hover:bg-surface-800
                disabled:opacity-50"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Missing attachment banner */}
        {missingAttachmentCount > 0 && (
          <div className="mx-6 mt-3 px-4 py-2 rounded-lg bg-danger-50 dark:bg-danger-950 border border-danger-200 dark:border-danger-800 text-xs text-danger-700 dark:text-danger-300 flex items-center gap-2">
            <span className="text-danger-500 flex-shrink-0">&#9888;</span>
            <span>{missingAttachmentCount} prompt{missingAttachmentCount !== 1 ? 's' : ''} require{missingAttachmentCount === 1 ? 's' : ''} a file attachment before running. Scroll down to attach files.</span>
          </div>
        )}

        {/* Validation error banner */}
        {errorMessage && (
          <div className="mx-6 mt-4 px-4 py-3 rounded-lg bg-danger-50 dark:bg-danger-950 border border-danger-200 dark:border-danger-800 text-sm text-danger-700 dark:text-danger-300 flex items-start gap-2">
            <span className="text-danger-500 flex-shrink-0 mt-0.5">&#9888;</span>
            <span>{errorMessage}</span>
          </div>
        )}

        {/* Body — prompt composer */}
        <div className="flex-1 min-h-0 overflow-y-auto px-6 py-4 rounded-b-2xl">
          {/* Save Criteria bar — for test plans and agent templates, sits above the prompt list */}
          {(fromTestPlans || mode === 'build_agents') && testPlanFilename && (
            <div className="flex items-center justify-end gap-3 mb-3 px-3 py-1">
              {saveMessage && (
                <span className={`text-xs font-medium ${saveMessage.includes('fail') ? 'text-danger-600 dark:text-danger-400' : accent.textBold}`}>
                  {saveMessage}
                </span>
              )}
              <button
                onClick={() => handleSaveCriteria(promptsRef.current)}
                disabled={savingCriteria || isRunActive}
                title="Save judge criteria for this test plan so all team members see them"
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border flex-shrink-0
                  ${accent.border} ${accent.text} ${accent.bg}
                  hover:opacity-80 transition-all
                  disabled:opacity-40 disabled:cursor-not-allowed`}
              >
                {savingCriteria ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <Save className="w-3 h-3" />
                )}
                {savingCriteria ? 'Saving...' : 'Save Criteria'}
              </button>
            </div>
          )}
          <InlinePromptComposer
            onPromptsChange={wrappedOnPromptsChange}
            onGroundTruthChange={onGroundTruthChange}
            disabled={isRunActive}
            llmModel={llmModel}
            llmApiKey={llmApiKey}
            endpointMode={mode === 'build_agents' ? 'conversation' : undefined}
            storageKey={mode === 'build_agents' ? 'qagent_agent_prompts' : storageKeyProp}
            showAgentTemplate={mode === 'build_agents'}
            orgContext={orgContext}
            accentColor={fromTestPlans ? 'teal' : mode === 'build_agents' ? 'primary' : 'warning'}
          />
        </div>
      </div>
    </div>,
    document.body
  );
}
