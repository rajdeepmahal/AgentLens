"""
Tests for MemoryApiClient — the thin async wrapper around the
agent-sidecar's `/memory` endpoints.

Given:  a constructed client bound to a test x-q4-user
When:   the client makes DELETE/GET requests via httpx.AsyncClient
Then:   it forwards the right headers, paginates correctly, and surfaces
        errors as MemoryApiError with status codes intact.

httpx is mocked at the AsyncClient method level (not via httpx.MockTransport)
so the tests can assert on outbound request shape without spinning up a
real HTTP roundtrip.
"""
from __future__ import annotations

import os
import sys
from unittest.mock import AsyncMock, patch

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.memory_api_client import (
    MemoryApiClient,
    MemoryApiError,
    build_memory_base_url,
)


def _mock_response(status_code: int, json_body: dict | None = None, text: str = "") -> httpx.Response:
    """Build a real httpx.Response object with a synthetic status + body.

    Using a real Response (not a Mock) means .json() / .text behave the way
    the production code expects — including throwing ValueError on malformed
    JSON, which we test below.
    """
    if json_body is not None:
        import json as _json
        content = _json.dumps(json_body).encode()
    else:
        content = text.encode()
    return httpx.Response(
        status_code=status_code,
        content=content,
        headers={"content-type": "application/json"} if json_body is not None else {},
        request=httpx.Request("GET", "https://test.local/memory"),
    )


@pytest.mark.asyncio
async def test_build_memory_base_url_strips_trailing_slash():
    """Given an api_url with a trailing slash, when building the base URL,
    then the trailing slash is stripped."""
    assert build_memory_base_url("https://x.com/api/") == "https://x.com/api"
    assert build_memory_base_url("https://x.com/api") == "https://x.com/api"


@pytest.mark.asyncio
async def test_build_memory_base_url_rejects_empty():
    """Given an empty api_url, when building the base URL,
    then ValueError is raised so the executor fails fast."""
    with pytest.raises(ValueError):
        build_memory_base_url("")


@pytest.mark.asyncio
async def test_constructor_rejects_missing_inputs():
    """Given missing base_url or test_user_id, when constructing,
    then ValueError is raised — these are non-negotiable."""
    with pytest.raises(ValueError):
        MemoryApiClient(base_url="", auth_token="t", test_user_id="u")
    with pytest.raises(ValueError):
        MemoryApiClient(base_url="https://x", auth_token="t", test_user_id="")


@pytest.mark.asyncio
async def test_headers_include_user_and_bearer():
    """Given an auth token and a test user-id, when assembling headers,
    then both x-q4-user and Authorization are populated."""
    client = MemoryApiClient("https://x.com", "tok-xyz", "agentlens-eval-1")
    headers = client._headers()
    assert headers["x-q4-user"] == "agentlens-eval-1"
    assert headers["Authorization"] == "Bearer tok-xyz"
    await client.close()


@pytest.mark.asyncio
async def test_headers_omit_authorization_when_no_token():
    """Given no auth token, when assembling headers,
    then Authorization is omitted (some deployments may not need it)."""
    client = MemoryApiClient("https://x.com", "", "agentlens-eval-1")
    headers = client._headers()
    assert headers["x-q4-user"] == "agentlens-eval-1"
    assert "Authorization" not in headers
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_single_page():
    """Given a single-page response, when listing,
    then all items are parsed into MemoryStoreItem."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    body = {
        "user_id": "user-1",
        "items": [
            {"memory_id": "m1", "content": {"name": "Sarah"}, "updated_at": "2026-04-30T10:00:00Z"},
            {"memory_id": "m2", "content": {"role": "PM"}, "updated_at": "2026-04-30T10:05:00Z"},
        ],
        "page": {"limit": 300, "current_page": 1, "next_page": None, "total_count": 2},
        "count": 2,
    }
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, body))):
        items = await client.list_all_memories()
    assert len(items) == 2
    assert items[0].memory_id == "m1"
    assert items[0].content == {"name": "Sarah"}
    assert items[1].content == {"role": "PM"}
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_paginates():
    """Given a multi-page response, when listing,
    then the client follows next_page until None and returns all items."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    page1 = {
        "items": [{"memory_id": "m1", "content": {"a": 1}, "updated_at": "t1"}],
        "page": {"limit": 1, "current_page": 1, "next_page": 2, "total_count": 2},
        "count": 1,
        "user_id": "user-1",
    }
    page2 = {
        "items": [{"memory_id": "m2", "content": {"b": 2}, "updated_at": "t2"}],
        "page": {"limit": 1, "current_page": 2, "next_page": None, "total_count": 2},
        "count": 1,
        "user_id": "user-1",
    }
    responses = [_mock_response(200, page1), _mock_response(200, page2)]
    mock_get = AsyncMock(side_effect=responses)
    with patch.object(client._client, "get", new=mock_get):
        items = await client.list_all_memories(page_limit=1)
    assert len(items) == 2
    assert {i.memory_id for i in items} == {"m1", "m2"}
    # Ensure pagination params on the second call were page=2
    second_call_params = mock_get.call_args_list[1].kwargs["params"]
    assert second_call_params["page"] == 2
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_handles_camelcase_real_gateway_shape():
    """Given the real platform-ai-partner-api response shape (camelCase
    memoryId, updatedAt, nextPage), when listing, then the client correctly
    extracts every item. This is the live-environment shape — verified
    via curl against connect.dev.q4inc.com/api/ai-partner-api/memory."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    body = {
        "userId": "user-1",
        "items": [
            {"memoryId": "m1-camel", "content": {"text": "x"}, "updatedAt": "2026-04-29T20:21:00+00:00"},
            {"memoryId": "m2-camel", "content": {"text": "y"}, "updatedAt": "2026-04-29T20:20:58+00:00"},
        ],
        "page": {"limit": 300, "currentPage": 1, "nextPage": None, "totalCount": 2},
        "count": 2,
    }
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, body))):
        items = await client.list_all_memories()
    assert len(items) == 2
    # The fix: memoryId must populate memory_id, updatedAt must populate updated_at.
    assert {i.memory_id for i in items} == {"m1-camel", "m2-camel"}
    assert items[0].updated_at == "2026-04-29T20:21:00+00:00"
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_paginates_with_camelcase_next_page():
    """Given a real-gateway-shaped multi-page response (nextPage in camelCase),
    when listing, then the client follows the link until exhausted."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    page1 = {
        "items": [{"memoryId": "m1", "content": {"a": 1}, "updatedAt": "t1"}],
        "page": {"limit": 1, "currentPage": 1, "nextPage": 2, "totalCount": 2},
        "count": 1,
        "userId": "user-1",
    }
    page2 = {
        "items": [{"memoryId": "m2", "content": {"b": 2}, "updatedAt": "t2"}],
        "page": {"limit": 1, "currentPage": 2, "nextPage": None, "totalCount": 2},
        "count": 1,
        "userId": "user-1",
    }
    responses = [_mock_response(200, page1), _mock_response(200, page2)]
    mock_get = AsyncMock(side_effect=responses)
    with patch.object(client._client, "get", new=mock_get):
        items = await client.list_all_memories(page_limit=1)
    assert {i.memory_id for i in items} == {"m1", "m2"}
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_treats_string_next_page_as_terminal():
    """Given upstream returns nextPage as a non-numeric string (e.g., a
    URL or a sentinel), when listing, then the client treats it as "no
    more pages" rather than raising ValueError on the int() cast.

    This was a real risk: the previous code had `page = int(next_page)`
    which would crash on `nextPage: "https://..."` from an unexpected
    upstream variant."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    body = {
        "items": [{"memoryId": "m1", "content": {"a": 1}, "updatedAt": "t"}],
        "page": {"limit": 1, "currentPage": 1,
                 # Non-numeric string — should be treated as terminal.
                 "nextPage": "https://x.com/memory?page=2",
                 "totalCount": 99},
        "count": 1,
        "userId": "u",
    }
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, body))):
        items = await client.list_all_memories()
    # Non-int nextPage → stop after page 1, return what we have.
    assert len(items) == 1
    assert items[0].memory_id == "m1"
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_self_referential_next_page_safety():
    """Given an upstream that returns next_page == current_page (a bug),
    when listing, then the client stops after one page rather than looping."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    body = {
        "items": [{"memory_id": "m1", "content": {"a": 1}, "updated_at": "t"}],
        # next_page == current_page would be an upstream bug; the client must guard.
        "page": {"limit": 1, "current_page": 1, "next_page": 1, "total_count": 99},
        "count": 1,
        "user_id": "u",
    }
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, body))):
        items = await client.list_all_memories()
    assert len(items) == 1
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_coerces_non_dict_content():
    """Given upstream content that is a string (malformed), when listing,
    then it is coerced into {'value': <str>} so downstream code never breaks."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    body = {
        "items": [
            {"memory_id": "m1", "content": "string-instead-of-dict", "updated_at": "t"},
            {"memory_id": "m2", "content": None, "updated_at": "t2"},
        ],
        "page": {"limit": 300, "current_page": 1, "next_page": None, "total_count": 2},
        "count": 2,
        "user_id": "u",
    }
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, body))):
        items = await client.list_all_memories()
    assert items[0].content == {"value": "string-instead-of-dict"}
    assert items[1].content == {}
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_non_200_raises():
    """Given a 500 response, when listing,
    then MemoryApiError is raised carrying the status code."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(500, text="upstream broken"))):
        with pytest.raises(MemoryApiError) as exc:
            await client.list_all_memories()
    assert exc.value.status_code == 500
    assert "upstream broken" in str(exc.value)
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_transport_error_raises():
    """Given a network failure, when listing,
    then MemoryApiError wraps the transport error (no status code)."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")

    async def boom(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    with patch.object(client._client, "get", new=boom):
        with pytest.raises(MemoryApiError) as exc:
            await client.list_all_memories()
    assert exc.value.status_code is None
    assert "transport error" in str(exc.value).lower()
    await client.close()


@pytest.mark.asyncio
async def test_list_all_memories_invalid_json_raises():
    """Given a 200 response with malformed JSON, when listing,
    then MemoryApiError is raised — not silently dropped."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    bad_response = httpx.Response(
        status_code=200,
        content=b"not-json",
        request=httpx.Request("GET", "https://x.com/memory"),
    )
    with patch.object(client._client, "get", new=AsyncMock(return_value=bad_response)):
        with pytest.raises(MemoryApiError):
            await client.list_all_memories()
    await client.close()


@pytest.mark.asyncio
async def test_delete_all_returns_existing_count():
    """Given 3 existing memories, when delete_all is called,
    then it returns 3 (the count from the pre-list) and DELETE was fired."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    list_body = {
        "items": [
            {"memory_id": f"m{i}", "content": {"i": i}, "updated_at": "t"}
            for i in range(3)
        ],
        "page": {"limit": 300, "current_page": 1, "next_page": None, "total_count": 3},
        "count": 3,
        "user_id": "u",
    }
    delete_response = httpx.Response(
        status_code=204,
        request=httpx.Request("DELETE", "https://x.com/memory"),
    )
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, list_body))), \
         patch.object(client._client, "delete", new=AsyncMock(return_value=delete_response)) as mock_del:
        count = await client.delete_all_memories()
    assert count == 3
    mock_del.assert_awaited_once()
    # The DELETE must carry x-q4-user
    delete_call_headers = mock_del.call_args.kwargs["headers"]
    assert delete_call_headers["x-q4-user"] == "user-1"
    await client.close()


@pytest.mark.asyncio
async def test_delete_all_when_empty_returns_zero():
    """Given the user has no memories, when delete_all is called,
    then it returns 0 (a valid 'already clean' state) without raising."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    empty_list = {
        "items": [],
        "page": {"limit": 300, "current_page": 1, "next_page": None, "total_count": 0},
        "count": 0,
        "user_id": "u",
    }
    delete_response = httpx.Response(
        status_code=204,
        request=httpx.Request("DELETE", "https://x.com/memory"),
    )
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, empty_list))), \
         patch.object(client._client, "delete", new=AsyncMock(return_value=delete_response)):
        count = await client.delete_all_memories()
    assert count == 0
    await client.close()


@pytest.mark.asyncio
async def test_delete_all_non_204_raises():
    """Given DELETE returns 500, when delete_all is called,
    then MemoryApiError is raised so the executor can abort the run."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    list_body = {
        "items": [],
        "page": {"limit": 300, "current_page": 1, "next_page": None, "total_count": 0},
        "count": 0,
        "user_id": "u",
    }
    bad_delete = httpx.Response(
        status_code=500,
        content=b"server error",
        request=httpx.Request("DELETE", "https://x.com/memory"),
    )
    with patch.object(client._client, "get", new=AsyncMock(return_value=_mock_response(200, list_body))), \
         patch.object(client._client, "delete", new=AsyncMock(return_value=bad_delete)):
        with pytest.raises(MemoryApiError) as exc:
            await client.delete_all_memories()
    assert exc.value.status_code == 500
    await client.close()


@pytest.mark.asyncio
async def test_delete_all_propagates_list_failure():
    """Given the pre-list call fails, when delete_all is called,
    then MemoryApiError propagates and DELETE is NOT fired (avoid blind delete)."""
    client = MemoryApiClient("https://x.com", "tok", "user-1")
    bad_list = httpx.Response(
        status_code=403,
        content=b"forbidden",
        request=httpx.Request("GET", "https://x.com/memory"),
    )
    delete_mock = AsyncMock()
    with patch.object(client._client, "get", new=AsyncMock(return_value=bad_list)), \
         patch.object(client._client, "delete", new=delete_mock):
        with pytest.raises(MemoryApiError):
            await client.delete_all_memories()
    delete_mock.assert_not_awaited()
    await client.close()


@pytest.mark.asyncio
async def test_async_context_manager_closes_client():
    """Given the client used as an async context manager, when the block exits,
    then the underlying httpx.AsyncClient is closed."""
    async with MemoryApiClient("https://x.com", "tok", "user-1") as client:
        assert client.test_user_id == "user-1"
    # After exit, the underlying client should be closed — accessing it should
    # not raise, but is_closed reflects state.
    assert client._client.is_closed
