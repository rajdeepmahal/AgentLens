"""
EDS GraphQL Client (Infrastructure Layer)

Generic client for communicating with Q4 Edge Data Service via GraphQL.
Handles authentication, retries, and error handling at the HTTP level.

This is a LOW-LEVEL client - it should NOT contain business logic.
"""
import httpx
import logging
from typing import Dict, Any, Optional
from config.settings import settings
from config.constants import HTTPTimeout, GraphQLSettings

logger = logging.getLogger(__name__)


class EDSGraphQLError(Exception):
    """
    Raised when EDS GraphQL returns errors in the response.
    
    Attributes:
        message: Error message from GraphQL
        errors: Full error list from GraphQL response
    """
    def __init__(self, message: str, errors: list):
        super().__init__(message)
        self.errors = errors


class EDSClient:
    """
    Generic GraphQL client for Q4 Edge Data Service (EDS).
    
    This client handles:
    - GraphQL request/response formatting
    - Authentication headers
    - 401 retry logic with token refresh
    - HTTP error handling
    - GraphQL error extraction
    
    This class should NOT contain business logic. All business logic
    belongs in service classes (e.g., EDSFileProcessor).
    
    Example:
        >>> async with EDSClient() as client:
        ...     result = await client.execute(
        ...         "CreateUploadUrl",
        ...         CREATE_UPLOAD_URL_MUTATION,
        ...         {"contentType": "application/pdf"}
        ...     )
    """
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        auth_token: Optional[str] = None,
        client: Optional[httpx.AsyncClient] = None,
        timeout: float = HTTPTimeout.DEFAULT_API,
        token_refresh_fn=None
    ):
        """
        Initialize EDS client.

        Args:
            base_url: EDS GraphQL endpoint (defaults to settings.BASE_URL/api/eds)
            auth_token: Manual auth token (defaults to settings.ACCESS_TOKEN)
            client: Shared httpx client (optional, creates own if None)
            timeout: Request timeout in seconds
            token_refresh_fn: Optional callback to refresh auth token on 401
        """
        self.base_url = base_url or f"{settings.BASE_URL}/api/eds"
        self._manual_token = auth_token
        self._client = client
        self._own_client = client is None
        self.timeout = timeout
        self._token_refresh_fn = token_refresh_fn
    
    @property
    def headers(self) -> Dict[str, str]:
        """
        Build request headers with latest auth token.
        
        Returns:
            Headers dict with Authorization and Content-Type
        """
        token = self._manual_token or settings.ACCESS_TOKEN
        
        # Ensure Bearer prefix
        if token and not token.startswith("Bearer "):
            token = f"Bearer {token}"
        
        return {
            "Authorization": token or "",
            "Content-Type": "application/json"
        }
    
    async def execute(
        self, 
        operation_name: str,
        query: str, 
        variables: Dict[str, Any],
        retry_on_401: bool = GraphQLSettings.RETRY_ON_401
    ) -> Dict[str, Any]:
        """
        Execute a GraphQL operation.
        
        Args:
            operation_name: Name of the GraphQL operation (for logging)
            query: GraphQL query/mutation string
            variables: Variables for the operation
            retry_on_401: Whether to retry on 401 Unauthorized
        
        Returns:
            Parsed response data (the "data" field from GraphQL response)
        
        Raises:
            EDSGraphQLError: If GraphQL returns errors
            httpx.HTTPStatusError: For non-200 HTTP responses
            httpx.ConnectError: For network connectivity issues
        
        Example:
            >>> data = await client.execute(
            ...     "GetDocument",
            ...     GET_DOCUMENT_QUERY,
            ...     {"id": "abc123"}
            ... )
        """
        # Get or create client
        client = self._client or httpx.AsyncClient(timeout=self.timeout)
        
        try:
            # Build GraphQL payload
            payload = {
                "operationName": operation_name,
                "query": query,
                "variables": variables
            }
            
            logger.debug(f"EDS GraphQL {operation_name}", extra={"variables": variables})
            
            # Execute request
            response = await client.post(self.base_url, json=payload, headers=self.headers)
            
            # Handle 401 with token refresh callback and retry
            if response.status_code == 401 and retry_on_401 and not self._manual_token and self._token_refresh_fn:
                logger.warning(f"EDS returned 401 for {operation_name}. Refreshing token via callback...")
                self._token_refresh_fn()
                return await self.execute(operation_name, query, variables, retry_on_401=False)
            
            # Handle non-200 responses
            if response.status_code != 200:
                logger.error(f"EDS HTTP error {response.status_code}: {response.text}")
                response.raise_for_status()
            
            # Parse response
            data = response.json()
            
            # Check for GraphQL errors
            if "errors" in data:
                error_msg = data["errors"][0]["message"]
                logger.error(f"EDS GraphQL error in {operation_name}: {error_msg}")
                raise EDSGraphQLError(error_msg, errors=data["errors"])
            
            return data.get("data", {})
        
        finally:
            # Only close client if we own it
            if self._own_client and client and not self._client:
                await client.aclose()
    
    async def __aenter__(self):
        """Context manager entry - creates client if needed"""
        if self._own_client and self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - closes client if we own it"""
        if self._own_client and self._client:
            await self._client.aclose()
            self._client = None

