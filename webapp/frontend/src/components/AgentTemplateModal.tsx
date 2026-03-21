import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { X, LayoutTemplate } from 'lucide-react';
import {
  AGENT_TEMPLATES,
  AGENT_TEMPLATE_CATEGORIES,
  type AgentTemplate,
  type AgentTemplateCategory,
} from '../data/agentTemplates';

interface AgentTemplateModalProps {
  onSelect: (template: AgentTemplate) => void;
  onClose: () => void;
}

export default function AgentTemplateModal({ onSelect, onClose }: AgentTemplateModalProps): JSX.Element {
  const [activeCategory, setActiveCategory] = useState<AgentTemplateCategory | 'All'>('All');

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const filtered =
    activeCategory === 'All'
      ? AGENT_TEMPLATES
      : AGENT_TEMPLATES.filter((t) => t.category === activeCategory);

  const tabs: (AgentTemplateCategory | 'All')[] = ['All', ...AGENT_TEMPLATE_CATEGORIES];

  return createPortal(
    <div
      className="fixed inset-0 z-[55] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Agent Template picker"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal panel */}
      <div className="relative z-10 w-full max-w-3xl max-h-[80vh] flex flex-col rounded-2xl border border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-surface-200 dark:border-surface-700 rounded-t-2xl">
          <div className="flex items-center gap-2">
            <LayoutTemplate className="w-4 h-4 text-primary-600 dark:text-primary-400" />
            <h2 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              Agent Templates
            </h2>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              Select a template to fill your prompt
            </span>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
            aria-label="Close template picker"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Category tabs */}
        <div className="flex flex-wrap gap-2 px-5 py-3 border-b border-surface-200 dark:border-surface-700">
          {tabs.map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveCategory(tab)}
              className={`px-4 py-1.5 text-xs font-bold rounded-full transition-colors whitespace-nowrap
                ${activeCategory === tab
                  ? 'bg-primary-600 dark:bg-primary-500 text-white'
                  : 'bg-surface-100 dark:bg-surface-700 text-surface-700 dark:text-surface-200 hover:bg-surface-200 dark:hover:bg-surface-600 hover:text-surface-900 dark:hover:text-white'
                }`}
            >
              {tab}
            </button>
          ))}
        </div>

        {/* Template grid */}
        <div className="flex-1 overflow-y-auto p-5 rounded-b-2xl">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {filtered.map((template) => (
              <button
                key={template.id}
                onClick={() => onSelect(template)}
                className="text-left p-4 rounded-xl border border-surface-200 dark:border-surface-700
                  bg-surface-50/60 dark:bg-surface-800/60
                  hover:border-primary-400 dark:hover:border-primary-500
                  hover:bg-primary-50/60 dark:hover:bg-primary-950/40
                  transition-colors group"
              >
                <div className="flex items-start justify-between gap-2 mb-1.5">
                  <span className="text-sm font-semibold text-surface-900 dark:text-surface-100 group-hover:text-primary-700 dark:group-hover:text-primary-300 leading-normal">
                    {template.title}
                  </span>
                  <span className="flex-shrink-0 mt-0.5 text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-surface-100 dark:bg-surface-700 text-surface-500 dark:text-surface-400">
                    {template.category}
                  </span>
                </div>
                <p className="text-xs text-surface-500 dark:text-surface-400 leading-relaxed line-clamp-2">
                  {template.description}
                </p>
              </button>
            ))}
          </div>

          {filtered.length === 0 && (
            <p className="text-sm text-center text-surface-400 dark:text-surface-500 py-10">
              No templates in this category.
            </p>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
