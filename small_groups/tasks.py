import logging

from allauth.socialaccount.models import SocialAccount
from celery import shared_task
from django.contrib.auth.models import User
from django.utils import timezone

from churchsuite_api.connection import ApiConnectionError, NoApiConnection, get_access_token

from . import churchsuite
from .models import C3Group, C3GroupMembership

logger = logging.getLogger(__name__)


def _get_or_create_c3_group(churchsuite_group_id, token):
    try:
        return C3Group.objects.get(churchsuite_id=churchsuite_group_id)
    except C3Group.DoesNotExist:
        details = churchsuite.fetch_group_details(token, churchsuite_group_id)
        ends_at = details.get("ends_at")
        is_active = ends_at is None or ends_at >= timezone.now().date().isoformat()
        return C3Group.objects.create(
            name=details["name"],
            churchsuite_id=churchsuite_group_id,
            is_active=is_active,
        )


def _reconcile_user_groups(user, target_group_ids, token):
    """Make the user's local C3GroupMembership rows match target_group_ids."""
    now = timezone.now()
    target_ids = set(target_group_ids)

    for group_id in target_ids:
        group = _get_or_create_c3_group(group_id, token)
        C3GroupMembership.objects.update_or_create(
            user=user, group=group, defaults={"last_synced_at": now}
        )

    C3GroupMembership.objects.filter(user=user).exclude(
        group__churchsuite_id__in=target_ids
    ).delete()


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def sync_churchsuite_groups_for_user(self, user_id):
    """
    Refresh a single user's ChurchSuite small-group membership.
    Queued on every ChurchSuite login (signup and repeat).
    """
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return "User not found"

    # Most recently used: an older record from before the My ChurchSuite
    # sign-in may still exist, without a contact_id.
    social_account = (
        SocialAccount.objects.filter(user=user, provider="churchsuite")
        .order_by("-last_login")
        .first()
    )
    if social_account is None:
        return "User has no ChurchSuite account"

    contact_id = social_account.extra_data.get("contact_id")
    if not contact_id:
        return "ChurchSuite account has no linked contact_id"

    token, problem = _api_token()
    if problem:
        return problem

    try:
        group_ids = churchsuite.fetch_group_ids_for_contact(token, contact_id)
    except Exception as e:
        logger.warning(f"ChurchSuite group sync failed for user {user_id}: {e}")
        return f"ChurchSuite API error: {e}"

    _reconcile_user_groups(user, group_ids, token)
    return f"Synced {len(group_ids)} group(s) for user {user_id}"


def _api_token():
    """(token, None), or (None, a message saying why the API can't be used)."""
    try:
        return get_access_token(), None
    except NoApiConnection:
        logger.warning("ChurchSuite group sync skipped: the API isn't connected")
        return None, "ChurchSuite API is not connected"
    except ApiConnectionError as e:
        logger.error(f"ChurchSuite group sync skipped: API connection failed: {e}")
        return None, f"ChurchSuite API connection failed: {e}"


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def sync_all_churchsuite_groups(self):
    """
    Nightly backstop sync for every ChurchSuite-linked user, covering members
    who haven't logged back in since their group membership changed.
    """
    social_accounts = SocialAccount.objects.filter(provider="churchsuite")
    if not social_accounts.exists():
        return "No ChurchSuite-linked users"

    token, problem = _api_token()
    if problem:
        return problem

    try:
        membership_map = churchsuite.fetch_all_active_members(token)
    except Exception as e:
        logger.error(f"Nightly ChurchSuite sync failed to fetch membership map: {e}")
        return f"ChurchSuite API error: {e}"

    synced = 0
    skipped = 0
    for social_account in social_accounts.select_related("user"):
        contact_id = social_account.extra_data.get("contact_id")
        if not contact_id:
            skipped += 1
            continue

        target_group_ids = membership_map.get(contact_id, [])
        try:
            _reconcile_user_groups(social_account.user, target_group_ids, token)
            synced += 1
        except Exception as e:
            logger.warning(
                f"ChurchSuite nightly sync failed for user {social_account.user_id}: {e}"
            )
            skipped += 1

    return f"Synced {synced} user(s), skipped {skipped}"
