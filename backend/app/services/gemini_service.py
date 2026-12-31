"""Centralized Gemini API client with retry, timeout, validation, rate limiting, and safe logging."""

import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Iterator
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.logging import get_logger

logger = get_logger("gemini_service")

TModel = TypeVar("TModel", bound=BaseModel)


class GeminiNotConfiguredError(AppException):
    """Raised when GEMINI_API_KEY is missing."""

    def __init__(self) -> None:
        super().__init__(
            "GEMINI_API_KEY is not configured. Add your Gemini API key in backend/.env to enable AI features.",
            status_code=503,
            code="GEMINI_NOT_CONFIGURED",
        )


class GeminiServiceError(AppException):
    """Raised when Gemini API calls fail after retries."""

    def __init__(self, message: str = "AI service is temporarily unavailable. Please try again.") -> None:
        super().__init__(
            message,
            status_code=502,
            code="GEMINI_SERVICE_ERROR",
        )


class RateLimitError(AppException):
    """Raised when a user exceeds the per-minute AI request quota."""

    def __init__(self, limit: int) -> None:
        super().__init__(
            f"AI rate limit exceeded ({limit} requests/minute). Please wait briefly and try again.",
            status_code=429,
            code="RATE_LIMIT_EXCEEDED",
        )


_rate_lock = threading.Lock()
_user_request_windows: dict[str, deque[float]] = defaultdict(deque)


def check_user_ai_rate_limit(user_id: uuid.UUID) -> None:
    """Enforce a per-user sliding 60-second rate limit for expensive AI calls."""
    limit = get_settings().AI_RATE_LIMIT_PER_MINUTE
    now = time.monotonic()
    key = str(user_id)

    with _rate_lock:
        window = _user_request_windows[key]
        while window and now - window[0] >= 60.0:
            window.popleft()
        if len(window) >= limit:
            raise RateLimitError(limit)
        window.append(now)


def _get_client() -> genai.Client:
    settings = get_settings()
    api_key = settings.GEMINI_API_KEY.get_secret_value().strip()
    if not api_key:
        raise GeminiNotConfiguredError()

    timeout_ms = int(settings.GEMINI_TIMEOUT_SECONDS * 1000)
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )


def _is_retryable_exception(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(code in msg for code in ("429", "500", "502", "503", "504", "timeout", "unavailable", "resource_exhausted"))


def _is_rate_limit_exception(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "resource_exhausted" in msg or "too many requests" in msg


def _with_retry(fn, *, operation: str):
    settings = get_settings()
    is_embed = operation == "embed_content"
    max_attempts = max(settings.GEMINI_MAX_RETRIES, 4) if is_embed else settings.GEMINI_MAX_RETRIES

    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except GeminiNotConfiguredError:
            raise
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Gemini %s failed on attempt %d/%d (%s)",
                operation,
                attempt,
                max_attempts,
                type(exc).__name__,
            )
            if attempt >= max_attempts or not _is_retryable_exception(exc):
                break
            if is_embed and _is_rate_limit_exception(exc):
                backoff = min(35.0, 5.0 * (2 ** (attempt - 1)))
            else:
                backoff = min(4.0, 0.6 * (2 ** (attempt - 1)))
            time.sleep(backoff)

    err_code = getattr(last_exc, "code", None)
    if _is_rate_limit_exception(last_exc) if last_exc else False:
        detail = "API rate limit / quota exceeded (429). Please retry in a moment."
    elif err_code == 404:
        detail = f"Configured model not available (404). Verify GEMINI_CHAT_MODEL / GEMINI_EMBEDDING_MODEL."
    elif err_code in (401, 403):
        detail = f"Authentication/permission rejected ({err_code}). Verify GEMINI_API_KEY."
    elif err_code:
        detail = f"{type(last_exc).__name__} ({err_code})"
    else:
        detail = type(last_exc).__name__ if last_exc else "unknown error"

    raise GeminiServiceError(f"Gemini {operation} failed: {detail}")


def generate_text(
    prompt: str,
    *,
    system_instruction: str | None = None,
    user_id: uuid.UUID | None = None,
    temperature: float = 0.2,
) -> str:
    """Generate text via Gemini with central retry, timeout, and optional rate limit."""
    if user_id is not None:
        check_user_ai_rate_limit(user_id)

    settings = get_settings()
    client = _get_client()

    config = types.GenerateContentConfig(
        temperature=temperature,
        system_instruction=system_instruction,
    )

    def _call() -> str:
        response = client.models.generate_content(
            model=settings.GEMINI_CHAT_MODEL,
            contents=prompt,
            config=config,
        )
        text = (response.text or "").strip()
        if not text:
            raise GeminiServiceError("Gemini returned an empty response.")
        return text

    return _with_retry(_call, operation="generate_content")


def stream_text(
    prompt: str,
    *,
    system_instruction: str | None = None,
    user_id: uuid.UUID | None = None,
    temperature: float = 0.2,
) -> Iterator[str]:
    """Stream text deltas from Gemini with central rate limiting and error handling."""
    if user_id is not None:
        check_user_ai_rate_limit(user_id)

    settings = get_settings()
    client = _get_client()
    config = types.GenerateContentConfig(
        temperature=temperature,
        system_instruction=system_instruction,
    )

    try:
        for chunk in client.models.generate_content_stream(
            model=settings.GEMINI_CHAT_MODEL,
            contents=prompt,
            config=config,
        ):
            delta = chunk.text or ""
            if delta:
                yield delta
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.warning("Gemini stream_text failed (%s)", type(exc).__name__)
        raise GeminiServiceError(f"Gemini streaming failed: {type(exc).__name__}.") from exc


def generate_json_validated(
    prompt: str,
    schema_cls: type[TModel],
    *,
    system_instruction: str | None = None,
    user_id: uuid.UUID | None = None,
) -> TModel:
    """Request structured JSON from Gemini and validate with Pydantic (retrying once on invalid JSON)."""
    if user_id is not None:
        check_user_ai_rate_limit(user_id)

    settings = get_settings()
    client = _get_client()
    config = types.GenerateContentConfig(
        temperature=0.1,
        response_mime_type="application/json",
        response_schema=schema_cls,
        system_instruction=system_instruction,
    )

    last_error: Exception | None = None
    for attempt in range(2):
        def _call() -> str:
            res = client.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=prompt,
                config=config,
            )
            return (res.text or "").strip()

        raw_json = _with_retry(_call, operation=f"generate_json_attempt_{attempt + 1}")
        try:
            return schema_cls.model_validate_json(raw_json)
        except ValidationError as exc:
            last_error = exc
            logger.warning("Gemini returned invalid JSON for %s on attempt %d", schema_cls.__name__, attempt + 1)

    raise GeminiServiceError(
        f"AI returned invalid structured output after retry: {last_error}"
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Generate embeddings for a list of texts via Gemini embed_content."""
    if not texts:
        return []

    settings = get_settings()
    client = _get_client()
    config = types.EmbedContentConfig(
        output_dimensionality=settings.GEMINI_EMBEDDING_DIMENSION,
    )

    def _call() -> list[list[float]]:
        response = client.models.embed_content(
            model=settings.GEMINI_EMBEDDING_MODEL,
            contents=texts,
            config=config,
        )
        embeddings = response.embeddings or []
        if len(embeddings) != len(texts):
            raise GeminiServiceError("Embedding count returned by Gemini did not match input count.")
        return [list(item.values) for item in embeddings]

    return _with_retry(_call, operation="embed_content")
