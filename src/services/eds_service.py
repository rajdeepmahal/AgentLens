"""
EDS Service for headless file upload and parsing.

DEPRECATED WRAPPER: This module provides backward compatibility for existing code.
New code should use src.services.eds.EDSFileProcessor directly.

Legacy Usage (still works):
    service = EDSService()
    result = await service.process_file("document.pdf")

New Usage (preferred):
    from src.services.eds import EDSClient, EDSFileProcessor
    async with EDSClient() as client:
        processor = EDSFileProcessor(client)
        result = await processor.process_file("document.pdf")
"""
import logging
from typing import Dict, Any, Optional
from src.services.eds import EDSClient, EDSFileProcessor

logger = logging.getLogger(__name__)

# Re-export for backward compatibility
from config.mime_types import MIME_TYPE_MAP as MIME_TYPES


class EDSService:
    """
    Backward-compatible wrapper around the new EDS architecture.
    
    This class maintains the original API while delegating to the
    new modular architecture (EDSClient + EDSFileProcessor).
    
    DEPRECATED: New code should use EDSFileProcessor directly.
    This wrapper exists only for backward compatibility with existing code.
    """

    def __init__(self, auth_token: Optional[str] = None):
        """
        Initialize EDS service.
        
        Args:
            auth_token: Optional manual auth token (deprecated, use EDSClient directly)
        """
        self._manual_token = auth_token
        logger.debug("EDSService initialized (using new modular architecture)")

    async def process_file(self, file_path: str) -> Dict[str, Any]:
        """
        Process a file: upload to S3 and parse text.
        
        This method delegates to the new EDSFileProcessor while maintaining
        the original API for backward compatibility.
        
        Args:
            file_path: Path to file to process
        
        Returns:
            Dict with file metadata (same format as before)
        
        Example:
            >>> service = EDSService()
            >>> result = await service.process_file("document.pdf")
            >>> print(result["parsedFileS3Id"])
        """
        # Use new architecture internally
        async with EDSClient(auth_token=self._manual_token) as client:
            processor = EDSFileProcessor(client)
            return await processor.process_file(file_path)

