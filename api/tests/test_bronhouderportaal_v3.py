from types import SimpleNamespace
from unittest import mock

import pytest
import requests
from django.conf import settings

from api.bro_import import object_import
from api.bro_upload import bronhouderportaal_v3


@pytest.fixture(autouse=True)
def clear_token_cache():
    bronhouderportaal_v3._token_cache.clear()
    bronhouderportaal_v3._failed_logins.clear()
    yield
    bronhouderportaal_v3._token_cache.clear()
    bronhouderportaal_v3._failed_logins.clear()


def _token_response(access_token, refresh_token=None, expires_in=3600):
    response = mock.Mock()
    response.json.return_value = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": expires_in,
    }
    return response


def test_get_access_token_uses_password_grant_and_caches_token():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        return_value=_token_response("access-token", "refresh-token"),
    ) as mock_post:
        token = bronhouderportaal_v3.get_access_token("token-user", "token-password")
        cached_token = bronhouderportaal_v3.get_access_token(
            "token-user", "token-password"
        )

    assert token == cached_token == "access-token"
    mock_post.assert_called_once_with(
        settings.BRONHOUDERPORTAAL_AUTH_URL,
        data={
            "grant_type": "password",
            "client_id": "bhp-api-v3-client",
            "username": "token-user",
            "password": "token-password",
        },
        timeout=30,
    )


def test_get_access_token_refreshes_expired_token():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        side_effect=[
            _token_response("expired-access-token", "refresh-token", expires_in=0),
            _token_response("new-access-token", "new-refresh-token"),
        ],
    ) as mock_post:
        initial_token = bronhouderportaal_v3.get_access_token(
            "token-user", "token-password"
        )
        refreshed_token = bronhouderportaal_v3.get_access_token(
            "token-user", "token-password"
        )

    assert initial_token == "expired-access-token"
    assert refreshed_token == "new-access-token"
    assert mock_post.call_count == 2
    assert mock_post.call_args.kwargs["data"] == {
        "grant_type": "refresh_token",
        "client_id": "bhp-api-v3-client",
        "refresh_token": "refresh-token",
    }


def test_get_access_token_surfaces_token_endpoint_errors():
    response = mock.Mock()
    response.status_code = 401
    response.raise_for_status.side_effect = requests.HTTPError(
        "Unauthorized", response=response
    )
    with (
        mock.patch(
            "api.bro_upload.bronhouderportaal_v3.requests.post",
            return_value=response,
        ),
        pytest.raises(requests.HTTPError),
    ):
        bronhouderportaal_v3.get_access_token("token-user", "token-password")


def test_gmw_importer_uses_bearer_auth_for_bronhouderportaal():
    importer = object_import.GMWObjectImporter(
        bro_id="GMW000000068159",
        data_owner=SimpleNamespace(
            bro_user_token="token-user", bro_user_password="token-password"
        ),
    )
    mock_response = mock.Mock()
    mock_response.raise_for_status = mock.Mock()
    mock_response.content = b'{"transacties":[]}'
    mock_response.json.return_value = {
        "transacties": [{"objectIdBronhouder": "internal-id"}]
    }

    with (
        mock.patch.object(importer.s, "get", return_value=mock_response) as mock_get,
        mock.patch(
            "api.bro_upload.bronhouderportaal_v3._get_token",
            return_value=("test-access-token", True),
        ),
    ):
        internal_id = importer.retrieve_internal_id("GMW000000068159")

    assert internal_id == "internal-id"
    assert mock_get.call_args.kwargs["headers"] == {
        "Authorization": "Bearer test-access-token"
    }


def _http_error_response(status_code):
    response = mock.Mock()
    response.status_code = status_code
    response.ok = False
    response.headers = {}
    response.raise_for_status.side_effect = requests.HTTPError(
        str(status_code), response=response
    )
    return response


def test_token_request_retries_transient_errors():
    with (
        mock.patch(
            "api.bro_upload.bronhouderportaal_v3.requests.post",
            side_effect=[
                _http_error_response(503),
                requests.ConnectionError("boom"),
                _token_response("access-token"),
            ],
        ) as mock_post,
        mock.patch("api.bro_upload.bronhouderportaal_v3.time.sleep") as mock_sleep,
    ):
        token = bronhouderportaal_v3.get_access_token("token-user", "token-password")

    assert token == "access-token"
    assert mock_post.call_count == 3
    assert mock_sleep.call_count == 2


def test_rejected_password_grant_is_not_retried_and_fails_fast_afterwards():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        return_value=_http_error_response(401),
    ) as mock_post:
        for _ in range(2):
            with pytest.raises(requests.HTTPError):
                bronhouderportaal_v3.get_access_token("token-user", "token-password")

    assert mock_post.call_count == 1


def test_invalid_password_grant_does_not_log_at_error_level():
    response = _http_error_response(400)
    response.text = (
        '{"error": "invalid_grant", "error_description": "Invalid user credentials"}'
    )
    response.json.return_value = {
        "error": "invalid_grant",
        "error_description": "Invalid user credentials",
    }

    with (
        mock.patch(
            "api.bro_upload.bronhouderportaal_v3.requests.post",
            return_value=response,
        ),
        mock.patch.object(bronhouderportaal_v3.logger, "error") as mock_error,
        pytest.raises(requests.HTTPError),
    ):
        bronhouderportaal_v3.get_access_token("token-user", "token-password")

    mock_error.assert_not_called()


def test_refresh_keeps_previous_refresh_token_when_omitted():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        side_effect=[
            _token_response("a1", "refresh-token", expires_in=0),
            _token_response("a2", None, expires_in=0),
            _token_response("a3", None),
        ],
    ) as mock_post:
        for _ in range(3):
            bronhouderportaal_v3.get_access_token("token-user", "token-password")

    assert mock_post.call_args.kwargs["data"]["refresh_token"] == "refresh-token"


def test_send_with_bearer_renews_cached_token_on_401():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        side_effect=[
            _token_response("revoked", "refresh-token"),
            _token_response("renewed", "refresh-token"),
        ],
    ):
        bronhouderportaal_v3.get_access_token("token-user", "token-password")
        send = mock.Mock(
            side_effect=[
                SimpleNamespace(status_code=401),
                SimpleNamespace(status_code=200),
            ]
        )
        response = bronhouderportaal_v3.send_with_bearer(
            send, "token-user", "token-password"
        )

    assert response.status_code == 200
    assert [c.args[0]["Authorization"] for c in send.call_args_list] == [
        "Bearer revoked",
        "Bearer renewed",
    ]


def test_send_with_bearer_does_not_retry_401_for_fresh_token():
    with mock.patch(
        "api.bro_upload.bronhouderportaal_v3.requests.post",
        return_value=_token_response("fresh"),
    ):
        send = mock.Mock(return_value=SimpleNamespace(status_code=401))
        response = bronhouderportaal_v3.send_with_bearer(
            send, "token-user", "token-password"
        )

    assert response.status_code == 401
    assert send.call_count == 1
