from django.apps import AppConfig

from .money_patch import guard_group_visibility_webhooks, model_dict


class PrayerConfig(AppConfig):
    name = "prayer_room_api"
    verbose_name = "Prayer Room"

    def ready(self):
        import django_webhook.signals

        django_webhook.signals.model_dict = model_dict
        guard_group_visibility_webhooks()

        # Register signal handlers
        import prayer_room_api.signals  # noqa: F401
