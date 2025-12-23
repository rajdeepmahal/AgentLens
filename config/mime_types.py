"""
MIME Type Mappings for File Upload

Centralizes MIME type detection for document processing.
Used by EDS file upload and parsing operations.
"""
from pathlib import Path
from typing import Dict


# ============================================================================
# MIME Type Mapping
# ============================================================================
MIME_TYPE_MAP: Dict[str, str] = {
    # PDF
    ".pdf": "application/pdf",
    
    # Spreadsheets
    ".csv": "text/csv",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    
    # Word Documents
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    
    # Presentations
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    
    # Plain Text
    ".txt": "text/plain",
    
    # JSON
    ".json": "application/json",
    
    # XML
    ".xml": "application/xml",
    
    # HTML
    ".html": "text/html",
    ".htm": "text/html",
}


# Default MIME type for unknown file types
DEFAULT_MIME_TYPE = "application/octet-stream"


# ============================================================================
# Helper Functions
# ============================================================================
def get_mime_type(file_path: str | Path) -> str:
    """
    Get MIME type for a file based on its extension.
    
    Args:
        file_path: Path to file (string or Path object)
    
    Returns:
        MIME type string (e.g., "application/pdf")
        Returns DEFAULT_MIME_TYPE for unknown extensions
    
    Example:
        >>> get_mime_type("document.pdf")
        'application/pdf'
        >>> get_mime_type("unknown.xyz")
        'application/octet-stream'
    """
    path = Path(file_path) if isinstance(file_path, str) else file_path
    extension = path.suffix.lower()
    return MIME_TYPE_MAP.get(extension, DEFAULT_MIME_TYPE)


def is_supported_file_type(file_path: str | Path) -> bool:
    """
    Check if a file type is supported for upload and parsing.
    
    Args:
        file_path: Path to file
    
    Returns:
        True if file type is supported, False otherwise
    
    Example:
        >>> is_supported_file_type("document.pdf")
        True
        >>> is_supported_file_type("unknown.xyz")
        False
    """
    path = Path(file_path) if isinstance(file_path, str) else file_path
    extension = path.suffix.lower()
    return extension in MIME_TYPE_MAP


def get_supported_extensions() -> list[str]:
    """
    Get list of all supported file extensions.
    
    Returns:
        List of supported extensions (e.g., ['.pdf', '.docx', ...])
    """
    return sorted(MIME_TYPE_MAP.keys())


def get_extension_for_mime_type(mime_type: str) -> str | None:
    """
    Get file extension for a MIME type (reverse lookup).
    
    Args:
        mime_type: MIME type string (e.g., "application/pdf")
    
    Returns:
        File extension (e.g., ".pdf") or None if not found
    
    Example:
        >>> get_extension_for_mime_type("application/pdf")
        '.pdf'
        >>> get_extension_for_mime_type("unknown/type")
        None
    """
    for ext, mime in MIME_TYPE_MAP.items():
        if mime == mime_type:
            return ext
    return None

