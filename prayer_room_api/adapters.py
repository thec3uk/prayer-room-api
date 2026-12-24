import logging
from typing import Any

from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.base.constants import AuthProcess
from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponseForbidden

from churchsuite_api.connection import API_PROVIDER_ID
from churchsuite_api.linking import existing_user_for_contact
from churchsuite_api.moderators import refresh_moderator_status
from small_groups.tasks import sync_churchsuite_groups_for_user

logger = logging.getLogger(__name__)


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any):
        return getattr(settings, "ACCOUNT_ALLOW_REGISTRATION", True)

    def pre_social_login(self, request, sociallogin):
        """
        Match a returning person by their ChurchSuite contact_id.

        People linked before the switch to My ChurchSuite sign-in have an
        account keyed by a different uid, but the same contact_id. Re-key that
        account to this login's uid and look the login up again, so it's
        treated as a normal repeat login (updated data, group sync) instead of
        a new sign-up.
        """
        if sociallogin.account.provider == API_PROVIDER_ID:
            # The API app is only for a staff admin to connect API access to
            # their account -- never to log in or sign up with.
            is_connect = sociallogin.state.get("process") == AuthProcess.CONNECT
            if not (is_connect and request.user.is_authenticated and request.user.is_staff):
                raise ImmediateHttpResponse(
                    HttpResponseForbidden(
                        "The ChurchSuite API app can only be connected by staff."
                    )
                )
            return

        if sociallogin.account.provider != "churchsuite" or sociallogin.is_existing:
            return
        contact_id = sociallogin.account.extra_data.get("contact_id")
        if not contact_id:
            return
        previous = (
            SocialAccount.objects.filter(
                provider="churchsuite", extra_data__contact_id=contact_id
            )
            .exclude(uid=sociallogin.account.uid)
            .first()
        )
        if previous is not None:
            previous.uid = sociallogin.account.uid
            previous.save(update_fields=["uid"])
            sociallogin.lookup()
            return

        # Never signed in with ChurchSuite, but may already have a Django user
        # (e.g. made with createsuperuser): match on the contact's email in
        # ChurchSuite and connect this sign-in to them.
        user = existing_user_for_contact(contact_id)
        if user is not None:
            sociallogin.connect(request, user)

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)

        if sociallogin.account.provider == "churchsuite":
            refresh_moderator_status(user)
            # on_commit: the sync reads the SocialAccount this sign-up just
            # created, so it must be committed before a worker picks it up.
            transaction.on_commit(lambda: sync_churchsuite_groups_for_user.delay(user.pk))

        return user
