from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from prayer_room_api.models import BannedWord, Location, PrayerPraiseRequest
from prayer_room_api.serializers import PrayerPraiseRequestSerializer
from small_groups.models import C3Group, C3GroupMembership


def _add_member(group, user):
    C3GroupMembership.objects.create(
        user=user, group=group, last_synced_at=timezone.now()
    )


def _publish_url(pk):
    return reverse("prayerpraiserequest-publish", args=[pk])


class CreatedByForGroupRequestsTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.user = User.objects.create_user(username="jenny", email="jenny@example.com")
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.user)
        self.client.force_authenticate(user=self.user)

    def test_published_at_cannot_be_set_directly_on_create(self):
        response = self.client.post(
            reverse("prayerpraiserequest-list"),
            {
                "type": "prayer",
                "content": "please pray for me",
                "location": self.location.pk,
                "visibility": "group",
                "group": self.group.pk,
                "published_at": timezone.now().isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        prayer = PrayerPraiseRequest.objects.get(pk=response.data["id"])
        self.assertIsNone(prayer.published_at)

    def test_group_request_created_by_is_the_authenticated_user(self):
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
        self.assertEqual(prayer.created_by_id, self.user.pk)


class PublishActionPermissionAndValidationTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.submitter = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.other_member = User.objects.create_user(
            username="other", email="other@example.com"
        )
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.submitter)
        _add_member(self.group, self.other_member)

        self.group_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            created_by=self.submitter,
            approved_at=timezone.now(),
        )

    def test_submitter_can_publish(self):
        self.client.force_authenticate(user=self.submitter)

        response = self.client.post(_publish_url(self.group_prayer.pk))

        self.assertEqual(response.status_code, 200, response.data)
        self.group_prayer.refresh_from_db()
        self.assertIsNotNone(self.group_prayer.published_at)

    def test_other_group_member_cannot_publish(self):
        self.client.force_authenticate(user=self.other_member)

        response = self.client.post(_publish_url(self.group_prayer.pk))

        self.assertEqual(response.status_code, 403)
        self.group_prayer.refresh_from_db()
        self.assertIsNone(self.group_prayer.published_at)

    def test_cannot_publish_already_published_request(self):
        self.client.force_authenticate(user=self.submitter)
        self.group_prayer.published_at = timezone.now()
        self.group_prayer.save()

        response = self.client.post(_publish_url(self.group_prayer.pk))

        self.assertEqual(response.status_code, 400)

    def test_cannot_publish_a_public_request(self):
        public_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="public prayer",
            created_by=self.submitter,
            approved_at=timezone.now(),
        )
        self.client.force_authenticate(user=self.submitter)

        response = self.client.post(_publish_url(public_prayer.pk))

        self.assertEqual(response.status_code, 400)

    def test_publish_reruns_banned_word_moderation(self):
        BannedWord.objects.create(
            word="badword", auto_action=BannedWord.AutoActionChoices.flag
        )
        self.group_prayer.content = "this contains badword in it"
        self.group_prayer.save()
        self.client.force_authenticate(user=self.submitter)

        response = self.client.post(_publish_url(self.group_prayer.pk))

        self.assertEqual(response.status_code, 200, response.data)
        self.group_prayer.refresh_from_db()
        self.assertIsNotNone(self.group_prayer.flagged_at)
        self.assertIsNone(self.group_prayer.approved_at)

    def test_publish_clean_content_is_pending_not_auto_approved(self):
        self.client.force_authenticate(user=self.submitter)

        response = self.client.post(_publish_url(self.group_prayer.pk))

        self.assertEqual(response.status_code, 200, response.data)
        self.group_prayer.refresh_from_db()
        self.assertIsNone(self.group_prayer.flagged_at)
        self.assertIsNone(self.group_prayer.archived_at)
        self.assertIsNone(self.group_prayer.approved_at)


class PublishedRequestVisibilityTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.submitter = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.outsider = User.objects.create_user(
            username="outsider", email="outsider@example.com"
        )
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.submitter)

        self.group_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            created_by=self.submitter,
            approved_at=timezone.now(),
        )

    def test_pending_published_request_not_yet_on_public_wall(self):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))

        response = self.client.get(reverse("prayerpraiserequest-list"))

        ids = [p["id"] for p in response.data]
        self.assertNotIn(self.group_prayer.pk, ids)

    def test_pending_published_request_still_on_group_wall(self):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))

        response = self.client.get(
            reverse("prayerpraiserequest-list"), {"group": self.group.slug}
        )

        ids = [p["id"] for p in response.data]
        self.assertIn(self.group_prayer.pk, ids)

    def test_staff_sees_pending_published_request_in_moderation_queue(self):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))

        staff_user = User.objects.create_user(
            username="staffuser",
            email="staff@example.com",
            password="testpass123",
            is_staff=True,
        )
        staff_client = Client()
        staff_client.login(username="staffuser", password="testpass123")

        response = staff_client.get(reverse("moderation"))

        self.assertContains(response, "private group prayer")

    def test_approved_published_request_appears_on_public_wall_and_group_wall(self):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))
        self.group_prayer.refresh_from_db()
        self.group_prayer.approved_at = timezone.now()
        self.group_prayer.save()

        public_response = self.client.get(reverse("prayerpraiserequest-list"))
        public_ids = [p["id"] for p in public_response.data]
        self.assertIn(self.group_prayer.pk, public_ids)

        group_response = self.client.get(
            reverse("prayerpraiserequest-list"), {"group": self.group.slug}
        )
        group_ids = [p["id"] for p in group_response.data]
        self.assertIn(self.group_prayer.pk, group_ids)

    def test_any_authenticated_user_can_increment_prayer_count_once_approved_and_published(
        self,
    ):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))
        self.group_prayer.refresh_from_db()
        self.group_prayer.approved_at = timezone.now()
        self.group_prayer.save()

        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(
            reverse(
                "prayerpraiserequest-increment-prayer-count",
                args=[self.group_prayer.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_outsider_cannot_act_on_unapproved_published_request(self):
        self.client.force_authenticate(user=self.submitter)
        self.client.post(_publish_url(self.group_prayer.pk))

        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(
            reverse(
                "prayerpraiserequest-increment-prayer-count",
                args=[self.group_prayer.pk],
            )
        )

        self.assertEqual(response.status_code, 404)


class IsMineFieldTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name="Main", slug="main")
        self.submitter = User.objects.create_user(
            username="jenny", email="jenny@example.com"
        )
        self.outsider = User.objects.create_user(
            username="outsider", email="outsider@example.com"
        )
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        _add_member(self.group, self.submitter)
        _add_member(self.group, self.outsider)

        self.group_prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
            created_by=self.submitter,
            approved_at=timezone.now(),
        )

    def test_is_mine_true_for_the_original_submitter(self):
        self.client.force_authenticate(user=self.submitter)
        response = self.client.get(
            reverse("prayerpraiserequest-detail", args=[self.group_prayer.pk])
        )

        self.assertTrue(response.data["is_mine"])

    def test_is_mine_false_for_another_group_member(self):
        self.client.force_authenticate(user=self.outsider)
        response = self.client.get(
            reverse("prayerpraiserequest-detail", args=[self.group_prayer.pk])
        )

        self.assertFalse(response.data["is_mine"])

    def test_is_mine_false_with_no_request_in_context(self):
        serializer = PrayerPraiseRequestSerializer(self.group_prayer)

        self.assertFalse(serializer.data["is_mine"])
