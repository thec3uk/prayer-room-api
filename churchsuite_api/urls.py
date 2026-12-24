from django.urls import path

from . import views

urlpatterns = [
    path("connect/", views.connect, name="churchsuite-api-connect"),
    path("connect/callback/", views.callback, name="churchsuite-api-callback"),
]
