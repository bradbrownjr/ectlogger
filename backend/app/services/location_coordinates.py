"""Read coordinate text locally. Addresses are never resolved here."""
import re

# Keep accepting the old statistics pattern when coarsening a check-in.
_MAIDENHEAD = re.compile(r"([A-Ra-r]{2})(\d{2})([A-Xa-x]{2})?(\d{2})?")
_DECIMAL = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_LAT_LON = re.compile(rf"({_DECIMAL})\s*,\s*({_DECIMAL})")


def parse_maidenhead(grid: str, *, coarsen: bool = False) -> tuple[float, float] | None:
    """The square's centre, coarsened to four characters for global statistics."""
    match = _MAIDENHEAD.fullmatch(grid)
    if not match:
        return None
    field, square, subsquare, extension = match.groups()
    if extension and not subsquare and not coarsen:
        return None
    lon = (ord(field[0].upper()) - ord("A")) * 20 - 180 + int(square[0]) * 2
    lat = (ord(field[1].upper()) - ord("A")) * 10 - 90 + int(square[1])
    width, height = 2, 1
    if subsquare and not coarsen:
        width, height = width / 24, height / 24
        lon += (ord(subsquare[0].upper()) - ord("A")) * width
        lat += (ord(subsquare[1].upper()) - ord("A")) * height
        if extension:
            width, height = width / 10, height / 10
            lon += int(extension[0]) * width
            lat += int(extension[1]) * height
    return lat + height / 2, lon + width / 2


def parse_coordinates(value: str | None) -> tuple[float, float] | None:
    """Decimal degrees or a Maidenhead square fine enough for a location."""
    text = (value or "").strip()
    match = _LAT_LON.fullmatch(text)
    if match:
        lat, lon = map(float, match.groups())
        return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None
    # A four-character square is too broad to place a single facility.
    return parse_maidenhead(text) if len(text) in (6, 8) else None
