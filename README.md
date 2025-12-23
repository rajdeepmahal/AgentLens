# Q-Agent Testing Framework

Q-Agent Testing Framework is based on langwatch scenario framework, it can:

- Simulate and test QAgent behavior across diverse user–agent conversations, including edge and boundary cases
- Evaluate and judge conversation quality at any turn, enabling advanced multi-turn scenario control
- Custom integration with external LLMs (openAI, anthropic) to automatically assess conversations against defined evaluation criteria
- Execute fast, parallelizable automated tests across multiple environments (dev, stage, prod)
- Supports parameterized test runs, allowing you to easily specify test sets (such as "critical", "full", or any custom marker) and target environment (`dev`, `stage`, `prod`) from the command line.

## Framework Architecture

The framework follows a **modular, layered architecture** designed for extensibility and maintainability:

### Core Modules

- **`config/`** - Centralized configuration management
  - `constants.py` - HTTP timeouts, status codes, JWT settings
  - `paths.py` - Project paths (no more `Path(__file__).parent.parent.parent`)
  - `mime_types.py` - File type detection for uploads
  - `settings.py` - Environment variable loading

- **`src/auth/`** - Authentication utilities
  - `jwt_token.py` - JWT token parsing and expiry tracking

- **`src/services/`** - Business logic services
  - `auth_manager.py` - Centralized authentication with token caching
  - `eds/` - Q4 Edge Data Service (modular architecture)
    - `client.py` - GraphQL client (infrastructure)
    - `operations.py` - GraphQL operation definitions
    - `file_processor.py` - File upload business logic
  - `eds_service.py` - Legacy wrapper (backward compatible)

- **`src/adapters/`** - External API adapters
  - `q_agent_adapter.py` - QAgent API wrapper
  - `q_agent_config.py` - Configuration encapsulation
  - `q_agent_parser.py` - Response parsing

- **`src/browser_automation/`** - Playwright-based automation
  - `token_fetcher.py` - Token extraction from Q4 Platform
  - `login.py` - Single source of truth for login logic

### Key Design Principles

✅ **Single Responsibility** - Each module has one clear purpose  
✅ **Open/Closed** - Easy to extend without modifying existing code  
✅ **Dependency Injection** - Services accept dependencies for testability  
✅ **100% Backward Compatible** - All refactorings maintain existing APIs

### Usage Examples

#### Using QAgent Adapter (New Way)
```python
from src.adapters.q_agent_config import QAgentConfig
from src.adapters.q_agent_adapter import QAgent

# Clean, single-parameter initialization
config = QAgentConfig.from_settings()
agent = QAgent(config=config)
```

#### Using EDS for File Upload (New Way)
```python
from src.services.eds import EDSClient, EDSFileProcessor

async with EDSClient() as client:
    processor = EDSFileProcessor(client)
    result = await processor.process_file("document.pdf")
    print(f"Parsed: {result['parsedFileS3Id']}")
```

#### Legacy APIs (Still Supported)
```python
# Old QAgent API (still works)
agent = QAgent(base_url="...", organization_id="...")

# Old EDS API (still works)
from src.services.eds_service import EDSService
service = EDSService()
result = await service.process_file("document.pdf")
```

# Example


## Scenario Example: Running and Tool Checking

Below is an example of how scenarios are defined and how tool usage is automatically validated by the framework.

### Example Scenario Definition (`tests/langwatch-scenarios/scenarios.yaml`):

```yaml
- testrail_id: 21398591
  name: "Engagement Quarter Comparison"
  description: |
    The user asks how this quarter's engagement compares to last quarter.
  markers:
    - critical
    - full
  user_query: "How does this quarter's engagement compare to last quarter?"
  tool_checkers:
    - check_get_engagements_tool
  judge_criteria:
    - "QAgent must compare this quarter's engagement to last quarter."
  max_turns: 2
```

### Example Test Code: Scenario Run with Tool Checking

Below is a focused scenario run illustration. The framework executes all such tests in parallel, checks tool invocation, and validates scenario outcomes automatically.

```python
import pytest
from langwatch_scenarios.scenario_utils import run_scenario, check_get_contact_page_views_engagement_aggregate_tool

@pytest.mark.scenario('Contact Email and Page Views Engagement')
def test_21398589_given_contact_email_and_page_views_engagement_scenario_when_run_then_should_call_page_views_tool_and_meet_judge_criteria():
    """
    21398589: [Given] scenario 'Contact Email and Page Views Engagement' [When] scenario is executed [Then] the 'get_contact_page_views_engagement_aggregate' tool must be called and judge criteria must pass
    """
    # Arrange: Specify scenario by name
    scenario_name = "Contact Email and Page Views Engagement"

    # Act: Execute scenario run (multi-turn test)
    run_result = run_scenario(scenario_name)

    # Assert: Check tool was called at least once
    assert check_get_contact_page_views_engagement_aggregate_tool(run_result.tool_calls), \
        "Expected 'get_contact_page_views_engagement_aggregate' tool was not called!"

    # Assert: Scenario passed all judge criteria
    assert run_result.passed, "Scenario did not meet all judge/evaluation criteria."
```

## Quick Start

### 1. Install uv (Fast Python Package Manager)

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# Or using pip
pip install uv
```

### 2. Setup (Automated)

```bash
# Run setup script (uses uv for fast installation)
python setup.py

# Configure .env file with your credentials
cp .env.example .env  # macOS/Linux
copy .env.example .env  # Windows
# Edit .env with your settings
```

### 3. Run Tests

**Run tests using uv (automatically manages virtual environment):**

```bash
# Critical tests (quick validation)
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5

# Full test suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# Specific scenario by TestRail ID
uv run pytest tests/langwatch-scenarios/ -k "21398569" --dev -v

# Different environments
uv run pytest tests/langwatch-scenarios/ -m critical --stage -v -n 5  # Stage
uv run pytest tests/langwatch-scenarios/ -m critical --prod -v -n 5   # Production

# Legacy backend (no streaming)
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=legacy --stream=false -v -n 5
```

**Parallel Execution:**
The framework supports `pytest-xdist` for massive speedups. Parallel workers coordinate authentication through a shared file lock.

```bash
# Auto-detect CPU cores
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n auto

# Specific number of workers (recommended: 4-5)
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5
```

## Prerequisites

- **uv** - Fast Python package manager ([install](https://github.com/astral-sh/uv#installation))
- Python 3.11+
- Q Agent API running (local or remote)
- LLM API key (Anthropic, OpenAI, or Google)
- Playwright (auto-installed by setup script)

## Architecture Overview

```text
[ User / CI Pipeline ]
       │
       ▼
[ Pytest Runner (xdist) ] ────────────────┐
       │                                  │
       ▼                                  ▼
[ Authentication Layer ] <────────> [ Scenario Engine ]
(AuthManager + FileLock)            (LangWatch Framework)
       │                                  │
       ▼                                  ▼
[ Playwright Fetcher ]            [ QAgent Adapter ] <───> [ QAgent API ]
(Token Extraction)                        │
                                          ▼
                                 [ Response Parser ]
                                          │
                                          ▼
                                 [ Judge Agent (LLM) ]
                                          │
                                          ▼
                                 [ TestRail Reporter ]
```

```
Q-Agent-Test-Framework/
├── setup.py                    # Automated setup script (cross-platform)
├── pytest.ini                  # Pytest configuration
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variables template
├── .q4_token                   # Hidden token cache (auto-generated, git-ignored)
│
├── src/
│   ├── browser_automation/      # Browser automation utilities
│   │   ├── login.py            # Single source of truth for Q4 Platform login
│   │   └── token_fetcher.py    # Q4 Platform token extraction
│   ├── services/               # Backend API services
│   │   ├── auth_manager.py     # Centralized token lifecycle & 401 recovery
│   │   └── eds_service.py      # Headless file upload & parsing (5-step sequence)
│   ├── test_helpers/           # Test utilities
│   │   ├── tool_checker.py     # Tool call verification helpers
│   │   └── scenario_loader.py  # YAML scenario loader and validator
│   ├── test_framework/         # Pytest framework core
│   │   ├── fixtures/           # Pytest fixtures (auth, api)
│   │   ├── hooks/              # Pytest hooks and logging filters
│   │   └── patches/             # Runtime patches
│   └── adapters/               # Q Agent API adapters
│       ├── q_agent_adapter.py  # QAgent API orchestration
│       └── q_agent_parser.py   # QAgent response & tool-call parsing
```

## Architecture Highlights

### Reactive Authentication (AuthManager)

The framework uses a centralized `AuthManager` to handle the Q4 Platform login lifecycle. It is designed for both developer speed and CI/CD stability.

- **Proactive Protection**: Checks JWT expiry before starting tests. If < 5 mins remains, it auto-refreshes.
- **Reactive Recovery**: If an API call returns `401 Unauthorized` mid-test, the adapter automatically refreshes the token and retries the request exactly once.
- **Parallel Coordination**: Uses `FileLock` to ensure only ONE parallel worker spins up a browser for login, while others wait and share the resulting token.

### Headless File Upload (EDSService)

The framework supports API-driven file uploads without a browser, following the exact Q4 sequence:
1. `CreateUploadUrl` (Original file)
2. Physical S3 PUT (Binary data)
3. `parseDocument` (Extraction)
4. `CreateUploadUrl` (Parsed text)
5. Physical S3 PUT (Extracted string)

This enables scenario tests to analyze documents (PDF, CSV, etc.) with zero UI overhead.

### Scalable Response Parsing

To keep the `QAgent` adapter maintainable, all response-processing logic is isolated in `QAgentResponseParser`. It converts Q4-specific JSON (including complex `toolCallHistory`) into standard OpenAI-compatible messages for the LangWatch `JudgeAgent`.

### Login System (Single Source of Truth)

All Q4 Platform authentication is handled by one function:

```python
# src/browser_automation/login.py
def q4_platform_login(page, email, password, base_url):
    """
    Performs login and verifies success via "Peer news" button.
    Used by token fetcher.
    """
```

**Benefits:**
- **One function** - Update login logic in one place
- **Built-in verification** - Always checks for successful login
- **Zero duplication** - DRY principle enforced
- **Easy debugging** - Single point of failure to investigate

### Test Framework Structure

```
src/test_framework/
├── fixtures/           # Pytest fixtures
│   ├── auth_fixtures.py    # Token fetching (session-scoped)
│   └── api_fixtures.py     # API client (session-scoped)
├── hooks/              # Pytest hooks
│   ├── pytest_hooks.py     # CLI options, session config
│   └── logging_filters.py  # Log filtering (LangWatch errors)
└── patches/            # Runtime patches
    └── judge_agent_patch.py # JudgeAgent monkey-patch
```

**Key Design Decisions:**
- **Session-scoped token fetching** - Fetch once, use everywhere
- **API-First Architecture** - Headless by default for performance
- **Modular organization** - Easy to find and maintain

## Configuration

Create `.env` file from `.env.example`:

```bash
# LLM Provider (choose one)
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-proj-...
GOOGLE_API_KEY=...

# QAgent API Configuration
Q_AGENT_API=http://localhost:4000/api/ai-partner-api
ORGANIZATION_ID=your-org-uuid
USER_ID=your-user-uuid
USER_EMAIL=your-email@example.com
Q_AGENT_VERSION=sidecar-v1-memory
IS_STREAM_ENABLED=false
# ACCESS_TOKEN is handled automatically. No need to set it here.

# Test Data
ORGANIZATION_NAME=Your Org Name
SYMBOL=NVDA
EXCHANGE=NASDAQ
Q4_SECURITY_ID=your-security-id

# TestRail Integration (optional)
TESTRAIL_PROJECT_ID=27
TESTRAIL_SUITE_ID=64258

# Scenario Framework
SCENARIO_MODEL=claude-sonnet-4-5
SCENARIO_CACHE_KEY=  # Empty = no caching (fresh API calls)
```

## Test Commands

### Test Commands

Run tests using pytest directly:

### Scenario Tests (API-based)

```bash
# All scenarios
uv run pytest tests/langwatch-scenarios/ --dev -v

# Critical tests only (quick validation)
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4

# Full test suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 4

# Specific scenario by keyword
uv run pytest tests/langwatch-scenarios/ -k "NVIDIA" --dev -v

# Specific scenario by TestRail ID
uv run pytest tests/langwatch-scenarios/ -k "21398569" --dev -v

# With Q version and streaming options
uv run pytest tests/langwatch-scenarios/ --dev -v -n 4 --q-version=sidecar-v1 --stream=true
uv run pytest tests/langwatch-scenarios/ --dev -v -n 4 --q-version=legacy --stream=false
```

### Environment Selection

```bash
# Dev environment
uv run pytest tests/langwatch-scenarios/ --dev -v

# Stage environment
uv run pytest tests/langwatch-scenarios/ --stage -v

# Production environment
uv run pytest tests/langwatch-scenarios/ --prod -v
```

### Parallel Execution

```bash
# Auto-detect CPU cores
uv run pytest tests/langwatch-scenarios/ --dev -v -n auto

# Specific number of workers (recommended: 4-6)
uv run pytest tests/langwatch-scenarios/ --dev -v -n 4
```

## CLI Options Reference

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
| `--q-version=sidecar-v1` | QAgent version |
| `--stream=true` | Enable streaming |

## Scenario Configuration (YAML)

All scenarios are defined in `tests/langwatch-scenarios/scenarios.yaml`:

```yaml
- testrail_id: 21398569              # Required: TestRail case ID (positive integer)
  name: "Scenario Name"              # Required: Scenario name
  description: |                     # Required: Context
    User persona and goals...
  markers:                           # Required: Pytest markers (non-empty list)
    - critical
    - full
  user_query: "User's question"     # Required: User prompt (or use user_queries for multi-turn)
  tool_checkers:                     # Required: Tool verification (non-empty list)
    - check_search_securities_tool
    - check_get_stock_quote_tool
  judge_criteria:                    # Required: Success criteria (non-empty list)
    - "Criterion 1: What agent must accomplish"
    - "Criterion 2: Additional requirements"
  max_turns: 2                       # Required: Max conversation turns (positive integer)
```

### Adding New Scenarios

1. Edit `tests/langwatch-scenarios/scenarios.yaml`
2. Add new scenario following the structure above
3. **All fields are required** - ensure you include:
   - `testrail_id`, `name`, `description`
   - `markers` (at least one marker)
   - `tool_checkers` (at least one tool checker)
   - `judge_criteria` (at least one criterion)
   - `max_turns` (≥ 1)
   - Either `user_query` OR `user_queries`
4. Run: `uv run pytest tests/langwatch-scenarios/ -k "TestRailID" --dev -v`

No Python code changes needed!

## Login & Authentication

### Single Source of Truth

All Q4 Platform login logic is centralized in `src/browser_automation/login.py`:

```python
from src.browser_automation.login import q4_platform_login

# Used by token fetcher
q4_platform_login(page, email, password, base_url)
```

**Features:**
- ✅ **Single function** - One place for all login logic
- ✅ **Built-in verification** - Waits for "Peer news" button (universal login indicator)
- ✅ **Used everywhere** - Token fetcher, all tests
- ✅ **Easy to maintain** - Update login logic in one place

### Automatic Token Fetching

The framework automatically fetches Q4 Platform access tokens before running scenario tests:

- **Session-scoped**: Token fetched ONCE per test session
- **Cached**: All scenario tests reuse the same token
- **Smart skip**: Token fetch skipped if only UI tests are run
- **Parallel-safe**: Works correctly with `pytest -n auto`
- **Uses shared login**: Token fetcher uses `q4_platform_login()` function

### Test Execution Modes

**API Tests Only (Scenario Tests)**
```bash
uv run pytest tests/langwatch-scenarios/ --dev -v
```
- Fetches token once via browser automation
- All scenario tests use the cached token
- No UI browser opened for tests

## TestRail Integration

### Configuration

Add to `.env`:
```bash
TESTRAIL_PROJECT_ID=27
TESTRAIL_SUITE_ID=64258
```

Add TestRail IDs to scenarios in `scenarios.yaml`:
```yaml
- testrail_id: 21398569
  name: "My Scenario"
  # ... rest of scenario
```

### Generated Reports

After running tests, a JSON report is generated:
- **Filename**: `testrail-{project_id}-{suite_id}-report.json`
- **Format**: Compatible with `stratus-testrail-reporter` GitHub Action

### Status Mapping

| Pytest | TestRail | Status ID |
|--------|----------|-----------|
| passed | Pass | 1 |
| failed | Failed | 5 |
| skipped | Blocked | 2 |

## Supported LLM Providers

### Anthropic Claude
```bash
ANTHROPIC_API_KEY=sk-ant-...
SCENARIO_MODEL=claude-sonnet-4-5
```

### OpenAI GPT
```bash
OPENAI_API_KEY=sk-proj-...
SCENARIO_MODEL=gpt-4o-mini
```

### Google Gemini
```bash
GOOGLE_API_KEY=...
SCENARIO_MODEL=...
```

## CI/CD Integration

### Setup Secrets

```bash
ANTHROPIC_API_KEY          # or OPENAI_API_KEY
Q_AGENT_API               # QAgent API endpoint URL
ORGANIZATION_ID            # Organization UUID
USER_ID                    # User UUID
USER_EMAIL                 # User email
PASSWORD                   # Q4 Platform password
ORGANIZATION_NAME          # Test organization name
SYMBOL                     # Test symbol
EXCHANGE                   # Test exchange
Q4_SECURITY_ID             # Q4 security ID
BASE_URL                   # Q4 Platform base URL
Q_AGENT_VERSION            # QAgent version (optional)
IS_STREAM_ENABLED          # Enable streaming (optional)
TESTRAIL_PROJECT_ID        # Optional
TESTRAIL_SUITE_ID          # Optional
```

### Pipeline Commands

```bash
# Install uv (if not pre-installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies (10-20x faster than pip)
uv pip install -r requirements.txt
uv run playwright install chromium

# Create .env from secrets
cat > .env << EOF
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
Q_AGENT_API=${Q_AGENT_API}
ORGANIZATION_ID=${ORGANIZATION_ID}
USER_ID=${USER_ID}
USER_EMAIL=${USER_EMAIL}
PASSWORD=${PASSWORD}
# ... other vars
EOF

# Run tests
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4

# Upload to TestRail (optional)
# Use q4mobile/stratus-testrail-reporter@v1 GitHub Action
```

## Troubleshooting

### Login Issues
**Problem:** Login fails or times out

**Solutions:**
- Verify credentials in `.env` (USER_EMAIL, PASSWORD)
- Check Q4 Platform URL is correct (BASE_URL)
- Ensure "Peer news" button selector is still valid
- All login logic is in `src/browser_automation/login.py` - check there first

### Token Fetching Issues
**Problem:** Token fetch fails or returns None

**Solutions:**
- Verify credentials in `.env`
- Check Playwright is installed: `playwright install chromium`
- Ensure Q4 Platform URL is correct
- Token fetcher uses `q4_platform_login()` - check login function first
- Run with `-s` flag to see detailed logs

### YAML Syntax Errors
**Problem:** Scenarios fail to load

**Solutions:**
- Use YAML validator
- Check indentation (spaces, not tabs)
- Verify all required fields are present:
  - `testrail_id` (positive integer)
  - `name` (non-empty string)
  - `description` (non-empty string)
  - `markers` (non-empty list)
  - `tool_checkers` (non-empty list)
  - `judge_criteria` (non-empty list)
  - `max_turns` (positive integer ≥ 1)
  - Either `user_query` (string) OR `user_queries` (non-empty list)
- Test with single scenario first

### LangWatch 401/500 Errors
**Problem:** LangWatch errors in logs

**Solutions:**
- These are automatically filtered (non-fatal)
- Expected when no `LANGWATCH_API_KEY` is set
- Does not affect test execution

### Parallel Execution Issues
**Problem:** Tests fail when run in parallel

**Solutions:**
- Token fetching is session-scoped (runs once)
- Try reducing workers: `-n 2` instead of `-n auto`
- Check logs for resource conflicts

## Best Practices

### Test Development
1. **Use YAML for scenarios** - Keep configuration in `scenarios.yaml`, no code changes needed
2. **Apply markers** - Use `critical` for essential tests, `full` for comprehensive suites
3. **Test locally first** - Verify scenarios work before running against remote environments
4. **One scenario at a time** - Use `-k "ScenarioName"` to test new scenarios

### Test Execution
5. **Parallel execution** - Use `-n 4` for faster runs (2-3x speedup)
6. **Environment flags** - Use `--dev`, `--stage`, `--prod` instead of editing `.env`
7. **Disable caching in CI** - Set `SCENARIO_CACHE_KEY=` for fresh API calls

### Code Maintenance
8. **Login logic** - All login code is in `src/browser_automation/login.py` (single source of truth)
9. **Test helpers** - Put reusable utilities in `src/test_helpers/`
10. **Fixtures** - Add new fixtures to `src/test_framework/fixtures/`

### Security
13. **Keep credentials secure** - Never commit `.env` to version control
14. **Use environment variables** - Store secrets in CI/CD secrets, not in code
15. **Rotate credentials** - Update passwords regularly in `.env`

## Key Features

### Testing Capabilities
✅ **Parametrized testing** - 24+ scenarios in 1 test file  
✅ **YAML configuration** - No code changes to add scenarios  
✅ **Parallel execution** - 2-3x faster with `pytest -n 4`  
✅ **Environment switching** - Dev/stage/prod via CLI flags  

### Authentication & Login
✅ **Single source of truth** - All login logic in one function  
✅ **Automatic token fetching** - No manual token extraction  
✅ **Built-in verification** - Waits for "Peer news" button  
✅ **Smart caching** - Session-scoped fixtures for efficiency  

### Integrations
✅ **TestRail integration** - Automatic report generation  
✅ **Multi-provider LLM** - Anthropic, OpenAI, Google support  
✅ **LangWatch support** - Scenario evaluation framework  

### Code Quality
✅ **Modular architecture** - Clear separation of concerns  
✅ **DRY principle** - Zero code duplication  
✅ **Easy maintenance** - Single place to update login logic  

## Documentation

For detailed information, see:
- `.env.example` - All configuration options
- `tests/langwatch-scenarios/scenarios.yaml` - Scenario definitions and examples

---

**Quick Reference:**
```bash
# Critical tests (quick validation)
uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5

# Full test suite
uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5

# Different environments
uv run pytest tests/langwatch-scenarios/ -m critical --stage -v -n 5
uv run pytest tests/langwatch-scenarios/ -m critical --prod -v -n 5

# Legacy backend
uv run pytest tests/langwatch-scenarios/ -m critical --dev --q-version=legacy --stream=false -v -n 5
```
