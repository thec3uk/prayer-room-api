from django.contrib import admin

from .models import C3Group, C3GroupMembership


class C3GroupMembershipInline(admin.TabularInline):
    model = C3GroupMembership
    extra = 0
    readonly_fields = ("last_synced_at",)


@admin.register(C3Group)
class C3GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "churchsuite_id", "is_active")
    list_filter = ("is_active",)
    inlines = [C3GroupMembershipInline]


@admin.register(C3GroupMembership)
class C3GroupMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "group", "last_synced_at")
    list_filter = ("group",)
    readonly_fields = ("last_synced_at",)
