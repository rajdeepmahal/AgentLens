import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { X, LayoutTemplate, Check } from 'lucide-react';
import {
  AGENT_TEMPLATES,
  AGENT_TEMPLATE_CATEGORIES,
  type AgentTemplate,
  type AgentTemplateCategory,
} from '../data/agentTemplates';

interface AgentTemplateModalProps {
  onSelect: (template: AgentTemplate) => void;
  onSelectMultiple?: (templates: AgentTemplate[]) => void;
  onClose: () => void;
}

export default function AgentTemplateModal({ onSelect, onSelectMultiple, onClose }: AgentTemplateModalProps): JSX.Element {
  const [activeCategory, setActiveCategory] = useState<AgentTemplateCategory | 'All'>('All');
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  const multiMode = !!onSelectMultiple;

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

  const toggleTemplate = (id: string): void => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const selectAll = (): void => {
    setSelectedIds(new Set(filtered.map(t => t.id)));
  };

  const clearAll = (): void => {
    setSelectedIds(new Set());
  };

  const handleLoadSelected = (): void => {
    if (!onSelectMultiple || selectedIds.size === 0) return;
    const selected = AGENT_TEMPLATES.filter(t => selectedIds.has(t.id));
    onSelectMultiple(selected);
    onClose();
  };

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
      <div className="relative z-10 w-full max-w-3xl max-h-[80vh] flex flex-col rounded-2xl border border-primary-200 dark:border-primary-800 bg-white dark:bg-surface-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3 border-b border-primary-200 dark:border-primary-800 rounded-t-2xl">
          <div className="flex items-center gap-2">
            <LayoutTemplate className="w-4 h-4 text-primary-600 dark:text-primary-400" />
            <h2 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              Agent Templates
            </h2>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              {multiMode ? 'Select templates to load' : 'Select a template to fill your prompt'}
            </span>
          </div>
          <div className="flex items-center gap-3">
            {multiMode && selectedIds.size > 0 && (
              <span className="text-xs text-surface-500 dark:text-surface-400">
                {selectedIds.size} selected
              </span>
            )}
            {multiMode && (
              <button
                onClick={handleLoadSelected}
                disabled={selectedIds.size === 0}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-primary-600 hover:bg-primary-700 text-white shadow-md shadow-primary-300/30 dark:shadow-primary-900/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <LayoutTemplate className="w-3.5 h-3.5" />
                Load
              </button>
            )}
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
              aria-label="Close template picker"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Category tabs + select controls */}
        <div className="flex flex-wrap items-center gap-2 px-5 py-3 border-b border-primary-200 dark:border-primary-800">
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
          {multiMode && (
            <span className="ml-auto flex items-center gap-2 text-xs">
              <button
                onClick={selectAll}
                className="font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 transition-colors"
              >
                Select All
              </button>
              <span className="text-surface-300 dark:text-surface-600">|</span>
              <button
                onClick={clearAll}
                className="font-medium text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300 transition-colors"
              >
                Clear
              </button>
            </span>
          )}
        </div>

        {/* Template grid */}
        <div className="flex-1 overflow-y-auto p-5 rounded-b-2xl">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {filtered.map((template) => {
              const isSelected = selectedIds.has(template.id);
              return (
                <button
                  key={template.id}
                  data-testid={`template-card-${template.id}`}
                  onClick={() => multiMode ? toggleTemplate(template.id) : onSelect(template)}
                  className={`text-left p-4 rounded-xl border transition-colors group relative
                    ${multiMode && isSelected
                      ? 'border-primary-400 dark:border-primary-500 bg-primary-50/60 dark:bg-primary-950/40'
                      : 'border-surface-200 dark:border-surface-700 bg-surface-50/60 dark:bg-surface-800/60 hover:border-primary-400 dark:hover:border-primary-500 hover:bg-primary-50/60 dark:hover:bg-primary-950/40'
                    }`}
                >
                  {multiMode && (
                    <div className={`absolute top-3 right-3 w-5 h-5 rounded-md border flex items-center justify-center transition-colors
                      ${isSelected
                        ? 'bg-primary-600 border-primary-600 text-white'
                        : 'border-surface-300 dark:border-surface-600 bg-white dark:bg-surface-900'
                      }`}>
                      {isSelected && <Check className="w-3.5 h-3.5" />}
                    </div>
                  )}
                  <div className="flex items-start justify-between gap-2 mb-1.5 pr-6">
                    <span className={`text-sm font-semibold leading-normal ${
                      isSelected
                        ? 'text-primary-700 dark:text-primary-300'
                        : 'text-surface-900 dark:text-surface-100 group-hover:text-primary-700 dark:group-hover:text-primary-300'
                    }`}>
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
              );
            })}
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
