export interface VariableDef {
  key: string;
  label: string;
  placeholder: string;
  autoDefault?: () => string;
}

export const VARIABLE_DEFINITIONS: VariableDef[] = [
  { key: 'Company Name', label: 'Company Name', placeholder: 'e.g. Freshworks' },
];

/** Returns auto-populated defaults for variables that have computed values. */
export function getDefaultVariableValues(): Record<string, string> {
  const defaults: Record<string, string> = {};
  for (const def of VARIABLE_DEFINITIONS) {
    if (def.autoDefault) defaults[def.key] = def.autoDefault();
  }
  return defaults;
}

/** Replaces all [Variable Name] tokens in text with configured values. */
export function substituteVariables(text: string, values: Record<string, string>): string {
  let result = text;
  for (const [key, value] of Object.entries(values)) {
    if (value) {
      result = result.replace(new RegExp(`\\[${escapeRegex(key)}\\]`, 'g'), value);
    }
  }
  return result;
}

/** Returns all unresolved [Variable Name] tokens in text (those with no configured value). */
export function findUnresolvedVariables(text: string, values: Record<string, string>): string[] {
  const matches = text.match(/\[[^\]]+\]/g) ?? [];
  return [
    ...new Set(
      matches.filter(token => {
        const key = token.slice(1, -1);
        return !Object.prototype.hasOwnProperty.call(values, key);
      }),
    ),
  ];
}

/** Scans all questions in a test plan and returns the unique variable keys present. */
export function detectUsedVariables(questions: string[]): string[] {
  const found = new Set<string>();
  for (const q of questions) {
    const tokens = q.match(/\[[^\]]+\]/g) ?? [];
    for (const t of tokens) found.add(t.slice(1, -1));
  }
  return [...found];
}

function escapeRegex(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
