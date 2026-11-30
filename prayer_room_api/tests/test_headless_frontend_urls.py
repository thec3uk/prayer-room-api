from urllib.parse import urlsplit

from django.test import SimpleTestCase

from prayer_room_api.settings import ProdSettings, Settings, StagingSettings

# allauth puts keys (email confirmation, password reset) into these URLs and
# emails them out, so every one must point at a site we control.
EXPECTED_FRONTEND_HOST = {
    Settings: "prayer.c3.test",
    StagingSettings: "prayer.thec3.uk",
    ProdSettings: "prayer.thec3.uk",
}


class HeadlessFrontendUrlsTests(SimpleTestCase):
    def test_every_url_points_at_our_frontend(self):
        for settings_class, host in EXPECTED_FRONTEND_HOST.items():
            urls = settings_class().HEADLESS_FRONTEND_URLS
            for name, url in urls.items():
                with self.subTest(settings=settings_class.__name__, url=name):
                    parts = urlsplit(url)
                    self.assertEqual(parts.scheme, "https")
                    self.assertEqual(parts.hostname, host)

    def test_login_errors_return_to_the_auth_callback(self):
        for settings_class, host in EXPECTED_FRONTEND_HOST.items():
            with self.subTest(settings=settings_class.__name__):
                urls = settings_class().HEADLESS_FRONTEND_URLS
                self.assertEqual(
                    urls["socialaccount_login_error"], f"https://{host}/auth/callback"
                )

    def test_key_placeholders_are_kept(self):
        for settings_class in EXPECTED_FRONTEND_HOST:
            with self.subTest(settings=settings_class.__name__):
                urls = settings_class().HEADLESS_FRONTEND_URLS
                self.assertIn("{key}", urls["account_confirm_email"])
                self.assertIn("{key}", urls["account_reset_password_from_key"])
