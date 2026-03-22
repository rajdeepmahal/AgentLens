import { useNavigate } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

export default function HelpPage(): JSX.Element {
  const navigate = useNavigate();

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Header */}
      <div className="flex-shrink-0 h-10 px-4 flex items-center gap-3 border-b border-surface-200/60 dark:border-surface-700/50 bg-white/80 dark:bg-surface-900/80 backdrop-blur-sm">
        <button
          onClick={() => navigate('/')}
          data-testid="help-back-button"
          aria-label="Back to home"
          className="p-1 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>
        <h1 className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100">
          Help
        </h1>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto px-6 py-8 space-y-10">

          {/* Getting Started */}
          <section>
            <h2 className="text-xl font-bold text-surface-900 dark:text-surface-100 mb-4">
              Getting Started
            </h2>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-4">
              AgentLens helps you evaluate QAgent's responses by sending prompts, collecting answers, and having a separate AI judge whether the answers meet your criteria. Here's how to get started in 3 steps.
            </p>
          </section>

          {/* Step 1 */}
          <section>
            <div className="flex items-center gap-3 mb-3">
              <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300 text-sm font-bold flex items-center justify-center">1</span>
              <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100">Configure Your Settings</h3>
            </div>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              Click the <strong>Settings</strong> icon in the top-right corner to open the configuration panel. You'll need to fill in:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-primary-400 mt-1.5 flex-shrink-0" />
                <span><strong>Environment</strong> — choose Dev, Stage, or Production</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-primary-400 mt-1.5 flex-shrink-0" />
                <span><strong>Credentials</strong> — your Q4 Connect email and password</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-primary-400 mt-1.5 flex-shrink-0" />
                <span><strong>Organization</strong> — the org name, symbol, exchange, and security ID you want to evaluate against</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-primary-400 mt-1.5 flex-shrink-0" />
                <span><strong>Judge Model</strong> — the AI model that evaluates responses (Claude Haiku, Sonnet, Opus, or GPT-4o Mini) and your API key</span>
              </li>
            </ul>
            <p className="text-xs text-surface-500 dark:text-surface-500 mt-3 italic">
              Your settings are saved automatically so you don't have to re-enter them each session.
            </p>
            <img
              src="/help/settings-panel.png"
              alt="Configuration panel showing environment, credentials, organization, and judge model settings"
              className="mt-4 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
            />
          </section>

          {/* Step 2 */}
          <section>
            <div className="flex items-center gap-3 mb-3">
              <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300 text-sm font-bold flex items-center justify-center">2</span>
              <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100">Create Your Prompts</h3>
            </div>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-4">
              There are four ways to set up your evaluation prompts:
            </p>
            <img
              src="/help/landing-page.png"
              alt="AgentLens landing page showing drag-and-drop area, Download Template link, and four input method buttons"
              className="mb-5 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
            />

            {/* Upload Scenarios */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-amber-700 dark:text-amber-400 mb-1">Upload Scenarios</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                Drag and drop a CSV file with your prompts and judge criteria. Use the <strong>Download Template</strong> link on the main page to get a CSV with the correct column headers. Fill in your prompts, add judge criteria, and upload.
              </p>
            </div>

            {/* Pre-Built Test Plans */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-amber-700 dark:text-amber-400 mb-1">Pre-Built Test Plans</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                Click <strong>Test Plans</strong> on the main page to browse ready-to-run evaluation suites. Choose a plan (e.g., Ownership, Fundamentals) and it loads all the prompts with pre-defined judge criteria. Prompts are locked for consistency, but you can edit the criteria.
              </p>
              <img
                src="/help/test-plans-hover.png"
                alt="Test Plans button with tooltip on the main page action bar"
                className="mt-4 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
              <img
                src="/help/test-plans-open.png"
                alt="Test Plans modal showing available evaluation suites with category filters and prompt counts"
                className="mt-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
            </div>

            {/* Agent Templates */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-amber-700 dark:text-amber-400 mb-1">Agent Templates</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                Click <strong>Test Agents</strong> on the main page and select a pre-configured agent template. Templates cover a range of QAgent capabilities including data retrieval, analysis, and visual representations like pie charts, bar charts, and tables. You can add multiple agents to evaluate in parallel using the <strong>Add Agent</strong> button.
              </p>
              <img
                src="/help/test-agents-hover.png"
                alt="Test Agents button with tooltip on the main page action bar"
                className="mt-4 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
              <img
                src="/help/test-agents-open.png"
                alt="Test Agents modal showing agent template with prompt, expected tool, judge criteria, and Add Agent button"
                className="mt-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
            </div>

            {/* Custom Prompts */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4">
              <h4 className="text-sm font-bold text-amber-700 dark:text-amber-400 mb-1">Custom Prompts</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                Click <strong>Write Prompts</strong> on the main page to create your own from scratch. Type your prompt, add one or more judge criteria (e.g., "Q must include a numeric value"), and optionally specify an expected tool. Use <strong>AI Suggest</strong> to automatically generate judge criteria based on your prompt. Add up to 100 prompts per run.
              </p>
              <img
                src="/help/write-prompts-hover.png"
                alt="Write Prompts button with tooltip on the main page action bar"
                className="mt-4 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
              <img
                src="/help/write-prompts-open.png"
                alt="Write Prompts modal showing prompt cards with judge criteria, expected tool, and AI Suggest"
                className="mt-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
              />
            </div>
          </section>

          {/* Step 3 */}
          <section>
            <div className="flex items-center gap-3 mb-3">
              <span className="w-7 h-7 rounded-full bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300 text-sm font-bold flex items-center justify-center">3</span>
              <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100">Run and Review Results</h3>
            </div>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              Click the <strong>Run</strong> button to start the evaluation. AgentLens will:
            </p>
            <ol className="space-y-2 ml-4 list-decimal list-inside">
              <li className="text-sm text-surface-600 dark:text-surface-400">Send each prompt to QAgent and collect the response</li>
              <li className="text-sm text-surface-600 dark:text-surface-400">Forward the response and your judge criteria to the Judge LLM</li>
              <li className="text-sm text-surface-600 dark:text-surface-400">Display the verdict for each criterion: <strong className="text-success-600 dark:text-success-400">Pass</strong>, <strong className="text-danger-600 dark:text-danger-400">Fail</strong>, or <strong className="text-warning-600 dark:text-warning-400">Needs Review</strong></li>
            </ol>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mt-3">
              Click on any result to expand it and read the full QAgent response, tool calls, and the judge's reasoning.
            </p>
            <img
              src="/help/run-initiated.png"
              alt="Run in progress showing scenario progress, authentication step, and cancel button"
              className="mt-4 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
            />
            <img
              src="/help/run-in-progress.png"
              alt="Run in progress at 50% showing completed and active scenarios with progress bar"
              className="mt-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
            />
            <img
              src="/help/results-dashboard.png"
              alt="Results dashboard showing pass/fail/needs review counts, status guide, environment info, and detailed scenario results table"
              className="mt-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft w-full"
            />
          </section>

          {/* Controls */}
          <section>
            <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100 mb-3">Controls</h3>
            <div className="space-y-3">
              <div className="flex items-start gap-3">
                <span className="text-xs font-bold text-primary-600 dark:text-primary-400 bg-primary-50 dark:bg-primary-950/50 px-2 py-0.5 rounded flex-shrink-0 mt-0.5">Parallel Workers</span>
                <span className="text-sm text-surface-600 dark:text-surface-400">Set how many evaluations run at the same time (1–4). Higher means faster results but more load on QAgent.</span>
              </div>
              <div className="flex items-start gap-3">
                <span className="text-xs font-bold text-success-600 dark:text-success-400 bg-success-50 dark:bg-success-950/50 px-2 py-0.5 rounded flex-shrink-0 mt-0.5">Run Count</span>
                <span className="text-sm text-surface-600 dark:text-surface-400">Run each prompt multiple times (1–10) to check for consistency. Useful for spotting flaky responses.</span>
              </div>
              <div className="flex items-start gap-3">
                <span className="text-xs font-bold text-surface-600 dark:text-surface-400 bg-surface-100 dark:bg-surface-800 px-2 py-0.5 rounded flex-shrink-0 mt-0.5">Conversation Mode</span>
                <span className="text-sm text-surface-600 dark:text-surface-400"><strong>Separate chats</strong> — each prompt runs in its own session. <strong>Single chat</strong> — all prompts run back-to-back in one conversation.</span>
              </div>
            </div>
          </section>

          {/* What is LLM-as-a-Judge */}
          <section>
            <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100 mb-3">What is LLM-as-a-Judge?</h3>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              LLM-as-a-Judge is a technique that uses one AI model to evaluate the output of another. In AgentLens, QAgent answers your prompts and a separate <strong>Judge LLM</strong> (e.g., Claude Sonnet, GPT-4o Mini) scores those answers against your criteria.
            </p>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              This works because each model has a different role: QAgent is instructed to be helpful and complete tasks, while the Judge is instructed to critically assess whether the response meets your standards. Traditional metrics like keyword matching or text overlap (ROUGE, BLEU) fail to capture whether a response is actually correct or helpful — LLM judges understand meaning and context.
            </p>

            <h4 className="text-sm font-bold text-surface-800 dark:text-surface-200 mt-5 mb-2">How AgentLens Evaluates</h4>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              AgentLens uses <strong>pointwise evaluation</strong> — each response is scored independently against your criteria. For every criterion you write, the Judge returns one of three verdicts:
            </p>
            <div className="space-y-2 ml-4 mb-4">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-success-600 dark:text-success-400 bg-success-50 dark:bg-success-950/50 px-2 py-0.5 rounded">Pass</span>
                <span className="text-sm text-surface-600 dark:text-surface-400">The response fully satisfies the criterion</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950/50 px-2 py-0.5 rounded">Fail</span>
                <span className="text-sm text-surface-600 dark:text-surface-400">The response does not meet the criterion (wrong data, hallucination, refusal)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-warning-600 dark:text-warning-400 bg-warning-50 dark:bg-warning-950/50 px-2 py-0.5 rounded">Needs Review</span>
                <span className="text-sm text-surface-600 dark:text-surface-400">Tool errors or quality issues that require human judgment</span>
              </div>
            </div>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
              The Judge also provides <strong>reasoning</strong> for each verdict, so you can understand exactly why a response passed or failed — not just the score.
            </p>
          </section>

          {/* Best Practices */}
          <section>
            <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100 mb-3">Best Practices for Judge Criteria</h3>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-4">
              Well-written criteria are the difference between useful evaluations and noise. These best practices are informed by academic research and real-world experience with LLM-as-a-Judge systems.
            </p>

            {/* One criterion per concept */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-primary-700 dark:text-primary-400 mb-1">One Criterion = One Concept</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-2">
                LLMs are more accurate when judging a single, clear objective. Don't combine multiple checks into one criterion — split them up.
              </p>
              <div className="space-y-1.5 text-xs">
                <div className="flex items-start gap-2">
                  <span className="text-danger-500 font-bold mt-0.5 flex-shrink-0">Bad</span>
                  <span className="text-surface-500 dark:text-surface-400">"Q must provide accurate data in a table format with proper citations"</span>
                </div>
                <div className="flex items-start gap-2">
                  <span className="text-success-500 font-bold mt-0.5 flex-shrink-0">Good</span>
                  <span className="text-surface-500 dark:text-surface-400">Split into 3 criteria: "Q must provide accurate data" + "Q must present data in a table" + "Q must include source citations"</span>
                </div>
              </div>
            </div>

            {/* Be specific and measurable */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-primary-700 dark:text-primary-400 mb-1">Be Specific and Measurable</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-2">
                Vague criteria lead to inconsistent judging. Give the Judge clear, verifiable conditions.
              </p>
              <div className="space-y-1.5 text-xs">
                <div className="flex items-start gap-2">
                  <span className="text-danger-500 font-bold mt-0.5 flex-shrink-0">Bad</span>
                  <span className="text-surface-500 dark:text-surface-400">"Q must answer correctly"</span>
                </div>
                <div className="flex items-start gap-2">
                  <span className="text-success-500 font-bold mt-0.5 flex-shrink-0">Good</span>
                  <span className="text-surface-500 dark:text-surface-400">"Q must list at least 10 shareholders with their position sizes"</span>
                </div>
              </div>
            </div>

            {/* Start with Q must */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-primary-700 dark:text-primary-400 mb-1">Start with "Q must..."</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                This format gives the Judge a clear subject and expectation. It reads like a test assertion: <em>"Q must include a pie chart"</em>, <em>"Q must report the PE ratio as of the most recent quarter"</em>, <em>"Q must use the get_fundamentals tool"</em>.
              </p>
            </div>

            {/* Use AI Suggest */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4 mb-3">
              <h4 className="text-sm font-bold text-primary-700 dark:text-primary-400 mb-1">Use AI Suggest, Then Refine</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                The <strong>AI Suggest</strong> button generates criteria based on your prompt — a great starting point. Review and tighten the suggestions: add specific numbers, expected values, or format requirements that the AI may not know about.
              </p>
            </div>

            {/* Run multiple times */}
            <div className="bg-white/85 dark:bg-surface-800/85 rounded-xl border border-surface-200/60 dark:border-surface-700/60 p-4">
              <h4 className="text-sm font-bold text-primary-700 dark:text-primary-400 mb-1">Run Multiple Times to Spot Flakiness</h4>
              <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed">
                Both QAgent and the Judge are non-deterministic — the same input can produce slightly different outputs. Use <strong>Run Count</strong> (2–3x) to identify inconsistent responses. If a criterion flips between Pass and Fail across runs, the prompt or criterion may need to be more specific.
              </p>
            </div>
          </section>

          {/* Limitations */}
          <section>
            <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100 mb-3">Known Limitations</h3>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              LLM-as-a-Judge is powerful but not infallible. Be aware of these limitations:
            </p>
            <ul className="space-y-2 ml-4">
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-warning-400 mt-1.5 flex-shrink-0" />
                <span><strong className="text-amber-600 dark:text-amber-400">Verbosity bias</strong> — Judges tend to rate longer, more detailed responses higher even when a shorter answer is correct. Keep criteria focused on correctness, not length.</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-warning-400 mt-1.5 flex-shrink-0" />
                <span><strong className="text-amber-600 dark:text-amber-400">Occasional hallucination</strong> — The Judge itself can hallucinate. If a verdict seems wrong, read the Judge Reasoning column to verify. Running evaluations multiple times helps smooth out noise.</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-warning-400 mt-1.5 flex-shrink-0" />
                <span><strong className="text-amber-600 dark:text-amber-400">Subjective criteria are harder</strong> — Criteria like "Q must be helpful" are inherently ambiguous. Prefer objective, verifiable criteria like "Q must include a numeric value for revenue".</span>
              </li>
              <li className="text-sm text-surface-600 dark:text-surface-400 flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-warning-400 mt-1.5 flex-shrink-0" />
                <span><strong className="text-amber-600 dark:text-amber-400">Model choice matters</strong> — More capable judge models (Claude Sonnet, Opus) tend to produce more accurate evaluations than lighter models. Choose based on your accuracy vs. cost needs.</span>
              </li>
            </ul>
          </section>

          {/* CSV Format */}
          <section>
            <h3 className="text-lg font-bold text-surface-900 dark:text-surface-100 mb-3">CSV File Format</h3>
            <p className="text-sm text-surface-600 dark:text-surface-400 leading-relaxed mb-3">
              When uploading a CSV, use these column headers:
            </p>
            <div className="overflow-x-auto">
              <table className="text-xs w-full border-collapse">
                <thead>
                  <tr className="border-b border-surface-200 dark:border-surface-700">
                    <th className="text-left py-2 pr-4 font-bold text-surface-700 dark:text-surface-300">Column</th>
                    <th className="text-left py-2 pr-4 font-bold text-surface-700 dark:text-surface-300">Required</th>
                    <th className="text-left py-2 font-bold text-surface-700 dark:text-surface-300">Description</th>
                  </tr>
                </thead>
                <tbody className="text-surface-600 dark:text-surface-400">
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">Prompt</td>
                    <td className="py-2 pr-4">Yes</td>
                    <td className="py-2">The question to send to QAgent</td>
                  </tr>
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">Judge-Criteria-1</td>
                    <td className="py-2 pr-4">Yes</td>
                    <td className="py-2">First judge criterion</td>
                  </tr>
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">Judge-Criteria-2, 3, 4...</td>
                    <td className="py-2 pr-4">Optional</td>
                    <td className="py-2">Additional criteria — add as many columns as needed</td>
                  </tr>
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">Expected-Tool</td>
                    <td className="py-2 pr-4">Optional</td>
                    <td className="py-2">The tool QAgent should call (e.g., get_fundamentals)</td>
                  </tr>
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">FilePath</td>
                    <td className="py-2 pr-4">Optional</td>
                    <td className="py-2">Path to a file attachment for this scenario</td>
                  </tr>
                  <tr className="border-b border-surface-100 dark:border-surface-800">
                    <td className="py-2 pr-4 font-mono">Max-Turns</td>
                    <td className="py-2 pr-4">Optional</td>
                    <td className="py-2">Maximum conversation turns allowed</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 font-mono">Unscripted</td>
                    <td className="py-2 pr-4">Optional</td>
                    <td className="py-2">Set to "true" for open-ended evaluation</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="text-xs text-surface-500 dark:text-surface-500 mt-3 italic">
              Download the template from the main page to get a CSV with these headers pre-filled.
            </p>
          </section>

          {/* Bottom spacing */}
          <div className="h-8" />
        </div>
      </div>
    </div>
  );
}
