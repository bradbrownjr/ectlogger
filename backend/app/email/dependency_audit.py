"""The weekly dependency check, mailed to every active admin
(scripts/dependency_audit.py; the check itself is services/dependency_audit.py).

Layout is tables only: classic Outlook renders neither flexbox nor grid
(DEVELOPMENT.md "How every email is built")."""
import socket
from datetime import datetime, timezone

from jinja2 import Environment

from app.config import settings
from app.email.base import html_to_text, send_email
from app.logger import logger
from app.services import dependency_audit as audit

# autoescape: advisory titles and tool errors are text from outside.
_TEMPLATE = Environment(autoescape=True).from_string("""
<!DOCTYPE html>
<html>
<head>
    <style>
        body { font-family: Arial, sans-serif; line-height: 1.5; color: #333; }
        .container { max-width: 680px; margin: 0 auto; padding: 20px; }
        h2 { color: {{ accent }}; margin-bottom: 4px; }
        h3 { margin: 24px 0 6px 0; }
        table { border-collapse: collapse; width: 100%; font-size: 14px; }
        th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #ddd; vertical-align: top; }
        th { background: #f5f5f5; }
        .error { background: #fdecea; border-left: 4px solid #d32f2f; padding: 8px 14px; margin: 10px 0; }
        .note { color: #555; font-size: 13px; }
        .footer { margin-top: 30px; font-size: 12px; color: #666; }
    </style>
</head>
<body>
    <div class="container">
        <h2>{{ heading }}</h2>
        <p class="note">{{ server }} &middot; {{ when }}</p>

        {% for error in errors %}<div class="error">{{ error }}</div>{% endfor %}
        {% if errors %}<p>The check did not finish, so this email is not an all clear. Fix the cause and run it again with <code>backend/scripts/dependency_audit.py</code>.</p>{% endif %}

        {% if results %}
        <table>
            <tr><th>Packages</th><th>Checked</th><th>Advisories</th><th>Known, accepted</th></tr>
            {% for r in results %}
            <tr><td>{{ r.ecosystem }}</td><td>{{ r.checked }}</td><td>{{ r.findings|length }}{% if r.severities %} ({{ r.severities }}){% endif %}</td><td>{{ r.accepted|length }}</td></tr>
            {% endfor %}
        </table>
        {% endif %}

        {% if findings %}
        <h3>Advisories</h3>
        <table>
            <tr><th>Package</th><th>Installed</th><th>Advisory</th><th>Fixed in</th></tr>
            {% for a in findings %}
            <tr>
                <td>{{ a.package }} ({{ a.ecosystem }})</td>
                <td>{{ a.version }}</td>
                <td><a href="{{ a.url }}">{{ a.advisory_id }}</a>{% if a.severity %} ({{ a.severity }}){% endif %}<br>{{ a.title }}</td>
                <td>{{ a.fixed_in }}</td>
            </tr>
            {% endfor %}
        </table>
        <p>Upgrade the packages listed, test, and deploy. Python packages go in <code>backend/requirements.txt</code>; frontend packages go in <code>frontend/package.json</code> and its lock file. If an advisory does not apply to this site, add it to <code>backend/scripts/dependency_audit_accepted.json</code> with the reason.</p>
        {% elif not errors %}
        <p>No known advisories affect the packages this server runs.</p>
        {% endif %}

        {% if not_checked %}
        <h3>Not checked</h3>
        <p>The tool skipped these Python packages, so nothing is known about them:</p>
        <ul>{% for item in not_checked %}<li>{{ item }}</li>{% endfor %}</ul>
        {% endif %}

        {% if accepted %}
        <h3>Known, accepted</h3>
        <p class="note">Someone decided these need no action. They are not counted above.</p>
        <table>
            <tr><th>Package</th><th>Advisory</th><th>Fixed in</th><th>Why it is accepted</th></tr>
            {% for a in accepted %}
            <tr>
                <td>{{ a.package }} {{ a.version }}</td>
                <td><a href="{{ a.url }}">{{ a.advisory_id }}</a></td>
                <td>{{ a.fixed_in }}</td>
                <td>{{ a.reason }} ({{ a.accepted_on }})</td>
            </tr>
            {% endfor %}
        </table>
        {% endif %}

        {% if unused %}
        <h3>Accepted entries that matched nothing</h3>
        <p>These no longer match any advisory and can be deleted from <code>dependency_audit_accepted.json</code>: {% for e in unused %}{{ e.id }} ({{ e.package }}){% if not loop.last %}, {% endif %}{% endfor %}.</p>
        {% endif %}

        <div class="footer">
            <p>Sent to every administrator of {{ app_name }}, once a week.</p>
        </div>
    </div>
</body>
</html>
""")


def _severity_counts(findings: list) -> str:
    counts = {}
    for a in findings:
        if a.severity:
            counts[a.severity] = counts.get(a.severity, 0) + 1
    return ", ".join(f"{counts[s]} {s}" for s in audit.SEVERITY_ORDER if s in counts)


def render(report: audit.Report) -> tuple[str, str, str]:
    """(subject, html, plain text) for *report*."""
    title = audit.subject(report, settings.app_name)
    if report.errors:
        heading, accent = "The dependency check could not run", "#d32f2f"
    elif report.findings:
        count = len(report.findings)
        heading, accent = f"{count} {'advisory' if count == 1 else 'advisories'} found in this site's packages", "#ed6c02"
    else:
        heading, accent = "Dependency check: all clear", "#2e7d32"
    results = [
        {"ecosystem": r.ecosystem, "checked": r.checked, "findings": r.findings,
         "accepted": r.accepted, "severities": _severity_counts(r.findings)}
        for r in report.results
    ]
    html = _TEMPLATE.render(
        heading=heading, accent=accent, errors=report.errors, results=results,
        findings=report.findings, accepted=report.accepted, unused=report.unused_accepted,
        not_checked=[item for r in report.results for item in r.not_checked],
        server=f"{socket.gethostname()} ({settings.frontend_url})",
        when=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        app_name=settings.app_name,
    )
    return title, html, html_to_text(html)


async def send_dependency_audit(recipients: list[str], report: audit.Report) -> list[str]:
    """Mail *report* to each address. Returns the addresses that failed, so
    the script can exit non-zero (cron's log is the only other record)."""
    title, html, _ = render(report)
    failed = []
    for address in recipients:
        try:
            await send_email(to_email=address, subject=title, html_content=html)
        except Exception as exc:
            logger.error("DEPENDENCY_AUDIT", f"Could not send the dependency check to {address}: {exc}")
            failed.append(address)
    return failed
