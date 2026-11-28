from allauth.account.models import EmailAddress
from allauth.socialaccount import providers
from allauth.socialaccount.providers.base import ProviderAccount, ProviderException
from allauth.socialaccount.providers.oauth2.provider import OAuth2Provider

from socialaccount.providers.churchsuite.views import (
    ChurchsuiteOAuth2Adapter,
)


class ChurchsuiteAccount(ProviderAccount):
    pass


class ChurchsuiteProvider(OAuth2Provider):
    id = "churchsuite"
    name = "Churchsuite"
    account_class = ChurchsuiteAccount
    oauth2_adapter_class = ChurchsuiteOAuth2Adapter

    @classmethod
    def get_package(cls):
        return "socialaccount.providers.churchsuite"

    def extract_uid(self, data):
        # The current-user response is the ChurchSuite *user account*: "id" is
        # the user-account number, "contact_id" the person it belongs to. Link
        # on the contact, which is what the small-group sync looks up.
        contact_id = data.get("contact_id")
        if not contact_id:
            raise ProviderException("ChurchSuite user has no linked contact")
        return str(contact_id)

    def extract_common_fields(self, data):
        return dict(
            email=data.get("email"),
            last_name=data.get("family_name"),
            first_name=data.get("given_name"),
            username=data.get("preferred_username"),
        )

    def get_default_scope(self):
        return ["full_access"]

    def extract_email_addresses(self, data):
        ret = []
        email = data.get("email")
        if email is not None:
            ret.append(EmailAddress(email=email, verified=True, primary=True))
        return ret


providers.registry.register(ChurchsuiteProvider)
# provider_classes = [ChurchsuiteProvider]
