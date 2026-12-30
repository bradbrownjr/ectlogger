"""requirements-tested.txt (what the deploy scripts install) must satisfy
requirements.txt, or a deploy would ask pip for two versions of one package."""
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

BACKEND = Path(__file__).resolve().parent.parent


def _requirements(name):
    lines = (BACKEND / name).read_text().splitlines()
    return [Requirement(line.split(" #")[0]) for line in lines if line.strip() and not line.startswith("#")]


def test_tested_versions_satisfy_the_minimums():
    tested = {canonicalize_name(r.name): next(iter(r.specifier)).version for r in _requirements("requirements-tested.txt")}
    problems = [
        f"{r}: {tested.get(canonicalize_name(r.name))}"
        for r in _requirements("requirements.txt")
        if not r.specifier.contains(tested.get(canonicalize_name(r.name), "0"))
    ]
    assert problems == []
