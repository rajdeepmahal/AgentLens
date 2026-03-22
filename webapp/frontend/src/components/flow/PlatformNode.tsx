import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import { Settings } from 'lucide-react';

interface PlatformNodeData {
  label: string;
  width: number;
  height: number;
  imageSrc?: string;
  active?: boolean;
  [key: string]: unknown;
}

function PlatformNode({ data }: NodeProps): JSX.Element {
  const { label, width, height, imageSrc, active } = data as PlatformNodeData;

  return (
    <>
      <Handle type="target" position={Position.Left} id="left" className="!bg-transparent !w-0 !h-0 !border-0" />
      <Handle type="target" position={Position.Right} id="target-right" className="!bg-transparent !w-0 !h-0 !border-0" />
      <Handle type="source" position={Position.Right} id="right" className="!bg-transparent !w-0 !h-0 !border-0" />

      <div
        style={{ width, height }}
        className={`relative rounded-2xl border-2 bg-primary-100/30 dark:bg-primary-900/20 cursor-pointer transition-all duration-500
          ${active
            ? 'border-primary-400 dark:border-primary-500 shadow-lg shadow-primary-400/30 dark:shadow-primary-600/30'
            : 'border-primary-400/50 dark:border-primary-600/50 hover:border-primary-400 dark:hover:border-primary-500'
          }`}
      >
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            {imageSrc && (
              <img src={imageSrc} alt={label} className="w-9 h-9 object-contain" />
            )}
            <span className="text-base font-bold uppercase tracking-wider text-primary-600 dark:text-primary-300 whitespace-nowrap">
              {label}
            </span>
          </div>
          <Settings className={`animate-spin hover:scale-125 transition-all duration-500
            ${active ? 'w-7 h-7 text-amber-300 scale-125 drop-shadow-[0_0_8px_rgba(251,191,36,0.7)]' : 'w-5 h-5 text-amber-400 hover:text-amber-300'}`}
            style={{ animationDuration: active ? '2s' : '8s' }} />
        </div>
      </div>
    </>
  );
}

export default memo(PlatformNode);
