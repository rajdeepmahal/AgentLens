"""
UI-Based File Upload Testing

Tests file upload functionality through Q-Agent UI using Playwright.
Validates that files can be uploaded and analyzed by AI.

Usage:
    # Run file upload test
    pytest tests/fileupload/test_file_upload_ui.py -v --dev

    # Show browser (non-headless mode)
    pytest tests/fileupload/test_file_upload_ui.py --dev --show-browser -v
"""

import pytest
from src.utils.file_upload_helper import FileUploadHelper, MIN_RESPONSE_LENGTH


async def assert_step_success(result: dict, error_msg: str, helper: FileUploadHelper,
                               test_name: str, error_type: str):
    """
    Assert that a step succeeded, capture screenshot and fail test if not

    Args:
        result: Result dictionary with 'success' key
        error_msg: Error message to display on failure
        helper: FileUploadHelper instance for screenshot capture
        test_name: Name for screenshot file
        error_type: Type of error for screenshot naming
    """
    if not result.get('success', False):
        await helper.capture_screenshot(test_name, error_type)
        error = result.get('error', 'Unknown error')
        pytest.fail(f"{error_msg}: {error}")


@pytest.mark.asyncio
@pytest.mark.fileupload
@pytest.mark.critical
@pytest.mark.full
async def test_upload_and_analyze_file(
    fileupload_page,
    test_transcript_path,
    screenshots_dir,
    chat_url
):
    """
    Test file upload and analysis workflow

    This test validates:
    1. Upload PDF from transcripts folder
    2. Wait for file parsing to complete
    3. Send prompt "Analyze this file"
    4. Verify AI responds with analysis
    5. Take screenshot on any failure
    """
    page = fileupload_page
    helper = FileUploadHelper(page, screenshots_dir)

    # Verify test file exists
    assert test_transcript_path.exists(), f"Test file not found: {test_transcript_path}"

    print(f"\n{'='*70}")
    print(f"Testing file upload and analysis")
    print(f"File: {test_transcript_path.name}")
    print(f"File size: {test_transcript_path.stat().st_size / 1024:.2f} KB")
    print(f"{'='*70}\n")

    # Upload file
    print("Uploading file...")
    upload_success = await helper.upload_file(str(test_transcript_path))

    if not upload_success:
        await helper.capture_screenshot(
            test_name='file_upload',
            error_type='upload_failure'
        )
        pytest.fail("File upload failed")

    # Wait for parsing
    print("Waiting for file parsing...")
    parsing_result = await helper.wait_for_parsing_completion()
    await assert_step_success(
        parsing_result,
        "File parsing failed",
        helper,
        'file_parsing',
        'parsing_failure'
    )
    print(f"✓ File parsed successfully in {parsing_result['duration']:.2f}s")

    # Send prompt and wait for response
    prompt = "Analyze this file"
    print(f"\nSending prompt: {prompt}")

    response_result = await helper.send_prompt_and_wait_for_response(
        prompt=prompt,
        chat_url=chat_url
    )
    await assert_step_success(
        response_result,
        "Analysis failed",
        helper,
        'file_analysis',
        'query_failure'
    )

    # Validate response
    response_text = response_result['response']
    print(f"\n✓ AI Response received ({response_result['duration']:.2f}s):")
    print(f"  {response_text[:300]}..." if len(response_text) > 300 else f"  {response_text}")

    # Validate response is substantial
    assert len(response_text) > MIN_RESPONSE_LENGTH, f"Response too short: {response_text}"

    print(f"\n✓ Test completed successfully")
    print(f"{'='*70}\n")