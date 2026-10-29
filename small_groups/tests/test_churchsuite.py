from unittest.mock import MagicMock, patch

from django.test import TestCase

from small_groups import churchsuite


class FetchGroupIdsForContactTests(TestCase):
    @patch("small_groups.churchsuite.get_adapter")
    def test_returns_group_ids_from_members_response(self, mock_get_adapter):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {
            "data": [
                {"id": 1, "group_id": 46, "contact_id": 6},
                {"id": 2, "group_id": 52, "contact_id": 6},
            ],
            "pagination": {"next_page": None},
        }
        session.get.return_value = response
        mock_get_adapter.return_value.get_requests_session.return_value = session

        group_ids = churchsuite.fetch_group_ids_for_contact("token123", contact_id=6)

        self.assertEqual(group_ids, [46, 52])
        response.raise_for_status.assert_called_once()
        called_url = session.get.call_args.args[0]
        self.assertIn("/smallgroups/members", called_url)
        called_headers = session.get.call_args.kwargs["headers"]
        self.assertEqual(called_headers["Authorization"], "Bearer token123")

    @patch("small_groups.churchsuite.get_adapter")
    def test_returns_empty_list_when_no_memberships(self, mock_get_adapter):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {"data": [], "pagination": {"next_page": None}}
        session.get.return_value = response
        mock_get_adapter.return_value.get_requests_session.return_value = session

        group_ids = churchsuite.fetch_group_ids_for_contact("token123", contact_id=6)

        self.assertEqual(group_ids, [])


class FetchGroupDetailsTests(TestCase):
    @patch("small_groups.churchsuite.get_adapter")
    def test_returns_group_name_and_ends_at(self, mock_get_adapter):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {
            "data": {"id": 46, "name": "Wednesday Women", "ends_at": None}
        }
        session.get.return_value = response
        mock_get_adapter.return_value.get_requests_session.return_value = session

        details = churchsuite.fetch_group_details("token123", group_id=46)

        self.assertEqual(
            details, {"id": 46, "name": "Wednesday Women", "ends_at": None}
        )


class FetchAllActiveMembersTests(TestCase):
    @patch("small_groups.churchsuite.get_adapter")
    def test_builds_contact_id_to_group_ids_map(self, mock_get_adapter):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {
            "data": [
                {"id": 1, "group_id": 46, "contact_id": 6},
                {"id": 2, "group_id": 52, "contact_id": 6},
                {"id": 3, "group_id": 46, "contact_id": 7},
            ],
            "pagination": {"next_page": None},
        }
        session.get.return_value = response
        mock_get_adapter.return_value.get_requests_session.return_value = session

        mapping = churchsuite.fetch_all_active_members("token123")

        self.assertEqual(mapping, {6: [46, 52], 7: [46]})

    @patch("small_groups.churchsuite.get_adapter")
    def test_follows_pagination_until_next_page_is_none(self, mock_get_adapter):
        session = MagicMock()
        page1 = MagicMock()
        page1.json.return_value = {
            "data": [{"id": 1, "group_id": 46, "contact_id": 6}],
            "pagination": {"next_page": 2},
        }
        page2 = MagicMock()
        page2.json.return_value = {
            "data": [{"id": 2, "group_id": 52, "contact_id": 7}],
            "pagination": {"next_page": None},
        }
        session.get.side_effect = [page1, page2]
        mock_get_adapter.return_value.get_requests_session.return_value = session

        mapping = churchsuite.fetch_all_active_members("token123")

        self.assertEqual(mapping, {6: [46], 7: [52]})
        self.assertEqual(session.get.call_count, 2)

    @patch("small_groups.churchsuite.get_adapter")
    def test_falls_back_to_person_id_when_contact_id_missing(self, mock_get_adapter):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {
            "data": [
                {
                    "id": 1,
                    "group_id": 46,
                    "person": {"type": "addressbook_contact", "id": 9},
                },
                {
                    "id": 2,
                    "group_id": 46,
                    "person": {"type": "children_child", "id": 3},
                },
            ],
            "pagination": {"next_page": None},
        }
        session.get.return_value = response
        mock_get_adapter.return_value.get_requests_session.return_value = session

        mapping = churchsuite.fetch_all_active_members("token123")

        self.assertEqual(mapping, {9: [46]})
