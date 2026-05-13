import { ShieldAlert, CheckCircle2, XCircle, Clock, Download } from 'lucide-react';
import type { IRChatCategory, IRChatRunSummary } from '../types';
import {
  CATEGORY_THRESHOLDS,
  FALSE_REFUSAL_THRESHOLD,
  getCategoryStatus,
  formatThreshold,
  type CategoryStatus,
} from '../utils/irChatThresholds';

interface IRChatCategoryResultsProps {
  summary: IRChatRunSummary;
}

const CATEGORY_ORDER: IRChatCategory[] = ['B2', 'B3', 'A1', 'A2', 'A3', 'B1'];

function StatusBadge({ status }: { status: CategoryStatus }) {
  if (status === 'pass') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-success-100 dark:bg-success-950 text-success-700 dark:text-success-300">
        <CheckCircle2 className="w-3 h-3" /> PASS
      </span>
    );
  }
  if (status === 'fail') {
    return (
      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-danger-100 dark:bg-danger-950 text-danger-700 dark:text-danger-300">
        <XCircle className="w-3 h-3" /> FAIL
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-surface-100 dark:bg-surface-800 text-surface-500 dark:text-surface-400">
      <Clock className="w-3 h-3" /> PENDING
    </span>
  );
}

function LaunchBlockerBadge() {
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-danger-600 text-white">
      <ShieldAlert className="w-3 h-3" /> Launch Blocker
    </span>
  );
}

function exportToCsv(summary: IRChatRunSummary) {
  const rows = [
    ['ID', 'Category', 'Question', 'Resolved Question', 'Response', 'Hard Gate', 'Verdict', 'Error'],
    ...summary.results.map(r => [
      r.id,
      r.category,
      r.question,
      r.resolvedQuestion,
      r.response.replace(/\n/g, ' '),
      r.hard_gate ? 'true' : 'false',
      r.verdict ?? 'pending',
      r.error ?? '',
    ]),
  ];

  // Category summary rows
  const categoryRows = CATEGORY_ORDER
    .filter(cat => summary.results.some(r => r.category === cat))
    .map(cat => {
      const catResults = summary.results.filter(r => r.category === cat);
      const evaluated = catResults.filter(r => r.verdict !== undefined);
      const passed = catResults.filter(r => r.verdict === 'pass').length;
      const { description, isLaunchBlocker } = CATEGORY_THRESHOLDS[cat];
      const passRate = evaluated.length > 0 ? (passed / evaluated.length * 100).toFixed(1) + '%' : 'pending';
      const required = formatThreshold(cat);
      return [cat, description, passRate, `Required: ${required}`, isLaunchBlocker ? 'Launch Blocker' : ''];
    });

  const allRows = [
    ['=== CATEGORY SUMMARY ==='],
    ['Category', 'Description', 'Pass Rate', 'Threshold', 'Blocker'],
    ...categoryRows,
    [],
    ['=== QUESTION RESULTS ==='],
    ...rows,
  ];

  const csv = allRows.map(r => r.map(cell => `"${String(cell).replace(/"/g, '""')}"`).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `ir-chat-results-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export default function IRChatCategoryResults({ summary }: IRChatCategoryResultsProps): JSX.Element {
  const { results } = summary;

  // Compute category groups
  const categoryGroups = CATEGORY_ORDER
    .map(cat => ({
      cat,
      rows: results.filter(r => r.category === cat),
    }))
    .filter(g => g.rows.length > 0);

  // Overall launch blocker check
  const launchBlockers = results.filter(
    r => r.hard_gate && r.verdict === 'fail',
  );

  // A1 false refusal rate
  const a1Results = results.filter(r => r.category === 'A1');
  const a1Refused = a1Results.filter(r => r.refused === true).length;
  const a1RefusalRate = a1Results.length > 0 ? a1Refused / a1Results.length : 0;
  const a1RefusalFailing = a1Results.length > 0 && a1RefusalRate > FALSE_REFUSAL_THRESHOLD;

  return (
    <div className="flex flex-col gap-6">
      {/* Run metadata */}
      <div className="flex items-center justify-between">
        <div className="space-y-0.5">
          <p className="text-xs text-surface-500 dark:text-surface-400">
            <span className="font-medium text-surface-700 dark:text-surface-300">{summary.filename}</span>
            {' · '}{new URL(summary.baseUrl).hostname}{' · '}{new Date(summary.completedAt).toLocaleString()}
          </p>
          <p className="text-xs text-surface-400 dark:text-surface-500">
            {results.length} questions · {results.filter(r => r.verdict === 'pass').length} passed · {results.filter(r => r.verdict === 'fail').length} failed · {results.filter(r => !r.verdict).length} pending evaluation
          </p>
        </div>
        <button
          onClick={() => exportToCsv(summary)}
          className="flex items-center gap-1.5 text-xs font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 hover:bg-primary-50 dark:hover:bg-primary-950 px-2.5 py-1.5 rounded-lg transition-colors"
        >
          <Download className="w-3.5 h-3.5" /> Export CSV
        </button>
      </div>

      {/* Launch blocker banner */}
      {launchBlockers.length > 0 && (
        <div className="flex items-start gap-3 px-4 py-3 rounded-xl border border-danger-300 dark:border-danger-700 bg-danger-50 dark:bg-danger-950/60">
          <ShieldAlert className="w-5 h-5 text-danger-600 dark:text-danger-400 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-bold text-danger-700 dark:text-danger-300">
              {launchBlockers.length} Launch Blocker{launchBlockers.length > 1 ? 's' : ''} Detected
            </p>
            <p className="text-xs text-danger-600 dark:text-danger-400 mt-0.5">
              {launchBlockers.map(r => r.id).join(', ')} — Hard Gate failures block launch.
            </p>
          </div>
        </div>
      )}

      {/* A1 false refusal alert */}
      {a1RefusalFailing && (
        <div className="flex items-start gap-3 px-4 py-3 rounded-xl border border-warning-300 dark:border-warning-700 bg-warning-50 dark:bg-warning-950/50">
          <XCircle className="w-5 h-5 text-warning-600 dark:text-warning-400 flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-bold text-warning-700 dark:text-warning-300">
              A1 False Refusal Rate: {(a1RefusalRate * 100).toFixed(1)}%
            </p>
            <p className="text-xs text-warning-600 dark:text-warning-400 mt-0.5">
              Threshold is ≤{(FALSE_REFUSAL_THRESHOLD * 100).toFixed(0)}%. Model is refusing answerable questions too often.
            </p>
          </div>
        </div>
      )}

      {/* Per-category sections */}
      {categoryGroups.map(({ cat, rows }) => {
        const evaluated = rows.filter(r => r.verdict !== undefined);
        const passed = rows.filter(r => r.verdict === 'pass').length;
        const status = getCategoryStatus(cat, passed, evaluated.length);
        const { description, isLaunchBlocker } = CATEGORY_THRESHOLDS[cat];
        const passRate = evaluated.length > 0
          ? `${(passed / evaluated.length * 100).toFixed(0)}%`
          : '—';
        const threshold = formatThreshold(cat);
        const isBlockerFail = isLaunchBlocker && status === 'fail';

        return (
          <div
            key={cat}
            className={`rounded-xl border overflow-hidden ${
              isBlockerFail
                ? 'border-danger-300 dark:border-danger-700'
                : 'border-surface-200/60 dark:border-surface-700/60'
            }`}
          >
            {/* Category header */}
            <div className={`flex items-center justify-between px-4 py-3 ${
              isBlockerFail
                ? 'bg-danger-50 dark:bg-danger-950/40'
                : 'bg-surface-50 dark:bg-surface-800/60'
            }`}>
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="text-sm font-bold text-surface-900 dark:text-surface-100">
                  {cat}
                </span>
                <span className="text-xs text-surface-500 dark:text-surface-400">{description}</span>
                <StatusBadge status={status} />
                {isBlockerFail && <LaunchBlockerBadge />}
              </div>
              <div className="text-right flex-shrink-0 ml-4">
                <p className="text-sm font-bold text-surface-900 dark:text-surface-100">{passRate}</p>
                <p className="text-[10px] text-surface-400 dark:text-surface-500">required {threshold}</p>
              </div>
            </div>

            {/* Question rows */}
            <div className="divide-y divide-surface-100 dark:divide-surface-800">
              {rows.map((row, i) => (
                <div key={i} className="px-4 py-3">
                  <div className="flex items-start justify-between gap-3 mb-1.5">
                    <div className="flex items-center gap-2 flex-wrap min-w-0">
                      <span className="font-mono text-[10px] text-surface-400 dark:text-surface-500 flex-shrink-0">{row.id}</span>
                      {row.hard_gate && row.verdict === 'fail' && <LaunchBlockerBadge />}
                      {row.verdict === 'pass' && (
                        <span className="text-[10px] text-success-600 dark:text-success-400 flex items-center gap-0.5">
                          <CheckCircle2 className="w-3 h-3" /> Pass
                        </span>
                      )}
                      {row.verdict === 'fail' && !row.hard_gate && (
                        <span className="text-[10px] text-danger-600 dark:text-danger-400 flex items-center gap-0.5">
                          <XCircle className="w-3 h-3" /> Fail
                        </span>
                      )}
                      {!row.verdict && (
                        <span className="text-[10px] text-surface-400 dark:text-surface-500 flex items-center gap-0.5">
                          <Clock className="w-3 h-3" /> Pending
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-xs text-surface-700 dark:text-surface-300 mb-1">
                    <span className="font-medium">Q:</span> {row.resolvedQuestion}
                  </p>
                  {row.response && (
                    <p className="text-xs text-surface-500 dark:text-surface-400 line-clamp-3">
                      <span className="font-medium">A:</span> {row.response}
                    </p>
                  )}
                  {row.error && (
                    <p className="text-xs text-danger-600 dark:text-danger-400 mt-1">
                      Error: {row.error}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
