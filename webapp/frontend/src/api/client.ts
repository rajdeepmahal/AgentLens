/**
 * API Client
 *
 * Centralized API client for communicating with the backend.
 */
import type {
  StartTestRunRequest,
  StartInlineRunRequest,
  StartSecurityRunRequest,
  TestRun,
  TestRunDetail,
  Annotation,
  AnnotationSummary,
  CreateAnnotationRequest,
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
