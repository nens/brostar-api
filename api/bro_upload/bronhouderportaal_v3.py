import hashlib
import logging
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

CLIENT_ID = "bhp-api-v3-client"
TOKEN_REQUEST_TIMEOUT = 30
TOKEN_REQUEST_ATTEMPTS = 3
TOKEN_RETRY_BASE_DELAY = 0.5
TOKEN_RETRY_MAX_DELAY = 10
TRANSIENT_STATUS_CODES = (429, 502, 503, 504)
# After a rejected password grant, fail fast instead of hammering the login endpoint.
FAILED_LOGIN_COOLDOWN = 60


@dataclass
class _CachedToken:
    access_token: str
    refresh_token: str | None
    expires_at: float


_token_cache: dict[str, _CachedToken] = {}
_token_cache_lock = threading.Lock()  # guards the dicts below, never held during I/O
_key_locks: dict[str, threading.Lock] = {}
_failed_logins: dict[str, tuple[float, requests.HTTPError]] = {}


def _key_lock(cache_key: str) -> threading.Lock:
    with _token_cache_lock:
        return _key_locks.setdefault(cache_key, threading.Lock())


def _retry_delay(attempt: int, response: requests.Response | None) -> float:
    retry_after = response.headers.get("Retry-After") if response is not None else None
    try:
        if retry_after is not None:
            return min(float(retry_after), TOKEN_RETRY_MAX_DELAY)
    except (TypeError, ValueError):
        pass
    delay = TOKEN_RETRY_BASE_DELAY * 2**attempt
    return min(delay + random.uniform(0, delay / 2), TOKEN_RETRY_MAX_DELAY)


def _cache_key(token_url: str, username: str, password: str) -> str:
    credentials = f"{token_url}\0{username}\0{password}".encode()
    return hashlib.sha256(credentials).hexdigest()


def _post_token_request(data: dict[str, str]) -> requests.Response:
    """POST to the token endpoint, retrying transient failures with backoff."""
    for attempt in range(TOKEN_REQUEST_ATTEMPTS):
        last_attempt = attempt == TOKEN_REQUEST_ATTEMPTS - 1
        try:
            response = requests.post(
                settings.BRONHOUDERPORTAAL_AUTH_URL,
                data=data,
                timeout=TOKEN_REQUEST_TIMEOUT,
            )
        except (requests.ConnectionError, requests.Timeout) as error:
            if last_attempt:
                raise
            delay = _retry_delay(attempt, None)
            logger.warning("Token request failed (%s); retrying in %.1fs", error, delay)
            time.sleep(delay)
            continue

        if response.status_code in TRANSIENT_STATUS_CODES and not last_attempt:
            delay = _retry_delay(attempt, response)
            logger.warning(
                "Token request returned %s; retrying in %.1fs",
                response.status_code,
                delay,
            )
            time.sleep(delay)
            continue
        return response
    raise AssertionError("unreachable")


def _request_token(
    data: dict[str, str], fallback_refresh_token: str | None = None
) -> _CachedToken:
    response = _post_token_request(data)
    if not response.ok:
        try:
            error_response = response.json()
        except ValueError:
            error_response = None

        is_invalid_grant = (
            response.status_code == 400
            and isinstance(error_response, dict)
            and error_response.get("error") == "invalid_grant"
        )
        log_failure = logger.info if is_invalid_grant else logger.error
        log_failure(
            "Token request (%s) failed: %s %s",
            data.get("grant_type"),
            response.status_code,
            response.text,
        )
    response.raise_for_status()

    token_data = response.json()
    if not isinstance(token_data, dict):
        raise ValueError("Bronhouderportaal returned an invalid token response")

    access_token = token_data.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("Bronhouderportaal token response has no access_token")

    # A refresh response may omit the refresh token; the previous one stays valid.
    refresh_token = token_data.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        refresh_token = fallback_refresh_token

    try:
        expires_in = float(token_data.get("expires_in", 300))
    except (TypeError, ValueError) as error:
        raise ValueError(
            "Bronhouderportaal returned an invalid token expiry"
        ) from error

    refresh_margin = min(30, expires_in * 0.1)
    expires_at = time.monotonic() + max(0, expires_in - refresh_margin)
    return _CachedToken(access_token, refresh_token, expires_at)


def _get_token(token_username: str, token_password: str) -> tuple[str, bool]:
    """Return (access_token, freshly_requested)."""
    token_url = settings.BRONHOUDERPORTAAL_AUTH_URL
    cache_key = _cache_key(token_url, token_username, token_password)

    # One fetch per credential set; other credentials are not blocked by it.
    with _key_lock(cache_key):
        cached_token = _token_cache.get(cache_key)
        if cached_token and cached_token.expires_at > time.monotonic():
            return cached_token.access_token, False

        failed_login = _failed_logins.get(cache_key)
        if failed_login:
            retry_at, error = failed_login
            if retry_at > time.monotonic():
                raise error
            del _failed_logins[cache_key]

        if cached_token and cached_token.refresh_token:
            refresh_data = {
                "grant_type": "refresh_token",
                "client_id": CLIENT_ID,
                "refresh_token": cached_token.refresh_token,
            }
            try:
                new_token = _request_token(refresh_data, cached_token.refresh_token)
            except requests.HTTPError as error:
                if error.response is None or error.response.status_code not in (
                    400,
                    401,
                ):
                    raise
                logger.info(
                    "Bronhouderportaal rejected a refresh token; requesting a new token"
                )
                _token_cache.pop(cache_key, None)
            else:
                _token_cache[cache_key] = new_token
                return new_token.access_token, True

        password_data = {
            "grant_type": "password",
            "client_id": CLIENT_ID,
            "username": token_username,
            "password": token_password,
        }
        try:
            new_token = _request_token(password_data)
        except requests.HTTPError as error:
            if error.response is not None and error.response.status_code in (400, 401):
                _failed_logins[cache_key] = (
                    time.monotonic() + FAILED_LOGIN_COOLDOWN,
                    error,
                )
            raise
        _token_cache[cache_key] = new_token
        return new_token.access_token, True


def get_access_token(token_username: str, token_password: str) -> str:
    """Return a cached v3 access token, refreshing or reacquiring it as needed."""
    return _get_token(token_username, token_password)[0]


def invalidate_token(token_username: str, token_password: str) -> None:
    """Drop the cached access token (e.g. revoked server-side before expiry).

    The refresh token is kept, so the next call refreshes instead of logging in.
    """
    cache_key = _cache_key(
        settings.BRONHOUDERPORTAAL_AUTH_URL, token_username, token_password
    )
    with _key_lock(cache_key):
        cached_token = _token_cache.get(cache_key)
        if cached_token:
            cached_token.expires_at = 0


def get_bearer_headers(token_username: str, token_password: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {get_access_token(token_username, token_password)}"
    }


def send_with_bearer(
    send: Callable[[dict[str, str]], requests.Response],
    token_username: str,
    token_password: str,
) -> requests.Response:
    """Call send(auth_headers); on 401 with a cached token, renew it and retry once.

    A 401 on a freshly requested token is returned as is (no permission, not expiry).
    """
    token, fresh = _get_token(token_username, token_password)
    response = send({"Authorization": f"Bearer {token}"})
    if response.status_code == 401 and not fresh:
        logger.info("Bronhouderportaal returned 401 for a cached token; renewing it")
        invalidate_token(token_username, token_password)
        token, _ = _get_token(token_username, token_password)
        response = send({"Authorization": f"Bearer {token}"})
    return response
