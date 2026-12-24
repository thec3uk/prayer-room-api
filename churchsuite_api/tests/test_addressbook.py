from unittest.mock import MagicMock, patch

from django.test import TestCase

from churchsuite_api import addressbook


def api_session(*payloads):
    session = MagicMock()
    responses = []
    for payload in payloads:
        response = MagicMock()
        response.json.return_value = payload
        responses.append(response)
    session.get.side_effect = responses
    return session


@patch("small_groups.churchsuite.get_adapter")
class AddressbookTests(TestCase):
    def test_contact_ids_with_tag_follows_pagination(self, mock_get_adapter):
        session = api_session(
            {"data": [{"id": 1}, {"id": 2}], "pagination": {"next_page": 2}},
            {"data": [{"id": 3}], "pagination": {"next_page": None}},
        )
        mock_get_adapter.return_value.get_requests_session.return_value = session

        self.assertEqual(addressbook.fetch_contact_ids_with_tag("tok", 1482), {1, 2, 3})

        url = session.get.call_args_list[0].args[0]
        params = session.get.call_args_list[0].kwargs["params"]
        self.assertTrue(url.endswith("/addressbook/contacts"))
        self.assertEqual(params["tag_ids[]"], [1482])

    def test_contact_email(self, mock_get_adapter):
        session = api_session({"data": {"id": 7, "email": "Person@Example.com"}})
        mock_get_adapter.return_value.get_requests_session.return_value = session

        self.assertEqual(addressbook.fetch_contact_email("tok", 7), "Person@Example.com")
        self.assertTrue(session.get.call_args.args[0].endswith("/addressbook/contacts/7"))

    def test_contact_without_email(self, mock_get_adapter):
        session = api_session({"data": {"id": 7, "email": ""}})
        mock_get_adapter.return_value.get_requests_session.return_value = session

        self.assertIsNone(addressbook.fetch_contact_email("tok", 7))
