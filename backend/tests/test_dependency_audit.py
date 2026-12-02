"""Weekly dependency check (services/dependency_audit.py, email/dependency_audit.py,
scripts/dependency_audit.py).

The fixtures in tests/fixtures/dependency_audit/ are real output, trimmed:
pip-audit 2.10.1 `--no-deps --disable-pip -r FILE --format json` run on the
app venv's packages, and `npm audit --package-lock-only --json` run on a
scratch project holding old lodash, minimist and follow-redirects (the real
frontend had no advisories that day), plus a clean report and the failure
report npm prints when the registry cannot be reached. Nothing here runs
either tool or sends mail.
"""
import importlib.util
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from app.email import dependency_audit as audit_email
from app.models import User, UserRole
from app.services import dependency_audit as audit

FIXTURES = Path(__file__).parent / "fixtures" / "dependency_audit"
BACKEND = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


ACCEPTED = [
    {"id": "PYSEC-2026-4298", "package": "python-jose", "reason": "HS256 with a random secret.", "date": "2026-12-01"},
    {"id": "PYSEC-2026-1325", "package": "ecdsa", "reason": "Timing attack, no fix.", "date": "2026-12-01"},
]


def pip_result(accepted=ACCEPTED, used=None):
    return audit.parse_pip_audit(fixture("pip_audit.json"), accepted, set() if used is None else used)


def npm_result(accepted=(), used=None):
    return audit.parse_npm_audit(fixture("npm_audit.json"), fixture("package-lock.json"),
                                 list(accepted), set() if used is None else used)


# A Monday, 7 AM Eastern: 12:00 UTC. The date in a subject is the Eastern one.
RAN_ON = datetime(2026, 12, 7, 7, 0, tzinfo=ZoneInfo("America/New_York"))
DAY = "Mon, Dec 7"


def report_of(*results, errors=(), unused=()):
    return audit.Report(results=list(results), errors=list(errors), unused_accepted=list(unused), ran_on=RAN_ON)


# ========== PIP-AUDIT ==========

def test_pip_audit_accepted_advisories_are_listed_not_counted():
    result = pip_result()
    assert result.findings == []
    assert sorted(a.advisory_id for a in result.accepted) == ["PYSEC-2026-1325", "PYSEC-2026-4298"]
    assert result.accepted[0].reason and result.accepted[0].accepted_on == "2026-12-01"


def test_pip_audit_findings_when_nothing_is_accepted():
    result = pip_result(accepted=[])
    # pip-audit lists ecdsa's advisory twice; it counts once.
    assert sorted((a.package, a.advisory_id) for a in result.findings) == [
        ("ecdsa", "PYSEC-2026-1325"), ("python-jose", "PYSEC-2026-4298")]
    jose = next(a for a in result.findings if a.package == "python-jose")
    assert jose.version == "3.5.0"
    assert jose.fixed_in == audit.NO_FIX
    assert jose.url == "https://osv.dev/vulnerability/PYSEC-2026-4298"
    assert jose.title.startswith("python-jose through 3.5.0 fails to properly validate asymmetric keys")
    assert "\n" not in jose.title and len(jose.title) < 260


def test_pip_audit_counts_checked_and_names_skipped_packages():
    result = pip_result()
    assert result.checked == 4
    assert result.not_checked == ["pyrage (URL requirements cannot be pinned to a specific package version)"]


def test_pip_audit_reports_a_fix_version_when_there_is_one():
    data = {"dependencies": [{"name": "Pillow", "version": "9.0.0", "vulns": [
        {"id": "GHSA-aaaa-bbbb-cccc", "fix_versions": ["9.0.1", "10.0.0"], "aliases": ["CVE-2022-1"], "description": "Bad. More."}]}]}
    [finding] = audit.parse_pip_audit(data, [], set()).findings
    assert finding.fixed_in == "9.0.1, 10.0.0" and finding.title == "Bad."


def test_accepted_matches_an_alias_and_ignores_name_spelling():
    by_alias = [{"id": "ghsa-3qf3-8w2g-rqmx", "package": "Python_Jose", "reason": "r", "date": "2026-12-01"}]
    used = set()
    result = pip_result(accepted=by_alias, used=used)
    assert [a.package for a in result.accepted] == ["python-jose"]
    assert [a.package for a in result.findings] == ["ecdsa"]
    assert used == {("ghsa-3qf3-8w2g-rqmx", "Python_Jose")}


def test_accepted_needs_the_package_to_match_too():
    wrong = [{"id": "PYSEC-2026-4298", "package": "not-jose", "reason": "r", "date": "2026-12-01"}]
    result = pip_result(accepted=wrong)
    assert "python-jose" in [a.package for a in result.findings]


# ========== NPM AUDIT ==========

def test_npm_audit_findings_carry_severity_version_and_fix():
    result = npm_result()
    assert result.checked == 3
    assert len(result.findings) == 7          # 5 follow-redirects advisories + 2 minimist
    first = result.findings[0]
    assert (first.package, first.severity, first.advisory_id) == ("minimist", "critical", "GHSA-xvch-5gv4-984h")
    assert first.version == "1.2.0"           # from package-lock.json, which npm's report leaves out
    assert first.url == "https://github.com/advisories/GHSA-xvch-5gv4-984h"
    assert first.fixed_in == "minimist 1.2.8"
    severities = [a.severity for a in result.findings]
    assert severities == sorted(severities, key=audit.SEVERITY_ORDER.index)   # worst first


def test_npm_audit_clean_report():
    result = audit.parse_npm_audit(fixture("npm_audit_clean.json"), fixture("package-lock.json"), [], set())
    assert result.findings == [] and result.accepted == [] and result.checked == 461


def test_npm_audit_accepted_by_ghsa_id():
    accepted = [{"id": "GHSA-xvch-5gv4-984h", "package": "minimist", "reason": "Not reachable.", "date": "2026-12-01"}]
    result = npm_result(accepted)
    assert [a.advisory_id for a in result.accepted] == ["GHSA-xvch-5gv4-984h"]
    assert len(result.findings) == 6


def test_npm_audit_transitive_entries_are_not_counted_twice():
    """A package that only pulls in a vulnerable one has strings in `via`, not
    advisories; the advisory is counted once, on the package that has it."""
    data = {"vulnerabilities": {
        "esbuild": {"name": "esbuild", "severity": "moderate", "isDirect": False, "nodes": ["node_modules/esbuild"],
                    "fixAvailable": {"name": "vite", "version": "8.0.1", "isSemVerMajor": True},
                    "via": [{"source": 1, "name": "esbuild", "title": "Dev server leaks files", "severity": "moderate",
                             "url": "https://github.com/advisories/GHSA-aaaa-bbbb-cccc"}]},
        "vite": {"name": "vite", "severity": "moderate", "isDirect": True, "nodes": ["node_modules/vite"],
                 "fixAvailable": {"name": "vite", "version": "8.0.1", "isSemVerMajor": True}, "via": ["esbuild"]},
    }, "metadata": {"dependencies": {"total": 2}}}
    lock = {"packages": {"node_modules/esbuild": {"version": "0.21.0", "dev": True},
                         "node_modules/vite": {"version": "5.0.0", "dev": True}}}
    [finding] = audit.parse_npm_audit(data, lock, [], set()).findings
    assert finding.package == "esbuild" and finding.version == "0.21.0"
    assert finding.fixed_in == "vite 8.0.1 (major upgrade) (build tool only)"


def test_npm_fix_wording():
    assert audit._npm_fix(True, "x") == "Available (npm audit fix)"
    assert audit._npm_fix(False, "x") == audit.NO_FIX
    assert audit._npm_fix({"name": "x", "version": "2.0.0", "isSemVerMajor": False}, "x") == "x 2.0.0"


# ========== RUNNING THE TOOLS (subprocess patched) ==========

class Proc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


def test_run_pip_audit_returns_the_report_even_with_exit_1(monkeypatch, tmp_path):
    exe = tmp_path / "pip-audit"
    exe.write_text("#!/bin/sh\n")
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["pins"] = Path(cmd[cmd.index("-r") + 1]).read_text()
        return Proc(stdout=(FIXTURES / "pip_audit.json").read_text(), stderr="warning", returncode=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    data = audit.run_pip_audit(str(exe), "fastapi==0.1.0\n")
    assert "dependencies" in data
    assert seen["pins"] == "fastapi==0.1.0\n"
    for flag in ("--no-deps", "--disable-pip", "--format", "json"):
        assert flag in seen["cmd"]


def test_run_pip_audit_without_the_tool_says_how_to_install_it(tmp_path):
    with pytest.raises(audit.AuditError, match="pip install pip-audit"):
        audit.run_pip_audit(str(tmp_path / "missing"), "x==1\n")


def test_run_pip_audit_crash_is_an_error_not_an_all_clear(monkeypatch, tmp_path):
    exe = tmp_path / "pip-audit"
    exe.write_text("")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Proc(stderr="Traceback...\nValueError: boom", returncode=1))
    with pytest.raises(audit.AuditError, match="no report.*boom"):
        audit.run_pip_audit(str(exe), "x==1\n")


def test_run_pip_audit_timeout(monkeypatch, tmp_path):
    exe = tmp_path / "pip-audit"
    exe.write_text("")

    def slow(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(subprocess, "run", slow)
    with pytest.raises(audit.AuditError, match="did not finish"):
        audit.run_pip_audit(str(exe), "x==1\n", timeout=1)


def _frontend(tmp_path):
    (tmp_path / "package-lock.json").write_text((FIXTURES / "package-lock.json").read_text())
    return tmp_path


def test_run_npm_audit_reads_the_lock_file_report(monkeypatch, tmp_path):
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(cmd=cmd, cwd=kwargs["cwd"])
        return Proc(stdout=(FIXTURES / "npm_audit.json").read_text(), returncode=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    data, lock = audit.run_npm_audit(_frontend(tmp_path), npm="/usr/bin/npm")
    assert seen["cmd"] == ["/usr/bin/npm", "audit", "--package-lock-only", "--json"]
    assert seen["cwd"] == tmp_path
    assert "vulnerabilities" in data and "packages" in lock


def test_run_npm_audit_registry_failure_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Proc(stdout=(FIXTURES / "npm_audit_error.json").read_text(), returncode=1))
    with pytest.raises(audit.AuditError, match="ECONNREFUSED"):
        audit.run_npm_audit(_frontend(tmp_path), npm="/usr/bin/npm")


def test_run_npm_audit_needs_a_lock_file(tmp_path):
    with pytest.raises(audit.AuditError, match="package-lock.json"):
        audit.run_npm_audit(tmp_path, npm="/usr/bin/npm")


def test_run_npm_audit_without_npm(monkeypatch, tmp_path):
    monkeypatch.setattr(audit.shutil, "which", lambda name: None)
    with pytest.raises(audit.AuditError, match="--npm"):
        audit.run_npm_audit(_frontend(tmp_path))


# ========== INSTALLED PACKAGES ==========

def test_installed_pins_are_exact_and_leave_out_pip():
    pins = audit.installed_pins().splitlines()
    assert pins and all("==" in line and "@" not in line for line in pins)
    names = {line.split("==")[0].lower() for line in pins}
    assert "pytest" in names
    assert not names & {"pip", "setuptools", "wheel"}


# ========== ACCEPTED LIST ==========

def test_shipped_accepted_list_is_valid():
    # Loads without error; an empty list is valid (python-jose and ecdsa, the
    # first entries, left with the move to joserfc on 2026-12-01).
    entries = audit.load_accepted(BACKEND / "scripts" / "dependency_audit_accepted.json")
    assert isinstance(entries, list)


def test_accepted_entry_without_a_reason_is_refused(tmp_path):
    path = tmp_path / "accepted.json"
    path.write_text(json.dumps([{"id": "PYSEC-1", "package": "x", "date": "2026-12-01"}]))
    with pytest.raises(audit.AuditError, match="reason"):
        audit.load_accepted(path)


def test_missing_accepted_file_means_none_accepted(tmp_path):
    assert audit.load_accepted(tmp_path / "nope.json") == []


# ========== THE WHOLE CHECK ==========

def _patch_tools(monkeypatch, pip=None, npm=None):
    def pip_audit(*args, **kwargs):
        if isinstance(pip, Exception):
            raise pip
        return fixture("pip_audit.json")

    def npm_audit(*args, **kwargs):
        if isinstance(npm, Exception):
            raise npm
        return fixture("npm_audit_clean.json"), fixture("package-lock.json")

    monkeypatch.setattr(audit, "run_pip_audit", pip_audit)
    monkeypatch.setattr(audit, "run_npm_audit", npm_audit)


def _accepted_file(tmp_path, entries=ACCEPTED):
    path = tmp_path / "accepted.json"
    path.write_text(json.dumps(entries))
    return path


def test_run_check_all_clear_with_accepted(monkeypatch, tmp_path):
    _patch_tools(monkeypatch)
    report = audit.run_check("pip-audit", tmp_path, _accepted_file(tmp_path))
    assert report.findings == [] and len(report.accepted) == 2 and report.errors == []
    assert audit.exit_code(report) == 0
    report.ran_on = RAN_ON
    assert audit.subject(report, "ECTLogger") == f"ECTLogger dependency check: all clear - {DAY}"


def test_run_check_names_accepted_entries_that_match_nothing(monkeypatch, tmp_path):
    _patch_tools(monkeypatch)
    stale = ACCEPTED + [{"id": "PYSEC-0000-1", "package": "gone", "reason": "r", "date": "2026-12-01"}]
    report = audit.run_check("pip-audit", tmp_path, _accepted_file(tmp_path, stale))
    assert [e["package"] for e in report.unused_accepted] == ["gone"]


def test_one_half_failing_still_reports_the_other(monkeypatch, tmp_path):
    _patch_tools(monkeypatch, pip=audit.AuditError("pip-audit was not found at /x."))
    report = audit.run_check("pip-audit", tmp_path, _accepted_file(tmp_path, []))
    assert report.errors == ["Python packages: pip-audit was not found at /x."]
    assert [r.ecosystem for r in report.results] == [audit.FRONTEND]
    assert audit.exit_code(report) == 2
    report.ran_on = RAN_ON
    assert audit.subject(report, "ECTLogger") == f"ECTLogger dependency check could not run - {DAY}"
    assert report.unused_accepted == []       # not judged when a half did not run


@pytest.mark.parametrize("count, subject", [
    (1, f"ECTLogger dependency check: 1 advisory - {DAY}"),
    (7, f"ECTLogger dependency check: 7 advisories - {DAY}"),
])
def test_subject_counts_advisories(count, subject):
    result = audit.EcosystemResult(audit.FRONTEND, findings=[object()] * count)
    assert audit.subject(report_of(result), "ECTLogger") == subject


def test_subject_date_is_the_eastern_day():
    from datetime import timezone
    late = audit.Report(ran_on=datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc))   # still Monday evening in New York
    assert audit.subject(late, "ECTLogger") == "ECTLogger dependency check: all clear - Mon, Dec 7"


# ========== THE EMAIL ==========

def test_findings_email(monkeypatch):
    report = report_of(pip_result(accepted=[]), npm_result())
    subject, html, text = audit_email.render(report)
    assert subject == f"ECTLogger dependency check: 9 advisories - {DAY}"
    assert "Frontend | 3 | 7 (1 critical, 1 high, 5 moderate) | 0" in text
    assert "Python | 4 | 2 | 0" in text
    for needle in ("python-jose", "PYSEC-2026-4298", "https://osv.dev/vulnerability/PYSEC-2026-4298",
                   "GHSA-xvch-5gv4-984h", "minimist 1.2.8", "Upgrade the packages listed"):
        assert needle in text
    assert 'href="https://osv.dev/vulnerability/PYSEC-2026-4298"' in html


def test_all_clear_email_lists_accepted_advisories():
    report = report_of(pip_result(), audit.EcosystemResult(audit.FRONTEND, checked=461))
    subject, html, text = audit_email.render(report)
    assert subject == f"ECTLogger dependency check: all clear - {DAY}"
    assert "No known advisories affect the packages this server runs." in text
    assert "Known, accepted" in text and "PYSEC-2026-4298" in text and "HS256 with a random secret." in text
    assert "Python | 4 | 0 | 2" in text
    assert "Upgrade the packages listed" not in text


def test_could_not_run_email_says_why_and_is_not_an_all_clear():
    report = report_of(errors=["Python packages: pip-audit was not found at /x."])
    subject, _, text = audit_email.render(report)
    assert subject == f"ECTLogger dependency check could not run - {DAY}"
    assert "pip-audit was not found at /x." in text
    assert "not an all clear" in text and "No known advisories" not in text


def test_email_names_packages_the_tool_skipped_and_stale_accepted_entries():
    stale = [{"id": "PYSEC-0000-1", "package": "gone", "reason": "r", "date": "2026-12-01"}]
    _, _, text = audit_email.render(report_of(pip_result(), unused=stale))
    assert "pyrage (URL requirements cannot be pinned" in text
    assert "PYSEC-0000-1 (gone)" in text


def test_email_text_from_a_tool_is_escaped():
    result = audit.EcosystemResult(audit.PYTHON, checked=1, findings=[audit.Advisory(
        ecosystem=audit.PYTHON, package="x", version="1", advisory_id="A-1", url="https://example.com/A-1",
        title="<script>alert(1)</script>", fixed_in="2")])
    _, html, _ = audit_email.render(report_of(result))
    assert "<script>" not in html


def test_email_uses_tables_not_flex_or_grid():
    source = (BACKEND / "app" / "email" / "dependency_audit.py").read_text()
    assert "display: flex" not in source and "display: grid" not in source


async def test_send_goes_to_each_address_through_send_email(monkeypatch):
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    failed = await audit_email.send_dependency_audit(["a@example.com", "b@example.com"], report_of(pip_result()))
    assert failed == []
    assert [m["to_email"] for m in sent] == ["a@example.com", "b@example.com"]
    assert all(m["subject"] == f"ECTLogger dependency check: all clear - {DAY}" for m in sent)


async def test_send_failure_is_returned_not_raised(monkeypatch):
    async def fake_send(**kwargs):
        if kwargs["to_email"] == "bad@example.com":
            raise RuntimeError("relay down")

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    failed = await audit_email.send_dependency_audit(["ok@example.com", "bad@example.com"], report_of(pip_result()))
    assert failed == ["bad@example.com"]


# ========== THE COMMAND ==========

@pytest.fixture()
def cli(monkeypatch):
    monkeypatch.chdir(os.getcwd())            # the script changes into backend/ when loaded
    spec = importlib.util.spec_from_file_location("dependency_audit_cli", BACKEND / "scripts" / "dependency_audit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Args:
    def __init__(self, **kwargs):
        self.dry_run, self.to, self.pip_audit, self.npm = False, None, "pip-audit", None
        self.frontend, self.accepted = "frontend", "accepted.json"
        self.__dict__.update(kwargs)


@pytest.fixture()
def admins(monkeypatch, engine):
    """The command reads recipients from the app's own session factory; point
    it at the test database."""
    import app.database as database
    monkeypatch.setattr(database, "AsyncSessionLocal", sessionmaker(engine, class_=AsyncSession, expire_on_commit=False))


async def _users(db):
    db.add_all([
        User(email="admin@test.com", callsign="KC1ADM", role=UserRole.ADMIN, is_active=True),
        User(email="admin2@test.com", callsign="KC1AD2", role=UserRole.ADMIN, is_active=True),
        User(email="gone@test.com", callsign="KC1OLD", role=UserRole.ADMIN, is_active=False),
        User(email="member@test.com", callsign="KC1MEM", role=UserRole.USER, is_active=True),
    ])
    await db.commit()


def _patch_run_check(monkeypatch, report):
    monkeypatch.setattr(audit, "run_check", lambda *a, **k: report)


async def test_command_emails_every_active_admin_and_nobody_else(cli, admins, db, monkeypatch, capsys):
    await _users(db)
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs)

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    _patch_run_check(monkeypatch, report_of(pip_result()))
    assert await cli._main(Args()) == 0
    assert sorted(m["to_email"] for m in sent) == ["admin2@test.com", "admin@test.com"]
    assert "sent to 2 of 2 admins" in capsys.readouterr().out


async def test_command_dry_run_prints_and_sends_nothing(cli, admins, db, monkeypatch, capsys):
    await _users(db)

    async def fake_send(**kwargs):
        raise AssertionError("a dry run must not send")

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    _patch_run_check(monkeypatch, report_of(pip_result()))
    assert await cli._main(Args(dry_run=True)) == 0
    out = capsys.readouterr().out
    assert f"Subject:    ECTLogger dependency check: all clear - {DAY}" in out
    assert "admin@test.com" in out and "member@test.com" not in out
    assert "PYSEC-2026-4298" in out


async def test_command_to_overrides_the_admins(cli, monkeypatch):
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs["to_email"])

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    _patch_run_check(monkeypatch, report_of(pip_result()))
    assert await cli._main(Args(to="me@example.com")) == 0
    assert sent == ["me@example.com"]


async def test_command_exits_nonzero_when_the_check_could_not_run_but_still_emails(cli, admins, db, monkeypatch):
    await _users(db)
    sent = []

    async def fake_send(**kwargs):
        sent.append(kwargs["subject"])

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    _patch_run_check(monkeypatch, report_of(errors=["Python packages: pip-audit was not found at /x."]))
    assert await cli._main(Args()) == 2
    assert sent == [f"ECTLogger dependency check could not run - {DAY}"] * 2


async def test_command_with_no_admins_exits_4(cli, admins, db, monkeypatch):
    _patch_run_check(monkeypatch, report_of(pip_result()))
    assert await cli._main(Args()) == 4


async def test_command_exits_3_when_a_send_fails(cli, admins, db, monkeypatch):
    await _users(db)

    async def fake_send(**kwargs):
        raise RuntimeError("relay down")

    monkeypatch.setattr(audit_email, "send_email", fake_send)
    _patch_run_check(monkeypatch, report_of(pip_result()))
    assert await cli._main(Args()) == 3


def test_first_sentence_drops_markdown_headings():
    text = "## Summary\nAn issue in the DER parser can raise exceptions. More detail follows."
    assert audit._first_sentence(text) == "An issue in the DER parser can raise exceptions."
