import logging

from allauth.socialaccount.adapter import get_adapter

logger = logging.getLogger(__name__)

API_BASE_URL = "https://api.churchsuite.com/v2"


def _request(token, path, params=None):
    session = get_adapter().get_requests_session()
    response = session.get(
        f"{API_BASE_URL}{path}",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )
    response.raise_for_status()
    return response.json()


def _paginated_items(token, path, params):
    page = 1
    params = dict(params or {})
    params["per_page"] = 250
    while True:
        params["page"] = page
        payload = _request(token, path, params=params)
        yield from payload["data"]
        next_page = payload.get("pagination", {}).get("next_page")
        if not next_page:
            break
        page = next_page


def _member_contact_id(member):
    contact_id = member.get("contact_id")
    if contact_id is not None:
        return contact_id
    person = member.get("person") or {}
    if person.get("type") == "addressbook_contact":
        return person.get("id")
    return None


def fetch_group_ids_for_contact(token, contact_id):
    """Small groups a given ChurchSuite contact is currently an active member of."""
    members = _paginated_items(
        token,
        "/smallgroups/members",
        params={"contact_ids[]": [contact_id], "status": "active"},
    )
    return [member["group_id"] for member in members]


def fetch_group_details(token, group_id):
    """Name and status details for a single ChurchSuite small group."""
    payload = _request(token, f"/smallgroups/groups/{group_id}")
    group = payload["data"]
    return {"id": group["id"], "name": group["name"], "ends_at": group.get("ends_at")}


def fetch_all_active_members(token):
    """Map of ChurchSuite contact_id -> list of group_ids, across all small groups.

    Used by the nightly sync so it can reconcile every local user against one
    bulk fetch instead of one API call per user.
    """
    memberships = {}
    for member in _paginated_items(
        token, "/smallgroups/members", params={"status": "active"}
    ):
        contact_id = _member_contact_id(member)
        if contact_id is None:
            continue
        memberships.setdefault(contact_id, []).append(member["group_id"])
    return memberships
