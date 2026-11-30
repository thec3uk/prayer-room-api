from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from prayer_room_api.models import Location, PrayerPraiseRequest
from small_groups.models import C3Group, C3GroupMembership


def _add_member(group, user):
    C3GroupMembership.objects.create(
        user=user, group=group, last_synced_at=timezone.now()
    )


class PrayerPraiseRequestMutationLockdownTests(APITestCase):
    """
    Update/partial_update/destroy were never a designed feature on this
    endpoint (the PRD explicitly locked "editing/deleting your own post
    after submission" as out of scope for everyone, not just non-authors),
    but ModelViewSet grants them by default and nothing had disabled them
    -- meaning any group member who could *see* another member's
    group-private request (the queryset only checks membership, not
    authorship) could edit or delete it outright, and an edit on a
    group-visibility request would silently re-run the "skip moderation,
    auto-approve" branch on arbitrary new content.
    """

    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.author = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.other_member = User.objects.create_user(
            username="other", email="other@example.com"
        )
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.author)
        _add_member(self.group, self.other_member)

        self.group_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            created_by=self.author,
            approved_at=timezone.now(),
        )
        self.public_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="public prayer",
            created_by=self.author,
            approved_at=timezone.now(),
        )

    def _detail_url(self, prayer):
        return reverse("prayerpraiserequest-detail", args=[prayer.pk])

    def test_non_author_group_member_cannot_patch_group_request(self):
        self.client.force_authenticate(user=self.other_member)

        response = self.client.patch(
            self._detail_url(self.group_prayer),
            {"content": "hijacked content"},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.group_prayer.refresh_from_db()
        self.assertEqual(self.group_prayer.content, "private group prayer")

    def test_non_author_group_member_cannot_delete_group_request(self):
        self.client.force_authenticate(user=self.other_member)

        response = self.client.delete(self._detail_url(self.group_prayer))

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            PrayerPraiseRequest.objects.filter(pk=self.group_prayer.pk).exists()
        )

    def test_author_also_cannot_patch_own_group_request(self):
        # Editing is out of scope entirely, not just for non-authors.
        self.client.force_authenticate(user=self.author)

        response = self.client.patch(
            self._detail_url(self.group_prayer),
            {"content": "sneaky re-approval"},
            format="json",
        )

        self.assertEqual(response.status_code, 405)

    def test_cannot_patch_or_delete_public_request(self):
        self.client.force_authenticate(user=self.author)

        patch_response = self.client.patch(
            self._detail_url(self.public_prayer), {"content": "x"}, format="json"
        )
        delete_response = self.client.delete(self._detail_url(self.public_prayer))

        self.assertEqual(patch_response.status_code, 405)
        self.assertEqual(delete_response.status_code, 405)

    def test_put_is_also_disallowed(self):
        self.client.force_authenticate(user=self.author)

        response = self.client.put(
            self._detail_url(self.group_prayer),
            {
                "type": "prayer",
                "content": "x",
                "location": self.location.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

    def test_list_create_and_retrieve_still_work(self):
        self.client.force_authenticate(user=self.author)

        list_response = self.client.get(reverse("prayerpraiserequest-list"))
        retrieve_response = self.client.get(self._detail_url(self.public_prayer))

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(retrieve_response.status_code, 200)
