# Architecture

System architecture for the Q-Agent Evaluation Framework web application.

## Overview

```text
[ Browser (React SPA) ]
       │
       ▼
[ FastAPI Backend ] ──── WebSocket ────> [ Browser ]
       │
       ├── [ Scenario Engine ]
       │        │
       │        ├── [ QAgent Adapter ] <───> [ QAgent API ]
       │        │
       │        ├── [ Response Parser ]
       │        │
       │        ├── [ Judge Agent (LLM) ]
       │        │
       │        ├── [ Reasoning Normalizer ]
       │        │
       │        └── [ Grounded Evaluator ]
       │
       ├── [ EDS Client ] <───> [ Edge Data Service ]
       │
       └── [ HTML Viewer ] ──> [ Standalone HTML Report ]
```

## Directory Structure

```
Q-Agent-Evaluation-Framework/
├── config/                          # Shared configuration
│   ├── constants.py                # HTTP timeouts, status codes
│   ├── paths.py                    # Project paths
│   ├── mime_types.py               # File type detection for uploads
│   └── settings.py                 # Environment variable loading
│
├── src/                             # Core evaluation engine
│   ├── adapters/                   # External API adapters
│   │   ├── q_agent_adapter.py     # QAgent API wrapper
│   │   ├── q_agent_config.py      # Configuration dataclass
│   │   └── q_agent_parser.py      # Response parsing
│   │
│   ├── services/                   # Business logic services
│   │   └── eds/                   # Edge Data Service
│   │       ├── client.py          # GraphQL client
│   │       ├── operations.py      # GraphQL operation definitions
│   │       └── file_processor.py  # File upload orchestration
│   │
│   └── test_helpers/               # Scenario execution utilities
│       ├── scenario_loader.py     # YAML loader and validator
│       ├── scenario_runner.py     # Scenario execution engine
│       ├── scenario_logger.py     # JSONL logging
│       ├── reasoning_normalizer.py# LLM-powered reasoning formatter
│       ├── tool_checker.py        # Tool call verification
│       └── html_viewer.py         # HTML report generator (MD3)
│
├── webapp/
│   ├── backend/                    # FastAPI backend
│   │   ├── app/
│   │   │   ├── api/               # REST + WebSocket endpoints
│   │   │   │   ├── runs.py       # Test run management
│   │   │   │   ├── scenarios.py  # YAML upload and validation
│   │   │   │   ├── ground_truth.py# Ground truth datasets
│   │   │   │   ├── attachments.py# File attachment uploads
│   │   │   │   └── websocket.py  # Real-time progress
│   │   │   ├── core/              # App configuration and state
│   │   │   ├── schemas/           # Pydantic request/response models
│   │   │   └── services/         # Business logic
│   │   │       └── test_executor.py # Orchestrates scenario runs
│   │   └── tests/                 # Backend test suite
│   │
│   └── frontend/                   # React + Vite + Tailwind
│       └── src/
│           ├── api/               # API client
│           ├── components/        # UI components
│           │   ├── ChatBubble.tsx # Scenario display + run controls
│           │   ├── ChatInput.tsx  # YAML upload + send
│           │   ├── ProgressTracker.tsx # Real-time run progress
│           │   ├── ConfigForm.tsx # Settings form
│           │   ├── GroundTruthUpload.tsx
│           │   └── FileAttachmentUpload.tsx
│           ├── pages/             # Page components
│           ├── contexts/          # React context providers
│           └── types/             # TypeScript types
│
├── pyproject.toml                  # Python dependencies (uv)
├── uv.lock                        # Locked dependency versions
└── .env.example                    # Environment variable reference
```

## Core Modules

### config/

Centralized configuration shared between the webapp backend and the core engine.

| File | Purpose |
|------|---------|
| `constants.py` | HTTP timeouts, status codes, GraphQL settings |
| `paths.py` | Project root, test data path helpers |
| `mime_types.py` | File type detection for uploads |
| `settings.py` | Environment variable loading with lazy `__getattr__` and `reload()` |

### src/adapters/

Adapters for external API communication:

- **QAgent** — Wraps the QAgent API, handles request/response formatting and 401 retry
- **QAgentConfig** — Configuration dataclass with `from_settings()` factory
- **QAgentResponseParser** — Converts QAgent responses to OpenAI-compatible format for the judge

### src/services/eds/

Edge Data Service client for headless file uploads:

```
1. CreateUploadUrl (original file)
2. S3 PUT (binary data)
3. parseDocument (extraction)
4. CreateUploadUrl (parsed text)
5. S3 PUT (extracted string)
```

### src/test_helpers/

The scenario execution engine:

| Module | Purpose |
|--------|---------|
| `scenario_loader.py` | Parses and validates YAML scenario definitions |
| `scenario_runner.py` | Executes scenarios: sends queries, collects responses, runs judge |
| `scenario_logger.py` | Writes structured JSONL records for each scenario result |
| `reasoning_normalizer.py` | LLM-powered formatter for judge reasoning output |
| `tool_checker.py` | Verifies expected tool calls were made |
| `html_viewer.py` | Generates standalone Material Design 3 HTML dashboard |

### webapp/backend/

FastAPI application that orchestrates everything:

| Component | Purpose |
|-----------|---------|
| `test_executor.py` | Main orchestrator — sets up env vars, runs scenarios, collects results, generates HTML |
| `api/runs.py` | REST endpoints for test run CRUD |
| `api/scenarios.py` | YAML upload, validation, and management |
| `api/ground_truth.py` | Ground truth dataset upload and parsing |
| `api/attachments.py` | File attachment upload for document scenarios |
| `api/websocket.py` | WebSocket endpoint for real-time progress |

### webapp/frontend/

React SPA with chat-style interface:

| Component | Purpose |
|-----------|---------|
| `ChatBubble.tsx` | Renders scenario tables, validation results, and completed run stats |
| `ChatInput.tsx` | YAML file upload with drag-and-drop |
| `ProgressTracker.tsx` | Real-time scenario progress with WebSocket |
| `ConfigForm.tsx` | Settings form (environment, credentials, LLM model) |
| `GroundTruthUpload.tsx` | Ground truth dataset upload with preview |
| `FileAttachmentUpload.tsx` | File attachment upload for document scenarios |
| `Layout.tsx` | App shell with sidebar, dark mode toggle |

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Stateless backend** | No database — active runs stored in memory, results in HTML files |
| **WebSocket progress** | Real-time updates without polling; scenarios report status as they complete |
| **LiteLLM abstraction** | Supports multiple LLM providers (Anthropic, OpenAI) via single interface |
| **Standalone HTML reports** | Self-contained dashboard files that can be shared without the webapp |
| **Lazy settings loading** | `Settings.__getattr__` defers env var reads until first access; `reload()` picks up runtime changes |
| **Class-based dark mode** | Tailwind `darkMode: 'class'` with localStorage persistence |

## Data Flow

### Test Run Lifecycle

```
1. User uploads scenarios.yaml via frontend
2. Backend validates YAML and stores scenarios in memory
3. User configures environment, credentials, and LLM model
4. User clicks "Start Test Run"
5. Backend creates run record, spawns background task
6. For each scenario:
   a. Set up QAgent adapter with credentials
   b. Execute conversation (scripted or unscripted)
   c. Run LLM judge evaluation
   d. Normalize judge reasoning via LLM
   e. (Optional) Run grounded evaluator against ground truth
   f. Send progress update via WebSocket
7. Generate HTML report from all JSONL records
8. Frontend displays embedded HTML dashboard
```

### File Attachment Flow

```
1. User uploads file via FileAttachmentUpload component
2. Backend stores file in webapp_data/uploads/
3. During scenario execution, file path is injected into scenario_def
4. scenario_loader detects absolute path, skips testdata resolution
5. EDS client uploads file to S3, gets parsed content
6. Parsed content attached to QAgent conversation
```
