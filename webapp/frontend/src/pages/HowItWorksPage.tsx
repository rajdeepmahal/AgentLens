import { useState, useCallback, useRef, useEffect } from 'react';
import {
  ReactFlow,
  Background,
  type Node,
  type Edge,
  type NodeTypes,
  MarkerType,
  useNodesState,
  useEdgesState,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  X,
  Upload,
  ClipboardList,
  LayoutTemplate,
  PenLine,
  Cpu,
  Bot,
  Scale,
  BarChart3,
} from 'lucide-react';
import PipelineNode from '../components/flow/PipelineNode';
import AnimatedEdge from '../components/flow/AnimatedEdge';
import HeadlineNode from '../components/flow/HeadlineNode';
import UserNode from '../components/flow/UserNode';
import PlatformNode from '../components/flow/PlatformNode';

/* ── Node detail content (shown when a node is focused) ────────── */

const q4LogoSrc = new URL('../assets/q4-logo.png', import.meta.url).href;
const agentLensLogoSrc = new URL('../assets/detective.apng', import.meta.url).href;

const anthropicLogoSrc = new URL('../assets/anthropic-logo.png', import.meta.url).href;
const openaiLogoSrc = new URL('../assets/openai-logo.png', import.meta.url).href;

interface ModelBadge {
  provider: string;
  models: string[];
  logoSrc?: string;
  /** 'dark' = logo is dark colored (needs invert in dark mode), 'light' = logo is light colored (needs invert in light mode) */
  logoVariant?: 'dark' | 'light';
}

const NODE_DETAILS: Record<string, {
  label: string;
  icon: React.ElementType;
  color: string;
  tagline: string;
  bullets: string[];
  imageSrc?: string;
  modelBadges?: ModelBadge[];
}> = {
  'upload-csv': {
    label: 'Upload Scenarios',
    icon: Upload,
    color: 'amber',
    tagline: 'Bulk-load evaluation scenarios from a CSV file and run them all at once.',
    bullets: [
      'CSV Import — upload prompts, judge criteria, and expected tools in one file',
      'Bulk Scale — supports dozens of scenarios in a single upload',
      'Selective Execution — scenarios appear as selectable cards so you pick which ones to run',
      'File Attachments — attach files to individual scenarios for context-aware evaluation',
    ],
  },
  'test-plans': {
    label: 'Pre-Built Test Plans',
    icon: ClipboardList,
    color: 'amber',
    tagline: 'Ready-to-run, standardized evaluation suites designed for consistent quality tracking.',
    bullets: [
      'Curated Suites — choose from plans covering Fundamentals, Ownership, Company Analysis, and Master Prompts',
      'Pre-Defined Criteria — each plan contains curated prompts with judge criteria already set',
      'Locked Prompts — ensures repeatable, comparable results across runs',
      'Editable Criteria — tune how strictly you evaluate while keeping prompts consistent',
    ],
  },
  'agent-templates': {
    label: 'Agent Templates',
    icon: LayoutTemplate,
    color: 'amber',
    tagline: 'Pre-configured QAgent workflow templates for common evaluation patterns.',
    bullets: [
      'Template Library — select from templates covering standard agent capabilities',
      'Workflow Coverage — each template provides a pre-written prompt for a specific workflow',
      'Consistent Evaluation — prompt is locked after selection to ensure repeatability',
      'Custom Criteria — add your own judge criteria to evaluate the agent\'s performance',
    ],
  },
  'custom-prompts': {
    label: 'Custom Prompts',
    icon: PenLine,
    color: 'amber',
    tagline: 'Full control — write your own prompts with custom judge criteria.',
    bullets: [
      'Free-Form Prompts — write any prompt to evaluate specific agent capabilities',
      'Judge Criteria — define custom criteria (e.g., "Q must include a numeric value")',
      'AI Suggest — auto-generate criteria from your prompt with one click',
      'Unscripted Prompts — enable multi-turn conversations where an AI user simulator drives follow-up questions (configurable max turns)',
      'Scale — add up to 100 prompts per run with individual file attachments',
    ],
  },
  engine: {
    label: 'AgentLens Engine',
    icon: Cpu,
    color: 'purple',
    imageSrc: agentLensLogoSrc,
    tagline: 'Configure once, evaluate at scale — the engine orchestrates and enhances your evaluations.',
    bullets: [
      'AI Suggest — automatically generates judge criteria from your prompts using your org context',
      'Deep Eval — auto-generates detailed evaluation sub-steps for each criterion so the judge knows exactly what to check',
      'Parallel Execution — run multiple evaluations concurrently for faster results',
      'Auto Authentication — manages login, sessions, and token refresh automatically',
      'Persistent Settings — configure once and your settings are saved across sessions',
    ],
  },
  qagent: {
    label: 'QAgent',
    icon: Bot,
    color: 'blue',
    imageSrc: q4LogoSrc,
    tagline: 'The AI agent you\'re evaluating — Q4\'s intelligent assistant.',
    bullets: [
      'Multi-Environment — evaluate across Dev, Stage, or Production environments',
      'Real Conversations — each prompt is sent as a real conversation with the agent',
      'Conversation Modes — run in isolated sessions or as a multi-turn conversation',
      'Unscripted Mode — AI user simulator generates follow-up questions to test the agent across multiple turns',
      'Rich Responses — the agent responds with answers, data, charts, and tool actions',
    ],
  },
  judge: {
    label: 'Judge',
    icon: Scale,
    color: 'teal',
    tagline: 'A separate AI that evaluates the relevance, completeness, and faithfulness of QAgent\'s answers.',
    bullets: [
      'Full Context — reviews the response, tool calls, and your criteria together',
      'Per-Criterion Scoring — every criterion is checked individually with a clear explanation',
      'Deep Eval (CoT) — optional chain-of-thought mode that generates detailed sub-steps before judging, improving accuracy for complex criteria',
      'Three Verdicts — Pass, Fail, or Needs Review for each criterion',
      'Model Choice — pick your judge model from leading AI providers',
    ],
    modelBadges: [
      { provider: 'Anthropic', models: ['Claude Opus 4.6', 'Claude Sonnet 4.6', 'Claude 4.5 Haiku'], logoSrc: anthropicLogoSrc },
      { provider: 'OpenAI', models: ['GPT-4o Mini'], logoSrc: openaiLogoSrc, logoVariant: 'light' },
    ],
  },
  results: {
    label: 'Results',
    icon: BarChart3,
    color: 'green',
    tagline: 'See how the agent performed — at a glance or in detail.',
    bullets: [
      'Status Dashboard — clear Pass, Fail, or Needs Review for every prompt and criterion',
      'Detailed View — expand any result to read the full agent response and tool calls',
      'Judge Reasoning — see the judge\'s reasoning behind each verdict',
      'Export & Share — download results as CSV or HTML to share with your team',
    ],
  },
};

/* ── Node positions ────────────────────────────────────────────── */

const initialNodes: Node[] = [
  // Headline
  { id: 'headline', type: 'headline', position: { x: 100, y: -130 }, data: { title: 'Automated Agent Evaluation at Scale', subtitle: '' }, draggable: false, selectable: false },

  // User — far left
  { id: 'user', type: 'user', position: { x: -160, y: 200 }, data: { label: 'User' } },

  // AgentLens Engine shell — wraps inputs + results
  { id: 'engine', type: 'platform', position: { x: -25, y: -25 }, data: { label: 'AgentLens Engine', width: 340, height: 680, imageSrc: agentLensLogoSrc }, draggable: false },

  // 4 input nodes INSIDE the shell — 70px top for header row, 110px gaps
  { id: 'upload-csv', type: 'pipeline', position: { x: 30, y: 70 }, data: { label: 'Upload Scenarios', icon: 'upload', description: 'Bulk-load prompts from a CSV', color: 'amber', small: true } },
  { id: 'test-plans', type: 'pipeline', position: { x: 30, y: 180 }, data: { label: 'Pre-Built Test Plans', icon: 'clipboard', description: 'Ready-to-run prompt plans', color: 'amber', small: true } },
  { id: 'agent-templates', type: 'pipeline', position: { x: 30, y: 290 }, data: { label: 'Agent Templates', icon: 'template', description: 'Pre-configured agent prompts', color: 'amber', small: true } },
  { id: 'custom-prompts', type: 'pipeline', position: { x: 30, y: 400 }, data: { label: 'Custom Prompts', icon: 'pen', description: 'Build your own prompts', color: 'amber', small: true } },

  // Results — inside the AgentLens shell, below inputs
  { id: 'results', type: 'pipeline', position: { x: 30, y: 550 }, data: { label: 'Results', icon: 'chart', description: 'Review all evaluation results', color: 'green', small: true } },

  // External — QAgent and Judge outside the shell, spread apart vertically
  { id: 'qagent', type: 'pipeline', position: { x: 500, y: 50 }, data: { label: 'QAgent', icon: 'bot', description: 'The AI agent being evaluated', color: 'blue', imageSrc: q4LogoSrc } },
  { id: 'judge', type: 'pipeline', position: { x: 500, y: 400 }, data: { label: 'Judge', icon: 'scale', description: 'Evaluates relevance, completeness, and faithfulness', color: 'teal', wide: true } },
];

/* ── Edge definitions ──────────────────────────────────────────── */

const userMarker = { type: MarkerType.ArrowClosed as const, color: '#a78bfa', width: 12, height: 12 };

const initialEdges: Edge[] = [
  // User → each input card
  { id: 'user-csv', source: 'user', target: 'upload-csv', sourceHandle: 'right', targetHandle: 'left', type: 'animated', data: { color: '#a78bfa', duration: 4 }, markerEnd: userMarker },
  { id: 'user-plans', source: 'user', target: 'test-plans', sourceHandle: 'right', targetHandle: 'left', type: 'animated', data: { color: '#a78bfa', duration: 4.5 }, markerEnd: userMarker },
  { id: 'user-templates', source: 'user', target: 'agent-templates', sourceHandle: 'right', targetHandle: 'left', type: 'animated', data: { color: '#a78bfa', duration: 5 }, markerEnd: userMarker },
  { id: 'user-custom', source: 'user', target: 'custom-prompts', sourceHandle: 'right', targetHandle: 'left', type: 'animated', data: { color: '#a78bfa', duration: 4.2 }, markerEnd: userMarker },

  // Labeled edges — zIndex ensures pills render above all edge lines
  { id: 'engine-qagent', source: 'engine', target: 'qagent', sourceHandle: 'right', targetHandle: 'left', type: 'animated', zIndex: 10, data: { emoji: '💬', label: 'Prompts', color: '#8b5cf6', duration: 3 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#8b5cf6', width: 16, height: 16 } },
  { id: 'qagent-engine', source: 'qagent', target: 'engine', sourceHandle: 'source-left', targetHandle: 'target-right', type: 'animated', zIndex: 10, data: { emoji: '💭', label: 'Responses', color: '#3b82f6', duration: 3 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#3b82f6', width: 16, height: 16 } },
  { id: 'engine-judge', source: 'engine', target: 'judge', sourceHandle: 'right', targetHandle: 'left', type: 'animated', zIndex: 10, data: { emoji: '📋', label: 'Responses + Criteria', color: '#14b8a6', duration: 3 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#14b8a6', width: 16, height: 16 } },
  { id: 'judge-results', source: 'judge', target: 'results', sourceHandle: 'source-left', targetHandle: 'target-right', type: 'animated', zIndex: 10, data: { emoji: '🏆', label: 'Verdicts', color: '#22c55e', duration: 3 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#22c55e', width: 16, height: 16 } },

  // Results → User (results delivered back to user)
  { id: 'results-user', source: 'results', target: 'user', sourceHandle: 'source-left', targetHandle: 'target-bottom', type: 'animated', zIndex: 10, data: { emoji: '📊', label: 'Review', color: '#f59e0b', duration: 4 }, markerEnd: { type: MarkerType.ArrowClosed, color: '#f59e0b', width: 12, height: 12 } },
];

/* ── Custom node types ─────────────────────────────────────────── */

const nodeTypes: NodeTypes = { pipeline: PipelineNode, headline: HeadlineNode, user: UserNode, platform: PlatformNode };
const edgeTypes = { animated: AnimatedEdge };

/* ── Step order for header pills ───────────────────────────────── */

const STEP_ORDER = ['upload-csv', 'test-plans', 'agent-templates', 'custom-prompts', 'engine', 'qagent', 'judge', 'results'];

const STEP_LABELS: Record<string, string> = {
  'upload-csv': 'Upload',
  'test-plans': 'Plans',
  'agent-templates': 'Templates',
  'custom-prompts': 'Custom',
  engine: 'Engine',
  qagent: 'QAgent',
  judge: 'Judge',
  results: 'Results',
};

/* ── Color mapping for detail card accent ──────────────────────── */

const ACCENT_COLORS: Record<string, { border: string; iconBg: string; iconText: string; bullet: string }> = {
  amber:  { border: 'border-amber-300 dark:border-amber-700', iconBg: 'bg-amber-100 dark:bg-amber-900/50', iconText: 'text-amber-600 dark:text-amber-400', bullet: 'bg-amber-400' },
  purple: { border: 'border-primary-300 dark:border-primary-700', iconBg: 'bg-primary-100 dark:bg-primary-900/50', iconText: 'text-primary-600 dark:text-primary-400', bullet: 'bg-primary-400' },
  blue:   { border: 'border-blue-300 dark:border-blue-700', iconBg: 'bg-blue-100 dark:bg-blue-900/50', iconText: 'text-blue-600 dark:text-blue-400', bullet: 'bg-blue-400' },
  teal:   { border: 'border-teal-300 dark:border-teal-700', iconBg: 'bg-teal-100 dark:bg-teal-900/50', iconText: 'text-teal-600 dark:text-teal-400', bullet: 'bg-teal-400' },
  green:  { border: 'border-success-300 dark:border-success-700', iconBg: 'bg-success-100 dark:bg-success-900/50', iconText: 'text-success-600 dark:text-success-400', bullet: 'bg-success-400' },
  slate:  { border: 'border-surface-300 dark:border-surface-600', iconBg: 'bg-surface-100 dark:bg-surface-800', iconText: 'text-surface-600 dark:text-surface-400', bullet: 'bg-surface-400' },
};

/* ── Page Component ────────────────────────────────────────────── */

export default function HowItWorksPage(): JSX.Element {
  const navigate = useNavigate();
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, , onEdgesChange] = useEdgesState(initialEdges);
  const [focusedNode, setFocusedNode] = useState<string | null>(null);

  // Auto-cycling spotlight: sequentially highlights each node
  const SPOTLIGHT_SEQUENCE = ['user', 'engine', 'upload-csv', 'test-plans', 'agent-templates', 'custom-prompts', 'qagent', 'judge', 'results', 'user'];
  const spotlightIndex = useRef(0);

  useEffect(() => {
    // Don't run spotlight while a detail card is open
    if (focusedNode) return;

    const interval = setInterval(() => {
      const activeId = SPOTLIGHT_SEQUENCE[spotlightIndex.current % SPOTLIGHT_SEQUENCE.length];
      setNodes(prev => prev.map(n => ({
        ...n,
        data: {
          ...n.data,
          active: n.id === activeId,
        },
      })));
      spotlightIndex.current += 1;
    }, 1000);

    return () => clearInterval(interval);
  }, [focusedNode, setNodes]); // eslint-disable-line react-hooks/exhaustive-deps
  const [closing, setClosing] = useState(false);
  const closingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const originRef = useRef<{ x: string; y: string }>({ x: '50%', y: '50%' });
  const containerRef = useRef<HTMLDivElement>(null);

  // Find the node's screen position relative to the flow container
  const captureNodeOrigin = useCallback((nodeId: string) => {
    const el = document.querySelector(`[data-id="${nodeId}"]`);
    const container = containerRef.current;
    if (el && container) {
      const nodeRect = el.getBoundingClientRect();
      const containerRect = container.getBoundingClientRect();
      const x = nodeRect.left + nodeRect.width / 2 - containerRect.left;
      const y = nodeRect.top + nodeRect.height / 2 - containerRect.top;
      originRef.current = { x: `${x}px`, y: `${y}px` };
    } else {
      originRef.current = { x: '50%', y: '50%' };
    }
  }, []);

  const openFocus = useCallback((nodeId: string) => {
    if (closingTimer.current) clearTimeout(closingTimer.current);
    captureNodeOrigin(nodeId);
    setClosing(false);
    setFocusedNode(nodeId);
  }, [captureNodeOrigin]);

  const handleNodeClick = useCallback((_: React.MouseEvent, node: Node) => {
    if (closing) return;
    openFocus(node.id);
  }, [closing, openFocus]);

  const handlePillClick = useCallback((nodeId: string) => {
    if (closing) return;
    if (focusedNode === nodeId) {
      closeFocus();
    } else if (focusedNode) {
      // Switch: pop-out current, then pop-in new
      setClosing(true);
      closingTimer.current = setTimeout(() => {
        captureNodeOrigin(nodeId);
        setClosing(false);
        setFocusedNode(nodeId);
      }, 280);
    } else {
      openFocus(nodeId);
    }
  }, [focusedNode, closing, openFocus, captureNodeOrigin]);

  const closeFocus = useCallback(() => {
    if (closing) return;
    setClosing(true);
    closingTimer.current = setTimeout(() => {
      setFocusedNode(null);
      setClosing(false);
    }, 280);
  }, [closing]);

  const isOverlayVisible = !!(focusedNode);
  const detail = focusedNode ? NODE_DETAILS[focusedNode] : null;
  const accent = detail ? ACCENT_COLORS[detail.color] ?? ACCENT_COLORS.slate : null;

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Compact header */}
      <div className="flex-shrink-0 h-10 px-4 flex items-center justify-between border-b border-surface-200/60 dark:border-surface-700/50 bg-white/80 dark:bg-surface-900/80 backdrop-blur-sm z-10">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/')}
            data-testid="how-it-works-back-button"
            aria-label="Back to home"
            className="p-1 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <h1 className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100">
            How It Works
          </h1>
        </div>

        {/* Step pills */}
        <div className="hidden md:flex items-center gap-1">
          {STEP_ORDER.map((step) => (
            <button
              key={step}
              onClick={() => handlePillClick(step)}
              className={`px-2.5 py-1 text-xs font-semibold rounded-full transition-all duration-300
                ${focusedNode === step
                  ? 'bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300'
                  : 'text-surface-600 dark:text-surface-300 hover:text-surface-800 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800'
                }`}
            >
              {STEP_LABELS[step] ?? step}
            </button>
          ))}
        </div>
      </div>

      {/* Flow diagram + focus overlay */}
      <div className="flex-1 min-h-0 relative" ref={containerRef}>
        {/* Diagram */}
        <div className={`w-full h-full transition-all duration-300 ${isOverlayVisible ? 'blur-sm opacity-40 pointer-events-none' : ''}`}>
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onNodeClick={handleNodeClick}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            fitView
            fitViewOptions={{ padding: 0.06 }}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={false}
            panOnDrag={!isOverlayVisible}
            zoomOnScroll={!isOverlayVisible}
            minZoom={0.3}
            maxZoom={1.5}
            proOptions={{ hideAttribution: true }}
          >
            <Background
              color="currentColor"
              className="text-surface-200/50 dark:text-surface-700/30"
              gap={24}
              size={1}
            />
          </ReactFlow>
        </div>

        {/* Focus overlay — detail card */}
        {isOverlayVisible && detail && accent && (
          <div
            className="absolute inset-0 z-20 flex items-center justify-center"
            onClick={closeFocus}
          >
            <div
              className={`relative max-w-xl w-full mx-4 rounded-2xl border-2 ${accent.border}
                bg-white/95 dark:bg-surface-900/95 backdrop-blur-md shadow-2xl
                ${closing ? 'animate-pop-out' : 'animate-pop-in'}`}
              style={{ transformOrigin: `${originRef.current.x} ${originRef.current.y}` }}
              onClick={(e) => e.stopPropagation()}
            >
              {/* Close button */}
              <button
                onClick={closeFocus}
                className="absolute top-3 right-3 p-1.5 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>

              <div className="p-6">
                {/* Icon + Title */}
                <div className="flex items-center gap-3 mb-4">
                  <div className={`p-3 rounded-xl ${accent.iconBg}`}>
                    {detail.imageSrc ? (
                      <img src={detail.imageSrc} alt={detail.label} className="w-7 h-7 object-contain" />
                    ) : (
                      <detail.icon className={`w-6 h-6 ${accent.iconText}`} />
                    )}
                  </div>
                  <h2 className="text-lg font-bold text-surface-900 dark:text-surface-100">
                    {detail.label}
                  </h2>
                </div>

                {/* Tagline */}
                <p className="text-sm text-surface-600 dark:text-surface-400 mb-5 leading-relaxed">
                  {detail.tagline}
                </p>

                {/* Bullet points */}
                <ul className="space-y-2.5">
                  {detail.bullets.map((bullet, i) => (
                    <li key={i} className="flex items-start gap-2.5">
                      <span className={`w-1.5 h-1.5 rounded-full ${accent.bullet} mt-1.5 flex-shrink-0`} />
                      <span className="text-sm text-surface-700 dark:text-surface-300 leading-relaxed">
                        {bullet.includes(' — ') ? (
                          <>
                            <strong className="text-surface-900 dark:text-surface-100">{bullet.split(' — ')[0]}</strong>
                            {' — '}{bullet.split(' — ').slice(1).join(' — ')}
                          </>
                        ) : bullet}
                      </span>
                    </li>
                  ))}
                </ul>

                {/* Model badges */}
                {detail.modelBadges && (
                  <div className="mt-5 space-y-3">
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-surface-400 dark:text-surface-500">
                      Available Models
                    </span>
                    <div className="space-y-2.5">
                      {detail.modelBadges.map((badge) => {
                        const isAnthropic = badge.provider === 'Anthropic';
                        return (
                          <div key={badge.provider} className="flex items-start gap-2.5">
                            <div className="flex items-center gap-1.5 w-24 flex-shrink-0 pt-0.5">
                              {badge.logoSrc && (
                                <img
                                  src={badge.logoSrc}
                                  alt={badge.provider}
                                  className={`w-6 h-6 object-contain rounded ${
                                    badge.logoVariant === 'dark' ? 'dark:invert' :
                                    badge.logoVariant === 'light' ? 'invert dark:invert-0' : ''
                                  }`}
                                />
                              )}
                              <span className="text-xs font-bold text-surface-700 dark:text-surface-300">
                                {badge.provider}
                              </span>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {badge.models.map((model) => (
                                <span
                                  key={model}
                                  className={`px-2 py-0.5 text-[11px] font-medium rounded-md border ${
                                    isAnthropic
                                      ? 'bg-primary-50 dark:bg-primary-950/50 text-primary-700 dark:text-primary-300 border-primary-200 dark:border-primary-800'
                                      : 'bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                                  }`}
                                >
                                  {model}
                                </span>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
