import { useEffect, useRef, useCallback } from 'react';
import { X, Settings2 } from 'lucide-react';
import { useConfigPanel } from '../contexts/ConfigPanelContext';
import { useChat } from '../contexts/ChatContext';
import ConfigForm, { type ConfigFormData } from './ConfigForm';

interface ConfigSlideOverProps {
  onConfigChange: (config: ConfigFormData) => void;
}

export default function ConfigSlideOver({ onConfigChange }: ConfigSlideOverProps) {
  const { config: chatConfig } = useChat();
  const { isOpen, close } = useConfigPanel();
  const panelRef = useRef<HTMLDivElement>(null);

  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (e.key === 'Escape' && isOpen) close();
  }, [isOpen, close]);

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);

  return (
    <>
      {/* Backdrop */}
      <div
        data-testid="config-backdrop"
        className={`fixed inset-0 bg-black/25 z-40 transition-opacity duration-300 ${
          isOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
        onClick={close}
      />

      {/* Panel */}
      <div
        ref={panelRef}
        data-testid="config-panel"
        data-open={isOpen}
        className={`
          fixed top-0 right-0 h-full w-[480px] max-w-[90vw] z-50
          bg-white/95 dark:bg-surface-900/95 backdrop-blur-xl shadow-soft-xl
          flex flex-col
          transition-transform duration-300 ease-out
          ${isOpen ? 'translate-x-0' : 'translate-x-full'}
        `}
      >
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-primary-600 to-indigo-600 dark:from-surface-800 dark:to-surface-800 dark:border-b dark:border-surface-700 flex items-center gap-3 flex-shrink-0">
          <Settings2 className="w-5 h-5 text-white/80 dark:text-surface-400" />
          <h2 className="font-f1 text-base font-semibold text-white dark:text-surface-100 flex-1">Configuration</h2>
          <button
            onClick={close}
            data-testid="config-close"
            aria-label="Close configuration panel"
            className="p-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/15 dark:text-surface-500 dark:hover:text-surface-200 dark:hover:bg-surface-700 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body — ConfigForm stays mounted */}
        <div className="flex-1 overflow-y-auto scrollbar-thin px-6 py-5">
          <ConfigForm onConfigChange={onConfigChange} externalParallelWorkers={chatConfig?.parallel_workers} />
        </div>
      </div>
    </>
  );
}
