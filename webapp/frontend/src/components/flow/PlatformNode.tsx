import { memo } from 'react';
import { type NodeProps } from '@xyflow/react';

interface PlatformNodeData {
  label: string;
  width: number;
  height: number;
  [key: string]: unknown;
}

function PlatformNode({ data }: NodeProps): JSX.Element {
  const { label, width, height } = data as PlatformNodeData;

  return (
    <div
      style={{ width, height }}
      className="rounded-2xl border-2 border-dashed border-primary-300/60 dark:border-primary-700/60 bg-primary-50/20 dark:bg-primary-950/20 pointer-events-none"
    >
      <div className="absolute bottom-3 left-4 flex items-center gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-primary-400/70 dark:text-primary-500/70">
          {label}
        </span>
      </div>
    </div>
  );
}

export default memo(PlatformNode);
