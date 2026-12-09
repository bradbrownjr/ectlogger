"""Display identity for linked accounts and roster-only records."""


def display_name(membership, user, profile):
    if membership.user_id is not None:
        return user.name if user is not None else None
    if profile is None:
        return None
    return " ".join(part for part in (profile.first_name, profile.last_name) if part) or None


def display_callsign(membership, user, profile):
    if membership.user_id is not None:
        return user.callsign if user is not None else None
    return profile.callsign if profile is not None else None


# What a team names an account with no callsign and no name.
NO_CALLSIGN_LABEL = "An account without a callsign"


def account_label(user):
    """How a team's history and permissions list name an account: callsign,
    else name, else NO_CALLSIGN_LABEL. Never the sign-in address: the history
    is permanent and team-visible, and a member may keep their sign-in
    address from the team (unlike app/audit.py::user_label, which names
    people in the site's own admin-only activity log)."""
    if user is None:
        return None
    return user.callsign or (user.name or "").strip() or NO_CALLSIGN_LABEL
