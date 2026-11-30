from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from prayer_room_api.models import UserProfile


def _me_url():
    return reverse("user-profile-me")


class UserProfileMeTests(APITestCase):
    def setUp(self):
        self.client = APIClient()

    def test_returns_full_name_when_set(self):
        user = User.objects.create_user(
            username="jmiller23", first_name="Jenny", last_name="Miller"
        )
        self.client.force_authenticate(user=user)

        response = self.client.get(_me_url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Jenny Miller")

    def test_falls_back_to_username_when_no_name_set(self):
        user = User.objects.create_user(username="jmiller23")
        self.client.force_authenticate(user=user)

        response = self.client.get(_me_url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "jmiller23")

    def test_creates_a_profile_on_first_call(self):
        user = User.objects.create_user(username="jmiller23")
        self.client.force_authenticate(user=user)
        self.assertFalse(UserProfile.objects.filter(user=user).exists())

        response = self.client.get(_me_url())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_returns_saved_preferences(self):
        user = User.objects.create_user(username="jmiller23")
        UserProfile.objects.create(
            user=user,
            enable_digest_notifications=True,
            enable_response_notifications=False,
        )
        self.client.force_authenticate(user=user)

        response = self.client.get(_me_url())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["enable_digest_notifications"])
        self.assertFalse(response.data["enable_response_notifications"])

    def test_requires_authentication(self):
        response = self.client.get(_me_url())

        self.assertEqual(response.status_code, 401)
