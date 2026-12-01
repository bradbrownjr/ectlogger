"""
Every email's CSS is copied into style attributes (GitHub #22).

A net log that was forwarded lost its look, because many mail apps drop a
<style> block in <head> on forward. email/base.py::_build_message now inlines
the CSS for every email, keeps the <style> block for the apps that honour
it, and sends the HTML as it was if inlining fails. The ICS-309 header used
display:flex and display:grid, which classic Outlook for Windows never
renders, so the email templates lay out with tables only.
"""
import re
from pathlib import Path

from app.email import base
from app.email.net_logs import build_ics309_log_email, build_net_log_email

from tests.test_report_sections import _full_kwargs

EMAIL_DIR = Path(base.__file__).parent


def _html_and_text(message):
    text, html = message.get_payload()
    return html.get_payload(decode=True).decode(), text.get_payload(decode=True).decode()


def _ics309_html():
    kwargs = _full_kwargs(
        sections={"ics309_log"}, ncs_callsign="W1PINE",
        frequencies=["146.520 FM"],
        log_entries=[{"time": "19:00", "from_station": "W1PINE", "to_station": "NET", "message": "Check-in"}],
    )
    return build_ics309_log_email(**kwargs).html


def test_css_is_inlined_and_the_style_block_kept():
    html = "<html><head><style>p { color: red; } @media (max-width: 600px) { p { color: blue; } }</style></head><body><p>Hi</p></body></html>"
    sent, _ = _html_and_text(base._build_message("a@example.com", "Hi", html))
    assert '<p style="color:red">Hi</p>' in sent
    # The block stays for apps that honour it, @media rule included.
    assert "<style>" in sent and "@media (max-width: 600px)" in sent


def test_plain_net_log_cells_carry_their_style():
    html = build_net_log_email(**_full_kwargs()).html
    sent, _ = _html_and_text(base._build_message("a@example.com", "Log", html))
    assert re.search(r'<th style="[^"]*background-color:#1976d2', sent)
    assert re.search(r'<td style="[^"]*border:1px solid #ddd', sent)
    assert re.search(r'<div class="summary" style="[^"]*background-color:#e3f2fd', sent)


def test_ics309_header_cells_carry_their_style():
    sent, _ = _html_and_text(base._build_message("a@example.com", "Log", _ics309_html()))
    assert re.search(r'<table class="form-header" role="presentation" style="[^"]*"', sent)
    assert re.search(r'<td class="header-cell" style="[^"]*border:1px solid #000', sent)
    assert re.search(r'<div class="form-number" style="[^"]*font-size:18px', sent)


def test_text_part_is_made_from_the_html_before_inlining(monkeypatch):
    seen = []
    monkeypatch.setattr(base, "html_to_text", lambda html: seen.append(html) or "text\n")
    html = "<html><head><style>p { color: red; }</style></head><body><p>Hi</p></body></html>"
    base._build_message("a@example.com", "Hi", html)
    assert seen == [html]


def test_ics309_header_reads_as_lines_in_the_text_part():
    _, text = _html_and_text(base._build_message("a@example.com", "Log", _ics309_html()))
    assert "ICS 309 Communications Log\n" in text
    assert ("1. Incident Name and Activation Number:\n\nTuesday Evening Club Net\n\n"
            "2. Operational Period (Date/Time):") in text
    # The spacer cells between the boxes add no " | ".
    assert not re.search(r"^\|", text, re.M)


def test_inlining_failure_sends_the_html_as_it_was(monkeypatch):
    class Broken:
        def inline(self, html):
            raise ValueError("boom")

    monkeypatch.setattr(base, "_INLINER", Broken())
    html = "<html><head><style>p { color: red; }</style></head><body><p>Hi</p></body></html>"
    sent, text = _html_and_text(base._build_message("a@example.com", "Hi", html))
    assert sent == html
    assert text == "Hi\n"


def test_remote_stylesheets_are_never_loaded():
    html = '<html><head><link rel="stylesheet" href="http://192.0.2.1/x.css"></head><body><p>Hi</p></body></html>'
    # Would raise (and be logged) if the inliner tried to fetch it.
    assert "<p>Hi</p>" in base._INLINER.inline(html)


def test_no_flex_or_grid_layout_in_email_templates():
    for path in EMAIL_DIR.glob("*.py"):
        source = path.read_text()
        assert not re.search(r"display\s*:\s*(inline-)?(flex|grid)", source), path.name
        assert not re.search(r"grid-template|flex-direction|justify-content", source), path.name
