# TypeScript Migration Plan - Q-Agent Test Framework

## Executive Summary

This document provides a comprehensive, step-by-step plan to migrate the Q-Agent Test Framework from Python (pytest) to TypeScript while maintaining 100% feature parity. The migration follows DRY (Don't Repeat Yourself) and KISS (Keep It Simple, Stupid) principles.

**Timeline**: 2-3 weeks (parallel to current Python implementation)
**Testing Framework**: Vitest (recommended) or Jest
**Package Manager**: npm/pnpm
**Build Tool**: TypeScript + ESM

---

## Table of Contents

1. [Current State Analysis](#current-state-analysis)
2. [Technology Stack Mapping](#technology-stack-mapping)
3. [Project Structure](#project-structure)
4. [Dependencies Mapping](#dependencies-mapping)
5. [Migration Strategy](#migration-strategy)
6. [Phase-by-Phase Implementation](#phase-by-phase-implementation)
7. [File-by-File Migration Guide](#file-by-file-migration-guide)
8. [Testing Strategy](#testing-strategy)
9. [Risk Mitigation](#risk-mitigation)
10. [Success Criteria](#success-criteria)

---

## 1. Current State Analysis

### Python Implementation Overview

**Total Lines of Code**: ~7,000+ lines
- Source code: ~1,158 lines (adapters + utils)
- Test code: ~2,898 lines (28 test files)
- Config/fixtures: ~705 lines
- Setup scripts: ~252 lines

**Key Technologies**:
- **Test Framework**: pytest (7.4.0+)
- **Scenario Framework**: langwatch-scenario (0.7.0+)
- **HTTP Client**: httpx (async)
- **Browser Automation**: Playwright (1.27.0+)
- **Environment Management**: python-dotenv
- **Async Execution**: pytest-asyncio, asyncio

**Key Features**:
- Async-first testing
- Session-scoped token caching
- Browser-based authentication
- Multi-environment support (dev/stage/prod)
- Parallel test execution
- Custom pytest markers (critical/full/ui)
- JudgeAgent monkey-patch workaround
- Tool validation utilities
- File upload testing with Playwright
- HTML/coverage reporting

---

## 2. Technology Stack Mapping

### Python → TypeScript Equivalents

| Python Component | TypeScript Equivalent | Notes |
|-----------------|----------------------|-------|
| **pytest** | **Vitest** (recommended) or Jest | Vitest is faster, better ESM support |
| **pytest-asyncio** | Native async/await | Built into Node.js/TypeScript |
| **httpx** | **axios** or **node-fetch** | axios for rich features, fetch for simplicity |
| **python-dotenv** | **dotenv** | Same API, different package |
| **Playwright (Python)** | **@playwright/test** | Official TypeScript support |
| **langwatch-scenario** | **@langwatch/scenario** | Native TypeScript support |
| **pytest.ini** | **vitest.config.ts** or **jest.config.ts** | TypeScript config |
| **requirements.txt** | **package.json** | npm dependencies |
| **setup.py** | **setup.ts** (Node.js script) | Cross-platform setup |
| **conftest.py** | **vitest.setup.ts** or **jest.setup.ts** | Global test setup |

### Why Vitest over Jest?

**Vitest Advantages**:
- ✅ Native ESM support (no transpilation overhead)
- ✅ Faster test execution (~10x faster cold start)
- ✅ Compatible with Jest API (easy migration from Jest to Vitest)
- ✅ Better TypeScript support
- ✅ Built-in coverage with c8
- ✅ Watch mode with HMR
- ✅ Smaller bundle size

**Jest Advantages**:
- ✅ Your existing Jest reporter (stratus-jest-reporter) works out-of-the-box
- ✅ More mature ecosystem
- ✅ Better community support

**Recommendation**: Start with Vitest. If you need Jest reporter immediately, use Jest.

---

## 3. Project Structure

### Proposed TypeScript Project Structure

```
q-agent-test-framework-ts/
├── src/
│   ├── adapters/
│   │   ├── QChatbotAdapter.ts          # Python: q_chatbot_adapter.py
│   │   └── index.ts
│   ├── utils/
│   │   ├── TokenFetcher.ts             # Python: token_fetcher.py
│   │   ├── LoginHelper.ts              # Python: login_helper.py
│   │   ├── FileUploadHelper.ts         # Python: file_upload_helper.py
│   │   ├── TimeoutConfig.ts            # Python: timeout_config.py
│   │   └── index.ts
│   ├── config/
│   │   ├── Settings.ts                 # Python: config/settings.py
│   │   └── index.ts
│   └── types/
│       ├── QAgent.types.ts             # Type definitions for QAgent
│       ├── TestRail.types.ts           # TestRail reporter types
│       └── index.ts
├── tests/
│   ├── setup.ts                        # Python: conftest.py (global setup)
│   ├── fixtures.ts                     # Python: conftest.py (fixtures)
│   ├── utils.ts                        # Python: conftest.py (utilities)
│   ├── scenarios/                      # Python: langwatch-scenario/
│   │   ├── contact-search.test.ts
│   │   ├── earnings-transcript.test.ts
│   │   ├── fund-search.test.ts
│   │   ├── latest-stockprice.test.ts
│   │   ├── news-headlines.test.ts
│   │   ├── schedule-meeting.test.ts
│   │   ├── top-shareholders.test.ts
│   │   └── ... (26 total scenario tests)
│   └── ui/
│       └── file-upload.test.ts         # Python: test_file_upload.py
├── testdata/
│   └── transcripts/                    # PDF files for upload tests
├── screenshots/                        # Auto-generated screenshots
├── .env.example                        # Environment template
├── .env                                # Local environment (gitignored)
├── vitest.config.ts                    # Test framework config
├── tsconfig.json                       # TypeScript config
├── package.json                        # Dependencies
├── setup.ts                            # Python: setup.py (cross-platform setup)
├── README.md                           # Updated documentation
└── .gitignore
```

**Key Differences from Python**:
- **index.ts files**: Clean exports (DRY principle)
- **types/ directory**: Centralized TypeScript type definitions
- **setup.ts**: TypeScript-based setup script (replaces setup.py and setup.sh)
- **vitest.config.ts**: Replaces pytest.ini (more powerful with TypeScript)

---

## 4. Dependencies Mapping

### Python requirements.txt → TypeScript package.json

#### Core Testing Dependencies

| Python Package | TypeScript Package | Version |
|---------------|-------------------|---------|
| `langwatch-scenario>=0.7.0` | `@langwatch/scenario` | `^0.7.0` |
| `pytest>=7.4.0` | `vitest` | `^1.0.0` |
| `pytest-asyncio>=0.21.0` | N/A (native) | - |
| `httpx>=0.25.0` | `axios` | `^1.6.0` |
| `python-dotenv>=1.0.0` | `dotenv` | `^16.3.0` |

#### Browser Automation

| Python Package | TypeScript Package | Version |
|---------------|-------------------|---------|
| `playwright>=1.27.0` | `@playwright/test` | `^1.40.0` |
| `pytest-playwright>=0.4.3` | N/A (built-in) | - |

#### Test Reporting

| Python Package | TypeScript Package | Version |
|---------------|-------------------|---------|
| `pytest-html>=3.2.0` | `@vitest/ui` | `^1.0.0` |
| `pytest-cov>=4.1.0` | `@vitest/coverage-v8` | `^1.0.0` |
| `pytest-sugar>=1.0.0` | N/A (Vitest has better default output) | - |

#### Parallel Execution

| Python Package | TypeScript Package | Version |
|---------------|-------------------|---------|
| `pytest-xdist>=3.0.0` | N/A (Vitest has built-in parallel execution) | - |
| `pytest-asyncio-concurrent` | N/A (native async) | - |

#### Development Dependencies

```json
{
  "typescript": "^5.3.0",
  "@types/node": "^20.10.0",
  "tsx": "^4.7.0",           // TypeScript execution (replaces ts-node)
  "vite": "^5.0.0"           // Build tool (required by Vitest)
}
```

### Complete package.json

```json
{
  "name": "q-agent-test-framework-ts",
  "version": "1.0.0",
  "type": "module",
  "description": "Q-Agent Test Framework - TypeScript Edition",
  "engines": {
    "node": ">=20.0.0"
  },
  "scripts": {
    "setup": "tsx setup.ts",
    "test": "vitest run",
    "test:watch": "vitest watch",
    "test:ui": "vitest --ui",
    "test:critical": "vitest run --grep='@critical'",
    "test:full": "vitest run --grep='@full'",
    "test:coverage": "vitest run --coverage",
    "test:dev": "TEST_ENV=dev vitest run",
    "test:stage": "TEST_ENV=stage vitest run",
    "test:prod": "TEST_ENV=production vitest run",
    "lint": "eslint src tests --ext .ts",
    "format": "prettier --write \"src/**/*.ts\" \"tests/**/*.ts\"",
    "typecheck": "tsc --noEmit"
  },
  "dependencies": {
    "@langwatch/scenario": "^0.7.0",
    "@playwright/test": "^1.40.0",
    "axios": "^1.6.0",
    "dotenv": "^16.3.0"
  },
  "devDependencies": {
    "@types/node": "^20.10.0",
    "@vitest/coverage-v8": "^1.0.0",
    "@vitest/ui": "^1.0.0",
    "eslint": "^8.55.0",
    "prettier": "^3.1.0",
    "tsx": "^4.7.0",
    "typescript": "^5.3.0",
    "vite": "^5.0.0",
    "vitest": "^1.0.0"
  }
}
```

---

## 5. Migration Strategy

### Approach: Parallel Development

**DO NOT** delete or modify the Python implementation. Create the TypeScript version in parallel.

```
/Desktop/
├── Q-Agent-Test-Framework/          # Original Python (keep as-is)
│   ├── src/
│   ├── tests/
│   └── ...
└── Q-Agent-Test-Framework-TS/       # New TypeScript (experiment)
    ├── src/
    ├── tests/
    └── ...
```

### Migration Phases

**Phase 1**: Foundation Setup (1-2 days)
- Initialize TypeScript project
- Configure Vitest/Jest
- Set up build tooling
- Create base configuration

**Phase 2**: Core Infrastructure (3-4 days)
- Migrate Settings configuration
- Migrate QAgent adapter
- Migrate utility classes (TokenFetcher, LoginHelper)
- Create type definitions

**Phase 3**: Test Infrastructure (2-3 days)
- Migrate conftest.py → setup.ts + fixtures.ts
- Set up global test fixtures
- Configure test markers/tags
- Implement JudgeAgent patches (if needed)

**Phase 4**: Scenario Tests Migration (4-5 days)
- Migrate all 26 scenario tests
- Validate test behavior matches Python
- Test parallel execution

**Phase 5**: UI Tests Migration (1-2 days)
- Migrate file upload test
- Test Playwright integration

**Phase 6**: Validation & Optimization (2-3 days)
- Run full test suite
- Compare results with Python
- Performance tuning
- Documentation updates

**Total Estimated Time**: 13-19 days (2-3 weeks)

---

## 6. Phase-by-Phase Implementation

### Phase 1: Foundation Setup

#### Step 1.1: Initialize TypeScript Project

```bash
# Create new directory
mkdir Q-Agent-Test-Framework-TS
cd Q-Agent-Test-Framework-TS

# Initialize npm project
npm init -y

# Install core dependencies
npm install --save @langwatch/scenario @playwright/test axios dotenv

# Install dev dependencies
npm install --save-dev \
  typescript \
  @types/node \
  vitest \
  @vitest/ui \
  @vitest/coverage-v8 \
  tsx \
  vite \
  eslint \
  prettier
```

#### Step 1.2: Create tsconfig.json

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "lib": ["ES2022"],
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "allowJs": false,
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "outDir": "./dist",
    "rootDir": "./",
    "baseUrl": ".",
    "paths": {
      "@/*": ["./src/*"],
      "@tests/*": ["./tests/*"],
      "@config/*": ["./src/config/*"]
    },
    "types": ["node", "vitest/globals"],
    "allowSyntheticDefaultImports": true
  },
  "include": ["src/**/*", "tests/**/*"],
  "exclude": ["node_modules", "dist"]
}
```

#### Step 1.3: Create vitest.config.ts

```typescript
import { defineConfig } from 'vitest/config';
import path from 'path';

export default defineConfig({
  test: {
    globals: true,
    environment: 'node',
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/**/*.test.ts'],
    exclude: ['node_modules', 'dist'],
    testTimeout: 120000, // 2 minutes (matches Python)
    hookTimeout: 30000,
    pool: 'threads',
    poolOptions: {
      threads: {
        singleThread: false,
        maxThreads: 4,
      },
    },
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'json'],
      exclude: ['node_modules/', 'tests/', 'dist/'],
    },
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
      '@tests': path.resolve(__dirname, './tests'),
      '@config': path.resolve(__dirname, './src/config'),
    },
  },
});
```

#### Step 1.4: Create .gitignore

```gitignore
# Dependencies
node_modules/
package-lock.json
pnpm-lock.yaml

# Build outputs
dist/
*.tsbuildinfo

# Environment
.env
.env.local

# Test outputs
coverage/
screenshots/
*.log

# IDE
.vscode/
.idea/
*.swp
*.swo

# OS
.DS_Store
Thumbs.db
```

---

### Phase 2: Core Infrastructure

#### Step 2.1: Migrate Settings Configuration

**File**: `src/config/Settings.ts`

```typescript
import dotenv from 'dotenv';

// Load environment variables
dotenv.config();

export class Settings {
  // Q Chatbot API Configuration
  static Q_CHATBOT_URL = process.env.Q_CHATBOT_URL || 'https://connect.dev.q4inc.com';
  static Q_CHATBOT_ORG_ID = process.env.Q_CHATBOT_ORG_ID || 'test-org-id';
  static Q_CHATBOT_USER_ID = process.env.Q_CHATBOT_USER_ID || 'test-user-id';
  static Q_CHATBOT_USER_EMAIL = process.env.Q_CHATBOT_USER_EMAIL || 'test@example.com';
  static Q_CHATBOT_AUTH_TOKEN = process.env.Q_CHATBOT_AUTH_TOKEN || 'test-token';

  // LLM API Keys
  static ANTHROPIC_API_KEY = process.env.ANTHROPIC_API_KEY || '';
  static OPENAI_API_KEY = process.env.OPENAI_API_KEY || '';
  static GOOGLE_API_KEY = process.env.GOOGLE_API_KEY || '';
  static GEMINI_API_KEY = process.env.GEMINI_API_KEY || '';

  // Scenario Framework Configuration
  static get SCENARIO_CACHE_KEY(): string | null {
    const key = process.env.SCENARIO_CACHE_KEY;
    return key && key.trim() !== '' ? key : null;
  }

  static SCENARIO_DEBUG = process.env.SCENARIO_DEBUG?.toLowerCase() === 'true';
  static SCENARIO_MODEL = process.env.SCENARIO_MODEL || 'claude-3-7-sonnet-20250219';

  // Test Organization Metadata
  static TEST_ORG_NAME = process.env.TEST_ORG_NAME || 'Test Organization';
  static TEST_SYMBOL = process.env.TEST_SYMBOL || 'TEST';
  static TEST_EXCHANGE = process.env.TEST_EXCHANGE || 'XNAS';
  static TEST_Q4_SECURITY_ID = process.env.TEST_Q4_SECURITY_ID || 'test-security-id';

  // Q Chatbot Version
  static get Q_CHATBOT_VERSION(): string | null {
    const version = process.env.Q_CHATBOT_VERSION;
    return version && version.trim() !== '' ? version.trim() : null;
  }

  // Q Chatbot Streaming
  static get Q_CHATBOT_STREAM(): boolean {
    const stream = process.env.Q_CHATBOT_STREAM || 'false';
    return ['true', '1', 'yes'].includes(stream.toLowerCase());
  }

  static validate(): void {
    const apiKeys = [
      this.ANTHROPIC_API_KEY,
      this.OPENAI_API_KEY,
      this.GOOGLE_API_KEY,
      this.GEMINI_API_KEY,
    ];

    if (!apiKeys.some((key) => key !== '')) {
      throw new Error(
        'At least one LLM API key is required. Supported providers:\n' +
          '  - ANTHROPIC_API_KEY (Claude)\n' +
          '  - OPENAI_API_KEY (GPT)\n' +
          '  - GOOGLE_API_KEY or GEMINI_API_KEY (Gemini)'
      );
    }

    if (!this.Q_CHATBOT_URL) {
      throw new Error('Q_CHATBOT_URL is required');
    }
  }
}
```

**File**: `src/config/index.ts` (DRY principle - clean exports)

```typescript
export { Settings } from './Settings';
```

#### Step 2.2: Create Type Definitions

**File**: `src/types/QAgent.types.ts`

```typescript
import type { AgentAdapter, AgentInput, AgentReturnTypes } from '@langwatch/scenario';

export interface QAgentConfig {
  baseUrl?: string;
  organizationId?: string;
  userId?: string;
  userEmail?: string;
  authToken?: string;
  organizationMetadata?: OrganizationMetadata;
  version?: string | null;
  chatId?: string;
  userMetadata?: UserMetadata;
  thinkingSteps?: boolean;
  stream?: boolean;
}

export interface OrganizationMetadata {
  organizationName: string;
  q4SecurityId: string;
  symbol: string;
  exchange: string;
}

export interface UserMetadata {
  timezone: string;
}

export interface MessageContent {
  id: string;
  content: string;
  files: any[];
  role: 'user' | 'ai' | 'assistant' | 'tool';
  toolCalls?: ToolCall[];
  type: string;
  metadata?: {
    origin: string;
    toolCallHistory?: ToolCallHistoryEntry[];
  };
}

export interface ToolCall {
  id: string;
  type: string;
  function: {
    name: string;
    arguments: string;
  };
}

export interface ToolCallHistoryEntry {
  role: 'ai' | 'tool';
  toolCalls?: ToolCall[];
  toolCallId?: string;
  content?: string;
}

export interface ToolResponse {
  role: 'tool';
  tool_call_id: string;
  content: string;
}

export interface AssistantMessage {
  role: 'assistant';
  content: string;
  tool_calls?: ToolCall[];
}

export interface APIResponse {
  success?: boolean;
  error?: string;
  data?: {
    messages: MessageContent[];
  };
  messages?: MessageContent[];
}

export type AgentResponse = AssistantMessage | [AssistantMessage, ...ToolResponse[]];
```

**File**: `src/types/index.ts`

```typescript
export * from './QAgent.types';
```

#### Step 2.3: Migrate QAgent Adapter

**File**: `src/adapters/QChatbotAdapter.ts`

```typescript
import axios, { type AxiosInstance } from 'axios';
import { v4 as uuidv4 } from 'uuid';
import type { AgentInput, AgentReturnTypes } from '@langwatch/scenario';
import { Settings } from '@/config/Settings';
import type {
  QAgentConfig,
  OrganizationMetadata,
  UserMetadata,
  MessageContent,
  ToolCall,
  ToolCallHistoryEntry,
  ToolResponse,
  AssistantMessage,
  APIResponse,
  AgentResponse,
} from '@/types';

export class QAgent {
  private baseUrl: string;
  private organizationId: string;
  private userId: string;
  private userEmail: string;
  private authToken: string;
  private version: string | null;
  private chatId: string;
  private thinkingSteps: boolean;
  private stream: boolean;
  private organizationMetadata: OrganizationMetadata;
  private userMetadata: UserMetadata;
  private client: AxiosInstance;
  private messageHistory: Array<{ role: string; content: string }> = [];

  constructor(config: QAgentConfig = {}) {
    this.baseUrl = config.baseUrl || Settings.Q_CHATBOT_URL;
    this.organizationId = config.organizationId || Settings.Q_CHATBOT_ORG_ID;
    this.userId = config.userId || Settings.Q_CHATBOT_USER_ID;
    this.userEmail = config.userEmail || Settings.Q_CHATBOT_USER_EMAIL;
    this.authToken = config.authToken || Settings.Q_CHATBOT_AUTH_TOKEN;
    this.version = config.version !== undefined ? config.version : Settings.Q_CHATBOT_VERSION;
    this.chatId = config.chatId || uuidv4();
    this.thinkingSteps = config.thinkingSteps ?? true;
    this.stream = config.stream ?? Settings.Q_CHATBOT_STREAM;

    this.organizationMetadata = config.organizationMetadata || {
      organizationName: Settings.TEST_ORG_NAME,
      q4SecurityId: Settings.TEST_Q4_SECURITY_ID,
      symbol: Settings.TEST_SYMBOL,
      exchange: Settings.TEST_EXCHANGE,
    };

    this.userMetadata = config.userMetadata || { timezone: 'America/Winnipeg' };

    this.client = axios.create({
      timeout: 120000, // 2 minutes
      headers: this._buildHeaders(),
    });
  }

  private _buildHeaders(): Record<string, string> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'Accept': 'application/json, text/plain, */*',
    };

    if (this.authToken) {
      headers['Authorization'] = this.authToken.startsWith('Bearer ')
        ? this.authToken
        : `Bearer ${this.authToken}`;
    }

    if (this.organizationId) {
      headers['x-q4-organization'] = this.organizationId;
    }
    if (this.userId) {
      headers['x-q4-user'] = this.userId;
    }
    if (this.userEmail) {
      headers['x-q4-email'] = this.userEmail;
    }

    return headers;
  }

  private _generateMessageId(message: string): string {
    return `THREAD#${this.chatId}#MESSAGE#$${message}`;
  }

  private _buildUserMessage(message: string): MessageContent {
    return {
      id: this._generateMessageId(message),
      content: message,
      files: [],
      role: 'user',
      toolCalls: [],
      type: 'text',
      metadata: {
        origin: 'chat',
      },
    };
  }

  private _buildBasePayload(message: string, includeChatId: boolean = false): any {
    const payload: any = {
      messages: [this._buildUserMessage(message)],
      thinkingSteps: this.thinkingSteps,
      organizationMetadata: this.organizationMetadata,
      userMetadata: this.userMetadata,
      stream: this.stream,
    };

    if (includeChatId) {
      payload.id = this.chatId;
    }

    if (this.version) {
      payload.version = this.version;
    }

    return payload;
  }

  async call(input: AgentInput): Promise<AgentReturnTypes> {
    try {
      const lastUserMessage = input.last_new_user_message_str();
      console.log(`Sending message to Q Chatbot: ${lastUserMessage.slice(0, 100)}...`);

      const isNewChat = this.messageHistory.length === 0;
      const response = isNewChat
        ? await this._createChat(lastUserMessage)
        : await this._addMessage(lastUserMessage);

      const aiResponse = this._extractAIResponse(response);

      // Extract content for logging
      const aiContent = Array.isArray(aiResponse)
        ? aiResponse[0]?.content || ''
        : aiResponse.content || '';

      // Store message history
      this.messageHistory.push({ role: 'user', content: lastUserMessage });
      this.messageHistory.push({ role: 'ai', content: aiContent });

      console.log(`Received response from Q Chatbot: ${aiContent.slice(0, 100)}...`);

      return aiResponse;
    } catch (error: any) {
      const errorMsg = error.response
        ? `HTTP error ${error.response.status}: ${JSON.stringify(error.response.data)}`
        : `Unexpected error: ${error.message}`;
      console.error(errorMsg);
      return `Error communicating with Q Chatbot: ${errorMsg}`;
    }
  }

  private async _createChat(message: string): Promise<APIResponse> {
    const url = `${this.baseUrl}/chats`;
    const payload = this._buildBasePayload(message, true);
    const response = await this.client.post(url, payload);
    return response.data;
  }

  private async _addMessage(message: string): Promise<APIResponse> {
    const url = `${this.baseUrl}/chats/${this.chatId}/messages`;
    const payload = this._buildBasePayload(message, false);
    const response = await this.client.post(url, payload);
    return response.data;
  }

  private _extractToolCallsFromHistory(
    toolCallHistory: ToolCallHistoryEntry[]
  ): [ToolCall[], ToolResponse[]] {
    const toolCalls: ToolCall[] = [];
    const toolResponses: ToolResponse[] = [];

    for (const entry of toolCallHistory) {
      if (entry.role === 'ai' && entry.toolCalls) {
        for (const tc of entry.toolCalls) {
          if (tc.id && tc.function?.name) {
            toolCalls.push(tc);
          }
        }
      } else if (entry.role === 'tool' && entry.toolCallId && entry.content !== undefined) {
        toolResponses.push({
          role: 'tool',
          tool_call_id: entry.toolCallId,
          content: String(entry.content),
        });
      }
    }

    return [toolCalls, toolResponses];
  }

  private _extractAIResponse(apiResponse: APIResponse): AgentResponse {
    try {
      const data = apiResponse.data || apiResponse;
      const messages = data.messages || (Array.isArray(data) ? data : []);

      // Find last AI message
      for (let i = messages.length - 1; i >= 0; i--) {
        const message = messages[i];
        if (message.role === 'ai') {
          const content = message.content || '';
          const metadata = message.metadata || {};
          const toolCallHistory = metadata.toolCallHistory || [];

          let toolCalls: ToolCall[] = [];
          let toolResponses: ToolResponse[] = [];

          if (toolCallHistory.length > 0) {
            [toolCalls, toolResponses] = this._extractToolCallsFromHistory(toolCallHistory);
          }

          const assistantMessage: AssistantMessage = {
            role: 'assistant',
            content: content || 'No content in AI response',
          };

          if (toolCalls.length > 0) {
            assistantMessage.tool_calls = toolCalls;
          }

          if (toolCalls.length > 0 && toolResponses.length > 0) {
            return [assistantMessage, ...toolResponses];
          }

          return assistantMessage;
        }
      }

      return {
        role: 'assistant',
        content: 'No AI response found in API response',
      };
    } catch (error: any) {
      console.error(`Error extracting response: ${error.message}`);
      return {
        role: 'assistant',
        content: `Error extracting response: ${error.message}`,
      };
    }
  }

  getChatId(): string {
    return this.chatId;
  }
}
```

**File**: `src/adapters/index.ts`

```typescript
export { QAgent } from './QChatbotAdapter';
```

---

### Phase 3: Test Infrastructure

#### Step 3.1: Create Test Setup (conftest.py equivalent)

**File**: `tests/setup.ts`

```typescript
import { beforeAll, beforeEach, afterAll } from 'vitest';
import { Settings } from '@/config/Settings';
import * as scenario from '@langwatch/scenario';

// Session-scoped token cache (equivalent to Python's session fixture)
let sessionToken: string | null = null;

// Configure Scenario framework
beforeAll(() => {
  // Validate settings
  Settings.validate();

  // Set API keys in environment (for litellm)
  if (Settings.ANTHROPIC_API_KEY) {
    process.env.ANTHROPIC_API_KEY = Settings.ANTHROPIC_API_KEY;
  }
  if (Settings.OPENAI_API_KEY) {
    process.env.OPENAI_API_KEY = Settings.OPENAI_API_KEY;
  }
  if (Settings.GOOGLE_API_KEY) {
    process.env.GOOGLE_API_KEY = Settings.GOOGLE_API_KEY;
  }

  // Configure Scenario
  scenario.configure({
    default_model: Settings.SCENARIO_MODEL,
    cache_key: Settings.SCENARIO_CACHE_KEY,
    debug: Settings.SCENARIO_DEBUG,
    verbose: true,
  });

  console.log('Test suite initialized');
});

// Cleanup after all tests
afterAll(() => {
  console.log('Test suite completed');
});
```

**File**: `tests/utils.ts` (Test utilities from conftest.py)

```typescript
import type { State } from '@langwatch/scenario';

/**
 * Check if search_contacts tool was called
 */
export function checkSearchContactsTool(state: State): void {
  if (!state.has_tool_call('search_contacts')) {
    throw new Error(
      'Expected search_contacts tool to be called, but it was not. ' +
        `Tools called: ${JSON.stringify(state.get_tool_names())}`
    );
  }
  console.log('✓ search_contacts tool was called');
}

/**
 * Check if search_securities tool was called
 */
export function checkSearchSecuritiesTool(state: State): void {
  if (!state.has_tool_call('search_securities')) {
    throw new Error(
      'Expected search_securities tool to be called, but it was not. ' +
        `Tools called: ${JSON.stringify(state.get_tool_names())}`
    );
  }
  console.log('✓ search_securities tool was called');
}

// Add more tool checkers as needed...
```

---

### Phase 4: Scenario Tests Migration

#### Example Migration: test_contact_search.py → contact-search.test.ts

**Python Version** (tests/langwatch-scenario/test_contact_search.py):

```python
@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.full
async def test_employee_info_abhishek_bhalla_vanguard():
    """Q-Agent can search for and provide information about Abhishek Bhalla"""
    result = await scenario.run(
        name="Contact Information - Abhishek Bhalla at Vanguard",
        description="User is an institutional investor...",
        script=[
            scenario.user("Does Abhishek Bhalla work at The Vanguard Group..."),
            scenario.agent(),
            scenario.judge(),
            check_search_contacts_tool,
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=["Q-Agent must provide Abhishek Bhalla's position..."]
            ),
        ],
        max_turns=2,
    )
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning}"
```

**TypeScript Version** (tests/scenarios/contact-search.test.ts):

```typescript
import { describe, test, expect } from 'vitest';
import * as scenario from '@langwatch/scenario';
import { QAgent } from '@/adapters';
import { Settings } from '@/config';
import { checkSearchContactsTool } from '@tests/utils';

// Configure Scenario (if not done globally)
scenario.configure({
  default_model: Settings.SCENARIO_MODEL,
  cache_key: Settings.SCENARIO_CACHE_KEY,
  debug: Settings.SCENARIO_DEBUG,
  verbose: true,
});

describe('Contact Search Scenarios', () => {
  test('Q-Agent can search for Abhishek Bhalla at Vanguard', async () => {
    const result = await scenario.run({
      name: 'Contact Information - Abhishek Bhalla at Vanguard',
      description:
        'User is an institutional investor relations analyst at a large asset management firm...',
      cache_key: Settings.SCENARIO_CACHE_KEY,
      set_id: 'q-chatbot-e2e-scenarios',
      script: [
        scenario.user('Does Abhishek Bhalla work at The Vanguard Group, Inc., and if so, what is his position?'),
        scenario.agent(),
        scenario.judge(),
        checkSearchContactsTool,
        scenario.succeed(),
      ],
      agents: [
        new QAgent(),
        scenario.UserSimulatorAgent(),
        scenario.JudgeAgent({
          criteria: ["Q-Agent must provide Abhishek Bhalla's position at The Vanguard Group, Inc"],
        }),
      ],
      max_turns: 2,
    });

    expect(result.success).toBe(true);
    if (!result.success) {
      console.error(`Scenario failed. Reasoning: ${result.reasoning || 'Unknown error'}`);
    }
  }, { timeout: 120000 }); // 2 minute timeout
});
```

**Key Differences**:
- `@pytest.mark` → Vitest tags via `describe()` grouping or test names
- `async def test_*` → `test('description', async () => {})`
- `assert result.success, f"..."` → `expect(result.success).toBe(true)`
- Python dict → TypeScript object `{}`
- `check_search_contacts_tool` → `checkSearchContactsTool` (camelCase)

---

## 7. File-by-File Migration Guide

### Complete Migration Checklist

#### Configuration Files

- [ ] `config/settings.py` → `src/config/Settings.ts` ✅ (Phase 2)
- [ ] `.env.example` → Copy as-is
- [ ] `pytest.ini` → `vitest.config.ts` ✅ (Phase 1)
- [ ] `requirements.txt` → `package.json` ✅ (Phase 1)
- [ ] `tsconfig.json` → Create new ✅ (Phase 1)

#### Source Code (src/)

- [ ] `src/adapters/q_chatbot_adapter.py` → `src/adapters/QChatbotAdapter.ts` ✅ (Phase 2)
- [ ] `src/utils/token_fetcher.py` → `src/utils/TokenFetcher.ts` (Phase 2)
- [ ] `src/utils/login_helper.py` → `src/utils/LoginHelper.ts` (Phase 2)
- [ ] `src/utils/file_upload_helper.py` → `src/utils/FileUploadHelper.ts` (Phase 2)
- [ ] `src/utils/timeout_config.py` → `src/utils/TimeoutConfig.ts` (Phase 2)

#### Test Infrastructure (tests/)

- [ ] `tests/conftest.py` → `tests/setup.ts` + `tests/utils.ts` (Phase 3)

#### Scenario Tests (tests/scenarios/)

All 26 scenario tests follow the same pattern. Here's the complete list:

1. [ ] `test_contact_search.py` → `contact-search.test.ts`
2. [ ] `test_contact_download_engagement_aggregate.py` → `contact-download-engagement-aggregate.test.ts`
3. [ ] `test_contact_email_and_page_views_engagement.py` → `contact-email-and-page-views-engagement.test.ts`
4. [ ] `test_delete_latest_activity.py` → `delete-latest-activity.test.ts`
5. [ ] `test_earnings_transcript.py` → `earnings-transcript.test.ts`
6. [ ] `test_earnings_workflow.py` → `earnings-workflow.test.ts`
7. [ ] `test_engagement_metrics_2025.py` → `engagement-metrics-2025.test.ts`
8. [ ] `test_engagement_quarter_comparison.py` → `engagement-quarter-comparison.test.ts`
9. [ ] `test_eventengagement_metrics.py` → `eventengagement-metrics.test.ts`
10. [ ] `test_fund_ownership_aggregate.py` → `fund-ownership-aggregate.test.ts`
11. [ ] `test_fund_purchasing_power.py` → `fund-purchasing-power.test.ts`
12. [ ] `test_fund_search.py` → `fund-search.test.ts`
13. [ ] `test_get_activities_list.py` → `get-activities-list.test.ts`
14. [ ] `test_institution_contacts.py` → `institution-contacts.test.ts`
15. [ ] `test_latest_stockprice.py` → `latest-stockprice.test.ts`
16. [ ] `test_news_details.py` → `news-details.test.ts`
17. [ ] `test_news_headlines.py` → `news-headlines.test.ts`
18. [ ] `test_peers.py` → `peers.test.ts`
19. [ ] `test_schedule_meeting_complex.py` → `schedule-meeting-complex.test.ts`
20. [ ] `test_schedule_meeting_simple.py` → `schedule-meeting-simple.test.ts`
21. [ ] `test_top_shareholders.py` → `top-shareholders.test.ts`
22. [ ] `test_vanguard_msft_holdings.py` → `vanguard-msft-holdings.test.ts`
23. [ ] `test_web_downloads_aggregate.py` → `web-downloads-aggregate.test.ts`
24. [ ] `test_web_page_views_aggregate.py` → `web-page-views-aggregate.test.ts`

#### UI Tests (tests/ui/)

- [ ] `test_file_upload.py` → `file-upload.test.ts` (Phase 5)

#### Setup Scripts

- [ ] `setup.py` + `setup.sh` → `setup.ts` (Phase 1)

---

## 8. Testing Strategy

### Test Markers/Tags Migration

**Python pytest markers** → **TypeScript Vitest**:

```python
# Python
@pytest.mark.critical
@pytest.mark.full
@pytest.mark.ui
async def test_something():
    pass
```

```typescript
// TypeScript - Option 1: Use describe blocks
describe('Critical Tests', () => {
  test('something', async () => {
    // test
  });
});

// TypeScript - Option 2: Use test names with tags
test('[critical][full] something', async () => {
  // test
});
```

**Running specific test groups**:

```bash
# Python
pytest -m critical
pytest -m full
pytest -m ui

# TypeScript
npm run test:critical  # vitest run --grep='@critical'
npm run test:full      # vitest run --grep='@full'
npm run test -- --grep='ui'
```

### Parallel Execution

**Python** (`pytest-xdist`):
```bash
pytest -n auto
```

**TypeScript** (Vitest - built-in):
```bash
vitest run  # Parallel by default!
```

Configure in `vitest.config.ts`:
```typescript
poolOptions: {
  threads: {
    maxThreads: 4,  // Control parallelism
  }
}
```

---

## 9. Risk Mitigation

### Potential Issues and Solutions

| Risk | Mitigation Strategy |
|------|-------------------|
| **LangWatch Scenario API differences** | Check TypeScript docs, test early in Phase 2 |
| **Async behavior differences** | Node.js native async is more predictable than Python asyncio |
| **Playwright API differences** | TypeScript Playwright is official, well-documented |
| **Type safety issues** | Start with strict TypeScript, add `any` only when necessary |
| **Environment variable loading** | Use `dotenv` same as Python |
| **JudgeAgent monkey-patch** | Check if TypeScript version has the bug fixed |
| **Test result differences** | Run both Python and TypeScript in parallel, compare |
| **Missing Python stdlib features** | Use `lodash` or similar for utilities |

### Validation Checklist

Before declaring migration complete:

- [ ] All 26 scenario tests pass in TypeScript
- [ ] UI test (file upload) passes
- [ ] Test results match Python implementation (or explain differences)
- [ ] Token fetching works across all environments (dev/stage/prod)
- [ ] Parallel execution works correctly
- [ ] Coverage reporting works
- [ ] HTML report generation works
- [ ] CLI flags work (--dev, --stage, --prod)
- [ ] Documentation is updated

---

## 10. Success Criteria

### Definition of Done

The TypeScript migration is complete when:

1. ✅ **All tests pass**: 28 tests (26 scenarios + 1 UI test) pass successfully
2. ✅ **Feature parity**: All Python features work in TypeScript
3. ✅ **Performance**: TypeScript tests run as fast or faster than Python
4. ✅ **Maintainability**: Code follows DRY/KISS principles
5. ✅ **Documentation**: README and setup instructions updated
6. ✅ **CI/CD**: Tests can run in CI environment (if applicable)
7. ✅ **Team approval**: Code reviewed and approved

### Next Steps After Migration

1. **TestRail Integration**: Add Jest/Vitest reporter (your stratus-jest-reporter or custom)
2. **Deprecate Python**: Archive Python implementation after successful TypeScript validation
3. **Team Training**: Train team on TypeScript testing best practices
4. **CI/CD Setup**: Configure GitHub Actions or similar for automated testing

---

## Appendix: Quick Reference

### Common Python → TypeScript Patterns

| Python | TypeScript |
|--------|-----------|
| `async def foo():` | `async function foo()` or `async () => {}` |
| `await foo()` | `await foo()` (same) |
| `f"Hello {name}"` | `` `Hello ${name}` `` (template literals) |
| `dict = {"key": "value"}` | `obj = { key: "value" }` |
| `list = [1, 2, 3]` | `arr = [1, 2, 3]` (same) |
| `for item in items:` | `for (const item of items) {}` |
| `if x is None:` | `if (x === null || x === undefined)` |
| `try/except` | `try/catch` |
| `raise Exception("msg")` | `throw new Error("msg")` |
| `logger.info(f"msg {x}")` | `` console.log(`msg ${x}`) `` |
| `isinstance(x, str)` | `typeof x === "string"` |
| `len(items)` | `items.length` |
| `str.strip()` | `str.trim()` |
| `str.lower()` | `str.toLowerCase()` |
| `json.dumps(obj)` | `JSON.stringify(obj)` |
| `json.loads(str)` | `JSON.parse(str)` |

### Useful TypeScript Libraries

- **HTTP Client**: `axios` (like requests/httpx)
- **Testing**: `vitest` (like pytest)
- **Assertion**: `expect` from Vitest (like pytest assert)
- **Mock/Spy**: `vi.fn()` from Vitest (like pytest mock)
- **Date/Time**: `date-fns` (like Python datetime)
- **Lodash**: `lodash` (like Python itertools/functools)
- **UUID**: `uuid` (like Python uuid)
- **Path**: `path` (like Python pathlib)
- **File System**: `fs/promises` (like Python open/Path)

---

## Contact & Support

For questions or issues during migration:
- Check TypeScript documentation: https://www.typescriptlang.org/docs/
- LangWatch Scenario TS docs: https://scenario.langwatch.ai/
- Vitest docs: https://vitest.dev/
- Playwright TypeScript: https://playwright.dev/docs/intro

**Good luck with the migration!** 🚀
