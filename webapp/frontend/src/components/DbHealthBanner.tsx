import { AlertTriangle, Database } from 'lucide-react';
import type { HealthStatus } from '../hooks/useHealthCheck';

interface DbHealthBannerProps {
  health: HealthStatus;
}

export default function DbHealthBanner({ health }: DbHealthBannerProps): JSX.Element | null {
  if (health.loading || health.ok) return null;

  const isUnreachable = health.error === 'Backend unreachable';

  return (
    <div className="flex-shrink-0 flex items-center gap-3 px-4 py-2.5
      bg-warning-50 dark:bg-warning-950/60
      border-b border-warning-200 dark:border-warning-800/60">
      <div className="flex items-center gap-2 flex-shrink-0">
        {isUnreachable ? (
          <AlertTriangle className="w-4 h-4 text-warning-600 dark:text-warning-400" />
        ) : (
          <Database className="w-4 h-4 text-warning-600 dark:text-warning-400" />
        )}
      </div>
      <div className="flex-1 min-w-0">
        <span className="text-xs font-semibold text-warning-800 dark:text-warning-300">
          {isUnreachable
            ? 'Backend unreachable — '
            : health.dbWriteFailures > 0
            ? `Database write error (${health.dbWriteFailures} failure${health.dbWriteFailures > 1 ? 's' : ''}) — `
            : 'Database degraded — '}
        </span>
        <span className="text-xs text-warning-700 dark:text-warning-400">
          {isUnreachable
            ? 'check that the backend server is running.'
            : 'run results may not persist across restarts. Restart the backend to recover.'}
        </span>
        {health.error && !isUnreachable && (
          <span className="ml-2 text-2xs text-warning-500 dark:text-warning-500 font-mono truncate">
            ({health.error})
          </span>
        )}
      </div>
    </div>
  );
}
