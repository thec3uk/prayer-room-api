from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from churchsuite_api.connection import AUTHORIZE_URL
from churchsuite_api.models import ApiConnection


@override_settings(
    CHURCHSUITE_API_CLIENT_ID="api-client", CHURCHSUITE_API_CLIENT_SECRET="api-secret"
)
class ConnectViewsTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="admin", password="pw", is_staff=True
        )

    def start_connect(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("churchsuite-api-connect"), secure=True)
        return response, parse_qs(urlsplit(response["Location"]).query)

    def test_connect_is_staff_only(self):
        member = User.objects.create_user(username="member", password="pw")
        self.client.force_login(member)

        response = self.client.get(reverse("churchsuite-api-connect"), secure=True)

        self.assertEqual(response.status_code, 302)
        self.assertNotIn(AUTHORIZE_URL, response["Location"])

    def test_connect_sends_the_admin_to_churchsuite(self):
        response, query = self.start_connect()

        self.assertTrue(response["Location"].startswith(AUTHORIZE_URL))
        self.assertEqual(query["client_id"], ["api-client"])
        self.assertEqual(query["response_type"], ["code"])
        self.assertIn("offline_access", query["scope"][0].split())
        self.assertEqual(
            query["redirect_uri"],
            ["https://testserver" + reverse("churchsuite-api-callback")],
        )
        self.assertTrue(query["state"][0])

    def test_callback_rejects_a_mismatched_state(self):
        self.start_connect()

        response = self.client.get(
            reverse("churchsuite-api-callback"),
            {"code": "abc", "state": "not-the-one"},
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ApiConnection.objects.exists())

    def test_callback_reports_an_error_from_churchsuite(self):
        _, query = self.start_connect()

        response = self.client.get(
            reverse("churchsuite-api-callback"),
            {"error": "access_denied", "state": query["state"][0]},
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ApiConnection.objects.exists())

    @patch("churchsuite_api.connection.requests.post")
    def test_callback_exchanges_the_code_and_stores_the_connection(self, mock_post):
        _, query = self.start_connect()
        mock_post.return_value = MagicMock(
            status_code=200,
            ok=True,
            json=MagicMock(
                return_value={
                    "access_token": "access-1",
                    "refresh_token": "refresh-1",
                    "expires_in": 3600,
                }
            ),
        )

        response = self.client.get(
            reverse("churchsuite-api-callback"),
            {"code": "abc", "state": query["state"][0]},
            secure=True,
        )

        self.assertEqual(response.status_code, 302)
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["data"]["grant_type"], "authorization_code")
        self.assertEqual(kwargs["data"]["code"], "abc")
        self.assertEqual(kwargs["data"]["redirect_uri"], query["redirect_uri"][0])
        connection = ApiConnection.objects.get()
        self.assertEqual(connection.refresh_token, "refresh-1")
        self.assertEqual(connection.connected_by, self.staff)

    def test_state_cannot_be_reused(self):
        _, query = self.start_connect()
        params = {"error": "access_denied", "state": query["state"][0]}
        self.client.get(reverse("churchsuite-api-callback"), params, secure=True)

        with patch("churchsuite_api.connection.requests.post") as mock_post:
            response = self.client.get(
                reverse("churchsuite-api-callback"),
                {"code": "abc", "state": query["state"][0]},
                secure=True,
            )

        self.assertEqual(response.status_code, 400)
        mock_post.assert_not_called()
