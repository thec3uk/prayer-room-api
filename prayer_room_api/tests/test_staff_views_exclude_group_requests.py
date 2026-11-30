from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.timezone import now

from prayer_room_api.models import Location, PrayerPraiseRequest
from small_groups.models import C3Group


class StaffViewsExcludeGroupRequestsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(
            username="staffuser",
            email="staff@example.com",
            password="testpass123",
            is_staff=True,
        )
        self.client.login(username="staffuser", password="testpass123")
        self.location = Location.objects.create(name="Main", slug="main")
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)

    def test_moderation_view_excludes_pending_group_request(self):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer, pending",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            approved_at=None,
        )

        response = self.client.get(reverse("moderation"))

        self.assertNotContains(response, "private group prayer, pending")
        self.assertEqual(len(response.context["object_list"]), 0)

    def test_flagged_view_excludes_flagged_group_request(self):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer, flagged",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            flagged_at=now(),
        )

        response = self.client.get(reverse("flagged"))

        self.assertNotContains(response, "private group prayer, flagged")
        self.assertEqual(len(response.context["object_list"]), 0)

    def test_prayer_response_view_excludes_group_request(self):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer, awaiting response",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            approved_at=now(),
            created_at=now(),
        )

        response = self.client.get(reverse("prayer-response"))

        self.assertNotContains(response, "private group prayer, awaiting response")
        self.assertEqual(len(response.context["prayers"]), 0)

    def test_staff_dashboard_tiles_exclude_group_request(self):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer, new",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            approved_at=now(),
        )

        response = self.client.get(reverse("staff-dashboard"))

        new_tile = next(t for t in response.context["tiles"] if t["key"] == "new")
        self.assertEqual(new_tile["count"], 0)
        self.assertEqual(response.context["totals"]["active"], 0)
        self.assertEqual(response.context["totals"]["approved"], 0)
