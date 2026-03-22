import { memo } from 'react';
import { type NodeProps } from '@xyflow/react';

interface HeadlineNodeData {
  title: string;
  subtitle: string;
  [key: string]: unknown;
}

function HeadlineNode({ data }: NodeProps): JSX.Element {
  const { title, subtitle } = data as HeadlineNodeData;

  return (
    <div className="text-center px-6 py-3 select-none pointer-events-none">
      <h2 className="text-2xl font-bold text-surface-800 dark:text-surface-100 leading-snug">
        {title}
      </h2>
      {subtitle && (
        <p className="text-xs text-surface-500 dark:text-surface-400 mt-1">
          {subtitle}
        </p>
      )}
    </div>
  );
}

export default memo(HeadlineNode);
