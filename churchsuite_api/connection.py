"""
The app's access to the ChurchSuite API.

Member sign-in (My ChurchSuite) can't call the API, so a staff admin connects
the ChurchSuite *users* app to their account through allauth (provider
"churchsuite-api", connect only -- see prayer_room_api.adapters). allauth
stores that token and its refresh token (offline_access) in SocialToken.

allauth doesn't refresh tokens itself, so get_access_token() does: ChurchSuite
access tokens last an hour, and each refresh issues a new refresh token.
"""

from datetime import timedelta

import requests
from allauth.socialaccount.models import SocialToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone

API_PROVIDER_ID = "churchsuite-api"
TOKEN_URL = "https://login.churchsuite.com/oauth2/token"

# Refresh a little early so a token can't expire mid-request.
EXPIRY_MARGIN = timedelta(seconds=60)


class NoApiConnection(Exception):
    """No staff admin has connected the ChurchSuite API."""


class ApiConnectionError(Exception):
    """ChurchSuite refused the refresh; an admin needs to reconnect."""


def _connected_token_id():
    """The token of the staff admin who most recently connected the API."""
    return (
        SocialToken.objects.filter(
            account__provider=API_PROVIDER_ID,
            account__user__is_staff=True,
            account__user__is_active=True,
        )
        .order_by("-account__last_login")
        .values_list("pk", flat=True)
        .first()
    )


def _refresh(refresh_token):
    response = requests.post(
        TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        auth=(settings.CHURCHSUITE_API_CLIENT_ID, settings.CHURCHSUITE_API_CLIENT_SECRET),
        timeout=15,
    )
    if not response.ok:
        try:
            body = response.json()
        except ValueError:
            body = {}
        raise ApiConnectionError(
            f"{response.status_code} {body.get('error', '')}: "
            f"{body.get('error_description', '')}".strip()
        )
    return response.json()


def get_access_token():
    """A valid ChurchSuite API access token, refreshing it if needed."""
    token_id = _connected_token_id()
    if token_id is None:
        raise NoApiConnection()

    with transaction.atomic():
        # Locked so two workers don't both spend the same refresh token.
        token = SocialToken.objects.select_for_update().get(pk=token_id)
        if token.expires_at and token.expires_at > timezone.now() + EXPIRY_MARGIN:
            return token.token

        body = _refresh(token.token_secret)
        token.token = body["access_token"]
        if body.get("refresh_token"):
            token.token_secret = body["refresh_token"]
        expires_in = body.get("expires_in")
        token.expires_at = (
            timezone.now() + timedelta(seconds=int(expires_in)) if expires_in else None
        )
        token.save()
        return token.token
