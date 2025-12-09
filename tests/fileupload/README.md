# File Upload Testing

UI-based file upload testing using Playwright to validate Q-Agent's document processing capabilities.

## Overview

These tests validate that:
1. Files can be uploaded through the Q-Agent UI
2. File parsing completes successfully without errors
3. AI can access uploaded file content (future enhancement)
4. Response times are reasonable

## Test Files

- `test_file_upload_ui.py` - Main file upload test suite
- `__init__.py` - Package initialization

## Test Data

- Located in `/testdata/transcripts/`
- NVIDIA Q3 2026 Earnings Call transcript (203KB PDF)

## Running Tests

### Basic Usage
```bash
# Run all file upload tests
pytest tests/fileupload/ -v

# Run specific test
pytest tests/fileupload/test_file_upload_ui.py::test_upload_nvidia_transcript_basic -v
```

### With Environment Selection
```bash
# Dev environment
pytest tests/fileupload/ --dev -v

# Stage environment
pytest tests/fileupload/ --stage -v

# Production
pytest tests/fileupload/ --prod -v
```

### With Browser Visible
```bash
# Show browser (non-headless)
pytest tests/fileupload/ --show-browser -v
```

## Test Markers

- `@pytest.mark.fileupload` - All file upload tests
- `@pytest.mark.full` - Comprehensive tests (upload + query)
- `@pytest.mark.asyncio` - Async tests (required)

## Timeouts

- File upload: ~5-10 seconds
- File parsing: ~30-75 seconds (max 90 seconds)
- AI response: ~30-60 seconds (max 4 minutes)
- Total: ~2-3 minutes per test

## Test Isolation

File upload tests use **function-scoped** browser fixtures (`fileupload_browser`, `fileupload_page`) to ensure:
- Fresh browser instance for each test
- Complete isolation from scenario tests
- No session conflicts

Scenario tests use **session-scoped** fixtures for token fetching and API testing.

## Troubleshooting

### File Upload Fails
- Check file path in testdata/transcripts/
- Verify file exists and is readable
- Check UI selectors match current Q-Agent interface
- Look for `input[type="file"]` element in browser

### Parsing Times Out
- Increase `FILE_PARSING_SAFETY_SEC` in `src/utils/timeout_config.py`
- Check network connectivity
- Verify file is not corrupted
- Check for parsing error messages in UI

### No AI Response
- Check authentication token is valid
- Verify Q-Agent API is running
- Check logs for API errors
- Review browser console for JavaScript errors

### Screenshots Not Saving
- Verify `screenshots/fileupload/` directory exists
- Check write permissions
- Screenshots saved to: `screenshots/fileupload/YYYY-MM-DD/`

## Dependencies

- playwright - Browser automation
- pytest-playwright - Playwright pytest integration
- pytest-asyncio - Async test support

Already included in requirements.txt - no additional setup needed.

## Implementation Details

### UI Selectors (May Need Adjustment)

The following Playwright selectors are used and may need adjustment based on actual Q-Agent UI:
- File input: `input[type="file"]`
- Parsing indicator: `text=/Processing|Parsing|Loading/`

After running tests, check if selectors need adjustment in:
- `src/utils/file_upload_helper.py`

### Screenshot Organization
```
screenshots/
└── fileupload/
    └── YYYY-MM-DD/
        ├── parsing_failure_nvidia_transcript_143022.png
        ├── upload_failure_nvidia_transcript_143125.png
        └── query_failure_revenue_question_143230.png
```

### Error Types
- `upload_failure` - File upload UI interaction failed
- `parsing_failure` - File parsing timed out or failed
- `query_failure` - Prompt sending or response failed

## Future Enhancements

- [ ] Add prompt sending and response validation (requires UI selector identification)
- [ ] Support multiple file types (CSV, DOCX, TXT)
- [ ] Add file size validation tests
- [ ] Test concurrent file uploads
- [ ] Add performance metrics tracking

## Notes

- Focus is on error-free completion, not performance metrics
- Tests validate file upload and parsing complete without errors
- Prompt/query testing is TODO (requires Q-Agent UI selectors)
- Browser sessions are isolated from scenario tests
- All dependencies already present in requirements.txt
