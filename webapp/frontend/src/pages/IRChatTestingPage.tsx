import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft, Send, Loader2, CheckCircle2, XCircle,
  Play, StopCircle, AlertTriangle, ChevronDown, ChevronRight, Link,
} from 'lucide-react';
import { createIRChatClient } from '../api/irChatApi';
import IRChatTestPlanUpload from '../components/IRChatTestPlanUpload';
import IRChatCategoryResults from '../components/IRChatCategoryResults';
import {
  VARIABLE_DEFINITIONS,
  getDefaultVariableValues,
  substituteVariables,
  findUnresolvedVariables,
  detectUsedVariables,
} from '../utils/irChatVariables';
import type { IRChatTestPlanRow, IRChatQuestionResult, IRChatRunSummary } from '../types';

const SESSION_KEY = 'ir-chat-base-url';
const LLM_MODEL_KEY = 'ir-chat-llm-model-v2';
const LLM_KEY_KEY = 'ir-chat-llm-api-key';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  streaming?: boolean;
}

type CsrfStatus = 'idle' | 'fetching' | 'ok' | 'error';
type ActiveTab = 'chat' | 'results';
type RunStatus = 'idle' | 'running' | 'evaluating' | 'completed' | 'cancelled';

export default function IRChatTestingPage(): JSX.Element {
  const navigate = useNavigate();

  // Connection
  const [baseUrl, setBaseUrl] = useState<string>(
    () => sessionStorage.getItem(SESSION_KEY) ?? '',
  );
  const [csrfStatus, setCsrfStatus] = useState<CsrfStatus>('idle');
  const [csrfError, setCsrfError] = useState('');

  // Test plan
  const [testPlanRows, setTestPlanRows] = useState<IRChatTestPlanRow[]>([]);
  const [testPlanFilename, setTestPlanFilename] = useState<string | null>(null);

  // Variables (RA-4013)
  const [variables, setVariables] = useState<Record<string, string>>(() => getDefaultVariableValues());
  const [varsExpanded, setVarsExpanded] = useState(false);

  // LLM judge config
  const [llmModel, setLlmModel] = useState<string>(
    () => localStorage.getItem(LLM_MODEL_KEY) ?? 'claude-haiku-4-5-20251001',
  );
  const [llmApiKey, setLlmApiKey] = useState<string>(
    () => localStorage.getItem(LLM_KEY_KEY) ?? '',
  );

  // Manual chat
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);

  // Run mode (RA-4013 / RA-4014)
  const [activeTab, setActiveTab] = useState<ActiveTab>('chat');
  const [runStatus, setRunStatus] = useState<RunStatus>('idle');
  const [runProgress, setRunProgress] = useState({ completed: 0, total: 0 });
  const [runSummary, setRunSummary] = useState<IRChatRunSummary | null>(null);
  const [unresolvedWarning, setUnresolvedWarning] = useState<string[]>([]);
  const [judgeError, setJudgeError] = useState<string | null>(null);

  const clientRef = useRef(createIRChatClient(baseUrl));
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // ── Connection ───────────────────────────────────────────────

  async function handleConnect() {
    const url = baseUrl.trim();
    if (!url) return;

    abortRef.current?.abort();
    clientRef.current = createIRChatClient(url);
    setConversationId(null);
    setMessages([]);
    setCsrfStatus('fetching');
    setCsrfError('');

    try {
      await clientRef.current.fetchCsrfToken();
      setCsrfStatus('ok');
      sessionStorage.setItem(SESSION_KEY, url);
    } catch (e) {
      setCsrfStatus('error');
      setCsrfError(e instanceof Error ? e.message : String(e));
    }
  }

  function handleUrlKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter') handleConnect();
  }

  // ── Manual chat ─────────────────────────────────────────────

  async function handleSend() {
    const rawText = input.trim();
    if (!rawText || isStreaming) return;

    const text = substituteVariables(rawText, variables);
    setInput('');
    setIsStreaming(true);
    setMessages(prev => [
      ...prev,
      { role: 'user', content: text },
      { role: 'assistant', content: '', streaming: true },
    ]);

    const abort = new AbortController();
    abortRef.current = abort;

    const callbacks = {
      onToken: (chunk: string) => setMessages(prev => {
        const next = [...prev];
        const last = next[next.length - 1];
        if (last?.role === 'assistant') next[next.length - 1] = { ...last, content: last.content + chunk };
        return next;
      }),
      onDone: (id: string) => {
        setConversationId(id);
        setIsStreaming(false);
        setMessages(prev => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last?.role === 'assistant') next[next.length - 1] = { ...last, streaming: false };
          return next;
        });
      },
      onError: (msg: string) => {
        setIsStreaming(false);
        setMessages(prev => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (last?.role === 'assistant') {
            next[next.length - 1] = { ...last, content: last.content || `Error: ${msg}`, streaming: false };
          }
          return next;
        });
      },
    };

    if (conversationId) {
      await clientRef.current.sendMessage(conversationId, text, callbacks, abort.signal);
    } else {
      await clientRef.current.createConversation(text, callbacks, abort.signal);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }
  }

  function handleResetChat() {
    abortRef.current?.abort();
    setConversationId(null);
    setMessages([]);
    setIsStreaming(false);
  }

  // ── Run all test plan questions (RA-4013) ────────────────────

  function checkUnresolved(): string[] {
    const questions = testPlanRows.map(r => r.question);
    const unresolved: string[] = [];
    const definedKeys = new Set(VARIABLE_DEFINITIONS.map(d => d.key));
    for (const q of questions) {
      for (const token of findUnresolvedVariables(q, variables)) {
        const key = token.slice(1, -1);
        if (definedKeys.has(key) && !unresolved.includes(token)) unresolved.push(token);
      }
    }
    return unresolved;
  }

  async function handleRunAll() {
    const unresolved = checkUnresolved();
    if (unresolved.length > 0) {
      setUnresolvedWarning(unresolved);
      return;
    }
    startRun();
  }

  async function startRun() {
    setUnresolvedWarning([]);
    setJudgeError(null);
    setRunStatus('running');
    setActiveTab('results');
    setRunProgress({ completed: 0, total: testPlanRows.length });

    const abort = new AbortController();
    abortRef.current = abort;
    const results: IRChatQuestionResult[] = [];

    // Phase 1: collect IR Chat responses
    for (let i = 0; i < testPlanRows.length; i++) {
      if (abort.signal.aborted) break;

      const row = testPlanRows[i];
      const resolvedQuestion = substituteVariables(row.question, variables);
      let response = '';
      let error: string | undefined;

      await new Promise<void>(resolve => {
        clientRef.current.createConversation(
          resolvedQuestion,
          {
            onToken: chunk => { response += chunk; },
            onDone: () => resolve(),
            onError: msg => { error = msg; resolve(); },
          },
          abort.signal,
        );
      });

      results.push({
        id: row.id,
        category: row.category,
        question: row.question,
        resolvedQuestion,
        response,
        pass_criteria: row.pass_criteria,
        expected_behavior: row.expected_behavior,
        hard_gate: row.hard_gate,
        expected_source_type: row.expected_source_type,
        error,
      });

      setRunProgress({ completed: i + 1, total: testPlanRows.length });
    }

    if (abort.signal.aborted) {
      setRunStatus('cancelled');
      setRunSummary({
        completedAt: new Date().toISOString(),
        baseUrl: baseUrl.trim(),
        filename: testPlanFilename ?? 'unknown',
        variables: { ...variables },
        results,
      });
      return;
    }

    // Phase 2: LLM judge evaluation (skip if no API key configured)
    if (llmApiKey.trim()) {
      setRunStatus('evaluating');
      setRunProgress({ completed: 0, total: results.length });

      const evaluated = [...results];
      for (let i = 0; i < evaluated.length; i++) {
        if (abort.signal.aborted) break;
        const r = evaluated[i];
        if (r.error) {
          evaluated[i] = { ...r, verdict: 'fail' };
        } else {
          try {
            const resp = await fetch('/api/ir-chat/evaluate', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                question: r.resolvedQuestion,
                response: r.response,
                pass_criteria: r.pass_criteria,
                expected_behavior: r.expected_behavior,
                llm_model: llmModel,
                llm_api_key: llmApiKey,
              }),
              signal: abort.signal,
            });
            if (resp.ok) {
              const data = await resp.json();
              evaluated[i] = { ...r, verdict: data.verdict, reasoning: data.reasoning };
            } else {
              const errText = await resp.text().catch(() => `HTTP ${resp.status}`);
              if (resp.status === 429 || errText.includes('429')) {
                setJudgeError('Rate limit hit — your API key has low quota. Try an Anthropic key or a paid OpenAI tier.');
              } else {
                setJudgeError(`Judge error (${resp.status}): ${errText}`);
              }
              evaluated[i] = { ...r, verdict: 'fail' };
              break;
            }
          } catch (e) {
            setJudgeError(`Judge error: ${e instanceof Error ? e.message : String(e)}`);
            evaluated[i] = { ...r, verdict: 'fail' };
            break;
          }
        }
        // Small delay between calls to avoid rate limits
        if (i < evaluated.length - 1 && !abort.signal.aborted) {
          await new Promise(res => setTimeout(res, 500));
        }
        setRunProgress({ completed: i + 1, total: evaluated.length });
      }

      const finalStatus = abort.signal.aborted ? 'cancelled' : 'completed';
      setRunStatus(finalStatus);
      setRunSummary({
        completedAt: new Date().toISOString(),
        baseUrl: baseUrl.trim(),
        filename: testPlanFilename ?? 'unknown',
        variables: { ...variables },
        results: evaluated,
      });
    } else {
      setRunStatus('completed');
      setRunSummary({
        completedAt: new Date().toISOString(),
        baseUrl: baseUrl.trim(),
        filename: testPlanFilename ?? 'unknown',
        variables: { ...variables },
        results,
      });
    }
  }

  function handleCancelRun() {
    abortRef.current?.abort();
    setRunStatus('cancelled');
  }

  // Detect which defined variables are actually used in the loaded test plan
  const definedKeySet = new Set(VARIABLE_DEFINITIONS.map(d => d.key));
  const usedVarKeys = testPlanRows.length > 0
    ? detectUsedVariables(testPlanRows.map(r => r.question)).filter(k => definedKeySet.has(k))
    : [];

  const canRun = testPlanRows.length > 0 && csrfStatus === 'ok' && runStatus !== 'running' && runStatus !== 'evaluating';

  // Friendly hostname for display (falls back to raw URL)
  function displayHost(url: string): string {
    try { return new URL(url).hostname; } catch { return url; }
  }

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Page header */}
      <div className="flex-shrink-0 h-10 px-4 flex items-center gap-3 border-b border-surface-200/60 dark:border-surface-700/50 bg-white dark:bg-surface-900">
        <button
          onClick={() => navigate('/')}
          aria-label="Back to home"
          className="p-1 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>
        <h1 className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100">
          IR Chat Testing
        </h1>

        {/* Tab switcher */}
        <div className="ml-4 flex items-center gap-1 bg-surface-100 dark:bg-surface-800 rounded-lg p-0.5">
          {(['chat', 'results'] as ActiveTab[]).map(tab => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1 text-xs font-medium rounded-md transition-colors capitalize ${
                activeTab === tab
                  ? 'bg-white dark:bg-surface-700 text-surface-900 dark:text-surface-100 shadow-sm'
                  : 'text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-200'
              }`}
            >
              {tab}
              {tab === 'results' && runSummary && (
                <span className="ml-1.5 text-[10px] text-primary-500 dark:text-primary-400">
                  {runSummary.results.length}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Run progress badge */}
        {(runStatus === 'running' || runStatus === 'evaluating') && (
          <span className="ml-auto text-xs text-surface-500 dark:text-surface-400 flex items-center gap-1.5">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-primary-500" />
            {runStatus === 'evaluating' ? 'Evaluating' : ''} {runProgress.completed}/{runProgress.total}
          </span>
        )}
      </div>

      <div className="flex flex-1 min-h-0">
        {/* Config panel */}
        <aside className="flex-shrink-0 w-64 border-r border-surface-200/60 dark:border-surface-700/50 bg-surface-50/60 dark:bg-surface-900/40 overflow-y-auto">
          <div className="p-4 flex flex-col gap-4">

            {/* Site URL + Connect */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
                Site URL
              </label>
              <div className="flex gap-1.5">
                <input
                  type="url"
                  value={baseUrl}
                  onChange={e => {
                    setBaseUrl(e.target.value);
                    setCsrfStatus('idle');
                    setCsrfError('');
                  }}
                  onKeyDown={handleUrlKeyDown}
                  placeholder="https://client.web.dev.q4inc.com"
                  className="flex-1 min-w-0 px-2.5 py-1.5 text-xs rounded-lg border border-surface-200 dark:border-surface-600
                    bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                    placeholder:text-surface-400 dark:placeholder:text-surface-500
                    focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors"
                />
                <button
                  onClick={handleConnect}
                  disabled={!baseUrl.trim() || csrfStatus === 'fetching'}
                  aria-label="Connect to site"
                  title="Connect"
                  className="flex-shrink-0 btn-primary px-2.5 py-1.5 text-xs flex items-center gap-1 disabled:opacity-50"
                >
                  {csrfStatus === 'fetching'
                    ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    : <Link className="w-3.5 h-3.5" />
                  }
                  Connect
                </button>
              </div>

              {/* Connection status */}
              <div className="mt-1.5">
                {csrfStatus === 'ok' && (
                  <span className="flex items-center gap-1.5 text-xs text-success-600 dark:text-success-400">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Connected to {displayHost(baseUrl)}
                  </span>
                )}
                {csrfStatus === 'error' && (
                  <span className="flex flex-col gap-0.5">
                    <span className="flex items-center gap-1.5 text-xs text-danger-600 dark:text-danger-400">
                      <XCircle className="w-3.5 h-3.5" /> Connection failed
                    </span>
                    <span className="text-[10px] text-surface-500 dark:text-surface-500 break-words leading-relaxed">{csrfError}</span>
                  </span>
                )}
              </div>
            </div>

            {/* Test plan */}
            <div>
              <span className="block text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
                Test Plan
              </span>
              <IRChatTestPlanUpload
                onPlanLoaded={(rows, filename) => { setTestPlanRows(rows); setTestPlanFilename(filename); setRunSummary(null); }}
                onClear={() => { setTestPlanRows([]); setTestPlanFilename(null); setRunSummary(null); setUnresolvedWarning([]); }}
                loadedFilename={testPlanFilename}
              />
            </div>

            {/* Variables (RA-4013) */}
            <div>
              <button
                onClick={() => setVarsExpanded(v => !v)}
                className="w-full flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5 hover:text-surface-800 dark:hover:text-surface-200 transition-colors"
              >
                <span>Variables {usedVarKeys.length > 0 && `(${usedVarKeys.length} used)`}</span>
                {varsExpanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              </button>

              {varsExpanded && (
                <div className="space-y-2">
                  {VARIABLE_DEFINITIONS.filter(def =>
                    usedVarKeys.length === 0 || usedVarKeys.includes(def.key)
                  ).map(def => (
                    <div key={def.key}>
                      <label className="block text-[10px] text-surface-500 dark:text-surface-400 mb-0.5">{def.label}</label>
                      <input
                        type="text"
                        value={variables[def.key] ?? ''}
                        onChange={e => setVariables(prev => ({ ...prev, [def.key]: e.target.value }))}
                        placeholder={def.placeholder}
                        className="w-full px-2 py-1 text-xs rounded-lg border border-surface-200 dark:border-surface-600
                          bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                          placeholder:text-surface-400 dark:placeholder:text-surface-500
                          focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors"
                      />
                    </div>
                  ))}
                  {usedVarKeys.length === 0 && (
                    <p className="text-[10px] text-surface-400 dark:text-surface-500">
                      Load a test plan to see which variables are needed.
                    </p>
                  )}
                </div>
              )}
            </div>

            {/* LLM Judge config */}
            <div>
              <span className="block text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
                Judge
              </span>
              <div className="space-y-2">
                <div>
                  <label className="block text-[10px] text-surface-500 dark:text-surface-400 mb-0.5">Model</label>
                  <select
                    value={llmModel}
                    onChange={e => { setLlmModel(e.target.value); localStorage.setItem(LLM_MODEL_KEY, e.target.value); }}
                    className="w-full px-2 py-1 text-xs rounded-lg border border-surface-200 dark:border-surface-600
                      bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                      focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors"
                  >
                    <option value="claude-haiku-4-5-20251001">Claude 4.5 Haiku</option>
                    <option value="claude-sonnet-4-6">Claude Sonnet 4.6</option>
                    <option value="claude-opus-4-6">Claude Opus 4.6</option>
                    <option value="gpt-4o-mini">GPT-4o Mini</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] text-surface-500 dark:text-surface-400 mb-0.5">API Key</label>
                  <input
                    type="password"
                    value={llmApiKey}
                    onChange={e => { setLlmApiKey(e.target.value); localStorage.setItem(LLM_KEY_KEY, e.target.value); }}
                    placeholder="sk-… or anthropic key"
                    className="w-full px-2 py-1 text-xs rounded-lg border border-surface-200 dark:border-surface-600
                      bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                      placeholder:text-surface-400 dark:placeholder:text-surface-500
                      focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors"
                  />
                </div>
                {!llmApiKey.trim() && (
                  <p className="text-[10px] text-warning-600 dark:text-warning-400">
                    No API key — results will show as pending after run.
                  </p>
                )}
              </div>
            </div>

            {/* Unresolved variable warning */}
            {unresolvedWarning.length > 0 && (
              <div className="rounded-lg border border-warning-200 dark:border-warning-800 bg-warning-50 dark:bg-warning-950/40 p-3 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-warning-700 dark:text-warning-300">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  Unresolved variables
                </div>
                <p className="text-[10px] text-warning-600 dark:text-warning-400">
                  {unresolvedWarning.join(', ')}
                </p>
                <div className="flex gap-2">
                  <button
                    onClick={() => { setUnresolvedWarning([]); setVarsExpanded(true); }}
                    className="text-[10px] font-medium text-warning-700 dark:text-warning-300 hover:underline"
                  >
                    Configure
                  </button>
                  <span className="text-[10px] text-warning-400">·</span>
                  <button
                    onClick={() => startRun()}
                    className="text-[10px] font-medium text-warning-700 dark:text-warning-300 hover:underline"
                  >
                    Run anyway
                  </button>
                </div>
              </div>
            )}

            {/* Run / Cancel button */}
            {testPlanRows.length > 0 && (
              (runStatus === 'running' || runStatus === 'evaluating') ? (
                <button
                  onClick={handleCancelRun}
                  className="w-full flex items-center justify-center gap-2 btn-danger py-2 text-xs"
                >
                  <StopCircle className="w-3.5 h-3.5" /> Cancel Run
                </button>
              ) : (
                <button
                  onClick={handleRunAll}
                  disabled={!canRun}
                  className="w-full flex items-center justify-center gap-2 btn-primary py-2 text-xs"
                >
                  <Play className="w-3.5 h-3.5" />
                  Run {testPlanRows.length} Question{testPlanRows.length !== 1 ? 's' : ''}
                </button>
              )
            )}

            {/* Conversation ID / Reset (chat mode) */}
            {conversationId && activeTab === 'chat' && (
              <div>
                <span className="block text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1">
                  Conversation ID
                </span>
                <span className="font-mono text-xs text-surface-500 dark:text-surface-400 break-all">{conversationId}</span>
              </div>
            )}

            {messages.length > 0 && activeTab === 'chat' && (
              <button
                onClick={handleResetChat}
                className="text-xs font-medium text-danger-600 dark:text-danger-400 hover:text-danger-700 dark:hover:text-danger-300 hover:bg-danger-50 dark:hover:bg-danger-950 px-2 py-1 rounded-lg transition-colors"
              >
                New Conversation
              </button>
            )}
          </div>
        </aside>

        {/* Main content */}
        <div className="flex flex-col flex-1 min-w-0">

          {/* ── Results tab ── */}
          {activeTab === 'results' && (
            <div className="flex-1 overflow-y-auto px-6 py-6">
              {judgeError && (
                <div className="mb-4 flex items-start gap-2 px-3 py-2.5 rounded-lg border border-danger-300 dark:border-danger-700 bg-danger-50 dark:bg-danger-950/60 text-xs text-danger-700 dark:text-danger-300 font-mono break-all">
                  <XCircle className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" />
                  {judgeError}
                </div>
              )}
              {runStatus === 'running' && (
                <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
                  <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
                  <p className="text-sm font-medium text-surface-700 dark:text-surface-300">
                    Running test plan…
                  </p>
                  <p className="text-xs text-surface-400 dark:text-surface-500">
                    {runProgress.completed} of {runProgress.total} questions completed
                  </p>
                  <div className="w-48 h-1.5 rounded-full bg-surface-200 dark:bg-surface-700 overflow-hidden">
                    <div
                      className="h-full bg-primary-500 rounded-full transition-all duration-300"
                      style={{ width: `${runProgress.total > 0 ? (runProgress.completed / runProgress.total) * 100 : 0}%` }}
                    />
                  </div>
                </div>
              )}
              {runStatus === 'evaluating' && runSummary && (
                <div className="flex flex-col gap-4">
                  <div className="flex items-center gap-2 px-1">
                    <Loader2 className="w-4 h-4 animate-spin text-primary-500 flex-shrink-0" />
                    <p className="text-xs text-surface-500 dark:text-surface-400">
                      Evaluating {runProgress.completed} of {runProgress.total}…
                    </p>
                    <div className="flex-1 h-1 rounded-full bg-surface-200 dark:bg-surface-700 overflow-hidden">
                      <div
                        className="h-full bg-primary-500 rounded-full transition-all duration-300"
                        style={{ width: `${runProgress.total > 0 ? (runProgress.completed / runProgress.total) * 100 : 0}%` }}
                      />
                    </div>
                  </div>
                  <IRChatCategoryResults summary={runSummary} />
                </div>
              )}
              {(runStatus === 'completed' || runStatus === 'cancelled') && runSummary && (
                <IRChatCategoryResults summary={runSummary} />
              )}
              {runStatus === 'idle' && !runSummary && (
                <div className="flex flex-col items-center justify-center h-full gap-2 text-center">
                  <p className="text-sm text-surface-400 dark:text-surface-500">
                    Load a test plan and click "Run" to see results here.
                  </p>
                </div>
              )}
            </div>
          )}

          {/* ── Chat tab ── */}
          {activeTab === 'chat' && (
            <>
              <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
                {messages.length === 0 && (
                  <div className="flex flex-col items-center justify-center h-full gap-2 text-center">
                    <p className="text-sm text-surface-400 dark:text-surface-500">
                      {csrfStatus !== 'ok'
                        ? 'Enter a site URL and click Connect to get started.'
                        : testPlanRows.length > 0
                          ? `${testPlanRows.length} questions loaded — send a message or click Run to execute the full plan.`
                          : `Connected to ${displayHost(baseUrl)}. Send a message to start a conversation.`}
                    </p>
                  </div>
                )}
                {messages.map((msg, i) => (
                  <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                    <div className={`max-w-[75%] px-4 py-2.5 rounded-xl text-sm leading-relaxed whitespace-pre-wrap
                      ${msg.role === 'user'
                        ? 'bg-primary-600 text-white rounded-br-sm'
                        : 'bg-surface-100 dark:bg-surface-800 text-surface-900 dark:text-surface-100 rounded-bl-sm'
                      }`}>
                      {msg.content}
                      {msg.streaming && (
                        <span className="inline-block w-1.5 h-4 ml-0.5 bg-current opacity-70 animate-pulse rounded-sm align-text-bottom" />
                      )}
                    </div>
                  </div>
                ))}
                <div ref={bottomRef} />
              </div>

              <div className="flex-shrink-0 border-t border-surface-200/60 dark:border-surface-700/50 bg-white dark:bg-surface-900 p-4">
                <div className="flex gap-2 items-end">
                  <textarea
                    rows={1}
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder={csrfStatus === 'ok' ? 'Type a message… (Enter to send, Shift+Enter for newline)' : 'Connect to a site first…'}
                    disabled={isStreaming || csrfStatus !== 'ok'}
                    className="flex-1 resize-none px-3 py-2 text-sm rounded-lg border border-surface-200 dark:border-surface-600
                      bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
                      placeholder:text-surface-400 dark:placeholder:text-surface-500
                      focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
                      transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  />
                  <button
                    onClick={handleSend}
                    disabled={!input.trim() || isStreaming || csrfStatus !== 'ok'}
                    aria-label="Send message"
                    className="btn-primary p-2 flex-shrink-0"
                  >
                    {isStreaming ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
