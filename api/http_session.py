"""Shared HTTP session with automatic retries for outgoing requests."""

from collections.abc import Collection, Mapping

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RETRY_STATUS_CODES = (429, 500, 502, 503, 504)


def create_retry_session(
    *,
    total: int = 5,
    backoff_factor: float = 2,
    status_forcelist: Collection[int] = RETRY_STATUS_CODES,
    allowed_methods: Collection[str] = ("GET",),
    pool_connections: int | None = None,
    pool_maxsize: int | None = None,
    headers: Mapping[str, str] | None = None,
) -> requests.Session:
    """Create a session that retries transient failures with exponential backoff.

    A ``Retry-After`` header is honoured. When the retries run out the last
    response is returned, so callers keep using ``raise_for_status()``.
    Retrying POST or PATCH has to be requested explicitly through
    ``allowed_methods``. Use it as a context manager to close the connections.
    """
    retry = Retry(
        total=total,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
        allowed_methods=allowed_methods,
        raise_on_status=False,
    )
    adapter_options = {}
    if pool_connections is not None:
        adapter_options["pool_connections"] = pool_connections
    if pool_maxsize is not None:
        adapter_options["pool_maxsize"] = pool_maxsize
    adapter = HTTPAdapter(max_retries=retry, **adapter_options)

    session = requests.Session()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    if headers:
        session.headers.update(headers)
    return session
