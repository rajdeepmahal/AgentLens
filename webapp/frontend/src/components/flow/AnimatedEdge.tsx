import { memo } from 'react';
import { getBezierPath, getStraightPath, type EdgeProps } from '@xyflow/react';

interface AnimatedEdgeData {
  emoji?: string;
  label?: string;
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
  const { emoji, label, color, duration = 3, straight = false } = (data ?? {}) as AnimatedEdgeData;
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
        strokeWidth={1.5}
        strokeDasharray="6 4"
        markerEnd={markerEnd as string}
        style={{ opacity: 0.3 }}
      />

      {/* Animated dash overlay */}
      <path
        d={edgePath}
        fill="none"
        stroke={strokeColor}
        strokeWidth={1.5}
        strokeDasharray="6 4"
        markerEnd={markerEnd as string}
        style={{ opacity: 0.6 }}
      >
        <animate
          attributeName="stroke-dashoffset"
          from="0"
          to="-20"
          dur="0.8s"
          repeatCount="indefinite"
        />
      </path>

      {/* Traveling emoji + label */}
      {emoji && (
        <g>
          {label && (
            <>
              <rect
                rx="5"
                ry="5"
                width={label.length * 5 + 22}
                height="16"
                x={-(label.length * 5 + 22) / 2}
                y="-8"
                fill={strokeColor}
                stroke={strokeColor}
                strokeWidth="3"
                paintOrder="stroke"
                opacity="1"
                style={{ filter: 'drop-shadow(0 2px 4px rgba(0,0,0,0.5))' }}
              >
                <animateMotion
                  dur={`${duration}s`}
                  repeatCount="indefinite"
                  path={edgePath}
                />
              </rect>
              <text
                fontSize="7"
                fontWeight="600"
                fill="white"
                dominantBaseline="central"
                textAnchor="middle"
              >
                <animateMotion
                  dur={`${duration}s`}
                  repeatCount="indefinite"
                  path={edgePath}
                />
                {emoji} {label}
              </text>
            </>
          )}
          {!label && (
            <text
              fontSize="12"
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
          )}
        </g>
      )}
    </>
  );
}

export default memo(AnimatedEdge);
