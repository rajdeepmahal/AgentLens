export interface VariableDef {
  key: string;
  label: string;
  placeholder: string;
  autoDefault?: () => string;
}

function computeNextQuarter(): string {
  const quarter = Math.floor(new Date().getMonth() / 3) + 1;
  return `Q${quarter === 4 ? 1 : quarter + 1}`;
}

export const VARIABLE_DEFINITIONS: VariableDef[] = [
  { key: 'Company Name', label: 'Company Name', placeholder: 'e.g. Freshworks' },
  {
    key: 'current year',
    label: 'Current Year',
    placeholder: String(new Date().getFullYear()),
    autoDefault: () => String(new Date().getFullYear()),
  },
  {
    key: 'prior year',
    label: 'Prior Year',
    placeholder: String(new Date().getFullYear() - 1),
    autoDefault: () => String(new Date().getFullYear() - 1),
  },
  {
    key: 'next quarter',
    label: 'Next Quarter',
    placeholder: computeNextQuarter(),
    autoDefault: computeNextQuarter,
  },
  { key: 'city', label: 'City', placeholder: 'e.g. San Jose' },
  { key: 'Competitor Company', label: 'Competitor Company', placeholder: 'e.g. Zendesk' },
  { key: 'Other Ticker', label: 'Other Ticker', placeholder: 'e.g. CRM' },
  {
    key: 'Different Company on Different Site',
    label: 'Other Company',
    placeholder: 'e.g. Alphabet',
  },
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
