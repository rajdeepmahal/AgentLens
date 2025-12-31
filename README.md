# Q-Agent Testing Framework

An agentic testing framework for QAgent, built on LangWatch Scenario. Simulate conversations, validate tool usage, and evaluate response quality with LLM-powered judging.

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

### 1. Install uv (Fast Python Package Manager)

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### 2. Setup

```bash
# Run setup script
python setup.py

# Configure credentials
cp .env.example .env  # Then edit with your settings
```

### 3. Run Tests

```bash
# Critical tests (quick validation)
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5

# Full test suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# Specific scenario by TestRail ID
uv run pytest tests/langwatch-scenarios/ -k "21398569" --dev -v
```

## 📋 Prerequisites

- **Python 3.11+**
- **uv** - Fast Python package manager ([install](https://github.com/astral-sh/uv#installation))
- **Q Agent API** - Running locally or remotely
- **LLM API key** - Anthropic, OpenAI, or Google

## ⚙️ CLI Options Reference

| Option | Description |
|--------|-------------|
| `--dev` | Use dev environment |
| `--stage` | Use stage environment |
| `--prod` | Use production environment |
| `-m critical` | Run critical tests only |
| `-m full` | Run full test suite |
| `-n 4` | Run with 4 parallel workers |
| `-v` | Verbose output |
| `-s` | Show print statements |
| `-k "keyword"` | Filter tests by keyword |
| `--q-version=sidecar-v1-memory` | QAgent with memory (cross-session context) |
| `--q-version=sidecar-v1` | QAgent without memory (session-only context) |
| `--q-version=legacy` | Legacy QAgent (no version param) |
| `--stream=true` | Enable streaming responses |
| `--stream=false` | Disable streaming responses |

## 🔧 Configuration

Create `.env` from `.env.example`:

```bash
# LLM Provider (choose one - supports 8 providers, see .env.example for all options)
ANTHROPIC_API_KEY=sk-ant-...       # Anthropic Claude
OPENAI_API_KEY=sk-proj-...         # OpenAI GPT
GOOGLE_API_KEY=...                 # Google Gemini
XAI_API_KEY=...                    # Grok (X.AI)
# AZURE_API_KEY=...                # Azure OpenAI
# AWS_ACCESS_KEY_ID=...            # AWS Bedrock
# OLLAMA_API_BASE=http://localhost:11434  # Ollama (local, free)

# QAgent API
Q_AGENT_API=http://localhost:4000/api/ai-partner-api
ORGANIZATION_ID=your-org-uuid
USER_ID=your-user-uuid
USER_EMAIL=your-email@example.com
Q_AGENT_VERSION=sidecar-v1-memory
IS_STREAM_ENABLED=false

# Test Data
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

## 📝 Scenario Configuration

All scenarios are defined in `tests/langwatch-scenarios/scenarios.yaml`:

```yaml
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
```

### Adding New Scenarios

1. Edit `tests/langwatch-scenarios/scenarios.yaml`
2. Add scenario with all required fields:
   - `testrail_id`, `name`, `description`
   - `markers` (at least one)
   - `tool_checkers` (list, can be empty)
   - `judge_criteria` (at least one)
   - `max_turns` (≥ 1)
   - `user_query` or `user_queries` (for multi-turn)
   - `file_attachment` (optional) - path relative to `testdata/`
3. Run: `uv run pytest tests/langwatch-scenarios/ -k "TestRailID" --dev -v`

No Python code changes needed!

**File Attachments:**
- Place files in `testdata/documents/`
- Reference as `"documents/filename.pdf"` in YAML
- File existence validated at collection time (fail-fast)

## 🔗 TestRail Integration

Add to `.env`:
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

Supports 8 LLM providers via LiteLLM. Choose one:

```bash
# Anthropic Claude (no prefix)
ANTHROPIC_API_KEY=sk-ant-...
SCENARIO_MODEL=claude-sonnet-4-5

# OpenAI GPT (no prefix)
OPENAI_API_KEY=sk-proj-...
SCENARIO_MODEL=gpt-4o-mini

# Google Gemini (requires "gemini/" prefix)
GOOGLE_API_KEY=...
SCENARIO_MODEL=gemini/gemini-1.5-pro

# Grok - X.AI (no prefix)
XAI_API_KEY=...
SCENARIO_MODEL=grok-beta

# Ollama - Local models (requires "ollama/" prefix, FREE)
OLLAMA_API_BASE=http://localhost:11434
SCENARIO_MODEL=ollama/llama3.2

# Azure OpenAI (requires "azure/" prefix)
AZURE_API_KEY=...
SCENARIO_MODEL=azure/gpt-4o

# AWS Bedrock (requires "bedrock/" prefix)
AWS_ACCESS_KEY_ID=...
SCENARIO_MODEL=bedrock/anthropic.claude-3-5-sonnet-20241022-v2:0
```

See `.env.example` for detailed setup instructions and more model options.

## 🔄 CI/CD Integration

### Required Secrets

```bash
ANTHROPIC_API_KEY          # or OPENAI_API_KEY, GOOGLE_API_KEY, XAI_API_KEY, etc.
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
uv pip install -r requirements.txt
uv run playwright install chromium

# Run tests
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4
```

## 🔍 Troubleshooting

### Login Issues
- Verify credentials in `.env` (USER_EMAIL, PASSWORD)
- Check BASE_URL is correct
- Login logic is in `src/browser_automation/login.py`

### Token Fetching Issues
- Check Playwright is installed: `playwright install chromium`
- Run with `-s` flag to see detailed logs

### YAML Syntax Errors
- Use a YAML validator
- Check indentation (spaces, not tabs)
- Verify all required fields are present

### Parallel Execution Issues
- Try reducing workers: `-n 2` instead of `-n auto`
- Token fetching is session-scoped and parallel-safe

## ✨ Best Practices

1. **Use YAML for scenarios** - No code changes needed
2. **Apply markers** - `critical` for essential, `full` for comprehensive
3. **Test locally first** - Use `-k "ScenarioName"` for single scenarios
4. **Parallel execution** - Use `-n 4` for 2-3x speedup
5. **Environment flags** - Use `--dev`, `--stage`, `--prod`
6. **Keep credentials secure** - Never commit `.env`

## 📚 Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) - Framework internals and design
- `.env.example` - All configuration options
- `tests/langwatch-scenarios/scenarios.yaml` - Scenario examples

---

**Quick Reference:**
```bash
# Critical tests
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5

# Full suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# Different environments
uv run pytest tests/langwatch-scenarios/ -m critical --stage -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --prod -v -n 5

# QAgent version variants
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=sidecar-v1-memory -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=sidecar-v1 -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=legacy -v -n 5

# Streaming options
uv run pytest tests/langwatch-scenarios/ -m critical --dev --stream=true -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --dev --stream=false -v -n 5
```
