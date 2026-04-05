# Architecture

System architecture for the AgentLens web application.

## System Architecture

```mermaid
graph TB
    subgraph Frontend["Frontend (React SPA — Vite + Tailwind)"]
        UI[Chat Interface]
        Config[Config SlideOver]
        PT[Progress Tracker]
        RD[Run Detail Page]
    end

    subgraph Backend["Backend (FastAPI :8000)"]
        direction TB
        subgraph API["REST + WebSocket API"]
            ScenAPI["/api/scenarios"]
            RunAPI["/api/runs"]
            GTAPI["/api/ground-truth"]
            AttAPI["/api/attachments"]
            SugAPI["/api/suggest-criteria"]
            TPAPI["/api/test-plans"]
            AnnAPI["/api/annotations"]
            SecAPI["/api/security-plans"]
            WS["WebSocket /ws/runs/{id}"]
        end

        subgraph Services["Services"]
            TE["Test Executor<br/>(Orchestrator)"]
            YV[YAML Validator]
            CV[CSV Validator]
            GTP[Ground Truth Parser]
            GEV2[Grounded Evaluator]
            PM[Progress Manager]
            TM[Token Manager]
            SecR["Security Runner<br/>(Red Team)"]
        end

        subgraph State["State (In-Memory + SQLite)"]
            AS["AppState<br/>Runs · Files · GT · Attachments"]
            RS["RunStore<br/>SQLite persistence"]
            ANS["AnnotationStore<br/>SQLite persistence"]
        end
    end

    subgraph Core["Core Evaluation Engine (src/)"]
        direction TB
        subgraph Adapters["Adapters"]
            QA["QAgent Adapter<br/>(HTTP Client)"]
            QC[QAgent Config]
            QP[QAgent Response Parser]
        end

        subgraph EDS["EDS Service"]
            EC[EDS Client<br/>GraphQL]
            FP[File Processor<br/>S3 Upload]
        end

        subgraph TestHelpers["Test Helpers"]
            SL[Scenario Loader]
            SR[Scenario Runner]
            JA["Judge Agent<br/>(LLM)"]
            GE[Grounded Evaluator]
            RN[Reasoning Normalizer]
            TC[Tool Checker]
            LOG[Scenario Logger<br/>JSONL]
            HV[HTML Viewer<br/>Report Generator]
            WR[Widget Renderer<br/>Chart/Table/KPI HTML]
        end
    end

    subgraph External["External Services"]
        QAgentAPI["QAgent API<br/>(AI Partner)"]
        EDSAPI["Edge Data Service<br/>(GraphQL + S3)"]
        LLM["LLM Providers<br/>Anthropic · OpenAI"]
        Q4["Q4 Platform<br/>(Auth via Playwright)"]
    end

    UI -->|"Upload YAML/CSV"| ScenAPI
    UI -->|"Start Run<br/>(file or inline)"| RunAPI
    UI -->|"Upload GT"| GTAPI
    UI -->|"Upload File"| AttAPI
    UI -->|"AI Suggest"| SugAPI
    Config -->|"Settings"| RunAPI
    WS -->|"Real-time events"| PT
    RD -->|"Fetch results"| RunAPI

    ScenAPI --> YV
    ScenAPI --> CV
    ScenAPI --> AS
    RunAPI --> TE
    RunAPI --> AS
    GTAPI --> GTP
    GTAPI --> AS
    AttAPI --> AS
    SugAPI -->|"LiteLLM"| LLM

    TE --> SL
    TE --> SR
    TE --> TM
    TE --> PM
    TE --> HV
    TE --> GE
    TE --> GEV2

    SR --> QA
    SR --> JA
    SR --> TC
    SR --> LOG
    SR --> RN

    QA --> QC
    QA --> QP
    QA -->|"HTTP"| QAgentAPI
    QA -->|"401 retry"| TM

    FP --> EC
    EC -->|"GraphQL"| EDSAPI
    FP -->|"S3 PUT"| EDSAPI

    JA -->|"LiteLLM"| LLM
    GE -->|"LiteLLM"| LLM
    RN -->|"LiteLLM"| LLM

    TM -->|"Playwright<br/>Browser Login"| Q4
    PM -->|"Broadcast"| WS

    style Frontend fill:#1e3a5f,stroke:#4a9eff,color:#fff
    style Backend fill:#2d1f3d,stroke:#9b59b6,color:#fff
    style Core fill:#1a3a2a,stroke:#2ecc71,color:#fff
    style External fill:#3d2d1f,stroke:#e67e22,color:#fff
    style API fill:#3a1e5f,stroke:#8e44ad,color:#fff
    style Services fill:#3d1f2d,stroke:#e74c3c,color:#fff
    style State fill:#1f3d3d,stroke:#1abc9c,color:#fff
    style Adapters fill:#2a3d1a,stroke:#27ae60,color:#fff
    style EDS fill:#2a3d1a,stroke:#27ae60,color:#fff
    style TestHelpers fill:#2a3d1a,stroke:#27ae60,color:#fff
```

## Directory Structure

```
AgentLens/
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
│       ├── security_runner.py     # Red Team security scenario execution
│       ├── html_viewer.py         # HTML report generator (MD3)
│       └── widget_renderer.py     # Renders charts, tables, KPIs as HTML widgets
│
├── webapp/
│   ├── backend/                    # FastAPI backend
│   │   ├── app/
│   │   │   ├── api/               # REST + WebSocket endpoints
│   │   │   │   ├── runs.py       # Test run management (file + inline)
│   │   │   │   ├── scenarios.py  # YAML/CSV upload and validation
│   │   │   │   ├── ground_truth.py# Ground truth datasets
│   │   │   │   ├── attachments.py# File attachment uploads
│   │   │   │   ├── suggest_criteria.py # AI criteria generation
│   │   │   │   ├── test_plans.py # Test plans list and load endpoints
│   │   │   │   ├── annotations.py# Human annotation CRUD
│   │   │   │   ├── security_plans.py # Security plans catalog API
│   │   │   │   └── websocket.py  # Real-time progress
│   │   │   ├── core/              # App configuration and state
│   │   │   │   ├── config.py            # LLM model config, app settings
│   │   │   │   ├── state.py             # In-memory application state
│   │   │   │   ├── run_store.py         # SQLite persistence for runs/results
│   │   │   │   ├── annotation_store.py  # SQLite persistence for annotations
│   │   │   │   └── financial_synonyms.py # Financial term synonym mappings
│   │   │   ├── schemas/           # Pydantic request/response models
│   │   │   │   ├── runs.py              # Run request/response schemas
│   │   │   │   └── annotations.py       # Annotation request/response schemas
│   │   │   └── services/         # Business logic
│   │   │       ├── test_executor.py      # Orchestrates scenario runs
│   │   │       ├── csv_validator.py      # CSV file validation
│   │   │       ├── yaml_validator.py     # YAML file validation
│   │   │       ├── ground_truth_parser.py# Ground truth dataset parsing
│   │   │       ├── grounded_evaluator.py # LLM-based factual grounding
│   │   │       ├── claim_normalizer.py   # Normalizes extracted claims for comparison
│   │   │       ├── claim_verifiers.py    # Claim verification strategies
│   │   │       ├── gt_index.py           # Ground truth indexing for fast lookup
│   │   │       ├── progress_manager.py   # WebSocket progress broadcasting
│   │   │       ├── token_manager.py      # Q4 Platform auth token management
│   │   │       └── cot_generator.py      # Deep Eval: Auto-CoT evaluation sub-step generation
│   │   ├── security_plans/        # Security attack catalog
│   │   │   └── catalog.json      # Attack catalog (9 categories, 49 targets)
│   │   ├── tests/                 # Backend test suite
│   │   │   ├── test_annotations.py       # Annotation API tests
│   │   │   ├── test_run_store.py         # Run store persistence tests
│   │   │   └── test_agent_response_extraction.py # Agent response extraction tests
│   │   └── test_plans/            # Pre-built test plan CSVs
│   │       ├── fundamentals/     # 9 fundamental test plan CSVs
│   │       └── master-prompts/   # 1 master prompts CSV
│   │
│   └── frontend/                   # React + Vite + Tailwind
│       └── src/
│           ├── api/               # API client (REST + WebSocket)
│           ├── components/        # UI components
│           │   ├── AgentTemplateModal.tsx  # Agent template picker modal (23 templates, 4 categories)
│           │   ├── ChatBubble.tsx          # Scenario table, selection, frozen summary
│           │   ├── ChatFeed.tsx            # Message list with auto-scroll
│           │   ├── ChatInput.tsx           # YAML/CSV file upload with drag-and-drop
│           │   ├── InlinePromptEditor.tsx  # Single prompt + criteria + AI suggest + Unscripted toggle + Max Turns
│           │   ├── InlinePromptComposer.tsx# Multi-prompt container (up to 100)
│           │   ├── ProgressTracker.tsx     # Real-time run progress with WebSocket
│           │   ├── PromptComposerModal.tsx # Modal overlay for Write Prompts and Test Agents
│           │   ├── PromptFileAttachment.tsx# Per-prompt file attachment
│           │   ├── TestPlansModal.tsx      # Test plans picker modal (API-driven)
│           │   ├── Tooltip.tsx            # Hover tooltip component
│           │   ├── ConfigForm.tsx          # Settings form fields
│           │   ├── ConfigSlideOver.tsx     # Slide-over panel for settings
│           │   ├── GroundTruthUpload.tsx   # Ground truth dataset upload
│           │   ├── FileAttachmentUpload.tsx# File attachment upload
│           │   ├── FileUpload.tsx          # Generic file upload component
│           │   ├── JudgeReasoning.tsx      # Formatted judge verdict display
│           │   ├── AnnotationPanel.tsx    # Per-criterion annotation sidebar
│           │   ├── AnnotationPopover.tsx  # Annotation popover for inline editing
│           │   ├── AnnotationFilters.tsx  # Annotation filter controls
│           │   ├── AnnotationAgreementSummary.tsx # Annotation agreement summary display
│           │   ├── AnnotationProgressBar.tsx # Annotation progress indicator
│           │   ├── CriterionVerdictRow.tsx # Individual criterion verdict with annotation controls
│           │   ├── SecurityPlansModal.tsx  # Security test plans modal with attack catalog
│           │   └── Layout.tsx             # Top bar with branding, How It Works, Help, dark mode toggle
│           ├── components/flow/   # React Flow custom nodes/edges (HowItWorksPage)
│           │   ├── AnimatedEdge.tsx       # Animated edge with emoji labels
│           │   ├── HeadlineNode.tsx       # Title node
│           │   ├── PipelineNode.tsx       # Card node (inputs, outputs, QAgent, Judge)
│           │   ├── PlatformNode.tsx       # AgentLens Engine shell container
│           │   └── UserNode.tsx           # User avatar node
│           ├── data/              # Static data definitions
│           │   ├── agentTemplates.ts    # 23 agent template definitions (4 categories)
│           │   └── qagentTools.ts       # QAgent tool catalog (56 tools, 8 categories)
│           ├── contexts/          # React context providers
│           │   ├── ChatContext.tsx        # Chat state, run orchestration, inline run support
│           │   └── ConfigPanelContext.tsx # Settings panel open/close state
│           ├── pages/             # Page components
│           │   ├── ChatPage.tsx   # Home page — upload, Write Prompts, Test Agents, Test Plans
│           │   ├── RunDetail.tsx  # Results viewer with HTML export iframe
│           │   ├── RunHistory.tsx # Run history page with day grouping
│           │   ├── HelpPage.tsx   # Help page — screenshots, LLM-as-a-Judge education
│           │   ├── HowItWorksPage.tsx # Animated architecture diagram (React Flow)
│           │   └── NewRun.tsx     # Legacy run setup (not routed, kept for reference)
│           ├── featureFlags.ts    # Feature flag toggles (DEEP_EVAL, GROUND_TRUTH, HOW_IT_WORKS)
│           └── types/             # TypeScript type definitions
│
├── pyproject.toml                  # Python dependencies (uv)
└── uv.lock                        # Locked dependency versions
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
| `security_runner.py` | Executes Red Team scenarios using RedTeamAgent.crescendo() |
| `html_viewer.py` | Generates standalone Material Design 3 HTML dashboard |
| `widget_renderer.py` | Renders charts, tables, and KPIs as standalone HTML widgets using Chart.js |

### webapp/backend/

FastAPI application that orchestrates everything:

| Component | Purpose |
|-----------|---------|
| `test_executor.py` | Main orchestrator — sets up env vars, runs scenarios, collects results, generates HTML |
| `csv_validator.py` | CSV file validation and parsing |
| `yaml_validator.py` | YAML file validation and parsing |
| `ground_truth_parser.py` | Ground truth dataset parsing (CSV, XLSX, PDF, DOCX, TXT) |
| `grounded_evaluator.py` | LLM-based factual grounding — claim extraction and semantic matching |
| `claim_normalizer.py` | Normalizes extracted claims for consistent comparison |
| `claim_verifiers.py` | Pluggable claim verification strategies (numeric, string, semantic) |
| `gt_index.py` | Ground truth indexing for fast claim lookup across multi-row datasets |
| `financial_synonyms.py` | Financial term synonym mappings for fuzzy metric matching |
| `progress_manager.py` | WebSocket progress broadcasting for real-time updates |
| `token_manager.py` | Q4 Platform auth token management via Playwright browser login |
| `api/runs.py` | REST endpoints for test run CRUD (file-based via `start`, inline via `start-inline`) |
| `api/scenarios.py` | YAML/CSV upload, validation, and management |
| `api/ground_truth.py` | Ground truth dataset upload and parsing |
| `api/attachments.py` | File attachment upload for document scenarios |
| `api/suggest_criteria.py` | AI-powered judge criteria generation for inline prompts |
| `api/test_plans.py` | List and load pre-built test plan CSVs from the test_plans directory |
| `api/annotations.py` | Human annotation CRUD — create, list, delete, and summary endpoints |
| `api/security_plans.py` | API router for security attack catalog |
| `api/websocket.py` | WebSocket endpoint for real-time progress |
| `core/run_store.py` | SQLite persistence for TestRun and ScenarioResult (write-through cache) |
| `core/annotation_store.py` | SQLite persistence for human annotations |
| `schemas/annotations.py` | Annotation request/response Pydantic models |

### webapp/frontend/

React SPA with chat-style interface:

| Component | Purpose |
|-----------|---------|
| `AgentTemplateModal.tsx` | Agent template picker modal — 23 templates across 4 categories |
| `PromptComposerModal.tsx` | Modal overlay for Write Prompts and Test Agents flows |
| `PromptFileAttachment.tsx` | Per-prompt file attachment component |
| `TestPlansModal.tsx` | Test plans picker modal — loads plans from API dynamically |
| `Tooltip.tsx` | Generic hover tooltip component |
| `agentTemplates.ts` | 23 agent template definitions grouped into 4 categories |
| `ChatPage.tsx` | Home page with mode toggle (Upload File / Write Prompts) |
| `NewRun.tsx` | New run setup — file upload, inline prompts, config, and execution |
| `RunDetail.tsx` | Results viewer with summary stats and export (HTML, CSV, PDF) |
| `ChatBubble.tsx` | Renders scenario tables with selection; collapses to one-liner when frozen |
| `ChatFeed.tsx` | Scrollable message list with auto-scroll on new messages |
| `ChatInput.tsx` | YAML/CSV file upload with drag-and-drop |
| `InlinePromptEditor.tsx` | Single prompt card with criteria inputs, expected tool, and AI suggest |
| `InlinePromptComposer.tsx` | Multi-prompt container — add up to 50 prompts with ground truth |
| `ProgressTracker.tsx` | Real-time scenario progress via WebSocket with duration tracking |
| `ConfigForm.tsx` | Settings form (environment, credentials, LLM model, execution params) |
| `ConfigSlideOver.tsx` | Slide-over panel that wraps ConfigForm, triggered from top bar |
| `GroundTruthUpload.tsx` | Ground truth dataset upload with tolerance settings |
| `FileAttachmentUpload.tsx` | File attachment upload for document analysis scenarios |
| `FileUpload.tsx` | Reusable file upload component with drag-and-drop |
| `JudgeReasoning.tsx` | Formatted display of judge verdict and reasoning |
| `Layout.tsx` | App shell — top bar with AgentLens branding, dark mode toggle, settings gear |
| `RunHistory.tsx` | Run history page with day grouping |
| `AnnotationPanel.tsx` | Per-criterion annotation sidebar |
| `CriterionVerdictRow.tsx` | Individual criterion verdict with annotation controls |
| `SecurityPlansModal.tsx` | Modal for selecting Red Team attack targets |
| `ChatContext.tsx` | React context — chat state, run orchestration, inline run support |
| `ConfigPanelContext.tsx` | React context — settings panel open/close state |

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Hybrid persistence (in-memory + SQLite)** | Active state kept in memory for fast reads; runs, scenario results, and annotations persist to SQLite (`annotations.db`) via `run_store.py` and `annotation_store.py` (write-through cache pattern). Last 30 runs hydrated from SQLite on startup |
| **WebSocket progress** | Real-time updates without polling; scenarios report status as they complete |
| **LiteLLM abstraction** | Supports multiple LLM providers (Anthropic, OpenAI) via single interface |
| **Standalone HTML reports** | Self-contained dashboard files that can be shared without the webapp |
| **Lazy settings loading** | `Settings.__getattr__` defers env var reads until first access; `reload()` picks up runtime changes |
| **Class-based dark mode** | Tailwind `darkMode: 'class'` with localStorage persistence |
| **Inline prompts converge at executor** | Inline and file-based flows share `_run_scenarios_pipeline()` — all downstream features (parallel execution, WebSocket, grounding, export) work identically |
| **Frozen scenario collapse** | When a run starts, the scenario table collapses to a compact one-liner to save screen space while keeping context visible |
| **AI criteria suggestion** | The `/api/suggest-criteria` endpoint uses the configured LLM to auto-generate judge criteria from prompt text, reducing manual effort in inline mode |
| **Modal-based prompt composition** | Replaced inline page sections with modal overlays (`PromptComposerModal`) for a cleaner layout and focused editing experience |
| **Agent templates** | 23 pre-built templates from the Q4 widget library, organized into 4 categories, accelerate test creation for common agent workflows |
| **Test plans (drop-a-CSV)** | Pre-built CSV test plans served via `/api/test-plans` with dynamic directory scanning — add a CSV to the directory and it appears in the picker |
| **Chart.js for HTML viewer** | Widget renderer uses Chart.js instead of Highcharts CDN, which was blocked by corporate firewalls in standalone HTML reports |

## Data Flow

### Test Run Lifecycle

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (React)
    participant API as FastAPI Backend
    participant TE as Test Executor
    participant TM as Token Manager
    participant QA as QAgent Adapter
    participant Judge as LLM Judge
    participant GE as Grounded Evaluator
    participant WS as WebSocket
    participant HV as HTML Viewer

    alt File-based flow
        User->>FE: Upload scenario file (YAML/CSV)
        FE->>API: POST /api/scenarios/upload
        API->>API: Validate & store
        API-->>FE: File metadata + scenario preview
        User->>FE: Configure settings & select scenarios
        User->>FE: Click play button
        FE->>API: POST /api/runs/start
    else Inline prompt flow
        User->>FE: Write prompts + criteria in editor
        opt AI Suggest
            FE->>API: POST /api/suggest-criteria
            API->>API: Generate criteria via LLM
            API-->>FE: Suggested criteria list
        end
        User->>FE: Configure settings
        User->>FE: Click play button
        FE->>API: POST /api/runs/start-inline
    end

    API->>API: Create TestRun (PENDING)
    API-->>FE: run_id
    API->>TE: Spawn background task

    FE->>WS: Connect /ws/runs/{run_id}

    TE->>TE: Load/receive scenarios
    TE->>TE: Set environment variables
    TE->>TM: Fetch Q4 auth token (Playwright)
    TM-->>TE: ACCESS_TOKEN

    TE->>WS: Broadcast run_started
    WS-->>FE: run_started event

    loop Each Scenario (parallel workers)
        TE->>WS: Broadcast scenario_started
        WS-->>FE: scenario_started event

        TE->>QA: Execute conversation
        QA->>QA: Create chat / Add message
        Note over QA: On 401 → refresh token → retry

        QA-->>TE: Parsed response (OpenAI format)

        TE->>Judge: Evaluate response vs criteria
        Judge-->>TE: PASS / FAIL / NEEDS_REVIEW

        opt Ground Truth Provided
            TE->>GE: Extract & verify claims
            GE-->>TE: GroundingResult (per-claim verdicts)
        end

        TE->>TE: Log to JSONL
        TE->>WS: Broadcast scenario_completed
        WS-->>FE: scenario_completed event
    end

    TE->>HV: Generate HTML report from JSONL
    HV-->>TE: Self-contained HTML dashboard
    TE->>TE: Store HTML in TestRun
    TE->>WS: Broadcast run_completed
    WS-->>FE: run_completed event

    User->>FE: View Results → Run Detail page
    User->>FE: Export (HTML, CSV, PDF)
```

### File Attachment & EDS Upload Flow

```mermaid
sequenceDiagram
    participant User
    participant FE as Frontend
    participant API as Backend API
    participant TE as Test Executor
    participant EDS as EDS Client
    participant S3 as AWS S3
    participant GQL as EDS GraphQL

    User->>FE: Upload document (PDF/DOCX/XLSX)
    FE->>API: POST /api/attachments/upload
    API->>API: Store file in webapp_data/uploads/
    API-->>FE: attachment_id + metadata

    Note over User,FE: Later, during test execution...

    TE->>TE: Inject attachment path into scenario_def
    TE->>EDS: Process file attachment

    EDS->>GQL: CreateUploadUrl (original file)
    GQL-->>EDS: S3 presigned URL
    EDS->>S3: PUT original file binary
    S3-->>EDS: 200 OK

    EDS->>GQL: parseDocument (extract text)
    GQL-->>EDS: Parsed text content

    EDS->>GQL: CreateUploadUrl (parsed text)
    GQL-->>EDS: S3 presigned URL
    EDS->>S3: PUT parsed text
    S3-->>EDS: 200 OK

    EDS-->>TE: {originalFileS3Id, parsedFileS3Id}
    TE->>TE: Attach S3 IDs to QAgent message
```

### QAgent Interaction Flow

```mermaid
graph TB
    subgraph Execution["Scenario Execution"]
        SR["Scenario Runner"]
    end

    subgraph Adapter["QAgent Adapter"]
        direction TB
        A1["call(input)"]
        A2{"New chat or<br/>continuation?"}
        A3["_create_chat()<br/>POST /chats"]
        A4["_add_message()<br/>POST /chats/{id}/messages"]
        A5["QAgentResponseParser<br/>→ OpenAI format"]
        A6{"401<br/>Unauthorized?"}
        A7["token_refresh_fn()"]
    end

    subgraph QAgent["QAgent API"]
        Q1["POST /chats"]
        Q2["POST /chats/{id}/messages"]
    end

    subgraph Parser["Response Processing"]
        P1["Extract assistant message"]
        P2["Extract tool calls<br/>from metadata.toolCallHistory"]
        P3["Format tool responses"]
        P4["Return message list"]
    end

    SR --> A1
    A1 --> A2
    A2 -->|"First turn"| A3
    A2 -->|"Multi-turn"| A4
    A3 --> Q1
    A4 --> Q2

    Q1 --> A6
    Q2 --> A6
    A6 -->|"Yes"| A7
    A7 -->|"Retry"| A3
    A7 -->|"Retry"| A4
    A6 -->|"No (200)"| A5

    A5 --> P1
    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> SR

    style Execution fill:#1e3a5f,stroke:#4a9eff,color:#fff
    style Adapter fill:#2d1f3d,stroke:#9b59b6,color:#fff
    style QAgent fill:#3d2d1f,stroke:#e67e22,color:#fff
    style Parser fill:#1a3a2a,stroke:#2ecc71,color:#fff
```

### LLM Judge Evaluation Pipeline

```mermaid
graph LR
    subgraph Input["Evaluation Input"]
        SD["Scenario Definition<br/>description + criteria"]
        CR["Conversation Record<br/>user queries + agent responses"]
        TC["Tool Call History<br/>actual calls made"]
        GT["Ground Truth<br/>(optional)"]
    end

    subgraph Judge["LLM Judge"]
        JP["Judge Prompt<br/>System instructions +<br/>faithfulness rules"]
        JE["Judge Execution<br/>(multi-turn capable)"]
        JT{"Tool Decision"}
        CT["continue_test<br/>(ask follow-up)"]
        FT["finish_test<br/>(final verdict)"]
    end

    subgraph PostProcess["Post-Processing"]
        RN["Reasoning Normalizer<br/>(LLM-powered)"]
        TCV["Tool Checker<br/>expected vs actual"]
        GEV["Grounded Evaluator<br/>claim extraction +<br/>semantic matching"]
    end

    subgraph Output["Result"]
        V["Verdict<br/>PASS · FAIL · NEEDS_REVIEW"]
        FTY["Failure Type<br/>objective · subjective"]
        R["Formatted Reasoning<br/>bullet points"]
        GR["Grounding Result<br/>per-claim verdicts"]
    end

    SD --> JP
    CR --> JP
    JP --> JE
    JE --> JT
    JT -->|"Need more info"| CT
    CT -->|"Send follow-up"| JE
    JT -->|"Ready to judge"| FT

    FT --> V
    FT --> FTY
    FT --> RN
    RN --> R
    TC --> TCV
    TCV --> V
    GT --> GEV
    CR --> GEV
    GEV --> GR

    style Input fill:#1e3a5f,stroke:#4a9eff,color:#fff
    style Judge fill:#2d1f3d,stroke:#9b59b6,color:#fff
    style PostProcess fill:#1a3a2a,stroke:#2ecc71,color:#fff
    style Output fill:#3d2d1f,stroke:#e67e22,color:#fff
```

## Technology Stack

```mermaid
graph TB
    subgraph FrontendStack["Frontend"]
        React["React 18"]
        TS["TypeScript 5.6"]
        Vite["Vite 5"]
        TW["Tailwind CSS 3"]
        RR["React Router 6"]
        Lucide["Lucide Icons"]
    end

    subgraph BackendStack["Backend"]
        FastAPI["FastAPI"]
        Uvicorn["Uvicorn"]
        Pydantic["Pydantic 2"]
        HTTPX["HTTPX"]
        PW["Playwright"]
        Pandas["Pandas"]
        SQLite3["sqlite3"]
    end

    subgraph CoreStack["Core Engine"]
        LWS["langwatch-scenario"]
        LiteLLM["LiteLLM"]
        PyYAML["PyYAML"]
        PDFPlumber["pdfplumber"]
        DocX["python-docx"]
    end

    subgraph LLMProviders["LLM Providers"]
        Anthropic["Anthropic<br/>Haiku 4.5 · Sonnet 4.6 · Opus 4.6"]
        OpenAI["OpenAI<br/>GPT-4o Mini"]
    end

    subgraph Infra["Infrastructure"]
        SQLite["SQLite<br/>(annotations.db)"]
        WS2["WebSocket<br/>(Real-time)"]
        JSONL["JSONL Logs"]
        HTML["HTML Reports<br/>(Material Design 3)"]
    end

    style FrontendStack fill:#1e3a5f,stroke:#4a9eff,color:#fff
    style BackendStack fill:#2d1f3d,stroke:#9b59b6,color:#fff
    style CoreStack fill:#1a3a2a,stroke:#2ecc71,color:#fff
    style LLMProviders fill:#3d2d1f,stroke:#e67e22,color:#fff
    style Infra fill:#1f3d3d,stroke:#1abc9c,color:#fff
```
