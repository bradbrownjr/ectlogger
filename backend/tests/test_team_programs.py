"""Keep the frontend team program choices aligned with the API."""
import re
from pathlib import Path

from app.teams.constants import PROGRAMS


def test_frontend_team_programs_match():
    source = (Path(__file__).resolve().parents[2] / "frontend/src/utils/teams.ts").read_text()
    block = re.search(r"export const PROGRAMS[^=]*=\s*\{(.*?)\n\};", source, re.S)
    assert block is not None
    entries = dict(re.findall(r"^\s*(\w+):\s*'([^']+)',\s*$", block.group(1), re.M))
    assert entries == PROGRAMS
