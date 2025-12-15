"""
Timeout configuration for file upload testing
Adapted from ai-prompt-test/src/framework.py TimeoutConfig class
"""


class FileUploadTimeoutConfig:
    """
    Centralized timeout configuration for file upload operations.
    All timeouts are in milliseconds unless specified otherwise.
    """
    # UI element detection timeouts
    MESSAGE_FAILED_CHECK_MS = 3000  # Time to wait for "Message failed" error
    UI_ELEMENT_TIMEOUT_MS = 30000  # Standard UI element wait (30 sec)
    
    # File parsing timeouts (critical for upload tests)
    FILE_PARSING_MS = 75000  # Max time for file upload + parsing (75 seconds)
    FILE_PARSING_SAFETY_SEC = 90  # Safety timeout for document parsing (seconds)
    
    # Chat response timeouts
    CHAT_RESPONSE_MS = 240000  # Max time to wait for AI response (4 minutes)
    
    # Retry configuration
    MAX_RETRIES = 2  # Number of retries for 500 errors
    RETRY_DELAY_SEC = 3  # Delay between retries
    
    @classmethod
    def to_dict(cls):
        """Export configuration as dictionary for easy inspection"""
        return {
            'message_failed_check_ms': cls.MESSAGE_FAILED_CHECK_MS,
            'ui_element_timeout_ms': cls.UI_ELEMENT_TIMEOUT_MS,
            'file_parsing_ms': cls.FILE_PARSING_MS,
            'file_parsing_safety_sec': cls.FILE_PARSING_SAFETY_SEC,
            'chat_response_ms': cls.CHAT_RESPONSE_MS,
            'max_retries': cls.MAX_RETRIES,
            'retry_delay_sec': cls.RETRY_DELAY_SEC
        }
