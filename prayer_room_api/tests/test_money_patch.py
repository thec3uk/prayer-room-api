from unittest.mock import patch

from django.test import TestCase, override_settings
from django_webhook.models import Webhook, WebhookTopic

from prayer_room_api.models import Location, PrayerPraiseRequest
from small_groups.models import C3Group

# django_webhook caches _find_webhooks() results in-process for 1 minute by
# default (USE_CACHE=True), independent of Django's test-transaction
# rollback. Without disabling it, a webhook/topic created in one test here
# can leak into unrelated tests elsewhere in the suite and trigger a real
# Celery dispatch. See DJANGO_WEBHOOK in settings.py for the base config.
_WEBHOOK_SETTINGS = dict(
    MODELS=["prayer_room_api.PrayerPraiseRequest", "prayer_room_api.Setting"],
    USE_CACHE=False,
)


@override_settings(DJANGO_WEBHOOK=_WEBHOOK_SETTINGS)
class GroupVisibilityWebhookGuardTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name="Main", slug="main")
        self.group = C3Group.objects.create(name="Wednesday Women", churchsuite_id=1)
        self.webhook = Webhook.objects.create(
            url="https://example.com/hook", active=True
        )
        for action in ("create", "update", "delete"):
            topic, _ = WebhookTopic.objects.get_or_create(
                name=f"prayer_room_api.PrayerPraiseRequest/{action}"
            )
            self.webhook.topics.add(topic)

    @patch("django_webhook.tasks.fire_webhook.delay")
    def test_group_visibility_request_does_not_fire_webhook(self, mock_delay):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
        )

        mock_delay.assert_not_called()

    @patch("django_webhook.tasks.fire_webhook.delay")
    def test_public_request_still_fires_webhook(self, mock_delay):
        PrayerPraiseRequest.objects.create(
            location=self.location,
            content="public prayer",
        )

        mock_delay.assert_called_once()

    @patch("django_webhook.tasks.fire_webhook.delay")
    def test_group_visibility_update_does_not_fire_webhook(self, mock_delay):
        prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
        )
        mock_delay.reset_mock()

        prayer.content = "updated private group prayer"
        prayer.save()

        mock_delay.assert_not_called()

    @patch("django_webhook.tasks.fire_webhook.delay")
    def test_group_visibility_delete_does_not_fire_webhook(self, mock_delay):
        prayer = PrayerPraiseRequest.objects.create(
            location=self.location,
            content="private group prayer",
            visibility=PrayerPraiseRequest.Visibility.GROUP,
            group=self.group,
        )
        mock_delay.reset_mock()

        prayer.delete()

        mock_delay.assert_not_called()

    @patch("django_webhook.tasks.fire_webhook.delay")
    def test_public_update_and_delete_still_fire_webhook(self, mock_delay):
        prayer = PrayerPraiseRequest.objects.create(
            location=self.location, content="public prayer"
        )
        mock_delay.reset_mock()

        prayer.content = "updated public prayer"
        prayer.save()
        self.assertEqual(mock_delay.call_count, 1)

        prayer.delete()
        self.assertEqual(mock_delay.call_count, 2)
