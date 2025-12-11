# JavaScript Migration Plan - Q-Agent Test Framework

## Executive Summary

This document provides a comprehensive, step-by-step plan to migrate the Q-Agent Test Framework from Python (pytest) to **JavaScript (ESM)** while maintaining 100% feature parity. The migration follows DRY (Don't Repeat Yourself) and KISS (Keep It Simple, Stupid) principles.

**JavaScript Benefits over TypeScript**:
- ✅ No compilation step (faster development)
- ✅ Simpler setup (no tsconfig.json complexity)
- ✅ No type definitions needed
- ✅ Faster iteration (write and run immediately)
- ✅ Still modern (ES modules, async/await, etc.)

**Timeline**: 1.5-2.5 weeks (faster than TypeScript!)
**Testing Framework**: Vitest (recommended) or Jest
**Package Manager**: npm/pnpm
**Module System**: ESM (ES Modules)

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
9. [Success Criteria](#success-criteria)

---

## 1. Current State Analysis

### Python Implementation Overview

**Total Lines of Code**: ~7,000+ lines
- Source code: ~1,158 lines (adapters + utils)
- Test code: ~2,898 lines (28 test files)
- Config/fixtures: ~705 lines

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
- Tool validation utilities
- File upload testing with Playwright
- HTML/coverage reporting

---

## 2. Technology Stack Mapping

### Python → JavaScript Equivalents

| Python Component | JavaScript Equivalent | Notes |
|-----------------|----------------------|-------|
| **pytest** | **Vitest** (recommended) or Jest | Vitest is faster, better ESM support |
| **pytest-asyncio** | Native async/await | Built into Node.js |
| **httpx** | **axios** or **node-fetch** | axios for rich features |
| **python-dotenv** | **dotenv** | Same API |
| **Playwright (Python)** | **@playwright/test** | Official JS support |
| **langwatch-scenario** | **@langwatch/scenario** | Native JS support |
| **pytest.ini** | **vitest.config.js** or **jest.config.js** | JavaScript config |
| **requirements.txt** | **package.json** | npm dependencies |
| **setup.py** | **setup.js** (Node.js script) | Cross-platform setup |
| **conftest.py** | **vitest.setup.js** or **jest.setup.js** | Global test setup |

### Why Vitest over Jest?

**Vitest Advantages**:
- ✅ Native ESM support (no transpilation overhead)
- ✅ Faster test execution (~10x faster cold start)
- ✅ Compatible with Jest API (easy migration)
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

### Proposed JavaScript Project Structure

```
q-agent-test-framework-js/
├── src/
│   ├── adapters/
│   │   ├── QChatbotAdapter.js          # Python: q_chatbot_adapter.py
│   │   └── index.js
│   ├── utils/
│   │   ├── TokenFetcher.js             # Python: token_fetcher.py
│   │   ├── LoginHelper.js              # Python: login_helper.py
│   │   ├── FileUploadHelper.js         # Python: file_upload_helper.py
│   │   ├── TimeoutConfig.js            # Python: timeout_config.py
│   │   └── index.js
│   ├── config/
│   │   ├── Settings.js                 # Python: config/settings.py
│   │   └── index.js
│   └── index.js
├── tests/
│   ├── setup.js                        # Python: conftest.py (global setup)
│   ├── fixtures.js                     # Python: conftest.py (fixtures)
│   ├── utils.js                        # Python: conftest.py (utilities)
│   ├── scenarios/                      # Python: langwatch-scenario/
│   │   ├── contact-search.test.js
│   │   ├── earnings-transcript.test.js
│   │   ├── fund-search.test.js
│   │   ├── latest-stockprice.test.js
│   │   ├── news-headlines.test.js
│   │   ├── schedule-meeting.test.js
│   │   ├── top-shareholders.test.js
│   │   └── ... (26 total scenario tests)
│   └── ui/
│       └── file-upload.test.js         # Python: test_file_upload.py
├── testdata/
│   └── transcripts/                    # PDF files for upload tests
├── screenshots/                        # Auto-generated screenshots
├── .env.example                        # Environment template
├── .env                                # Local environment (gitignored)
├── vitest.config.js                    # Test framework config
├── package.json                        # Dependencies + ESM config
├── setup.js                            # Python: setup.py (cross-platform setup)
├── README.md                           # Updated documentation
└── .gitignore
```

**Key Points**:
- **`.js` files only** - No TypeScript, no compilation
- **ESM modules** - `import/export` instead of `require`
- **index.js files**: Clean exports (DRY principle)
- **setup.js**: JavaScript-based setup script (replaces setup.py)
- **vitest.config.js**: Replaces pytest.ini

---

## 4. Dependencies Mapping

### Complete package.json

```json
{
  "name": "q-agent-test-framework-js",
  "version": "1.0.0",
  "type": "module",
  "description": "Q-Agent Test Framework - JavaScript Edition",
  "engines": {
    "node": ">=20.0.0"
  },
  "scripts": {
    "setup": "node setup.js",
    "test": "vitest run",
    "test:watch": "vitest watch",
    "test:ui": "vitest --ui",
    "test:critical": "vitest run --grep='@critical'",
    "test:full": "vitest run --grep='@full'",
    "test:coverage": "vitest run --coverage",
    "test:dev": "TEST_ENV=dev vitest run",
    "test:stage": "TEST_ENV=stage vitest run",
    "test:prod": "TEST_ENV=production vitest run",
    "lint": "eslint src tests --fix",
    "format": "prettier --write \"src/**/*.js\" \"tests/**/*.js\""
  },
  "dependencies": {
    "@langwatch/scenario": "^0.7.0",
    "@playwright/test": "^1.40.0",
    "axios": "^1.6.0",
    "dotenv": "^16.3.0",
    "uuid": "^9.0.0"
  },
  "devDependencies": {
    "@vitest/coverage-v8": "^1.0.0",
    "@vitest/ui": "^1.0.0",
    "eslint": "^8.55.0",
    "prettier": "^3.1.0",
    "vite": "^5.0.0",
    "vitest": "^1.0.0"
  }
}
```

**Key Points**:
- `"type": "module"` - Enables ESM (import/export)
- No TypeScript dependencies needed
- No build/compile scripts needed
- Can run tests directly with `node` or `vitest`

---

## 5. Migration Strategy

### Approach: Parallel Development

**DO NOT** delete or modify the Python implementation. Create the JavaScript version in parallel.

```
/Desktop/
├── Q-Agent-Test-Framework/          # Original Python (keep as-is)
│   ├── src/
│   ├── tests/
│   └── ...
└── Q-Agent-Test-Framework-JS/       # New JavaScript (experiment)
    ├── src/
    ├── tests/
    └── ...
```

### Migration Phases

**Phase 1**: Foundation Setup (1 day)
- Initialize JavaScript project
- Configure Vitest/Jest
- Create base configuration

**Phase 2**: Core Infrastructure (2-3 days)
- Migrate Settings configuration
- Migrate QAgent adapter
- Migrate utility classes (TokenFetcher, LoginHelper)

**Phase 3**: Test Infrastructure (2 days)
- Migrate conftest.py → setup.js + fixtures.js
- Set up global test fixtures
- Configure test tags

**Phase 4**: Scenario Tests Migration (3-4 days)
- Migrate all 26 scenario tests
- Validate test behavior matches Python

**Phase 5**: UI Tests Migration (1 day)
- Migrate file upload test
- Test Playwright integration

**Phase 6**: Validation & Optimization (1-2 days)
- Run full test suite
- Compare results with Python
- Performance tuning
- Documentation updates

**Total Estimated Time**: 10-13 days (1.5-2.5 weeks)

---

## 6. Phase-by-Phase Implementation

### Phase 1: Foundation Setup

#### Step 1.1: Initialize JavaScript Project

```bash
# Create new directory
mkdir Q-Agent-Test-Framework-JS
cd Q-Agent-Test-Framework-JS

# Initialize npm project
npm init -y

# Install core dependencies
npm install @langwatch/scenario @playwright/test axios dotenv uuid

# Install dev dependencies
npm install --save-dev \
  vitest \
  @vitest/ui \
  @vitest/coverage-v8 \
  vite \
  eslint \
  prettier
```

#### Step 1.2: Update package.json

Add `"type": "module"` to enable ESM:

```json
{
  "name": "q-agent-test-framework-js",
  "version": "1.0.0",
  "type": "module",
  "description": "Q-Agent Test Framework - JavaScript Edition",
  "engines": {
    "node": ">=20.0.0"
  }
}
```

#### Step 1.3: Create vitest.config.js

```javascript
import { defineConfig } from 'vitest/config';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default defineConfig({
  test: {
    globals: true,
    environment: 'node',
    setupFiles: ['./tests/setup.js'],
    include: ['tests/**/*.test.js'],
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

**File**: `src/config/Settings.js`

```javascript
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
  static get SCENARIO_CACHE_KEY() {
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
  static get Q_CHATBOT_VERSION() {
    const version = process.env.Q_CHATBOT_VERSION;
    return version && version.trim() !== '' ? version.trim() : null;
  }

  // Q Chatbot Streaming
  static get Q_CHATBOT_STREAM() {
    const stream = process.env.Q_CHATBOT_STREAM || 'false';
    return ['true', '1', 'yes'].includes(stream.toLowerCase());
  }

  static validate() {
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

**File**: `src/config/index.js` (DRY principle - clean exports)

```javascript
export { Settings } from './Settings.js';
```

#### Step 2.2: Migrate QAgent Adapter

**File**: `src/adapters/QChatbotAdapter.js`

```javascript
import axios from 'axios';
import { v4 as uuidv4 } from 'uuid';
import { Settings } from '../config/Settings.js';

export class QAgent {
  constructor(config = {}) {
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

    this.messageHistory = [];
  }

  _buildHeaders() {
    const headers = {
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

  _generateMessageId(message) {
    return `THREAD#${this.chatId}#MESSAGE#$${message}`;
  }

  _buildUserMessage(message) {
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

  _buildBasePayload(message, includeChatId = false) {
    const payload = {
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

  async call(input) {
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
    } catch (error) {
      const errorMsg = error.response
        ? `HTTP error ${error.response.status}: ${JSON.stringify(error.response.data)}`
        : `Unexpected error: ${error.message}`;
      console.error(errorMsg);
      return `Error communicating with Q Chatbot: ${errorMsg}`;
    }
  }

  async _createChat(message) {
    const url = `${this.baseUrl}/chats`;
    const payload = this._buildBasePayload(message, true);
    const response = await this.client.post(url, payload);
    return response.data;
  }

  async _addMessage(message) {
    const url = `${this.baseUrl}/chats/${this.chatId}/messages`;
    const payload = this._buildBasePayload(message, false);
    const response = await this.client.post(url, payload);
    return response.data;
  }

  _extractToolCallsFromHistory(toolCallHistory) {
    const toolCalls = [];
    const toolResponses = [];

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

  _extractAIResponse(apiResponse) {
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

          let toolCalls = [];
          let toolResponses = [];

          if (toolCallHistory.length > 0) {
            [toolCalls, toolResponses] = this._extractToolCallsFromHistory(toolCallHistory);
          }

          const assistantMessage = {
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
    } catch (error) {
      console.error(`Error extracting response: ${error.message}`);
      return {
        role: 'assistant',
        content: `Error extracting response: ${error.message}`,
      };
    }
  }

  getChatId() {
    return this.chatId;
  }
}
```

**File**: `src/adapters/index.js`

```javascript
export { QAgent } from './QChatbotAdapter.js';
```

---

### Phase 3: Test Infrastructure

#### Step 3.1: Create Test Setup (conftest.py equivalent)

**File**: `tests/setup.js`

```javascript
import { beforeAll, afterAll } from 'vitest';
import { Settings } from '../src/config/Settings.js';
import * as scenario from '@langwatch/scenario';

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

**File**: `tests/utils.js` (Test utilities from conftest.py)

```javascript
/**
 * Check if search_contacts tool was called
 */
export function checkSearchContactsTool(state) {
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
export function checkSearchSecuritiesTool(state) {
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

#### Example Migration: test_contact_search.py → contact-search.test.js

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

**JavaScript Version** (tests/scenarios/contact-search.test.js):

```javascript
import { describe, test, expect } from 'vitest';
import * as scenario from '@langwatch/scenario';
import { QAgent } from '../../src/adapters/index.js';
import { Settings } from '../../src/config/index.js';
import { checkSearchContactsTool } from '../utils.js';

// Configure Scenario (if not done globally)
scenario.configure({
  default_model: Settings.SCENARIO_MODEL,
  cache_key: Settings.SCENARIO_CACHE_KEY,
  debug: Settings.SCENARIO_DEBUG,
  verbose: true,
});

describe('Contact Search Scenarios', () => {
  test('[critical][full] Q-Agent can search for Abhishek Bhalla at Vanguard', async () => {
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
- `@pytest.mark` → Vitest tags via test names `[critical][full]`
- `async def test_*` → `test('description', async () => {})`
- `assert result.success, f"..."` → `expect(result.success).toBe(true)`
- Python dict → JavaScript object `{}`
- `check_search_contacts_tool` → `checkSearchContactsTool` (camelCase)
- Import paths include `.js` extension

---

## 7. File-by-File Migration Guide

### Complete Migration Checklist

#### Configuration Files

- [ ] `.env.example` → Copy as-is ✅
- [ ] `package.json` → Create new ✅ (Phase 1)
- [ ] `vitest.config.js` → Create new ✅ (Phase 1)

#### Source Code (src/)

- [ ] `src/config/settings.py` → `src/config/Settings.js` ✅ (Phase 2)
- [ ] `src/adapters/q_chatbot_adapter.py` → `src/adapters/QChatbotAdapter.js` ✅ (Phase 2)
- [ ] `src/utils/token_fetcher.py` → `src/utils/TokenFetcher.js` (Phase 2)
- [ ] `src/utils/login_helper.py` → `src/utils/LoginHelper.js` (Phase 2)
- [ ] `src/utils/file_upload_helper.py` → `src/utils/FileUploadHelper.js` (Phase 2)
- [ ] `src/utils/timeout_config.py` → `src/utils/TimeoutConfig.js` (Phase 2)

#### Test Infrastructure (tests/)

- [ ] `tests/conftest.py` → `tests/setup.js` + `tests/utils.js` (Phase 3)

#### Scenario Tests (tests/scenarios/)

All 26 scenario tests follow the same pattern:

1. [ ] `test_contact_search.py` → `contact-search.test.js`
2. [ ] `test_contact_download_engagement_aggregate.py` → `contact-download-engagement-aggregate.test.js`
3. [ ] `test_contact_email_and_page_views_engagement.py` → `contact-email-and-page-views-engagement.test.js`
4. [ ] `test_delete_latest_activity.py` → `delete-latest-activity.test.js`
5. [ ] `test_earnings_transcript.py` → `earnings-transcript.test.js`
6. [ ] `test_earnings_workflow.py` → `earnings-workflow.test.js`
7. [ ] `test_engagement_metrics_2025.py` → `engagement-metrics-2025.test.js`
8. [ ] `test_engagement_quarter_comparison.py` → `engagement-quarter-comparison.test.js`
9. [ ] `test_eventengagement_metrics.py` → `eventengagement-metrics.test.js`
10. [ ] `test_fund_ownership_aggregate.py` → `fund-ownership-aggregate.test.js`
11. [ ] `test_fund_purchasing_power.py` → `fund-purchasing-power.test.js`
12. [ ] `test_fund_search.py` → `fund-search.test.js`
13. [ ] `test_get_activities_list.py` → `get-activities-list.test.js`
14. [ ] `test_institution_contacts.py` → `institution-contacts.test.js`
15. [ ] `test_latest_stockprice.py` → `latest-stockprice.test.js`
16. [ ] `test_news_details.py` → `news-details.test.js`
17. [ ] `test_news_headlines.py` → `news-headlines.test.js`
18. [ ] `test_peers.py` → `peers.test.js`
19. [ ] `test_schedule_meeting_complex.py` → `schedule-meeting-complex.test.js`
20. [ ] `test_schedule_meeting_simple.py` → `schedule-meeting-simple.test.js`
21. [ ] `test_top_shareholders.py` → `top-shareholders.test.js`
22. [ ] `test_vanguard_msft_holdings.py` → `vanguard-msft-holdings.test.js`
23. [ ] `test_web_downloads_aggregate.py` → `web-downloads-aggregate.test.js`
24. [ ] `test_web_page_views_aggregate.py` → `web-page-views-aggregate.test.js`

#### UI Tests (tests/ui/)

- [ ] `test_file_upload.py` → `file-upload.test.js` (Phase 5)

#### Setup Scripts

- [ ] `setup.py` + `setup.sh` → `setup.js` (Phase 1)

---

## 8. Testing Strategy

### Test Tags Migration

**Python pytest markers** → **JavaScript Vitest**:

```python
# Python
@pytest.mark.critical
@pytest.mark.full
@pytest.mark.ui
async def test_something():
    pass
```

```javascript
// JavaScript - Use test names with tags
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

# JavaScript
npm run test:critical  # vitest run --grep='critical'
npm run test:full      # vitest run --grep='full'
npm run test -- --grep='ui'
```

### Parallel Execution

**Python** (`pytest-xdist`):
```bash
pytest -n auto
```

**JavaScript** (Vitest - built-in):
```bash
vitest run  # Parallel by default!
```

Configure in `vitest.config.js`:
```javascript
poolOptions: {
  threads: {
    maxThreads: 4,  // Control parallelism
  }
}
```

---

## 9. Success Criteria

### Definition of Done

The JavaScript migration is complete when:

1. ✅ **All tests pass**: 28 tests (26 scenarios + 1 UI test) pass successfully
2. ✅ **Feature parity**: All Python features work in JavaScript
3. ✅ **Performance**: JavaScript tests run as fast or faster than Python
4. ✅ **Maintainability**: Code follows DRY/KISS principles
5. ✅ **Documentation**: README and setup instructions updated
6. ✅ **CI/CD**: Tests can run in CI environment (if applicable)
7. ✅ **Team approval**: Code reviewed and approved

---

## Appendix: Quick Reference

### Common Python → JavaScript Patterns

| Python | JavaScript |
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
| `import x from 'y'` | `import x from 'y.js'` (add .js extension) |

### Useful JavaScript Libraries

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

## Why JavaScript is Simpler Than TypeScript

**No Compilation**:
- Write code, run immediately
- No build step needed
- Faster iteration

**Less Configuration**:
- No `tsconfig.json` complexity
- No type definitions needed
- No `@types/*` packages

**Same Modern Features**:
- ES modules (import/export)
- Async/await
- Template literals
- Destructuring
- Spread operator
- Optional chaining (`?.`)
- Nullish coalescing (`??`)

**Trade-off**:
- Less type safety (but you can add JSDoc comments for basic typing)
- More runtime errors (but tests catch these)

**Recommendation**: Start with JavaScript. If you need type safety later, you can gradually add TypeScript.

---

## Contact & Support

For questions or issues during migration:
- Check JavaScript documentation: https://developer.mozilla.org/en-US/docs/Web/JavaScript
- LangWatch Scenario JS docs: https://scenario.langwatch.ai/
- Vitest docs: https://vitest.dev/
- Playwright JavaScript: https://playwright.dev/docs/intro

**Good luck with the migration!** 🚀
