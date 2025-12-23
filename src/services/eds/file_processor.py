"""
EDS File Processing Service (Business Logic Layer)

Orchestrates file upload and parsing workflow for EDS.
Handles business logic while delegating HTTP communication to EDSClient.
"""
from pathlib import Path
from typing import Dict, Any
import httpx
import logging
from config.mime_types import get_mime_type
from config.constants import HTTPTimeout
from .client import EDSClient
from .operations import EDSOperations

logger = logging.getLogger(__name__)


class EDSFileProcessor:
    """
    Handles file upload and parsing workflow for EDS.
    
    This is a HIGH-LEVEL service that orchestrates:
    1. File validation
    2. S3 upload coordination
    3. Document parsing
    4. Result formatting
    
    Uses EDSClient for all EDS API communication.
    Delegates HTTP operations to httpx for S3 uploads.
    
    Example:
        >>> async with EDSClient() as client:
        ...     processor = EDSFileProcessor(client)
        ...     result = await processor.process_file("document.pdf")
        ...     print(f"Parsed file ID: {result['parsedFileS3Id']}")
    """
    
    def __init__(self, client: EDSClient):
        """
        Initialize file processor.
        
        Args:
            client: EDSClient instance for GraphQL operations
        """
        self.client = client
    
    async def process_file(self, file_path: str) -> Dict[str, Any]:
        """
        Upload and parse a document file.
        
        Workflow:
        1. Validate file exists
        2. CreateUploadUrl (original file)
        3. S3 PUT (original file)
        4. parseDocument (extract text)
        5. CreateUploadUrl (parsed text)
        6. S3 PUT (parsed text)
        
        Args:
            file_path: Path to file to process
        
        Returns:
            Dict with file metadata:
                - originalFileName: Name of original file
                - originalFileS3Id: S3 ID of original file
                - originalFileType: File extension (without dot)
                - parsedFileS3Id: S3 ID of parsed text
        
        Raises:
            FileNotFoundError: If file doesn't exist
            EDSGraphQLError: If GraphQL operation fails
            httpx.HTTPStatusError: If S3 upload fails
        
        Example:
            >>> result = await processor.process_file("earnings.pdf")
            >>> print(result)
            {
                "originalFileName": "earnings.pdf",
                "originalFileS3Id": "abc123",
                "originalFileType": "pdf",
                "parsedFileS3Id": "def456"
            }
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        mime_type = get_mime_type(path)
        
        # Create HTTP client for S3 uploads (separate from EDS GraphQL client)
        async with httpx.AsyncClient(timeout=HTTPTimeout.S3_UPLOAD) as http_client:
            # Step 1: Get upload URL for original file
            logger.info(f"Creating upload URL for {path.name}")
            upload_data = await self.client.execute(
                "CreateUploadUrl",
                EDSOperations.CREATE_UPLOAD_URL,
                {"contentType": mime_type}
            )
            
            orig_id = upload_data["createUploadUrl"]["fileS3Id"]
            upload_url = upload_data["createUploadUrl"]["url"]
            
            # Step 2: Upload original file to S3
            logger.info(f"Uploading {path.name} to S3 (ID: {orig_id})")
            await self._upload_to_s3(http_client, upload_url, path.read_bytes(), mime_type)
            
            # Step 3: Parse document to extract text
            logger.info(f"Parsing document {orig_id}")
            parse_data = await self.client.execute(
                "parseDocument",
                EDSOperations.PARSE_DOCUMENT,
                {"fileS3Id": orig_id}
            )
            
            extracted_text = self._extract_text(parse_data)
            
            # Step 4: Get upload URL for parsed text
            logger.info("Creating upload URL for parsed text")
            parsed_upload_data = await self.client.execute(
                "CreateUploadUrl",
                EDSOperations.CREATE_UPLOAD_URL,
                {"contentType": "text/plain"}
            )
            
            parsed_id = parsed_upload_data["createUploadUrl"]["fileS3Id"]
            parsed_url = parsed_upload_data["createUploadUrl"]["url"]
            
            # Step 5: Upload parsed text to S3
            logger.info(f"Uploading parsed text to S3 (ID: {parsed_id})")
            await self._upload_to_s3(http_client, parsed_url, extracted_text.encode('utf-8'), "text/plain")
            
            logger.info(f"✓ File processing complete for {path.name}")
            return {
                "originalFileName": path.name,
                "originalFileS3Id": orig_id,
                "originalFileType": path.suffix.lstrip('.'),
                "parsedFileS3Id": parsed_id
            }
    
    @staticmethod
    def _extract_text(parse_data: Dict[str, Any]) -> str:
        """
        Extract text content from parseDocument response.
        
        Args:
            parse_data: Response data from parseDocument mutation
        
        Returns:
            Extracted text (or placeholder if no text found)
        """
        content = parse_data.get("parseDocument", {}).get("content", [])
        
        if not content:
            logger.warning("No text extracted from document")
            return "[No text extracted]"
        
        # Combine all text from content array
        return "\n".join([item["text"] for item in content if item.get("text")])
    
    @staticmethod
    async def _upload_to_s3(
        client: httpx.AsyncClient, 
        url: str, 
        data: bytes, 
        content_type: str
    ):
        """
        Upload data to S3 using a signed URL.
        
        Args:
            client: httpx AsyncClient for making request
            url: S3 signed URL
            data: File data bytes
            content_type: MIME type
        
        Raises:
            httpx.HTTPStatusError: If upload fails
        """
        logger.debug(f"Uploading {len(data)} bytes to S3...")
        response = await client.put(url, content=data, headers={"Content-Type": content_type})
        response.raise_for_status()

