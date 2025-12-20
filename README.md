# Q-Agent Testing Framework

A comprehensive testing framework for Q Agent, focused on API-based scenario testing with automated LLM-based evaluation.

## Quick Start

### 1. Setup (Automated)

```bash
# Run setup script (cross-platform)
python setup.py

# Activate virtual environment
source venv/bin/activate  # macOS/Linux
venv\Scripts\activate     # Windows

# Configure .env file with your credentials
```

### 2. Run Tests

**Using Simple Test Runner Scripts (Recommended):**

```bash
# macOS/Linux
./run.sh critical-dev     # Run critical tests in dev
./run.sh full-stage       # Run full suite in stage

# Windows
run.bat critical-dev      # Run critical tests in dev
run.bat full-stage        # Run full suite in stage
```

**Using Parallel Workers (CI/CD):**
The framework supports `pytest-xdist` for massive speedups. Parallel workers coordinate authentication through a shared file lock.

```bash
# Run with 5 parallel workers
./run.sh full-dev -n 5
```

**Or using pytest directly:**

```bash
# Run all scenarios
pytest tests/langwatch-scenarios/ --dev -v -n 4

# Run critical tests only (quick validation)
pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4
```

## Prerequisites

- Python 3.11+
- Q Agent API running (local or remote)
- LLM API key (Anthropic, OpenAI, or Google)
- Playwright (auto-installed by setup script)

## Project Structure

```mermaid
graph TD
    User_CI["User / CI Pipeline"] -->|"./run.sh dev"| Pytest_Runner
    
    subgraph Auth_Layer ["Authentication Layer (AuthManager)"]
        Settings_Memory["Memory (settings.ACCESS_TOKEN)"]
        Hidden_Cache[".q4_token (Disk)"]
        File_Lock["FileLock (xdist coordination)"]
        Token_Fetcher["Q4TokenFetcher (Playwright)"]
        
        Settings_Memory --- Hidden_Cache
        Hidden_Cache -->|"Expired / Missing"| File_Lock
        File_Lock -->|"Single Worker Login"| Token_Fetcher
        Token_Fetcher -->|"Fresh JWT"| Hidden_Cache
    end

    subgraph Scenario_Engine ["Scenario Orchestration (LangWatch)"]
        Pytest_Runner --> Scenario_Loader["Scenario Loader (YAML)"]
        Scenario_Loader -->|"Parametrize"| Test_Func["test_agent_scenarios.py"]
        
        Test_Func -->|"1. Upload"| EDS_Service["EDSService (Headless)"]
        EDS_Service -.->|"Auth"| Auth_Layer
        
        Test_Func -->|"2. Execute Agent"| QAgent_Adapter
        QAgent_Adapter -.->|"Auth"| Auth_Layer
        QAgent_Adapter <-->|"POST /chats"| QAgent_API["QAgent API"]
        
        QAgent_API -- "401 Error" --> QAgent_Adapter
        
        QAgent_API -->|"Raw JSON"| Response_Parser["QAgentResponseParser"]
        Response_Parser -->|"Structured Messages"| Judge_Agent["Judge Agent (LLM)"]
    end

    Judge_Agent -->|"Result"| TestRail_Reporter
    TestRail_Reporter -->|"JSON Artifact"| Report_File["testrail-report.json"]
```

```
Q-Agent-Test-Framework/
├── run.sh                      # Test runner script (macOS/Linux)
├── run.bat                     # Test runner script (Windows)
├── setup.py                    # Automated setup script (cross-platform)
├── pytest.ini                  # Pytest configuration
├── pytest_reporter.py          # TestRail report generator
├── requirements.txt             # Python dependencies
├── .env.example                # Environment variables template
├── .q4_token                   # Hidden token cache (auto-generated, git-ignored)
│
├── src/
│   ├── browser_automation/      # Browser automation utilities
│   │   ├── login.py            # Single source of truth for Q4 Platform login
│   │   └── token_fetcher.py    # Q4 Platform token extraction
│   ├── services/               # Backend API services
│   │   └── eds_service.py      # Headless file upload & parsing (5-step sequence)
│   ├── test_helpers/           # Test utilities
│   │   ├── tool_checker.py     # Tool call verification helpers
│   │   ├── scenario_loader.py  # YAML scenario loader and validator
│   │   └── timeouts.py         # Timeout configurations
│   ├── test_framework/         # Pytest framework core
│   │   ├── auth_manager.py     # Centralized token lifecycle & 401 recovery
│   │   ├── fixtures/           # Pytest fixtures (auth, browser, api)
│   │   ├── hooks/              # Pytest hooks and logging filters
│   │   └── patches/             # Runtime patches
│   └── adapters/               # Q Agent API adapters
│       ├── q_agent_adapter.py  # QAgent API orchestration
│       └── q_agent_parser.py   # QAgent response & tool-call parsing
...
```

**Note:** The directories `tests/fixtures/`, `tests/hooks/`, and `tests/patches/` are legacy duplicates (ignored by git). All test framework code is in `src/test_framework/`.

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
    Used by both token fetcher and UI tests.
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
│   └── browser_fixtures.py # Browser/page fixtures (function-scoped)
├── hooks/              # Pytest hooks
│   ├── pytest_hooks.py     # CLI options, session config
│   └── logging_filters.py  # Log filtering (LangWatch errors)
└── patches/            # Runtime patches
    └── judge_agent_patch.py # JudgeAgent monkey-patch
```

**Key Design Decisions:**
- **Session-scoped token fetching** - Fetch once, use everywhere
- **Function-scoped UI fixtures** - Fresh browser per test (isolation)
- **Smart skip logic** - Token fetch only when needed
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

### Simple Test Runner Scripts (Recommended)

The easiest way to run tests is using the provided scripts:

**macOS/Linux:**
```bash
./run.sh critical-dev     # Critical tests in dev
./run.sh critical-stage   # Critical tests in stage
./run.sh critical-prod    # Critical tests in production
./run.sh full-dev         # Full suite in dev
./run.sh full-stage       # Full suite in stage
./run.sh full-prod        # Full suite in production
```

**Windows:**
```cmd
run.bat critical-dev      # Critical tests in dev
run.bat critical-stage    # Critical tests in stage
run.bat critical-prod     # Critical tests in production
run.bat full-dev          # Full suite in dev
run.bat full-stage        # Full suite in stage
run.bat full-prod         # Full suite in production
```

**Benefits:**
- ✅ Automatically activates virtual environment
- ✅ No need to remember pytest flags
- ✅ Consistent commands across platforms
- ✅ Environment-specific commands built-in

### Direct Pytest Commands

For advanced usage or custom test runs, use pytest directly:

### Scenario Tests (API-based)

```bash
# All scenarios
pytest tests/langwatch-scenarios/ --dev -v

# Critical tests only (quick validation)
pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4

# Full test suite
pytest tests/langwatch-scenarios/ -m full --dev -v -n 4

# Specific scenario by keyword
pytest tests/langwatch-scenarios/ -k "NVIDIA" --dev -v

# Specific scenario by TestRail ID
pytest tests/langwatch-scenarios/ -k "21398569" --dev -v

# With Q version and streaming options
pytest tests/langwatch-scenarios/ --dev -v -n 4 --q-version=sidecar-v1 --stream=true
pytest tests/langwatch-scenarios/ --dev -v -n 4 --q-version=legacy --stream=false
```

### Environment Selection

```bash
# Dev environment
pytest tests/langwatch-scenarios/ --dev -v

# Stage environment
pytest tests/langwatch-scenarios/ --stage -v

# Production environment
pytest tests/langwatch-scenarios/ --prod -v
```

### Parallel Execution

```bash
# Auto-detect CPU cores
pytest tests/langwatch-scenarios/ --dev -v -n auto

# Specific number of workers (recommended: 4-6)
pytest tests/langwatch-scenarios/ --dev -v -n 4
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
4. Run: `pytest tests/langwatch-scenarios/ -k "TestRailID" --dev -v`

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
pytest tests/langwatch-scenarios/ --dev -v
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
SCENARIO_MODEL=gemini-1.5-pro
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
# Install dependencies
pip install -r requirements.txt
playwright install chromium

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
pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4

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
# Using test runner scripts (recommended)
./run.sh critical-dev     # macOS/Linux - Critical tests in dev
run.bat critical-dev      # Windows - Critical tests in dev
./run.sh full-stage       # macOS/Linux - Full suite in stage

# Or using pytest directly
pytest tests/langwatch-scenarios/ --dev -v -n 4                              # All scenarios in parallel
pytest tests/langwatch-scenarios/ -m critical --dev -v -n 4  # Critical scenarios
```
