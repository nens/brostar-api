"""GMW calls to the public BRO uitgifteservice."""

import logging

import requests

from api.corrections.client import DEFAULT_TIMEOUT, base_url
from api.corrections.exceptions import (
    BRORequestRejected,
    BROUnavailable,
    ObjectNotFound,
)

logger = logging.getLogger("general")


def fetch_gmw_xml(bro_id: str, full_history: bool) -> str:
    """Return the GMW as the BRO dispatches it.

    Without ``fullHistory`` the BRO returns the current state (GMW_PO). With
    ``fullHistory`` it returns the state at construction plus the data of every
    event (GMW_PPO). The BRO only checks whether the parameter is present, not
    its value.
    """
    url = f"{base_url()}/gm/gmw/v1/objects/{bro_id}"
    params = {"fullHistory": "ja"} if full_history else None

    try:
        response = requests.get(url, params=params, timeout=DEFAULT_TIMEOUT)
    except requests.RequestException as exc:
        logger.warning("BRO request failed for %s: %s", url, exc)
        raise BROUnavailable(
            f"De publieke BRO-uitgifteservice is niet bereikbaar: {exc}"
        ) from exc

    if response.status_code in (400, 404) and "bestaat niet" in response.text:
        raise ObjectNotFound(f"Put {bro_id} bestaat niet in de BRO.")

    if response.status_code >= 400:
        logger.warning(
            "BRO request to %s returned %s: %s",
            url,
            response.status_code,
            response.text[:500],
        )
        message = (
            f"De publieke BRO-uitgifteservice gaf status {response.status_code} terug."
        )
        if response.status_code in {408, 429} or response.status_code >= 500:
            raise BROUnavailable(message)
        raise BRORequestRejected(message)

    return response.text
