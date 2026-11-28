import re

from django.test import SimpleTestCase

from prayer_room_api.settings import StagingSettings


class StagingCorsOriginRegexTests(SimpleTestCase):
    """
    django-cors-headers checks CORS_ALLOWED_ORIGIN_REGEXES with re.match,
    which only anchors at the start -- an unanchored pattern would also
    match an attacker-controlled origin that merely starts with the
    expected prefix (e.g. a subdomain they control under their own
    domain), which matters a lot once CORS_ALLOW_CREDENTIALS is on.
    """

    def setUp(self):
        (self.pattern,) = StagingSettings.CORS_ALLOWED_ORIGIN_REGEXES

    def test_matches_a_real_netlify_preview_origin(self):
        self.assertIsNotNone(
            re.match(self.pattern, "https://feature-branch-42--prayer-room.netlify.app")
        )

    def test_rejects_attacker_domain_with_matching_prefix(self):
        self.assertIsNone(
            re.match(
                self.pattern,
                "https://feature-branch-42--prayer-room.netlify.app.evil.com",
            )
        )

    def test_rejects_origin_without_the_required_suffix(self):
        self.assertIsNone(
            re.match(self.pattern, "https://feature-branch-42--prayer-room.evil.com")
        )
