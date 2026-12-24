"""ChurchSuite address book lookups (API v2), using the API connection's token."""

from small_groups.churchsuite import _paginated_items, _request


def fetch_contact_ids_with_tag(token, tag_id):
    """IDs of every contact carrying a given tag."""
    contacts = _paginated_items(token, "/addressbook/contacts", {"tag_ids[]": [tag_id]})
    return {contact["id"] for contact in contacts}


def fetch_contact_email(token, contact_id):
    """The email address on a contact's ChurchSuite record, if it has one."""
    contact = _request(token, f"/addressbook/contacts/{contact_id}")["data"]
    return contact.get("email") or None
