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

### Parametrized Scenario Testing

The framework uses a **parametrized testing approach** where all scenario definitions are stored in a YAML file (`tests/langwatch-scenario/scenarios.yaml`) and executed through a single parametrized test function. This approach:

- **Reduces code duplication**: 24 scenarios in 1 test file instead of 24 separate files
- **Centralizes configuration**: All scenario data in one YAML file
- **Simplifies maintenance**: Add/modify scenarios by editing YAML, no code changes needed
- **Supports all pytest features**: Markers, parallel execution, filtering, etc.

### Quick Start

```bash
# Run all scenarios
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v

# Run with markers (critical/full)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v

# Run in parallel (faster)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4

# Run a single scenario by keyword
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "NVIDIA" --dev -v

# Run by TestRail ID
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "21398569" --dev -v
```

### Running Single Scenarios

There are multiple ways to run a single scenario:

#### Option 1: Using `-k` with a unique keyword (EASIEST)
```bash
# Match by unique word from scenario name
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "NVIDIA" --dev -v -s
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "shareholders" --dev -v -s

# Match by TestRail ID
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "21398569" --dev -v -s
```

#### Option 2: Using `-k` with multiple keywords (AND logic)
```bash
# Combine multiple keywords with 'and'
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "Stock and Price and Check" --dev -v -s
```

#### Option 3: Using exact test path
```bash
# Use exact test ID with quotes
pytest "tests/langwatch-scenario/test_scenarios_parametrized.py::test_scenario[21398569]" --dev -v -s
pytest "tests/langwatch-scenario/test_scenarios_parametrized.py::test_scenario[Latest Closed NVIDIA Stock Price Check]" --dev -v -s
```

#### Finding Available Scenarios
```bash
# List all available scenarios
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --collect-only -q

# Filter to find specific scenarios
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "NVIDIA" --collect-only -q
```

### Test Commands Reference

Below are the key test commands for different scenarios. Note that `--q-version` and `--stream` flags only affect scenario tests (API-based), not UI tests (browser-based).

#### 1. Run All Critical Tests
```bash
# Sequential
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v

# Parallel (faster - recommended)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4

# With scenario-specific options
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v --q-version=sidecar-v1 --stream=false
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

#### 2. Run All Full Tests
```bash
# Sequential
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v

# Parallel (faster - recommended)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v -n 4

# With scenario-specific options
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v --q-version=sidecar-v1 --stream=false
```

#### 3. Run Only UI Tests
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

#### 4. Run All Scenario Tests (Full Suite)
```bash
# Sequential
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v --q-version=sidecar-v1 --stream=false

# Parallel (recommended)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

### Basic Usage

```bash
# Run all scenario tests
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v --dev

# Run only critical tests (quick validation)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical -v --dev

# Run full test suite
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full -v --dev

# Run with debug mode
SCENARIO_DEBUG=true pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v -s --dev

# Run with caching (deterministic, faster, but no new API calls)
SCENARIO_CACHE_KEY=test-run-001 pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v --dev

# Disable caching globally (ensures fresh API calls, shows usage in Anthropic dashboard)
# Set SCENARIO_CACHE_KEY= in .env file to disable caching for all scenarios
```

### Parallel Execution

The framework supports parallel test execution using pytest-xdist for significantly faster test runs:

```bash
# Run tests in parallel with auto-detected CPU cores
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v -n auto

# Run tests with specific number of workers (recommended: 4-6)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v -n 4

# Run tests in parallel with verbose output
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v -s -n 6

# Combine with other options
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical -v -n 4            # Run critical tests in parallel
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n auto               # Run against dev environment in parallel
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full -v -n 4 -s             # Run full test suite in parallel with output
```

**Best Practices:**
- Use `-n 4` to `-n 6` for optimal performance (too many workers can overload the API)
- The parametrized approach makes parallel execution more efficient as each scenario is independent

### Environment Selection

```bash
# Use dev environment
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s

# Use stage environment
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --stage -v -s

# Use production environment
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --prod -v -s

# Use default from .env file
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -v -s

# Combine environment with version and stream flags
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s --q-version=legacy --stream=false
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --stage -v -s --q-version=sidecar-v1 --stream=true
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --prod -v -s --q-version=sidecar-v1 --stream=true
```

### Q Chatbot Version and Streaming Configuration

```bash
# Legacy backend with no streaming
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s -m critical --q-version=legacy --stream=false

# Legacy backend with streaming
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s -m critical --q-version=legacy --stream=true

# Sidecar-v1 backend with streaming
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s -m critical --q-version=sidecar-v1 --stream=true

# Sidecar-v1 backend with no streaming
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s -m critical --q-version=sidecar-v1 --stream=false

# Default (uses .env configuration)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -s -m critical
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

**TestRail Integration:**
- `TESTRAIL_PROJECT_ID` - TestRail project ID (e.g., `27`)
- `TESTRAIL_SUITE_ID` - TestRail suite ID (e.g., `64258`)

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

## Scenario Configuration (YAML-based)

### Overview

All test scenarios are defined in `tests/langwatch-scenario/scenarios.yaml`. This centralized configuration approach makes it easy to:
- Add new scenarios without writing Python code
- Modify existing scenarios quickly
- Maintain consistent scenario structure
- Apply markers and TestRail IDs consistently

### Scenario Structure

Each scenario in the YAML file includes:

```yaml
- testrail_id: 21398569                    # Optional: TestRail case ID for reporting
  name: "Scenario Name"                    # Required: Human-readable scenario name
  description: |                           # Required: Detailed scenario context
    User persona and scenario goals...
  markers:                                 # Optional: Pytest markers for filtering
    - critical
    - full
  user_query: "User's question"           # Required: The user's prompt
  tool_checkers:                           # Optional: List of tool checker functions to verify
    - check_search_securities_tool
    - check_get_stock_quote_tool
  judge_criteria:                          # Required: Success criteria for evaluation
    - "Criterion 1: What agent must accomplish"
    - "Criterion 2: Additional success criteria"
  max_turns: 2                             # Optional: Maximum conversation turns (default: 2)
```

### Adding New Scenarios

To add a new scenario:

1. **Open** `tests/langwatch-scenario/scenarios.yaml`
2. **Add** a new scenario following the structure above
3. **Run** the test to verify it works

Example:
```yaml
- name: "Latest Tesla Stock Price"
  description: |
    User wants to know the current stock price of Tesla (TSLA).
  markers:
    - critical
  user_query: "What is the latest stock price of Tesla?"
  tool_checkers:
    - check_search_securities_tool
    - check_get_stock_quote_tool
  judge_criteria:
    - "QAgent must provide the latest stock price of Tesla"
  max_turns: 2
```

**No Python code changes needed!** The parametrized test automatically picks up new scenarios.

### Available Tool Checkers

Tool checkers verify that Q-Agent calls the correct tools. Available checkers in `src/utils/tool_checker.py`:

- `check_search_securities_tool` - Verifies security search
- `check_get_stock_quote_tool` - Verifies stock quote retrieval
- `check_search_contacts_tool` - Verifies contact search
- `check_search_institutions_tool` - Verifies institution search
- `check_get_institutional_contacts_tool` - Verifies institutional contact retrieval
- `check_get_transcript_tool` - Verifies transcript retrieval
- `check_get_events_tool` - Verifies events retrieval
- `check_get_institutional_ownership_aggregate_tool` - Verifies institutional ownership
- `check_get_event_engagement_aggregate_tool` - Verifies event engagement data
- `check_calculator_tool` - Verifies calculator usage
- `check_get_fund_ownership_aggregate_tool` - Verifies fund ownership data
- `check_search_funds_tool` - Verifies fund search
- `check_get_institution_or_fund_purchasing_power_tool` - Verifies purchasing power data
- `check_get_earnings_workflow_tool` - Verifies earnings workflow access
- `check_get_earnings_workflow_step_states_tool` - Verifies earnings workflow states
- `check_present_choices_to_user_tool` - Verifies choice presentation
- `check_create_update_activity_tool` - Verifies activity creation/update
- `check_present_activity_details_card_tool` - Verifies activity details display
- `check_get_activities_aggregate_tool` - Verifies activities retrieval
- `check_delete_activity_tool` - Verifies activity deletion
- `check_get_news_headlines_tool` - Verifies news headlines retrieval
- `check_get_news_details_tool` - Verifies news details retrieval
- `check_get_peers_tool` - Verifies peer companies retrieval
- `check_get_securities_tool` - Verifies securities retrieval
- `check_get_web_downloads_aggregate_tool` - Verifies download engagement data
- `check_get_contact_download_engagement_aggregate_tool` - Verifies contact download data
- `check_get_web_page_views_aggregate_tool` - Verifies page views data
- `check_get_contact_email_engagement_tool` - Verifies email engagement data
- `check_get_contact_page_views_engagement_aggregate_tool` - Verifies contact page views
- `check_get_engagements_tool` - Verifies overall engagement metrics
- `check_get_email_activity_aggregate_tool` - Verifies email activity data

### Markers

Markers are used to filter and organize tests. Add markers to `pytest.ini` and then use them in scenarios.

**Registering New Markers:**

Edit `pytest.ini`:
```ini
markers =
    critical: Critical tests for basic functionality (quick validation)
    full: Full test suite including all scenarios
    ui: UI tests (Playwright-based browser automation tests)
    smoke: Smoke tests (your new marker)
    regression: Regression test suite
```

**Using Markers in Scenarios:**

```yaml
- name: "My Scenario"
  markers:
    - critical
    - smoke
  # ... rest of scenario
```

**Running Tests by Marker:**

```bash
# Run critical tests only
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v

# Run full test suite
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v

# Run custom marker
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m smoke --dev -v

# Combine markers (OR logic)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m "critical or smoke" --dev -v

# Exclude markers (NOT logic)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m "critical and not ui" --dev -v
```

## TestRail Integration

The framework includes a custom pytest plugin that automatically generates TestRail-compatible JSON reports for seamless integration with TestRail test management.

### How It Works with Parametrized Tests

The `pytest_reporter` plugin automatically:
1. Extracts TestRail case IDs from parametrized test IDs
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

**Step 2: Add TestRail case IDs to scenarios**

Include the TestRail case ID in your scenario definition in `scenarios.yaml`:

```yaml
- testrail_id: 21398569
  name: "Q-Agent can get top 5 shareholders"
  description: |
    The user is an IR analyst who needs shareholder data...
  # ... rest of scenario
```

The plugin will automatically extract `21398569` from the parametrized test ID `test_scenario[21398569]`.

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
    "comment": "AssertionError: Scenario failed. Reasoning: ..."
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
  run: pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n 4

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
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -k "21398569" -v

# Output shows:
# ✅ TestRail Report Generated: testrail-27-64258-report.json
# 📊 Total test cases: 1
# 📁 File location: /path/to/testrail-27-64258-report.json
```

### Important Notes

- **Case ID Format**: Must be 7-9 digits in scenarios.yaml (e.g., `21398569`)
- **Optional Field**: If `testrail_id` is not specified, the scenario name is used as the test ID
- **Automatic Detection**: Plugin automatically detects and registers via `conftest.py`
- **Silent Operation**: Minimal output unless errors occur
- **Report Persistence**: JSON files are gitignored (see `.gitignore`)

### Troubleshooting

**No JSON file generated:**
- Verify `TESTRAIL_PROJECT_ID` and `TESTRAIL_SUITE_ID` are set in `.env`
- Check that scenarios include TestRail IDs in `scenarios.yaml`
- Ensure at least one test with a case ID was executed

**Case IDs not detected:**
- Case ID must be exactly 7-9 digits in the `testrail_id` field
- Verify the YAML syntax is correct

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

### Parametrized Test Implementation

The framework uses a **parametrized testing approach** where:

1. **Scenario Definitions** are stored in `tests/langwatch-scenario/scenarios.yaml`
2. **Test Execution** happens in `tests/langwatch-scenario/test_scenarios_parametrized.py`
3. **Dynamic Loading** - Scenarios are loaded from YAML at test collection time
4. **Marker Application** - Pytest markers are applied from YAML using `pytest.param()`
5. **Tool Verification** - Tool checkers are dynamically added to scripts based on YAML config

### Test Flow

1. **Setup Phase:**
   - API availability check (skips tests if API is unreachable)
   - Token fetching (if needed)
   - Environment configuration
   - YAML scenario loading

2. **Scenario Execution (Explicit Script Mode):**
   - Test function loads scenario definition from YAML
   - Script is built dynamically from scenario configuration
   - Each `scenario.user("message")` sends the user query from YAML
   - Each `scenario.agent()` triggers QAgent to process and respond
   - Tool checkers from YAML verify tool usage
   - `scenario.judge()` evaluates responses against criteria from YAML
   - `scenario.succeed()` marks the scenario as successful
   - Process follows the script until complete or max_turns reached

3. **Example YAML to Script Flow:**
   ```yaml
   # In scenarios.yaml
   - name: "Stock Price Check"
     user_query: "What is the latest stock price of NVIDIA?"
     tool_checkers:
       - check_search_securities_tool
       - check_get_stock_quote_tool
     judge_criteria:
       - "QAgent must provide the latest stock price"
     max_turns: 2
   ```

   Becomes:
   ```python
   # Dynamically generated script
   script=[
       scenario.user("What is the latest stock price of NVIDIA?"),
       scenario.agent(),
       check_search_securities_tool,
       check_get_stock_quote_tool,
       scenario.judge(),
       scenario.succeed(),
   ]
   ```

4. **Evaluation:**
   - JudgeAgent evaluates conversation against criteria from YAML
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
│   ├── conftest.py                                  # Pytest configuration and fixtures
│   ├── ui/                                          # UI tests (Playwright-based)
│   │   ├── __init__.py
│   │   └── test_file_upload.py                     # File upload UI tests
│   └── langwatch-scenario/                          # Scenario framework tests (API-based)
│       ├── __init__.py
│       ├── scenarios.yaml                          # All scenario definitions (YAML config)
│       └── test_scenarios_parametrized.py          # Parametrized test implementation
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

### YAML Syntax Errors

If scenarios fail to load:
- Verify YAML syntax is correct (use a YAML validator)
- Check indentation (YAML uses spaces, not tabs)
- Ensure all required fields are present (name, description, user_query, judge_criteria)
- Verify tool checker names match functions in `src/utils/tool_checker.py`

## Best Practices

1. **Use YAML for scenario configuration** - Keep all scenario data in `scenarios.yaml` for easy maintenance
2. **Apply markers appropriately** - Use `critical` for essential tests, `full` for comprehensive coverage
3. **Verify tool usage** - Add tool checkers to ensure Q-Agent calls correct tools
4. **Use caching for development** - Set `SCENARIO_CACHE_KEY` for faster iteration and consistent results
5. **Disable caching for production testing** - Clear `SCENARIO_CACHE_KEY` to ensure real API calls and usage tracking
6. **Use environment flags** - Use `--dev`, `--stage`, `--prod` flags instead of editing `.env` repeatedly
7. **Use parallel execution for large test suites** - Run with `pytest -v -n 4` for 2-3x faster execution
8. **Keep credentials secure** - Never commit `.env` file to version control
9. **Test locally first** - Verify scenarios work with localhost before testing against remote environments
10. **Use descriptive scenario names** - Make it easy to identify scenarios with clear, concise names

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
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4

# Critical tests for specific environment
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --stage -v -n 4
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --prod -v -n 4

# With Q version and streaming options
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4 --q-version=sidecar-v1 --stream=false
```

**Full Test Suite**
```bash
# Run all scenario tests (comprehensive)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v -n 4

# Full tests for specific environment
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --stage -v -n 4
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --prod -v -n 4

# With Q version and streaming options
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v -n 4 --q-version=sidecar-v1 --stream=true
```

**All Scenarios (No Marker Filter)**
```bash
# Run all scenarios
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n 4

# With specific Q version and streaming
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n 4 --q-version=legacy --stream=false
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

**Environment-Specific Examples**
```bash
# Dev environment with legacy Q version
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --dev -v -n 4 --q-version=legacy --stream=false

# Stage environment with sidecar-v1
pytest tests/langwatch-scenario/test_scenarios_parametrized.py --stage -v -n 4 --q-version=sidecar-v1 --stream=true

# Production environment (critical tests only)
pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --prod -v -n 4 --q-version=sidecar-v1 --stream=true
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
   pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --dev -v -n 4 --q-version=sidecar-v1
   ```

2. **Nightly Builds** (comprehensive):
   ```bash
   pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m full --dev -v -n 4 --q-version=sidecar-v1 --stream=true
   ```

3. **Pre-Production Validation**:
   ```bash
   pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --stage -v -n 4 --q-version=sidecar-v1
   ```

4. **Production Smoke Tests**:
   ```bash
   pytest tests/langwatch-scenario/test_scenarios_parametrized.py -m critical --prod -v --q-version=sidecar-v1
   ```

## License

[Add your license information here]
