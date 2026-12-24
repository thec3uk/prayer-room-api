import logging

from allauth.socialaccount.signals import social_account_added, social_account_updated
from django.db import transaction
from django.db.models.signals import pre_save
from django.dispatch import receiver

from .models import PrayerPraiseRequest

logger = logging.getLogger(__name__)


@receiver(pre_save, sender=PrayerPraiseRequest)
def check_response_change(sender, instance, **kwargs):
    """
    Trigger immediate notification when response_comment is added/changed.
    Only triggers when response_comment changes from empty to populated.
    """
    if not instance.pk:
        return  # New instance, no previous value

    try:
        old_instance = PrayerPraiseRequest.objects.get(pk=instance.pk)
    except PrayerPraiseRequest.DoesNotExist:
        return

    # Check if response_comment changed from empty to populated
    if not old_instance.response_comment and instance.response_comment:
        # Import here to avoid circular imports
        from .tasks import send_response_notification

        # Queue the notification task
        send_response_notification.delay(instance.pk)
        logger.info(f"Queued response notification for prayer request {instance.pk}")


@receiver(social_account_updated)
@receiver(social_account_added)
def sync_churchsuite_on_login(sender, request, sociallogin, **kwargs):
    """
    On login, re-check moderator status (straight away, so a new moderator
    can use the admin at once) and queue a small-group membership refresh.

    social_account_updated: a repeat login to an existing SocialAccount.
    social_account_added: a ChurchSuite account connected to an existing user.
    Returning people re-keyed by contact_id arrive as social_account_updated
    (see adapters.pre_social_login); brand-new sign-ups are covered by
    adapters.save_user.
    """
    if sociallogin.account.provider != "churchsuite":
        return

    # Import here to avoid circular imports
    from churchsuite_api.moderators import refresh_moderator_status
    from small_groups.tasks import sync_churchsuite_groups_for_user

    refresh_moderator_status(sociallogin.user)

    user_id = sociallogin.user.pk
    transaction.on_commit(lambda: sync_churchsuite_groups_for_user.delay(user_id))
    logger.info(f"Queued ChurchSuite group sync for user {user_id}")
