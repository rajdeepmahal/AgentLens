"""
EDS Services Module

Provides a clean API for interacting with Q4 Edge Data Service:
- EDSClient: Low-level GraphQL client
- EDSFileProcessor: File upload and parsing
- EDSOperations: GraphQL operation definitions
- EDSGraphQLError: Exception for GraphQL errors

Example Usage:
    # File upload and parsing
    async with EDSClient() as client:
        processor = EDSFileProcessor(client)
        result = await processor.process_file("document.pdf")
        print(f"Parsed: {result['parsedFileS3Id']}")
    
    # Or use the legacy EDSService wrapper (backward compatibility)
    from src.services.eds_service import EDSService
    service = EDSService()
    result = await service.process_file("document.pdf")
"""
from .client import EDSClient, EDSGraphQLError
from .file_processor import EDSFileProcessor
from .operations import EDSOperations

__all__ = [
    "EDSClient",
    "EDSGraphQLError",
    "EDSFileProcessor",
    "EDSOperations",
]

