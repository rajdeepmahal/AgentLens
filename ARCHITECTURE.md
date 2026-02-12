# Architecture

This document describes the internal architecture of the Q-Agent Evaluation Framework. For usage instructions, see [README.md](README.md).

## Overview

The framework follows a **modular, layered architecture** designed for extensibility and maintainability.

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

## Directory Structure

```
Q-Agent-Evaluation-Framework/
├── config/                         # Centralized configuration
│   ├── constants.py               # HTTP timeouts, status codes, JWT settings
│   ├── paths.py                   # Project paths (eliminates Path(__file__).parent chains)
│   ├── mime_types.py              # File type detection for uploads
│   └── settings.py                # Environment variable loading
│
├── src/
│   ├── auth/                      # Authentication utilities
│   │   └── jwt_token.py          # JWT parsing and expiry tracking
│   │
│   ├── services/                  # Business logic services
│   │   ├── auth_manager.py       # Token lifecycle, caching, thread-safe refresh
│   │   └── eds/                  # Edge Data Service (modular)
│   │       ├── client.py         # GraphQL client (infrastructure)
│   │       ├── operations.py     # GraphQL operation definitions
│   │       └── file_processor.py # File upload business logic
│   │
│   ├── adapters/                  # External API adapters
│   │   ├── q_agent_adapter.py    # QAgent API wrapper
│   │   ├── q_agent_config.py     # Configuration dataclass
│   │   └── q_agent_parser.py     # Response parsing
│   │
│   ├── browser_automation/        # Playwright-based automation
│   │   ├── login.py              # Single source of truth for login
│   │   └── token_fetcher.py      # Token extraction from Q4 Platform
│   │
│   ├── test_helpers/              # Test utilities
│   │   ├── tool_checker.py       # Tool call verification
│   │   ├── scenario_loader.py    # YAML loader and validator
│   │   ├── scenario_runner.py    # Scenario execution and error handling
│   │   ├── scenario_logger.py    # JSONL logging for scenario results
│   │   └── html_viewer.py        # HTML report generator (Material Design 3)
│   │
│   └── test_framework/            # Pytest framework core
│       ├── fixtures/             # Auth and API fixtures
│       ├── hooks/                # CLI options, session config
│       ├── patches/              # Runtime patches
│       └── reporters/            # TestRail reporter
│
└── tests/
    └── langwatch-scenarios/
        ├── scenarios.yaml          # Scenario definitions
        └── test_agent_simulations.py  # Layer 3: End-to-end simulations
│
└── testdata/                       # Test data files
    └── documents/                  # PDF, CSV, etc. for file upload tests
```

## Core Modules

### config/

Centralized configuration management:

| File | Purpose |
|------|---------|
| `constants.py` | HTTP timeouts, status codes, JWT settings |
| `paths.py` | Project paths with helpers like `get_testdata_path()` |
| `mime_types.py` | File type detection for uploads |
| `settings.py` | Environment variable loading with fail-fast validation |

**Key paths in `paths.py`:**
- `PROJECT_ROOT` - Single source of truth for project root
- `TEST_DATA_DIR` - Path to `testdata/` directory
- `DOCUMENTS_DIR` - Path to `testdata/documents/`
- `get_testdata_path(filename)` - Helper to resolve test data files

### src/auth/

Authentication utilities:

- **JWTToken** - Dataclass for parsing JWT tokens and checking expiry with buffer time

### src/services/

Business logic services:

- **AuthManager** - Centralized token lifecycle with memory + disk caching
- **EDS** (Edge Data Service) - Modular GraphQL client for file uploads
  - `EDSClient` - Low-level GraphQL communication
  - `EDSFileProcessor` - File upload orchestration
  - `EDSOperations` - GraphQL query definitions

### src/adapters/

External API adapters:

- **QAgent** - Scenario framework adapter for QAgent API
- **QAgentConfig** - Configuration dataclass with `from_settings()` factory
- **QAgentResponseParser** - Converts QAgent responses to OpenAI-compatible format

## Design Principles

| Principle | Implementation |
|-----------|----------------|
| **Single Responsibility** | Each module has one clear purpose |
| **Open/Closed** | Easy to extend without modifying existing code |
| **Dependency Injection** | Services accept dependencies for testability |

## Key Patterns

### Reactive Authentication

The framework uses a centralized `AuthManager` for the Q4 Platform login lifecycle:

```
┌─────────────────────────────────────────────────────────────────┐
│                      TOKEN LIFECYCLE                            │
└─────────────────────────────────────────────────────────────────┘

1. SESSION START (auth_fixtures.py)
   └── q4_auth_token fixture (session-scoped, autouse)
       └── AuthManager.get_token()

2. AuthManager.get_token()
   ├── Check memory: settings.ACCESS_TOKEN
   │   └── If valid & not expired → REUSE
   ├── Check disk: TOKEN_FILE (.q4_token)
   │   └── If valid & not expired → REUSE
   └── Else → Browser automation → Save to memory + disk

3. API CALLS (q_agent_adapter.py)
   ├── Uses self.auth_token in headers
   └── On 401 → AuthManager.refresh_token() → Retry once
```

**Features:**
- **Proactive Protection** - Checks JWT expiry before starting tests (5-min buffer)
- **Reactive Recovery** - On 401, refreshes token and retries once
- **Parallel Coordination** - FileLock ensures only one xdist worker fetches token

### Headless File Upload (EDS)

API-driven file uploads without a browser:

```
1. CreateUploadUrl (Original file)
2. Physical S3 PUT (Binary data)
3. parseDocument (Extraction)
4. CreateUploadUrl (Parsed text)
5. Physical S3 PUT (Extracted string)
```

**Usage:**
```python
from src.services.eds import EDSClient, EDSFileProcessor

async with EDSClient() as client:
    processor = EDSFileProcessor(client)
    result = await processor.process_file("document.pdf")
    print(f"Parsed: {result['parsedFileS3Id']}")
```

### Response Parsing

All response-processing logic is isolated in `QAgentResponseParser`:

- Converts Q4-specific JSON to OpenAI-compatible messages
- Handles complex `toolCallHistory` extraction
- Keeps `QAgent` adapter maintainable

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
- One function - Update login logic in one place
- Built-in verification - Always checks for successful login
- Zero duplication - DRY principle enforced

### File Attachment Validation (Fail-Fast)

Scenario file attachments are validated at pytest **collection time** (not runtime):

```python
# src/test_helpers/scenario_loader.py
def validate_scenario_def(scenario_def, index):
    if "file_attachment" in scenario_def:
        # Resolve path using centralized helper
        abs_path = get_testdata_path(file_path_str)

        # Check existence - fails BEFORE tests run
        if not abs_path.exists():
            raise FileNotFoundError(...)

        # Store absolute path for test execution
        scenario_def["file_attachment"] = str(abs_path)
```

**Benefits:**
- **Fail-fast** - Errors at collection (~0.05s) vs runtime (~2min)
- **CWD-independent** - Works from any directory
- **Clear errors** - Shows relative path, absolute path, and fix instructions
- **Uses centralized paths** - Leverages `get_testdata_path()` helper

**Usage in scenarios.yaml:**
```yaml
file_attachment: "documents/earnings_transcript.pdf"  # Relative to testdata/
```

## Test Framework Structure

```
src/test_framework/
├── fixtures/
│   ├── auth_fixtures.py    # Token fetching (session-scoped)
│   └── api_fixtures.py     # API client (session-scoped)
├── hooks/
│   ├── pytest_hooks.py     # CLI options, session config
│   └── logging_filters.py  # Log filtering (LangWatch errors)
├── patches/
│   └── judge_agent_patch.py
└── reporters/
    └── testrail_reporter.py
```

**Design Decisions:**
- **Session-scoped token fetching** - Fetch once, use everywhere
- **API-First Architecture** - Headless by default for performance
- **Modular organization** - Easy to find and maintain

## Usage Examples

### Using QAgent Adapter

```python
from src.adapters.q_agent_config import QAgentConfig
from src.adapters.q_agent_adapter import QAgent

config = QAgentConfig.from_settings()
agent = QAgent(config=config)

# With shared client for connection pooling
agent = QAgent(config=config, client=shared_client)
```

### Using EDS for File Upload

```python
from src.services.eds import EDSClient, EDSFileProcessor

async with EDSClient() as client:
    processor = EDSFileProcessor(client)
    result = await processor.process_file("document.pdf")
```

### Adding New EDS Operations

```python
# src/services/eds/operations.py
class EDSOperations:
    @staticmethod
    def new_operation() -> tuple[str, str]:
        return "NewOperation", """
            mutation NewOperation($input: NewInput!) {
                newOperation(input: $input) {
                    result
                }
            }
        """
```

## Extending the Framework

### Adding a New Service

1. Create module in `src/services/`
2. Follow the layered pattern (Client → Processor)
3. Add exports to `__init__.py`

### Adding a New Adapter

1. Create module in `src/adapters/`
2. Create config dataclass with `from_settings()` factory
3. Implement the adapter with reactive 401 handling

### Adding New Fixtures

1. Add to `src/test_framework/fixtures/`
2. Use appropriate scope (session, module, function)
3. Export via `__init__.py`
