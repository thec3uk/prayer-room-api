"""
Tokens for the ChurchSuite API connection (see models.ApiConnection).

ChurchSuite access tokens are short-lived; the connection keeps the refresh
token (granted via the offline_access scope) and swaps it for a new access
token whenever the current one has expired.
"""

from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import ApiConnection

AUTHORIZE_URL = "https://login.churchsuite.com/oauth2/authorize"
TOKEN_URL = "https://login.churchsuite.com/oauth2/token"
SCOPES = ["full_access", "offline_access"]

# Refresh a little early so a token can't expire mid-request.
EXPIRY_MARGIN = timedelta(seconds=60)


class NoApiConnection(Exception):
    """No admin has connected the ChurchSuite API yet."""


class ApiConnectionError(Exception):
    """ChurchSuite refused the token request; an admin needs to reconnect."""


def request_tokens(data):
    """POST to ChurchSuite's token endpoint with the API app's credentials."""
    response = requests.post(
        TOKEN_URL,
        data=data,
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


def _expires_at(token_response):
    expires_in = token_response.get("expires_in")
    if not expires_in:
        return None
    return timezone.now() + timedelta(seconds=int(expires_in))


def save_tokens(token_response, connected_by=None):
    """Store a fresh connection, replacing any previous one."""
    with transaction.atomic():
        ApiConnection.objects.all().delete()
        return ApiConnection.objects.create(
            access_token=token_response["access_token"],
            refresh_token=token_response.get("refresh_token", ""),
            expires_at=_expires_at(token_response),
            connected_by=connected_by,
        )


def get_access_token():
    """A valid ChurchSuite API access token, refreshing it if needed."""
    with transaction.atomic():
        # Locked so two workers don't both spend the same refresh token.
        connection = ApiConnection.objects.select_for_update().first()
        if connection is None:
            raise NoApiConnection()

        if connection.expires_at and connection.expires_at > timezone.now() + EXPIRY_MARGIN:
            return connection.access_token

        token_response = request_tokens(
            {"grant_type": "refresh_token", "refresh_token": connection.refresh_token}
        )
        connection.access_token = token_response["access_token"]
        if token_response.get("refresh_token"):
            connection.refresh_token = token_response["refresh_token"]
        connection.expires_at = _expires_at(token_response)
        connection.save()
        return connection.access_token
