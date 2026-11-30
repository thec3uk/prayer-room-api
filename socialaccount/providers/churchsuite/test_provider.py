from allauth.socialaccount.providers.base import ProviderException
from django.test import SimpleTestCase

from socialaccount.providers.churchsuite.provider import ChurchsuiteProvider

# ChurchSuite's current-user response is the *user account*: "id" is the
# user-account number, "contact_id" is the person (contact) it belongs to.
CURRENT_USER = {
    "id": 3,
    "contact_id": 7893,
    "username": "someone",
    "user_type": "user",
    "email": "someone@example.com",
}


class ChurchsuiteUidTests(SimpleTestCase):
    def provider(self):
        # extract_uid doesn't touch the request or app.
        return ChurchsuiteProvider.__new__(ChurchsuiteProvider)

    def test_uid_is_the_contact_id(self):
        self.assertEqual(self.provider().extract_uid(CURRENT_USER), "7893")

    def test_login_without_contact_id_is_refused(self):
        data = {key: value for key, value in CURRENT_USER.items() if key != "contact_id"}

        with self.assertRaises(ProviderException):
            self.provider().extract_uid(data)
