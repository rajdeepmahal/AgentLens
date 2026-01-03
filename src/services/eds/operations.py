"""
EDS GraphQL Operations (Queries & Mutations)

Centralized repository of all EDS GraphQL operations.
This module contains all GraphQL query and mutation definitions
for the Q4 Edge Data Service (EDS).

Adding new operations:
1. Add the GraphQL operation string to EDSOperations class
2. Create a service method in the appropriate service class
3. No other changes needed - client.py handles all communication
"""


class EDSOperations:
    """
    Container for EDS GraphQL operation definitions.
    
    All EDS operations are defined here as class attributes.
    This provides a single source of truth and makes it easy
    to find and update operations.
    """
    
    # ========================================================================
    # File Upload Operations
    # ========================================================================
    
    CREATE_UPLOAD_URL = """
    mutation CreateUploadUrl($contentType: String!) {
      createUploadUrl(contentType: $contentType) {
        fileS3Id
        url
      }
    }
    """
    
    PARSE_DOCUMENT = """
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

