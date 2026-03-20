import { useEffect, useState } from 'react';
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
import { ArrowLeft } from 'lucide-react';
import PipelineNode from '../components/flow/PipelineNode';

/* ── Node positions (left → right, top → bottom) ──────────────── */

const initialNodes: Node[] = [
  // ── Layer 1: User Input Methods ──
  {
    id: 'upload-csv',
    type: 'pipeline',
    position: { x: 0, y: 0 },
    data: {
      label: 'Upload Scenarios',
      icon: 'upload',
      description: 'Bulk-load prompts and criteria from a CSV file',
      color: 'amber',
      small: true,
    },
  },
  {
    id: 'test-plans',
    type: 'pipeline',
    position: { x: 0, y: 120 },
    data: {
      label: 'Pre-Built Test Plans',
      icon: 'clipboard',
      description: 'Standardized test suites — Ownership, Fundamentals, etc.',
      color: 'amber',
      small: true,
    },
  },
  {
    id: 'agent-templates',
    type: 'pipeline',
    position: { x: 0, y: 240 },
    data: {
      label: 'Agent Templates',
      icon: 'template',
      description: 'Pre-configured QAgent workflow templates',
      color: 'amber',
      small: true,
    },
  },
  {
    id: 'custom-prompts',
    type: 'pipeline',
    position: { x: 0, y: 360 },
    data: {
      label: 'Custom Prompts',
      icon: 'pen',
      description: 'Write your own prompts with custom judge criteria',
      color: 'amber',
      small: true,
    },
  },
  {
    id: 'files',
    type: 'pipeline',
    position: { x: 0, y: 480 },
    data: {
      label: 'File Attachments',
      icon: 'paperclip',
      description: 'EDS Upload — PDF, CSV, text for context-aware testing',
      color: 'slate',
      small: true,
    },
  },

  // ── Layer 2: AgentLens Engine ──
  {
    id: 'config',
    type: 'pipeline',
    position: { x: 400, y: 0 },
    data: {
      label: 'Configuration',
      icon: 'settings',
      description: 'Environment, Credentials, Org Metadata, LLM Judge Model',
      color: 'slate',
      small: true,
    },
  },
  {
    id: 'engine',
    type: 'pipeline',
    position: { x: 400, y: 220 },
    data: {
      label: 'AgentLens Engine',
      icon: 'cpu',
      description: 'Parallel Workers, Test Orchestration, Real-Time WebSocket Updates',
      color: 'purple',
      highlight: true,
    },
  },

  // ── Layer 3: External Services ──
  {
    id: 'qagent',
    type: 'pipeline',
    position: { x: 750, y: 110 },
    data: {
      label: 'QAgent API',
      icon: 'bot',
      description: 'Dev / Stage / Prod — AI Partner API',
      color: 'blue',
    },
  },
  {
    id: 'judge',
    type: 'pipeline',
    position: { x: 750, y: 350 },
    data: {
      label: 'Judge LLM',
      icon: 'scale',
      description: 'GPT-4o Mini, Claude Haiku, Claude Sonnet, Claude Opus',
      color: 'teal',
    },
  },

  // ── Layer 4: Output ──
  {
    id: 'results',
    type: 'pipeline',
    position: { x: 1100, y: 220 },
    data: {
      label: 'Results Dashboard',
      icon: 'chart',
      description: 'Pass/Fail Scores, Criteria Breakdown, Run Comparison',
      color: 'green',
    },
  },
];

/* ── Edge definitions ──────────────────────────────────────────── */

const baseEdgeStyle = {
  strokeWidth: 2,
  stroke: '#8b5cf6',
};

const inputEdgeStyle = { ...baseEdgeStyle, stroke: '#f59e0b' };
const inputMarker = { type: MarkerType.ArrowClosed as const, color: '#f59e0b', width: 14, height: 14 };

const initialEdges: Edge[] = [
  {
    id: 'csv-engine',
    source: 'upload-csv',
    target: 'engine',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: inputEdgeStyle,
    markerEnd: inputMarker,
  },
  {
    id: 'plans-engine',
    source: 'test-plans',
    target: 'engine',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: inputEdgeStyle,
    label: 'Prompts & Criteria',
    labelStyle: { fill: '#9ca3af', fontSize: 10, fontWeight: 600 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: inputMarker,
  },
  {
    id: 'templates-engine',
    source: 'agent-templates',
    target: 'engine',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: inputEdgeStyle,
    markerEnd: inputMarker,
  },
  {
    id: 'custom-engine',
    source: 'custom-prompts',
    target: 'engine',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: inputEdgeStyle,
    markerEnd: inputMarker,
  },
  {
    id: 'files-engine',
    source: 'files',
    target: 'engine',
    sourceHandle: 'right',
    targetHandle: 'bottom',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#64748b' },
    label: 'Documents',
    labelStyle: { fill: '#9ca3af', fontSize: 9, fontWeight: 500 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#64748b', width: 14, height: 14 },
  },
  {
    id: 'config-engine',
    source: 'config',
    target: 'engine',
    sourceHandle: 'bottom',
    targetHandle: 'top',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#64748b' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#64748b', width: 14, height: 14 },
  },
  {
    id: 'engine-qagent',
    source: 'engine',
    target: 'qagent',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#8b5cf6' },
    label: 'Test Execution',
    labelStyle: { fill: '#9ca3af', fontSize: 10, fontWeight: 600 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#8b5cf6', width: 16, height: 16 },
  },
  {
    id: 'qagent-judge',
    source: 'qagent',
    target: 'judge',
    sourceHandle: 'bottom',
    targetHandle: 'top',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#3b82f6' },
    label: 'Agent Response',
    labelStyle: { fill: '#9ca3af', fontSize: 10, fontWeight: 600 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#3b82f6', width: 16, height: 16 },
  },
  {
    id: 'engine-judge',
    source: 'engine',
    target: 'judge',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#14b8a6' },
    label: 'Criteria + Response',
    labelStyle: { fill: '#9ca3af', fontSize: 10, fontWeight: 600 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#14b8a6', width: 16, height: 16 },
  },
  {
    id: 'judge-results',
    source: 'judge',
    target: 'results',
    sourceHandle: 'right',
    targetHandle: 'left',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#22c55e' },
    label: 'Scored Evaluation',
    labelStyle: { fill: '#9ca3af', fontSize: 10, fontWeight: 600 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#22c55e', width: 16, height: 16 },
  },
  {
    id: 'qagent-results',
    source: 'qagent',
    target: 'results',
    sourceHandle: 'right',
    targetHandle: 'top',
    animated: true,
    style: { ...baseEdgeStyle, stroke: '#3b82f6', strokeDasharray: '6 3' },
    label: 'Raw Response',
    labelStyle: { fill: '#6b7280', fontSize: 9, fontWeight: 500 },
    labelBgStyle: { fill: 'transparent' },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#3b82f6', width: 14, height: 14 },
  },
];

/* ── Custom node types ─────────────────────────────────────────── */

const nodeTypes: NodeTypes = {
  pipeline: PipelineNode,
};

/* ── Step-by-step highlight animation ──────────────────────────── */

const STEP_ORDER = ['upload-csv', 'test-plans', 'agent-templates', 'custom-prompts', 'files', 'config', 'engine', 'qagent', 'judge', 'results'];
const STEP_INTERVAL = 2000;

/* ── Page Component ────────────────────────────────────────────── */

export default function HowItWorksPage(): JSX.Element {
  const navigate = useNavigate();
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, , onEdgesChange] = useEdgesState(initialEdges);
  const [activeStep, setActiveStep] = useState(0);

  // Cycle through steps
  useEffect(() => {
    const interval = setInterval(() => {
      setActiveStep(prev => (prev + 1) % STEP_ORDER.length);
    }, STEP_INTERVAL);
    return () => clearInterval(interval);
  }, []);

  // Update node active state
  useEffect(() => {
    setNodes(nds =>
      nds.map(n => ({
        ...n,
        data: { ...n.data, active: n.id === STEP_ORDER[activeStep] },
      }))
    );
  }, [activeStep, setNodes]);

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Compact header */}
      <div className="flex-shrink-0 h-10 px-4 flex items-center justify-between border-b border-surface-200/60 dark:border-surface-700/50 bg-white/80 dark:bg-surface-900/80 backdrop-blur-sm">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/')}
            className="p-1 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <h1 className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100">
            How It Works
          </h1>
          <span className="text-[10px] text-surface-400 dark:text-surface-500 hidden sm:inline">
            AgentLens AI Agent Testing Pipeline
          </span>
        </div>

        {/* Step pills */}
        <div className="hidden md:flex items-center gap-1">
          {STEP_ORDER.map((step, i) => (
            <button
              key={step}
              onClick={() => setActiveStep(i)}
              className={`px-2 py-0.5 text-[10px] font-semibold rounded-full transition-all duration-300
                ${activeStep === i
                  ? 'bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300'
                  : 'text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                }`}
            >
              {
                step === 'upload-csv' ? 'Upload' :
                step === 'test-plans' ? 'Plans' :
                step === 'agent-templates' ? 'Templates' :
                step === 'custom-prompts' ? 'Custom' :
                step === 'qagent' ? 'QAgent' :
                step === 'judge' ? 'Judge' :
                step
              }
            </button>
          ))}
        </div>
      </div>

      {/* Flow diagram — takes all remaining space */}
      <div className="flex-1 min-h-0">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.06 }}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable={false}
          panOnDrag
          zoomOnScroll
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
    </div>
  );
}

