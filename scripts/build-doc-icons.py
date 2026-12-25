#!/usr/bin/env python3
"""Generates assets/css/doc-icons.css, the toolbar icons the documentation
shows beside a button's name.

    python3 scripts/build-doc-icons.py [path/to/@mui/icons-material/esm]

A page writes the icon as an empty span before the button's bold name:

    <span class="btn-icon btn-icon-audio" aria-hidden="true"></span> **Audio**

The span is a CSS mask filled with the button's color, so it needs no Liquid
(page content is not run through Liquid, see _config.yml), no script, and
nothing for a screen reader to announce: the bold name is the label.

BUTTONS below is the one list. Each slug names the button the way the app
labels it. Icon and tone come from the app's own code, so change them here
when the app changes:

  - toolbar: frontend/src/components/netview/netToolbarItems.tsx (`Icon:`, and
    `groupedColor:` or `color:`) and netToolbarLayout.ts (Panels, Net, You)
  - Reports menu: frontend/src/components/netview/NetViewHeader.tsx, reportGroups
  - Coverage panel: frontend/src/components/netview/CoveragePanel.tsx (panelActions)

The icon shapes are Material Icons from @mui/icons-material (MIT license),
read from the installed package so nothing is typed by hand. Run `npm ci` in
frontend/ first if it is not installed.
"""

import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_ICONS = REPO / "frontend" / "node_modules" / "@mui" / "icons-material" / "esm"
OUT = REPO / "assets" / "css" / "doc-icons.css"

# The app's own colors for each tone. Light values are the app's (the
# toolbar's neutral is #4a4f55 light, #b0b7c0 dark; primary is the default
# ECTLogger Blue theme). Where the app's value is below 3:1 on the docs'
# surfaces (WCAG 1.4.11), the docs use a darker or lighter shade of the same
# hue; the notes say which.
TONES = {
    #            light      dark
    "primary": ("#1976d2", "#90caf9"),  # theme primary
    "neutral": ("#4a4f55", "#b0b7c0"),  # menu and panel icons
    "pink":    ("#dc004e", "#f48fb1"),  # theme secondary: Audio, Roles
    "orange":  ("#e65100", "#ffa726"),  # Stats, Claim NCS, Open lobby; app's #ed6c02 is 2.9:1 on the docs' alt surface
    "green":   ("#2e7d32", "#66bb6a"),  # Import, Start net, Go live
    "red":     ("#d32f2f", "#f28b82"),  # Check out, Close net
}

# slug -> (MUI icon, tone)
BUTTONS = {
    # ---- toolbar, information group ----
    "bulk-add": ("FastForward", "primary"),
    "search": ("Search", "primary"),
    "map": ("Map", "primary"),
    "coverage": ("Hearing", "primary"),
    "traffic": ("Mail", "primary"),
    "off-net": ("CellTower", "primary"),
    "drill-plan": ("Assignment", "primary"),
    "script": ("Article", "primary"),
    "announcements": ("Campaign", "primary"),
    "notes": ("SpeakerNotes", "primary"),
    "stats": ("BarChart", "orange"),
    "topics": ("History", "primary"),
    "audio": ("VolumeUp", "pink"),
    "website": ("Language", "primary"),
    "sites": ("Place", "primary"),
    "net-info": ("Info", "primary"),
    "open-lobby": ("MeetingRoom", "orange"),
    "start-net": ("PlayArrow", "green"),
    # ---- toolbar, management group ----
    "import": ("UploadFile", "green"),
    "edit-net": ("Edit", "primary"),
    "roles": ("Group", "pink"),
    "role-ncs": ("WorkspacePremium", "primary"),
    "claim-ncs": ("WorkspacePremium", "orange"),
    "raise-hand": ("PanTool", "orange"),
    "step-away": ("PauseCircleOutline", "primary"),
    "just-listening": ("Headphones", "primary"),
    "i-hear": ("Hearing", "primary"),
    "check-out": ("Logout", "red"),
    "check-in": ("Login", "primary"),
    "edit-check-in": ("EditNote", "primary"),
    "go-live": ("PlayArrow", "green"),
    "close-net": ("Close", "red"),
    "archive": ("Archive", "primary"),
    "delete": ("Delete", "red"),
    "reports": ("Description", "primary"),
    "reopen": ("Replay", "primary"),
    "unarchive": ("Unarchive", "primary"),
    # ---- toolbar menus ----
    "panels": ("DashboardOutlined", "primary"),
    "net": ("SettingsOutlined", "primary"),
    "you": ("Check", "primary"),
    "participant": ("Group", "primary"),
    "earlier-toolbar": ("SwapHoriz", "primary"),
    # ---- Reports menu (menu icons take the neutral color) ----
    "report-net-report": ("Assessment", "neutral"),
    "report-ics309-pdf": ("PictureAsPdf", "neutral"),
    "report-ics309-csv": ("Description", "neutral"),
    "report-ics214": ("EditNote", "neutral"),
    "report-ics205": ("SettingsInputAntenna", "neutral"),
    "report-checkins-csv": ("Download", "neutral"),
    # ---- Coverage panel buttons ----
    "panel-search": ("Search", "neutral"),
    "panel-export-pdf": ("PictureAsPdf", "neutral"),
    "panel-export-csv": ("Download", "neutral"),
    "panel-show-on-map": ("Map", "neutral"),
}


def icon_path(icons_dir, name):
    source = (icons_dir / f"{name}.js").read_text(encoding="utf-8")
    paths = re.findall(r'\bd:\s*"([^"]+)"', source)
    if not paths or "pacity" in source:
        sys.exit(f"{name}.js has no path, or a translucent one; this script draws solid shapes only")
    # An icon of several solid paths (CellTower) is one shape.
    return " ".join(paths)


def data_uri(path):
    # Quoted in CSS with double quotes; the SVG uses single quotes. Only the
    # characters that end or confuse a url() need escaping.
    svg = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='{path}'/></svg>"
    return "data:image/svg+xml," + svg.replace("<", "%3C").replace(">", "%3E").replace("#", "%23")


def main():
    icons_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ICONS
    if not icons_dir.is_dir():
        sys.exit(f"{icons_dir} not found; run `npm ci` in frontend/ or pass the icons-material/esm path")

    by_icon = defaultdict(list)
    by_tone = defaultdict(list)
    for slug, (icon, tone) in BUTTONS.items():
        by_icon[icon].append(slug)
        by_tone[tone].append(slug)

    def selectors(slugs):
        return ",\n".join(f".btn-icon-{s}" for s in slugs)

    light = "\n".join(f"  --btn-icon-{t}: {c[0]};" for t, c in TONES.items())
    dark = "\n".join(f"  --btn-icon-{t}: {c[1]};" for t, c in TONES.items())
    dark_nested = "\n".join(f"    --btn-icon-{t}: {c[1]};" for t, c in TONES.items())

    css = [f"""/* GENERATED by scripts/build-doc-icons.py. Do not edit by hand.

   The toolbar icons the documentation shows beside a button's name. Shapes are
   Material Icons from @mui/icons-material (MIT license). */

:root {{
{light}
}}

/* Same two dark-mode triggers as site.css: the toggle's class, and the
   system setting when the reader has not chosen a theme. */
:root.dark-mode {{
{dark}
}}
@media (prefers-color-scheme: dark) {{
  :root:not(.light-mode) {{
{dark_nested}
  }}
}}

/* Sized to the surrounding text. aria-hidden in the markup: the bold name
   beside the icon is the label. */
.btn-icon {{
  display: inline-block;
  width: 1.15em;
  height: 1.15em;
  margin-right: 0.2em;
  vertical-align: -0.2em;
  background-color: currentColor;
  -webkit-mask: center / contain no-repeat;
  mask: center / contain no-repeat;
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
}}
"""]

    css.append("/* ========== COLORS ========== */")
    for tone, slugs in by_tone.items():
        css.append(f"{selectors(slugs)} {{\n  background-color: var(--btn-icon-{tone});\n}}")

    css.append("/* ========== SHAPES ========== */")
    for icon in sorted(by_icon):
        uri = data_uri(icon_path(icons_dir, icon))
        css.append(f'{selectors(by_icon[icon])} {{\n  -webkit-mask-image: url("{uri}");\n  mask-image: url("{uri}");\n}}')

    # Last, so it beats the color rules above (same specificity, later wins).
    css.append("""/* ========== HIGH CONTRAST ========== */
/* Windows high contrast overrides background colors; keep the mask visible. */
@media (forced-colors: active) {
  .btn-icon {
    forced-color-adjust: none;
    background-color: CanvasText;
  }
}""")

    OUT.write_text("\n\n".join(css) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(BUTTONS)} buttons, {len(by_icon)} shapes")


if __name__ == "__main__":
    main()
