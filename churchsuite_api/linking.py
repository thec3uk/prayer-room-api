"""Find the existing Django user a first-time ChurchSuite sign-in belongs to."""

import logging

from django.contrib.auth.models import User

from .addressbook import fetch_contact_email
from .connection import get_access_token

logger = logging.getLogger(__name__)


def existing_user_for_contact(contact_id):
    """
    The one Django user whose email matches the email on this contact's
    ChurchSuite record, or None.

    The sign-in's own email can't be used: My ChurchSuite reports it as
    unverified. The contact record is the church's own data, read through the
    admin-authorised API connection.
    """
    try:
        email = fetch_contact_email(get_access_token(), contact_id)
    except Exception as error:
        logger.warning(f"Couldn't look up ChurchSuite contact {contact_id}: {error!r}")
        return None
    if not email:
        return None
    users = list(User.objects.filter(email__iexact=email)[:2])
    return users[0] if len(users) == 1 else None
