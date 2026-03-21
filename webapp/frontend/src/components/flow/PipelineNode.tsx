import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import {
  Edit3,
  Paperclip,
  Cpu,
  Settings2,
  Bot,
  Scale,
  BarChart3,
  Upload,
  ClipboardList,
  LayoutTemplate,
  PenLine,
} from 'lucide-react';

const ICON_MAP: Record<string, React.ElementType> = {
  edit: Edit3,
  paperclip: Paperclip,
  cpu: Cpu,
  settings: Settings2,
  bot: Bot,
  scale: Scale,
  chart: BarChart3,
  upload: Upload,
  clipboard: ClipboardList,
  template: LayoutTemplate,
  pen: PenLine,
};

const COLOR_MAP: Record<string, {
  bg: string;
  border: string;
  icon: string;
  glow: string;
  activeBorder: string;
}> = {
  amber: {
    bg: 'bg-amber-50 dark:bg-amber-950/40',
    border: 'border-amber-200 dark:border-amber-800',
    icon: 'text-amber-600 dark:text-amber-400',
    glow: 'shadow-amber-200/50 dark:shadow-amber-900/50',
    activeBorder: 'border-amber-400 dark:border-amber-500',
  },
  purple: {
    bg: 'bg-primary-50 dark:bg-primary-950/40',
    border: 'border-primary-200 dark:border-primary-800',
    icon: 'text-primary-600 dark:text-primary-400',
    glow: 'shadow-primary-300/50 dark:shadow-primary-800/50',
    activeBorder: 'border-primary-400 dark:border-primary-500',
  },
  blue: {
    bg: 'bg-blue-50 dark:bg-blue-950/40',
    border: 'border-blue-200 dark:border-blue-800',
    icon: 'text-blue-600 dark:text-blue-400',
    glow: 'shadow-blue-200/50 dark:shadow-blue-900/50',
    activeBorder: 'border-blue-400 dark:border-blue-500',
  },
  teal: {
    bg: 'bg-teal-50 dark:bg-teal-950/40',
    border: 'border-teal-200 dark:border-teal-800',
    icon: 'text-teal-600 dark:text-teal-400',
    glow: 'shadow-teal-200/50 dark:shadow-teal-900/50',
    activeBorder: 'border-teal-400 dark:border-teal-500',
  },
  green: {
    bg: 'bg-success-50 dark:bg-success-950/40',
    border: 'border-success-200 dark:border-success-800',
    icon: 'text-success-600 dark:text-success-400',
    glow: 'shadow-success-200/50 dark:shadow-success-900/50',
    activeBorder: 'border-success-400 dark:border-success-500',
  },
  slate: {
    bg: 'bg-surface-50 dark:bg-surface-800/60',
    border: 'border-surface-200 dark:border-surface-700',
    icon: 'text-surface-500 dark:text-surface-400',
    glow: 'shadow-surface-200/50 dark:shadow-surface-800/50',
    activeBorder: 'border-surface-400 dark:border-surface-500',
  },
};

interface PipelineNodeData {
  label: string;
  icon: string;
  description: string;
  color: string;
  small?: boolean;
  highlight?: boolean;
  active?: boolean;
  imageSrc?: string;
  wide?: boolean;
  [key: string]: unknown;
}

function PipelineNode({ data }: NodeProps): JSX.Element {
  const { label, icon, description, color, small, highlight, active, imageSrc } = data as PipelineNodeData;
  const colors = COLOR_MAP[color] ?? COLOR_MAP.slate;
  const Icon = ICON_MAP[icon] ?? Cpu;

  const isActive = active;
  const wide = (data as PipelineNodeData).wide;
  const width = small ? 'w-52' : (highlight || wide) ? 'w-64' : 'w-56';

  return (
    <>
      {/* Target handles (incoming edges) */}
      <Handle type="target" position={Position.Left} id="left" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="target" position={Position.Top} id="top" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="target" position={Position.Bottom} id="target-bottom" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="target" position={Position.Right} id="target-right" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      {/* Source handles (outgoing edges) */}
      <Handle type="source" position={Position.Right} id="right" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="source" position={Position.Left} id="source-left" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="source" position={Position.Bottom} id="bottom" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="source" position={Position.Top} id="source-top" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />

      {/* Node card */}
      <div
        className={`${width} rounded-xl border-2 ${isActive ? colors.activeBorder : colors.border} ${colors.bg}
          backdrop-blur-sm transition-all duration-300 ease-out cursor-pointer
          ${isActive ? `shadow-lg ${colors.glow} scale-105` : 'shadow-sm scale-100 hover:shadow-md hover:scale-[1.03] hover:border-primary-400 dark:hover:border-primary-500'}
          ${highlight ? 'ring-1 ring-primary-200/50 dark:ring-primary-800/50' : ''}
        `}
      >
        <div className={`${small ? 'px-3 py-2.5' : 'px-4 py-3.5'}`}>
          {/* Icon + Title */}
          <div className="flex items-center gap-2.5">
            <div className={`${small ? 'p-1.5' : 'p-2'} rounded-lg ${colors.bg} border ${colors.border}
              transition-all duration-500 ${isActive ? 'scale-110' : ''} animate-float`}
              style={{ animationDelay: `${(label.charCodeAt(0) % 5) * 0.4}s` }}>
              {imageSrc ? (
                <img src={imageSrc} alt={label} className={`${small ? 'w-3.5 h-3.5' : 'w-7 h-7'} object-contain`} />
              ) : (
                <Icon className={`${small ? 'w-3.5 h-3.5' : 'w-4.5 h-4.5'} ${colors.icon} transition-colors`} />
              )}
            </div>
            <div className="min-w-0">
              <h3 className={`${small ? 'text-xs' : 'text-sm'} font-bold text-surface-800 dark:text-surface-100 leading-tight`}>
                {label}
              </h3>
            </div>
          </div>

          {/* Description */}
          <p className={`${small ? 'text-[10px] mt-1.5' : 'text-[11px] mt-2'} text-surface-500 dark:text-surface-400 leading-relaxed`}>
            {description}
          </p>
        </div>

        {/* Active pulse indicator */}
        {isActive && (
          <div className="absolute -top-1 -right-1">
            <span className="relative flex h-3 w-3">
              <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${
                color === 'amber' ? 'bg-amber-400' :
                color === 'purple' ? 'bg-primary-400' :
                color === 'blue' ? 'bg-blue-400' :
                color === 'teal' ? 'bg-teal-400' :
                color === 'green' ? 'bg-success-400' :
                'bg-surface-400'
              }`} />
              <span className={`relative inline-flex rounded-full h-3 w-3 ${
                color === 'amber' ? 'bg-amber-500' :
                color === 'purple' ? 'bg-primary-500' :
                color === 'blue' ? 'bg-blue-500' :
                color === 'teal' ? 'bg-teal-500' :
                color === 'green' ? 'bg-success-500' :
                'bg-surface-500'
              }`} />
            </span>
          </div>
        )}
      </div>
    </>
  );
}

export default memo(PipelineNode);
