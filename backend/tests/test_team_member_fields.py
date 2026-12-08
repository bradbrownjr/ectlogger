"""Keep the frontend's member field-to-group map aligned with the API's."""
import re
from pathlib import Path

from app.teams.fields import FIELD_GROUPS


def test_frontend_member_field_groups_match():
    source = (Path(__file__).resolve().parents[2] / "frontend/src/utils/teams.ts").read_text()
    block = re.search(r"export const MEMBER_FIELD_GROUPS\s*=\s*\{(.*?)\n\} as const;", source, re.S)
    assert block is not None
    entries = dict(re.findall(r"^\s*(\w+):\s*'([^']+)',\s*$", block.group(1), re.M))
    assert entries == FIELD_GROUPS
