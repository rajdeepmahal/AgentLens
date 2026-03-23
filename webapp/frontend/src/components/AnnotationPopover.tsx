import { useState, useEffect, useRef, useCallback } from 'react';
import { X, Trash2, Loader2 } from 'lucide-react';
import { annotationsAPI } from '../api/client';
import type { Annotation, HumanVerdict } from '../types';

const ANNOTATOR_NAME_KEY = 'agentlens_annotator_name';

interface AnnotationPopoverProps {
  runId: string;
  testrailId: number;
  iteration: number;
  criterionIndex: number;
  criterionText: string;
  aiVerdict: string;
  existingAnnotation: Annotation | null;
  onSave: (annotation: Annotation) => void;
  onDelete: (annotationId: string) => void;
  onClose: () => void;
}

function VerdictBadge({ verdict }: { verdict: string }): JSX.Element {
  if (verdict === 'pass') {
    return <span className="badge badge-success text-xs">Pass</span>;
  }
  if (verdict === 'fail') {
    return <span className="badge badge-danger text-xs">Fail</span>;
  }
  return <span className="badge badge-warning text-xs">Needs Review</span>;
}

export default function AnnotationPopover({
  runId,
  testrailId,
  iteration,
  criterionIndex,
  criterionText,
  aiVerdict,
  existingAnnotation,
  onSave,
  onDelete,
  onClose,
}: AnnotationPopoverProps): JSX.Element {
  const [humanVerdict, setHumanVerdict] = useState<HumanVerdict>(
    existingAnnotation?.human_verdict ?? 'agree'
  );
  const [notes, setNotes] = useState(existingAnnotation?.notes ?? '');
  const [annotatorName, setAnnotatorName] = useState(() => {
    if (existingAnnotation?.annotator_name) return existingAnnotation.annotator_name;
    try {
      return localStorage.getItem(ANNOTATOR_NAME_KEY) || '';
    } catch {
      return '';
    }
  });
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  // Close on Escape key
  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    },
    [onClose]
  );

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);

  // Close on click outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent): void => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    // Delay attaching so the opening click doesn't immediately close
    const timer = setTimeout(() => {
      document.addEventListener('mousedown', handleClickOutside);
    }, 0);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [onClose]);

  const handleSave = async (): Promise<void> => {
    if (!annotatorName.trim()) {
      setError('Annotator name is required.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const trimmedName = annotatorName.trim();
      const result = await annotationsAPI.create(runId, {
        testrail_id: testrailId,
        iteration,
        criterion_index: criterionIndex,
        human_verdict: humanVerdict,
        notes: notes.trim() || undefined,
        annotator_name: trimmedName,
      });
      // Persist annotator name
      try {
        localStorage.setItem(ANNOTATOR_NAME_KEY, trimmedName);
      } catch {
        /* graceful degradation */
      }
      onSave(result);
    } catch {
      setError('Failed to save annotation. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (): Promise<void> => {
    if (!existingAnnotation) return;
    if (!confirm('Remove this annotation? The criterion will revert to the AI verdict only.')) return;
    setDeleting(true);
    setError(null);
    try {
      await annotationsAPI.delete(runId, existingAnnotation.id);
      onDelete(existingAnnotation.id);
    } catch {
      setError('Failed to remove annotation. Please try again.');
    } finally {
      setDeleting(false);
    }
  };

  const radioOptions: { value: HumanVerdict; label: string }[] = [
    { value: 'agree', label: 'Agree' },
    { value: 'override_pass', label: 'Override to Pass' },
    { value: 'override_fail', label: 'Override to Fail' },
  ];

  return (
    <div
      ref={popoverRef}
      className="absolute right-0 top-full mt-2 z-50 w-80
        bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl
        border border-surface-200/60 dark:border-surface-700/60
        shadow-soft-lg animate-scale-in"
    >
      <div className="p-4 space-y-4">
        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1">
              Annotate Criterion
            </p>
            <p className="text-sm text-surface-700 dark:text-surface-300 line-clamp-2">
              {criterionText}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-surface-400 dark:text-surface-500
              hover:text-surface-600 dark:hover:text-surface-300
              hover:bg-surface-100 dark:hover:bg-surface-700 transition-colors flex-shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* AI Verdict (read-only) */}
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
            AI Verdict
          </p>
          <VerdictBadge verdict={aiVerdict} />
        </div>

        {/* Human Verdict Radio */}
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
            Your Verdict
          </p>
          <div className="space-y-1.5">
            {radioOptions.map((opt) => (
              <label
                key={opt.value}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-lg cursor-pointer transition-colors
                  ${
                    humanVerdict === opt.value
                      ? 'bg-primary-50 dark:bg-primary-950/50 border border-primary-300 dark:border-primary-700'
                      : 'border border-transparent hover:bg-surface-50 dark:hover:bg-surface-700/50'
                  }`}
              >
                <input
                  type="radio"
                  name="human_verdict"
                  value={opt.value}
                  checked={humanVerdict === opt.value}
                  onChange={() => setHumanVerdict(opt.value)}
                  className="w-3.5 h-3.5 text-primary-600 border-surface-300 dark:border-surface-600 focus:ring-primary-500"
                />
                <span
                  className={`text-sm font-medium ${
                    humanVerdict === opt.value
                      ? 'text-primary-700 dark:text-primary-300'
                      : 'text-surface-600 dark:text-surface-400'
                  }`}
                >
                  {opt.label}
                </span>
              </label>
            ))}
          </div>
        </div>

        {/* Notes */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400">
              Notes <span className="normal-case font-normal">(optional)</span>
            </p>
            <span className="text-2xs text-surface-400 dark:text-surface-500">
              {notes.length}/2000
            </span>
          </div>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value.slice(0, 2000))}
            placeholder="Add context for this annotation..."
            rows={3}
            className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600
              bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
              placeholder:text-surface-400 dark:placeholder:text-surface-500
              focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
              transition-colors resize-none"
          />
        </div>

        {/* Annotator Name */}
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
            Your Name
          </p>
          <input
            type="text"
            value={annotatorName}
            onChange={(e) => setAnnotatorName(e.target.value.slice(0, 100))}
            placeholder="Enter your name"
            className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600
              bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
              placeholder:text-surface-400 dark:placeholder:text-surface-500
              focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
              transition-colors"
          />
        </div>

        {/* Error */}
        {error && (
          <p className="text-xs text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950/50 rounded-lg px-3 py-2">
            {error}
          </p>
        )}

        {/* Actions */}
        <div className="flex items-center justify-between pt-1">
          <div>
            {existingAnnotation && (
              <button
                onClick={handleDelete}
                disabled={deleting || saving}
                className="flex items-center gap-1 text-xs font-medium text-danger-500 dark:text-danger-400
                  hover:text-danger-700 dark:hover:text-danger-300
                  disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {deleting ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <Trash2 className="w-3 h-3" />
                )}
                Remove
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              disabled={saving}
              className="btn-ghost text-xs px-3 py-1.5"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving || !annotatorName.trim()}
              className="btn-primary text-xs px-4 py-1.5"
            >
              {saving ? (
                <>
                  <Loader2 className="w-3 h-3 animate-spin" />
                  Saving...
                </>
              ) : (
                'Save'
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
