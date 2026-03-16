import { useState, useRef, useCallback } from 'react';

interface TooltipProps {
  text: string;
  children: React.ReactNode;
  position?: 'top' | 'bottom';
  delay?: number;
}

export default function Tooltip({ text, children, position = 'top', delay = 200 }: TooltipProps): JSX.Element {
  const [visible, setVisible] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const show = useCallback((): void => {
    timerRef.current = setTimeout(() => setVisible(true), delay);
  }, [delay]);

  const hide = useCallback((): void => {
    if (timerRef.current) clearTimeout(timerRef.current);
    setVisible(false);
  }, []);

  return (
    <div className="relative inline-flex" onMouseEnter={show} onMouseLeave={hide}>
      {children}
      {visible && (
        <div
          className={`
            absolute z-50 px-3 py-2 min-w-[250px] max-w-sm w-max
            text-xs leading-relaxed font-medium
            text-surface-100 dark:text-surface-200
            bg-surface-800 dark:bg-surface-700
            rounded-lg shadow-lg shadow-black/20 dark:shadow-black/40
            pointer-events-none
            animate-fade-in
            ${position === 'top'
              ? 'bottom-full mb-2 left-1/2 -translate-x-1/2'
              : 'top-full mt-2 left-1/2 -translate-x-1/2'
            }
          `}
        >
          {text}
          <div
            className={`
              absolute left-1/2 -translate-x-1/2 w-0 h-0
              border-[5px] border-transparent
              ${position === 'top'
                ? 'top-full border-t-surface-800 dark:border-t-surface-700'
                : 'bottom-full border-b-surface-800 dark:border-b-surface-700'
              }
            `}
          />
        </div>
      )}
    </div>
  );
}
