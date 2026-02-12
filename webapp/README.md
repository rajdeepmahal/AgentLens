# Q-Agent Evaluation Framework - Web Application

A modern web interface for running and managing QAgent scenario tests with real-time progress tracking.

## Features

- **YAML Upload & Validation**: Upload scenario files with instant validation and detailed error reporting
- **Environment Selection**: Easily switch between Local, Dev, Stage, and Prod environments
- **Configuration Save/Lock**: Save configuration to browser localStorage with edit lock
- **Real-time Progress**: WebSocket-based live updates during test execution
- **Parallel Execution**: Run multiple test runs concurrently
- **LLM Judge Selection**: Choose from multiple LLM models for evaluation
- **Token Caching**: Automatic token management with caching for quick reruns
- **HTML Export**: Download test results in the same HTML format as CLI tool
- **Stateless Design**: No database - all active runs stored in memory

## Architecture

```
webapp/
├── backend/           # FastAPI backend
│   ├── app/
│   │   ├── api/       # REST endpoints
│   │   ├── core/      # Configuration
│   │   ├── db/        # Database models
│   │   ├── schemas/   # Pydantic schemas
│   │   └── services/  # Business logic
│   └── requirements.txt
└── frontend/          # React frontend
    ├── src/
    │   ├── api/       # API client
    │   ├── components/# UI components
    │   ├── pages/     # Page components
    │   └── types/     # TypeScript types
    └── package.json
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+

### Backend Setup

```bash
cd webapp/backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start the server
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup

```bash
cd webapp/frontend

# Fix npm permissions if needed (run once)
sudo chown -R $(whoami) ~/.npm

# Install dependencies
npm install

# Start development server
npm run dev
```

### Access the Application

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

## Configuration

### Environment Variables

Create a `.env` file in `webapp/backend/` (optional):

```env
# Token caching duration (minutes)
TOKEN_CACHE_DURATION_MINUTES=55

# Default parallel workers
DEFAULT_PARALLEL_WORKERS=3

# Upload directory
UPLOAD_DIR=./webapp_data/uploads
```

### LLM API Keys

LLM API keys are entered at runtime in the configuration form and are not stored persistently. Supported providers:

- **OpenAI**: GPT-4o, GPT-4o Mini
- **Anthropic**: Claude 3.5 Haiku, Claude Sonnet 4

## Usage

### 1. Upload Scenarios

1. Navigate to "New Run"
2. Drag and drop your `scenarios.yaml` file
3. Review validation results and scenario preview

### 2. Configure Test Run

1. Select target environment (Dev, Stage, Prod)
2. Enter Q4 Platform credentials
3. Choose LLM judge model and enter API key
4. Adjust execution settings (parallel workers, retries)
5. Click "Save Configuration" to lock fields and save to browser

### 3. Run Tests

1. Click "Start Test Run"
2. Monitor real-time progress via WebSocket
3. View results as scenarios complete

### 4. Review Results

- View real-time progress as scenarios complete
- Click "View Details" to see full scenario results
- Expand scenarios to view judge reasoning
- Click "Export HTML" to download results in CLI format

## API Endpoints

### Scenarios
- `POST /api/scenarios/validate` - Validate YAML file
- `POST /api/scenarios/upload` - Upload and save file
- `GET /api/scenarios/files` - List uploaded files
- `GET /api/scenarios/files/{id}` - Get file details
- `DELETE /api/scenarios/files/{id}` - Delete file

### Configuration
- `GET /api/runs/config/options` - Get available options (environments, LLM models, versions)

### Test Runs
- `POST /api/runs/start` - Start new test run
- `GET /api/runs/` - List active test runs (in-memory only)
- `GET /api/runs/{id}` - Get run details
- `GET /api/runs/{id}/status` - Get run status
- `GET /api/runs/{id}/export` - Export run results as HTML
- `POST /api/runs/{id}/cancel` - Cancel running test
- `DELETE /api/runs/{id}` - Delete test run

### WebSocket
- `WS /ws/runs/{run_id}` - Real-time progress updates

## Development

### Running Tests

```bash
# Backend tests
cd webapp/backend
pytest

# Frontend tests
cd webapp/frontend
npm test
```

### Code Style

- Backend: Black, isort, flake8
- Frontend: ESLint, Prettier

## Troubleshooting

### npm Permission Issues

If you see permission errors during `npm install`:

```bash
sudo chown -R $(whoami) ~/.npm
npm cache clean --force
npm install
```

### Token Fetch Failures

If token fetching fails:
1. Verify Q4 Platform credentials
2. Check VPN connection
3. Ensure Playwright browsers are installed: `playwright install chromium`

### WebSocket Connection Issues

If real-time updates aren't working:
1. Check that backend is running on port 8000
2. Verify no firewall blocking WebSocket connections
3. Check browser console for connection errors

## License

Internal Q4 use only.
