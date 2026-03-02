# AgentLens

<p align="center">
  <img src="assets/robot.apng" alt="AgentLens" width="256" height="256" />
</p>

A web application for running and evaluating QAgent scenario tests with real-time progress tracking, LLM-powered judging, and interactive HTML reporting.

## Testing Philosophy: The Agent Testing Pyramid

This framework implements the **Simulations** layer of the Agent Testing Pyramid:

```
                    /\
                   /  \
                  /    \
                 / Simu-\  <-- This Framework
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

- **Scenario Upload & Validation** — Upload YAML scenario files with instant validation and preview
- **Environment Selection** — Switch between Dev, Stage, and Prod environments
- **Configuration Management** — Save configuration to browser localStorage with edit lock
- **Real-time Progress** — WebSocket-based live updates during test execution
- **LLM Judge Selection** — Choose from multiple LLM models (Claude, GPT) for evaluation
- **Factual Grounding** — Upload ground truth datasets for numerical accuracy verification
- **File Attachments** — Attach files (PDF, DOCX, etc.) for document analysis scenarios
- **HTML Dashboard** — Interactive Material Design 3 results dashboard with conversation viewer
- **Dark Mode** — Full dark mode support with toggle in sidebar

## Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+**
- **[uv](https://github.com/astral-sh/uv#installation)** — Fast Python package manager

### 1. Clone the Repository

```bash
git clone https://github.com/q4mobile/Q-Agent-Evaluation-Framework.git
cd Q-Agent-Evaluation-Framework
```

### 2. Install Python Dependencies

```bash
# Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install all Python dependencies (creates .venv automatically)
uv sync
uv pip install -r webapp/backend/requirements.txt

# Install Playwright browsers (needed for Q4 Platform token fetching)
uv run playwright install chromium
```

> **What this installs:**
> - `uv sync` creates a `.venv` and installs the core evaluation engine from `pyproject.toml`
> - `uv pip install -r requirements.txt` adds webapp dependencies (FastAPI, pandas, etc.) into the same `.venv`
> - Playwright provides headless browser for Q4 Platform authentication

### 3. Install Frontend Dependencies

```bash
cd webapp/frontend
npm install
cd ../..
```

### 4. Start the Application

Open **two terminal windows** from the project root:

**Terminal 1 — Backend:**
```bash
cd webapp/backend
uv run uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Frontend:**
```bash
cd webapp/frontend
npm run dev
```

### 5. Open the App

| Service | URL |
|---------|-----|
| **Frontend** | http://localhost:3000 |
| **Backend API** | http://localhost:8000 |
| **API Docs (Swagger)** | http://localhost:8000/docs |

## Usage

### 1. Upload Scenarios

Navigate to "New Run" and drag-and-drop your `scenarios.yaml` file. The app validates the file instantly and shows a table preview of all scenarios.

### 2. Configure Test Run

Click the **Settings** gear icon in the sidebar to configure:

| Section | Fields |
|---------|--------|
| **Environment** | Dev, Stage, or Prod |
| **Q4 Credentials** | Organization ID, User ID, Email, Password |
| **LLM Judge** | Model (Claude/GPT), API key |
| **Execution** | Parallel workers, retries, Q-Agent version, streaming |

Click **Save Configuration** to persist settings in your browser's localStorage.

### 3. (Optional) Add Ground Truth

Expand the **Factual Grounding** section below the scenario table to:
- Upload a ground truth dataset (CSV, XLSX, PDF, DOCX, or TXT)
- Upload an optional data dictionary (CSV or XLSX) for synonym mapping
- Set tolerance for numerical comparisons (percent or absolute)

### 4. (Optional) Attach Files

If your scenarios reference `file_attachment`, expand the **File Attachments** section and upload the file. The app will flag this as "Required" when needed.

### 5. Run Tests

Click **Start Test Run**. Monitor real-time progress via WebSocket — each scenario shows its status as it completes.

### 6. Review Results

After completion, an interactive HTML dashboard appears with:
- Summary statistics (Total, Passed, Failed, Needs Review)
- Full conversation viewer for each scenario
- LLM Judge reasoning with formatted pass/fail criteria
- Tool call details and error messages
- Grounding verification results (when ground truth is provided)

Click **Export HTML** to download the dashboard as a standalone HTML file you can share.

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
uv run python3 -m pytest webapp/backend/tests/ -v
```

### Project Structure

```
Q-Agent-Evaluation-Framework/
├── config/               # Shared configuration (settings, constants, paths)
├── src/                  # Core evaluation engine
│   ├── adapters/        # QAgent API adapter + response parser
│   ├── services/eds/    # Edge Data Service client (file uploads)
│   └── test_helpers/    # Scenario runner, logger, HTML viewer, normalizer
├── webapp/
│   ├── backend/         # FastAPI backend (API, WebSocket, test executor)
│   └── frontend/        # React + Vite + Tailwind frontend
├── pyproject.toml       # Core Python dependencies
└── uv.lock              # Locked dependency versions
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed system design.

### LLM Providers

Supports multiple LLM providers via LiteLLM. API keys are entered at runtime in the configuration form.

| Provider | Models | API Key Variable |
|----------|--------|------------------|
| Anthropic | Claude Sonnet 4, Claude 3.5 Haiku | `ANTHROPIC_API_KEY` |
| OpenAI | GPT-4o, GPT-4o Mini | `OPENAI_API_KEY` |

## Troubleshooting

### Backend won't start

1. Make sure you're in `webapp/backend/` when running uvicorn
2. Verify dependencies: `uv run python3 -c "import fastapi; import pandas; print('OK')"`
3. If imports fail, run `uv pip install -r webapp/backend/requirements.txt`

### Frontend won't start

1. Make sure you're in `webapp/frontend/`
2. Run `npm install` if `node_modules/` is missing
3. Check that port 3000 is not in use

### Token fetch failures

1. Verify Q4 Platform credentials in the Settings form
2. Check VPN connection
3. Ensure Playwright browsers are installed: `uv run playwright install chromium`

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
