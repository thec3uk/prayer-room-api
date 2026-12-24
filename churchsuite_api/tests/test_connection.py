from datetime import timedelta
from unittest.mock import MagicMock, patch

from allauth.socialaccount.models import SocialAccount, SocialToken
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from churchsuite_api.connection import (
    API_PROVIDER_ID,
    ApiConnectionError,
    NoApiConnection,
    get_access_token,
)

API_CREDENTIALS = dict(
    CHURCHSUITE_API_CLIENT_ID="api-client", CHURCHSUITE_API_CLIENT_SECRET="api-secret"
)


def token_response(status=200, **body):
    response = MagicMock(status_code=status, ok=status < 400)
    response.json.return_value = body
    return response


def connect_api(user, expires_in, token="access-1", refresh="refresh-1", last_login=None):
    """What allauth stores when a staff admin connects the API app."""
    account = SocialAccount.objects.create(
        user=user, provider=API_PROVIDER_ID, uid=f"api-{user.pk}", extra_data={}
    )
    if last_login:
        SocialAccount.objects.filter(pk=account.pk).update(last_login=last_login)
    return SocialToken.objects.create(
        account=account,
        token=token,
        token_secret=refresh,
        expires_at=timezone.now() + timedelta(seconds=expires_in),
    )


@override_settings(**API_CREDENTIALS)
class GetAccessTokenTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", is_staff=True)

    def test_raises_when_never_connected(self):
        with self.assertRaises(NoApiConnection):
            get_access_token()

    def test_ignores_connections_from_non_staff(self):
        member = User.objects.create_user(username="member")
        connect_api(member, expires_in=3600)

        with self.assertRaises(NoApiConnection):
            get_access_token()

    def test_ignores_member_login_tokens(self):
        account = SocialAccount.objects.create(
            user=self.admin, provider="churchsuite", uid="login-1", extra_data={}
        )
        SocialToken.objects.create(account=account, token="member-token")

        with self.assertRaises(NoApiConnection):
            get_access_token()

    @patch("churchsuite_api.connection.requests.post")
    def test_returns_stored_token_while_valid(self, mock_post):
        connect_api(self.admin, expires_in=3600)

        self.assertEqual(get_access_token(), "access-1")
        mock_post.assert_not_called()

    @patch("churchsuite_api.connection.requests.post")
    def test_uses_the_most_recently_connected_admin(self, mock_post):
        other = User.objects.create_user(username="other", is_staff=True)
        connect_api(
            other,
            expires_in=3600,
            token="older",
            last_login=timezone.now() - timedelta(days=30),
        )
        connect_api(self.admin, expires_in=3600, token="newer")

        self.assertEqual(get_access_token(), "newer")

    @patch("churchsuite_api.connection.requests.post")
    def test_refreshes_an_expired_token_and_saves_the_new_ones(self, mock_post):
        stored = connect_api(self.admin, expires_in=-10)
        mock_post.return_value = token_response(
            access_token="access-2", refresh_token="refresh-2", expires_in=3600
        )

        self.assertEqual(get_access_token(), "access-2")

        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["auth"], ("api-client", "api-secret"))
        self.assertEqual(
            kwargs["data"], {"grant_type": "refresh_token", "refresh_token": "refresh-1"}
        )
        stored.refresh_from_db()
        self.assertEqual(stored.token, "access-2")
        self.assertEqual(stored.token_secret, "refresh-2")
        self.assertGreater(stored.expires_at, timezone.now())

    @patch("churchsuite_api.connection.requests.post")
    def test_refreshes_shortly_before_expiry(self, mock_post):
        connect_api(self.admin, expires_in=30)
        mock_post.return_value = token_response(access_token="access-2", expires_in=3600)

        self.assertEqual(get_access_token(), "access-2")

    @patch("churchsuite_api.connection.requests.post")
    def test_keeps_the_refresh_token_when_none_is_returned(self, mock_post):
        stored = connect_api(self.admin, expires_in=-10)
        mock_post.return_value = token_response(access_token="access-2", expires_in=3600)

        get_access_token()

        stored.refresh_from_db()
        self.assertEqual(stored.token_secret, "refresh-1")

    @patch("churchsuite_api.connection.requests.post")
    def test_raises_when_the_refresh_is_rejected(self, mock_post):
        connect_api(self.admin, expires_in=-10)
        mock_post.return_value = token_response(
            status=400, error="invalid_grant", error_description="revoked"
        )

        with self.assertRaises(ApiConnectionError) as raised:
            get_access_token()

        self.assertIn("invalid_grant", str(raised.exception))
