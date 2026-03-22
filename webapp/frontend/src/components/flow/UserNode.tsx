import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import { UserRound } from 'lucide-react';

interface UserNodeData {
  label: string;
  active?: boolean;
  [key: string]: unknown;
}

function UserNode({ data }: NodeProps): JSX.Element {
  const { label, active } = data as UserNodeData;

  return (
    <>
      <Handle type="source" position={Position.Right} id="right" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />
      <Handle type="target" position={Position.Bottom} id="target-bottom" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />

      <div className="flex flex-col items-center gap-2 px-4 py-3 select-none">
        <div className={`w-12 h-12 rounded-full bg-gradient-to-br from-primary-400 to-indigo-500 flex items-center justify-center transition-all duration-500
          ${active ? 'shadow-xl shadow-primary-400/60 scale-110 ring-2 ring-primary-300 dark:ring-primary-500' : 'shadow-lg scale-100'}`}>
          <UserRound className="w-6 h-6 text-white" />
        </div>
        <span className="text-xs font-bold text-surface-700 dark:text-surface-300 uppercase tracking-wide">
          {label}
        </span>
      </div>
    </>
  );
}

export default memo(UserNode);
