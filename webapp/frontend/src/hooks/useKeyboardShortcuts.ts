import { useEffect, useCallback } from 'react';

interface UseKeyboardShortcutsParams {
  enabled: boolean;
  criteriaCount: number;
  focusedCriterionIndex: number;
  onFocusCriterion: (index: number) => void;
  onAgree: (criterionIndex: number) => void;
  onDisagree: (criterionIndex: number) => void;
  onEscape: () => void;
}

export function useKeyboardShortcuts({
  enabled,
  criteriaCount,
  focusedCriterionIndex,
  onFocusCriterion,
  onAgree,
  onDisagree,
  onEscape,
}: UseKeyboardShortcutsParams): void {
  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (!enabled || criteriaCount === 0) return;

      // Don't intercept when typing in inputs (except Escape)
      const tag = (e.target as HTMLElement)?.tagName?.toLowerCase();
      const isInput = tag === 'input' || tag === 'textarea' || tag === 'select';

      if (e.key === 'Escape') {
        e.preventDefault();
        onEscape();
        return;
      }

      if (isInput) return;

      switch (e.key.toLowerCase()) {
        case 'j':
        case 'arrowdown': {
          e.preventDefault();
          const next = focusedCriterionIndex < criteriaCount - 1 ? focusedCriterionIndex + 1 : focusedCriterionIndex;
          onFocusCriterion(next);
          break;
        }
        case 'k':
        case 'arrowup': {
          e.preventDefault();
          const prev = focusedCriterionIndex > 0 ? focusedCriterionIndex - 1 : 0;
          onFocusCriterion(prev);
          break;
        }
        case 'a': {
          e.preventDefault();
          if (focusedCriterionIndex >= 0 && focusedCriterionIndex < criteriaCount) {
            onAgree(focusedCriterionIndex);
          }
          break;
        }
        case 'x': {
          e.preventDefault();
          if (focusedCriterionIndex >= 0 && focusedCriterionIndex < criteriaCount) {
            onDisagree(focusedCriterionIndex);
          }
          break;
        }
      }
    },
    [enabled, criteriaCount, focusedCriterionIndex, onFocusCriterion, onAgree, onDisagree, onEscape]
  );

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [handleKeyDown]);
}
