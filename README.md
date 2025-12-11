# Q-Agent Testing Framework

A comprehensive testing framework designed to evaluate the quality, reliability, and accuracy of Q Agent prompt responses and mission-critical interaction flows. This framework supports E2E testing for robust validation of AI-powered agent behaviors, enabling teams to systematically measure performance across key paths and edge cases.

## Prerequisites

1. Q Agent API must be running (either locally or remotely)
2. LLM API key for scenario framework (user simulator and judge)
3. Python 3.11+
4. Playwright (for automatic token fetching)

## Setup

### Quick Setup (Automated) - Cross-Platform

Run the setup script to automatically configure the environment on **Windows, macOS, or Linux**:

```bash
# Cross-platform Python setup (recommended)
python setup.py
# or
python3 setup.py

# Alternative: Bash script (macOS/Linux only)
chmod +x setup.sh
./setup.sh
```

This script will:
- Check Python version (3.11+)
- Create virtual environment
- Install all dependencies
- Install Playwright browsers
- Create `.env` file from `.env.example`

After running the script, activate the virtual environment and configure your `.env` file:

```bash
# macOS/Linux
source venv/bin/activate

# Windows CMD
venv\Scripts\activate.bat

# Windows PowerShell
venv\Scripts\Activate.ps1

# Edit .env with your configuration
# Note: Q_CHATBOT_AUTH_TOKEN will be automatically fetched before tests run
```

### Manual Setup

If you prefer to set up manually:

1. **Create virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On macOS/Linux
   # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
   This will install all required packages including pytest, playwright, and langwatch-scenario.

4. **Install Playwright browsers (for automatic token fetching)**
   ```bash
   playwright install chromium
   ```

5. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   # Note: Q_CHATBOT_AUTH_TOKEN will be automatically fetched before tests run
   ```

6. **Verify Q Chatbot is accessible**
   ```bash
   # Check if the API is responding
   curl -X HEAD http://localhost:4000/chats
   # Or simply check if the base URL is reachable
   curl http://localhost:4000
   ```

7. **Verify environment configuration**
   ```bash
   # Ensure your .env file is properly configured with required values
   # Check that ANTHROPIC_API_KEY or OPENAI_API_KEY is set
   cat .env | grep API_KEY
   ```

## Running Tests

### Test Commands Reference

Below are the key test commands for different scenarios. Note that `--q-version` and `--stream` flags only affect scenario tests (API-based), not UI tests (browser-based).

#### 1. Run All Critical Tests (UI + Scenarios)
```bash
# Sequential
pytest -m critical --dev -v

# Parallel (faster)
pytest -m critical --dev -v -n 4

# With scenario-specific options (ignored by UI tests)
pytest -m critical --dev -v --q-version=sidecar-v1 --stream=false
pytest -m critical --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

#### 2. Run All Full Tests (UI + Scenarios)
```bash
# Sequential
pytest -m full --dev -v

# Parallel (faster)
pytest -m full --dev -v -n 4

# With scenario-specific options
pytest -m full --dev -v --q-version=sidecar-v1 --stream=false
```

#### 3. Run Only Scenario Tests with Critical Marker
```bash
# Sequential
pytest tests/langwatch-scenario/ -m critical --dev -v --q-version=sidecar-v1 --stream=false

# Parallel
pytest tests/langwatch-scenario/ -m critical --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

#### 4. Run Only UI Tests
```bash
# All UI tests
pytest -m ui --dev -v

# Or by path
pytest tests/ui/ --dev -v

# With browser visible (debugging)
pytest -m ui --dev -v --show-browser

# Specific UI test
pytest tests/ui/test_file_upload.py --dev -v
```

#### 5. Run All Scenario Tests (Full Suite)
```bash
# Sequential
pytest tests/langwatch-scenario/ --dev -v --q-version=sidecar-v1 --stream=false

# Parallel
pytest tests/langwatch-scenario/ --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

### Basic Usage

```bash
# Run all tests (scenarios + file upload)
pytest -v --dev

# Run only critical tests (quick validation)
pytest -m critical -v --dev

# Run full test suite
pytest -m full -v --dev

# Run with debug mode
SCENARIO_DEBUG=true pytest -v -s --dev

# Run with caching (deterministic, faster, but no new API calls)
SCENARIO_CACHE_KEY=test-run-001 pytest -v --dev

# Disable caching globally (ensures fresh API calls, shows usage in Anthropic dashboard)
# Set SCENARIO_CACHE_KEY= in .env file to disable caching for all scenarios
```

### Parallel Execution

The framework supports parallel test execution using pytest-xdist for significantly faster test runs:

```bash
# Run tests in parallel with auto-detected CPU cores
pytest -v -n auto

# Run tests with specific number of workers (recommended: 4-6)
pytest -v -n 4

# Run tests in parallel with verbose output
pytest -v -s -n 6

# Combine with other options
pytest -m critical -v -n 4            # Run critical tests in parallel
pytest --dev -v -n auto               # Run against dev environment in parallel
pytest -m full -v -n 4 -s             # Run full test suite in parallel with output
```

**Best Practices:**
- Use `-n 4` to `-n 6` for optimal performance (too many workers can overload the API)

### Environment Selection

```bash
# Use dev environment
pytest --dev -v -s tests/langwatch-scenario/test_earnings_workflow.py

# Use stage environment
pytest --stage -v -s tests/langwatch-scenario/test_earnings_workflow.py

# Use production environment
pytest --prod -v -s tests/langwatch-scenario/test_earnings_workflow.py

# Use default from .env file
pytest -v -s tests/langwatch-scenario/test_earnings_workflow.py

# Combine environment with version and stream flags
pytest --dev -v -s --q-version=legacy --stream=false tests/langwatch-scenario/test_earnings_transcript.py
pytest --stage -v -s --q-version=sidecar-v1 --stream=true tests/langwatch-scenario/test_earnings_transcript.py
pytest --prod -v -s --q-version=sidecar-v1 --stream=true tests/langwatch-scenario/test_earnings_transcript.py
```

### Q Chatbot Version and Streaming Configuration

```bash
# Legacy backend with no streaming
pytest --dev -v -s -m critical --q-version=legacy --stream=false

# Legacy backend with streaming
pytest --dev -v -s -m critical --q-version=legacy --stream=true

# Sidecar-v1 backend with streaming
pytest --dev -v -s -m critical --q-version=sidecar-v1 --stream=true

# Sidecar-v1 backend with no streaming
pytest --dev -v -s -m critical --q-version=sidecar-v1 --stream=false

# Default (uses .env configuration)
pytest --dev -v -s -m critical
```

## Automatic Token Fetching

The framework automatically fetches and updates Q4 Platform access tokens before running scenarios. This eliminates the need to manually extract tokens from the browser.

**How it works:**
- Before each test session, the framework automatically:
  1. Detects the environment (localhost/dev/stage/production) based on `Q_CHATBOT_URL` or command-line flags
  2. Logs into Q4 Platform using configured credentials from `.env`
  3. Extracts the access token from browser localStorage
  4. Updates the `.env` file with the fresh token
  5. Runs scenarios with the updated token

**Token is cached per session:**
- Token is fetched **once** per test session
- All scenarios in the session reuse the same token
- No re-authentication needed between scenarios

**Testing token fetcher:**
The token fetcher runs automatically before test sessions and does not require manual testing.

**Environment Configuration:**
- **Localhost/Dev**: Uses `Q4_BASE_URL`, `Q4_EMAIL`, `Q4_PASSWORD` from `.env`
- **Stage**: Uses `Q4_STAGE_BASE_URL`, `Q4_STAGE_EMAIL`, `Q4_STAGE_PASSWORD` from `.env`
- **Production**: Uses `Q4_PRODUCTION_BASE_URL`, `Q4_PRODUCTION_EMAIL`, `Q4_PRODUCTION_PASSWORD` from `.env`

**Note:** `pytest-playwright` is installed and available for use in your test functions. You can use Playwright fixtures like `page`, `browser`, etc. in individual tests if needed. The token fetcher uses Playwright directly (not pytest fixtures) since it runs at session scope.

## Configuration

All configuration is done via environment variables in `.env` file. See `.env.example` for all available options.

### Key Configuration Options

**Q Chatbot API:**
- `Q_CHATBOT_URL` - Base URL for Q Chatbot API (can be overridden with `--dev`, `--stage`, `--prod` flags)
- `Q_CHATBOT_ORG_ID` - Organization ID (UUID format)
- `Q_CHATBOT_USER_ID` - User ID (UUID format)
- `Q_CHATBOT_USER_EMAIL` - User email
- `Q_CHATBOT_AUTH_TOKEN` - Bearer token (automatically fetched, but can be manually set)
- `Q_CHATBOT_VERSION` - Q Chatbot version (default: `sidecar-v1-memory`, can be overridden with `--q-version` flag)
- `Q_CHATBOT_STREAM` - Enable streaming responses (default: `false`, can be overridden with `--stream` flag)

**Scenario Framework (LLM Provider):**

At least one API key is required. The framework uses [litellm](https://github.com/BerriAI/litellm) which supports multiple LLM providers:

- `ANTHROPIC_API_KEY` - Anthropic Claude models
- `OPENAI_API_KEY` - OpenAI GPT models
- `GOOGLE_API_KEY` or `GEMINI_API_KEY` - Google Gemini models

**Other Settings:**
- `SCENARIO_CACHE_KEY` - Cache key for deterministic runs (set to empty/None to disable caching)
- `SCENARIO_DEBUG` - Enable debug mode (`true`/`false`)
- `SCENARIO_MODEL` - Model to use (automatically selects API key based on model name)

**Supported Model Examples:**

| Provider | Model Examples | API Key Required |
|----------|----------------|------------------|
| **Anthropic** | `claude-sonnet-4-5`, `claude-3-7-sonnet-20250219`, `claude-3-5-sonnet-20240620`, `claude-3-haiku-20240307` | `ANTHROPIC_API_KEY` |
| **OpenAI** | `gpt-4o`, `gpt-4o-mini`, `gpt-4-turbo`, `gpt-4`, `gpt-3.5-turbo` | `OPENAI_API_KEY` |
| **Google Gemini** | `gemini-1.5-pro`, `gemini-1.5-flash`, `gemini-pro` | `GOOGLE_API_KEY` or `GEMINI_API_KEY` |

**Q4 Platform Authentication (for automatic token fetching):**
- `Q4_BASE_URL` - Base URL for Q4 Platform (dev: `https://connect.dev.q4inc.com`)
- `Q4_EMAIL` - Email for Q4 Platform login
- `Q4_PASSWORD` - Password for Q4 Platform login
- `Q4_STAGE_BASE_URL`, `Q4_STAGE_EMAIL`, `Q4_STAGE_PASSWORD` - Stage environment credentials
- `Q4_PRODUCTION_BASE_URL`, `Q4_PRODUCTION_EMAIL`, `Q4_PRODUCTION_PASSWORD` - Production credentials

**Test Organization Metadata:**
- `TEST_ORG_NAME` - Organization name for test scenarios
- `TEST_SYMBOL` - Stock symbol for test scenarios
- `TEST_EXCHANGE` - Exchange code for test scenarios
- `TEST_Q4_SECURITY_ID` - Security ID for test scenarios

**Note:** The `Q_CHATBOT_AUTH_TOKEN` will be automatically updated before tests run, so you don't need to manually set it (though you can if you prefer).

---

## Switching LLM Providers

The framework supports multiple LLM providers through litellm. Simply update your `.env` file with the appropriate API key and model:

### Example: Using OpenAI GPT-4

```bash
OPENAI_API_KEY=sk-proj-your-key-here
SCENARIO_MODEL=gpt-4o-mini
```

### Example: Using Anthropic Claude

```bash
ANTHROPIC_API_KEY=sk-ant-your-key-here
SCENARIO_MODEL=claude-sonnet-4-5
```

### Example: Using Google Gemini

```bash
GOOGLE_API_KEY=your-google-api-key
SCENARIO_MODEL=gemini-1.5-pro
```

**The framework automatically detects which API to use based on the model name pattern.**

---

## Tool Call Verification

The framework includes built-in support for verifying that Q-Agent calls the correct tools during scenario execution. This is useful for ensuring your agent uses the appropriate tools to fulfill user requests.

### How It Works

Tool call verification uses custom assertion functions in your scenario scripts to check if specific tools were called:

```python
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_securities, check_get_stock_quote

async def test_stock_price_tools():
    result = await scenario.run(
        name="Stock Price Tool Check",
        script=[
            scenario.user("What is the latest stock price of NVIDIA?"),
            scenario.agent(),
            # Verify tools were called
            check_search_securities,
            check_get_stock_quote,
            scenario.succeed(),
        ],
        agents=[QAgent(), scenario.UserSimulatorAgent()],
        max_turns=2,
    )
    assert result.success
```

### Available Pre-defined Tool Checkers

The following tool checkers are available in `conftest.py` and ready to import:

- `check_search_securities` - Verifies security search tool was called
- `check_get_stock_quote` - Verifies stock quote retrieval tool was called
- `check_search_contacts` - Verifies contact search tool was called
- `check_get_transcript` - Verifies transcript retrieval tool was called
- `check_get_transcripts` - Verifies transcripts (plural) tool was called
- `check_get_events` - Verifies events retrieval tool was called
- `check_get_institutional_ownership` - Verifies institutional ownership tool was called
- `check_get_institutional_ownership_aggregate` - Verifies institutional ownership aggregate tool was called
- `check_get_event_engagement_aggregate` - Verifies event engagement aggregate tool was called
- `check_calculator` - Verifies calculator tool was called
- `check_request_missing_tools` - Verifies missing tools request was made

### Creating Custom Tool Checkers

You can create custom tool checkers using the `make_tool_checker()` factory function:

```python
from conftest import make_tool_checker

# Create a custom tool checker
check_my_custom_tool = make_tool_checker("my_custom_tool")

# Use it in your test
script=[
    scenario.user("Do something"),
    scenario.agent(),
    check_my_custom_tool,  # Verifies "my_custom_tool" was called
    scenario.succeed(),
]
```

### Error Reporting

When a tool check fails, you get a clear error message showing which tools were actually called:

```
AssertionError: Expected 'search_securities' tool to be called.
Tools actually called: ['get_stock_quote', 'calculator']
```

This helps you quickly identify if the agent is using wrong tools or missing required tool calls.

### Best Practices

1. **Place tool checks after agent responses** - Tool checks should come after `scenario.agent()` in your script
2. **Use markers for filtering** - Add `@pytest.mark.critical` or `@pytest.mark.full` to tests for easy filtering
3. **Import from conftest** - Always use centralized tool checkers from conftest.py to avoid code duplication
4. **Test tool combinations** - Verify multiple tools are called when scenarios require chained tool usage

## TestRail Integration

The framework includes a custom pytest plugin that automatically generates TestRail-compatible JSON reports for seamless integration with TestRail test management.

### How It Works

The `pytest_reporter` plugin automatically:
1. Extracts TestRail case IDs from test function names
2. Maps pytest test outcomes to TestRail status IDs
3. Generates JSON reports in the format expected by `stratus-testrail-reporter` GitHub Action
4. Handles multiple test results in a single test run

### Configuration

**Step 1: Add TestRail configuration to `.env` file**

```bash
# TestRail Configuration
TESTRAIL_PROJECT_ID=27
TESTRAIL_SUITE_ID=64258
```

**Step 2: Add TestRail case IDs to test function names**

Include a 7-9 digit TestRail case ID in your test function name:

```python
@pytest.mark.asyncio
@pytest.mark.critical
async def test_get_institutional_ownership_aggregate_scenario_21398569():
    result = await scenario.run(
        name="Q-Agent can get top 5 shareholders",
        # ... rest of test
    )
    assert result.success
```

The plugin will extract `21398569` as the TestRail case ID.

### Generated Reports

After running tests, a JSON report is automatically generated:

**Filename format:** `testrail-{project_id}-{suite_id}-report.json`

**Example:** `testrail-27-64258-report.json`

**Report structure:**
```json
[
  {
    "case_id": 21398569,
    "status_id": 1,
    "comment": "passed"
  },
  {
    "case_id": 21398570,
    "status_id": 5,
    "comment": "AssertionError: Expected 'search_contacts' tool to be called..."
  }
]
```

### Status ID Mapping

| Pytest Outcome | TestRail Status | Status ID |
|---------------|-----------------|-----------|
| `passed` | Pass | 1 |
| `failed` | Failed | 5 |
| `skipped` | Blocked | 2 |
| `error` | Failed | 5 |

### Error Messages

Failed test error messages are automatically:
- Captured from test failures
- Truncated to 500 characters (TestRail limit)
- Included in the `comment` field

### CI/CD Integration

The generated JSON report can be uploaded to TestRail using the `stratus-testrail-reporter` GitHub Action:

```yaml
- name: Run Tests
  run: pytest tests/langwatch-scenario/ --dev -v -n 4

- name: Upload Results to TestRail
  uses: q4mobile/stratus-testrail-reporter@v1
  with:
    testrail-url: ${{ secrets.TESTRAIL_URL }}
    testrail-username: ${{ secrets.TESTRAIL_USERNAME }}
    testrail-api-key: ${{ secrets.TESTRAIL_API_KEY }}
    project-id: ${{ secrets.TESTRAIL_PROJECT_ID }}
    suite-id: ${{ secrets.TESTRAIL_SUITE_ID }}
    report-file: testrail-27-64258-report.json
```

### Example Test Run

```bash
# Run tests with TestRail case IDs
pytest tests/langwatch-scenario/test_001_top_shareholders.py -v

# Output shows:
# ✅ TestRail Report Generated: testrail-27-64258-report.json
# 📊 Total test cases: 1
# 📁 File location: /path/to/testrail-27-64258-report.json
```

### Important Notes

- **Case ID Format**: Must be 7-9 digits (e.g., `21398569`, not `C21398569`)
- **Location in Name**: Can appear anywhere in the test function name
- **Automatic Detection**: Plugin automatically detects and registers via `conftest.py`
- **Silent Operation**: Minimal output unless errors occur
- **Report Persistence**: JSON files are gitignored (see `.gitignore`)

### Troubleshooting

**No JSON file generated:**
- Verify `TESTRAIL_PROJECT_ID` and `TESTRAIL_SUITE_ID` are set in `.env`
- Check that test function names include 7-9 digit case IDs
- Ensure at least one test with a case ID was executed

**Case IDs not detected:**
- Case ID must be exactly 7-9 digits
- Case ID can be anywhere in the test function name
- Use format: `test_my_scenario_21398569()` or `test_21398569_my_scenario()`

**Multiple reports generated:**
- Each test run overwrites the previous report for the same project/suite
- Different project/suite combinations create separate report files

## UI Testing

Playwright-based UI testing to validate Q-Agent's browser interface and user interactions.

### Overview

UI tests validate that:
1. Files can be uploaded through the Q-Agent UI
2. File parsing completes successfully without errors
3. AI can access and analyze uploaded file content
4. Agent creation and configuration works correctly
5. Response times are reasonable

### Running UI Tests

```bash
# Run all UI tests
pytest tests/ui/ -v --dev

# Run with browser visible (for debugging)
pytest tests/ui/ --show-browser -v --dev

# Run specific test
pytest tests/ui/test_file_upload.py::test_upload_and_analyze_file -v --dev
```

### Environment Selection

```bash
# Dev environment
pytest tests/ui/ --dev -v

# Stage environment
pytest tests/ui/ --stage -v

# Production environment
pytest tests/ui/ --prod -v
```

### Test Data

- Located in `/testdata/transcripts/`
- Test transcript PDF for file upload validation

### Timeouts

- **File upload**: ~5-10 seconds
- **File parsing**: Dynamically detected (max 90 seconds)
- **AI response**: ~30-60 seconds (max 4 minutes)
- **Total**: ~1-2 minutes per test

### Test Isolation

UI tests use **function-scoped** browser fixtures to ensure:
- Fresh browser instance for each test
- Complete isolation from scenario tests
- No session conflicts

Scenario tests use **session-scoped** fixtures for token fetching and API testing.

### Troubleshooting

**File Upload Fails:**
- Check file path in `testdata/transcripts/`
- Verify file exists and is readable
- Check UI selectors match current Q-Agent interface
- Look for `input[type="file"]` element in browser

**Parsing Times Out:**
- Increase `PARSING_WAIT_SECONDS` in `src/utils/timeout_config.py`
- Check network connectivity
- Verify file is not corrupted

**No AI Response:**
- Check authentication token is valid
- Verify Q-Agent API is running
- Check logs for API errors >= 400

**Screenshots Not Saving:**
- Verify `screenshots/fileupload/` directory exists
- Screenshots saved to: `screenshots/fileupload/YYYY-MM-DD/`

### Implementation Details

**UI Selectors:**
- File input: `input[type="file"]`
- Send button: `data-testid="send-button"`

**Screenshot Organization:**
```
screenshots/
└── fileupload/
    └── YYYY-MM-DD/
        ├── parsing_failure_file_parsing_143022.png
        ├── upload_failure_file_upload_143125.png
        └── query_failure_file_analysis_143230.png
```

**Error Types:**
- `upload_failure` - File upload UI interaction failed
- `parsing_failure` - File parsing timed out or failed
- `query_failure` - Prompt sending or response failed

## Anthropic Claude Models

The framework uses Anthropic Claude models via [litellm](https://docs.litellm.ai/). 

### Available Claude Models

- **Claude 3.7 Sonnet** (latest): `claude-3-7-sonnet-20250219` (default)
- **Claude 3.5 Sonnet**: `claude-3-5-sonnet-20240620`
- **Claude 3 Sonnet**: `claude-3-sonnet-20240229`
- **Claude 3 Haiku** (fastest): `claude-3-haiku-20240307`

### Model Format

Use the format: `claude-{version}-{model}-{date}` (without `anthropic/` prefix)

Example:
```bash
# In .env file
ANTHROPIC_API_KEY=sk-ant-api03-...
SCENARIO_MODEL=claude-3-7-sonnet-20250219
```

## How It Works

### Scenario Framework Components

1. **QAgent** - Adapter that wraps the Q Chatbot API, making HTTP calls to your Q Chatbot instance
2. **UserSimulatorAgent** - Simulates user interactions (required even with explicit scripts for framework compatibility)
3. **JudgeAgent** - Evaluates conversations against criteria, determining if scenarios pass or fail

### Writing Scenario Tests

All scenario tests follow a consistent pattern using **explicit scripts** for deterministic behavior:

```python
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_securities  # Import tool checkers if needed

# Optional: Add markers for filtering tests
# @pytest.mark.critical  # For critical tests (quick validation)
# @pytest.mark.full      # For full test suite
async def test_my_scenario():
    """
    Brief description of what this scenario tests
    """
    result = await scenario.run(
        name="Human-Readable Scenario Name",
        description="Detailed context about the user persona and scenario goals",
        set_id="unique-scenario-identifier",
        cache_key=settings.SCENARIO_CACHE_KEY,

        # Explicit script defines the conversation flow
        script=[
            scenario.user("User's first message"),
            scenario.agent(),

            # Optional: Add follow-up questions
            scenario.user("Follow-up question"),
            scenario.agent(),

            # Optional: Verify tools were called
            check_search_securities,

            # Evaluate response quality
            scenario.judge(),

            # Mark as successful
            scenario.succeed(),
        ],

        # Required agents
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),  # Required for framework compatibility
            scenario.JudgeAgent(
                criteria=[
                    "Criterion 1: What the agent must accomplish",
                    "Criterion 2: Additional success criteria",
                ]
            ),
        ],

        max_turns=2,  # Adjust based on conversation length
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
```

**Key Points:**
- Use explicit `script=[]` for deterministic conversations
- Include both `QAgent()` and `UserSimulatorAgent()` in agents list
- Place tool checkers after `scenario.agent()` calls
- Use descriptive scenario names and criteria
- Optionally add pytest markers (`@pytest.mark.critical` or `@pytest.mark.full`) for test filtering

### Test Flow

1. **Setup Phase:**
   - API availability check (skips tests if API is unreachable)
   - Token fetching (if needed)
   - Environment configuration

2. **Scenario Execution (Explicit Script Mode):**
   - Scenarios use explicit scripts that define the conversation flow
   - Each `scenario.user("message")` sends a predefined user message
   - Each `scenario.agent()` triggers QAgent to process and respond
   - Custom assertions (tool checkers) verify tool usage
   - `scenario.judge()` evaluates responses against criteria
   - `scenario.succeed()` marks the scenario as successful
   - Process follows the script until complete or max_turns reached

3. **Example Script Flow:**
   ```python
   script=[
       # User asks a question
       scenario.user("What is the latest stock price of NVIDIA?"),

       # QAgent processes and responds (may call tools internally)
       scenario.agent(),

       # Verify correct tools were called
       check_search_securities,
       check_get_stock_quote,

       # Evaluate the response quality
       scenario.judge(),

       # Mark as successful
       scenario.succeed(),
   ]
   ```

4. **Evaluation:**
   - JudgeAgent evaluates conversation against defined criteria
   - JudgeAgent provides reasoning and verdict
   - Test passes if all criteria are met and no assertions fail
   - Test fails if criteria are not met, tool checks fail, or errors occur

### Caching Behavior

- **Global caching control**: All scenarios use `SCENARIO_CACHE_KEY` from `.env` file
- **With caching** (`SCENARIO_CACHE_KEY` set): Faster runs, deterministic, but no new API calls (won't show usage)
- **Without caching** (`SCENARIO_CACHE_KEY` empty/None): Slower runs, makes actual API calls, shows usage in Anthropic dashboard
- **Per-test override**: Individual tests can disable caching by setting `cache_key=None` in `scenario.run()`

## Project Structure

```
Q-Agent-Test-Framework/
├── config/
│   ├── __init__.py
│   └── settings.py                                  # Configuration settings
├── src/
│   ├── adapters/
│   │   └── q_chatbot_adapter.py                     # QAgent adapter for Q Chatbot API
│   └── utils/
│       ├── __init__.py
│       ├── file_upload_helper.py                    # File upload helper for UI testing
│       ├── login_helper.py                          # Shared Q4 Platform login logic
│       ├── timeout_config.py                        # Timeout configuration for file upload
│       ├── token_fetcher.py                         # Automatic token fetching utility
│       └── tool_checker.py                          # Tool call verification helpers
├── testdata/
│   └── transcripts/                                 # Test transcript PDFs for file upload
├── pytest_reporter.py                               # TestRail reporter plugin
├── tests/
│   ├── conftest.py                                  # Pytest configuration, fixtures, and tool checkers
│   ├── ui/                                          # UI tests (Playwright-based)
│   │   ├── __init__.py
│   │   └── test_file_upload.py                     # File upload UI tests
│   └── langwatch-scenario/                          # Scenario framework tests (API-based)
│       ├── __init__.py
│       ├── test_contact_download_engagement_aggregate.py
│       ├── test_contact_email_and_page_views_engagement.py
│       ├── test_contact_search.py
│       ├── test_delete_latest_activity.py
│       ├── test_earnings_transcript.py
│       ├── test_earnings_workflow.py
│       ├── test_engagement_metrics_2025.py
│       ├── test_engagement_quarter_comparison.py
│       ├── test_eventengagement_metrics.py
│       ├── test_fund_ownership_aggregate.py
│       ├── test_fund_purchasing_power.py
│       ├── test_fund_search.py
│       ├── test_get_activities_list.py
│       ├── test_institution_contacts.py
│       ├── test_latest_stockprice.py
│       ├── test_news_details.py
│       ├── test_news_headlines.py
│       ├── test_peers.py
│       ├── test_schedule_meeting_complex.py
│       ├── test_schedule_meeting_simple.py
│       ├── test_top_shareholders.py
│       ├── test_vanguard_msft_holdings.py
│       ├── test_web_downloads_aggregate.py
│       └── test_web_page_views_aggregate.py
├── .env.example                                     # Environment variables template
├── pytest.ini                                       # Pytest configuration
├── requirements.txt                                 # Python dependencies
├── setup.py                                         # Cross-platform setup script (recommended)
├── setup.sh                                         # Bash setup script (macOS/Linux only)
└── README.md                                        # This file
```

## Troubleshooting

### Token Fetching Issues

If token fetching fails:
- Verify credentials in `.env` file
- Check that Playwright browsers are installed: `playwright install chromium`
- Ensure the Q4 Platform URL is correct for your environment
- Check browser console logs for errors

### LangWatch Event Reporter Errors

401 and 500 errors from LangWatch event reporter are automatically filtered out (non-fatal). These don't affect test execution:
- **401 errors**: Expected when no `LANGWATCH_API_KEY` is set or invalid
- **500 errors**: Often occur when running multiple scenarios concurrently, causing server overload. These are non-fatal and don't block test execution.

## Best Practices

1. **Use explicit scripts** - Define conversation flow with `script=[scenario.user(...), scenario.agent(), ...]` for deterministic behavior
2. **Verify tool usage** - Import tool checkers from `conftest.py` to verify Q-Agent calls correct tools
3. **Use caching for development** - Set `SCENARIO_CACHE_KEY` for faster iteration and consistent results
4. **Disable caching for production testing** - Clear `SCENARIO_CACHE_KEY` to ensure real API calls and usage tracking
5. **Use environment flags** - Use `--dev`, `--stage`, `--prod` flags instead of editing `.env` repeatedly
6. **Mark tests appropriately** - Use pytest markers (`@pytest.mark.critical`, `@pytest.mark.full`) for easy test filtering
7. **Use parallel execution for large test suites** - Run with `pytest -v -n 4` for 2-3x faster execution
8. **Keep credentials secure** - Never commit `.env` file to version control
9. **Test locally first** - Verify scenarios work with localhost before testing against remote environments
10. **Follow the template** - Use the scenario test template in "Writing Scenario Tests" section for consistency

## CI/CD Integration

### Step-by-Step Setup for Existing CI/CD Pipeline

**Step 1: Configure Secrets/Environment Variables**

Add these secrets to your CI/CD platform:
```
OPENAI_API_KEY           # or ANTHROPIC_API_KEY
Q4_EMAIL                 # Q4 Platform login
Q4_PASSWORD              # Q4 Platform password
Q_CHATBOT_ORG_ID         # Organization UUID
Q_CHATBOT_USER_ID        # User UUID
Q_CHATBOT_USER_EMAIL     # User email
TEST_ORG_NAME            # Test organization name
TEST_SYMBOL              # Test stock symbol
TEST_EXCHANGE            # Test exchange code
TEST_Q4_SECURITY_ID      # Test security ID

# TestRail Integration (optional)
TESTRAIL_PROJECT_ID      # TestRail project ID
TESTRAIL_SUITE_ID        # TestRail suite ID
TESTRAIL_URL             # TestRail instance URL
TESTRAIL_USERNAME        # TestRail username
TESTRAIL_API_KEY         # TestRail API key
```

**Step 2: Install Dependencies**

Add to your pipeline's setup phase:
```bash
pip install -r requirements.txt
playwright install chromium
```

**Step 3: Create .env File**

Create `.env` file from your CI/CD secrets:
```bash
cat > .env << EOF
OPENAI_API_KEY=${OPENAI_API_KEY}
SCENARIO_MODEL=gpt-4o-mini
SCENARIO_CACHE_KEY=
Q4_BASE_URL=https://connect.dev.q4inc.com
Q4_EMAIL=${Q4_EMAIL}
Q4_PASSWORD=${Q4_PASSWORD}
Q_CHATBOT_ORG_ID=${Q_CHATBOT_ORG_ID}
Q_CHATBOT_USER_ID=${Q_CHATBOT_USER_ID}
Q_CHATBOT_USER_EMAIL=${Q_CHATBOT_USER_EMAIL}
Q_CHATBOT_VERSION=sidecar-v1-memory
Q_CHATBOT_STREAM=false
TEST_ORG_NAME=${TEST_ORG_NAME}
TEST_SYMBOL=${TEST_SYMBOL}
TEST_EXCHANGE=${TEST_EXCHANGE}
TEST_Q4_SECURITY_ID=${TEST_Q4_SECURITY_ID}
TESTRAIL_PROJECT_ID=${TESTRAIL_PROJECT_ID}
TESTRAIL_SUITE_ID=${TESTRAIL_SUITE_ID}
EOF
```

**Step 4: Run Tests**

Execute tests in your pipeline with various options:

**Quick Validation (Critical Tests Only)**
```bash
# Run only critical scenario tests (fastest)
pytest -m critical --dev -v -n 4

# Critical tests for specific environment
pytest -m critical --stage -v -n 4
pytest -m critical --prod -v -n 4

# With Q version and streaming options
pytest -m critical --dev -v -n 4 --q-version=sidecar-v1 --stream=false
```

**Full Test Suite**
```bash
# Run all scenario tests (comprehensive)
pytest -m full --dev -v -n 4

# Full tests for specific environment
pytest -m full --stage -v -n 4
pytest -m full --prod -v -n 4

# With Q version and streaming options
pytest -m full --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

**Scenario Tests (API-based)**
```bash
# Run all scenario tests by path
pytest tests/langwatch-scenario/ --dev -v -n 4

# With specific Q version and streaming
pytest tests/langwatch-scenario/ --dev -v -n 4 --q-version=legacy --stream=false

# Run specific scenario test
pytest tests/langwatch-scenario/test_latest_stockprice.py --dev -v
```

**UI Tests (Browser-based)**
```bash
# Run all UI tests
pytest -m ui --dev -v

# Or by path
pytest tests/ui/ --dev -v

# Specific UI test
pytest tests/ui/test_file_upload.py --dev -v
```

**Combined Test Strategies**
```bash
# Run both critical UI and scenario tests
pytest -m critical --dev -v -n 4

# Run full suite (all UI + all scenarios)
pytest -m full --dev -v -n 4

# Sequential run (no parallelization)
pytest --dev -v tests/langwatch-scenario/

# Maximum parallelization
pytest --dev -v -n auto tests/langwatch-scenario/
```

**Environment-Specific Examples**
```bash
# Dev environment with legacy Q version
pytest --dev -v -n 4 --q-version=legacy --stream=false

# Stage environment with sidecar-v1
pytest --stage -v -n 4 --q-version=sidecar-v1 --stream=true

# Production environment (critical tests only)
pytest -m critical --prod -v -n 4 --q-version=sidecar-v1 --stream=true
```

### CI/CD Requirements

- **Python:** 3.11+
- **Playwright:** Required for UI tests and token fetching

### Available CLI Options

**Environment Selection:**
- `--dev` - Development environment
- `--stage` - Staging environment
- `--prod` - Production environment
- (defaults to `.env` configuration if no flag provided)

**Test Markers:**
- `-m critical` - Run critical/priority tests only (quick validation)
- `-m full` - Run full test suite (comprehensive coverage)
- `-m ui` - Run UI tests only (browser-based)
- (no marker runs all tests)

**Q Chatbot Configuration:**
- `--q-version=legacy` - Use legacy backend
- `--q-version=sidecar-v1` - Use sidecar-v1 backend
- `--stream=true` - Enable streaming responses
- `--stream=false` - Disable streaming responses
- (defaults to `.env` settings if not specified)

**Parallel Execution:**
- `-n 4` - Run with 4 workers (recommended for 2-3x speedup)
- `-n 6` - Run with 6 workers (faster for large suites)
- `-n auto` - Auto-detect CPU cores
- (omit for sequential execution)

**Output Options:**
- `-v` - Verbose output (recommended)
- `-s` - Show print statements and live output
- `--show-browser` - Show browser window (UI tests only, for debugging)

**Recommended CI/CD Configurations:**

1. **Pull Request Validation** (fast feedback):
   ```bash
   pytest -m critical --dev -v -n 4 --q-version=sidecar-v1
   ```

2. **Nightly Builds** (comprehensive):
   ```bash
   pytest -m full --dev -v -n 4 --q-version=sidecar-v1 --stream=true
   ```

3. **Pre-Production Validation**:
   ```bash
   pytest -m critical --stage -v -n 4 --q-version=sidecar-v1
   ```

4. **Production Smoke Tests**:
   ```bash
   pytest -m critical --prod -v --q-version=sidecar-v1
   ```

## License

[Add your license information here]
