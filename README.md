# Q-Agent Evaluation Framework

An agentic testing framework for QAgent, built on LangWatch Scenario. Simulate conversations, validate tool usage, and evaluate response quality with LLM-powered judging.

![Q-Agent Autonomy](assets/autonomy.png)

## 🎯 Testing Philosophy: The Agent Testing Pyramid

This framework implements the **Simulations** layer of the Agent Testing Pyramid:

```
                    ╱╲
                   ╱  ╲
                  ╱    ╲
                 ╱ Simu-╲  ← This Framework
                ╱ lations╲
               ╱──────────╲
              ╱            ╲
             ╱  Evaluations ╲
            ╱────────────────╲
           ╱                  ╲
          ╱     Unit Tests     ╲
         ╱______________________╲
```

**Three layers of AI agent testing:**

1. **Unit Tests** (Base) - Validates deterministic software components
   - Tests: API connections, data pipelines, memory storage, authentication
   - Output: Pass/fail on functional correctness and code behavior
   - Example: Does the tool function return data in the expected format?

2. **Evaluations** (Middle) - Measures quality of AI components with quantitative metrics
   - Tests: RAG retrieval accuracy, response faithfulness, generation quality
   - Metrics: Continuous scores (Faithfulness, Context Precision, BLEU, Toxicity)
   - Output: Numeric measurements for optimization (e.g., "87% context precision")
   - Example: Does changing the prompt improve retrieval from 80% to 90%?

3. **Simulations** (Top) - **← This Framework**
   - Tests: End-to-end conversation flows with real user scenarios
   - Output: Binary outcomes - Can the agent accomplish task X?
   - Example: Can the agent help a user check NVIDIA's stock price?

**Why Simulations Matter:**

This framework shifts focus from probabilistic metrics to **actionable outcomes**:
- ✅ Maps directly to business value
- ✅ Demonstrates real-world problem-solving capabilities
- ✅ Identifies specific capability gaps
- ✅ Communicates progress in non-technical terms

**Instead of asking** "How accurate is the system?"
**We ask:** "Can the agent successfully help a user check NVIDIA's stock price?"

Learn more: [The Agent Testing Pyramid](https://langwatch.ai/scenario/best-practices/the-agent-testing-pyramid) by LangWatch

## 🎬 Demo

Watch the framework in action:

![Q-Agent Test Framework Demo](assets/demo.gif)

## 🚀 Quick Start

### 1. Clone the Repository

**First time with Git?**

<details>
<summary><b>📦 Installing Git (click to expand)</b></summary>

**macOS:**
- Open Terminal (Applications > Utilities > Terminal)
- Type `git --version` - If not installed, you'll be prompted to install

**Windows:**
- Download Git from [git-scm.com/download/win](https://git-scm.com/download/win)
- Run the installer with default options

**Linux:**
```bash
sudo apt install git  # Debian/Ubuntu
sudo yum install git  # RHEL/CentOS
```
</details>

**Clone the repository:**

```bash
# Navigate to your projects folder (create if needed)
# macOS/Linux:
mkdir -p ~/projects && cd ~/projects

# Windows:
mkdir C:\Users\YourUsername\projects
cd C:\Users\YourUsername\projects

# Clone the repository
git clone https://github.com/q4mobile/Q-Agent-Evaluation-Framework.git
cd Q-Agent-Evaluation-Framework
```

### 2. Install uv (Fast Python Package Manager)

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### 3. Setup Dependencies

```bash
# Update uv to latest version (recommended)
uv self update

# Install dependencies (creates venv and installs all packages)
uv sync

# Install Playwright browsers
uv run playwright install chromium
```

**What `uv sync` does:**
- ✅ Creates virtual environment automatically (`.venv` folder)
- ✅ Installs all dependencies from `pyproject.toml` and `uv.lock`
- ✅ Ensures reproducible builds with locked versions
- ✅ Installs Python 3.11+ if needed

### 4. Configure Environment

The framework uses environment-specific configuration files in the `environment/` directory:

```bash
# Environment files location
environment/.env.dev    # Development environment (default)
environment/.env.stage  # Staging environment
environment/.env.prod   # Production environment
```

**Setup environment files:**
**You must create all three files (`.env.dev`, `.env.stage`, `.env.prod`) even if you only plan to run dev.**

1. Copy the example template to create your environment files:
```bash
# Create environment directory (if it doesn't exist)
mkdir -p environment

# Copy example template to create your environment files
# macOS/Linux:
cp .env.example environment/.env.dev
cp .env.example environment/.env.stage
cp .env.example environment/.env.prod

# Windows:
copy .env.example environment\.env.dev
copy .env.example environment\.env.stage
copy .env.example environment\.env.prod
```

2. Edit each environment file with environment-specific values:
   - `environment/.env.dev` - Development credentials and config (default)
   - `environment/.env.stage` - Staging credentials and config
   - `environment/.env.prod` - Production credentials and config

**Important:** The framework ultimately loads the correct environment file based on CLI flags (`--dev`, `--stage`, `--prod`). However, settings are initialized at import time using `TEST_ENV` (defaults to `dev`), so `environment/.env.dev` (or equivalent environment variables) must be present even if you plan to run `--stage` or `--prod`.

**Required variables in each file:**
- `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` (for LLM judging)
- `ORGANIZATION_ID`, `USER_ID`, `USER_EMAIL`, `PASSWORD`
- `ORGANIZATION_NAME`, `SYMBOL`, `EXCHANGE`, `Q4_SECURITY_ID`
- Other configuration values

**Note:** If no environment flag is specified, the framework defaults to `dev` environment.

See [Configuration](#-Configuration) section below for all options.

### 5. Verify Setup

```bash
# Check virtual environment was created
ls .venv  # Should show the virtual environment folder

# Check Python version
uv run python --version  # Should show Python 3.11+

# Check Playwright installation
uv run playwright --version  # Should show Playwright version
```

### 6. Run Tests

```bash
# Critical tests (defaults to dev environment if no flag specified)
uv run pytest tests/langwatch-scenarios/ -m critical -v -n 5

# Explicitly specify environment
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --stage -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --prod -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --feature -v -n 5

# Full test suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# Specific scenario by TestRail ID
uv run pytest tests/langwatch-scenarios/ -k "21398569" --dev -v

# Feature environment (uses environment/.env.feature)
uv run pytest tests/langwatch-scenarios/ -m full --feature -v -n 5
```

## 📋 Prerequisites

- **Python 3.11+**
- **uv** - Fast Python package manager ([install](https://github.com/astral-sh/uv#installation))
- **Q Agent API** - Running locally or remotely
- **LLM API key** - Anthropic or OpenAI

**Dependency Management:** Dependencies are managed via `pyproject.toml` and `uv.lock` for reproducible builds. Simply run `uv sync` after cloning the repository.

## ⚙️ CLI Options Reference

| Option | Description |
|--------|-------------|
| `--dev` | Use dev environment (default if no flag specified) |
| `--stage` | Use stage environment |
| `--prod` | Use production environment |
| `--feature` | Use feature environment (loads `environment/.env.feature`) |
| `--url=URL` | Quick override: sets BASE_URL and Q_AGENT_API from URL (e.g., `https://sbr-2664.connect.dev.q4inc.com`) |
| `--feature-url=URL` | Alias for `--url` |
| `-m critical` | Run critical tests only |
| `-m full` | Run full test suite |
| `-n 4` | Run with 4 parallel workers |
| `-v` | Verbose output |
| `-s` | Show print statements |
| `-k "keyword"` | Filter tests by keyword |
| `--q-version=sidecar-v2` | QAgent multi-agent mode with memory |
| `--q-version=sidecar-v1-memory` | QAgent single-agent with memory |
| `--q-version=sidecar-v1` | QAgent single-agent without memory |
| `--q-version=legacy` | Legacy QAgent (no version param) |
| `--stream=true` | Enable streaming responses |
| `--stream=false` | Disable streaming responses |

## 🔧 Configuration

Environment-specific configuration files are located in the `environment/` directory:
- `environment/.env.dev` - Development environment (default)
- `environment/.env.stage` - Staging environment
- `environment/.env.prod` - Production environment
- `environment/.env.feature` - Feature branch environment (for testing feature deployments)

Each environment file should contain:

```bash
# LLM Provider (choose one - supports 2 providers)
ANTHROPIC_API_KEY=sk-ant-...       # Anthropic Claude (recommended)
OPENAI_API_KEY=sk-proj-...         # OpenAI GPT

# QAgent API (URLs are set automatically based on environment flag)
# Dev: https://connect.dev.q4inc.com/api/ai-partner-api
# Stage: https://connect.stage.q4inc.com/api/ai-partner-api
# Prod: https://connect.q4inc.com/api/ai-partner-api
Q_AGENT_API=https://connect.dev.q4inc.com/api/ai-partner-api
BASE_URL=https://connect.dev.q4inc.com

# Credentials (may differ per environment)
ORGANIZATION_ID=your-org-uuid
USER_ID=your-user-uuid
USER_EMAIL=your-email@example.com
PASSWORD=your-password

# QAgent Configuration
Q_AGENT_VERSION=sidecar-v1-memory
IS_STREAM_ENABLED=false

# Test Data (may differ per environment)
ORGANIZATION_NAME=Your Org Name
SYMBOL=NVDA
EXCHANGE=NASDAQ
Q4_SECURITY_ID=your-security-id

# TestRail (optional)
TESTRAIL_PROJECT_ID=27
TESTRAIL_SUITE_ID=64258

# Scenario Framework
SCENARIO_MODEL=claude-sonnet-4-5
SCENARIO_CACHE_KEY=  # Empty = no caching
```

**Note:** The `Q_AGENT_API` and `BASE_URL` fallback values are set based on the environment flag (`--dev`, `--stage`, `--prod`) only when those variables are not already set. If you copy `.env.example` into `environment/.env.stage` or `environment/.env.prod`, update or remove the dev URLs in that file to avoid using the dev endpoints.

### Testing Feature Branches

**Option 1: Using `.env.feature` file (Recommended)**

1. Update `environment/.env.feature` with your feature branch URLs:
   ```bash
   BASE_URL=https://sbr-2664.connect.dev.q4inc.com
   Q_AGENT_API=https://sbr-2664.connect.dev.q4inc.com/api/ai-partner-api
   ```

2. Run tests with `--feature` flag:
   ```bash
   # Simple and clean
   uv run pytest tests/langwatch-scenarios/ -m full --feature -v -n 5
   
   # Single scenario
   uv run pytest tests/langwatch-scenarios/ -k "21398568" --feature -v
   ```

**Option 2: Quick override with `--url` flag (No file changes needed)**

```bash
# Test against feature branch (automatically sets both BASE_URL and Q_AGENT_API)
uv run pytest tests/langwatch-scenarios/ -m full --url=https://sbr-2664.connect.dev.q4inc.com -v -n 5

# Works with any URL format - the framework automatically strips common suffixes:
uv run pytest tests/langwatch-scenarios/ --url=https://sbr-2664.connect.dev.q4inc.com/home -v
uv run pytest tests/langwatch-scenarios/ --url=https://sbr-2664.connect.dev.q4inc.com/api/ai-partner-api -v
# All resolve to: BASE_URL=https://sbr-2664.connect.dev.q4inc.com
#                 Q_AGENT_API=https://sbr-2664.connect.dev.q4inc.com/api/ai-partner-api

# Localhost
uv run pytest tests/langwatch-scenarios/ --url=http://localhost:8000 -v
```

**How it works:**
- `BASE_URL` → Used for token fetching (login to frontend)
- `Q_AGENT_API` → Used for all Q-Agent API calls (where agent/backend logic runs)
- **`--feature`** loads URLs from `environment/.env.feature`
- **`--url`** overrides URLs via CLI (uses dev credentials by default)

**Use cases:**
- Testing backend (Agno) changes in feature branches
- Running tests against localhost
- QA validation of deployed feature environments

## 📝 Scenario Configuration

All scenarios are defined in `tests/langwatch-scenarios/scenarios.yaml`:

```yaml
# Scripted scenario (predefined user queries)
- testrail_id: 21398569
  name: "Scenario Name"
  description: |
    User persona and goals...
  markers:
    - critical
    - full
  user_query: "User's question"
  file_attachment: "documents/earnings_transcript.pdf"  # Optional
  tool_checkers:
    - check_search_securities_tool
  judge_criteria:
    - "QAgent must provide accurate information"
  max_turns: 2

# Unscripted scenario (dynamic conversation driven by description)
- testrail_id: 21398574
  name: "Update Contact Email"
  description: |
    User wants to update email for a contact.
    The user speaks concisely and confirms when asked.
  markers:
    - full
  unscripted: true  # UserSimulatorAgent generates responses dynamically
  tool_checkers: []
  judge_criteria:
    - "QAgent must update the email address"
  max_turns: 8
```

### Available Markers

| Marker | Description |
|--------|-------------|
| `critical` | Critical scenarios - run with `-m critical` |
| `full` | Full test suite - run with `-m full` |
| `skip` | Skip this scenario - exclude with `-m "not skip"` |
| `file-upload` | Scenarios with file attachments |

### Adding New Scenarios

**3 Steps:**
1. Edit `tests/langwatch-scenarios/scenarios.yaml`
2. Copy a template below and fill in your values
3. Run: `uv run pytest tests/langwatch-scenarios/ -k "YOUR_TESTRAIL_ID" --dev -v`

No Python code changes needed!

---

#### Template 1: Scripted Scenario (Simple Q&A)

Use when you have a **specific question** to test.

```yaml
- testrail_id: 12345678
  name: Your Scenario Name
  description: Brief description of what this tests
  markers:
    - full
  user_query: Your user's question here?
  tool_checkers: []
  judge_criteria:
    - QAgent must provide X
    - QAgent must include Y
  max_turns: 2
```

---

#### Template 2: Unscripted Scenario (Dynamic Conversation)

Use when testing **multi-step workflows** where user responses depend on agent output.

```yaml
- testrail_id: 12345678
  name: Your Scenario Name
  description: |
    User wants to accomplish X.
    The user speaks concisely and directly.
    When presented with options, the user picks one quickly.
    After completion, the user asks for confirmation.
  markers:
    - full
  unscripted: true
  tool_checkers: []
  judge_criteria:
    - QAgent must complete action X
    - QAgent must confirm the result when asked
  max_turns: 6
```

---

#### Template 3: With File Attachment

```yaml
- testrail_id: 12345678
  name: Your Scenario Name
  description: Analyze the uploaded document
  markers:
    - full
    - file-upload
  user_query: Summarize the key points from this document
  file_attachment: "documents/your-file.pdf"
  tool_checkers: []
  judge_criteria:
    - QAgent must summarize the uploaded document
  max_turns: 2
```

Place files in `testdata/documents/` folder.

---

#### Writing Good Judge Criteria

| Good | Bad |
|------|-----|
| `QAgent must provide the top 5 shareholders ranked by position` | `Check shareholders` (too vague) |
| `QAgent must confirm whether John works at Company X` | `Response should be good` (not measurable) |
| `QAgent must provide a numerical stock price for NVDA` | `Agent calls get_stock_price tool` (tests implementation, not outcome) |

**Tips:**
- Start with `QAgent must...`
- Focus on **outcomes**, not how the agent gets there
- Be specific about what data should be provided
- Multiple criteria = ALL must pass

---

#### Quick Reference

| Field | Required | Notes |
|-------|----------|-------|
| `testrail_id` | Yes | Unique integer |
| `name` | Yes | Short descriptive name |
| `description` | Yes | What this tests (also UserSimulator context for unscripted) |
| `markers` | Yes | At least one: `critical`, `full`, `skip`, `file-upload` |
| `user_query` | One of these | Single user message |
| `user_queries` | One of these | List of messages (multi-turn scripted) |
| `unscripted: true` | One of these | Dynamic conversation |
| `tool_checkers` | Yes | List (can be empty `[]`) |
| `judge_criteria` | Yes | At least one criterion |
| `max_turns` | Yes | Integer ≥1 (use 2 for scripted, 6-8 for unscripted) |
| `file_attachment` | No | Path relative to `testdata/` |

---

#### Skipping Scenarios

```bash
# Run all except skipped
uv run pytest tests/langwatch-scenarios/ -m "not skip" -v

# Skip specific scenario by ID
uv run pytest tests/langwatch-scenarios/ -k "not 21398574" -v
```

## 🔗 TestRail Integration

Add to your environment files (`environment/.env.dev`, `.env.stage`, `.env.prod`):
```bash
TESTRAIL_PROJECT_ID=27
TESTRAIL_SUITE_ID=64258
```

After tests run, a JSON report is generated:
- **Filename**: `testrail-{project_id}-{suite_id}-report.json`
- **Format**: Compatible with `stratus-testrail-reporter` GitHub Action

| Pytest | TestRail | Status ID |
|--------|----------|-----------|
| passed | Pass | 1 |
| failed | Failed | 5 |
| skipped | Blocked | 2 |

## 🤖 LLM Providers

Supports 2 LLM providers via LiteLLM. Choose one:

```bash
# Anthropic Claude (recommended for best quality)
ANTHROPIC_API_KEY=sk-ant-...
SCENARIO_MODEL=claude-sonnet-4-5

# OpenAI GPT
OPENAI_API_KEY=sk-proj-...
SCENARIO_MODEL=gpt-4o-mini
```

See `.env.example` for detailed setup instructions and more model options.

## 🔄 CI/CD Integration

### Required Secrets

```bash
ANTHROPIC_API_KEY          # or OPENAI_API_KEY
Q_AGENT_API
ORGANIZATION_ID
USER_ID
USER_EMAIL
PASSWORD
ORGANIZATION_NAME
SYMBOL
EXCHANGE
Q4_SECURITY_ID
BASE_URL
```

### Pipeline Commands

```bash
# Install dependencies
curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync  # Installs from pyproject.toml and uv.lock
uv run playwright install chromium

# Run tests
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4
```

## 🔍 Troubleshooting

### Login Issues
- Verify credentials in environment files (`environment/.env.{dev|stage|prod}`)
- Check that the correct environment file exists for your selected environment
- Verify USER_EMAIL and PASSWORD are set correctly
- Check BASE_URL is correct (automatically set by environment flag, but can be overridden)
- Login logic is in `src/browser_automation/login.py`

### Token Fetching Issues
- Check Playwright is installed: `playwright install chromium`
- Run with `-s` flag to see detailed logs

### Scenario Logs

**Human-Readable Conversation Logs** (Primary debugging method):
- Each scenario run creates a detailed log file in `logs/conversations/`
- Filename format: `{TESTRAIL_ID}_{STATUS}_{TIMESTAMP}.log`
- Example: `21398594_FAILED_20260126_143022.log`
- Contains:
  - Scenario metadata (name, description, status)
  - Evaluation results (reasoning, passed/failed criteria)
  - Full turn-by-turn conversation with tool calls and results
  - Truncated system prompts and long tool outputs for readability

**When a test fails**, simply open the corresponding `.log` file to see exactly what happened.

**Example log file structure:**
```
================================================================================
SCENARIO: 21398594 - Check NVIDIA Stock Price (Unscripted)
STATUS: FAILED
TIMESTAMP: 2026-01-26T14:30:22.123Z
================================================================================

DESCRIPTION:
User wants to check NVIDIA's stock price using unscripted conversation.

EVALUATION RESULTS:
--------------------------------------------------------------------------------
Status: FAILED

Reasoning:
The agent failed to provide accurate stock price information...

Failed Criteria:
{
  "accurate_data": false,
  "tool_usage": true
}

FULL CONVERSATION:
================================================================================

[TURN 1 - USER]
--------------------------------------------------------------------------------
Can you check NVIDIA's stock price for me?

[TURN 1 - ASSISTANT]
--------------------------------------------------------------------------------
I'll check NVIDIA's stock price for you.

Tool Calls:
  - get_stock_price
    {
      "symbol": "NVDA",
      "exchange": "NASDAQ"
    }

[TOOL RESULT - get_stock_price]
--------------------------------------------------------------------------------
{"price": 875.43, "currency": "USD", "timestamp": "2026-01-26T14:30:00Z"}

[TURN 2 - USER]
--------------------------------------------------------------------------------
...
================================================================================
END OF CONVERSATION
================================================================================
```

**JSONL Logs** (Machine-readable):
- Scenario runs are also logged to `logs/scenario-jsonl/scenario-results.jsonl`
- Contains structured JSON data for programmatic analysis
- Includes `full_conversation` field with complete message history

### "No response from LLM" Errors
This error occurs when the judge prompt + conversation history exceeds token limits:
```
Exception: No response from LLM: ModelResponse(..., prompt_tokens=25392, completion_tokens=2, content=None)
```
**Solutions:**
- Reduce `max_turns` for the scenario (recommended: ≤ 6 for complex scenarios)
- The framework uses a condensed judge prompt (~1,100 tokens) to minimize overhead
- Consider using a model with larger context window for complex scenarios

### "Invalid tool call from judge agent" Errors
This error occurs when the judge LLM tries to call QAgent tools instead of judge tools:
```
Exception: Invalid tool call from judge agent: get_contacts_platform
```
**Cause:** The judge sees QAgent's tool calls in the conversation and gets confused.
**Solution:** The framework includes anti-hallucination protections in the judge prompt. If this persists, report the issue.

### YAML Syntax Errors
- Use a YAML validator
- Check indentation (spaces, not tabs)
- Verify all required fields are present

### Parallel Execution Issues
- Try reducing workers: `-n 2` instead of `-n auto`
- Token fetching is session-scoped and parallel-safe

### Dependency Installation Issues
- Ensure `uv` is installed: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- If `uv sync` fails, try: `uv lock --upgrade` then `uv sync`
- Verify `pyproject.toml` and `uv.lock` are present in the project root
- For fresh installs, delete `.venv` and run `uv sync` again

### Environment Configuration Issues
- Verify environment files exist: `environment/.env.dev`, `environment/.env.stage`, `environment/.env.prod`
- Check that required variables are set in the environment file for your selected environment
- Default environment is `dev` if no flag is specified
- Environment files are automatically loaded based on `--dev`, `--stage`, or `--prod` flags

## ✨ Best Practices

1. **Use YAML for scenarios** - No code changes needed
2. **Apply markers** - `critical` for essential, `full` for comprehensive, `skip` to disable
3. **Test locally first** - Use `-k "ScenarioName"` for single scenarios
4. **Parallel execution** - Use `-n 4` for 2-3x speedup
5. **Environment flags** - Use `--dev` (default), `--stage`, or `--prod` to select environment
6. **Keep credentials secure** - Never commit environment files (`environment/.env.*` are gitignored)
7. **Environment-specific config** - Use separate environment files for different environments
8. **Limit max_turns** - Keep `max_turns` ≤ 6 for complex/unscripted scenarios to avoid token limits
9. **Use unscripted sparingly** - Unscripted scenarios are more realistic but consume more tokens

## 📚 Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) - Framework internals and design
- `pyproject.toml` - Project dependencies and configuration
- `uv.lock` - Locked dependency versions for reproducible builds
- `.env.example` - Configuration template (copy to `environment/.env.{dev|stage|prod}`)
- `environment/` - Environment-specific configuration files
- `tests/langwatch-scenarios/scenarios.yaml` - Scenario examples

---

**Quick Reference:**
```bash
# Critical tests (defaults to dev)
uv run pytest tests/langwatch-scenarios/ -m critical -v -n 5

# Explicitly specify environment
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --stage -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --prod -v -n 5

# Full suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# QAgent version variants
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=sidecar-v2 -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=sidecar-v1-memory -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=sidecar-v1 -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=legacy -v -n 5

# Streaming options
uv run pytest tests/langwatch-scenarios/ -m critical --dev --stream=true -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --stream=false -v -n 5
```
