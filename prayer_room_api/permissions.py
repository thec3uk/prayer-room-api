from rest_framework.permissions import BasePermission


class IsOriginalSubmitter(BasePermission):
    """Object-level permission: only the user who created the object may act on it."""

    def has_object_permission(self, request, view, obj):
        return obj.created_by_id == request.user.id
