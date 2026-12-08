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
