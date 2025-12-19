"""
Test data and path fixtures
"""
from pathlib import Path
import pytest


@pytest.fixture(scope="session")
def testdata_dir():
    """Path to testdata directory containing test files"""
    return Path(__file__).parent.parent.parent.parent / 'testdata'


@pytest.fixture(scope="session")
def documents_dir(testdata_dir):
    """Path to documents directory containing test files"""
    return testdata_dir / 'documents'


@pytest.fixture(scope="session")
def test_transcript_path(documents_dir):
    """Path to test transcript PDF file for file upload testing"""
    return documents_dir / 'Transcript_Nov_19_2025_NVIDIA_Corporation_Q3_2026_Earnings_Call.pdf'


@pytest.fixture(scope="session")
def screenshots_dir():
    """Path to screenshots directory for file upload test screenshots"""
    return Path(__file__).parent.parent.parent.parent / 'screenshots'


@pytest.fixture(scope="session")
def chat_url():
    """Chat API endpoint URL for response interception"""
    return '/api/ai-partner-api/chats'

