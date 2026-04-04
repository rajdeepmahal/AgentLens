import { useState, useCallback, useEffect, useRef } from 'react';
import { Plus, LayoutTemplate } from 'lucide-react';
import InlinePromptEditor from './InlinePromptEditor';
import AgentTemplateModal from './AgentTemplateModal';
import GroundTruthUpload, { GroundTruthConfig } from './GroundTruthUpload';
import { attachmentsAPI } from '../api/client';
import type { AgentTemplate } from '../data/agentTemplates';
import type { InlinePromptData } from '../types';

const SESSION_KEY = 'qagent_inline_prompts';

function createEmptyPrompt(): InlinePromptData {
  return {
    id: crypto.randomUUID(),
    prompt: '',
    criteria: [''],
    expectedTool: '',
    attachmentId: null,
    attachmentName: null,
    attachmentIds: [],
    attachmentNames: [],
  };
}

export interface InlineRunPayload {
  prompts: InlinePromptData[];
  groundTruthConfig: GroundTruthConfig | null;
}

interface OrgContext {
  organization_name?: string;
  symbol?: string;
  exchange?: string;
}

interface InlinePromptComposerProps {
  onPromptsChange: (prompts: InlinePromptData[]) => void;
  onGroundTruthChange: (config: GroundTruthConfig | null) => void;
  disabled?: boolean;
  llmModel?: string;
  llmApiKey?: string;
  endpointMode?: 'chats' | 'conversation';
  storageKey?: string;
  showAgentTemplate?: boolean;
  orgContext?: OrgContext;
  accentColor?: 'primary' | 'warning' | 'teal';
}

export default function InlinePromptComposer({
  onPromptsChange,
  onGroundTruthChange,
  disabled = false,
  llmModel,
  llmApiKey,
  endpointMode,
  storageKey,
  showAgentTemplate = false,
  orgContext,
  accentColor,
}: InlinePromptComposerProps): JSX.Element {
  // endpointMode is passed through to the parent via callbacks for MVP;
  // no internal behavior change needed.
  void endpointMode;
  const activeKey = storageKey ?? SESSION_KEY;
  const [prompts, setPrompts] = useState<InlinePromptData[]>(() => {
    const saved = sessionStorage.getItem(activeKey);
    if (saved) {
      try {
        const parsed = JSON.parse(saved) as InlinePromptData[];
        if (Array.isArray(parsed) && parsed.some(p => p.prompt?.trim())) {
          // Preserve attachments — they persist in sessionStorage for the
          // browser session lifetime, matching the backend upload lifecycle.
          return parsed.map(p => ({
            ...p,
            attachmentIds: p.attachmentIds ?? [],
            attachmentNames: p.attachmentNames ?? [],
          }));
        }
      } catch { /* start fresh */ }
    }
    return [createEmptyPrompt()];
  });
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const promptsRef = useRef(prompts);
  promptsRef.current = prompts;
  const activeKeyRef = useRef(activeKey);
  activeKeyRef.current = activeKey;

  // Debounced save to sessionStorage
  useEffect(() => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      try {
        sessionStorage.setItem(activeKey, JSON.stringify(prompts));
      } catch {
        // Quota exceeded — silently ignore, prompts live in React state
      }
    }, 500);
    return () => { if (saveTimer.current) clearTimeout(saveTimer.current); };
  }, [prompts, activeKey]);

  // Flush save on unmount so prompts aren't lost when the modal closes
  useEffect(() => {
    return () => {
      try {
        sessionStorage.setItem(activeKeyRef.current, JSON.stringify(promptsRef.current));
      } catch { /* ignore */ }
    };
  }, []);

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
    if (prompts.length >= 100) return;
    setPrompts(prev => [...prev, createEmptyPrompt()]);
  };

  const removePrompt = (index: number): void => {
    setPrompts(prev => {
      const removed = prev[index];
      // Clean up uploaded attachments from server
      if (removed?.attachmentIds?.length) {
        for (const id of removed.attachmentIds) {
          attachmentsAPI.delete(id).catch(() => {});
        }
      }
      return prev.filter((_, i) => i !== index);
    });
  };

  const [bulkTemplateModalOpen, setBulkTemplateModalOpen] = useState(false);

  const handleBulkTemplateSelect = (templates: AgentTemplate[]): void => {
    const newPrompts: InlinePromptData[] = templates.map(t => ({
      id: crypto.randomUUID(),
      prompt: t.prompt,
      criteria: [''],
      expectedTool: '',
      attachmentId: null,
      attachmentName: null,
      attachmentIds: [],
      attachmentNames: [],
      promptLocked: true,
    }));
    setPrompts(prev => {
      // Remove empty prompts before appending
      const nonEmpty = prev.filter(p => p.prompt.trim().length > 0);
      return [...nonEmpty, ...newPrompts];
    });
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      {/* Bulk template modal */}
      {bulkTemplateModalOpen && (
        <AgentTemplateModal
          onSelect={() => {}}
          onSelectMultiple={handleBulkTemplateSelect}
          onClose={() => setBulkTemplateModalOpen(false)}
        />
      )}

      {/* Actions bar */}
      {(() => {
        const allLocked = prompts.length > 0 && prompts.every(p => p.promptLocked);

        if (showAgentTemplate) {
          return (
            <div className="flex-shrink-0 flex items-center gap-2 py-2">
              {!allLocked && (
                <>
                  <button
                    onClick={addPrompt}
                    disabled={disabled}
                    className="flex items-center gap-1.5 text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors
                      disabled:opacity-40 disabled:cursor-not-allowed
                      text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Add Agent
                  </button>
                  <button
                    onClick={() => setBulkTemplateModalOpen(true)}
                    disabled={disabled}
                    className="flex items-center gap-1.5 text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors
                      disabled:opacity-40 disabled:cursor-not-allowed
                      text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950"
                  >
                    <LayoutTemplate className="w-3.5 h-3.5" />
                    Load Templates
                  </button>
                </>
              )}
              {prompts.length > 1 && (
                <span className="ml-auto flex items-center gap-2 text-xs pr-2">
                  <span className="text-surface-500 dark:text-surface-400">
                    {prompts.filter(p => p.selected !== false).length}/{prompts.length} selected
                  </span>
                  <button type="button" onClick={() => prompts.forEach((p, i) => handlePromptChange(i, { ...p, selected: true }))} disabled={disabled} className="font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 transition-colors disabled:opacity-50">Select All</button>
                  <span className="text-surface-300 dark:text-surface-600">|</span>
                  <button type="button" onClick={() => prompts.forEach((p, i) => handlePromptChange(i, { ...p, selected: false }))} disabled={disabled} className="font-medium text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300 transition-colors disabled:opacity-50">Clear</button>
                </span>
              )}
            </div>
          );
        }

        return (
          <div className="flex-shrink-0 flex items-center gap-2 py-2">
            {!allLocked && (
              <button
                onClick={addPrompt}
                disabled={disabled || prompts.length >= 100}
                className="flex items-center gap-1.5 text-sm font-medium px-2.5 py-1.5 rounded-lg transition-colors
                  disabled:opacity-40 disabled:cursor-not-allowed
                  text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Prompt
              </button>
            )}

            <div className={`${allLocked ? '' : 'ml-auto'} flex items-center gap-3 pr-2`}>
              {prompts.length > 1 && (
                <span className="flex items-center gap-2 text-xs">
                  <span className="text-surface-500 dark:text-surface-400">
                    {prompts.filter(p => p.selected !== false).length}/{prompts.length} selected
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      const updated = prompts.map(p => ({ ...p, selected: true }));
                      updated.forEach((p, i) => handlePromptChange(i, p));
                    }}
                    disabled={disabled}
                    className="text-xs font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 transition-colors disabled:opacity-50"
                  >
                    Select All
                  </button>
                  <span className="text-surface-300 dark:text-surface-600">|</span>
                  <button
                    type="button"
                    onClick={() => {
                      const updated = prompts.map(p => ({ ...p, selected: false }));
                      updated.forEach((p, i) => handlePromptChange(i, p));
                    }}
                    disabled={disabled}
                    className="text-xs font-medium text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300 transition-colors disabled:opacity-50"
                  >
                    Clear
                  </button>
                </span>
              )}
              <span className="text-xs font-medium text-amber-600 dark:text-amber-400">
                {prompts.length}/100 prompts
              </span>
            </div>
          </div>
        );
      })()}

      {/* Scrollable prompt cards + Ground Truth */}
      {prompts.length > 0 && (
        <div className="overflow-y-auto overflow-x-hidden space-y-3 scrollbar-thin">
          {prompts.map((prompt, i) => (
            <InlinePromptEditor
              key={prompt.id}
              prompt={prompt}
              index={i}
              onChange={handlePromptChange}
              onRemove={removePrompt}
              showRemove={showAgentTemplate || prompts.length > 1}
              disabled={disabled}
              llmModel={llmModel}
              llmApiKey={llmApiKey}
              showAgentTemplate={showAgentTemplate}
              orgContext={orgContext}
              accentColor={accentColor}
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
