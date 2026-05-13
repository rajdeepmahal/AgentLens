"""
IR Chat Proxy

Proxies requests to a studio-ir-knowledge deployment server-side to avoid CORS.

Cookie-forwarding strategy
---------------------------
The CSRF endpoint sets a visitor/session cookie on the IR Chat domain.  Because
the browser stores cookies by domain, it cannot re-send those cookies to
subsequent AgentLens-proxied requests (which appear to come from localhost).

Solution: the CSRF proxy endpoint extracts Set-Cookie values and returns them
as a `session_cookies` field in the JSON body.  The frontend stores this string
and sends it back via the `X-IR-Cookies` request header.  The proxy then adds
it to the `Cookie:` header when calling IR Chat.

Routes:
  GET  /api/ir-chat/csrf-token?base_url=<url>
       → { csrf_token, session_cookies }
  POST /api/ir-chat/chat?base_url=<url>
       Headers: X-CSRF-Token, X-IR-Cookies
  POST /api/ir-chat/chat/{conversation_id}/message?base_url=<url>
       Headers: X-CSRF-Token, X-IR-Cookies
"""
import json
import logging
from http.cookies import SimpleCookie
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Request, Response, Query

from app.services.ir_chat_evaluator import evaluate_ir_chat_question
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter()


def _validate_base_url(base_url: str) -> bool:
    try:
        parsed = urlparse(base_url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _extract_cookies(headers: httpx.Headers) -> str:
    """Collect all Set-Cookie values into a single Cookie header string."""
    jar: dict[str, str] = {}
    for value in headers.get_list("set-cookie"):
        try:
            sc = SimpleCookie(value)
            for key, morsel in sc.items():
                jar[key] = morsel.value
        except Exception:
            pass
    return "; ".join(f"{k}={v}" for k, v in jar.items())


def _sse_error(message: str) -> bytes:
    """Emit a properly JSON-encoded SSE error event."""
    payload = json.dumps({"type": "error", "message": message})
    return f"data: {payload}\n\n".encode()


@router.post("/evaluate")
async def proxy_evaluate(request: Request) -> Response:
    """
    Run the LLM judge for a single IR Chat question-response pair.

    Body: { question, response, pass_criteria, expected_behavior, llm_model, llm_api_key }
    Returns: { verdict: "pass" | "fail", reasoning: str }
    """
    try:
        body = await request.json()
    except Exception:
        return Response(status_code=400, content="Invalid JSON body")

    try:
        result = await evaluate_ir_chat_question(
            question=body["question"],
            response=body["response"],
            pass_criteria=body["pass_criteria"],
            expected_behavior=body.get("expected_behavior", ""),
            llm_model=body["llm_model"],
            llm_api_key=body["llm_api_key"],
        )
        return Response(content=json.dumps(result), media_type="application/json")
    except (KeyError, ValueError) as e:
        return Response(status_code=400, content=str(e))
    except RuntimeError as e:
        return Response(status_code=502, content=str(e))
    except Exception as e:
        logger.exception("IR Chat evaluate error")
        return Response(status_code=500, content=str(e))


@router.get("/csrf-token")
async def proxy_csrf_token(
    request: Request,
    base_url: str = Query(...),
) -> Response:
    """
    Fetch CSRF token from the IR Chat backend.

    Returns JSON: { csrf_token: str, session_cookies: str }
    The caller must store session_cookies and send it as X-IR-Cookies on
    subsequent chat requests.
    """
    if not _validate_base_url(base_url):
        return Response(status_code=400, content=f"Invalid base_url: {base_url!r}")

    base = base_url.rstrip("/")

    try:
        async with httpx.AsyncClient(timeout=10.0, verify=False) as client:
            resp = await client.get(
                f"{base}/api/chat/csrf-token",
                follow_redirects=True,
            )
    except httpx.RequestError as e:
        logger.warning(f"IR Chat CSRF fetch failed ({base}): {e}")
        return Response(status_code=502, content=f"Could not reach IR Chat backend: {e}")

    if not resp.is_success:
        return Response(
            status_code=502,
            content=f"IR Chat returned {resp.status_code}: {resp.text[:200]}",
        )

    try:
        data = resp.json()
    except Exception:
        return Response(status_code=502, content=f"Non-JSON CSRF response: {resp.text[:200]}")

    csrf_token = data.get("csrf_token") or data.get("csrfToken") or data.get("token")
    if not csrf_token:
        return Response(status_code=502, content=f"CSRF response missing token field: {data}")

    session_cookies = _extract_cookies(resp.headers)
    logger.info(f"IR Chat CSRF ok ({base}) — cookies: {session_cookies!r}")

    return Response(
        content=json.dumps({"csrf_token": csrf_token, "session_cookies": session_cookies}),
        media_type="application/json",
    )


@router.post("/chat")
async def proxy_chat(
    request: Request,
    base_url: str = Query(...),
) -> StreamingResponse:
    return await _proxy_stream(request, base_url, "/api/chat")


@router.post("/chat/{conversation_id}/message")
async def proxy_message(
    request: Request,
    conversation_id: str,
    base_url: str = Query(...),
) -> StreamingResponse:
    return await _proxy_stream(request, base_url, f"/api/chat/{conversation_id}/message")


async def _proxy_stream(request: Request, base_url: str, path: str) -> Response:
    if not _validate_base_url(base_url):
        return Response(status_code=400, content=f"Invalid base_url: {base_url!r}")

    base = base_url.rstrip("/")
    body = await request.body()
    csrf_token = request.headers.get("x-csrf-token", "")
    # Cookies set by IR Chat during CSRF fetch, forwarded by the frontend
    ir_cookies = request.headers.get("x-ir-cookies", "")

    logger.info(f"IR Chat stream request to {base}{path} csrf={csrf_token!r} cookies={ir_cookies!r}")

    client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=5.0),
        verify=False,
    )

    async def generate():
        try:
            req_headers = {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrf_token,
                "Accept": "text/event-stream",
            }
            if ir_cookies:
                req_headers["Cookie"] = ir_cookies

            async with client.stream(
                "POST",
                f"{base}{path}",
                content=body,
                headers=req_headers,
                follow_redirects=True,
            ) as resp:
                logger.info(
                    f"IR Chat response: status={resp.status_code} "
                    f"content-type={resp.headers.get('content-type', '?')}"
                )
                if resp.status_code >= 400:
                    error_body = await resp.aread()
                    yield _sse_error(
                        f"IR Chat returned {resp.status_code}: {error_body.decode(errors='replace')}"
                    )
                    return
                first = True
                async for chunk in resp.aiter_bytes():
                    if first:
                        logger.info(f"IR Chat SSE first chunk: {chunk[:300]!r}")
                        first = False
                    yield chunk
                if first:
                    logger.warning("IR Chat SSE stream was empty")
                    yield _sse_error("IR Chat returned an empty response")
        except httpx.RequestError as e:
            yield _sse_error(f"Network error reaching IR Chat: {e}")
        finally:
            await client.aclose()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
