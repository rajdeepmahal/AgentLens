"""
Memory API Client

Thin async wrapper around platform-ai-partner-api's `/memory` endpoints
(implemented in agent-sidecar/app/domains/memory). Used by the memory
executor to (1) clear memory before a run and (2) retrieve the final memory
state after a run for the LLM judge.

Endpoint contract (from platform-ai-partner-api/agent-sidecar/app/domains/
memory/controllers/memory_controller.py):

  GET    /memory          → list memories for x-q4-user (paginated)
  DELETE /memory          → delete all memories for x-q4-user
  DELETE /memory/{id}     → delete one specific memory

Auth: every request requires the `x-q4-user` header. When AgentLens reaches
the upstream sidecar through the standard QAgent gateway path, the gateway
injects bearer auth based on the user's session token; we forward the same
bearer token explicitly so the client also works in environments that
expose the sidecar directly.

Design notes:
  * The base URL is derived from the run config's `api_url` (e.g.
    https://connect.dev.q4inc.com/api/ai-partner-api), with a `/memory`
    suffix. Both can be overridden via Settings if a different deployment
    topology requires it.
  * `list_all_memories` auto-paginates so callers get the full set without
    juggling page numbers — memory plans rarely produce more than the
    default 300-item page, but we handle the multi-page case for safety.
  * Network errors and non-2xx responses raise MemoryApiError with enough
    context for the caller (executor) to abort the run cleanly rather than
    silently running on dirty memory.
"""
from __future__ import annotations

import logging
from typing import List, Optional

import httpx

from app.schemas.memory_plans import MemoryStoreItem

logger = logging.getLogger(__name__)


DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_PAGE_LIMIT = 300
MAX_PAGES_SAFETY_CAP = 20  # 20 * 300 = 6000 memories — far beyond any realistic eval


class MemoryApiError(RuntimeError):
    """Raised when the memory API returns an error or is unreachable.

    The memory executor treats any MemoryApiError during pre-run cleanup as a
    fatal abort condition — running an evaluation on uncleaned memory would
    invalidate every downstream verdict.
    """

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class MemoryApiClient:
    """Async client for the agent-sidecar memory endpoints.

    Each instance is bound to a single (base_url, auth_token, test_user_id)
    tuple — i.e. one client per memory run. Construct, use, then await close().
    """

    def __init__(
        self,
        base_url: str,
        auth_token: str,
        test_user_id: str,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if not base_url:
            raise ValueError("MemoryApiClient requires a non-empty base_url")
        if not test_user_id:
            raise ValueError("MemoryApiClient requires a non-empty test_user_id")

        # Strip trailing slash so we can naively concat sub-paths.
        self._base_url = base_url.rstrip("/")
        self._auth_token = auth_token
        self._test_user_id = test_user_id
        self._client = httpx.AsyncClient(timeout=timeout_seconds)

    @property
    def test_user_id(self) -> str:
        return self._test_user_id

    def _headers(self) -> dict:
        headers = {"x-q4-user": self._test_user_id}
        if self._auth_token:
            # Forward the QAgent bearer token so direct sidecar access also works.
            headers["Authorization"] = f"Bearer {self._auth_token}"
        return headers

    def _url(self, path: str = "") -> str:
        # path should already include leading slash if non-empty.
        return f"{self._base_url}/memory{path}"

    async def delete_all_memories(self) -> int:
        """Delete every memory for the test user.

        Returns the number of memories deleted, derived from a list call that
        runs *before* the delete. The API itself returns 204 with no body,
        so without a pre-list we can't tell whether the user already had no
        memories or whether the delete was a no-op — both are valid outcomes
        but the run's setup banner needs to display a count. The pre-list is
        cheap (one paginated request) and gives us that count + a sanity
        check that the user-id is reachable.

        Raises:
            MemoryApiError: on any non-204/200 response or transport error.
        """
        # Step 1: count existing memories so we can return a meaningful number.
        try:
            existing = await self.list_all_memories()
        except MemoryApiError:
            # If the LIST fails, propagate — we can't safely continue.
            raise

        existing_count = len(existing)

        # Step 2: fire the bulk delete. 204 expected; 200 accepted defensively.
        try:
            response = await self._client.delete(
                self._url(),
                headers=self._headers(),
            )
        except httpx.RequestError as e:
            raise MemoryApiError(
                f"DELETE /memory transport error: {e}",
            ) from e

        if response.status_code not in (200, 204):
            raise MemoryApiError(
                f"DELETE /memory returned {response.status_code}: "
                f"{response.text[:500]}",
                status_code=response.status_code,
            )

        logger.info(
            f"Memory cleanup OK for x-q4-user={self._test_user_id}: "
            f"{existing_count} memorie(s) deleted"
        )
        return existing_count

    async def list_all_memories(
        self,
        page_limit: int = DEFAULT_PAGE_LIMIT,
    ) -> List[MemoryStoreItem]:
        """Auto-paginate through GET /memory and return every item.

        Pagination contract (from MemoryListResponse): the response carries
        `page.next_page` (None when no more pages). We follow that link until
        exhaustion, with a safety cap to prevent infinite loops if the upstream
        ever returns a self-referential next_page by mistake.
        """
        items: List[MemoryStoreItem] = []
        page = 1
        for _ in range(MAX_PAGES_SAFETY_CAP):
            try:
                response = await self._client.get(
                    self._url(),
                    headers=self._headers(),
                    params={"page": page, "limit": page_limit},
                )
            except httpx.RequestError as e:
                raise MemoryApiError(
                    f"GET /memory transport error: {e}",
                ) from e

            if response.status_code != 200:
                raise MemoryApiError(
                    f"GET /memory returned {response.status_code}: "
                    f"{response.text[:500]}",
                    status_code=response.status_code,
                )

            try:
                payload = response.json()
            except ValueError as e:
                raise MemoryApiError(
                    f"GET /memory returned invalid JSON: {e}"
                ) from e

            for raw_item in payload.get("items", []):
                # Defensive: coerce content to dict; a malformed upstream may
                # send a string or null. The judge accepts either.
                content = raw_item.get("content")
                if not isinstance(content, dict):
                    content = {"value": content} if content is not None else {}
                # The Node gateway maps the sidecar's snake_case fields to
                # camelCase (see src/mappers/memory.mapper.ts in
                # platform-ai-partner-api). Read camelCase first, then fall
                # back to snake_case so this also works against a sidecar
                # accessed directly (e.g., in unit tests).
                items.append(
                    MemoryStoreItem(
                        memory_id=str(raw_item.get("memoryId") or raw_item.get("memory_id") or ""),
                        content=content,
                        updated_at=str(raw_item.get("updatedAt") or raw_item.get("updated_at") or ""),
                    )
                )

            page_block = payload.get("page", {}) or {}
            next_page = page_block.get("nextPage")
            if next_page is None:
                next_page = page_block.get("next_page")
            # Be defensive: some upstream variants might emit a non-integer
            # next_page (e.g., a URL string) or a non-coercible value. Treat
            # anything that can't be a clean int as "no more pages" rather
            # than letting int() raise a ValueError that would bubble out
            # uncaught and break the run.
            if next_page is not None and not isinstance(next_page, int):
                try:
                    next_page = int(next_page)
                except (TypeError, ValueError):
                    next_page = None
            if next_page is None or next_page == page:
                # next_page == page would be an upstream bug; stop to avoid loop.
                break
            page = next_page

        return items

    async def close(self) -> None:
        """Release the underlying httpx connection pool."""
        await self._client.aclose()

    async def __aenter__(self) -> "MemoryApiClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()


def build_memory_base_url(api_url: str) -> str:
    """Derive the memory API base URL from the standard QAgent api_url.

    The agent-sidecar mounts memory routes at the root with prefix `/memory`.
    AgentLens reaches the sidecar through the existing QAgent gateway path
    (`<env>/api/ai-partner-api`), so memory endpoints live alongside chat
    endpoints under that same root.

    Callers that need a fully custom URL (e.g. talking directly to a sidecar
    instance) should bypass this helper and pass their own base_url to
    MemoryApiClient.
    """
    if not api_url:
        raise ValueError("Cannot derive memory base URL from empty api_url")
    return api_url.rstrip("/")
