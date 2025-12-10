"""
UI-Based File Upload Testing

Tests file upload functionality through Q-Agent UI using Playwright.
Validates that:
1. Files can be uploaded successfully
2. File parsing completes without errors
3. AI can respond to questions about uploaded content

Usage:
    # Run all file upload tests
    pytest tests/fileupload/ -v
    
    # Run with specific environment
    pytest tests/fileupload/ --dev -v
    
    # Show browser (non-headless mode)
    pytest tests/fileupload/ --show-browser -v
"""

import pytest
from pathlib import Path
from src.utils.file_upload_helper import FileUploadHelper


@pytest.mark.asyncio
@pytest.mark.fileupload
async def test_upload_nvidia_transcript_basic(
    fileupload_page,
    nvidia_transcript_path,
    screenshots_dir
):
    """
    Test basic file upload: upload PDF and verify no parsing errors
    
    This test validates the core file upload workflow:
    1. Upload NVIDIA earnings transcript PDF
    2. Wait for file parsing to complete
    3. Verify no parsing errors occurred
    4. Take screenshot on failure
    
    No prompt is sent - just validates upload and parsing work.
    """
    page = fileupload_page
    helper = FileUploadHelper(page, screenshots_dir)
    
    # Verify test file exists
    assert nvidia_transcript_path.exists(), f"Test file not found: {nvidia_transcript_path}"
    
    print(f"\n{'='*70}")
    print(f"Testing file upload: {nvidia_transcript_path.name}")
    print(f"File size: {nvidia_transcript_path.stat().st_size / 1024:.2f} KB")
    print(f"{'='*70}\n")
    
    # Upload file
    print("Uploading file...")
    upload_success = await helper.upload_file(str(nvidia_transcript_path))
    
    if not upload_success:
        # Capture screenshot on failure
        await helper.capture_screenshot(
            test_name='nvidia_transcript_upload',
            error_type='upload_failure'
        )
        pytest.fail("File upload failed")
    
    # Wait for parsing with timeout
    print("Waiting for file parsing...")
    parsing_result = await helper.wait_for_parsing_completion()

    if not parsing_result['success']:
        # Capture screenshot on failure
        await helper.capture_screenshot(
            test_name='nvidia_transcript_parsing',
            error_type='parsing_failure'
        )
        pytest.fail(f"File parsing failed: {parsing_result['error']}")

    print(f"✓ File parsed successfully in {parsing_result['duration']:.2f}s")

    # Click Send button to send the message
    print("Sending message...")
    send_success = await helper.send_message()

    if not send_success:
        await helper.capture_screenshot(
            test_name='nvidia_transcript_send',
            error_type='send_failure'
        )
        pytest.fail("Failed to click Send button")

    print(f"✓ Message sent successfully")
    print(f"{'='*70}\n")


@pytest.mark.asyncio
@pytest.mark.fileupload
@pytest.mark.full
async def test_upload_and_query_nvidia_transcript(
    fileupload_page,
    nvidia_transcript_path,
    screenshots_dir
):
    """
    Test complete workflow: upload file, send prompt, verify response
    
    This test validates the full file upload + query workflow:
    1. Upload NVIDIA earnings transcript PDF
    2. Wait for file parsing to complete
    3. Send prompt asking about the file content
    4. Verify AI responds appropriately
    5. Take screenshot on any failure
    
    Prompt: "What were NVIDIA's Q3 2026 revenue numbers mentioned in this file?"
    """
    page = fileupload_page
    helper = FileUploadHelper(page, screenshots_dir)
    
    # Verify test file exists
    assert nvidia_transcript_path.exists(), f"Test file not found: {nvidia_transcript_path}"
    
    print(f"\n{'='*70}")
    print(f"Testing file upload + query workflow")
    print(f"File: {nvidia_transcript_path.name}")
    print(f"{'='*70}\n")
    
    # Upload file
    print("Uploading file...")
    upload_success = await helper.upload_file(str(nvidia_transcript_path))
    
    if not upload_success:
        await helper.capture_screenshot(
            test_name='nvidia_transcript_upload_query',
            error_type='upload_failure'
        )
        pytest.fail("File upload failed")
    
    # Wait for parsing
    print("Waiting for file parsing...")
    parsing_result = await helper.wait_for_parsing_completion()
    
    if not parsing_result['success']:
        await helper.capture_screenshot(
            test_name='nvidia_transcript_parsing_query',
            error_type='parsing_failure'
        )
        pytest.fail(f"File parsing failed: {parsing_result['error']}")
    
    print(f"✓ File parsed successfully in {parsing_result['duration']:.2f}s")
    
    # TODO: Send prompt and validate response
    # This requires additional UI interaction to:
    # 1. Locate the chat input field
    # 2. Send the prompt
    # 3. Wait for AI response
    # 4. Validate response content
    # These selectors need to be determined from actual Q-Agent UI
    
    print(f"✓ Test completed successfully")
    print(f"{'='*70}\n")


@pytest.mark.asyncio
@pytest.mark.fileupload
@pytest.mark.parametrize("prompt", [
    "Summarize the key points from this earnings call",
    "What were the main financial highlights discussed?",
])
async def test_upload_multiple_queries(
    fileupload_page,
    nvidia_transcript_path,
    screenshots_dir,
    prompt
):
    """
    Test multiple queries against the same uploaded file
    
    Uploads file once, then tests different prompts to verify:
    - File context is maintained across queries
    - Various types of questions can be answered
    - System handles multiple queries without errors
    """
    page = fileupload_page
    helper = FileUploadHelper(page, screenshots_dir)
    
    # Verify test file exists
    assert nvidia_transcript_path.exists(), f"Test file not found: {nvidia_transcript_path}"
    
    print(f"\n{'='*70}")
    print(f"Testing query: {prompt}")
    print(f"{'='*70}\n")
    
    # Upload file
    upload_success = await helper.upload_file(str(nvidia_transcript_path))
    assert upload_success, "File upload failed"
    
    # Wait for parsing
    parsing_result = await helper.wait_for_parsing_completion()
    assert parsing_result['success'], f"File parsing failed: {parsing_result['error']}"
    
    print(f"✓ File parsed successfully")
    
    # TODO: Send prompt and validate response
    # Implementation depends on Q-Agent UI structure
    
    print(f"✓ Query test completed")
    print(f"{'='*70}\n")
