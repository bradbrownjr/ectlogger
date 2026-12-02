#!/usr/bin/env python3
"""Weekly dependency check: look for known advisories in the Python packages
this server runs and the frontend packages it is built from, and email every
admin the result (all clear, a list of advisories, or "could not run").

    dependency_audit.py                 Run the check and send the email
    dependency_audit.py --dry-run       Run it and print the email instead of sending
    dependency_audit.py --to ME@HOST    Send to this address only (testing)

Run it with the app's own interpreter, so the Python half audits what the
service really runs:

    cd backend && venv/bin/python scripts/dependency_audit.py

pip-audit is not part of the app. It lives in its own virtual environment
(default ~/ectlogger-audit-venv, see --pip-audit). npm must be on PATH or
given with --npm. Both halves need the network.

Exit code: 0 when the check ran and the email went out (whether or not it
found anything), 2 when part of the check could not run, 3 when an email
could not be sent, 4 when there is no one to send to. See docs/DEVELOPMENT.md
"Weekly dependency check".
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
os.chdir(BACKEND_DIR)  # the .env and a relative SQLite path resolve as they do for the service
sys.path.insert(0, str(BACKEND_DIR))

from app.services import dependency_audit as audit  # noqa: E402  (no config needed for this)

DEFAULT_PIP_AUDIT = "~/ectlogger-audit-venv/bin/pip-audit"
DEFAULT_ACCEPTED = BACKEND_DIR / "scripts" / "dependency_audit_accepted.json"


async def _recipients(override):
    if override:
        return [override]
    import app.models  # noqa: F401  registers every table
    from app.services.admins import active_admin_emails
    from app.database import AsyncSessionLocal, engine

    engine.echo = False  # APP_ENV=development turns on SQL echo; not wanted in a cron log
    try:
        async with AsyncSessionLocal() as db:
            return await active_admin_emails(db)
    finally:
        await engine.dispose()


async def _main(args) -> int:
    report = audit.run_check(args.pip_audit, Path(args.frontend), Path(args.accepted), args.npm)
    code = audit.exit_code(report)

    from app.email.dependency_audit import render, send_dependency_audit

    recipients = await _recipients(args.to)
    subject, _, text = render(report)
    for error in report.errors:
        print(f"Could not run: {error}", file=sys.stderr)

    if args.dry_run:
        print(f"Subject:    {subject}")
        print(f"Recipients: {', '.join(recipients) or '(none)'}")
        print("-" * 60)
        print(text)
        return code

    if not recipients:
        print("No active admin accounts to send to.", file=sys.stderr)
        return 4
    from app.config import settings
    if not settings.email_enabled:
        print("EMAIL_ENABLED is false on this server, so nothing was sent.")
    failed = await send_dependency_audit(recipients, report)
    print(f"{subject}: sent to {len(recipients) - len(failed)} of {len(recipients)} admins.")
    if failed:
        print(f"Not delivered: {', '.join(failed)}", file=sys.stderr)
        return code or 3
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="print the email instead of sending it")
    parser.add_argument("--to", metavar="ADDRESS", help="send to this address only, not to the admins")
    parser.add_argument("--pip-audit", default=DEFAULT_PIP_AUDIT,
                        help=f"path to pip-audit (default {DEFAULT_PIP_AUDIT})")
    parser.add_argument("--npm", help="path to npm (default: found on PATH)")
    parser.add_argument("--frontend", default=str(BACKEND_DIR.parent / "frontend"),
                        help="the frontend folder holding package-lock.json (default ../frontend)")
    parser.add_argument("--accepted", default=str(DEFAULT_ACCEPTED),
                        help="JSON list of accepted advisories (default scripts/dependency_audit_accepted.json)")
    return asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
