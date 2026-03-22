import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import { Settings } from 'lucide-react';

interface PlatformNodeData {
  label: string;
  width: number;
  height: number;
  imageSrc?: string;
  [key: string]: unknown;
}

function PlatformNode({ data }: NodeProps): JSX.Element {
  const { label, width, height, imageSrc } = data as PlatformNodeData;

  return (
    <>
      <Handle type="target" position={Position.Left} id="left" className="!bg-transparent !w-0 !h-0 !border-0" />
      <Handle type="target" position={Position.Right} id="target-right" className="!bg-transparent !w-0 !h-0 !border-0" />
      <Handle type="source" position={Position.Right} id="right" className="!bg-transparent !w-0 !h-0 !border-0" />

      <div
        style={{ width, height }}
        className="relative rounded-2xl border-2 border-primary-400/50 dark:border-primary-600/50 bg-primary-100/30 dark:bg-primary-900/20 cursor-pointer hover:border-primary-400 dark:hover:border-primary-500 transition-colors"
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
          <Settings className="w-5 h-5 text-amber-400 animate-spin hover:scale-125 hover:text-amber-300 transition-transform" style={{ animationDuration: '8s' }} />
        </div>
      </div>
    </>
  );
}

export default memo(PlatformNode);
