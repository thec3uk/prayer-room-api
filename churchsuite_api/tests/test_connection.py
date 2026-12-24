from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from churchsuite_api.connection import (
    ApiConnectionError,
    NoApiConnection,
    get_access_token,
    save_tokens,
)
from churchsuite_api.models import ApiConnection

API_CREDENTIALS = dict(
    CHURCHSUITE_API_CLIENT_ID="api-client", CHURCHSUITE_API_CLIENT_SECRET="api-secret"
)


def token_response(status=200, **body):
    response = MagicMock(status_code=status, ok=status < 400)
    response.json.return_value = body
    return response


@override_settings(**API_CREDENTIALS)
class GetAccessTokenTests(TestCase):
    def connect(self, expires_in):
        return ApiConnection.objects.create(
            access_token="access-1",
            refresh_token="refresh-1",
            expires_at=timezone.now() + timedelta(seconds=expires_in),
        )

    def test_raises_when_never_connected(self):
        with self.assertRaises(NoApiConnection):
            get_access_token()

    @patch("churchsuite_api.connection.requests.post")
    def test_returns_stored_token_while_valid(self, mock_post):
        self.connect(expires_in=3600)

        self.assertEqual(get_access_token(), "access-1")
        mock_post.assert_not_called()

    @patch("churchsuite_api.connection.requests.post")
    def test_refreshes_an_expired_token_and_saves_the_new_ones(self, mock_post):
        connection = self.connect(expires_in=-10)
        mock_post.return_value = token_response(
            access_token="access-2", refresh_token="refresh-2", expires_in=3600
        )

        self.assertEqual(get_access_token(), "access-2")

        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["auth"], ("api-client", "api-secret"))
        self.assertEqual(
            kwargs["data"],
            {"grant_type": "refresh_token", "refresh_token": "refresh-1"},
        )
        connection.refresh_from_db()
        self.assertEqual(connection.access_token, "access-2")
        self.assertEqual(connection.refresh_token, "refresh-2")
        self.assertGreater(connection.expires_at, timezone.now())

    @patch("churchsuite_api.connection.requests.post")
    def test_refreshes_shortly_before_expiry(self, mock_post):
        self.connect(expires_in=30)
        mock_post.return_value = token_response(access_token="access-2", expires_in=3600)

        self.assertEqual(get_access_token(), "access-2")

    @patch("churchsuite_api.connection.requests.post")
    def test_keeps_the_refresh_token_when_none_is_returned(self, mock_post):
        connection = self.connect(expires_in=-10)
        mock_post.return_value = token_response(access_token="access-2", expires_in=3600)

        get_access_token()

        connection.refresh_from_db()
        self.assertEqual(connection.refresh_token, "refresh-1")

    @patch("churchsuite_api.connection.requests.post")
    def test_raises_when_the_refresh_is_rejected(self, mock_post):
        self.connect(expires_in=-10)
        mock_post.return_value = token_response(
            status=400, error="invalid_grant", error_description="revoked"
        )

        with self.assertRaises(ApiConnectionError) as raised:
            get_access_token()

        self.assertIn("invalid_grant", str(raised.exception))


class SaveTokensTests(TestCase):
    def test_replaces_any_previous_connection(self):
        old_admin = User.objects.create_user(username="old", is_staff=True)
        new_admin = User.objects.create_user(username="new", is_staff=True)
        save_tokens({"access_token": "a", "refresh_token": "r"}, connected_by=old_admin)

        save_tokens(
            {"access_token": "b", "refresh_token": "s", "expires_in": 3600},
            connected_by=new_admin,
        )

        connection = ApiConnection.objects.get()
        self.assertEqual(connection.access_token, "b")
        self.assertEqual(connection.refresh_token, "s")
        self.assertEqual(connection.connected_by, new_admin)
        self.assertIsNotNone(connection.expires_at)
