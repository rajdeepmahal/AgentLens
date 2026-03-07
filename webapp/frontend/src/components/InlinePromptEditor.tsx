import { useRef, useEffect } from 'react';
import { X, Plus } from 'lucide-react';
import type { InlinePromptData } from '../types';

interface InlinePromptEditorProps {
  prompt: InlinePromptData;
  index: number;
  onChange: (index: number, data: InlinePromptData) => void;
  onRemove?: (index: number) => void;
  showRemove?: boolean;
  disabled?: boolean;
}

export default function InlinePromptEditor({
  prompt,
  index,
  onChange,
  onRemove,
  showRemove = false,
  disabled = false,
}: InlinePromptEditorProps): JSX.Element {
  const newCriterionRef = useRef<HTMLInputElement>(null);

  const updatePrompt = (text: string): void => {
    onChange(index, { ...prompt, prompt: text });
  };

  const updateCriterion = (criterionIndex: number, text: string): void => {
    const updated = [...prompt.criteria];
    updated[criterionIndex] = text;
    onChange(index, { ...prompt, criteria: updated });
  };

  const addCriterion = (): void => {
    onChange(index, { ...prompt, criteria: [...prompt.criteria, ''] });
    // Focus will be handled by useEffect
  };

  const removeCriterion = (criterionIndex: number): void => {
    const updated = prompt.criteria.filter((_, i) => i !== criterionIndex);
    onChange(index, { ...prompt, criteria: updated });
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
    <div className="bg-white/85 backdrop-blur-sm rounded-xl border border-surface-200/60 shadow-soft p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-surface-500 uppercase tracking-wide">
          Prompt {index + 1}
        </span>
        {showRemove && onRemove && (
          <button
            onClick={() => onRemove(index)}
            disabled={disabled}
            className="p-1 rounded text-surface-400 hover:text-danger-500 hover:bg-danger-50 transition-colors"
            aria-label={`Remove prompt ${index + 1}`}
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {/* Prompt text area */}
      <textarea
        value={prompt.prompt}
        onChange={(e) => updatePrompt(e.target.value)}
        disabled={disabled}
        placeholder="Type your prompt here..."
        rows={3}
        className={`w-full px-3 py-2 text-sm rounded-lg border bg-surface-50/50 resize-y
          focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors
          ${promptError ? 'border-danger-300' : 'border-surface-200'}
          disabled:opacity-50 disabled:cursor-not-allowed`}
        aria-label={`Prompt ${index + 1} text`}
      />
      {promptError && (
        <p className="text-xs text-danger-500">Prompt exceeds 10,000 characters</p>
      )}

      {/* Judge Criteria */}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-surface-600">Judge Criteria</label>
        {prompt.criteria.map((criterion, ci) => (
          <div key={ci} className="flex items-center gap-1.5">
            <input
              ref={ci === prompt.criteria.length - 1 ? newCriterionRef : undefined}
              type="text"
              value={criterion}
              onChange={(e) => updateCriterion(ci, e.target.value)}
              onKeyDown={(e) => handleCriterionKeyDown(e, ci)}
              disabled={disabled}
              placeholder="e.g., Response must include a numeric value"
              className="flex-1 px-2.5 py-1.5 text-sm rounded-lg border border-surface-200
                bg-surface-50/50 focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
                transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              aria-label={`Criterion ${ci + 1} for prompt ${index + 1}`}
            />
            {prompt.criteria.length > 1 && (
              <button
                onClick={() => removeCriterion(ci)}
                disabled={disabled}
                className="p-1 rounded text-surface-400 hover:text-danger-500 hover:bg-danger-50 transition-colors"
                aria-label={`Remove criterion ${ci + 1}`}
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
        ))}
        <button
          onClick={addCriterion}
          disabled={disabled}
          className="flex items-center gap-1 text-xs text-primary-600 hover:text-primary-700
            font-medium px-1 py-0.5 rounded hover:bg-primary-50 transition-colors
            disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Plus className="w-3 h-3" />
          Add Criterion
        </button>
      </div>

      {/* Validation hint */}
      {!hasCriteria && prompt.prompt.trim().length > 0 && (
        <p className="text-xs text-amber-600">Add at least one judge criterion to run this prompt</p>
      )}
    </div>
  );
}
