import { useState, useCallback, useEffect, useRef } from 'react';
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  MessageSquare,
  Brain,
  Wrench,
  ClipboardList,
  ChevronDown,
  ChevronRight,
  BarChart3,
  HelpCircle,
} from 'lucide-react';
import CriterionVerdictRow from './CriterionVerdictRow';
import { annotationKey } from '../hooks/useAnnotations';
import { useKeyboardShortcuts } from '../hooks/useKeyboardShortcuts';
import { runsAPI } from '../api/client';
import type { ScenarioResult, Annotation, HumanVerdict } from '../types';

interface ScenarioDetailPanelProps {
  runId: string;
  scenario: ScenarioResult;
  annotations: Map<string, Annotation>;
  isRunCompleted: boolean;
  onSaveAnnotation: (params: {
    testrailId: number;
    iteration: number;
    criterionIndex: number;
    humanVerdict: HumanVerdict;
    notes?: string;
  }) => Promise<Annotation | null>;
  onDeleteAnnotation: (testrailId: number, iteration: number, criterionIndex: number) => Promise<boolean>;
  savingKeys: Set<string>;
  errorKeys: Set<string>;
}

function StatusBadge({ status }: { status: string }): JSX.Element {
  if (status === 'passed') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-success-100 dark:bg-success-900/40 text-success-700 dark:text-success-400">
        <CheckCircle className="w-3.5 h-3.5" />
        Passed
      </span>
    );
  }
  if (status === 'failed') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-danger-100 dark:bg-danger-900/40 text-danger-700 dark:text-danger-400">
        <XCircle className="w-3.5 h-3.5" />
        Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-warning-100 dark:bg-warning-900/40 text-warning-700 dark:text-warning-400">
      <AlertTriangle className="w-3.5 h-3.5" />
      Needs Review
    </span>
  );
}

function CollapsibleSection({
  icon: Icon,
  title,
  iconColor,
  borderColor,
  bgColor,
  defaultOpen = false,
  children,
}: {
  icon: React.ElementType;
  title: string;
  iconColor: string;
  borderColor: string;
  bgColor: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
}): JSX.Element {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className={`rounded-lg border ${borderColor} overflow-hidden`}>
      <button
        onClick={() => setOpen(!open)}
        className={`w-full flex items-center gap-2 px-3 py-2 ${bgColor} transition-colors hover:opacity-80`}
      >
        {open ? (
          <ChevronDown className={`w-3.5 h-3.5 ${iconColor}`} />
        ) : (
          <ChevronRight className={`w-3.5 h-3.5 ${iconColor}`} />
        )}
        <Icon className={`w-3.5 h-3.5 ${iconColor}`} />
        <span className={`text-xs font-semibold uppercase tracking-wide ${iconColor}`}>
          {title}
        </span>
      </button>
      {open && children}
    </div>
  );
}

export default function ScenarioDetailPanel({
  runId,
  scenario,
  annotations,
  isRunCompleted,
  onSaveAnnotation,
  onDeleteAnnotation,
  savingKeys,
  errorKeys,
}: ScenarioDetailPanelProps): JSX.Element {
  const [focusedCriterionIndex, setFocusedCriterionIndex] = useState(0);

  const criteria = scenario.judge_criteria ?? [];
  const criteriaVerdicts = scenario.criteria_verdicts ?? [];
  const fallbackVerdict = scenario.status === 'passed' ? 'pass' : scenario.status === 'failed' ? 'fail' : 'needs_review';

  // Inline visualization: build iframe src when presentation_tool_calls exist
  const hasPresentationTools = (scenario.presentation_tool_calls?.length ?? 0) > 0;
  const widgetHtmlUrl = hasPresentationTools
    ? runsAPI.buildWidgetHtmlUrl(runId, scenario.testrail_id, scenario.iteration)
    : null;

  // postMessage-based iframe height — works across any origin (same-domain,
  // subdomain, or fully separate frontend/backend in production).
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [iframeHeight, setIframeHeight] = useState(300);

  useEffect(() => {
    setIframeHeight(300); // reset height whenever scenario/URL changes
    if (!widgetHtmlUrl) return;
    const handler = (event: MessageEvent): void => {
      if (
        event.data?.type === 'agentlens-widget-resize' &&
        typeof event.data.height === 'number' &&
        iframeRef.current &&
        event.source === iframeRef.current.contentWindow
      ) {
        setIframeHeight(event.data.height + 32);
      }
    };
    window.addEventListener('message', handler);
    return () => window.removeEventListener('message', handler);
  }, [widgetHtmlUrl]);

  const getAiVerdict = useCallback(
    (idx: number): string => criteriaVerdicts[idx] ?? fallbackVerdict,
    [criteriaVerdicts, fallbackVerdict]
  );

  /** Determine the override verdict based on the AI verdict. */
  const getOverrideVerdict = useCallback(
    (idx: number): HumanVerdict => {
      const ai = getAiVerdict(idx);
      if (ai === 'pass') return 'override_fail';
      return 'override_pass';
    },
    [getAiVerdict]
  );

  const handleAgree = useCallback(
    (idx: number) => {
      const ai = getAiVerdict(idx);
      // For needs_review, "agree" maps to override_pass (mark as pass)
      const verdict: HumanVerdict = ai === 'needs_review' ? 'override_pass' : 'agree';
      const existingAnn = annotations.get(annotationKey(scenario.testrail_id, scenario.iteration, idx));
      onSaveAnnotation({
        testrailId: scenario.testrail_id,
        iteration: scenario.iteration,
        criterionIndex: idx,
        humanVerdict: verdict,
        notes: existingAnn?.notes ?? undefined,
      });
    },
    [scenario, annotations, getAiVerdict, onSaveAnnotation]
  );

  const handleDisagree = useCallback(
    (idx: number) => {
      const ai = getAiVerdict(idx);
      // For needs_review, "disagree" maps to override_fail (mark as fail)
      const verdict: HumanVerdict = ai === 'needs_review' ? 'override_fail' : getOverrideVerdict(idx);
      const existingAnn = annotations.get(annotationKey(scenario.testrail_id, scenario.iteration, idx));
      onSaveAnnotation({
        testrailId: scenario.testrail_id,
        iteration: scenario.iteration,
        criterionIndex: idx,
        humanVerdict: verdict,
        notes: existingAnn?.notes ?? undefined,
      });
    },
    [scenario, annotations, getAiVerdict, getOverrideVerdict, onSaveAnnotation]
  );

  const handleCritiqueSave = useCallback(
    (idx: number, critique: string) => {
      const key = annotationKey(scenario.testrail_id, scenario.iteration, idx);
      const existing = annotations.get(key);
      if (!existing) return;
      onSaveAnnotation({
        testrailId: scenario.testrail_id,
        iteration: scenario.iteration,
        criterionIndex: idx,
        humanVerdict: existing.human_verdict,
        notes: critique || undefined,
      });
    },
    [scenario, annotations, onSaveAnnotation]
  );

  const handleDelete = useCallback(
    (idx: number) => {
      onDeleteAnnotation(scenario.testrail_id, scenario.iteration, idx);
    },
    [scenario, onDeleteAnnotation]
  );

  // Keyboard shortcuts
  useKeyboardShortcuts({
    enabled: isRunCompleted && criteria.length > 0,
    criteriaCount: criteria.length,
    focusedCriterionIndex,
    onFocusCriterion: setFocusedCriterionIndex,
    onAgree: handleAgree,
    onDisagree: handleDisagree,
    onEscape: () => {},
  });

  return (
    <div className="flex flex-col h-full">
      {/* Scenario header */}
      <div className="px-5 py-4 border-b border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 flex-shrink-0">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h3 className="text-base font-semibold text-surface-900 dark:text-surface-100 truncate">
              {scenario.scenario_name}
            </h3>
            <p className="text-xs text-surface-500 dark:text-surface-400 mt-0.5">
              C{scenario.testrail_id}
              {scenario.iteration > 1 && ` \u00B7 Iteration ${scenario.iteration}`}
              {scenario.duration_ms && ` \u00B7 ${(scenario.duration_ms / 1000).toFixed(1)}s`}
              {scenario.turn_count && scenario.turn_count > 1 && ` \u00B7 ${scenario.turn_count} turns`}
            </p>
          </div>
          <StatusBadge status={scenario.status} />
        </div>
      </div>

      {/* Scrollable content */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {/* Prompt */}
        {scenario.prompt && (
          <CollapsibleSection
            icon={HelpCircle}
            title="Prompt"
            iconColor="text-primary-600 dark:text-primary-400"
            borderColor="border-primary-200 dark:border-primary-800/60"
            bgColor="bg-primary-50/60 dark:bg-primary-950/30"
            defaultOpen={true}
          >
            <div className="px-3 py-2.5 bg-white dark:bg-surface-900/60 max-h-64 overflow-y-auto">
              <p className="text-sm text-surface-800 dark:text-surface-200 whitespace-pre-wrap leading-relaxed">
                {scenario.prompt}
              </p>
            </div>
          </CollapsibleSection>
        )}

        {/* Agent Response */}
        {scenario.agent_response && (
          <CollapsibleSection
            icon={MessageSquare}
            title="Agent Response"
            iconColor="text-surface-500 dark:text-surface-400"
            borderColor="border-surface-200 dark:border-surface-700"
            bgColor="bg-surface-50 dark:bg-surface-800/50"
          >
            <div className="px-3 py-2.5 bg-white dark:bg-surface-900/60 max-h-48 overflow-y-auto">
              <p className="text-sm text-surface-800 dark:text-surface-200 whitespace-pre-wrap leading-relaxed">
                {scenario.agent_response}
              </p>
            </div>
          </CollapsibleSection>
        )}

        {/* Inline visualization rendering */}
        {widgetHtmlUrl && (
          <CollapsibleSection
            icon={BarChart3}
            title={`Visualization (${scenario.presentation_tool_calls?.length ?? 0})`}
            iconColor="text-primary-600 dark:text-primary-400"
            borderColor="border-primary-200 dark:border-primary-800/60"
            bgColor="bg-primary-50/60 dark:bg-primary-950/30"
            defaultOpen={true}
          >
            <div className="bg-white dark:bg-surface-900/60">
              <iframe
                ref={iframeRef}
                src={widgetHtmlUrl}
                title="Visualization"
                className="w-full border-0 transition-[height] duration-150"
                style={{ height: `${iframeHeight}px` }}
                sandbox="allow-scripts"
              />
            </div>
          </CollapsibleSection>
        )}

        {/* Tools Called */}
        {scenario.tool_calls && scenario.tool_calls.length > 0 && (
          <CollapsibleSection
            icon={Wrench}
            title={`Tools Called (${scenario.tool_calls.length})`}
            iconColor="text-surface-500 dark:text-surface-400"
            borderColor="border-surface-200 dark:border-surface-700"
            bgColor="bg-surface-50 dark:bg-surface-800/50"
          >
            <div className="px-3 py-2.5 bg-white dark:bg-surface-900/60 flex flex-wrap gap-1.5">
              {scenario.tool_calls.map((tool, idx) => (
                <span
                  key={idx}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium
                    bg-primary-50 dark:bg-primary-950/40 text-primary-700 dark:text-primary-300
                    border border-primary-200/60 dark:border-primary-800/60"
                >
                  {tool}
                </span>
              ))}
            </div>
          </CollapsibleSection>
        )}

        {/* Criteria — THE MAIN ANNOTATION AREA */}
        <div>
          <div className="flex items-center gap-2 mb-2">
            <ClipboardList className="w-4 h-4 text-primary-500 dark:text-primary-400" />
            <h4 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              Criteria ({criteria.length})
            </h4>
          </div>

          {criteria.length === 0 ? (
            <p className="text-xs text-surface-500 dark:text-surface-400 italic py-3 px-3
              bg-surface-50 dark:bg-surface-800/50 rounded-lg">
              Per-criterion annotation not available &mdash; judge reasoning could not
              be parsed into individual criteria.
            </p>
          ) : (
            <div className="space-y-1">
              {criteria.map((criterion, idx) => {
                const key = annotationKey(scenario.testrail_id, scenario.iteration, idx);
                const aiVerdict = getAiVerdict(idx);
                const ann = annotations.get(key) ?? null;

                return (
                  <CriterionVerdictRow
                    key={key}
                    criterionIndex={idx}
                    criterionText={criterion}
                    aiVerdict={aiVerdict}
                    annotation={ann}
                    isRunCompleted={isRunCompleted}
                    isFocused={focusedCriterionIndex === idx}
                    isSaving={savingKeys.has(key)}
                    hasError={errorKeys.has(key)}
                    onAgree={() => handleAgree(idx)}
                    onDisagree={() => handleDisagree(idx)}
                    onDelete={() => handleDelete(idx)}
                    onCritiqueSave={(critique) => handleCritiqueSave(idx, critique)}
                    onFocus={() => setFocusedCriterionIndex(idx)}
                  />
                );
              })}
            </div>
          )}
        </div>

        {/* Judge Reasoning */}
        {scenario.judge_reasoning && (
          <CollapsibleSection
            icon={Brain}
            title="Judge Reasoning"
            iconColor="text-warning-600 dark:text-warning-400"
            borderColor="border-warning-200 dark:border-warning-800/60"
            bgColor="bg-warning-50/60 dark:bg-warning-950/30"
          >
            <div className="px-3 py-2.5 bg-warning-50/30 dark:bg-warning-950/15 max-h-48 overflow-y-auto">
              <p className="text-sm text-warning-800 dark:text-warning-300 whitespace-pre-wrap leading-relaxed">
                {scenario.judge_reasoning}
              </p>
            </div>
          </CollapsibleSection>
        )}
      </div>
    </div>
  );
}
