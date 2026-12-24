from django.conf import settings
from django.db import models


class ApiConnection(models.Model):
    """
    The app's access to the ChurchSuite API, authorised once by an admin
    through the ChurchSuite *users* OAuth app. Member sign-in (My ChurchSuite)
    can't call the API, so every server-side call -- group sync, the nightly
    job -- uses this connection. There is only ever one row.
    """

    access_token = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.DateTimeField(null=True, blank=True)
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ChurchSuite API connection"

    def __str__(self):
        return f"ChurchSuite API connection (connected {self.connected_at:%Y-%m-%d})"
