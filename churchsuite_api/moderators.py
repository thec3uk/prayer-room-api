"""
Prayer room moderators are the ChurchSuite contacts tagged "Prayer Room
Moderator". Moderators get is_staff and the Staff group; losing the tag takes
them away. Superusers (e.g. the password-based fallback admin) are never
changed.
"""

import logging

from allauth.socialaccount.models import SocialAccount
from celery import shared_task
from django.contrib.auth.models import Group

from .addressbook import fetch_contact_ids_with_tag
from .connection import NoApiConnection, get_access_token

logger = logging.getLogger(__name__)

MODERATOR_TAG_ID = 1482  # "Prayer Room Moderator"
STAFF_GROUP = "Staff"


def _contact_id(user):
    account = (
        SocialAccount.objects.filter(user=user, provider="churchsuite")
        .order_by("-last_login")
        .first()
    )
    return account and account.extra_data.get("contact_id")


def _moderator_contact_ids():
    return fetch_contact_ids_with_tag(get_access_token(), MODERATOR_TAG_ID)


def _apply(user, is_moderator):
    if user.is_staff != is_moderator:
        user.is_staff = is_moderator
        user.save(update_fields=["is_staff"])
    group, _ = Group.objects.get_or_create(name=STAFF_GROUP)
    if is_moderator:
        user.groups.add(group)
    else:
        user.groups.remove(group)


def refresh_moderator_status(user):
    """
    Set the user's moderator status from ChurchSuite, at login. If ChurchSuite
    can't be reached the status is left as it is, and the login carries on.
    """
    if user.is_superuser:
        return
    contact_id = _contact_id(user)
    if not contact_id:
        return
    try:
        moderators = _moderator_contact_ids()
    except Exception as error:
        logger.warning(f"Moderator check skipped for user {user.pk}: {error!r}")
        return
    _apply(user, contact_id in moderators)


@shared_task
def sync_all_moderators():
    """Nightly: re-check every ChurchSuite-linked user against the tag."""
    try:
        moderators = _moderator_contact_ids()
    except NoApiConnection:
        return "ChurchSuite API is not connected"
    except Exception as error:
        logger.error(f"Nightly moderator sync failed: {error!r}")
        return f"ChurchSuite API error: {error}"

    count = 0
    accounts = SocialAccount.objects.filter(provider="churchsuite").select_related("user")
    for account in accounts:
        user = account.user
        contact_id = account.extra_data.get("contact_id")
        if user.is_superuser or not contact_id:
            continue
        is_moderator = contact_id in moderators
        _apply(user, is_moderator)
        count += is_moderator
    return f"{count} moderator(s) among ChurchSuite-linked users"
