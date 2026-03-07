import { useState, useCallback, useEffect, useRef } from 'react';
import { Plus, ListPlus } from 'lucide-react';
import InlinePromptEditor from './InlinePromptEditor';
import GroundTruthUpload, { GroundTruthConfig } from './GroundTruthUpload';
import type { InlinePromptData } from '../types';

const SESSION_KEY = 'qagent_inline_prompts';

function createEmptyPrompt(): InlinePromptData {
  return {
    id: crypto.randomUUID(),
    prompt: '',
    criteria: [''],
    attachmentId: null,
    attachmentName: null,
  };
}

export interface InlineRunPayload {
  prompts: InlinePromptData[];
  groundTruthConfig: GroundTruthConfig | null;
}

interface InlinePromptComposerProps {
  onPromptsChange: (prompts: InlinePromptData[]) => void;
  onGroundTruthChange: (config: GroundTruthConfig | null) => void;
  disabled?: boolean;
}

export default function InlinePromptComposer({
  onPromptsChange,
  onGroundTruthChange,
  disabled = false,
}: InlinePromptComposerProps): JSX.Element {
  const [prompts, setPrompts] = useState<InlinePromptData[]>(() => {
    const saved = sessionStorage.getItem(SESSION_KEY);
    if (saved) {
      try {
        const parsed = JSON.parse(saved) as InlinePromptData[];
        if (Array.isArray(parsed) && parsed.some(p => p.prompt?.trim())) return parsed;
      } catch { /* start fresh */ }
    }
    return [];
  });
  const [showBulkAdd, setShowBulkAdd] = useState(false);
  const [bulkText, setBulkText] = useState('');
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Debounced save to sessionStorage
  useEffect(() => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(prompts));
    }, 500);
    return () => { if (saveTimer.current) clearTimeout(saveTimer.current); };
  }, [prompts]);

  // Notify parent on change
  useEffect(() => {
    onPromptsChange(prompts);
  }, [prompts, onPromptsChange]);

  const handlePromptChange = useCallback((index: number, data: InlinePromptData): void => {
    setPrompts(prev => {
      const updated = [...prev];
      updated[index] = data;
      return updated;
    });
  }, []);

  const addPrompt = (): void => {
    if (prompts.length >= 50) return;
    setShowBulkAdd(false);
    setPrompts(prev => [...prev, createEmptyPrompt()]);
  };

  const removePrompt = (index: number): void => {
    setPrompts(prev => prev.filter((_, i) => i !== index));
  };

  const handleBulkAdd = (): void => {
    const lines = bulkText
      .split('\n')
      .map(l => l.trim())
      .filter(l => l.length > 0);

    if (lines.length === 0) return;

    const capped = lines.slice(0, 50 - prompts.length);
    const newPrompts = capped.map(line => ({
      ...createEmptyPrompt(),
      prompt: line,
    }));

    setPrompts(prev => [...prev, ...newPrompts]);
    setBulkText('');
    setShowBulkAdd(false);
  };

  const bulkLineCount = bulkText.split('\n').filter(l => l.trim().length > 0).length;
  const remaining = 50 - prompts.length;

  return (
    <div className="space-y-3 h-full flex flex-col">
      {/* Actions bar — always visible at top */}
      <div className="flex-shrink-0 flex items-center gap-2 pb-1 border-b border-surface-100">
        <button
          onClick={addPrompt}
          disabled={disabled || prompts.length >= 50}
          className={`flex items-center gap-1.5 text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors
            disabled:opacity-40 disabled:cursor-not-allowed
            ${!showBulkAdd
              ? 'text-primary-600 hover:text-primary-700 hover:bg-primary-50'
              : 'text-surface-500 hover:text-surface-700 hover:bg-surface-50'
            }`}
        >
          <Plus className="w-3.5 h-3.5" />
          Add Prompt
        </button>

        <button
          onClick={() => setShowBulkAdd(!showBulkAdd)}
          disabled={disabled || prompts.length >= 50}
          className={`flex items-center gap-1.5 text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors
            disabled:opacity-40 disabled:cursor-not-allowed
            ${showBulkAdd
              ? 'text-primary-600 hover:text-primary-700 hover:bg-primary-50'
              : 'text-surface-500 hover:text-surface-700 hover:bg-surface-50'
            }`}
        >
          <ListPlus className="w-3.5 h-3.5" />
          Bulk Add
        </button>

        <span className="ml-auto text-xs text-surface-400">
          {prompts.length}/50 prompts
        </span>
      </div>

      {/* Bulk Add panel */}
      {showBulkAdd && (
        <div className="flex-shrink-0 bg-surface-50 rounded-xl border border-surface-200 p-3 space-y-2 animate-fade-in">
          <p className="text-xs font-medium text-surface-600">Paste prompts (one per line):</p>
          <textarea
            value={bulkText}
            onChange={(e) => setBulkText(e.target.value)}
            rows={5}
            className="w-full px-3 py-2 text-sm rounded-lg border border-surface-200
              bg-white focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
              transition-colors resize-y"
            placeholder={"What is Apple's stock price?\nSummarize the Q4 earnings call\nCompare revenue growth YoY"}
          />
          <div className="flex items-center justify-between">
            <span className="text-xs text-surface-500">
              {bulkLineCount > 0
                ? `${Math.min(bulkLineCount, remaining)} prompt${Math.min(bulkLineCount, remaining) !== 1 ? 's' : ''} will be added`
                : 'No prompts detected'}
              {bulkLineCount > remaining && ` (${bulkLineCount - remaining} over limit, will be trimmed)`}
            </span>
            <div className="flex items-center gap-2">
              <button
                onClick={() => { setShowBulkAdd(false); setBulkText(''); }}
                className="text-xs text-surface-500 hover:text-surface-700 px-2 py-1 rounded
                  hover:bg-surface-100 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleBulkAdd}
                disabled={bulkLineCount === 0}
                className="btn-primary text-xs !px-3 !py-1"
              >
                Add {Math.min(bulkLineCount, remaining)} Prompt{Math.min(bulkLineCount, remaining) !== 1 ? 's' : ''}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Prompt cards + Ground Truth — only when prompts exist and bulk add is closed */}
      {prompts.length > 0 && !showBulkAdd && (
        <div className="flex-1 overflow-y-auto scrollbar-thin space-y-3 pr-1">
          {prompts.map((prompt, i) => (
            <InlinePromptEditor
              key={prompt.id}
              prompt={prompt}
              index={i}
              onChange={handlePromptChange}
              onRemove={removePrompt}
              showRemove
              disabled={disabled}
            />
          ))}

          <GroundTruthUpload
            visible
            defaultExpanded={false}
            onGroundTruthChange={onGroundTruthChange}
          />
        </div>
      )}
    </div>
  );
}
