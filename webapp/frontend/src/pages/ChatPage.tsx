import { useState, useCallback } from 'react';
import { Upload, PenLine, Play } from 'lucide-react';
import ChatFeed from '../components/ChatFeed';
import ChatInput from '../components/ChatInput';
import InlinePromptComposer from '../components/InlinePromptComposer';
import ConfigSlideOver from '../components/ConfigSlideOver';
import { useChat } from '../contexts/ChatContext';
import type { InlinePromptData } from '../types';
import type { GroundTruthConfig } from '../components/GroundTruthUpload';

type InputMode = 'upload' | 'inline';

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
    config,
  } = useChat();

  const [inputMode, setInputMode] = useState<InputMode>(() => {
    return (sessionStorage.getItem('qagent_input_mode') as InputMode) || 'upload';
  });
  const [inlinePrompts, setInlinePrompts] = useState<InlinePromptData[]>([]);
  const [inlineGroundTruth, setInlineGroundTruth] = useState<GroundTruthConfig | null>(null);

  const handleModeSwitch = (mode: InputMode): void => {
    setInputMode(mode);
    sessionStorage.setItem('qagent_input_mode', mode);
  };

  const handleInlinePromptsChange = useCallback((prompts: InlinePromptData[]): void => {
    setInlinePrompts(prompts);
  }, []);

  const handleRunInline = (): void => {
    const validPrompts = inlinePrompts.filter(
      p => p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
    );
    if (validPrompts.length === 0) return;
    handleInlineRun(validPrompts, inlineGroundTruth);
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
        isRunActive={isRunActive}
      />

      {/* Mode toggle + input area */}
      <div className="border-t border-surface-300 dark:border-surface-600 bg-white dark:bg-surface-900 shadow-[0_-2px_8px_rgba(0,0,0,0.06)] dark:shadow-[0_-2px_8px_rgba(0,0,0,0.2)]">
        {/* Mode tabs */}
        <div className="max-w-5xl mx-auto px-4 pt-2 pb-0 flex items-center gap-3">
          <div className="flex items-center gap-1 bg-surface-100/60 dark:bg-surface-800/60 rounded-lg p-0.5">
            <button
              onClick={() => handleModeSwitch('upload')}
              disabled={isRunActive}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all
                ${inputMode === 'upload'
                  ? 'bg-white dark:bg-surface-700 text-primary-700 dark:text-primary-300 shadow-sm'
                  : 'text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100'
                } disabled:opacity-50`}
            >
              <Upload className="w-3.5 h-3.5" />
              Upload File
            </button>
            <button
              onClick={() => handleModeSwitch('inline')}
              disabled={isRunActive}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all
                ${inputMode === 'inline'
                  ? 'bg-white dark:bg-surface-700 text-primary-700 dark:text-primary-300 shadow-sm'
                  : 'text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100'
                } disabled:opacity-50`}
            >
              <PenLine className="w-3.5 h-3.5" />
              Write Prompts
            </button>
          </div>

          {/* Run button for inline mode */}
          {inputMode === 'inline' && (
            <button
              onClick={handleRunInline}
              disabled={isRunActive || !inlineReady}
              title="Run prompts"
              className="ml-auto p-2.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <Play className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* Input content */}
        {inputMode === 'upload' ? (
          <div className="min-h-[72px]">
            <ChatInput
              onSendFile={handleSendFile}
              disabled={isRunActive}
            />
          </div>
        ) : (
          <div className="max-h-[65vh] flex flex-col">
            <div className="max-w-5xl mx-auto px-4 py-3 flex-1 min-h-0 flex flex-col w-full">
              <InlinePromptComposer
                onPromptsChange={handleInlinePromptsChange}
                onGroundTruthChange={setInlineGroundTruth}
                disabled={isRunActive}
                llmModel={config?.llm_model}
                llmApiKey={config?.llm_api_key}
              />
            </div>
          </div>
        )}
      </div>

      <ConfigSlideOver onConfigChange={handleConfigChange} />
    </div>
  );
}
