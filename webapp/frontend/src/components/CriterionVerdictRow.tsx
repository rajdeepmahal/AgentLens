import { useState } from 'react';
import { Pencil, PencilLine, Check } from 'lucide-react';
import AnnotationPopover from './AnnotationPopover';
import type { Annotation } from '../types';

interface CriterionVerdictRowProps {
  runId: string;
  testrailId: number;
  iteration: number;
  criterionIndex: number;
  criterionText: string;
  aiVerdict: string;
  annotation: Annotation | null;
  isRunCompleted: boolean;
  annotationEnabled: boolean;
  onAnnotationChange: (annotation: Annotation | null) => void;
}

function AiVerdictBadge({
  verdict,
  strikethrough,
}: {
  verdict: string;
  strikethrough: boolean;
}): JSX.Element {
  const baseClasses = strikethrough ? 'line-through opacity-50' : '';
  if (verdict === 'pass') {
    return <span className={`badge badge-success text-xs ${baseClasses}`}>Pass</span>;
  }
  if (verdict === 'fail') {
    return <span className={`badge badge-danger text-xs ${baseClasses}`}>Fail</span>;
  }
  return <span className={`badge badge-warning text-xs ${baseClasses}`}>Needs Review</span>;
}

function HumanVerdictBadge({ verdict }: { verdict: string }): JSX.Element {
  if (verdict === 'override_pass') {
    return <span className="badge badge-success text-xs">Pass (Human)</span>;
  }
  if (verdict === 'override_fail') {
    return <span className="badge badge-danger text-xs">Fail (Human)</span>;
  }
  return null as unknown as JSX.Element;
}

export default function CriterionVerdictRow({
  runId,
  testrailId,
  iteration,
  criterionIndex,
  criterionText,
  aiVerdict,
  annotation,
  isRunCompleted,
  annotationEnabled,
  onAnnotationChange,
}: CriterionVerdictRowProps): JSX.Element {
  const [popoverOpen, setPopoverOpen] = useState(false);

  const isOverride =
    annotation?.human_verdict === 'override_pass' ||
    annotation?.human_verdict === 'override_fail';
  const isAgree = annotation?.human_verdict === 'agree';

  const handleSave = (saved: Annotation): void => {
    onAnnotationChange(saved);
    setPopoverOpen(false);
  };

  const handleDelete = (): void => {
    onAnnotationChange(null);
    setPopoverOpen(false);
  };

  return (
    <div
      className={`flex items-start gap-3 px-3 py-2.5 rounded-lg transition-colors
        ${isOverride ? 'border-l-2 border-primary-400 dark:border-primary-500 bg-primary-50/30 dark:bg-primary-950/20' : ''}
        ${!isOverride ? 'hover:bg-surface-50 dark:hover:bg-surface-800/50' : ''}`}
    >
      {/* Verdict badges */}
      <div className="flex items-center gap-1.5 flex-shrink-0 pt-0.5">
        <AiVerdictBadge verdict={aiVerdict} strikethrough={isOverride} />
        {isOverride && annotation && <HumanVerdictBadge verdict={annotation.human_verdict} />}
        {isAgree && (
          <span className="inline-flex items-center gap-1 text-xs text-surface-500 dark:text-surface-400 bg-surface-100 dark:bg-surface-800 rounded px-1.5 py-0.5">
            <Check className="w-3 h-3" />
            Verified
          </span>
        )}
      </div>

      {/* Criterion text */}
      <p className="flex-1 text-sm text-surface-700 dark:text-surface-300 min-w-0">
        {criterionText}
      </p>

      {/* Annotation button */}
      {annotationEnabled && isRunCompleted && (
        <div className="relative flex-shrink-0">
          <button
            onClick={() => setPopoverOpen(!popoverOpen)}
            className={`p-1.5 rounded-lg transition-colors
              ${
                annotation
                  ? 'text-primary-500 dark:text-primary-400 hover:bg-primary-50 dark:hover:bg-primary-950'
                  : 'text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-700'
              }`}
            title={annotation ? 'Edit annotation' : 'Add annotation'}
          >
            {annotation ? (
              <PencilLine className="w-3.5 h-3.5" />
            ) : (
              <Pencil className="w-3.5 h-3.5" />
            )}
          </button>

          {popoverOpen && (
            <AnnotationPopover
              runId={runId}
              testrailId={testrailId}
              iteration={iteration}
              criterionIndex={criterionIndex}
              criterionText={criterionText}
              aiVerdict={aiVerdict}
              existingAnnotation={annotation}
              onSave={handleSave}
              onDelete={handleDelete}
              onClose={() => setPopoverOpen(false)}
            />
          )}
        </div>
      )}
    </div>
  );
}
