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
            # Step 1: Click "Add agent" to open menu
            print("Step 1: Clicking 'Add agent'...")
            await self.page.get_by_label('Add agent').click()
            await self.page.wait_for_timeout(1000)  # Wait for menu to appear

            # Step 2: Click "Create with Q" menuitem
            print("Step 2: Clicking 'Create with Q'...")
            await self.page.get_by_role('menuitem', name='Create with Q').click()
            await self.page.wait_for_timeout(1000)  # Wait for Q-Agent to load

            # Step 3: Click "attach files" button to open dialog
            print("Step 3: Clicking 'attach files' button...")
            await self.page.get_by_role('button', name='attach files').click()
            await self.page.wait_for_timeout(500)  # Wait for dialog

            # Step 4: Click "Upload" button to open file picker
            print("Step 4: Clicking 'Upload' button...")
            # Use a file chooser handler to intercept the file dialog
            async with self.page.expect_file_chooser() as fc_info:
                await self.page.get_by_role('button', name='Upload').click()

            # Step 5: Set the file in the file chooser
            print(f"Step 5: Selecting file: {Path(file_path).name}")
            file_chooser = await fc_info.value
            await file_chooser.set_files(file_path)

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
