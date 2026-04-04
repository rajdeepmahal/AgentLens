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
  /** Deep Eval: Auto-CoT evaluation sub-steps for improved judge accuracy */
  DEEP_EVAL_ENABLED: true,
  /** Human Annotation: Per-criterion annotation and override of AI verdicts */
  HUMAN_ANNOTATION_ENABLED: false,
<<<<<<< HEAD
  /** Security Test Plans: Red-team attack testing against the agent */
=======
  /** Security Test Plans: Red Team adversarial testing via LangWatch scenario */
>>>>>>> worktree-agent-a7e886ac
  SECURITY_TEST_PLANS_ENABLED: false,
} as const;
