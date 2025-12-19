"""
EDS Service for headless file upload and parsing.
Handles the 3-step sequence: CreateUploadUrl -> physical upload -> parseDocument -> CreateUploadUrl -> physical upload.
"""
import httpx
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from config.settings import settings
from src.test_framework.auth_manager import AuthManager

logger = logging.getLogger(__name__)

# GraphQL Mutations
MUTATION_CREATE_URL = """
mutation CreateUploadUrl($contentType: String!) {
  createUploadUrl(contentType: $contentType) {
    fileS3Id
    url
  }
}
"""

MUTATION_PARSE = """
mutation parseDocument($fileS3Id: String!) {
  parseDocument(fileS3Id: $fileS3Id) {
    fileS3Id
    content {
      text
      label
    }
  }
}
"""

# MIME Types for file types. This is used to determine the content type of the file when uploading to S3.
MIME_TYPES = {
    ".pdf": "application/pdf",
    ".csv": "text/csv",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain"
}

# EDSService class for headless file upload and parsing. This class is used to upload a file to S3 and parse the text from the file.
class EDSService:
    """Handles API-based file parsing without a browser."""

    def __init__(self, auth_token: Optional[str] = None):
        self._manual_token = auth_token
        # EDS endpoint is usually at /api/eds on the base URL
        self.eds_url = f"{settings.BASE_URL}/api/eds"
        logger.info(f"EDS URL: {self.eds_url}")

    @property
    def headers(self) -> Dict[str, str]:
        """Dynamically build headers with the latest token."""
        token = self._manual_token or settings.ACCESS_TOKEN
        
        # Ensure Bearer prefix
        if token and not token.startswith("Bearer "):
            token = f"Bearer {token}"
            
        return {
            "Authorization": token or "",
            "Content-Type": "application/json"
        }

    async def _graphql(self, client: httpx.AsyncClient, name: str, query: str, variables: dict, retry_on_401: bool = True) -> Dict[str, Any]:
        """Execute a GraphQL mutation with automatic retry on 401."""
        payload = {
            "operationName": name,
            "query": query,
            "variables": variables
        }
        
        logger.debug(f"Executing EDS GraphQL {name} with variables: {variables}")
        resp = await client.post(self.eds_url, json=payload, headers=self.headers)
        
        # Reactive Recovery: If we get a 401, refresh token and retry once
        if resp.status_code == 401 and retry_on_401 and not self._manual_token:
            logger.warning(f"EDS GraphQL {name} returned 401. Refreshing token and retrying...")
            AuthManager.refresh_token()
            # Retry the call with the new token
            return await self._graphql(client, name, query, variables, retry_on_401=False)

        if resp.status_code != 200:
            logger.error(f"EDS GraphQL error {resp.status_code}: {resp.text}")
            resp.raise_for_status()
            
        data = resp.json()
        if "errors" in data:
            logger.error(f"EDS GraphQL returned errors: {data['errors']}")
            raise Exception(f"EDS GraphQL error: {data['errors'][0]['message']}")
            
        # Return the data object directly, the caller will handle the specific field
        return data.get("data", {})

    async def _put_to_s3(self, client: httpx.AsyncClient, url: str, data: bytes, content_type: str):
        """Perform physical PUT to S3."""
        logger.debug(f"Uploading {len(data)} bytes to S3...")
        # Note: We don't include our auth token for the S3 PUT as it uses a signed URL
        headers = {"Content-Type": content_type}
        resp = await client.put(url, content=data, headers=headers)
        resp.raise_for_status()

    async def process_file(self, file_path: str) -> Dict[str, Any]:
        """
        Full Execution Sequence:
        1. CreateUploadUrl (Original)
        2. S3 PUT (Original File)
        3. parseDocument (Extract Text)
        4. CreateUploadUrl (Parsed Text)
        5. S3 PUT (Extracted Text String)
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        ext = path.suffix.lower()
        mime_type = MIME_TYPES.get(ext, "application/octet-stream")
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            # Step 1: Create Upload URL for Original File
            logger.info(f"Step 1: Creating upload URL for {path.name}")
            res1 = await self._graphql(client, "CreateUploadUrl", MUTATION_CREATE_URL, {"contentType": mime_type})
            # Handle camelCase field name in response
            upload_data = res1.get("createUploadUrl") or res1
            orig_id = upload_data["fileS3Id"]
            upload_url = upload_data["url"]
            
            # Step 2: Physical Upload to S3
            logger.info(f"Step 2: Uploading original file to S3 (ID: {orig_id})")
            await self._put_to_s3(client, upload_url, path.read_bytes(), mime_type)

            # Step 3: Extract Text via parseDocument
            logger.info(f"Step 3: Parsing document {orig_id}")
            res2 = await self._graphql(client, "parseDocument", MUTATION_PARSE, {"fileS3Id": orig_id})
            parse_data = res2.get("parseDocument") or res2
            
            # Combine all text from content array
            extracted_text = ""
            if parse_data.get("content"):
                extracted_text = "\n".join([item["text"] for item in parse_data["content"] if item.get("text")])
            
            if not extracted_text:
                logger.warning(f"No text extracted from file: {path.name}")
                extracted_text = "[No text extracted]"

            # Step 4: Create Upload URL for Parsed Text (Required for Chat payload)
            logger.info("Step 4: Creating upload URL for parsed text")
            res3 = await self._graphql(client, "CreateUploadUrl", MUTATION_CREATE_URL, {"contentType": "text/plain"})
            upload_data_parsed = res3.get("createUploadUrl") or res3
            parsed_id = upload_data_parsed["fileS3Id"]
            parsed_upload_url = upload_data_parsed["url"]
            
            # Step 5: Upload Text to S3
            logger.info(f"Step 5: Uploading extracted text to S3 (ID: {parsed_id})")
            await self._put_to_s3(client, parsed_upload_url, extracted_text.encode('utf-8'), "text/plain")

            logger.info(f"✓ File processing complete for {path.name}")
            return {
                "originalFileName": path.name,
                "originalFileS3Id": orig_id,
                "originalFileType": ext.replace('.', '') if ext.startswith('.') else ext,
                "parsedFileS3Id": parsed_id
            }

