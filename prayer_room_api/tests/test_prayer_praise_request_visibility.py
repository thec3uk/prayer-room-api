from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from prayer_room_api.models import BannedWord, Location, PrayerPraiseRequest
from small_groups.models import C3Group, C3GroupMembership


def _add_member(group, user):
    C3GroupMembership.objects.create(
        user=user, group=group, last_synced_at=timezone.now()
    )


class PrayerPraiseRequestModelVisibilityTests(APITestCase):
    def test_visibility_defaults_to_public(self):
        location = Location.objects.create(name="Main", slug="main")
        prayer = PrayerPraiseRequest.objects.create(location=location, content="hi")
        self.assertEqual(prayer.visibility, PrayerPraiseRequest.Visibility.PUBLIC)
        self.assertIsNone(prayer.group)


class PrayerPraiseRequestGroupCreateTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.user = User.objects.create_user(username="jenny", email="jenny@example.com")
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.user)
        self.client.force_authenticate(user=self.user)

    def test_group_member_creates_group_request_instantly_approved(self):
        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "please pray for me",
                "location": self.location.pk,
                "visibility": "group",
                "group": self.group.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        prayer = PrayerPraiseRequest.objects.get(pk=response.data["id"])
        self.assertIsNotNone(prayer.approved_at)
        self.assertIsNone(prayer.flagged_at)
        self.assertIsNone(prayer.archived_at)

    def test_group_request_skips_banned_word_moderation(self):
        BannedWord.objects.create(
            word="badword", auto_action=BannedWord.AutoActionChoices.flag
        )

        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "this contains badword in it",
                "location": self.location.pk,
                "visibility": "group",
                "group": self.group.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        prayer = PrayerPraiseRequest.objects.get(pk=response.data["id"])
        self.assertIsNone(prayer.flagged_at)
        self.assertIsNotNone(prayer.approved_at)

    def test_public_request_still_requires_banned_word_moderation(self):
        BannedWord.objects.create(
            word="badword", auto_action=BannedWord.AutoActionChoices.flag
        )

        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "this contains badword in it",
                "location": self.location.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        prayer = PrayerPraiseRequest.objects.get(pk=response.data["id"])
        self.assertIsNotNone(prayer.flagged_at)
        self.assertIsNone(prayer.approved_at)

    def test_cannot_create_group_request_for_group_not_a_member_of(self):
        other_group = C3Group.objects.create(name="Other Group", churchsuite_id=2)

        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "please pray for me",
                "location": self.location.pk,
                "visibility": "group",
                "group": other_group.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_group_visibility_requires_group_field(self):
        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "please pray for me",
                "location": self.location.pk,
                "visibility": "group",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_public_request_still_requires_location(self):
        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "please pray for me",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)


class PrayerPraiseRequestGroupListTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.member = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.non_member = User.objects.create_user(
            username="other", email="other@example.com"
        )
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.member)

        self.group_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            approved_at=timezone.now(),
        )
        self.public_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="public prayer",
            visibility=PrayerPraiseRequest.Visibility.PUBLIC,
            approved_at=timezone.now(),
        )

    def test_member_sees_group_wall_via_group_slug(self):
        self.client.force_authenticate(user=self.member)

        response = self.client.get(
            reverse("prayerpraiserequest-list"), {"group": self.group.slug}
        )

        ids = [p["id"] for p in response.data]
        self.assertEqual(ids, [self.group_prayer.pk])

    def test_non_member_sees_nothing_for_group_slug(self):
        self.client.force_authenticate(user=self.non_member)

        response = self.client.get(
            reverse("prayerpraiserequest-list"), {"group": self.group.slug}
        )

        self.assertEqual(response.data, [])

    def test_default_public_list_never_includes_group_requests(self):
        self.client.force_authenticate(user=self.member)

        response = self.client.get(reverse("prayerpraiserequest-list"))

        ids = [p["id"] for p in response.data]
        self.assertEqual(ids, [self.public_prayer.pk])

    def test_location_filtered_list_never_includes_group_requests(self):
        self.client.force_authenticate(user=self.member)

        response = self.client.get(
            reverse("prayerpraiserequest-list"), {"location": self.location.slug}
        )

        ids = [p["id"] for p in response.data]
        self.assertEqual(ids, [self.public_prayer.pk])

    def test_non_member_cannot_increment_prayer_count_on_group_request(self):
        self.client.force_authenticate(user=self.non_member)

        response = self.client.post(
            reverse(
                "prayerpraiserequest-increment-prayer-count",
                args=[self.group_prayer.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_member_can_increment_prayer_count_on_group_request(self):
        self.client.force_authenticate(user=self.member)

        response = self.client.post(
            reverse(
                "prayerpraiserequest-increment-prayer-count",
                args=[self.group_prayer.pk],
            )
        )

        self.assertEqual(response.status_code, 200)
