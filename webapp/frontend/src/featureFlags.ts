/**
 * Feature Flags
 *
 * Centralized toggles for in-progress features.
 * Set to `true` to enable, `false` to disable with a "Coming Soon" placeholder.
 */

export const FEATURE_FLAGS = {
  /** Ground Truth / Factual Grounding evaluation mode */
  GROUND_TRUTH_ENABLED: true,
  /** Animated "How It Works" architecture page */
  HOW_IT_WORKS_ENABLED: true,
  /** Deep Eval: Auto-CoT evaluation sub-steps for improved judge accuracy */
  DEEP_EVAL_ENABLED: true,
  /** Human Annotation: Per-criterion annotation and override of AI verdicts */
  HUMAN_ANNOTATION_ENABLED: false,
  /** Security Test Plans: Red Team adversarial testing via LangWatch RedTeamAgent */
  SECURITY_TEST_PLANS_ENABLED: true,
  /** IR Chat: Structured evaluation of the studio-ir-knowledge chat API */
  IR_CHAT_ENABLED: true,
} as const;
