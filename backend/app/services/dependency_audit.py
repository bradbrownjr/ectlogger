"""Weekly dependency check: what pip-audit and npm audit say about the
packages this instance runs, as one report (scripts/dependency_audit.py runs
it, app/email/dependency_audit.py mails it).

Tool behaviour relied on here:
- pip-audit (https://github.com/pypa/pip-audit): `--no-deps -r FILE` audits
  an exactly pinned list without resolving anything, `--format json` writes
  {"dependencies": [{"name", "version", "vulns": [{"id", "fix_versions",
  "aliases", "description"}]}, {"name", "skip_reason"}]}, and the exit code is
  0 when nothing was found and 1 when something was. A crash also exits 1, so
  the JSON, not the exit code, says whether the audit ran.
- npm (https://docs.npmjs.com/cli/v10/commands/npm-audit): `npm audit
  --package-lock-only --json` audits package-lock.json without node_modules.
  The report's "vulnerabilities" map holds one entry per affected package.
  Its "via" list holds the advisories that hit the package itself (objects)
  and the names of other affected packages it pulls in (strings). The exit
  code is non-zero when anything is found.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from importlib import metadata
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from app.utils import format_net_date

# The admins' zone: the date in a subject is the day the email lands for them.
SUBJECT_ZONE = ZoneInfo("America/New_York")

PYTHON = "Python"
FRONTEND = "Frontend"

NO_FIX = "No fix released yet"

# What `pip freeze` leaves out unless given --all.
FREEZE_SKIPS = {"pip", "setuptools", "wheel", "distribute"}

# npm's severities, worst first. pip-audit gives none.
SEVERITY_ORDER = ["critical", "high", "moderate", "low", "info"]


class AuditError(Exception):
    """The check itself could not run. The message goes into the email."""


@dataclass
class Advisory:
    ecosystem: str
    package: str
    version: str
    advisory_id: str
    url: str
    title: str
    fixed_in: str
    severity: str = ""
    aliases: list = field(default_factory=list)
    reason: str = ""          # why it is accepted, set on accepted ones
    accepted_on: str = ""


@dataclass
class EcosystemResult:
    ecosystem: str
    checked: int = 0
    findings: list = field(default_factory=list)
    accepted: list = field(default_factory=list)
    not_checked: list = field(default_factory=list)   # package names the tool skipped


def _now() -> datetime:
    return datetime.now(SUBJECT_ZONE)


@dataclass
class Report:
    ran_on: datetime = field(default_factory=_now)    # in SUBJECT_ZONE; tests set it
    results: list = field(default_factory=list)       # EcosystemResult
    errors: list = field(default_factory=list)        # one sentence per part that could not run
    unused_accepted: list = field(default_factory=list)   # accepted entries that matched nothing

    @property
    def findings(self) -> list:
        return [a for r in self.results for a in r.findings]

    @property
    def accepted(self) -> list:
        return [a for r in self.results for a in r.accepted]


# ========== ACCEPTED ADVISORIES ==========

def load_accepted(path: Path) -> list[dict]:
    """The advisories someone decided to live with (see DEVELOPMENT.md "Weekly
    dependency check"). Each entry needs an id, a package, a reason and a date,
    so the list never holds a bare silence."""
    try:
        entries = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise AuditError(f"The accepted-advisories file {path} could not be read: {exc}")
    if not isinstance(entries, list):
        raise AuditError(f"The accepted-advisories file {path} must hold a list.")
    for entry in entries:
        missing = [key for key in ("id", "package", "reason", "date") if not entry.get(key)]
        if missing:
            raise AuditError(f"An entry in {path} is missing {', '.join(missing)}: {entry}")
    return entries


def _normalize(name: str) -> str:
    """Package names compare the way pip and npm do: case and -_. folded."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _accepted_entry(accepted: list[dict], package: str, ids: list[str]) -> Optional[dict]:
    wanted = {i.lower() for i in ids if i}
    for entry in accepted:
        if _normalize(entry["package"]) == _normalize(package) and entry["id"].lower() in wanted:
            return entry
    return None


def _split(advisories: list[Advisory], accepted: list[dict], used: set) -> tuple[list, list]:
    """Findings and accepted ones. *used* collects the accepted entries that
    matched, so the ones that matched nothing can be reported."""
    findings, known = [], []
    for adv in advisories:
        entry = _accepted_entry(accepted, adv.package, [adv.advisory_id, *adv.aliases])
        if entry is None:
            findings.append(adv)
            continue
        used.add((entry["id"], entry["package"]))
        adv.reason, adv.accepted_on = entry["reason"], entry["date"]
        known.append(adv)
    return findings, known


# ========== PYTHON ==========

def installed_pins() -> str:
    """name==version for every package in the environment this interpreter
    runs, which is what production runs. Read from the installed package
    metadata, the same data `pip freeze` prints (and, like it, leaving out
    pip, setuptools and wheel, which are tools and not part of the app), but
    with no pip involved and no `name @ file://...` lines, which pip-audit
    cannot pin."""
    seen = {}
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        if name and _normalize(name) not in FREEZE_SKIPS:
            seen[_normalize(name)] = (name, dist.version)
    return "\n".join(f"{name}=={version}" for name, version in sorted(seen.values(), key=lambda p: p[0].lower())) + "\n"


def osv_url(advisory_id: str) -> str:
    """OSV (https://osv.dev) resolves PYSEC, GHSA and CVE ids alike."""
    return f"https://osv.dev/vulnerability/{advisory_id}"


def run_pip_audit(pip_audit: str, pins: str, timeout: int = 600) -> dict:
    path = Path(pip_audit).expanduser()
    exe = str(path) if path.is_file() else shutil.which(pip_audit)
    if not exe:
        raise AuditError(
            f"pip-audit was not found at {pip_audit}. Install it in its own virtual environment "
            "(python3 -m venv ~/ectlogger-audit-venv && ~/ectlogger-audit-venv/bin/pip install pip-audit) "
            "or pass --pip-audit with its path.")
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "requirements.txt"
        requirements.write_text(pins, encoding="utf-8")
        try:
            proc = subprocess.run(
                [exe, "--no-deps", "--disable-pip", "-r", str(requirements), "--format", "json",
                 "--progress-spinner", "off"],
                capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise AuditError(f"pip-audit did not finish within {timeout} seconds.")
        except OSError as exc:
            raise AuditError(f"pip-audit could not be started: {exc}")
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        raise AuditError(f"pip-audit gave no report (exit {proc.returncode}): {_tail(proc.stderr)}")
    if not isinstance(data, dict) or "dependencies" not in data:
        raise AuditError(f"pip-audit gave a report in an unexpected shape (exit {proc.returncode}).")
    return data


def parse_pip_audit(data: dict, accepted: list[dict], used: set) -> EcosystemResult:
    advisories, result = [], EcosystemResult(PYTHON)
    for dep in data["dependencies"]:
        if "skip_reason" in dep:
            result.not_checked.append(f"{dep['name']} ({dep['skip_reason']})")
            continue
        result.checked += 1
        seen = set()
        for vuln in dep.get("vulns", []):
            if vuln["id"] in seen:     # pip-audit repeats a record that two sources both hold
                continue
            seen.add(vuln["id"])
            fixes = vuln.get("fix_versions") or []
            advisories.append(Advisory(
                ecosystem=PYTHON, package=dep["name"], version=dep["version"],
                advisory_id=vuln["id"], url=osv_url(vuln["id"]),
                title=_first_sentence(vuln.get("description", "")),
                fixed_in=", ".join(fixes) if fixes else NO_FIX,
                aliases=list(vuln.get("aliases") or [])))
    result.findings, result.accepted = _split(advisories, accepted, used)
    return result


# ========== FRONTEND ==========

def run_npm_audit(frontend_dir: Path, npm: Optional[str] = None, timeout: int = 300) -> tuple[dict, dict]:
    """(npm's report, package-lock.json). The lock file gives each affected
    package's installed version, which the report leaves out."""
    exe = npm or shutil.which("npm")
    if not exe:
        raise AuditError("npm was not found on this server's PATH. Cron's PATH is short: "
                         "pass --npm with its full path, or set PATH in the crontab.")
    lock_path = Path(frontend_dir) / "package-lock.json"
    if not lock_path.is_file():
        raise AuditError(f"{lock_path} does not exist, so there is nothing for npm audit to read.")
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AuditError(f"{lock_path} could not be read: {exc}")
    try:
        proc = subprocess.run(
            [exe, "audit", "--package-lock-only", "--json"],
            cwd=frontend_dir, capture_output=True, text=True, timeout=timeout,
            env={**os.environ, "NO_UPDATE_NOTIFIER": "1"})
    except subprocess.TimeoutExpired:
        raise AuditError(f"npm audit did not finish within {timeout} seconds.")
    except OSError as exc:
        raise AuditError(f"npm could not be started: {exc}")
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        raise AuditError(f"npm audit gave no report (exit {proc.returncode}): {_tail(proc.stderr)}")
    if not isinstance(data, dict):
        raise AuditError("npm audit gave a report in an unexpected shape.")
    if "error" in data:
        detail = data.get("message") or (data["error"] or {}).get("summary") or "no reason given"
        raise AuditError(f"npm audit failed: {detail}")
    if "vulnerabilities" not in data:
        raise AuditError("npm audit gave a report in an unexpected shape.")
    return data, lock


def parse_npm_audit(data: dict, lock: dict, accepted: list[dict], used: set) -> EcosystemResult:
    result = EcosystemResult(FRONTEND, checked=(data.get("metadata", {}).get("dependencies", {}) or {}).get("total", 0))
    packages = lock.get("packages", {})
    advisories, seen = [], set()
    for name, entry in data["vulnerabilities"].items():
        versions = sorted({packages[node]["version"] for node in entry.get("nodes", []) if node in packages and "version" in packages[node]})
        build_only = all(packages.get(node, {}).get("dev") for node in entry.get("nodes", [])) if entry.get("nodes") else False
        for via in entry.get("via", []):
            if not isinstance(via, dict):     # a name: the advisory sits on that package's own entry
                continue
            key = (name, via.get("source") or via.get("url"))
            if key in seen:
                continue
            seen.add(key)
            ghsa = (via.get("url") or "").rsplit("/", 1)[-1]
            advisories.append(Advisory(
                ecosystem=FRONTEND, package=name, version=", ".join(versions) or "unknown",
                advisory_id=ghsa or str(via.get("source")), url=via.get("url") or "",
                title=via.get("title", ""), severity=via.get("severity", ""),
                fixed_in=_npm_fix(entry.get("fixAvailable"), name) + (" (build tool only)" if build_only else "")))
    result.findings, result.accepted = _split(advisories, accepted, used)
    result.findings.sort(key=lambda a: (SEVERITY_ORDER.index(a.severity) if a.severity in SEVERITY_ORDER else 99, a.package))
    return result


def _npm_fix(fix, package: str) -> str:
    if isinstance(fix, dict):
        text = f"{fix.get('name', package)} {fix.get('version', '')}".strip()
        return text + (" (major upgrade)" if fix.get("isSemVerMajor") else "")
    return "Available (npm audit fix)" if fix else NO_FIX


# ========== THE WHOLE CHECK ==========

def run_check(pip_audit: str, frontend_dir: Path, accepted_path: Path, npm: Optional[str] = None) -> Report:
    """Both halves. A half that cannot run is recorded and the other still
    runs, so one broken tool never hides the other's findings."""
    report = Report()
    used: set = set()
    try:
        accepted = load_accepted(accepted_path)
    except AuditError as exc:
        report.errors.append(str(exc))
        accepted = []
    try:
        report.results.append(parse_pip_audit(run_pip_audit(pip_audit, installed_pins()), accepted, used))
    except AuditError as exc:
        report.errors.append(f"Python packages: {exc}")
    try:
        data, lock = run_npm_audit(frontend_dir, npm)
        report.results.append(parse_npm_audit(data, lock, accepted, used))
    except AuditError as exc:
        report.errors.append(f"Frontend packages: {exc}")
    # An unused entry means nothing if a half did not run, so only say so when both did.
    if not report.errors:
        report.unused_accepted = [e for e in accepted if (e["id"], e["package"]) not in used]
    return report


def subject(report: Report, app_name: str) -> str:
    """Dated like a net's email subject (GitHub #19), so the weekly emails
    do not thread together."""
    day = format_net_date(report.ran_on.astimezone(SUBJECT_ZONE))
    if report.errors:
        return f"{app_name} dependency check could not run - {day}"
    count = len(report.findings)
    if count == 0:
        return f"{app_name} dependency check: all clear - {day}"
    return f"{app_name} dependency check: {count} {'advisory' if count == 1 else 'advisories'} - {day}"


def exit_code(report: Report) -> int:
    """Non-zero only when the check could not run, so cron's mail and log
    show a broken check. Findings are the email's job, not a failure."""
    return 2 if report.errors else 0


# ========== SMALL HELPERS ==========

def _first_sentence(text: str, limit: int = 220) -> str:
    # Advisory text is often Markdown that opens with a "## Summary" heading;
    # drop heading lines so the sentence starts with the advisory itself.
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    text = " ".join(text.split())
    match = re.search(r"(?<=[a-z0-9\)])\.(\s|$)", text)
    if match:
        text = text[:match.start() + 1]
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "..."


def _tail(text: str, lines: int = 3) -> str:
    kept = [line.strip() for line in (text or "").strip().splitlines() if line.strip()]
    return " / ".join(kept[-lines:]) or "no error text"
