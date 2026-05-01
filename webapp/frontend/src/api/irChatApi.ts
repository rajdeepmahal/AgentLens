/**
 * IR Chat API Client
 *
 * All requests are routed through the AgentLens backend proxy
 * (/api/ir-chat/...) to avoid CORS issues. The caller provides the full
 * base URL of the target IR Chat site (e.g. https://client.web.dev.q4inc.com)
 * and it is forwarded as a query parameter to the proxy.
 */

export interface IRChatTokenEvent {
  type: 'token';
  content: string;
}

export interface IRChatDoneEvent {
  type: 'done';
  conversationId: string;
}

export interface IRChatErrorEvent {
  type: 'error';
  message: string;
}

export type IRChatSSEEvent = IRChatTokenEvent | IRChatDoneEvent | IRChatErrorEvent;

export interface IRChatStreamCallbacks {
  onToken: (content: string) => void;
  onDone: (conversationId: string) => void;
  onError: (message: string) => void;
}

export class IRChatClient {
  private csrfToken: string | null = null;
  /** Visitor/session cookies returned by IR Chat during CSRF fetch */
  private sessionCookies: string = '';
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/$/, ''); // strip trailing slash
  }

  /** Encode the target site URL as a query param for the AgentLens proxy */
  private encodedBaseUrl(): string {
    return encodeURIComponent(this.baseUrl);
  }

  async fetchCsrfToken(): Promise<string> {
    const res = await fetch(`/api/ir-chat/csrf-token?base_url=${this.encodedBaseUrl()}`);
    if (!res.ok) {
      const body = await res.text().catch(() => '');
      throw new Error(`CSRF fetch failed: ${res.status} ${res.statusText}${body ? ` — ${body}` : ''}`);
    }
    const data = await res.json();
    this.csrfToken = data.csrf_token ?? null;
    // Store IR Chat session cookies so we can forward them on chat requests
    this.sessionCookies = data.session_cookies ?? '';
    if (!this.csrfToken) throw new Error('CSRF response missing token field');
    return this.csrfToken;
  }

  private async streamSSE(
    path: string,
    body: object,
    callbacks: IRChatStreamCallbacks,
    signal?: AbortSignal,
  ): Promise<void> {
    if (!this.csrfToken) {
      try {
        await this.fetchCsrfToken();
      } catch (e) {
        callbacks.onError(`Failed to obtain CSRF token: ${e instanceof Error ? e.message : String(e)}`);
        return;
      }
    }

    let res: Response;
    try {
      res = await fetch(`/api/ir-chat${path}?base_url=${this.encodedBaseUrl()}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': this.csrfToken!,
          // Forward the IR Chat session cookies server-side (browser can't store
          // them since they're scoped to the IR Chat domain, not localhost)
          ...(this.sessionCookies ? { 'X-IR-Cookies': this.sessionCookies } : {}),
        },
        body: JSON.stringify(body),
        signal,
      });
    } catch (e) {
      if ((e as Error).name === 'AbortError') return;
      callbacks.onError(`Network error: ${e instanceof Error ? e.message : String(e)}`);
      return;
    }

    if (!res.ok) {
      callbacks.onError(`Request failed: ${res.status} ${res.statusText}`);
      return;
    }

    const reader = res.body?.getReader();
    if (!reader) {
      callbacks.onError('Response body unavailable');
      return;
    }

    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          const raw = line.slice(6).trim();
          if (!raw || raw === '[DONE]') continue;

          try {
            const event = JSON.parse(raw) as IRChatSSEEvent;
            if (event.type === 'token') callbacks.onToken(event.content);
            else if (event.type === 'done') callbacks.onDone(event.conversationId);
            else if (event.type === 'error') callbacks.onError(event.message);
          } catch {
            // skip malformed SSE data lines
          }
        }
      }
    } finally {
      reader.releaseLock();
    }
  }

  async createConversation(
    message: string,
    callbacks: IRChatStreamCallbacks,
    signal?: AbortSignal,
  ): Promise<void> {
    await this.streamSSE(
      '/chat',
      { segments: [{ role: 'user', content: message }] },
      callbacks,
      signal,
    );
  }

  async sendMessage(
    conversationId: string,
    message: string,
    callbacks: IRChatStreamCallbacks,
    signal?: AbortSignal,
  ): Promise<void> {
    await this.streamSSE(
      `/chat/${conversationId}/message`,
      { segments: [{ role: 'user', content: message }] },
      callbacks,
      signal,
    );
  }
}

export function createIRChatClient(baseUrl: string): IRChatClient {
  return new IRChatClient(baseUrl);
}
