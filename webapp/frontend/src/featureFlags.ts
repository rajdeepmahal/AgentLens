/**
 * Feature Flags
 *
 * Centralized toggles for in-progress features.
 * Set to `true` to enable, `false` to disable with a "Coming Soon" placeholder.
 */

export const FEATURE_FLAGS = {
  /** Ground Truth / Factual Grounding evaluation mode */
  GROUND_TRUTH_ENABLED: false,
  /** Animated "How It Works" architecture page */
  HOW_IT_WORKS_ENABLED: true,
} as const;
