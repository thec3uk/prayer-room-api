from allauth.headless.contrib.rest_framework.authentication import (
    XSessionTokenAuthentication,
)
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ReadOnlyModelViewSet

from .serializers import C3GroupSerializer


class C3GroupViewSet(ReadOnlyModelViewSet):
    """The authenticated user's own small groups, for a group switcher UI."""

    serializer_class = C3GroupSerializer
    # TokenAuthentication first: DRF picks the WWW-Authenticate header (and
    # thus 401 vs 403 on failure) from the *first* configured authenticator,
    # and XSessionTokenAuthentication doesn't provide one -- keep existing
    # unauthenticated-response behavior unchanged for non-headless clients.
    authentication_classes = [
        TokenAuthentication,
        SessionAuthentication,
        XSessionTokenAuthentication,
    ]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return self.request.user.c3_groups.filter(is_active=True)
