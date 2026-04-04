import { useRef, useEffect, useState, useCallback } from 'react';
import { X, Plus, Sparkles, Loader2, Wrench, MessageSquareText, Scale, LayoutTemplate, Lock, RefreshCw, ChevronUp, ChevronDown, Search } from 'lucide-react';
import { searchTools } from '../data/qagentTools';
import PromptFileAttachment from './PromptFileAttachment';
import AgentTemplateModal from './AgentTemplateModal';
import type { AgentTemplate } from '../data/agentTemplates';
import type { InlinePromptData } from '../types';

interface OrgContext {
  organization_name?: string;
  symbol?: string;
  exchange?: string;
}

export type AccentColor = 'primary' | 'warning' | 'teal';

// Tailwind class maps for each accent color
const ACCENT_CLASSES: Record<AccentColor, {
  label: string;
  link: string;
  linkHover: string;
  focus: string;
  toggleActive: string;
  stepperBorder: string;
  stepperBg: string;
  stepperText: string;
  stepperBtn: string;
}> = {
  primary: {
    label: 'text-primary-700 dark:text-primary-500/80',
    link: 'text-primary-600 dark:text-primary-400',
    linkHover: 'hover:text-primary-700 dark:hover:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950',
    focus: 'focus:ring-primary-500/30 focus:border-primary-400',
    toggleActive: 'border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50',
    stepperBorder: 'border-primary-300 dark:border-primary-700',
    stepperBg: 'bg-primary-50 dark:bg-primary-950/50',
    stepperText: 'text-primary-700 dark:text-primary-300',
    stepperBtn: 'text-primary-600 dark:text-primary-400 hover:text-primary-800 dark:hover:text-primary-200',
  },
  warning: {
    label: 'text-warning-700 dark:text-warning-500/80',
    link: 'text-warning-600 dark:text-warning-400',
    linkHover: 'hover:text-warning-700 dark:hover:text-warning-300 hover:bg-warning-50 dark:hover:bg-warning-950',
    focus: 'focus:ring-warning-500/30 focus:border-warning-400',
    toggleActive: 'border-warning-300 dark:border-warning-700 text-warning-600 dark:text-warning-300 bg-warning-50 dark:bg-warning-950/50',
    stepperBorder: 'border-warning-300 dark:border-warning-700',
    stepperBg: 'bg-warning-50 dark:bg-warning-950/50',
    stepperText: 'text-warning-700 dark:text-warning-300',
    stepperBtn: 'text-warning-600 dark:text-warning-400 hover:text-warning-800 dark:hover:text-warning-200',
  },
  teal: {
    label: 'text-teal-700 dark:text-teal-500/80',
    link: 'text-teal-600 dark:text-teal-400',
    linkHover: 'hover:text-teal-700 dark:hover:text-teal-300 hover:bg-teal-50 dark:hover:bg-teal-950',
    focus: 'focus:ring-teal-500/30 focus:border-teal-400',
    toggleActive: 'border-teal-300 dark:border-teal-700 text-teal-600 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/50',
    stepperBorder: 'border-teal-300 dark:border-teal-700',
    stepperBg: 'bg-teal-50 dark:bg-teal-950/50',
    stepperText: 'text-teal-700 dark:text-teal-300',
    stepperBtn: 'text-teal-600 dark:text-teal-400 hover:text-teal-800 dark:hover:text-teal-200',
  },
};

interface InlinePromptEditorProps {
  prompt: InlinePromptData;
  index: number;
  onChange: (index: number, data: InlinePromptData) => void;
  onRemove?: (index: number) => void;
  showRemove?: boolean;
  disabled?: boolean;
  llmModel?: string;
  llmApiKey?: string;
  showAgentTemplate?: boolean;
  orgContext?: OrgContext;
  accentColor?: AccentColor;
}

async function fetchSuggestions(prompt: string, model: string, apiKey: string, existingCriteria: string[], orgContext?: OrgContext): Promise<string[]> {
  const resp = await fetch('/api/suggest-criteria', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      prompt,
      llm_model: model,
      llm_api_key: apiKey,
      existing_criteria: existingCriteria,
      organization_name: orgContext?.organization_name ?? '',
      symbol: orgContext?.symbol ?? '',
      exchange: orgContext?.exchange ?? '',
    }),
  });
  if (!resp.ok) return [];
  const data = await resp.json();
  return data.criteria ?? [];
}

export default function InlinePromptEditor({
  prompt,
  index,
  onChange,
  onRemove,
  showRemove = false,
  disabled = false,
  llmModel,
  llmApiKey,
  showAgentTemplate = false,
  orgContext,
  accentColor = 'warning',
}: InlinePromptEditorProps): JSX.Element {
  const ac = ACCENT_CLASSES[accentColor];
  const newCriterionRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  const [templateModalOpen, setTemplateModalOpen] = useState(false);
  const [toolSearchOpen, setToolSearchOpen] = useState(false);
  const [toolSearchQuery, setToolSearchQuery] = useState('');
  const toolSearchRef = useRef<HTMLDivElement>(null);
  const selectedToolNames = new Set((prompt.expectedTool || '').split(',').map(t => t.trim()).filter(Boolean));
  const toolMatches = toolSearchOpen ? searchTools(toolSearchQuery).filter(t => !selectedToolNames.has(t.name)) : [];

  const abortRef = useRef<AbortController | null>(null);

  // Auto-resize textarea whenever prompt text changes
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [prompt.prompt]);

  // Close tool search dropdown on click outside
  useEffect(() => {
    if (!toolSearchOpen) return;
    const handleClick = (e: MouseEvent) => {
      if (toolSearchRef.current && !toolSearchRef.current.contains(e.target as Node)) {
        setToolSearchOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [toolSearchOpen]);

  const canSuggest = !!(llmModel && llmApiKey && prompt.prompt.trim().length >= 10);

  const handleSuggest = useCallback((): void => {
    if (!llmModel || !llmApiKey || prompt.prompt.trim().length < 10) return;

    // Cancel any in-flight request
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoadingSuggestions(true);
    setSuggestions([]);

    const existing = prompt.criteria.filter(c => c.trim().length > 0);
    fetchSuggestions(prompt.prompt, llmModel, llmApiKey, existing, orgContext)
      .then((criteria) => {
        if (!controller.signal.aborted) {
          setSuggestions(criteria);
        }
      })
      .catch(() => {
        // silently ignore
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingSuggestions(false);
        }
      });
  }, [prompt.prompt, prompt.criteria, llmModel, llmApiKey]);

  // Reset suggestions when prompt text changes
  useEffect(() => {
    setSuggestions([]);
  }, [prompt.prompt]);

  // Cleanup abort controller on unmount
  useEffect(() => {
    return () => { abortRef.current?.abort(); };
  }, []);

  const updatePrompt = (text: string): void => {
    onChange(index, { ...prompt, prompt: text });
  };

  const handleTemplateSelect = (template: AgentTemplate): void => {
    onChange(index, { ...prompt, prompt: template.prompt, promptLocked: true });
    setTemplateModalOpen(false);
  };

  const updateExpectedTool = (text: string): void => {
    onChange(index, { ...prompt, expectedTool: text });
  };

  const updateAttachments = (ids: string[], names: string[]): void => {
    onChange(index, { ...prompt, attachmentIds: ids, attachmentNames: names });
  };

  const updateCriterion = (criterionIndex: number, text: string): void => {
    const updated = [...prompt.criteria];
    updated[criterionIndex] = text;
    onChange(index, { ...prompt, criteria: updated });
  };

  const addCriterion = (): void => {
    onChange(index, { ...prompt, criteria: [...prompt.criteria, ''] });
  };

  const removeCriterion = (criterionIndex: number): void => {
    const updated = prompt.criteria.filter((_, i) => i !== criterionIndex);
    onChange(index, { ...prompt, criteria: updated });
  };

  const applySuggestion = (suggestion: string): void => {
    // Find the first empty criterion slot, or add a new one
    const emptyIndex = prompt.criteria.findIndex(c => c.trim() === '');
    if (emptyIndex >= 0) {
      const updated = [...prompt.criteria];
      updated[emptyIndex] = suggestion;
      onChange(index, { ...prompt, criteria: updated });
    } else {
      onChange(index, { ...prompt, criteria: [...prompt.criteria, suggestion] });
    }
    // Remove the used suggestion; re-show Suggest button when all are consumed
    setSuggestions(prev => {
      return prev.filter(s => s !== suggestion);
    });
  };

  const handleCriterionKeyDown = (
    e: React.KeyboardEvent<HTMLInputElement>,
    criterionIndex: number,
  ): void => {
    if (e.key === 'Enter' && prompt.criteria[criterionIndex].trim()) {
      e.preventDefault();
      addCriterion();
    }
    if (e.key === 'Backspace' && !prompt.criteria[criterionIndex] && prompt.criteria.length > 1) {
      e.preventDefault();
      removeCriterion(criterionIndex);
    }
  };

  // Auto-focus the last criterion when a new empty one is added
  useEffect(() => {
    if (prompt.criteria.length > 0 && prompt.criteria[prompt.criteria.length - 1] === '') {
      newCriterionRef.current?.focus();
    }
  }, [prompt.criteria.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const promptError = prompt.prompt.length > 10000;
  const hasCriteria = prompt.criteria.some(c => c.trim().length > 0);

  return (
    <div data-testid={`prompt-card-${index}`} className={`bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft px-3 py-3 space-y-3 transition-opacity ${prompt.selected === false ? 'opacity-40' : ''}`}>
      {/* Header */}
      <div className="flex items-center justify-between">
        <label className={`font-f1 flex items-center gap-1.5 text-xs font-semibold ${ac.label} uppercase tracking-wide`}>
          <input
            type="checkbox"
            checked={prompt.selected !== false}
            onChange={() => onChange(index, { ...prompt, selected: prompt.selected === false ? true : false })}
            disabled={disabled}
            className={`w-3.5 h-3.5 rounded border-surface-300 dark:border-surface-600 ${ac.link} focus:ring-0 cursor-pointer`}
          />
          <MessageSquareText className="w-3 h-3" />
          Prompt
          {prompt.promptLocked && <Lock className="w-2.5 h-2.5 text-danger-500 dark:text-danger-400" />}
        </label>
        <div className="flex items-center gap-1">
          {showAgentTemplate && !prompt.promptLocked && (
            <button
              onClick={() => setTemplateModalOpen(true)}
              disabled={disabled}
              className={`flex items-center gap-1 text-xs font-medium ${ac.link}
                ${ac.linkHover}
                px-2 py-1 rounded transition-colors
                disabled:opacity-50 disabled:cursor-not-allowed`}
              aria-label="Open agent template picker"
            >
              <LayoutTemplate className="w-3 h-3" />
              Agent Template
            </button>
          )}
          {showRemove && onRemove && (
            <button
              onClick={() => onRemove(index)}
              disabled={disabled}
              className="p-1 rounded text-surface-400 dark:text-surface-500 hover:text-danger-500 hover:bg-danger-50 dark:hover:bg-danger-950 transition-colors"
              aria-label={`Remove prompt ${index + 1}`}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Agent Template Modal */}
      {templateModalOpen && (
        <AgentTemplateModal
          onSelect={handleTemplateSelect}
          onClose={() => setTemplateModalOpen(false)}
        />
      )}

      {/* Prompt text area */}
      <textarea
        ref={textareaRef}
        value={prompt.prompt}
        onChange={(e) => !prompt.promptLocked && updatePrompt(e.target.value)}
        readOnly={prompt.promptLocked}
        disabled={disabled}
        placeholder="Type your prompt here..."
        rows={3}
        className={`w-full px-3 py-2 text-sm rounded-lg border bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100 placeholder:text-surface-400 dark:placeholder:text-surface-500 resize-none overflow-hidden
          ${prompt.promptLocked ? 'cursor-default opacity-75' : `focus:ring-2 ${ac.focus}`} transition-colors
          ${promptError ? 'border-danger-300 dark:border-danger-500' : 'border-surface-200 dark:border-surface-600'}
          disabled:opacity-50 disabled:cursor-not-allowed`}
        aria-label={`Prompt ${index + 1} text`}
      />
      {promptError && (
        <p className="text-xs text-danger-500 dark:text-danger-400">Prompt exceeds 10,000 characters</p>
      )}

      {/* Expected Tool (optional) */}
      <div className="space-y-1">
        <label className={`font-f1 flex items-center gap-1.5 text-xs font-semibold ${ac.label} uppercase tracking-wide`}>
          <Wrench className="w-3 h-3" />
          Expected Tool
          <span className="text-surface-400 dark:text-surface-500 font-normal normal-case">(optional)</span>
        </label>
        <div ref={toolSearchRef} className="relative">
          {/* Selected tools as chips */}
          {selectedToolNames.size > 0 && (
            <div className="flex flex-wrap gap-1 mb-1.5">
              {[...selectedToolNames].map((toolName) => (
                <span
                  key={toolName}
                  className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-md ${ac.stepperBg} ${ac.link} border ${ac.stepperBorder}`}
                >
                  {toolName}
                  <button
                    type="button"
                    onClick={() => {
                      const remaining = [...selectedToolNames].filter(t => t !== toolName);
                      updateExpectedTool(remaining.join(', '));
                    }}
                    disabled={disabled}
                    className="hover:opacity-70 transition-opacity disabled:opacity-50"
                    aria-label={`Remove ${toolName}`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
          {/* Search input */}
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-surface-400 dark:text-surface-500 pointer-events-none" />
            <input
              type="text"
              value={toolSearchQuery}
              onChange={(e) => setToolSearchQuery(e.target.value)}
              onFocus={() => setToolSearchOpen(true)}
              disabled={disabled}
              placeholder={selectedToolNames.size > 0 ? "Add another tool..." : "Search tools or type manually..."}
              className={`w-full pl-8 pr-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600
                bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                placeholder:text-surface-400 dark:placeholder:text-surface-500
                focus:ring-2 ${ac.focus}
                transition-colors disabled:opacity-50 disabled:cursor-not-allowed`}
              aria-label={`Expected tool for prompt ${index + 1}`}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && toolSearchQuery.trim()) {
                  e.preventDefault();
                  const existing = [...selectedToolNames];
                  if (!existing.includes(toolSearchQuery.trim())) {
                    existing.push(toolSearchQuery.trim());
                  }
                  updateExpectedTool(existing.join(', '));
                  setToolSearchQuery('');
                }
              }}
            />
          </div>
          {toolSearchOpen && toolMatches.length > 0 && (
            <div className="absolute z-50 mt-1 w-full max-h-48 overflow-y-auto rounded-lg border border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800 shadow-lg">
              {toolMatches.map((tool) => (
                <button
                  key={tool.name}
                  type="button"
                  onClick={() => {
                    // Append to existing tools (comma-separated), skip if already present
                    const existing = prompt.expectedTool?.split(',').map(t => t.trim()).filter(Boolean) ?? [];
                    if (!existing.includes(tool.name)) {
                      existing.push(tool.name);
                    }
                    updateExpectedTool(existing.join(', '));
                    setToolSearchQuery('');
                    // Keep dropdown open so user can add more tools
                  }}
                  className="w-full text-left px-3 py-1.5 text-sm hover:bg-surface-50 dark:hover:bg-surface-700 transition-colors flex items-center justify-between gap-2"
                >
                  <span className="text-surface-900 dark:text-surface-100 truncate">{tool.name}</span>
                  <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-surface-100 dark:bg-surface-700 text-surface-500 dark:text-surface-400 flex-shrink-0">{tool.category}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* File Attachment — hidden in Build Agents mode (pre-built agents don't use file attachments) */}
      {!showAgentTemplate && (
        <>
        {prompt.requiresAttachment && (!prompt.attachmentIds || prompt.attachmentIds.length === 0) && (
          <p className="text-xs text-danger-600 dark:text-danger-400 font-medium">This prompt requires a file attachment to run</p>
        )}
        <PromptFileAttachment
          attachmentIds={prompt.attachmentIds}
          attachmentNames={prompt.attachmentNames}
          onChange={updateAttachments}
          disabled={disabled}
          accentColor={accentColor}
        />
        </>
      )}

      {/* Unscripted Conversation Toggle — hidden in Build Agents mode (agents are already multi-turn) */}
      {!showAgentTemplate && <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => onChange(index, { ...prompt, isUnscripted: !prompt.isUnscripted, ...(!prompt.isUnscripted && !prompt.maxTurns ? { maxTurns: 5 } : {}) })}
          disabled={disabled}
          className={`flex items-center gap-1.5 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border
            ${prompt.isUnscripted
              ? ac.toggleActive
              : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
            } disabled:opacity-50 disabled:cursor-not-allowed`}
        >
          <RefreshCw className="w-3 h-3" />
          Unscripted
        </button>
        {prompt.isUnscripted && (
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-surface-500 dark:text-surface-400">Max Turns</span>
            <div className={`flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border ${ac.stepperBorder} ${ac.stepperBg}`}>
              <span data-testid={`max-turns-value-${index}`} className={`text-xs font-bold ${ac.stepperText} w-4 text-center select-none`}>
                {prompt.maxTurns ?? 5}
              </span>
              <div className="flex flex-col">
                <button
                  type="button"
                  onClick={() => onChange(index, { ...prompt, maxTurns: Math.min(20, (prompt.maxTurns ?? 5) + 1) })}
                  disabled={disabled || (prompt.maxTurns ?? 5) >= 20}
                  className={`p-0 leading-none ${ac.stepperBtn} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                  aria-label="Increase max turns"
                >
                  <ChevronUp className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={() => onChange(index, { ...prompt, maxTurns: Math.max(2, (prompt.maxTurns ?? 5) - 1) })}
                  disabled={disabled || (prompt.maxTurns ?? 5) <= 2}
                  className={`p-0 leading-none ${ac.stepperBtn} disabled:opacity-30 disabled:cursor-not-allowed transition-colors`}
                  aria-label="Decrease max turns"
                >
                  <ChevronDown className="w-3 h-3" />
                </button>
              </div>
            </div>
            <span className="text-[10px] text-surface-400 dark:text-surface-500">AI user simulator drives the conversation</span>
          </div>
        )}
      </div>}

      {/* Judge Criteria */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <label className={`font-f1 flex items-center gap-1.5 text-xs font-semibold ${ac.label} uppercase tracking-wide`}>
            <Scale className="w-3 h-3" />
            Judge Criteria
          </label>
          {canSuggest && !loadingSuggestions && (
            <button
              onClick={handleSuggest}
              disabled={disabled || loadingSuggestions}
              className="flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full
                border border-amber-300 dark:border-amber-700/60
                bg-amber-50 dark:bg-amber-950/40
                text-amber-700 dark:text-amber-300
                hover:bg-amber-100 dark:hover:bg-amber-900/50
                hover:border-amber-400 dark:hover:border-amber-600
                shadow-sm transition-colors
                disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Sparkles className="w-3 h-3" />
              AI Suggest
            </button>
          )}
        </div>

        {prompt.criteria.map((criterion, ci) => (
          <div key={ci} className="flex items-center gap-1.5">
            <input
              ref={ci === prompt.criteria.length - 1 ? newCriterionRef : undefined}
              type="text"
              value={criterion}
              onChange={(e) => updateCriterion(ci, e.target.value)}
              onKeyDown={(e) => handleCriterionKeyDown(e, ci)}
              disabled={disabled}
              placeholder="e.g., Q must include a numeric value"
              className={`flex-1 px-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600
                bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                placeholder:text-surface-400 dark:placeholder:text-surface-500
                focus:ring-2 ${ac.focus}
                transition-colors disabled:opacity-50 disabled:cursor-not-allowed`}
              aria-label={`Criterion ${ci + 1} for prompt ${index + 1}`}
            />
            {prompt.criteria.length > 1 && (
              <button
                onClick={() => removeCriterion(ci)}
                disabled={disabled}
                className="p-1 rounded text-surface-400 dark:text-surface-500 hover:text-danger-500 hover:bg-danger-50 dark:hover:bg-danger-950 transition-colors"
                aria-label={`Remove criterion ${ci + 1}`}
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
        ))}

        {/* Suggestion chips */}
        {loadingSuggestions && (
          <div className="flex items-center gap-1.5 text-xs text-surface-400 dark:text-surface-500 py-1">
            <Loader2 className="w-3 h-3 animate-spin" />
            Generating suggestions...
          </div>
        )}
        {suggestions.length > 0 && (
          <div className="flex flex-col gap-1.5 pt-1">
            {suggestions.map((s, si) => (
              <div
                key={si}
                className="flex items-start gap-1.5 text-xs text-left px-2.5 py-1.5 rounded-lg
                  border border-amber-200 dark:border-amber-800/60
                  bg-amber-50 dark:bg-amber-950/40
                  text-amber-700 dark:text-amber-300"
              >
                <button
                  onClick={() => applySuggestion(s)}
                  disabled={disabled}
                  className="flex items-start gap-1.5 flex-1 min-w-0 hover:text-amber-900 dark:hover:text-amber-200 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Plus className="w-3 h-3 flex-shrink-0 mt-0.5" />
                  <span className="text-left">{s}</span>
                </button>
                <button
                  onClick={() => setSuggestions(prev => prev.filter((_, i) => i !== si))}
                  className="p-0.5 flex-shrink-0 rounded text-amber-400 dark:text-amber-600 hover:text-amber-700 dark:hover:text-amber-300 hover:bg-amber-100 dark:hover:bg-amber-900/50 transition-colors"
                  aria-label="Dismiss suggestion"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        <button
          onClick={addCriterion}
          disabled={disabled}
          className={`flex items-center gap-1 text-xs ${ac.link} ${ac.linkHover}
            font-medium px-1 py-0.5 rounded transition-colors
            disabled:opacity-50 disabled:cursor-not-allowed`}
        >
          <Plus className="w-3 h-3" />
          Add Criterion
        </button>
      </div>

      {/* Validation hint */}
      {!hasCriteria && prompt.prompt.trim().length > 0 && (
        <p className="text-xs text-amber-600 dark:text-amber-400">Add at least one judge criterion to run this prompt</p>
      )}
    </div>
  );
}
