/**
 * API Client
 *
 * Centralized API client for communicating with the backend.
 */
import type {
  StartTestRunRequest,
  StartInlineRunRequest,
  StartSecurityRunRequest,
  StartMemoryRunRequest,
  TestRun,
  TestRunDetail,
  Annotation,
  AnnotationSummary,
  CreateAnnotationRequest,
  MemoryPlanListResponse,
  MemoryPlanDef,
  MemoryRunDetailResponse,
} from '../types';

// Use relative paths so Vite dev proxy handles routing to the backend.
// This avoids CORS issues and works with any host/port configuration.
const API_BASE = '/api';
const WS_BASE = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`;

class APIError extends Error {
  constructor(
    message: string,
    public status: number,
    public data?: any
  ) {
    super(message);
    this.name = 'APIError';
  }
}

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  
  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new APIError(
      data.detail?.message || data.detail || response.statusText,
      response.status,
      data
    );
  }

  return response.json();
}

// Scenarios API
export const scenariosAPI = {
  validate: async (file: File, signal?: AbortSignal) => {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE}/scenarios/validate`, {
      method: 'POST',
      body: formData,
      signal,
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new APIError(
        data.detail?.message || data.detail || response.statusText,
        response.status,
        data
      );
    }

    return response.json();
  },

  upload: async (file: File, signal?: AbortSignal) => {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE}/scenarios/upload`, {
      method: 'POST',
      body: formData,
      signal,
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new APIError(
        data.detail?.message || data.detail || response.statusText,
        response.status,
        data
      );
    }

    return response.json();
  },
  
  list: () => request<any[]>('/scenarios/files'),
  
  get: (id: string) => request<any>(`/scenarios/files/${id}`),
  
  delete: (id: string) => request<any>(`/scenarios/files/${id}`, { method: 'DELETE' }),
};

// Config API
export const configAPI = {
  getOptions: () => request<any>('/runs/config/options'),
};

// Runs API
export const runsAPI = {
  start: (data: StartTestRunRequest) => request<TestRun>('/runs/start', {
    method: 'POST',
    body: JSON.stringify(data),
  }),

  startInline: (data: StartInlineRunRequest) => request<TestRun>('/runs/start-inline', {
    method: 'POST',
    body: JSON.stringify(data),
  }),

  startSecurity: (data: StartSecurityRunRequest) => request<TestRun>('/runs/security', {
    method: 'POST',
    body: JSON.stringify(data),
  }),

  startMemory: (data: StartMemoryRunRequest) => request<TestRun>('/runs/memory', {
    method: 'POST',
    body: JSON.stringify(data),
  }),

  getMemoryDetail: (id: string) => request<MemoryRunDetailResponse>(`/runs/${id}/memory`),

  list: (limit = 20, offset = 0) => request<TestRun[]>(`/runs/?limit=${limit}&offset=${offset}`),

  get: (id: string) => request<TestRunDetail>(`/runs/${id}`),

  getStatus: (id: string) => request<TestRun>(`/runs/${id}/status`),
  
  exportHtml: (id: string) => {
    window.open(`${API_BASE}/runs/${id}/export`, '_blank');
  },

  exportCsv: (id: string) => {
    window.open(`${API_BASE}/runs/${id}/export/csv`, '_blank');
  },

  getExportHtml: async (id: string): Promise<string> => {
    const response = await fetch(`${API_BASE}/runs/${id}/export`);
    if (!response.ok) {
      throw new APIError('HTML export not available', response.status);
    }
    return response.text();
  },
  
  cancel: (id: string) => request<any>(`/runs/${id}/cancel`, { method: 'POST' }),

  delete: (id: string) => request<any>(`/runs/${id}`, { method: 'DELETE' }),

  /** Builds the URL for the widget-html endpoint (used as iframe src, not a fetch). */
  buildWidgetHtmlUrl: (runId: string, testrailId: number, iteration: number): string =>
    `${API_BASE}/runs/${runId}/widget-html/${testrailId}/${iteration}`,
};

// Memory Plans API
export const memoryPlansAPI = {
  list: () => request<MemoryPlanListResponse>('/memory-plans'),
  get: (id: string) => request<MemoryPlanDef>(`/memory-plans/${id}`),
};

// Ground Truth API
export const groundTruthAPI = {
  uploadDataset: async (file: File) => {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE}/ground-truth/upload/dataset`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new APIError(
        data.detail?.message || data.detail || response.statusText,
        response.status,
        data
      );
    }

    return response.json();
  },

  delete: (id: string) => request<any>(`/ground-truth/files/${id}`, { method: 'DELETE' }),
};

// Attachments API
export const attachmentsAPI = {
  upload: async (file: File) => {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE}/attachments/upload`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new APIError(
        data.detail?.message || data.detail || response.statusText,
        response.status,
        data
      );
    }

    return response.json();
  },

  delete: (id: string) => request<any>(`/attachments/files/${id}`, { method: 'DELETE' }),
};

// Annotations API
export const annotationsAPI = {
  create: (runId: string, data: CreateAnnotationRequest) =>
    request<Annotation>(`/runs/${runId}/annotations`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  list: (runId: string, testrailId?: number, iteration?: number) => {
    const params = new URLSearchParams();
    if (testrailId !== undefined) params.set('testrail_id', String(testrailId));
    if (iteration !== undefined) params.set('iteration', String(iteration));
    const qs = params.toString();
    return request<Annotation[]>(`/runs/${runId}/annotations${qs ? `?${qs}` : ''}`);
  },

  delete: (runId: string, annotationId: string) =>
    request<{ message: string }>(`/runs/${runId}/annotations/${annotationId}`, {
      method: 'DELETE',
    }),

  summary: (runId: string) =>
    request<AnnotationSummary>(`/runs/${runId}/annotations/summary`),
};

// Health API
export const healthAPI = {
  check: () => request<{ status: string; version: string; db: { ok: boolean; write_failures: number; error: string | null } }>('/health'),
};

// WebSocket connection
export function connectWebSocket(runId: string, onMessage: (data: any) => void): WebSocket {
  const ws = new WebSocket(`${WS_BASE}/runs/${runId}`);
  
  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      onMessage(data);
    } catch (e) {
      console.error('Failed to parse WebSocket message:', e);
    }
  };
  
  ws.onerror = (error) => {
    console.error('WebSocket error:', error);
  };
  
  return ws;
}

export { APIError };

// ---------------------------------------------------------------------------
// Boot-ID staleness guard
// ---------------------------------------------------------------------------
// The backend generates a unique boot_id each time it starts.  If the frontend
// still has sessionStorage entries from a previous backend session, those file
// IDs (ground truth, attachments) are invalid — the backend's in-memory store
// was wiped on restart.  This function detects the mismatch and clears the
// stale keys so the UI doesn't show phantom files.
//
// Must run BEFORE React mounts (called from main.tsx) so that useState
// initialisers in GroundTruthUpload / InlinePromptComposer read clean state.
// ---------------------------------------------------------------------------

const BOOT_ID_KEY = 'agentlens_backend_boot_id';

/** SessionStorage keys that reference backend-held files or active runs. */
const STALE_SESSION_KEYS = [
  'qagent_gt_files',            // ground truth file metadata
  'qagent_inline_prompts',      // may embed attachment file IDs
  'qagent_testplan_prompts',    // test plan prompts with possible attachments
  'qagent_agent_prompts',       // agent prompts with possible attachments
  'qagent_active_run',          // run ID from a previous server session
  'qagent_active_run_total',    // total count for a now-stale run
];

export async function clearStaleSessionOnRestart(): Promise<void> {
  try {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) return;                       // backend not reachable — leave state as-is
    const data = await res.json();
    const serverBootId: string | undefined = data.boot_id;
    if (!serverBootId) return;                 // old backend without boot_id support

    const cachedBootId = sessionStorage.getItem(BOOT_ID_KEY);

    if (cachedBootId && cachedBootId !== serverBootId) {
      // Backend restarted — purge all file-referencing keys
      for (const key of STALE_SESSION_KEYS) {
        sessionStorage.removeItem(key);
      }
      console.info(
        '[AgentLens] Backend restarted (boot_id changed) — cleared stale session data',
      );
    }

    // Always store the latest boot_id
    sessionStorage.setItem(BOOT_ID_KEY, serverBootId);
  } catch {
    // Network error — backend probably not running yet; leave state alone
  }
}
