from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ReadOnlyModelViewSet

from .serializers import C3GroupSerializer


class C3GroupViewSet(ReadOnlyModelViewSet):
    """The authenticated user's own small groups, for a group switcher UI."""

    serializer_class = C3GroupSerializer
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return self.request.user.c3_groups.filter(is_active=True)
