# AgentLens

<p align="center">
  <img src="assets/detective.gif" alt="AgentLens" width="256" height="256" />
</p>

An evaluation framework for AI agent testing — run scenario-based simulations, judge responses with LLMs, and export detailed results.

## Testing Philosophy: The Agent Testing Pyramid

AgentLens implements the **Simulations** layer of the Agent Testing Pyramid:

```
                    /\
                   /  \
                  /    \
                 / Simu-\  <-- AgentLens
                / lations\
               /----------\
              /            \
             /  Evaluations \
            /----------------\
           /                  \
          /     Unit Tests     \
         /______________________\
```

**Three layers of AI agent testing:**

1. **Unit Tests** (Base) — Validates deterministic software components
2. **Evaluations** (Middle) — Measures quality of AI components with quantitative metrics
3. **Simulations** (Top) — End-to-end conversation flows with real user scenarios

**Instead of asking** "How accurate is the system?"
**We ask:** "Can the agent successfully help a user check NVIDIA's stock price?"

## Features

### Input Modes
- **Upload File** — Drag-and-drop YAML or CSV scenario files with instant validation and preview
- **Write Prompts** — Write prompts and judge criteria in a modal overlay; add up to 50 prompts with searchable Expected Tool dropdown (56 QAgent tools organized by category)
- **Test Agents** — Run prompts against the `/conversation` endpoint (same as production AI Partner) with access to agent templates
- **Test Plans** — Load pre-built CSV test plans from the server; plans are organized by category and load into the Write Prompts modal with editable criteria
- **AI Suggest Criteria** — Auto-generate judge criteria from your prompt using the configured LLM, with organization context (company name, ticker, exchange) for company-specific suggestions
- **Agent Templates** — 23 pre-built templates across 4 categories (IR Research, Relationship Management, Earnings, CRM) sourced from the Q4 widget library
- **Prompt Selection** — Select/deselect individual prompts with checkboxes before running. Select All / Clear controls for test plans and agent templates

### Test Execution
- **Scenario Selection** — Select or deselect individual scenarios before running
- **Environment Selection** — Switch between Feature, Dev, Stage, and Prod environments
- **Run Multiplication** — Repeat each scenario N times in a single run for consistency testing
- **Real-time Progress** — WebSocket-based live updates with animated progress bar, duration tracking, status messages, and automatic reconnection
- **Session Resume** — Refresh the page mid-run without losing progress

### Evaluation
- **LLM Judge** — Evaluate responses with Claude (Haiku, Sonnet, Opus) or GPT-4o Mini
- **Deep Eval (Auto-CoT)** — Optional enhancement that generates detailed evaluation sub-steps for each criterion before judging, improving accuracy for complex criteria (inspired by G-Eval, EMNLP 2023)
- **Failure Classification** — Results categorized as objective (factual error) or subjective (judgment-based)
- **Factual Grounding** — Upload ground truth datasets with tolerance thresholds for numerical accuracy
- **Unscripted Conversations** — Toggle per-prompt to enable multi-turn conversations driven by an AI user simulator, with configurable max turns (2-20)
- **File Attachments** — Attach files (PDF, DOCX, etc.) for document analysis scenarios
- **Tool Verification** — Validate that the agent calls expected tools during execution
- **Criteria Verdict Inference** — When the judge doesn't provide per-criterion breakdowns, verdicts are inferred from the overall scenario status (passed scenarios show "pass" on each criterion)

### Visualization
- **Chart.js Rendering** — HTML viewer renders actual charts (pie, line, bar, dual-axis) in Q-Agent output by converting Highcharts-format configs to Chart.js; also renders KPI tiles and styled data tables
- **Judge Visualization Rules** — Judge prompt includes 5 explicit rules for evaluating visual deliveries; `[TOOL EXECUTED]` annotations in synthesized text prove tool execution

### Results & Configuration
- **Export Results** — Download results as HTML dashboard, CSV spreadsheet, or PDF report
- **Run History** — Persistent run history with SQLite storage. Runs survive server restarts. History page accessible from header, grouped by day
- **SQLite Persistence** — Runs, scenario results, and annotations stored in SQLite (`annotations.db`). Last 30 runs auto-hydrated on startup. Stale ghost runs automatically healed
- **Human Annotation** (feature-flagged) — Per-criterion human annotation and override of AI judge verdicts. Includes annotation panel, progress tracking, agreement summary, and annotation-enriched CSV export. Behind `HUMAN_ANNOTATION_ENABLED` feature flag
- **Configuration Management** — Settings persist in localStorage; sensitive fields use sessionStorage
- **Dark Mode** — Full dark mode support with top bar toggle; auto-detects OS preference on first visit
- **Help Page** — Built-in guide with step-by-step screenshots, LLM-as-a-Judge education, best practices for criteria writing, and known limitations
- **How It Works** — Animated architecture diagram showing the full evaluation flow from prompts to verdicts, with clickable detail cards for each component
- **Feature Flags** — Major features gated behind toggles in `featureFlags.ts` for safe rollout (`DEEP_EVAL_ENABLED`, `GROUND_TRUTH_ENABLED`, `HOW_IT_WORKS_ENABLED`, `HUMAN_ANNOTATION_ENABLED`, `SECURITY_TEST_PLANS_ENABLED`)

### Security Testing
- **Security Test Plans** — Red Team adversarial testing using LangWatch's RedTeamAgent. 9 attack categories (Data Exfiltration, Unauthorized Actions, Prompt Injection, Compliance Boundaries, Data Fabrication, Social Engineering, Financial Sycophancy, SOX Compliance, Calculation Integrity) with 49 IR-specific targets. Opus plans attacks, Haiku executes. Behind `SECURITY_TEST_PLANS_ENABLED` feature flag

### Security
- **API Key Cleanup** — API keys are cleared from environment variables after each run
- **Token Logging** — Token prefixes are no longer logged
- **Path Traversal Hardening** — File path validation uses `resolve()` + `is_relative_to()` checks

## Quick Start

### Option 1: Docker (Recommended)

The easiest way to run AgentLens. All dependencies (Python, Node, Tesseract, Playwright) are handled inside containers — nothing to install on your machine except Docker.

**Prerequisites:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS or Windows)

**First-time setup:**
```bash
git clone https://github.com/q4mobile/AgentLens.git
cd AgentLens

# 1. Create your .env file
cp .env.example .env

# 2. Get your JFrog tokens (one-time):
#    a. Go to https://artifacts.platform.q4inc.com
#    b. Click any repo → "Set Me Up" button (top-right)
#
#    For npm token:
#      - Select repo: npm-capital-connect-platform-virtual
#      - Copy the generated token
#      - Paste as JFROG_NPM_TOKEN in .env
#
#    For pip token:
#      - Select repo: pypi-capital-connect-platform-virtual
#      - Client: pip
#      - Copy the generated token
#      - Paste as JFROG_TOKEN in .env
#      - Set JFROG_USER to your company email

# 3. Start everything
docker compose up
```

First build takes ~3-5 minutes (downloads base images, installs all dependencies). Subsequent starts take seconds.

**Daily usage:**
```bash
docker compose up        # start
docker compose down      # stop
docker compose up --build  # rebuild after requirements.txt or package.json changes
```

Hot-reload is enabled — edit code on your machine and changes appear instantly in the running containers.

> **Important:** Make sure no existing AgentLens processes are running on ports 3000/8000 before starting Docker. If you previously used `start.sh` or `start.bat`, stop those processes first.

### Option 2: Bare Metal

If you prefer running without Docker, use the startup scripts directly. Requires Python 3.11+ and Node.js 18+ installed on your machine.

**Prerequisites:**
- Python 3.11+
- Node.js 18+
- `~/.npmrc` with JFrog npm registry config (you likely already have this if you work on other Q4 repos)

**macOS / Linux:**
```bash
git clone https://github.com/q4mobile/AgentLens.git
cd AgentLens
./start.sh
```

**Windows:**
```cmd
git clone https://github.com/q4mobile/AgentLens.git
cd AgentLens
start.bat
```

The script creates a virtual environment, installs all Python and Node dependencies, and starts both servers.

**Debug mode** — run with `--debug` for auto-reload on code changes and verbose logging:

```bash
# macOS / Linux
./start.sh --debug

# Windows
start.bat --debug
```

### Services

| Service | URL |
|---------|-----|
| **Frontend** | http://localhost:3000 |
| **Backend API** | http://localhost:8000 |
| **API Docs (Swagger)** | http://localhost:8000/docs |

<details>
<summary>Manual setup (alternative)</summary>

**macOS / Linux:**
```bash
python3 -m venv webapp/backend/venv
source webapp/backend/venv/bin/activate
pip install -r webapp/backend/requirements.txt

cd webapp/frontend && npm install && cd ../..
```

**Windows (PowerShell or CMD):**
```cmd
python -m venv webapp\backend\venv
webapp\backend\venv\Scripts\activate
pip install -r webapp\backend\requirements.txt

cd webapp\frontend && npm install && cd ..\..
```

**Start servers** (two terminals):
```bash
# Terminal 1 — Backend (macOS/Linux)
cd webapp/backend
source venv/bin/activate
PYTHONPATH="$(pwd)/../.." uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 1 — Backend (Windows)
cd webapp\backend
venv\Scripts\activate
set PYTHONPATH=%cd%\..\..
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 2 — Frontend (all platforms)
cd webapp/frontend
npm run dev
```

**Playwright** (only needed for Q4 Platform token fetching):
```bash
pip install playwright && playwright install chromium
```
</details>

## Usage

### CSV Format

Click **Download Template** on the landing page to get a ready-to-use CSV template. Fill in your prompts and criteria, then upload it through the webapp. The CSV columns are:

| Column | Required | Description |
|--------|----------|-------------|
| `Prompt` | Yes | The question or instruction to send to the agent |
| `Judge-Criteria-1` | Yes | First pass/fail criterion the LLM judge evaluates against |
| `Judge-Criteria-2, 3, 4` | No | Additional judge criteria (add as many columns as needed) |
| `Expected-Tool` | No | Tool the agent should call (e.g., `get_fundamentals`) |
| `FilePath` | No | Path to a file attachment for this scenario |
| `Max-Turns` | No | Maximum conversation turns allowed (2-20, default 2) |
| `Unscripted` | No | Set to `true` for multi-turn AI-driven conversation |

### Four Ways to Create Tests

The landing page shows four icon buttons. Upload File opens inline; the other three open as modal overlays (`PromptComposerModal`).

**Upload File** — Best for repeatable test suites. Drag-and-drop a YAML or CSV file. The app validates it and shows a table preview. Select which scenarios to include, then click the play button to start.

**Write Prompts** — Best for quick ad-hoc testing. Opens a modal where you click **Add Prompt** to create prompts. Each prompt card has:
- A text area for the prompt
- An optional **Expected Tool** field
- **File Attachment** — attach files per prompt for document analysis scenarios
- **Unscripted toggle** — enable multi-turn AI-driven conversation with configurable **Max Turns** (2-20)
- **Judge Criteria** inputs (press Enter to add more)
- **AI Suggest** button — generates criteria from your prompt using the configured LLM (uses your org context for company-specific suggestions)
- **Agent Template** button — pick from 23 pre-built templates across 4 categories (IR Research, Relationship Management, Earnings, CRM)
- Dismiss (X) buttons on each AI suggestion chip

**Test Agents** — Runs prompts against the `/conversation` endpoint (same as production AI Partner). Same modal UI as Write Prompts with access to agent templates. Use this to test the agent exactly as end users experience it.

**Test Plans** — Click the Test Plans icon to browse pre-loaded CSV test plans organized in subdirectories (`fundamentals/`, `master-prompts/`). Select a plan and its prompts load into the Write Prompts modal with editable criteria. API-driven: `GET /api/test-plans` lists available plans, `GET /api/test-plans/{filename}` loads prompts. To add a new plan, drop a CSV file in the `test_plans/` directory.

### Workflow

#### 1. Configure Settings

Click the **Settings** gear icon in the top bar to configure:

| Section | Fields |
|---------|--------|
| **Environment** | Feature, Dev, Stage, or Prod |
| **Q4 Credentials** | Organization ID, User ID, Email, Password |
| **Organization Metadata** | Organization name, Symbol, Exchange, Q4 Security ID |
| **LLM Judge** | Model selection, API key |
| **Execution** | Retries (0-5), timeout |

Run count (1-10) is controlled via a stepper in the modal header (visible in isolated/separate-chats mode only). Parallel workers (3 for isolated, 1 for shared), streaming (always on), and Q-Agent version (`sidecar-v1-memory`) are hardcoded and no longer user-configurable.

Settings persist in localStorage between sessions. Passwords and API keys are stored in sessionStorage (cleared when the tab closes).

#### 2. Create Test Scenarios

Choose one of the four input modes from the landing page icon buttons:

- **Upload File**: Drag-and-drop your `.yaml` or `.csv` file. Select scenarios from the table preview.
- **Write Prompts**: Opens a modal — click **Add Prompt** to author prompts and criteria. Use **AI Suggest** or **Agent Template** for quick setup.
- **Test Agents**: Opens a modal — same as Write Prompts but runs against the production `/conversation` endpoint.
- **Test Plans**: Browse pre-loaded CSV plans, select one, and its prompts load into the modal for editing.

#### 3. (Optional) Add Ground Truth

Expand the **Factual Grounding** section below the scenario table to:
- Upload a ground truth dataset (CSV, XLSX, PDF, DOCX, or TXT)
- Upload an optional data dictionary (CSV or XLSX) for synonym mapping
- Set tolerance for numerical comparisons (percent or absolute)

Ground truth is available in both Upload File and Write Prompts modes.

#### 4. (Optional) Attach Files

If your scenarios reference `file_attachment`, expand the **File Attachments** section and upload the file. The app flags this as "Required" when needed.

#### 5. Run Tests

Click the **play button** to start. The scenario list collapses to a compact summary and a progress tracker appears showing real-time status, duration, and completion stats.

#### 6. Review & Export Results

After completion, click **View Results** to open the interactive results dashboard with:
- Summary statistics (Total, Passed, Failed, Needs Review, Pass Rate)
- Full conversation viewer for each scenario
- LLM Judge reasoning with formatted pass/fail criteria
- Failure classification (objective vs subjective)
- Tool call details and error messages
- Grounding verification results (when ground truth is provided)

**Export options:**

| Format | Contents |
|--------|----------|
| **HTML** | Standalone interactive dashboard — share with anyone |
| **CSV** | Tabular results with scenario ID, status, judge reasoning, grounding, latency |
| **PDF** | Summary page + scenario table + detail pages for failures |

## Scenario Configuration

Scenarios are defined in YAML files uploaded through the webapp:

```yaml
scenarios:
  # Simple Q&A scenario
  - testrail_id: 12345678
    name: "Check Stock Price"
    description: "User asks about NVIDIA stock price"
    markers: [critical]
    user_query: "What is NVIDIA's current stock price?"
    tool_checkers: []
    judge_criteria:
      - "QAgent must provide a numerical stock price for NVDA"
    max_turns: 2

  # Multi-turn dynamic conversation
  - testrail_id: 12345679
    name: "Update Contact Email"
    description: |
      User wants to update email for a contact.
      The user speaks concisely and confirms when asked.
    markers: [full]
    unscripted: true
    tool_checkers: []
    judge_criteria:
      - "QAgent must update the email address"
    max_turns: 8

  # File attachment scenario
  - testrail_id: 12345680
    name: "Analyze Earnings Transcript"
    description: "Summarize uploaded earnings transcript"
    markers: [full, file-upload]
    user_query: "Summarize the key points from this document"
    file_attachment: "earnings_transcript.pdf"
    tool_checkers: []
    judge_criteria:
      - "QAgent must summarize the uploaded document"
    max_turns: 2
```

### Scenario Field Reference

| Field | Required | Notes |
|-------|----------|-------|
| `testrail_id` | Yes | Unique integer identifier |
| `name` | Yes | Short descriptive name |
| `description` | Yes | What this tests (also drives UserSimulator for unscripted) |
| `markers` | Yes | At least one: `critical`, `full`, `skip`, `file-upload` |
| `user_query` | One of these | Single user message (scripted) |
| `user_queries` | One of these | List of messages (multi-turn scripted) |
| `unscripted: true` | One of these | Dynamic conversation (LLM generates user replies) |
| `tool_checkers` | Yes | List of expected tool calls (can be empty `[]`) |
| `judge_criteria` | Yes | At least one evaluation criterion |
| `max_turns` | Yes | Integer (use 2 for scripted, 6-8 for unscripted) |
| `file_attachment` | No | Filename — upload the file via the webapp |

### Writing Good Judge Criteria

| Good | Bad |
|------|-----|
| `QAgent must provide the top 5 shareholders ranked by position` | `Check shareholders` (too vague) |
| `QAgent must provide a numerical stock price for NVDA` | `Response should be good` (not measurable) |
| `QAgent must confirm whether John works at Company X` | `Agent calls get_contacts tool` (tests implementation, not outcome) |

**Tips:**
- Start with `QAgent must...`
- Focus on **outcomes**, not how the agent gets there
- Be specific about what data should be provided
- Multiple criteria = ALL must pass

## Development

### Running Tests

```bash
# Run all backend tests (from project root)
python3 -m pytest webapp/backend/tests/ -v
```

### Project Structure

```
AgentLens/
├── config/                  # Shared configuration (settings, constants, paths)
├── src/                     # Core evaluation engine
│   ├── adapters/           # QAgent API adapter + response parser
│   ├── services/eds/       # Edge Data Service client (file uploads)
│   └── test_helpers/       # Scenario runner, logger, HTML viewer, widget renderer, normalizer
├── webapp/
│   ├── backend/
│   │   ├── app/
│   │   │   ├── api/        # REST + WebSocket endpoints
│   │   │   │   ├── runs.py             # Run lifecycle (start, status, results, cancel)
│   │   │   │   ├── scenarios.py        # Scenario file upload + validation
│   │   │   │   ├── ground_truth.py     # Ground truth dataset upload
│   │   │   │   ├── attachments.py      # File attachment upload
│   │   │   │   ├── suggest_criteria.py # AI criteria generation
│   │   │   │   ├── test_plans.py      # Test plan listing and loading
│   │   │   │   ├── annotations.py      # Human annotation CRUD endpoints
│   │   │   │   └── websocket.py        # Real-time progress streaming
│   │   │   ├── core/       # App state, models
│   │   │   │   ├── run_store.py        # SQLite run persistence
│   │   │   │   └── annotation_store.py # SQLite annotation persistence
│   │   │   ├── schemas/    # Pydantic request/response models
│   │   │   │   └── annotations.py      # Annotation Pydantic models
│   │   │   └── services/   # Test executor, token manager, CoT generator, validators
│   │   └── tests/          # Backend test suite (1800+ tests)
│   └── frontend/
│       └── src/
│           ├── components/  # ChatBubble, ProgressTracker, PromptComposerModal, InlinePromptEditor, etc.
│           │   ├── flow/    # React Flow custom nodes/edges (PipelineNode, PlatformNode, AnimatedEdge, etc.)
│           │   ├── AnnotationPanel.tsx          # Annotation sidebar
│           │   ├── AnnotationPopover.tsx        # Annotation popover
│           │   ├── AnnotationFilters.tsx        # Annotation filters
│           │   ├── AnnotationAgreementSummary.tsx # Agreement metrics
│           │   ├── AnnotationProgressBar.tsx    # Progress indicator
│           │   └── CriterionVerdictRow.tsx      # Criterion verdict display
│           ├── contexts/    # ChatContext (state management), ConfigPanelContext (settings panel)
│           ├── pages/       # ChatPage (home), RunDetail (results), HelpPage, HowItWorksPage, RunHistory
│           └── featureFlags.ts  # Feature flag toggles (DEEP_EVAL_ENABLED, GROUND_TRUTH_ENABLED, HUMAN_ANNOTATION_ENABLED, etc.)
├── test_plans/              # Pre-loaded CSV test plans (subdirs: fundamentals/, master-prompts/)
├── pyproject.toml           # Core Python dependencies
└── uv.lock                  # Locked dependency versions
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed system design.

### LLM Providers

Supports multiple LLM providers via LiteLLM. API keys are entered at runtime in the configuration form.

| Provider | Models |
|----------|--------|
| Anthropic | Claude 4.5 Haiku, Claude Sonnet 4.6, Claude Opus 4.6 |
| OpenAI | GPT-4o Mini |

## Troubleshooting

### Backend won't start

1. Make sure you're in `webapp/backend/` when running uvicorn
2. Verify dependencies: `python3 -c "import fastapi; import pandas; print('OK')"`
3. If imports fail, run `pip install -r webapp/backend/requirements.txt`

### Frontend won't start

1. Make sure you're in `webapp/frontend/`
2. Run `npm install` if `node_modules/` is missing
3. Check that port 3000 is not in use

### Token fetch failures

1. Verify Q4 Platform credentials in the Settings form
2. Check VPN connection
3. Ensure Playwright browsers are installed: `playwright install chromium`

### WebSocket disconnects

1. Verify backend is running on port 8000
2. Check browser console for WebSocket errors
3. The Vite dev server proxies `/ws` to the backend automatically

### Windows: `python3` not found

Windows uses `python` instead of `python3`. Use `start.bat` which handles this automatically, or replace `python3` with `python` in manual commands.

### Windows: `start.bat` won't run

Right-click the file and select **Run as administrator**, or open CMD in the project directory and run `start.bat`. If you see execution policy errors in PowerShell, use CMD instead.

### npm permission errors (macOS)

```bash
sudo chown -R $(whoami) ~/.npm
npm cache clean --force
npm install
```

## License

Internal Q4 use only.
