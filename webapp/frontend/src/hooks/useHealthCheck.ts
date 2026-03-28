import { useState, useEffect, useCallback } from 'react';
import { healthAPI } from '../api/client';

export interface HealthStatus {
  ok: boolean;
  dbWriteFailures: number;
  error: string | null;
  loading: boolean;
}

const POLL_INTERVAL_MS = 10 * 60_000; // 10 minutes — no need to hammer health on every tab

export function useHealthCheck(): HealthStatus {
  const [status, setStatus] = useState<HealthStatus>({
    ok: true,
    dbWriteFailures: 0,
    error: null,
    loading: true,
  });

  const check = useCallback(async () => {
    // Don't fire while the tab is backgrounded — saves infra cost in shared deployments
    if (document.visibilityState === 'hidden') return;

    try {
      const data = await healthAPI.check();
      setStatus({
        ok: data.status === 'healthy',
        dbWriteFailures: data.db.write_failures,
        error: data.db.error,
        loading: false,
      });
    } catch {
      // Backend unreachable — treat as degraded
      setStatus({
        ok: false,
        dbWriteFailures: 0,
        error: 'Backend unreachable',
        loading: false,
      });
    }
  }, []);

  useEffect(() => {
    check();
    const id = setInterval(check, POLL_INTERVAL_MS);

    // Re-check immediately when the user returns to the tab
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') check();
    };
    document.addEventListener('visibilitychange', onVisibilityChange);

    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [check]);

  return status;
}
