import { useState, useRef, useEffect } from 'react';
import {
  ThumbsUp,
  ThumbsDown,
  CheckCircle2,
  XCircle,
  Loader2,
  Trash2,
  AlertCircle,
  MessageSquarePlus,
  MessageSquareText,
} from 'lucide-react';
import type { Annotation } from '../types';

interface CriterionVerdictRowProps {
  criterionIndex: number;
  criterionText: string;
  aiVerdict: string;
  annotation: Annotation | null;
  isRunCompleted: boolean;
  isFocused: boolean;
  isSaving: boolean;
  hasError: boolean;
  onAgree: () => void;
  onDisagree: () => void;
  onDelete: () => void;
  onCritiqueSave: (critique: string) => void;
  onFocus: () => void;
}

function AiVerdictBadge({
  verdict,
  strikethrough,
}: {
  verdict: string;
  strikethrough: boolean;
}): JSX.Element {
  const baseClasses = strikethrough ? 'line-through opacity-40' : '';
  if (verdict === 'pass') {
    return <span className={`badge badge-success text-2xs ${baseClasses}`}>Pass</span>;
  }
  if (verdict === 'fail') {
    return <span className={`badge badge-danger text-2xs ${baseClasses}`}>Fail</span>;
  }
  return <span className={`badge badge-warning text-2xs ${baseClasses}`}>Review</span>;
}

function HumanVerdictBadge({ verdict }: { verdict: string }): JSX.Element | null {
  if (verdict === 'override_pass') {
    return (
      <span className="inline-flex items-center gap-1 badge badge-success text-2xs">
        <CheckCircle2 className="w-2.5 h-2.5" />
        Pass
      </span>
    );
  }
  if (verdict === 'override_fail') {
    return (
      <span className="inline-flex items-center gap-1 badge badge-danger text-2xs">
        <XCircle className="w-2.5 h-2.5" />
        Fail
      </span>
    );
  }
  // agree — no extra badge needed; row background signals it
  return null;
}

export default function CriterionVerdictRow({
  criterionText,
  aiVerdict,
  annotation,
  isRunCompleted,
  isFocused,
  isSaving,
  hasError,
  onAgree,
  onDisagree,
  onDelete,
  onCritiqueSave,
  onFocus,
}: CriterionVerdictRowProps): JSX.Element {
  const [localCritique, setLocalCritique] = useState(annotation?.notes ?? '');
  const [critiqueOpen, setCritiqueOpen] = useState(Boolean(annotation?.notes));
  const rowRef = useRef<HTMLDivElement>(null);
  const critiqueRef = useRef<HTMLTextAreaElement>(null);

  const isDisagree =
    annotation?.human_verdict === 'override_pass' ||
    annotation?.human_verdict === 'override_fail';
  const isAgree = annotation?.human_verdict === 'agree';
  const hasAnnotation = annotation !== null;

  // Sync local critique when annotation changes (e.g. after save or on mount)
  useEffect(() => {
    setLocalCritique(annotation?.notes ?? '');
    if (annotation?.notes) setCritiqueOpen(true);
  }, [annotation?.notes]);

  // Auto-focus critique textarea when it opens
  useEffect(() => {
    if (critiqueOpen && critiqueRef.current) {
      critiqueRef.current.focus();
    }
  }, [critiqueOpen]);

  // Scroll into view when focused via keyboard
  useEffect(() => {
    if (isFocused && rowRef.current) {
      rowRef.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [isFocused]);

  const handleCritiqueBlur = (): void => {
    const trimmed = localCritique.trim();
    if (hasAnnotation && trimmed !== (annotation?.notes ?? '').trim()) {
      onCritiqueSave(trimmed);
    }
  };

  const handleCritiqueKeyDown = (e: React.KeyboardEvent): void => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      handleCritiqueBlur();
      setCritiqueOpen(false);
    }
  };

  const handleDisagree = (): void => {
    onDisagree();
    setCritiqueOpen(true); // always prompt for a critique when disagreeing
  };

  // Determine button labels based on AI verdict
  // For needs_review: no AI verdict to agree/disagree with — use Pass/Fail directly
  const isReview = aiVerdict === 'needs_review';

  const agreeLabel = isReview ? 'Pass' : 'Agree';
  const agreeTitle = isReview ? 'Mark as Pass' : `Agree with AI: ${aiVerdict}`;
  const disagreeLabel = isReview ? 'Fail' : 'Disagree';
  const disagreeTitle = isReview
    ? 'Mark as Fail'
    : aiVerdict === 'pass'
    ? 'Disagree — mark as Fail'
    : 'Disagree — mark as Pass';

  // Active states
  const agreeActive =
    isAgree || (isReview && annotation?.human_verdict === 'override_pass');
  const disagreeActive =
    isDisagree && !(isReview && annotation?.human_verdict === 'override_pass');

  // Disagree button color: flipping pass→fail is red; flipping fail→pass is green; review→fail is red
  const disagreeIsFlipToPass = aiVerdict === 'fail' || (isReview && false);
  const disagreeColorActive = disagreeIsFlipToPass
    ? 'bg-success-100 dark:bg-success-900/50 text-success-700 dark:text-success-300 border-success-300 dark:border-success-700 cursor-default'
    : 'bg-danger-100 dark:bg-danger-900/50 text-danger-700 dark:text-danger-300 border-danger-300 dark:border-danger-700 cursor-default';
  const disagreeColorIdle = disagreeIsFlipToPass
    ? 'bg-success-50 dark:bg-success-950/30 text-success-600 dark:text-success-400 border-success-200 dark:border-success-800 hover:bg-success-100 dark:hover:bg-success-900/50 hover:border-success-300 dark:hover:border-success-700'
    : 'bg-danger-50 dark:bg-danger-950/30 text-danger-600 dark:text-danger-400 border-danger-200 dark:border-danger-800 hover:bg-danger-100 dark:hover:bg-danger-900/50 hover:border-danger-300 dark:hover:border-danger-700';

  return (
    <div
      ref={rowRef}
      onClick={onFocus}
      className={`rounded-lg transition-all duration-150
        ${isFocused ? 'ring-2 ring-primary-400/40 dark:ring-primary-500/30' : ''}
        ${hasError
          ? 'bg-danger-50/50 dark:bg-danger-950/20'
          : isDisagree
          ? 'border-l-2 border-warning-400 dark:border-warning-500 bg-warning-50/20 dark:bg-warning-950/15'
          : isAgree
          ? 'border-l-2 border-success-300 dark:border-success-700 bg-success-50/10 dark:bg-success-950/10'
          : 'hover:bg-surface-50 dark:hover:bg-surface-800/30'
        }`}
    >
      {/* Main row */}
      <div className="flex items-center gap-2.5 px-3 py-2">
        {/* Verdict badges */}
        <div className="flex items-center gap-1 flex-shrink-0">
          <AiVerdictBadge verdict={aiVerdict} strikethrough={isDisagree} />
          {isDisagree && annotation && <HumanVerdictBadge verdict={annotation.human_verdict} />}
        </div>

        {/* Criterion text */}
        <p className="flex-1 text-sm text-surface-700 dark:text-surface-300 min-w-0 leading-snug">
          {criterionText}
        </p>

        {/* Action buttons */}
        {isRunCompleted && (
          <div className="flex items-center gap-1 flex-shrink-0">
            {/* Agree / Pass button */}
            <button
              onClick={(e) => { e.stopPropagation(); onAgree(); }}
              disabled={isSaving || agreeActive}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all border shadow-sm
                ${agreeActive
                  ? 'bg-success-100 dark:bg-success-900/50 text-success-700 dark:text-success-300 border-success-300 dark:border-success-700 cursor-default'
                  : 'bg-success-50 dark:bg-success-950/30 text-success-600 dark:text-success-400 border-success-200 dark:border-success-800 hover:bg-success-100 dark:hover:bg-success-900/50 hover:border-success-300 dark:hover:border-success-700'
                }
                disabled:opacity-50 disabled:cursor-not-allowed`}
              title={agreeTitle}
            >
              {isSaving && !disagreeActive ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <ThumbsUp className="w-3.5 h-3.5" />
              )}
              {agreeLabel}
            </button>

            {/* Disagree / Fail button */}
            <button
              onClick={(e) => { e.stopPropagation(); handleDisagree(); }}
              disabled={isSaving || disagreeActive}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all border shadow-sm
                ${disagreeActive ? disagreeColorActive : disagreeColorIdle}
                disabled:opacity-50 disabled:cursor-not-allowed`}
              title={disagreeTitle}
            >
              {isSaving && disagreeActive ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <ThumbsDown className="w-3.5 h-3.5" />
              )}
              {disagreeLabel}
            </button>

            {/* Critique toggle — only when annotated */}
            {hasAnnotation && (
              <button
                onClick={(e) => { e.stopPropagation(); setCritiqueOpen((v) => !v); }}
                className={`p-1 rounded-md transition-colors
                  ${annotation?.notes
                    ? 'text-primary-500 dark:text-primary-400'
                    : 'text-surface-300 dark:text-surface-600 hover:text-surface-500 dark:hover:text-surface-400'
                  }
                  hover:bg-surface-100 dark:hover:bg-surface-700`}
                title="Toggle critique"
              >
                {annotation?.notes ? (
                  <MessageSquareText className="w-3.5 h-3.5" />
                ) : (
                  <MessageSquarePlus className="w-3.5 h-3.5" />
                )}
              </button>
            )}

            {/* Delete annotation */}
            {hasAnnotation && (
              <button
                onClick={(e) => { e.stopPropagation(); onDelete(); }}
                disabled={isSaving}
                className="p-1 rounded-md text-surface-300 dark:text-surface-600
                  hover:text-danger-500 dark:hover:text-danger-400
                  hover:bg-danger-50 dark:hover:bg-danger-950/40
                  transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                title="Remove annotation"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            )}

            {/* Error indicator */}
            {hasError && (
              <AlertCircle className="w-3.5 h-3.5 text-danger-500 dark:text-danger-400 animate-pulse" />
            )}
          </div>
        )}
      </div>

      {/* Critique area — auto-opens on Disagree, toggleable otherwise */}
      {critiqueOpen && hasAnnotation && (
        <div className="px-3 pb-2.5 pt-0 animate-fade-in">
          <div className="flex items-start gap-2 border-t border-surface-100 dark:border-surface-800 pt-2">
            <textarea
              ref={critiqueRef}
              value={localCritique}
              onChange={(e) => setLocalCritique(e.target.value.slice(0, 2000))}
              onBlur={handleCritiqueBlur}
              onKeyDown={handleCritiqueKeyDown}
              placeholder={
                isDisagree
                  ? 'Explain why you disagree with the AI verdict... (Cmd+Enter to close)'
                  : 'Add your critique or notes... (Cmd+Enter to close)'
              }
              rows={2}
              className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-surface-200 dark:border-surface-600
                bg-white dark:bg-surface-900/60 text-surface-800 dark:text-surface-200
                placeholder:text-surface-400 dark:placeholder:text-surface-500
                focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
                transition-colors resize-none"
            />
            <span className="text-2xs text-surface-400 dark:text-surface-500 pt-1.5 flex-shrink-0">
              {localCritique.length}/2k
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
