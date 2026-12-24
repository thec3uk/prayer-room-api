"""
URL configuration for prayer_room_api project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.routers import SimpleRouter

from small_groups.views import C3GroupViewSet

from .views import (
    BannedWordCRUDView,
    EmailTemplateCRUDView,
    EmailTemplatePreviewView,
    FlaggedView,
    HomePageContentModelViewSet,
    LocationModelViewSet,
    ModerationView,
    PrayerInspirationModelViewSet,
    PrayerPraiseRequestViewSet,
    PrayerResourceCRUDView,
    PrayerResourceReorderView,
    PrayerResourceViewSet,
    PrayerResponseView,
    SettingModelViewSet,
    StaffDashboardView,
    UpdatePreferencesView,
    UserProfileViewSet,
)

router = SimpleRouter()
router.register(r"prayer-inspiration", PrayerInspirationModelViewSet)
router.register(r"content", HomePageContentModelViewSet)
router.register(r"prayer-requests", PrayerPraiseRequestViewSet)
router.register(r"locations", LocationModelViewSet)
router.register(r"settings", SettingModelViewSet)
router.register(r"resources", PrayerResourceViewSet)
router.register(r"user-profile", UserProfileViewSet, basename="user-profile")
router.register(r"groups", C3GroupViewSet, basename="c3group")


urlpatterns = [
    path("", StaffDashboardView.as_view(), name="staff-dashboard"),
    path("admin/", admin.site.urls),
    path("moderation/", ModerationView.as_view(), name="moderation"),
    path("flagged/", FlaggedView.as_view(), name="flagged"),
    path("prayers/respond/", PrayerResponseView.as_view(), name="prayer-response"),
    *BannedWordCRUDView.get_urls(),
    *EmailTemplateCRUDView.get_urls(),
    *PrayerResourceCRUDView.get_urls(),
    path(
        "resources/reorder/",
        PrayerResourceReorderView.as_view(),
        name="resources-reorder",
    ),
    path(
        "emailtemplate/<int:pk>/preview/",
        EmailTemplatePreviewView.as_view(),
        name="emailtemplate-preview",
    ),
    path("api/", include(router.urls)),
    path("auth/", include("allauth.urls")),
    path("churchsuite/", include("churchsuite_api.urls")),
    path("_allauth/", include("allauth.headless.urls")),
    path(
        "api/preferences/update/",
        UpdatePreferencesView.as_view(),
        name="update-preferences",
    ),
]

if settings.DEBUG is True:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += debug_toolbar_urls()
