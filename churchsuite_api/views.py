import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse

from .connection import AUTHORIZE_URL, SCOPES, ApiConnectionError, request_tokens, save_tokens

SESSION_STATE_KEY = "churchsuite_api_connect_state"


def _callback_url(request):
    return request.build_absolute_uri(reverse("churchsuite-api-callback"))


@staff_member_required
def connect(request):
    """Send a staff admin to ChurchSuite to authorise the API connection."""
    state = secrets.token_urlsafe(32)
    request.session[SESSION_STATE_KEY] = state
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.CHURCHSUITE_API_CLIENT_ID,
            "redirect_uri": _callback_url(request),
            "scope": " ".join(SCOPES),
            "state": state,
        }
    )
    return redirect(f"{AUTHORIZE_URL}?{query}")


@staff_member_required
def callback(request):
    """ChurchSuite sends the admin back here with a code to exchange."""
    expected_state = request.session.pop(SESSION_STATE_KEY, None)
    if not expected_state or not secrets.compare_digest(
        expected_state, request.GET.get("state", "")
    ):
        return HttpResponseBadRequest("ChurchSuite connection failed: state mismatch.")

    if "error" in request.GET or "code" not in request.GET:
        return HttpResponseBadRequest(
            f"ChurchSuite connection failed: {request.GET.get('error', 'no code returned')}."
        )

    try:
        token_response = request_tokens(
            {
                "grant_type": "authorization_code",
                "code": request.GET["code"],
                "redirect_uri": _callback_url(request),
            }
        )
    except ApiConnectionError as error:
        return HttpResponseBadRequest(f"ChurchSuite connection failed: {error}")

    connection = save_tokens(token_response, connected_by=request.user)
    if connection.refresh_token:
        messages.success(request, "ChurchSuite API connected.")
    else:
        messages.warning(
            request,
            "ChurchSuite API connected, but ChurchSuite didn't issue a refresh "
            "token, so the connection will stop working when this token expires.",
        )
    return redirect("admin:index")
