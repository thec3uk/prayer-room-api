import logging
from typing import Any

from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.contrib.auth.models import Group
from django.db import transaction
from django.http import HttpRequest

from small_groups.tasks import sync_churchsuite_groups_for_user

logger = logging.getLogger(__name__)

MODERATOR_TAG_IDS = [1482]


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any):
        return getattr(settings, "ACCOUNT_ALLOW_REGISTRATION", True)

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)

        if sociallogin.account.provider != "churchsuite":
            return user

        moderator_tags = [
            tag
            # ChurchSuite's current-user response has no "tags" key.
            for tag in sociallogin.account.extra_data.get("tags") or []
            if tag["id"] in MODERATOR_TAG_IDS
        ]

        if moderator_tags:
            user.is_staff = True
            user.save()
            group, created = Group.objects.get_or_create(name="Staff")
            user.groups.add(group)

        # Queue the ChurchSuite small-group membership sync for this new
        # user. on_commit because the sync task needs the SocialAccount and
        # SocialToken rows this login just created to actually be committed
        # before a worker can read them.
        transaction.on_commit(lambda: sync_churchsuite_groups_for_user.delay(user.pk))

        return user
