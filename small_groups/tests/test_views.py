from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from small_groups.models import C3Group, C3GroupMembership


def _add_member(group, user):
    C3GroupMembership.objects.create(
        user=user, group=group, last_synced_at=timezone.now()
    )


class C3GroupViewSetTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="jenny", email="jenny@example.com")
        self.client.force_authenticate(user=self.user)

    def test_returns_only_authenticated_users_active_groups(self):
        my_group = C3Group.objects.create(name="My Group", churchsuite_id=1)
        _add_member(my_group, self.user)

        other_group = C3Group.objects.create(name="Other Group", churchsuite_id=2)
        other_user = User.objects.create_user(username="other", email="other@example.com")
        _add_member(other_group, other_user)

        response = self.client.get(reverse("c3group-list"))

        self.assertEqual(response.status_code, 200)
        slugs = [g["slug"] for g in response.data]
        self.assertEqual(slugs, ["my-group"])

    def test_excludes_inactive_groups(self):
        inactive_group = C3Group.objects.create(
            name="Closed Group", churchsuite_id=3, is_active=False
        )
        _add_member(inactive_group, self.user)

        response = self.client.get(reverse("c3group-list"))

        self.assertEqual(response.data, [])

    def test_returns_empty_list_for_user_with_no_groups(self):
        response = self.client.get(reverse("c3group-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(reverse("c3group-list"))

        self.assertEqual(response.status_code, 401)
