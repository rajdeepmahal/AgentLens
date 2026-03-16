import { useState, useCallback, useEffect, useRef } from 'react';
import { X, Play } from 'lucide-react';
import ChatFeed from '../components/ChatFeed';
import ChatInput from '../components/ChatInput';
import InlinePromptComposer from '../components/InlinePromptComposer';
import ConfigSlideOver from '../components/ConfigSlideOver';
import Tooltip from '../components/Tooltip';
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
    removeMessage,
    config,
    evaluationMode,
    setEvaluationMode,
    hasGroundTruth,
  } = useChat();

  const [inputMode, setInputMode] = useState<InputMode>(() => {
    return (sessionStorage.getItem('qagent_input_mode') as InputMode) || 'upload';
  });
  const [inlinePrompts, setInlinePrompts] = useState<InlinePromptData[]>([]);
  const [inlineGroundTruth, setInlineGroundTruth] = useState<GroundTruthConfig | null>(null);

  const gtAvailable = hasGroundTruth || !!(inlineGroundTruth?.datasetFileIds?.length);
  const [gtHint, setGtHint] = useState(false);
  const gtHintTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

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
        onRemoveMessage={removeMessage}
        isRunActive={isRunActive}
      />

      {/* Evaluation mode bar — visible once user has scenarios loaded */}
      {(messages.length > 0 || inputMode === 'inline') && (
        <div className="border-t border-surface-200 dark:border-surface-700 bg-surface-50/50 dark:bg-surface-800/50 animate-fade-in">
          <div className="max-w-5xl mx-auto px-4 py-2 flex items-center gap-2">
            <span className="text-xs font-medium text-surface-400 dark:text-surface-500">Verify with:</span>
            <Tooltip text="AI reviews the agent's response against your judge criteria for relevance, completeness, and faithfulness">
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
            </Tooltip>
            <Tooltip text={gtAvailable
              ? 'Extracts factual claims from the agent\'s response and verifies each one against your uploaded data files.'
              : 'Upload ground truth files in the Factual Grounding section above to enable this mode.'}>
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
            </Tooltip>
            {gtHint && (
              <span className="text-xs text-amber-600 dark:text-amber-400 animate-fade-in">
                Add ground truth files in the Factual Grounding section above
              </span>
            )}
          </div>
        </div>
      )}

      {/* Input area */}
      <div className="border-t border-surface-300 dark:border-surface-600 bg-white dark:bg-surface-900 shadow-[0_-2px_8px_rgba(0,0,0,0.06)] dark:shadow-[0_-2px_8px_rgba(0,0,0,0.2)]">
        {inputMode === 'upload' ? (
          <div className="min-h-[72px]">
            <ChatInput
              onSendFile={handleSendFile}
              onSwitchToInline={() => handleModeSwitch('inline')}
              disabled={isRunActive}
            />
          </div>
        ) : (
          <div className="max-h-[65vh] flex flex-col">
            <div className="max-w-5xl mx-auto px-4 py-3 flex-1 min-h-0 flex flex-col w-full">
              {/* Inline toolbar */}
              <div className="flex items-center gap-2 mb-3">
                <span className="font-f1-wide text-xs font-bold text-surface-800 dark:text-surface-100" style={{ transform: 'scaleY(1.2)', transformOrigin: 'center', display: 'inline-block' }}>Write Prompts</span>
                <button
                  onClick={handleRunInline}
                  disabled={isRunActive || !inlineReady}
                  title="Run prompts"
                  className="ml-auto p-2.5 rounded-lg bg-primary-600 hover:bg-primary-700 text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <Play className="w-5 h-5" />
                </button>
                <button
                  onClick={() => handleModeSwitch('upload')}
                  disabled={isRunActive}
                  title="Close"
                  className="p-2 rounded-lg transition-all
                    text-surface-400 dark:text-surface-500
                    hover:text-surface-700 dark:hover:text-surface-200
                    hover:bg-surface-100 dark:hover:bg-surface-800
                    disabled:opacity-50"
                >
                  <X className="w-4.5 h-4.5" />
                </button>
              </div>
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
