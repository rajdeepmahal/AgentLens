"""
File upload helper utilities for UI-based testing
Provides reusable functions for file upload operations with Playwright
Uses sync Playwright API for simpler, more reliable UI testing
"""

import time
import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from playwright.sync_api import Page, expect
from src.test_helpers.timeouts import FileUploadTimeoutConfig

# Constants
PARSING_WAIT_SECONDS = 90  # Fixed wait time for file parsing
MIN_RESPONSE_LENGTH = 100  # Minimum expected response length for validation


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

    @staticmethod
    def _create_result(success: bool, duration: float, response: Optional[str] = None,
                       error: Optional[str] = None, error_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Create standardized result dictionary

        Args:
            success: Whether operation succeeded
            duration: Duration in seconds
            response: Response text (optional)
            error: Error message (optional)
            error_type: Error type classification (optional)

        Returns:
            Standardized result dictionary
        """
        return {
            'success': success,
            'duration': duration,
            'response': response,
            'error': error,
            'error_type': error_type
        }
    
    def upload_file(self, file_path: str) -> bool:
        """
        Upload a file through the UI

        Steps:
        1. Click "+ Add IRO Agent" button to open the agent creation menu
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
            # Step 1: Click "+ Add IRO Agent" button (auto-waits for element to be actionable)
            print("Step 1: Clicking '+ Add IRO Agent'...")
            self.page.get_by_label('Add agent').click()
            
            # Step 2: Wait for menu to appear, then click "Create with Q" menuitem
            print("Step 2: Waiting for menu and clicking 'Create with Q'...")
            create_q_menu = self.page.get_by_role('menuitem', name='Create with Q')
            expect(create_q_menu).to_be_visible(timeout=10000)
            create_q_menu.click()
            
            # Step 2.5: Verify chat interface opened successfully
            print("Step 2.5: Waiting for chat interface to load...")
            chat_input = self.page.get_by_role('textbox', name='Ask me anything')
            expect(chat_input).to_be_visible(timeout=10000)
            
            # Step 3: Click "attach files" button (auto-waits)
            print("Step 3: Clicking 'attach files' button...")
            expect(self.page.get_by_role('button', name='attach files')).to_be_visible(timeout=10000)
            self.page.get_by_role('button', name='attach files').click()

            # Step 4: Click "Upload" button (auto-waits)
            print("Step 4: Clicking 'Upload' button...")
            self.page.get_by_role('button', name='Upload').click()

            # Step 5: Find the file input element and set the file
            print(f"Step 5: Setting file: {Path(file_path).name}")
            file_input = self.page.locator('input[type="file"]')
            file_input.set_input_files(file_path)

            print(f"✓ File uploaded: {Path(file_path).name}")
            return True
        except Exception as e:
            print(f"Error uploading file: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def wait_for_parsing_completion(self) -> Dict[str, Any]:
        """
        Wait for file parsing to complete by monitoring send button state.
        Parsing is complete when send button becomes enabled.
        Maximum wait time: PARSING_WAIT_SECONDS (90 seconds)
        """
        start_time = time.time()

        try:
            print(f"Waiting for file parsing to complete (max {PARSING_WAIT_SECONDS}s)...")
            send_button = self.page.get_by_test_id('send-button')

            # Poll send button until it's enabled or timeout
            max_attempts = PARSING_WAIT_SECONDS * 2  # Check every 0.5 seconds
            for attempt in range(max_attempts):
                if send_button.is_enabled():
                    duration = time.time() - start_time
                    print(f"✓ File parsing completed in {duration:.2f}s")
                    return self._create_result(success=True, duration=duration)
                self.page.wait_for_timeout(500)  # Wait 0.5 seconds between checks

            # Timeout reached
            duration = time.time() - start_time
            error_msg = f"File parsing timed out after {duration:.2f}s"
            print(error_msg)
            return self._create_result(success=False, duration=duration, error=error_msg)

        except Exception as e:
            duration = time.time() - start_time
            error_msg = f"Error during parsing wait after {duration:.2f}s: {str(e)}"
            print(error_msg)
            return self._create_result(success=False, duration=duration, error=error_msg)

    def send_prompt_and_wait_for_response(
        self,
        prompt: str,
        chat_url: str,
        max_retries: int = 2
    ) -> Dict[str, Any]:
        """
        Send a prompt and wait for AI response (adapted from old repo pattern)

        Includes retry logic for 500 errors and API response interception.

        Args:
            prompt: The prompt to send
            chat_url: Chat API endpoint URL for response interception
            max_retries: Maximum number of retries for server errors (default: 2)

        Returns:
            dict: {
                'response': Optional[str] (AI response text if successful),
                'error': Optional[str] (error message if failed),
                'duration': float (seconds),
                'error_type': Optional[str] (error classification),
                'success': bool
            }
        """
        chat_input = self.page.get_by_role('textbox', name='Ask me anything')
        send_button = self.page.get_by_test_id('send-button')

        for attempt in range(max_retries + 1):
            final_response = None
            error_message = None
            error_type = None
            start_time = time.time()

            if attempt > 0:
                print(f"  Retry attempt {attempt}/{max_retries} for prompt...")
                self.page.wait_for_timeout(self.timeouts.RETRY_DELAY_SEC * 1000)

            # Fill and send the prompt
            try:
                print(f"Typing prompt: {prompt[:50]}...")
                chat_input.fill(prompt)
                print("Clicking Send button...")
                send_button.click()
            except Exception as e:
                return self._create_result(
                    success=False,
                    duration=time.time() - start_time,
                    error=f"Failed to send prompt: {str(e)}",
                    error_type="SEND_ERROR"
                )

            # Check for immediate failure
            try:
                message_failed = self.page.get_by_text('Message failed to send', exact=False)
                is_visible = message_failed.is_visible(timeout=self.timeouts.MESSAGE_FAILED_CHECK_MS)
                if is_visible:
                    return self._create_result(
                        success=False,
                        duration=time.time() - start_time,
                        error="Message failed to send",
                        error_type="MESSAGE_FAILED"
                    )
            except Exception:
                pass  # Message didn't fail immediately, continue

            # Wait for API response
            try:
                print("Waiting for AI response...")
                with self.page.expect_response(
                    lambda response: chat_url in response.url,
                    timeout=self.timeouts.CHAT_RESPONSE_MS
                ) as response_info:
                    response = response_info.value

                    # Check HTTP status codes
                    if response.status >= 500:
                        error_message = f"HTTP {response.status} Server Error: {response.status_text}"
                        error_type = "SERVER_ERROR"
                        if attempt < max_retries:
                            print(f"  Server error detected, will retry...")
                            continue
                        break
                    elif response.status >= 400:
                        error_message = f"HTTP {response.status} Client Error: {response.status_text}"
                        error_type = "CLIENT_ERROR"
                        break

                    # Parse response JSON
                    try:
                        response_data = response.json()

                        if not response_data.get('success', False):
                            error_message = response_data.get('error', 'API returned unsuccessful response')
                            error_type = "API_ERROR"
                            break

                        messages = response_data.get('data', {}).get('messages', [])

                        if not isinstance(messages, list) or len(messages) == 0:
                            error_message = "No messages in response"
                            error_type = "NO_MESSAGES"
                            break

                        # Extract AI messages
                        ai_messages = [msg for msg in messages if msg.get('role') == 'ai']

                        if len(ai_messages) == 0:
                            error_message = "No AI messages in response"
                            error_type = "NO_AI_MESSAGES"
                            break

                        # Get last AI message content
                        last_ai_message = ai_messages[-1]
                        if 'content' in last_ai_message and last_ai_message['content']:
                            final_response = last_ai_message['content']
                            break
                        else:
                            error_message = "AI message has no content"
                            error_type = "EMPTY_CONTENT"
                            break

                    except Exception as parse_error:
                        error_message = f"Error parsing response: {str(parse_error)}"
                        error_type = "PARSE_ERROR"
                        break

            except Exception as timeout_error:
                error_message = f"Timeout waiting for response: {str(timeout_error)}"
                error_type = "TIMEOUT"
                break

            # If we got a successful response, break out of retry loop
            if final_response:
                break

        duration = time.time() - start_time

        if final_response:
            print(f"✓ Response received in {duration:.2f}s")
        else:
            print(f"✗ Failed to get response: {error_message}")

        return self._create_result(
            success=final_response is not None,
            duration=duration,
            response=final_response,
            error=error_message,
            error_type=error_type
        )
    
    def capture_screenshot(self, test_name: str, error_type: str = 'failure') -> Optional[str]:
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
            self.page.screenshot(path=str(screenshot_path))
            print(f"Screenshot saved: {screenshot_path}")
            
            return str(screenshot_path)
        except Exception as e:
            print(f"Failed to capture screenshot: {e}")
            return None
