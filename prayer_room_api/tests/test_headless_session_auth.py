from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from prayer_room_api.models import Location, PrayerPraiseRequest


class XSessionTokenAuthenticationTests(APITestCase):
    """
    allauth headless "app" clients authenticate via an X-Session-Token
    header rather than a cookie or a DRF authtoken. Confirms the ready-made
    allauth.headless.contrib.rest_framework.authentication.
    XSessionTokenAuthentication class, once added to authentication_classes,
    actually resolves a real Django session to the real user -- not just
    that it's importable.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            username="jenny", email="jenny@example.com", password="testpass123"
        )
        self.location = Location.objects.create(name="Main", slug="main")

    def _real_session_token_for_user(self):
        # Log in via the plain Django test Client so SessionMiddleware
        # actually creates a real session row, then hand back its key --
        # that key is exactly what allauth's default SessionTokenStrategy
        # uses as the "X-Session-Token" value.
        client = Client()
        client.login(username=self.user.username, password="testpass123")
        session_key = client.cookies["sessionid"].value
        self.assertTrue(session_key)
        return session_key

    def test_x_session_token_header_authenticates_as_the_real_user(self):
        token = self._real_session_token_for_user()
        prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="hi",
            created_by=self.user,
            approved_at=timezone.now(),
        )

        api_client = APIClient()
        response = api_client.get(
            reverse("prayerpraiserequest-detail", args=[prayer.pk]),
            HTTP_X_SESSION_TOKEN=token,
        )

        self.assertEqual(response.status_code, 200)

    def test_missing_or_invalid_session_token_is_unauthenticated(self):
        api_client = APIClient()

        response = api_client.get(
            reverse("prayerpraiserequest-list"),
            HTTP_X_SESSION_TOKEN="not-a-real-session-key",
        )

        # Unchanged from before this authenticator was added: DRF picks the
        # WWW-Authenticate header (and thus 401 vs 403) from the first
        # configured authenticator -- TokenAuthentication -- which still
        # yields 401 here.
        self.assertEqual(response.status_code, 401)
