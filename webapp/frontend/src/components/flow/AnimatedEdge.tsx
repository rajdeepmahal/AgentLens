import { memo } from 'react';
import { getBezierPath, getStraightPath, type EdgeProps } from '@xyflow/react';

interface AnimatedEdgeData {
  emoji?: string;
  color?: string;
  duration?: number;
  straight?: boolean;
  [key: string]: unknown;
}

function AnimatedEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style,
  markerEnd,
  data,
}: EdgeProps): JSX.Element {
  const { emoji, color, duration = 3, straight = false } = (data ?? {}) as AnimatedEdgeData;
  const strokeColor = color ?? (style as Record<string, string>)?.stroke ?? '#8b5cf6';

  const [edgePath] = straight
    ? getStraightPath({ sourceX, sourceY, targetX, targetY })
    : getBezierPath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition });

  return (
    <>
      {/* Base dashed edge */}
      <path
        id={id}
        d={edgePath}
        fill="none"
        stroke={strokeColor}
        strokeWidth={2}
        strokeDasharray="6 4"
        markerEnd={markerEnd as string}
        style={{ opacity: 0.5 }}
      />

      {/* Animated dash overlay */}
      <path
        d={edgePath}
        fill="none"
        stroke={strokeColor}
        strokeWidth={2}
        strokeDasharray="6 4"
        markerEnd={markerEnd as string}
      >
        <animate
          attributeName="stroke-dashoffset"
          from="0"
          to="-20"
          dur="0.8s"
          repeatCount="indefinite"
        />
      </path>

      {/* Traveling emoji */}
      {emoji && (
        <g>
          <text
            fontSize="14"
            dominantBaseline="central"
            textAnchor="middle"
            style={{ filter: 'drop-shadow(0 1px 2px rgba(0,0,0,0.3))' }}
          >
            <animateMotion
              dur={`${duration}s`}
              repeatCount="indefinite"
              path={edgePath}
            />
            {emoji}
          </text>
        </g>
      )}
    </>
  );
}

export default memo(AnimatedEdge);
