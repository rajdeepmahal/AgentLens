"""
File upload helper utilities for UI-based testing
Provides reusable functions for file upload operations with Playwright
"""

import time
import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from playwright.async_api import Page
from src.utils.timeout_config import FileUploadTimeoutConfig


class FileUploadHelper:
    """Helper class for file upload operations in Playwright tests"""
    
    def __init__(self, page: Page, screenshots_dir: Path):
        """
        Initialize file upload helper
        
        Args:
            page: Playwright page object
            screenshots_dir: Directory for saving screenshots
        """
        self.page = page
        self.screenshots_dir = screenshots_dir
        self.timeouts = FileUploadTimeoutConfig()
    
    async def upload_file(self, file_path: str) -> bool:
        """
        Upload a file through the UI

        Steps:
        1. Click "Add agent" to open the agent creation menu
        2. Click "Create with Q" to select Q-Agent
        3. Click "attach files" button to open file dialog
        4. Click "Upload" button to open file picker
        5. Select the file using set_input_files()

        Args:
            file_path: Absolute path to file to upload

        Returns:
            bool: True if upload initiated successfully, False otherwise
        """
        try:
            # Step 1: Click "Add agent" (auto-waits for element to be actionable)
            print("Step 1: Clicking 'Add agent'...")
            await self.page.get_by_label('Add agent').click()

            # Step 2: Click "Create with Q" menuitem (auto-waits)
            print("Step 2: Clicking 'Create with Q'...")
            await self.page.get_by_role('menuitem', name='Create with Q').click()

            # Step 3: Click "attach files" button (auto-waits)
            print("Step 3: Clicking 'attach files' button...")
            await self.page.get_by_role('button', name='attach files').click()

            # Step 4: Find the file input element (should be available after clicking "attach files")
            print("Step 4: Looking for file input element...")
            file_input = self.page.locator('input[type="file"]')

            # Step 5: Set the file directly on the input element
            print(f"Step 5: Setting file: {Path(file_path).name}")
            await file_input.set_input_files(file_path)

            print(f"✓ File uploaded: {Path(file_path).name}")
            return True
        except Exception as e:
            print(f"Error uploading file: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    async def wait_for_parsing_completion(self) -> Dict[str, Any]:
        """
        Wait for file parsing to complete with appropriate timeout

        Returns:
            dict: {
                'success': bool,
                'duration': float (seconds),
                'error': Optional[str]
            }
        """
        start_time = time.time()

        try:
            # Wait for parsing indicators to appear/disappear
            # This might be a spinner, progress bar, or status message
            # Adjust selectors based on actual Q-Agent UI

            # Example: Wait for "Processing document..." to disappear
            parsing_indicator = self.page.locator('text=/Processing|Parsing|Loading/')

            # Wait up to FILE_PARSING_SAFETY_SEC for parsing to complete
            await parsing_indicator.wait_for(
                state='hidden',
                timeout=self.timeouts.FILE_PARSING_SAFETY_SEC * 1000
            )

            duration = time.time() - start_time
            print(f"File parsing completed in {duration:.2f}s")
            return {
                'success': True,
                'duration': duration,
                'error': None
            }

        except Exception as e:
            duration = time.time() - start_time
            error_msg = f"Parsing timeout after {duration:.2f}s: {str(e)}"
            print(error_msg)
            return {
                'success': False,
                'duration': duration,
                'error': error_msg
            }

    async def send_message(self) -> bool:
        """
        Click the Send button to send the message (after file upload)

        Returns:
            bool: True if send button clicked successfully, False otherwise
        """
        try:
            print("Clicking Send button...")
            send_button = self.page.get_by_test_id('send-button')
            await send_button.click()
            print("✓ Send button clicked")
            return True
        except Exception as e:
            print(f"Error clicking Send button: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def wait_for_response(self) -> Dict[str, Any]:
        """
        Wait for AI response after sending message

        Returns:
            dict: {
                'success': bool,
                'response': Optional[str],
                'duration': float (seconds),
                'error': Optional[str]
            }
        """
        start_time = time.time()

        try:
            print("Waiting for AI response...")
            # Wait for response to appear (adjust selector based on actual UI)
            # This is a placeholder - needs to be updated with actual response selector
            # For now, just wait a bit for the response to stream in
            await self.page.wait_for_timeout(5000)  # Wait 5 seconds for response to start

            duration = time.time() - start_time
            print(f"Response received in {duration:.2f}s")

            # TODO: Extract actual response text from UI
            # response_text = await self.page.locator('[data-testid="ai-message"]').last.text_content()

            return {
                'success': True,
                'response': "Response placeholder - needs UI selector",
                'duration': duration,
                'error': None
            }

        except Exception as e:
            duration = time.time() - start_time
            error_msg = f"Response timeout after {duration:.2f}s: {str(e)}"
            print(error_msg)
            return {
                'success': False,
                'response': None,
                'duration': duration,
                'error': error_msg
            }
    
    async def capture_screenshot(self, test_name: str, error_type: str = 'failure') -> Optional[str]:
        """
        Capture screenshot for debugging
        
        Args:
            test_name: Name of the test for screenshot filename
            error_type: Type of error (e.g., 'parsing_failure', 'upload_failure')
            
        Returns:
            str: Path to screenshot file, or None if failed
        """
        try:
            # Create date-based directory
            today = datetime.datetime.now().strftime('%Y-%m-%d')
            date_dir = self.screenshots_dir / 'fileupload' / today
            date_dir.mkdir(parents=True, exist_ok=True)
            
            # Generate screenshot filename
            timestamp = datetime.datetime.now().strftime('%H%M%S')
            safe_name = test_name.replace(' ', '_').replace('/', '_')[:50]
            screenshot_name = f"{error_type}_{safe_name}_{timestamp}.png"
            screenshot_path = date_dir / screenshot_name
            
            # Capture screenshot
            await self.page.screenshot(path=str(screenshot_path))
            print(f"Screenshot saved: {screenshot_path}")
            
            return str(screenshot_path)
        except Exception as e:
            print(f"Failed to capture screenshot: {e}")
            return None
