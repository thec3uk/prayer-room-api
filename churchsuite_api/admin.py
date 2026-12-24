from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import ApiConnection


@admin.register(ApiConnection)
class ApiConnectionAdmin(admin.ModelAdmin):
    """Shows whether the API is connected; never shows the tokens."""

    list_display = ["__str__", "connected_by", "connected_at", "expires_at", "reconnect"]
    fields = ["connected_by", "connected_at", "updated_at", "expires_at", "has_refresh_token"]
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(boolean=True)
    def has_refresh_token(self, obj):
        return bool(obj.refresh_token)

    @admin.display(description="Reconnect")
    def reconnect(self, obj):
        return format_html('<a href="{}">Reconnect</a>', reverse("churchsuite-api-connect"))

    def changelist_view(self, request, extra_context=None):
        if not ApiConnection.objects.exists():
            self.message_user(
                request,
                format_html(
                    'The ChurchSuite API isn\'t connected. <a href="{}">Connect it now</a>.',
                    reverse("churchsuite-api-connect"),
                ),
                level="warning",
            )
        extra_context = {**(extra_context or {}), "title": "ChurchSuite API connection"}
        return super().changelist_view(request, extra_context)
