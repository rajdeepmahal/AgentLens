"""
Test framework pytest fixtures organized by domain
"""
# Import all fixtures so pytest can discover them
from .auth_fixtures import *
from .browser_fixtures import *
from .data_fixtures import *
from .api_fixtures import *

__all__ = [
    # Auth fixtures
    'q4_auth_token',
    'verify_api_availability',
    # API fixtures
    'shared_sync_client',
    # Browser fixtures (sync only)
    'sync_browser',
    'sync_page',
    # Data fixtures
    'testdata_dir',
    'transcripts_dir',
    'test_transcript_path',
    'screenshots_dir',
    'chat_url',
]

