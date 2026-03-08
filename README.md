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
- **Scenario Upload** — Drag-and-drop YAML or CSV scenario files with instant validation and preview
- **Inline Prompt Authoring** — Write prompts and judge criteria directly in the UI without a scenario file; add up to 50 prompts with optional expected tool fields
- **AI Suggest Criteria** — Auto-generate judge criteria from your prompt using the configured LLM (inline mode)

### Test Execution
- **Scenario Selection** — Select or deselect individual scenarios before running
- **Environment Selection** — Switch between Feature, Dev, Stage, and Prod environments
- **Run Multiplication** — Repeat each scenario N times in a single run for consistency testing
- **Parallel Execution** — Run up to 10 scenarios concurrently
- **Real-time Progress** — WebSocket-based live updates with animated progress bar, duration tracking, status messages, and automatic reconnection
- **Session Resume** — Refresh the page mid-run without losing progress

### Evaluation
- **LLM Judge** — Evaluate responses with Claude (Haiku, Sonnet, Opus) or GPT-4o Mini
- **Failure Classification** — Results categorized as objective (factual error) or subjective (judgment-based)
- **Factual Grounding** — Upload ground truth datasets with tolerance thresholds for numerical accuracy
- **File Attachments** — Attach files (PDF, DOCX, etc.) for document analysis scenarios
- **Tool Verification** — Validate that the agent calls expected tools during execution

### Results & Configuration
- **Export Results** — Download results as HTML dashboard, CSV spreadsheet, or PDF report
- **Configuration Management** — Settings persist in localStorage; sensitive fields use sessionStorage
- **Dark Mode** — Full dark mode support with top bar toggle; auto-detects OS preference on first visit

## Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+**

### Get Running

```bash
git clone https://github.com/q4mobile/AgentLens.git
cd AgentLens
./start.sh
```

That's it. The script creates a virtual environment, installs all Python and Node dependencies, starts both servers, and generates a sample CSV file at `sample/sample-prompts.csv`.

**Debug mode** — run with `--debug` for auto-reload on code changes and verbose logging:

```bash
./start.sh --debug
```

| Service | URL |
|---------|-----|
| **Frontend** | http://localhost:3000 |
| **Backend API** | http://localhost:8000 |
| **API Docs (Swagger)** | http://localhost:8000/docs |

<details>
<summary>Manual setup (alternative)</summary>

**Install dependencies:**
```bash
python3 -m venv webapp/backend/venv
source webapp/backend/venv/bin/activate
pip install -r webapp/backend/requirements.txt

cd webapp/frontend && npm install && cd ../..
```

**Start servers** (two terminals):
```bash
# Terminal 1 — Backend
cd webapp/backend
source venv/bin/activate
PYTHONPATH="$(pwd)/../.." uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 2 — Frontend
cd webapp/frontend
npm run dev
```

**Playwright** (only needed for Q4 Platform token fetching):
```bash
pip install playwright && playwright install chromium
```
</details>

## Usage

### Sample Prompts

Running `./start.sh` generates a sample CSV file at `sample/sample-prompts.csv`. Open it to see the expected format, add your own prompts, then upload it through the webapp. The CSV columns are:

| Column | Required | Description |
|--------|----------|-------------|
| `Prompt` | Yes | The question or instruction to send to the agent |
| `Judge-Criteria` | Yes | Pass/fail criteria the LLM judge evaluates against |
| `FilePath` | No | Set to `Y` if the prompt requires a file attachment |

### Two Ways to Create Tests

AgentLens offers two input modes, toggled at the bottom of the home page:

**Upload File** — Best for repeatable test suites. Drag-and-drop a YAML or CSV file. The app validates it and shows a table preview. Select which scenarios to include, then click the play button to start.

**Write Prompts** — Best for quick ad-hoc testing. Click **Add Prompt** to create prompts directly in the UI. Each prompt card has:
- A text area for the prompt
- An optional **Expected Tool** field
- **Judge Criteria** inputs (press Enter to add more)
- **AI Suggest** button — generates criteria from your prompt using the configured LLM (appears when prompt is 10+ characters and LLM is configured)
- Dismiss (X) buttons on each AI suggestion chip

### Workflow

#### 1. Configure Settings

Click the **Settings** gear icon in the top bar to configure:

| Section | Fields |
|---------|--------|
| **Environment** | Feature, Dev, Stage, or Prod |
| **Q4 Credentials** | Organization ID, User ID, Email, Password |
| **Organization Metadata** | Organization name, Symbol, Exchange, Q4 Security ID |
| **LLM Judge** | Model selection, API key |
| **Execution** | Q-Agent version, parallel workers (1-10), retries (0-5), timeout, run count (1-10), streaming |

Settings persist in localStorage between sessions. Passwords and API keys are stored in sessionStorage (cleared when the tab closes).

#### 2. Create Test Scenarios

Choose **Upload File** or **Write Prompts** mode:

- **Upload File**: Drag-and-drop your `.yaml` or `.csv` file. Select scenarios from the table preview.
- **Write Prompts**: Click **Add Prompt** to author prompts and criteria inline. Use **AI Suggest** for criteria recommendations.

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
│   └── test_helpers/       # Scenario runner, logger, HTML viewer, normalizer
├── webapp/
│   ├── backend/
│   │   ├── app/
│   │   │   ├── api/        # REST + WebSocket endpoints
│   │   │   │   ├── runs.py             # Run lifecycle (start, status, results, cancel)
│   │   │   │   ├── scenarios.py        # Scenario file upload + validation
│   │   │   │   ├── ground_truth.py     # Ground truth dataset upload
│   │   │   │   ├── attachments.py      # File attachment upload
│   │   │   │   ├── suggest_criteria.py # AI criteria generation (inline mode)
│   │   │   │   └── websocket.py        # Real-time progress streaming
│   │   │   ├── core/       # App state, models
│   │   │   ├── schemas/    # Pydantic request/response models
│   │   │   └── services/   # Test executor, token manager, validators
│   │   └── tests/          # Backend test suite
│   └── frontend/
│       └── src/
│           ├── components/  # ChatBubble, ProgressTracker, InlinePromptEditor, etc.
│           ├── contexts/    # ChatContext (state management), ConfigPanelContext (settings panel)
│           └── pages/       # ChatPage (home), NewRun (run setup), RunDetail (results)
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

### npm permission errors (macOS)

```bash
sudo chown -R $(whoami) ~/.npm
npm cache clean --force
npm install
```

## License

Internal Q4 use only.
