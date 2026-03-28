/**
 * Formats raw judge reasoning text into structured, readable sections.
 *
 * Parses common patterns from LLM output:
 * - Numbered sections (1. Title / 1) Title)
 * - Bullet points (- item / * item)
 * - FAILURE_TYPE labels
 * - Bold markers (**text**)
 * - Checkmarks and crosses
 */

interface JudgeReasoningProps {
  text: string;
}

interface Section {
  title: string;
  body: string[];
}

function parseSections(text: string): Section[] {
  const lines = text.split('\n');
  const sections: Section[] = [];
  let currentSection: Section | null = null;

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) continue;

    // Detect numbered section headers: "1. TITLE", "1) TITLE", "1: TITLE"
    const sectionMatch = trimmed.match(/^(\d+)[.):\s]+\s*(.+)/);
    if (sectionMatch) {
      const potentialTitle = sectionMatch[2].replace(/\*\*/g, '').trim();
      // Only treat as section header if the title is short (< 80 chars)
      // and looks like a heading (mostly uppercase or title case)
      const isHeading = potentialTitle.length < 80 && (
        potentialTitle === potentialTitle.toUpperCase() ||
        /^[A-Z][A-Z &]+/.test(potentialTitle) ||
        /^(Relevant|Faithful|Criteria|Failure|Summary|Conclusion)/i.test(potentialTitle)
      );
      if (isHeading) {
        currentSection = { title: potentialTitle, body: [] };
        sections.push(currentSection);
        continue;
      }
    }

    if (currentSection) {
      currentSection.body.push(trimmed);
    } else {
      // Lines before any section header go into an intro section
      if (sections.length === 0 || sections[0].title !== '') {
        sections.unshift({ title: '', body: [] });
      }
      sections[0].body.push(trimmed);
    }
  }

  return sections;
}

function formatLine(line: string): JSX.Element {
  // FAILURE_TYPE label
  if (/FAILURE_TYPE:\s*(OBJECTIVE|SUBJECTIVE)/i.test(line)) {
    const match = line.match(/FAILURE_TYPE:\s*(OBJECTIVE|SUBJECTIVE)/i)!;
    const type = match[1].toUpperCase();
    const isObjective = type === 'OBJECTIVE';
    return (
      <div className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold ${
        isObjective
          ? 'bg-danger-50 text-danger-700 border border-danger-200'
          : 'bg-warning-50 text-warning-700 border border-warning-200'
      }`}>
        {isObjective ? 'Objective Failure' : 'Subjective Failure'}
      </div>
    );
  }

  // Bullet points
  const bulletMatch = line.match(/^[-*•]\s+(.*)/);
  if (bulletMatch) {
    return (
      <div className="flex items-start gap-2 pl-1">
        <span className="text-surface-400 mt-0.5 flex-shrink-0">{'•'}</span>
        <span>{renderInlineFormatting(bulletMatch[1])}</span>
      </div>
    );
  }

  return <p>{renderInlineFormatting(line)}</p>;
}

function renderInlineFormatting(text: string): (JSX.Element | string)[] {
  const parts: (JSX.Element | string)[] = [];
  // Split on **bold** markers
  const segments = text.split(/(\*\*[^*]+\*\*)/);
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    if (seg.startsWith('**') && seg.endsWith('**')) {
      parts.push(<strong key={i} className="font-semibold text-surface-800">{seg.slice(2, -2)}</strong>);
    } else {
      parts.push(seg);
    }
  }
  return parts;
}

export default function JudgeReasoning({ text }: JudgeReasoningProps) {
  const sections = parseSections(text);

  // If no sections were detected (just plain text), render as-is with whitespace preserved
  if (sections.length === 1 && sections[0].title === '') {
    return (
      <div className="text-sm text-surface-600 leading-relaxed whitespace-pre-wrap">
        {text}
      </div>
    );
  }

  return (
    <div className="space-y-4 text-sm text-surface-600 leading-relaxed">
      {sections.map((section, idx) => (
        <div key={idx}>
          {section.title && (
            <h5 className="text-sm font-bold text-success-700 dark:text-success-400 uppercase tracking-wider mb-1.5">
              {section.title}
            </h5>
          )}
          <div className="space-y-1.5">
            {section.body.map((line, lineIdx) => (
              <div key={lineIdx}>{formatLine(line)}</div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
