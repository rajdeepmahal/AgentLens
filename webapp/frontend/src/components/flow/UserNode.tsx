import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import { UserRound } from 'lucide-react';

interface UserNodeData {
  label: string;
  [key: string]: unknown;
}

function UserNode({ data }: NodeProps): JSX.Element {
  const { label } = data as UserNodeData;

  return (
    <>
      <Handle type="source" position={Position.Right} id="right" className="!bg-surface-300 dark:!bg-surface-600 !w-2 !h-2 !border-0" />

      <div className="flex flex-col items-center gap-2 px-4 py-3 select-none">
        <div className="w-12 h-12 rounded-full bg-gradient-to-br from-primary-400 to-indigo-500 flex items-center justify-center shadow-lg">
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
