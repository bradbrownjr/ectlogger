# ECTLogger Development Guide

## Project Structure

```
ectlogger/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, rate limiting, WebSocket, routers
│   │   ├── config.py            # Pydantic Settings (reads backend/.env)
│   │   ├── database.py          # Async SQLAlchemy session factory
│   │   ├── models.py            # All SQLAlchemy ORM models
│   │   ├── schemas.py           # All Pydantic request/response schemas
│   │   ├── auth.py              # JWT creation and verification
│   │   ├── dependencies.py      # FastAPI dependency functions (get_current_user, etc.)
│   │   ├── permissions.py       # check_net_permission, check_template_permission
│   │   ├── security.py          # Input sanitization, rate-limit helpers
│   │   ├── session_config.py    # Session rolling-renewal logic
│   │   ├── email_service.py     # EmailService facade — assembles email/*.py
│   │   ├── email/               # base, auth, net_lifecycle, reminders, net_logs, digest
│   │   ├── ncs_reminder_service.py  # Background NCS reminder scheduler
│   │   ├── whats_new_service.py     # Background "What's New" digest scheduler
│   │   ├── logger.py            # Structured application logger
│   │   ├── utils.py             # Shared utility functions
│   │   ├── traffic/              # Assisted Traffic Handling domain logic (not a router —
│   │   │                         # reused by the traffic routers, ICS-309 export, and stats)
│   │   │   ├── definitions.py    # Startup upsert of form_definitions from definitions/*.json
│   │   │   ├── definitions/      # manifest.json, radiogram.json, ics213.json, arl_messages.json
│   │   │   ├── nts_text.py       # normalize_nts_text, count_nts_check (NTS_SUBSTITUTIONS)
│   │   │   ├── radiogram.py, ics213.py, formatters.py  # per-form-type formatting/parsing
│   │   │   ├── arl.py            # ARL numbered-message catalog loader
│   │   │   ├── promote.py        # Form.field_values -> promoted columns (subject, precedence, ...)
│   │   │   ├── log.py            # append_entry (chain-of-custody), derive_disposition,
│   │   │   │                     #   compute_net_traffic_counts (shared by the summary endpoint
│   │   │   │                     #   and the net-close email)
│   │   │   ├── visibility.py     # form_visibility_clause — the D3 visibility WHERE clause
│   │   │   └── ics309.py         # Metadata-only ICS-309 row builder (never the message body)
│   │   └── routers/             # See "Backend router-split (facade) pattern" below
│   │       ├── auth.py, users.py, check_ins.py, frequencies.py, chat.py,
│   │       │   settings.py, ncs_rotation.py, ncs_schedule.py, security.py,
│   │       │   geocode.py, contacts.py, feedback.py   # single-file routers
│   │       ├── nets.py            # facade — includes nets_{core,polls,export,roles}
│   │       ├── templates.py       # facade — includes templates_{core,merge,subscriptions,topics}
│   │       ├── traffic.py         # facade — includes traffic_{definitions,forms,export}
│   │       │                      # (traffic_log.py — chain-of-custody append endpoint,
│   │       │                      # inbox, import, reminders — is a later phase, not registered yet)
│   │       └── statistics.py      # facade — includes statistics_{global,net,user,geo}
│   ├── migrations/              # Sequentially numbered Python migration scripts (sqlite3 direct)
│   │                             # — see "Migration content guidelines" in migrations/README.md
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # See "Frontend component-split pattern" below
│   │   │   ├── UserAvatar.tsx, Navbar.tsx, ...      # standalone shared components
│   │   │   ├── admin/            # Admin.tsx's extracted tab components
│   │   │   ├── create-net/       # CreateNet.tsx's extracted tab components
│   │   │   ├── create-schedule/  # CreateSchedule.tsx's extracted tab components
│   │   │   ├── dashboard/        # Dashboard.tsx's extracted pieces (NetCard, ...)
│   │   │   ├── forms/            # Shared form panels (used by CreateNet + CreateSchedule)
│   │   │   ├── ncs-staff/        # NCSStaffModal.tsx's extracted tab components
│   │   │   ├── netview/          # NetView.tsx's extracted dialogs/panels/tables, incl. TrafficPanel.tsx
│   │   │   ├── profile/          # Profile.tsx's extracted tab components
│   │   │   ├── scheduler/        # Scheduler.tsx's extracted pieces (ScheduleCard, ...)
│   │   │   └── traffic/          # pages/Traffic.tsx's extracted components (FormRenderer,
│   │   │                         # RadiogramAssist, TrafficTable, TrafficDetail, ...)
│   │   ├── hooks/                # useLocalStorage, useDialog, useApiData, useSortableTable,
│   │   │                         # useFavorites, useNetData, useNetWebSocket, useUserStats
│   │   ├── contexts/             # React contexts (AuthContext, ThemeContext, LocationContext)
│   │   ├── pages/                # Full-page components (one file per route) — the "smart"
│   │   │                         # controller that owns page-level state and data fetching
│   │   ├── services/
│   │   │   └── api.ts            # Axios client, all API call functions
│   │   ├── utils/                # dateUtils, pdfExport, userDisplay, apiErrors, etc.
│   │   ├── App.tsx               # Router, theme, global layout
│   │   ├── changelog.json        # Single source of truth for What's New content
│   │   └── main.tsx              # React entry point
│   └── public/
│       └── maintenance.html     # Static maintenance page (no JS framework)
├── docs/                        # All documentation
│   ├── DESIGN.md                # UI patterns and conventions — read before adding UI
│   ├── CHANGELOG.md             # Human-readable changelog
│   ├── ROADMAP.md               # Canonical feature roadmap
│   ├── PRODUCTION-DEPLOYMENT.md
│   ├── QUICKSTART.md
│   ├── start/ operators/ net-control/   # The documentation site's audience paths
│   ├── net-managers/ team-leads/ admins/ reference/ about/
│   └── img/                     # Figures, regenerated by scripts/docs-screenshots/run.sh
├── backend/.env                 # Local config (gitignored); copy from .env.example
├── run.sh                       # Consolidated operational script (start/update/maintenance)
├── start.sh                     # Still what install.sh, install-service.sh and the systemd unit run
├── update.sh                    # Still invoked by run.sh --update
├── install.sh                   # One-time installation
├── configure.sh                 # One-time Caddy/env configuration
└── install-service.sh           # One-time systemd service installation
```

---

## Backend router-split (facade) pattern

Three routers outgrew a single file (`nets.py` at 2,207 lines, `templates.py` at
1,349, `statistics.py` at 1,022) and were split during Milestone 0.4. The split
files use a **facade**: the original filename becomes a thin file that only
imports and assembles sub-routers, so every route keeps its original URL and
import path (`from app.routers.nets import router` still works) — nothing
outside `routers/` needs to know the file was split.

```python
# routers/nets.py (facade — the whole file, give or take)
from fastapi import APIRouter
from app.routers.nets_core import router as nets_core_router
from app.routers.nets_polls import router as nets_polls_router
from app.routers.nets_export import router as nets_export_router
from app.routers.nets_roles import router as nets_roles_router

router = APIRouter(prefix="/nets", tags=["nets"])
router.include_router(nets_core_router)
router.include_router(nets_polls_router)
router.include_router(nets_export_router)
router.include_router(nets_roles_router)
```

**Adding a new endpoint to a split router:** add it to the sub-file whose
theme matches (e.g. a new net-export format goes in `nets_export.py`, not
`nets.py`). The facade needs no change unless you're adding a whole new
sub-router file.

**The trap that bit us once already:** anything that used to live in the
monolithic file (module-level tables, helper functions) and got imported
cross-file via `from app.routers.nets import X` breaks silently the moment
`nets.py` becomes a facade — `X` isn't defined there anymore, and Python
raises `ImportError` only when that code path actually *runs*, not at import
time or in a route-table diff. This is exactly what happened to
`net_frequencies` (defined in `app.models`, not `app.routers.nets`) after the
2026-07-04 split — see the "Post-split verification checklist" below, which
exists specifically to catch this.

## Frontend component-split pattern

Large pages (`NetView.tsx` was 5,410 lines, `Admin.tsx` 3,215) were split
during Milestone 0.4 into a `pages/<Page>.tsx` (kept as the "smart" page
controller — owns page-level state, data fetching, and permission logic) plus
`components/<page-kebab-case>/<Piece>.tsx` (the extracted, mostly-presentational
pieces) and `hooks/use<Thing>.ts` (extracted data-fetching effects).

**Deciding what to extract, and how self-contained to make it:**

- **Duplicated JSX blocks** (e.g. NetView's mobile/desktop/detached check-in
  tables) are the highest-value, lowest-risk extraction — unify them into one
  parameterized component so future edits can't silently drift between copies.
- **A tab/section whose state and handlers nothing else touches** (e.g.
  Profile.tsx's Activity tab, NCSStaffModal's swap dialog) should become a
  **fully self-contained component**: it calls its own hooks (`useAuth()`,
  `useNavigate()`, a data-fetching hook) and takes few or even zero props.
  Verify this by grepping the parent for every piece of that tab's state —
  if nothing outside the tab's own render function reads it, it's safe to
  localize.
- **A tab/section whose handlers ripple into other tabs' state** (e.g.
  NCSStaffModal's roster tab — removing a staffer also updates the rotation
  list and schedule entries) should **stay a thin presentational component**:
  keep the state and handlers in the parent page, pass them down as props.
  Forcing self-containment here would mean duplicating the cross-cutting
  logic or inventing a shared store — not worth it for a one-off page.
- **Purely visual, per-render UI state with no cross-component reader** (e.g.
  a drag-and-drop hover highlight) can be localized into a child component
  even when the *mutation* it triggers stays a parent-owned prop — the child
  just computes what to pass to that prop.
- Don't force a shared sub-component onto pieces that only *look* similar.
  NCSStaffModal's roster tab has three list variants (schedule staff, net
  rotation duty, plain net-role list) that share a presentational shape but
  differ enough in business logic that one forced shared component would
  obscure more than it saves — it stayed as one file with three branches.

**Verifying an extraction preserves behavior exactly:** read the target block
fully first, then extract with content copied verbatim (only type-annotation
changes allowed). After wiring up the new import, diff old vs. new with
whitespace/indentation normalized and confirm zero unexplained differences
before committing. `tsc --noEmit` must stay clean throughout.

**Where an extracted piece lives** — the point of splitting is reuse, not just
smaller files, so give each piece a home based on its reuse scope:

- **App-wide** → `hooks/` and the `components/` root: `useLocalStorage`,
  `useDialog`, `useApiData`, `useSortableTable`, `UserAvatar`.
- **Shared between specific pages** → also the `components/` root, named for
  the function rather than the page: `useFavorites` (Dashboard + Scheduler),
  `components/forms/` (the panels CreateNet and CreateSchedule would otherwise
  near-duplicate, which is exactly how those two pages used to drift apart).
- **Page-local** → a page subfolder (`components/netview/`,
  `components/admin/`). Local until a second consumer appears; promoting to
  the `components/` root later is a rename, not a rewrite.

Confirm a reuse fit at extraction time rather than assuming one — don't force
a premature abstraction (KISS).

**On file size:** the working target is roughly 800 lines per page or router,
but that number is a *proxy* for "a smaller model can edit this without
collateral damage," not a goal in itself. `NetView.tsx` stopped at ~2,289 lines
and `NCSStaffModal.tsx` at ~1,008 by deliberate decision: every duplicated or
real-time-risky surface had been extracted, and what remained was
page-controller glue (lifecycle handlers, each tied to a different already
extracted dialog) with a wide, heterogeneous dependency set and no clean seam.
Forcing those under 800 would have traded a legible line count for an
illegible boundary. Judge each file on whether its risky and duplicated
surfaces are extracted, not on the raw number.

## Post-split verification checklist

Whichever kind of split you're doing, after moving code out of a file:

1. **Route-table / component-render diff** confirms the *shape* survived
   (same endpoints registered, same JSX renders) — necessary but not
   sufficient.
2. **Grep the whole repo for cross-file imports of the old file**, not just
   the thing you moved:
   ```bash
   grep -rn "from app.routers.nets import\|from app\.routers\.templates import" backend/
   grep -rn "from '../pages/NetView'\|from '../pages/Profile'" frontend/src/
   ```
   Anything that imports a name from the split file that isn't actually
   *defined* in the new facade/thinned page will raise `ImportError` (backend)
   or a `tsc` error (frontend) — but only backend `ImportError`s are lazy
   (deferred until the function actually runs), which is why they slip past
   route-table diffing and can ship silently. `tsc --noEmit` catches the
   frontend equivalent immediately, so this step matters most on the backend.
3. **Add or confirm test coverage for the code path you touched.** A route
   that's registered but never exercised by a test can carry an `ImportError`
   in its body indefinitely — route-table diffing and manual click-throughs
   of the pages you're actively changing won't catch a regression in a
   feature you didn't think to re-test. If no test calls the endpoint/service
   method, add one before considering the split done.

---

## Net and schedule reports

The report layout itself is in `docs/DESIGN.md` "Reports". The mechanics
behind it:

- **The screen follows the theme; only the export is light.** Every PDF and
  PNG goes through `utils/pdfExport.ts`, which copies the element into a
  hidden same-origin iframe (every stylesheet copied in), recolors the copy
  for paper and captures that. Nothing on screen changes during an export,
  so a dark-mode user never sees the page flash white. A PDF's frame is the
  width of a US Letter page inside its margins (`PAPER_PX_PER_MM`, matched to
  the 780 px print views), and the frame's width is its viewport, so the
  page's own breakpoints lay the copy out for paper: a phone and a desktop
  export the same document. A PNG's frame is the element's own width.
  Where the copy is a different width from the screen, each Leaflet map is
  captured as it stands and swapped in as a picture (a map can't re-lay
  itself out in a copy), and each Recharts chart is resized through its SVG
  viewBox, enlarged by at most 1.6x. Before 2026-10-04 the copy was laid out
  at the screen's width and printed on A4, so a phone exported a long strip
  of phone-width pages.
- **Steering the copy.** An element can carry `data-export-hide` (left out),
  `data-export-show="<display>"` (hidden on screen, shown in the export), or
  `data-export-colors` (a JSON map of screen colors to print colors, applied
  to text, fills, borders, gradients and SVG fill/stroke inside it).
  `ReportPaper` uses the last to turn a dark-mode accent back into the logo's
  print color. The light pass also removes the dark map-tile class from the
  copy, repaints grey dark surfaces white, turns light text dark (dimmed
  secondary text to grey), and dark mode's translucent white rules to light
  grey.

- **Logo accent colors** are computed by `backend/app/logo_accent.py` from
  the file a `logo_url` points at, cached per path and modification time, and
  returned as `logo_accent_colors` on `NetResponse`, `NetTemplateResponse` and
  `GET /statistics/templates/{id}`. They are not stored: a net copies its
  schedule's `logo_url` string at creation, so a stored color would need
  copying at every creation path, and would go stale if a logo file were ever
  replaced by hand. Deriving from the file covers every logo ever uploaded
  with no backfill. A new response that shows a logo on a report should call
  `logo_accent_colors(logo_url)` the same way.
- **Page footers**: `exportToPdf` takes `pageFooter`, a label drawn with
  "Page X of Y" on every page after the pages are cut. It reserves a band at
  the bottom of each page, so the slicing accounts for it. jsPDF draws it, so
  it is in Helvetica, not the page font.
- **Social-media images**: `SocialSummaryImages` renders off-screen for the
  length of an Export PNG run. It measures page one (masthead, figures,
  graphs) and a continuation page with the real DOM, then gives the list as
  many 32 px rows per column as fit under a 1140 px page cap, so the final
  image (margins trimmed by `exportToPng`'s `trim`, plus the 32 px credit
  footer) stays within 4:5. Each page carries `data-social-page`, and
  `NetReport` captures them in order, then the map.
- **One net report**: the per-net statistics page has no PDF or PNG layout
  of its own. Its Export PDF and Export PNG open `/nets/{id}/report?export=pdf`
  or `?export=png`, and `NetReport` exports once the data and map tiles are ready (10 s cap on the tiles), then
  drops the parameter from the address.

### Closing email sections (Reports tab)

- **One catalogue.** `backend/app/services/report_sections.py::REPORT_SECTIONS`
  lists the closing email's optional sections in display order (which is also
  their order in the email): `report_link`, `figures`, `topic`, `poll`,
  `coverage`, `traffic`, `ics309_log`, `announcements`, `chat_log`. Each entry
  has a label, a help line, `requires_any` (form settings, any one of which
  makes it available; `has_sites` means the net has any coverage site), and
  whether it was in the email before the Reports tab (`legacy_plain`,
  `legacy_ics309`). `GET /api/report-sections` returns it, and the schemas
  validate against it (`schemas.ReportSectionList`: an unknown key is a 422,
  and the list is stored in catalogue order).
- **Storage.** `Net.report_sections` and `NetTemplate.report_sections`
  (migration 101) hold a JSON list in a TEXT column, and `net_from_template`
  copies the schedule's to each new net. **Null means never set up**, and
  `[]` means every optional section off; `dump_sections` keeps the two apart,
  so never fold `[]` into null the way `traffic_form_types` does. An update
  that sends `report_sections: null` resets to null (`update_net` applies
  every field it was sent; `update_template` goes by `model_fields_set`).
- **Null is today's email, byte for byte.** `resolve_sections` returns the
  legacy set for the net's own format (topic, poll, coverage, traffic and the
  chat attachment for the plain email; the ICS-309 log alone for an ICS-309
  net). A saved list is filtered by what the net has on. Before this shipped,
  every closed net in beta's copy of production (142 nets, each rendered for a
  plain and an ICS-309 recipient) was rendered by the old code and by the new
  code with null, and all 284 emails and their attachments were identical.
  Keep it that way: a partial that is off renders nothing at all, and the new
  blocks (report link, figures, announcements, the topic answers list) only
  appear for a set-up net.
- **Format per recipient.** `sections_for_recipient` sends the ICS-309 email
  when the sections include `ics309_log` or the recipient has
  `User.notify_ics309`. A never-set-up net sends such a recipient the old
  ICS-309 email. The ICS-309 email keeps its form first, then the sections in
  the same order. The CSV always goes; the ICS-309 CSV goes with the ICS-309
  format; the chat `.txt` only with `chat_log` (and, in the ICS-309 email,
  without net-muted stations, as its log rows already are).
- **Shared partials.** `email/net_logs.py::_PARTIALS` holds each optional
  block once, gated on the `sections` set, and both templates include them,
  so the plain and ICS-309 emails can't drift. The topic, poll, coverage and
  traffic partials are the plain template's old blocks, lifted verbatim.
  When a set-up net's topic section is on, the topic box lists each station's
  latest answer and the email's table drops its Topic column; a section that
  is off also takes its Topic or Poll column out of the email's table (never
  out of the CSV).
- **Build, then send.** `build_net_log_email` and `build_ics309_log_email`
  return the subject, HTML and attachments; `send_net_log` and
  `send_ics309_log` call them and send. `services/net_closure.py::load_net_log`
  reads the net once into a `NetLog`, `NetLog.email_kwargs` makes each
  recipient's arguments, and `closing_log_recipients` picks the recipients.
  Figures come from `services/net_figures.py`, the same function behind
  `GET /statistics/nets/{id}`.
- **Preview.** `POST /api/nets/{id}/closing-email-preview` (needs
  `may_edit_net`) and `POST /api/templates/{id}/closing-email-preview` (needs
  `check_template_permission`) take `report_sections` (or null) and return
  `subject`, `html`, `format` and `source`. They go through the same
  `load_net_log`/`email_kwargs`/builder path as a real close, with a copy of
  the settings carrying the previewed sections (`report_source`), and they
  never send, write, or change the net. The format is the one a recipient
  with no ICS-309 preference gets. A schedule previews its most recent closed
  or archived net with the schedule's own settings; a schedule with none, or
  a net with no check-ins, previews a made-up net built in memory from the
  example roster (`source: "example"`).
- **Announcements are Markdown.** The schedule's announcements, then the
  net's own notes, go after the check-in log. `email/markdown.py` renders
  them with markdown-it-py (CommonMark with tables, strikethrough and single
  line breaks, to match the app's react-markdown, remark-gfm and
  remark-breaks; raw HTML in the text is escaped), then cleans the result
  with nh3 to an email allowlist: headings, paragraphs, lists, links,
  bold/italic, code, blockquote, tables, line breaks and rules. Images become
  a link to the image, and links keep only http, https and mailto (relative
  links are stripped, since they break in an email). bleach was not used: it
  stopped being maintained on 2026-06-05.

### Distribution list and sending the log again

GitHub #15 (2026-11-19). One group address per net or schedule, such as a
groups.io list, gets the net's reminder the day before and its log.

- **Storage.** `Net.distribution_list`, `NetTemplate.distribution_list` and
  `Net.list_reminder_sent_at` (migration 105). `net_from_template` copies the
  schedule's address to each new net. `schemas.DistributionList` validates one
  address, normalizes it with `normalize_email`, and stores a blank as null.
- **Who sees it.** `NetResponse.distribution_list` is filled only when
  `actions.edit`, and `NetTemplateResponse.distribution_list` only when
  `can_manage` (the update permission). Anyone else gets null; a signed-in
  viewer gets `has_distribution_list`, so net control can resend to the list
  without seeing the address. Every change writes
  `net.distribution_list_changed` or `schedule.distribution_list_changed` to
  the activity log (`services/distribution_list.py::record_distribution_list_change`).
- **The list's copy is a guest's copy.** `send_net_log` sends the list's copy
  after the people (`_send_list_copy`): `NetLog.email_kwargs(..., redact=True)`
  scrubs email addresses and phone numbers from check-in free text and chat
  (`utils.redact_contact_info`, as every guest read does), and leaves the
  off-net log out of the ICS-309 rows. Format follows the net (no
  `notify_ics309`), times follow the schedule's time zone (`list_time_zone`),
  and `get_distribution_list_footer` replaces the unsubscribe footer: a group
  can't be given one person's unsubscribe link. Before this shipped, every
  closed net in beta's copy of production (149 nets, plain and ICS-309, 298
  emails) rendered identically on main and on the branch.
- **Reminder.** `ncs_reminder_service._check_and_send_list_reminders` calls
  `send_due_list_reminders` each tick: DRAFT or SCHEDULED nets with an address
  that start within 24 hours and have no `list_reminder_sent_at`. DRAFT
  counts, since a net created by hand from a schedule stays a draft. The stamp
  is set even when the send fails, so a bad address isn't retried every
  minute. The email shares `email/reminders.py::_UPCOMING_NET_TEMPLATE` with
  the subscriber reminder.
- **Sending again.** `POST /nets/{id}/resend-log` (`may_close_net`) with
  `to` = `me` (the requester, regardless of `notify_net_close`),
  `subscribers` (`closing_log_recipients`, no list) or `list`. Closed or
  archived nets only, never a held log. A second `subscribers` or `list`
  resend within 10 minutes is a 429, read from the `net.log_resent` events.
  `schedule_net_log(..., audience=)` runs every one of these in the
  background, as the close does.
- **groups.io.** Free groups can only invite, and an invitee has to click or
  reply, which an unmonitored sending address can't; paid groups can Direct
  Add it and set "Override: not moderated". A free group has to allow
  nonmember posts, each moderated. `DistributionListField.tsx` shows the
  sending address from `GET /settings` (`email_from_address`). Tests:
  `backend/tests/test_distribution_list.py`.

---

## Net and schedule logos

Logo files live in `backend/data/net_logos/` and are served at `/api/net-logos/`.
`utils.save_resized_logo` names each upload after its contents
(`logo-<sha256 prefix>.<ext>`), never after the net or schedule it was uploaded
to, and never writes over an existing file. A file is shared freely: every net
made from a schedule starts with the schedule's `logo_url`, and **Choose
Existing** points a net or schedule at any logo already in use.

So a file is deleted only through `services/net_logos.py::release_logo`, after
the change that dropped a reference is committed, and only when no `Net` or
`NetTemplate` still points at it. Never `unlink` a logo by name or glob. Until
2026-11-01 files were named `net-{id}.*` / `template-{id}.*` and removed by glob
on replace or remove, which deleted or overwrote the logo under every past net
from that schedule. Files from before then keep their old names and follow the
same rule.

`routers/net_logos.py`:

- `GET /logos` - the library: one entry per distinct image (grouped by file
  bytes, so an old `net-81.png` and `template-10.png` holding one image show
  once), labelled with the schedules, then the nets, using it. Signed in only.
  Every logo is listed whoever manages it; they are already public on cards.
- `GET /logos/uses?logo_url=` - nets and schedules the caller may edit that show
  that logo, for the "update your other nets" prompt after a replacement.
- `POST /logos/apply` - set a logo **already in use** on a list of nets and
  schedules. All or nothing (403 if any one isn't editable). Refusing a URL
  nothing uses keeps it from pointing a net at an arbitrary file or address.

Tests: `backend/tests/test_logo_library.py`, `test_logo_upload_format.py`.

## Who is credited as NCS

`services/ncs_attribution.py::load_ncs_rows` is the only answer to "who ran
this net", for the net card, report, ICS-309, closing email, schedule history
and the schedule's NCS leaderboard. Never count `NetRole` rows for credit
directly: until 2026-10-28 the leaderboard did, and scored stepped-down NCS
and rotation picks who never turned up.

- **Before and during a net, every active NCS is shown**, so the card names
  who is on duty. **Once it has ended** (`CLOSED`/`ARCHIVED`), an NCS counts
  only if they took part (`took_part_in`): a check-in under their account or
  callsign, a check-in they logged (`checked_in_by_id`), or a chat message.
- **Closing asks when that leaves nobody.** `ncs_needed` (someone checked in,
  nobody credited) gates `POST /nets/{id}/close` and `/send-log` through
  `nets_core.py::_settle_ncs`; the answer is a check-in id
  (`ncs_check_in_id`), recorded by `record_ncs_from_check_in` as a `NetRole`
  or, with no account, a `NetCallsignRole`. Only checked-in stations can be
  named, the same rule as `/callsign-roles`.
- **Auto-close can't ask**, so it holds the log, emails the managers once
  (`net_log_hold.ask_who_ran`), and sets `Net.log_hold_send_at` (migration
  093); `send_due_held_logs` sends it 24 hours later as it stands. A hold net
  control chose never sends itself.
- **No credit reads "Not recorded"** (`NCS_NOT_RECORDED`), never the net
  manager: the old fallback credited someone who may not have run it.

## Check-in maps

Every check-in map in the app plots from one pipeline:
`hooks/useMappedCheckIns.ts` parses each station's location (GPS, Maidenhead,
UTM and MGRS locally via `utils/locationParser.ts`; street addresses geocoded
through `backend/app/routers/geocode.py`) and returns `mapped`, `unmapped` and
`loading`. The consumers are `components/CheckInMap.tsx` (the live map, which
passes `enabled: open` because it stays mounted while closed),
`pages/NetReport.tsx` and `pages/NetStatistics.tsx`. The report and statistics
pages additionally share `utils/dualMap.ts`, which decides whether outliers
justify the cluster/overview split.

**How a station is drawn** is decided in `utils/checkInMarkers.ts`: the status
and role palette, the role split (`getMarkerRoleIds`), and each map's legend
(`buildMarkerLegend`, which lists only the colors actually on that map). The
palette is keyed to the real `StationStatus` vocabulary from
`backend/app/models.py` and nothing else -- both of the per-page copies it
replaced colored invented statuses ('TACTICAL', 'MONITORING', 'priority') and
so sent real ones to a default color. It is deliberately DOM-free so it can be
unit tested; the Leaflet icon factory lives next door in
`utils/checkInMarkerIcon.ts`, which needs `window`. The live map keeps its own
CSS-rotated marker *shape* (the report and statistics pins are SVG in an `img`
because html2canvas captures those reliably and inline SVG unreliably) but
draws it in the shared colors.

**Which stations get mapped is decided in the hook, never in a page.** Two
rules live there: checked-out stations *are* plotted (they took part in the
net, and the map is a record of participation), and there is *no* cap on how
many addresses get geocoded (rate limiting is serialized and cached
server-side). Both exist because these three files each carried their own copy
of the loop until 2026-09-18, and the copies drifted: the report silently
dropped checked-out stations while the other two kept them, so the same net's
report and statistics pages reported different station counts for the same map
(net 95: 10 vs 11), and the statistics page still had a 10-address geocode cap
that had already been found and removed elsewhere. A new map surface consumes
the hook; it does not filter `checkIns` on its way in.

### Live location: town plus grid

With location awareness on, `LocationContext.tsx` sends `PUT /users/me/location`
the grid square and the coordinates rounded to 2 decimal places (about 1 km).
The server reverse-geocodes them (`routers/geocode.py::reverse_geocode_town`,
sharing one rate limiter with the forward search: Nominatim allows 1 request
per second for the whole app) into `users.live_location_town`, formatted
`Town, ST` for the US, Canada, Australia and Mexico and `Town, Country`
elsewhere (`format_town`).

`services/live_location.py` is the one freshness rule (1 hour). Callsign lookup
fills in the town, or the grid if the lookup failed. A check-in keeps the grid in
`check_ins.grid_square` only when its location is that station's fresh live town
(`live_location_for_check_in`), decided server-side on create and on every
location edit, never accepted from a client, so the hover in
`components/netview/CheckInLocation.tsx` can never show a grid for somewhere
else. `useMappedCheckIns` maps `grid_square` ahead of `location`, so swapping the
grid for a town costs the map no precision.

---

## Keeping the check-in list quick

The net page redraws for many reasons that don't touch the list: a key in the check-in form, the once-a-second clock, a dialog opening. Until 2026-12-25 every one of them redrew every station, twice (the phone list was drawn on a desktop too, hidden by CSS), so with 100 stations a key took over a second to appear (GitHub #26). Measured with 100 made-up stations after the fix: about 0.1 s a key, the same as with 10.

What keeps it that way:

- `CheckInTable` and `CheckInMobileList` are memoized, and so is each row (`CheckInTableRow`, `CheckInMobileRow`). A row compares its station by the check-ins in it (`stationRows.ts::sameRowProps`).
- **What the list draws comes from `hooks/useCheckInListData.ts`**, shared by the net page and the popped-out window. Each helper is memoized on the data it reads. Lint checks those dependency lists (`react-hooks/exhaustive-deps`); never silence it there, because a missing one leaves an old color or icon on screen.
- **Event handlers go through `hooks/useLatestHandlers.ts`**, which gives them one identity and always calls the newest. Never pass the list an inline arrow function, and never put a helper that is called while drawing through it.
- A row gets its own values (`isOnline`, `isActiveSpeaker`, the values being typed in it), never the list they were looked up in.
- `useNetData` keeps the object of every check-in the server sent back unchanged (`utils/reuseUnchanged.ts`), so one new station redraws one row.
- Only the list for the current width is drawn.

A heading's sort happens in the same hook (`checkInListSort.ts::sortStationRows`), after the search box and filters, so every list and its row numbers agree. It reads what each cell shows: a new column sorts by its field name with no change, unless its cell shows something other than the stored value, as Status, Site and Time do.

## Stations, rechecks and logged contacts

Every check-in, recheck included, is its own `CheckIn` row, because each is a
timestamped event the ICS-309 and CSV export list. Everything that reads the
log as stations goes through one key and one grouping:

- **`services/station_place.py::station_place_key`** is `CALLSIGN|place`,
  where place is the site (`site:<id>`), `traveling`, the operating position,
  or else the lower-cased location. The frontend mirror is
  `utils/stationPlace.ts::stationPlaceKey`; keep the two in step
  (`tests/test_station_place.py`, `stationPlace.test.ts`).
- **`services/station_rows.py::group_station_rows`** turns a net's rows into
  one entry per key: `row` (newest), `rows` (oldest first, the timeline),
  `worked` (channels checked in on), `listed` (`available_frequencies` not yet
  worked) and `offline`. The check-in list, mobile list and report use the
  mirror `utils/stationRows.ts` (`groupStationRows`, `visibleStationRows`);
  the closing email uses the Python one. Statistics pages still count rows
  their own way and must not be switched to this grouping.
- **`StationChannelMark`** (migration 098) records a channel going offline for
  a station at its place, one row per outage, with `restored_at` closing it.
  A channel is never removed from a station, only marked
  (`routers/channel_marks.py`, NCS/Logger while the log is open).
- **Coverage saves are station-scoped.** Can-hear, outside contacts and
  repeater access are reconciled across `station_row_ids(db, check_in)`, every
  row at that station's place, so the dialog shows the same report from any
  of them. Before this, each row kept its own set and a recheck row looked
  empty (Known Issue #10).

**A logged check-in is two-way contact.** `site_coverage.check_in_contacts`
turns each check-in logged by someone else into a contact between the
station's row and the logger's own row live at that moment (matched on
`user_id == checked_in_by_id`), on the check-in's frequency. Self check-ins,
rows with no frequency or no recorded time, and a logger with no live row are
skipped. `station_reach` builds the directed edges from those plus can-hear
reports, keyed by station place, and `CanHearReportResponse.two_way` /
`two_way_by_check_in` come from it, so the coverage table, map and site
rollup agree.

**A time nobody wrote down.** While a log is held (closed with
`log_held_since`), `CheckInCreate.checked_in_at` sets a check-in's time from a
paper log, refused outside the net's own window. With no time the row gets
`time_not_recorded=True` (migration 097) and the net's close as
`checked_in_at` so it sorts last. Print its time with
`utils.check_in_time_for_net` (backend) or `netLog.ts::checkInTimeText`; both
print nothing for it, and time-based statistics leave it out.

**In person is remembered.** `CheckIn.in_person` (migration 099) is set from
status by the model's `@validates('status')` hook: In person sets it, Checked
out keeps it, anything else clears it. Checking out overwrites `status`, and
"no frequency" also matches radio check-ins logged without one (net 10 has
dozens), so neither can stand in for it. `build_ics309_rows` skips these rows;
they still count as taking part everywhere else. Tests:
`backend/tests/test_held_log_time.py`, `test_checkin_frequency_edit.py`, `test_check_in_contacts.py`,
`test_station_rows.py`.

## ICS-214 activity log

A closed net's ICS-214 (`/nets/:netId/ics214`, `pages/Ics214.tsx`) is
rendered from what was logged, every time it is read, by
`services/ics214.py`: `build_activity_lines` (block 7) and
`build_resources` (block 6), pure functions over plain values
(`tests/test_ics214.py`). **Never generate a line from a roster, the
rotation or a plan** (ROADMAP "Do not manufacture entries"); a new line kind
needs a logged event behind it. Station lines come from
`group_station_rows`, so they follow the same station-and-place rule as the
check-in list; the wording is "on the air from", never "arrived".

What's stored is only what net control changed: `Ics214Form` (migration
100), one per net, holds the header blocks (null = the default
`routers/ics214.py::_defaults` works out, so a fixed start time or exercise
name still reaches the form) and JSON edit maps keyed by each line's `key`
(`station:<row id>`, `out:<row id>`, `mark:<id>:off`, `role:<id>`,
`traffic:<id>`, ...). Keep those keys stable: changing one orphans every
saved edit. Lines written by hand are `ActivityEntry` rows, which the
Incident Log will reuse, so `net_id` is optional. Deleting one writes
`net.activity_entry_deleted`. Access is `permissions.may_prepare_ics214`
(= `may_close_net`), surfaced as `NetActions.prepare_ics214`, and only on a
closed or archived net.

The PDF is drawn by `components/ics214/ICS214PrintView.tsx`, which lays out
its own pages: a measuring pass renders every block and row once,
`utils/ics214.ts::splitPages` splits the rows, and each page is
`PRINT_PAGE_HEIGHT` tall so continuation pages repeat blocks 1, 2 and 8 as
FEMA's continuation sheet does. `utils/pdfExport.ts::exportPagesToPdf`
captures one image per `[data-pdf-page]`; slicing one tall capture (the other
exports) can't repeat a header. A net with a drill plan prints the shared
`ExerciseMarking` at the top and bottom of every page. Recording which copy
was handed to an agency is the Incident Log's job, not this page's.

## ICS-309 form and the report PDF's pages

The ICS-309 follows the community ICS 309 Communications Log (rev. Dec 2017);
FEMA publishes no ICS 309. Its block labels, log columns and CSV live once in
`backend/app/services/ics309_log.py` (`ICS309_LABELS`, `ICS309_CSV_COLUMNS`,
`ics309_csv`), used by the CSV export and the closing email and its CSV.
`build_ics309_rows` adds `from_msg_number` (a traffic message's NR, an
off-net entry's message ID) and `to_msg_number` (always blank: nothing
records the receiving station's number) beside the original keys. Block 6
is the credited NCS (`ics309_prepared_by`), or the app when none is recorded.

`components/traffic/print/ICS309PrintView.tsx` is the one printed form, for
both the Reports menu's ICS-309 PDF (`exportPagesToPdf`) and the net report
PDF. It pages itself like the ICS-214 (`utils/ics309.ts::splitIcs309Pages`
over `splitPages`): every page is a full form with blocks 1-4, block 5 and
blocks 6-8 ("Page x of y" within the form), and the space under the last row
is drawn as blank log. In the report it is laid out at the report's content
width and `PRINT_PAGE_HEIGHT_WITH_FOOTER`, so it measures the way it prints.

`utils/pdfExport.ts::exportToPdf` cuts the report's one tall capture with
`planPageSlices`: a cut never passes through a row, an image, a line of text
or a `data-pdf-avoid-break` block; every `[data-pdf-page]` sheet gets a page
to itself (forced breaks at its top and bottom); and a page that starts
inside a table's body first repeats that table's `thead`. Before capture,
`fitWideContent` holds anything inside a sideways-scrolling box (or a frozen
table's `data-export-unbound` box) to the page width and lets its cells
wrap, which is what clipped the ICS-309 and the check-in log (GitHub #23).

## ICS-205 communications plan

The "Build an ICS-205" switch on the Communication Plan tab
(`Net.ics205_enabled` / `NetTemplate.ics205_enabled`, migration 102) turns on
a per-channel plan and block 5 (`ics205_special_instructions`). The rules
live in `services/channel_plan.py`; tests are `tests/test_ics205.py`.

- **Repeater details are on the shared frequency.** `Frequency.offset`,
  `tx_tone`, `rx_tone` and `bandwidth` are edited wherever frequencies are,
  under the existing change rule (`routers/frequencies.py::change_refusal`).
  `FrequencyCreate` normalizes them on input only, so a response never
  re-validates stored data.
- **Each channel's line is a `ChannelPlanEntry`**: PACE `plan_role`,
  `ics_function`, `assignment`, `remarks`, and `position` (the form's
  order), with exactly one of `net_id` / `template_id`. It is a table of its
  own, not columns on `net_frequencies`, because saving a frequency list
  replaces those association rows and would wipe the plan. Unique on
  (net, frequency) and (schedule, frequency).
- **Saving.** `channel_plan` in a create or update replaces the plan in list
  order; null or omitted keeps it. Either way `apply_channel_plan` drops any
  line whose frequency the net or schedule no longer uses, and updates rows
  in place by frequency (the unit of work inserts before it deletes, which
  would trip the unique constraint). Turning the switch off keeps the plan.
  Deleting a frequency deletes its lines in `delete_frequency`, since SQLite
  does not enforce the table's `ON DELETE CASCADE`.
- **Reading.** `channel_plan_response` lists only lines for frequencies the
  net or schedule currently has, in position order. The relationships are
  `lazy="selectin"` because `NetResponse.from_orm` is called from about 20
  endpoints; a new `Net` must be given `channel_plan_entries=[]` (or a copy)
  before it is built into a response, or the read lazy-loads and fails under
  `AsyncSession`.
- **Guests.** `NetResponse.from_orm` takes a required keyword `signed_in`,
  like the staff-list builders, so no caller can forget it. A signed-out
  viewer gets each line's `frequency_id` and `plan_role` only, and no
  special instructions: assignments and remarks can name people, sites and
  phone numbers. `ics205_enabled` is always sent.
- **From a schedule.** The switch and block 5 are shared columns, so
  `build_net_from_template` copies them like every other setting; it also
  copies the schedule's lines (`copy_channel_plan`) for both the manual
  Create and the auto-create job. Edit Net's Save to Schedule sends
  `channel_plan` with the net's `frequency_ids` to `PUT /templates/{id}`;
  frequencies are one shared list, so the ids match.

**Validators and their sources.**

- **Offset:** signed decimal MHz, stored with 3 decimals and a sign
  (`-0.6` becomes `-0.600`). An unsigned offset is refused rather than
  guessed; 0 or blank is simplex, stored as null. The Unicode minus the net
  view prints is accepted back.
- **CTCSS:** the 42 tones in CISA's NIFOG v1.6.1A (January 2019), "CTCSS
  Tones and Codes" p. 62, plus the eight that make the amateur 50-tone list
  (159.8, 165.5, 171.3, 177.3, 183.5, 189.9, 196.6, 199.5; listed outside the
  EIA/TIA standard on
  [repeater-builder.com's CTCSS chart](https://www.repeater-builder.com/tech-info/ctcss/ctcss-chart.html)).
  `100`, `PL 100` and `100.0 Hz` are stored as `100.0`; NIFOG's "69.4 in some
  radios" is stored as `69.3`.
- **DCS:** every code in NIFOG's "DCS Codes" table, p. 63 (104 codes, both
  columns), stored as `D023`. A bare number is a CTCSS tone unless it starts
  with 0, so `131` must be written `D131`. No polarity suffix is stored: no
  published source for a `D023N` / `D023I` format was found.
- **P25 NAC:** three hex digits (12 bits), stored as `NAC 293`; `$293` (NIFOG's
  notation, p. 64) is accepted.
- **Bandwidth:** `N` or `W`.

## Merging shared frequency entries

`services/frequency_merge.py::merge_frequencies(db, keep, drop, values)` folds
one entry of the shared list into another (Admin > Frequencies > Merge into
another entry, `POST /frequencies/admin/merge`, preview at `POST
/frequencies/admin/merge/preview`). It exists because `check_duplicate_frequency`
can't refuse a near-copy: entries that differ in offset or tone are different
repeaters (issue #14), so a user who may not edit an entry adds a copy with the
tone filled in (production #35 and #50, K1JEK Northwood).

- **References come from the models.** `frequency_columns()` reads every foreign
  key to `frequencies.id`, as `account_merge.user_columns()` does for accounts, so
  a new table is merged with no change. For each column it first deletes the
  dropped entry's rows that the kept entry already has an equivalent of (same
  values on the other columns of a unique constraint, or of a `SOFT_UNIQUE` key
  for `net_frequencies` and `net_template_frequencies`, which have none), then
  repoints the rest. So a net listing both entries keeps one row and the kept
  entry's ICS-205 line. A null key never matches, as in a unique constraint, so a
  schedule's plan line never collides with a net's.
- **JSON id lists are handled by name**: `JSON_ID_COLUMNS` (`Net` and
  `NetTemplate.coverage_excluded_frequency_ids`, `CheckIn.available_frequencies`),
  rewritten and de-duplicated. `tests/test_frequency_merge.py` fails when a model
  gains a Text column named for frequencies that isn't listed, when a foreign key
  to `frequencies.id` has no preview label, or when an association table without
  a key is missing from `SOFT_UNIQUE`.
- **Values.** `choices` maps a `MERGE_FIELDS` name to `keep` or `drop`; a field
  left out keeps the kept entry's value (a blank included). The result is
  validated as a `FrequencyCreate` (422) and refused with 409 when it matches a
  third entry (`check_duplicate_frequency(..., exclude_ids=(keep, drop))`).
- One transaction: references, values, the delete, and a `frequency.merged`
  activity event carrying both entries' text, the rows moved, and `changes`.
- `GET /frequencies/admin/with-usage` returns `possible_duplicate_ids` from
  `possible_duplicates()`: entries with the same frequency, compared as a number
  ("053.610" matches "53.610"), and mode; entries with no frequency match on
  network, talkgroup and mode. It is a hint only: on production in December 2026 it
  flagged #35/#50 and #44/#45 (real copies) and #14/#36 (two repeaters on 146.730).
- Checked against a copy of beta's database (with production's #50 added, and a
  net listing both entries): no reference to the dropped id was left in any
  column or JSON list.


## Coverage by site

A coverage drill with sites (an ARES SET) answers "which places can reach
each other", on top of the station-to-station `CanHearReport` rows. Migration
`083_coverage_sites.py` adds:

- `CoverageSite` (per net): `site_type` is `office`, `shelter`, `pod`,
  `staging`, `hospital`, `other` or `infrastructure`. Offices and shelters can be `is_primary` (what every
  other site is graded against). Infrastructure is a repeater or node: never
  primary, never a place a check-in is at, and the only type with a
  `frequency_id`. `routers/coverage_sites.py::save_coverage_sites` enforces
  all three rather than trusting the client.
- `CheckIn.coverage_site_id`: the site is stored per check-in **row**, not
  per callsign, so a team that checks out and rechecks from another shelter
  keeps each visit's results apart. Results are saved per station **place**
  (see "Stations, rechecks and logged contacts" below), not per row. `create_check_in` fills an empty location from
  `site_line()` so the station still geocodes.
- `CoverageAccess` (one row per reporter check-in and infrastructure site:
  reached, note) and `CoverageContact` (stations reached that never checked
  in, with county and state). Both are saved as whole sets per reporter, like
  can-hear reports, under the same `may_report_coverage_for` rule.
- `coverage_excluded_frequency_ids` (JSON list on `Net` and `NetTemplate`):
  repeaters and talkgroups left out of coverage reports. Saving a can-hear
  report or contact on one is a 400 (`validate_coverage_frequency`).

`services/site_coverage.py::build_site_coverage` is the one rollup, computed
at read time and never stored. Reports are grouped onto nodes (`site:{id}`,
or `station:{CALLSIGN}` for a check-in with no site), and each site's reach to
each primary is `two_way`, `relay` (one hop through a node both reached
two-way, on any frequency), `one_way` or `none`. The live panel
(`GET /nets/{id}/site-coverage`), the net report, and the closing email
(`describe_site_coverage`) all read it, so they cannot disagree. Frontend:
`hooks/useSiteCoverage.ts` fetches sites, contacts, access and the summary
together and refreshes on `can_hear_changed`; `SiteLocationField` is the
check-in Location box on every check-in form; `CanHearDialog` follows
late-loading contacts and access until the user edits that section, or Save
would erase what was already recorded. Tests:
`backend/tests/test_site_coverage.py`, `frontend/src/utils/coverageSites.test.ts`.

### Imported site lists and who sees them

An emergency management agency's shelter and POD lists arrive as
spreadsheets, laid out differently by each agency, and are **not public**: a
published list of possible shelters sends people to ones that aren't open.
Migration `085_coverage_site_details.py` adds `address`, `latitude`,
`longitude`, `notes`, `details` (the sheet's other columns, label to value,
JSON as Text) and `is_supported` (default true, so sites typed before it stay
public).

- **One visibility rule**, `services/site_coverage.py::coverage_site_in_use`:
  a site is in use when it is supported, primary, infrastructure, or has a
  check-in. `routers/coverage_sites.py::_site_list` gives net staff
  (`may_see_every_site` = `may_run_drill` or `may_edit_net`) every site with
  its notes and details, and everyone else (guests included) the sites in use
  with `notes`/`details` nulled. `load_site_coverage` filters to sites in use
  before the rollup, for everyone, so the panel, report and closing email
  never list an unused site. Never return `address`/`notes`/`details` from
  any other public read.
- **Placing a station at a site** (`check_ins.py::coverage_site_for_net`,
  shared by create, update, and the can-hear save's operating position):
  only net staff may use a site that isn't in use yet, and doing so puts it
  in use.
- **Reading the file**: `POST /nets/{id}/coverage-sites/read-file`
  (`may_edit_net`) returns rows of text and saves nothing; the column mapping
  happens in the browser (`utils/siteImport.ts`,
  `components/forms/ImportSitesDialog.tsx`) and the result goes through the
  ordinary `PUT`. xlsx is read with openpyxl `read_only=True,
  data_only=True` (cached values, formulas never evaluated), and
  `defusedxml` must be installed: openpyxl only guards against XML entity
  expansion attacks when it is, so the endpoint imports it and fails closed.
  Caps: 5 MB, 2,000 rows, 40 columns, 500 sites per net.
- **Drafts**: `utils/siteDrafts.ts` keeps the loaded name and place beside the
  editable one-line text, so an imported name containing a comma survives a
  save without being re-split. An import matches existing sites on name plus
  place, ignoring case (the backend refuses two sites with the same pair).
- Tests: `backend/tests/test_site_import.py`,
  `frontend/src/utils/siteImport.test.ts`.

## Drill plans

An exercise plan on one net (`DrillPlan`, `DrillObjective`, `DrillEvent`;
migration `084_drill_plans.py`; `routers/drill_plans.py`). One plan per net,
`net_id` unique. `PUT /nets/{id}/drill-plan` replaces the plan's objectives
and schedule rows, keeping rows sent with an `id`, like coverage sites.

- **Permissions** are two net actions: writing and rating the plan is
  `may_edit_net`; reading it and sending its messages is `may_run_drill`
  (`NetActions.run_drill`: managers, active NCS/Logger/Relay, schedule
  staff). Reads are deliberately not public: the schedule and the prepared
  messages are for the people running the drill.
- **A prepared message is ICS-213 field values on a row** (`DrillEvent.message`,
  JSON). `POST .../events/{id}/send` files it through
  `traffic_forms.file_form`, the same function behind `POST /traffic/forms`,
  as a `TrafficTestCategory.DRILL` form with the plan's exercise name as the
  incident name and the text wrapped by `app/traffic/exercise.py::mark_exercise_text`.
  The row keeps `form_id`; its status (`form_status`, `sent_at`) is read from
  that form's chain of custody on every read, never stored. A sent row's
  message can no longer be changed by a save.
- **Sites**: `DrillEvent.site_id` is the row's site (its packet, its sender),
  null for every site. Removing a coverage site clears it, since SQLite does
  not enforce the `SET NULL`.
- **Frontend**: `pages/DrillPlan.tsx` (`/nets/:netId/drill-plan`, opened in
  its own tab from the toolbar's Drill plan button when `has_drill_plan`,
  which only `get_net` fills in), `components/drill/DrillPlanEditor.tsx`,
  `components/drill/DrillPlanPrintView.tsx` (plan and site packets, captured
  by `utils/pdfExport.ts`), rules in `utils/drillPlan.ts`. The page polls
  every 30 s with `BACKGROUND_REQUEST_CONFIG` instead of a WebSocket event.
- **Teams**: this and coverage sites were built ahead of the Teams module;
  `docs/concepts/TEAM-MANAGEMENT-NOTES.md` "Built Ahead of Teams" says how
  each table migrates.

Tests: `backend/tests/test_drill_plans.py`, `frontend/src/utils/drillPlan.test.ts`.

## Teams and activity links

`Net.team_id` and `NetTemplate.team_id` count an activity toward a team. The activity editor can clear the link. Setting or moving it also requires `teams/access.py::may_link_activity` on the destination, a team administrator grant on an unarchived team. The same rule allows unlinking from the team page. Explicit decisions go in team history. Both scheduled creation paths inherit the link through `build_net_from_template` without a history row. A clone keeps the team only if its creator may link it. Net permissions, schedule staff and the NCS rotation are independent of the link.

## Teams: hours

`teams/hours.py` works out whose time counts toward a team, once. `load_activities(db, team_id, zone, first, last)` returns the activities that started on those days in the team's time zone, each with its people's time. It is what a later report builds on: it knows nothing of purposes, Form 2 rows or export rounding. `GET /teams/{id}/hours?period=` (2026-12, 2026-Q4, 2026 or 2026-01-15..2026-02-03) sends it, and `team_page_hours` fills `TeamStats` on the team's own page, never on the Teams list.

- **An activity** is a net linked to the team, a tag board, or a net with every board that points at it. Demo, cancelled and unopened nets are left out, and their boards then stand alone. It belongs whole to the day it started: the earliest of the net's start, the board's opening and the first arrival, so a sheet typed in later lands on the day it happened.
- **A minute counts once.** `share_out` gives each moment to one source: a board before a net, then the earlier start. Activities outside the period that share those minutes are read too, so two months' reports agree. `overlap_here_minutes` and `overlap_elsewhere_minutes` are what was left out.
- **Whole minutes.** Seconds are kept until each person's figure for one activity, which is cut down to whole minutes. Every total is a sum of those.
- **No recorded end, no hours.** `MISSING` lists the reasons. A row whose status is Checked out with no `checked_out_at` is one of them, never "to the close": rows from before 2026-10-31 and imported logs look like that. A check-out made after the close, while correcting the log, ends at the close. Time before the net's start doesn't count: a lobby can be open for days. Someone with no check-out is taken to have stayed to the close. Past `LONG_STAY` (12 hours) the row's state from `services/long_stays.py::row_states` decides: confirmed counts; assumed on a net that was asked about counts as logged and is listed in `unconfirmed`; assumed on a net never asked about is `long_net` and doesn't count. `teams/long_stays.py` asks about older nets once they count toward a team, one email per manager.
- **Whose check-in.** `Roster.match`: entered by the person's own account, or by net control under the person's primary callsign. Net control is anyone who has held NCS or Logger on the net, its manager, or its schedule's manager. Anything else on a team member's callsign is listed as unresolved. A row net control logged before the member had an account (no `user_id`) counts the same way when only one record has the callsign: on beta's copy of production in December 2026 that was 192 rows.
- **On the team at the time.** Old and new stages are only in `AuditEvent` (`team.membership_stage_changed`), kept `AUDIT_RETENTION_DAYS`. `stage_timeline` replays them and returns None wherever the record has a gap. An approved application records no earlier stage. `joined_on` and `historical_on` settle what the log can't, and a disagreement between them is listed. Any new way to change `TeamMembership.stage` must go through `change_stage`, or the time before it becomes unknown.
- **Who reads it.** `may_see_team_hours` is `may_export_staff_roster`: everyone's rows. Support access is refused, because the list of people with no departure time is live presence. A teammate gets the team totals and their own rows.

**The Hours page** (`/teams/{id}/hours`, `pages/teams/TeamHours.tsx`, `components/teams/hours/`, `utils/teamHours.ts`) only words and links what the server sends.

- `TeamActions.see_hours` (`may_see_hours`) shows the tile and makes the team page's figures links. The response's `actions.export_csv` shows the download.
- The period is the page's address and the API's `period`. Besides the forms above, the router reads `last-month` and `this-year` by the team's day, so a saved link moves with the calendar.
- **Needs attention** sends `RECORD_REASONS` (`utils/teamHours.ts`) to the person's record and every other reason to the net or board it came from. A reason added to `MISSING` or `UNRESOLVED` that is fixed on the record goes in that list.
- A board link opens that activity, `/teams/{id}/activities/{board}`, or the list of activities when the line has several.
- `formatHours` rounds as `team_page_hours` does (Python's half to even at x.25), so the two pages show one figure.
- `GET /teams/{id}/hours.csv?period=` (`may_see_team_hours`): a row per person per activity, then a row per missing or unresolved entry with `Counted` No and no figures. Cells go through `spreadsheet_cell`, and each download is team history `roster.hours_exported`.

**Logged time** is `TeamTimeEntry` (Alembic `0043`), added on the Hours page and counted at once. `hours.py::_load_entries` makes one `Activity` of the entries with the same words, purpose and day. Its key is a hash of those three, so a monthly report's placement survives an entry coming or going. A timed entry ranks below a net in `share_out`. A total goes straight to `reported_minutes`, since nobody can tell what it overlaps. `may_change_time_entry` decides who corrects one, and the Hours response repeats it as `may_change`. Tests: `backend/tests/test_teams_time_entries.py`.

Tests: `backend/tests/test_teams_hours.py`, worked by hand in comments, `test_teams_hours_export.py`, `frontend/src/utils/teamHours.test.ts` and `components/teams/hours/HoursReport.test.tsx`.

## Teams: monthly report

`teams/monthly_report.py` is ARRL ARES Form 2 ([instructions](https://ares.arrl.org/aresform2instructions.pdf), update of 11-13-2024). Who was there and for how long comes from `load_activities`, so it agrees with the Hours page. `build()` returns plain JSON values, which `routers/teams_monthly_report.py` sends and, on submit, stores whole.

- **Tables** (Alembic `0035`): `team_report_headers` (section, jurisdiction and EC name as typed, one row per team), `team_monthly_reports` (one month's typed figures, edited text and moved activities, in `edits`), `team_monthly_submissions` (the snapshot). A snapshot is never changed: reopening stamps `reopened_at`, and submitting again adds a row. One row per month may have `reopened_at` null. A later section share (5.22) reads that row.
- **Rows.** `default_row`: a board with no net that nobody signed in on is left off; then the board's `purposes` (`PURPOSE_ROWS`, the first match wins), then a net with a drill plan to item 9 (item 5 of ARRL's instructions sends special training nets there), then any other net to items 5 and 7, then a board to item 15. A net counted under Meetings is also a net session (`SESSION_ROWS`), since ARRL takes only special nets out of item 5. **Change `MAPPING_VERSION` with any change to this or to what an item counts.** It is stored with each submission.
- **Item 4** judges each record at the last second of the month with `hours.standing` and `hours.stage_at`. Active and reserve count. A record the history can't judge is listed, never counted.
- **Item 7** is distinct callsigns per net, the callsign form `services/station_rows.py` groups by, so rechecks and second places don't count again.
- **Submitting** takes the page's `fingerprint` (a hash of everything shown) and the number of Needs attention entries the person confirmed. Either one stale is a 409.
- **Who.** `may_see_monthly_report` is `may_see_team_hours`. `may_edit_monthly_report` and `may_submit_monthly_report` need a team administrator or whole-team roster manager, on a team that is not archived. The Hours response's `actions.monthly_report` shows the link.
- Edits, submissions and reopening go to the team history (`report.monthly_*`) and the activity log (`team.report_*`). CSV downloads go to the team history.

Tests: `backend/tests/test_teams_monthly_report.py`, with a month worked by hand in `november()`, and `frontend/src/utils/monthlyReport.test.ts`.

**The reminder** (`teams/report_reminders.py`) runs in `TeamReviewReminderService`'s daily loop. It emails an ARES team's administrators weekly while last month isn't marked, and records `Team.report_reminded_at` before sending.

## Teams: annual CERT report

`teams/cert_report.py` puts together the yearly report MEMA's CERT Guidebook (January 2025) asks of Maine teams, for the page (`routers/teams_cert_report.py`) and one `.xlsx` with four sheets. There is no table and nothing is saved. The guidebook lists what the report holds and publishes no form for it, so the layout is ours.

- **Which teams.** `applies()`: country US, region ME or Maine, a program of ARES, RACES or CERT, and not a section. Any other team's address answers 404, and the Hours response leaves `actions.cert_report` out.
- **Who.** `may_see_cert_report`: a team administrator or whole-team roster manager, archived team or not, never a support session. The page's JSON has no address. Only `build(addresses=True)`, for the download, does, and the download goes in the team history as `report.cert_exported` with column names and a row count.
- **Activities** come from `hours.load_activities`, and their type from the monthly report's `default_row`, so the figures agree with Hours and Form 2. Change the type there, not here.
- **Scheduled training** lists a series once, because a series holds only its next date.

Tests: `backend/tests/test_teams_cert_report.py`, with a year worked by hand in `year()`, and `frontend/src/utils/certReport.test.ts`.

## Teams: a new administrator

`teams/admin_requests.py` covers a team whose administrators can't act. A teammate proposes someone (`TeamAdminRequest`, Alembic `0044`, one pending per team). A site administrator in admin mode may approve it after `WAIT`, or sooner with `early_reason`. This is the only thing support access can write on a team, and it only adds a `team_admin` grant, so never widen `may_decide_admin_request` to take a permission away. Giving the permission on **Permissions** closes a matching request (`close_when_given`). The reason can be about somebody's health, so it is shown on the team's page and never emailed. Tests: `backend/tests/test_teams_admin_requests.py`.

## Teams: setup, hints and decisions

Guided setup (`/teams/{id}/setup`, `pages/teams/TeamSetup.tsx`, `components/teams/setup/`) is another way into what **Manage** already saves. Each step calls the existing route for its values, with that route's rule and history, so there is no second copy of a setting, a default or a check.

- **Progress** is the only thing Setup stores: `team_setups` (Alembic `0037`), one row per team with each step's `done` or `skipped`, and `finished_at`. No row means nobody has used it, and nothing else reads the row. `teams/setup.py::SETUP_STEPS` and `utils/teamSetup.ts::SETUP_STEPS` list the same steps in the same order. `tests/test_teams_setup.py` reads the second with a regular expression, so keep its one-line `key: '...'` shape.
- **A new setting** in `teams/policy.py::REGISTER` goes in a Settings section, a Setup step or `utils/teams.ts::HIDDEN_SETTINGS`. The same test fails until it does.
- **The backup leader** is a `TeamAppointment` titled "Backup leader", read through `setup.py::backup_leader`. It confers nothing and doesn't put its holder on the leadership list a section sees. Making that person an administrator is a separate call to the permissions route.
- **Who.** `may_see_setup` and `may_change_setup` are team administrators, the second only while the team is open. `may_see_decisions` is roster staff and support access, and covers the hints too. The team page sends `setup_unfinished` to administrators and `has_decisions` to staff.

**Hints** are the `CATALOG` tuple in `teams/hints.py`: global, in code, and never edited by a team. `GET /teams/{id}/hints` returns the ones for the team's programs and country. A hint enforces nothing. No code that validates, saves, sets a default or decides access may read the catalog, and `test_no_hint_changes_what_any_write_does` compares every write with the hints, with each strength in turn, and without them.

| Field | What it holds |
|---|---|
| `key` | A permanent name. Decisions store it |
| `attaches_to` | A key of `policy.REGISTER`, or a step in `SETUP_STEPS`. One hint each |
| `programs`, `countries` | Keys of `constants.PROGRAMS` (the team needs any one of them) and ISO country codes. No countries means every country |
| `strength` | `REQUIREMENT`, `RECOMMENDATION`, `DELEGATED` (shown as "Your team decides") or `LOCAL_EXAMPLE`: what kind of statement the source makes |
| `text` | One or two sentences that say only what the source says |
| `source_title`, `edition`, `url` | Where to read it |
| `reviewed` | The day someone last opened the source. After `STALE_AFTER_DAYS` the hint says so |
| `conflict` | Optional: where another source disagrees |

To add a hint:

1. Open the source and find the passage. If it can't be opened, there is no hint.
2. Add the entry with the passage quoted in the comment above it, and `reviewed` set to that day.
3. Change `CATALOG_VERSION`.
4. If it attaches to something new, add that save to `_every_write` in `tests/test_teams_setup.py`, and draw `HintNote` beside the field if it is outside Setup, Settings and the Training tab's starting points.

To renew one, read the source again, correct the text, edition and date, and change `CATALOG_VERSION`. Decisions already recorded keep the words and edition they were made beside.

**Decisions** are not a table. `teams/decisions.py::with_decision` adds `details["decision"]` (the setting, the hint as it read, the reason) to the team history row the save already writes, when the setting has a hint for that team or a reason was given. Team history is append only and `retention.py` never prunes it. `GET /teams/{id}/decisions` pages through those rows, newest first. A new save route that should log decisions passes its details through `with_decision`, and `list_decisions` needs its history action.

Tests: `backend/tests/test_teams_setup.py`, `frontend/src/utils/teamSetup.test.ts` and `components/teams/setup/setup.test.tsx`.

## Teams: import kinds

Past activities (`past_activities`) group rows by activity key and store that
key as `TeamExternalKey.kind = "activity"` in the source namespace. The
import uses `access.may_import_past_activities` through the same import gates
as the other kinds. Preview and commit load membership, activity and visit
state together. The grouped writer uses `meetings.write_past_boards` and
`meetings.write_past_visits` to save closed boards, visits and events in the
team transaction. The CSV place can be blank, including for meetings.
The hand form still requires a meeting place.

Reversal checks the activity, visits and events against what the import
left, and checks incoming board and visit references before removing
anything. Later imports that added visits can be reversed first. The board's
history is represented by the import batch, and submitted monthly report
snapshots are never rewritten. See [Importing past activities](/docs/team-leads/importing-past-activities/).

`backend/app/teams/imports/kinds.py` registers the members, equipment, stations, capabilities, assets, sweeps and radio plan handlers. `access.may_import_kind` gates each. A handler's `evaluate_rows` may be a coroutine, and it may add `spread_decision` (a choice that covers several rows) or `finish_reversal` (cleanup once every row is reversed). Each handler loads team state and targets, evaluates rows, applies decisions, writes and reverses records, and supplies templates and reference keys. The shared service owns batches, mapping, preview, retention and transaction boundaries. Station and capability writes use `teams/station_writes.py`, shared with the station routes. Equipment writes use `teams/equipment_writes.py`. Related keys are scoped to the team and source namespace. Import rows keep source cells and dependency details encrypted. Station tests are not imported.

## Teams: roster import

A roster CSV becomes team records through `app/teams/imports/`
(`targets.py` what a column can fill, `csvfile.py` reading and limits,
`rows.py` one row's values, match, preview and outcome, `service.py`
batches) and `routers/teams_imports.py`. Only `access.may_import` (a team
administrator or whole-team roster manager, team not archived) may use it;
support access reads the list of imports and nothing else.

- **Tables** (Alembic `0005`): `team_import_batches` (one upload: headers,
  mapping, status `draft`/`committed`/`reversed`, counts, a version for
  stale-edit checks, `purged_at`), `team_import_rows` (one data row: its file
  row number, outcome, decision, the record it updates, the record versions
  the preview saw, and `raw` and `changes`, both `EncryptedText` with the
  purpose `TEAM_IMPORT_PURPOSE`), and `team_external_keys` (a source key per
  record and namespace, unique per team, so a re-import finds the same
  person). `messages` name the column and the problem, never a value.
- **Templates** (`imports/templates.py`, `GET /teams/{id}/imports/template.csv?example=`): the marker line, then a heading per target (the key first, "Do not import" left out, then the team's active fields), UTF-8 with a BOM. They are built from `state.targets`, so a new target appears with no change there; the example's cells are `EXAMPLE_VALUES` by target key, and a new target needs an example value and a row in the Columns table of `docs/team-leads/importing-your-roster-spreadsheet.md`. `tests/test_teams_import_template.py` uploads the example file through the real endpoints (every column suggested to its own target, every row a create) and fails when a target has no guide row.
- **One evaluation.** `rows.py::evaluate_rows` computes the preview from
  the cells, the mapping, the decisions and a `TeamState` loaded once. Commit
  runs it again under the team write lock; an accepted row whose outcome or
  record versions differ from what the importer saw becomes `conflict` and
  is not applied.
- **Same writes as a hand edit.** Commit and reversal write only through
  `teams/members.py` (`new_member_record`, `write_profile_fields`,
  `change_stage`, `assign_number`, `assign_unit`, `add_appointment`,
  `remove_unit_assignment`, `clear_unit_number`), which the member routes
  also use, and values are checked with the hand edit's own schemas
  (`TeamProfileUpdate`, `TeamMembershipUpdate`, `TeamMemberCreate`). Each
  accepted row runs in a savepoint, so a refusal part way leaves nothing.
  A blank cell is unknown and changes nothing, and so is a choice cell that
  reads as "unknown" (deployment, background check). Every cell is read
  through `rows.py::source_cell`, which drops the ' that
  `utils_csv.spreadsheet_cell` puts before a formula-like value, so a
  corrections file, roster export or key download imports back as the values
  it held. Without a key column, a row is offered the records with the same
  callsign, email or whole name (one name too), never created silently
  beside them. An import never
  invites, emails, links an account, grants, or changes a sharing choice.
- **Reversal** undoes only what is untouched. A created record is removed
  when its versions are still the ones commit left and it has no account,
  invite, grant, change request or application; its rows go by foreign key
  (`services/net_purge.py::_delete_rows`), its unit number stays retired in
  the ledger, and its keys are deleted. On an updated record each field whose
  value is still the imported one is restored; a field changed since stays
  and the row is `kept`. A key the import gave an existing record (an
  accepted match) is taken back when the row is fully reversed or changed
  nothing, so a wrong match is not repeated by the next import with no
  review; a `kept` record keeps it. Once retention has purged the batch's cells
  (`retention.import_source_days`, counted from commit; drafts go after 14
  days), it can no longer be reversed. An import is not reversed while a
  newer committed import changed any of the same records
  (`service.py::_refuse_if_newer_import`, 409 naming the newer one by file
  name and day): reversing the older first would leave its values behind
  once the newer one puts back what it found.
- **Imported titles wait for review** (revision `0007`,
  `TeamAppointment.pending_since`). An import adds a title with
  `add_appointment(pending=True)`; a pending title is not current for
  anything (`members.py::_is_current`, the section share query in
  `teams_core.py`), only roster staff over the record are sent it
  (`access.may_see_pending_titles`), and a team administrator approves it
  (current from that day) or declines it (deleted) at
  `POST .../appointments/{id}/approve|decline`
  (`access.may_review_appointment`, `members.py::review_appointment`). A
  title added by hand or by an approved change request is current at once.
  A re-import counts a waiting title as the same title; reversal removes a
  title still waiting and keeps one reviewed or ended since.
- Dates and unit numbers take ASCII digits only (`[0-9]`, not `\d`, which
  also matches other scripts' digits).

Tests: `backend/tests/test_teams_import.py`, and the import routes in
`test_teams_gate.py`.

## Teams library

Two libraries (revision `0006`, `routers/teams_library.py`). `library_references` holds shared references: links to public documents outside ECTLogger, never copies. Anyone reads them, signed out included. Only a site admin in admin mode (`access.may_manage_library_references`) adds, changes or retires one, and each is logged (`library.reference_added`, `library.reference_changed` with field names, `library.reference_retired`). Retiring hides a row and never deletes it. `team_library_items` is a team's own library: `file`, `link`, `page` (Markdown, every saved body in `team_library_page_versions`) and `reference` (a shared reference pinned once per team, with the team's note). A replaced file keeps its `team_library_files` row with `is_current` false.

Who reads an item is `access.may_read_library_item`: `public` follows the team's public page, `members` is teammates and staff (and a support admin, logged), `staff` is team administrators, roster managers and library editors, and a draft only those who pass `may_edit_library` (team administrator or the whole-team `library_editor` grant; never support access, never an archived team). `library_editor` gives no roster access. Owner and deputy names go only to viewers who may see the directory.

Every team upload, here and below, is written by `library.store_file`, never `PendingFile` directly: it refuses a file that would take the team past `TEAM_STORAGE_MB` (default 500), summing the sizes on the rows. A new place to keep files is added to `library.stored_bytes`. Uploads are stored at `DATA_DIR/team_library/<team_id>/<random>.<ext>`, which backups copy with the rest of `DATA_DIR`. Nothing serves that folder: the bytes leave only through `GET /teams/{team_id}/library/{item_id}/files/{file_id}`, after `may_read_library_file` (the current file for readers, earlier files for editors), as an attachment with the stored type, `nosniff` and `no-store`. `app/teams/library.py` takes the type from an extension allow-list and checks the first bytes match it (PDF, PNG and JPEG signatures; OOXML and OpenDocument package contents; no NUL and no leading HTML, SVG or XML markup in text files); the browser's type is ignored. A file is written to a temporary name and renamed only after its row commits; a deleted item's files are unlinked only after the delete commits.

Training certificates (revision `0017`, `routers/teams_training.py`) reuse the same helpers: `check_upload` with `CERTIFICATE_TYPES` (PDF, JPG, PNG), `store_file` and `file_path` with `root=CERTIFICATE_DIR` (`DATA_DIR/team_certificates/<team_id>/`), `remove_files` after the commit. One file per `team_training_records` row, in its `certificate_*` columns. Reads and writes go through `access.may_download_training_certificate`, `may_attach_training_certificate` and `may_change_training_certificate`. The file is unlinked when it is replaced or removed and when its record is deleted; it stays when the member leaves, and goes with the rest of a former member's training only through `retention.delete_training` (the `delete_training` flag on `clear-contact`). The retention job never calls it. Attaching bumps the record's version, so an import reversal never removes a record that has a certificate.

`app/teams/library_seed.py` adds the shared references ECTLogger ships, at startup. It inserts a `seed_key` that is not in the table and never updates an existing row, so an admin's edit stands and a retired row stays retired. The concept documents chose the entries, and each was opened and read on 2026-12-09 (`CHECKED`): its title, issuer and edition are what the document states, a value it does not state is null, and every entry is seeded as `current` (none is seeded broken). Retiring a seeded entry is permanent, since its `seed_key` stays in the table. Tests: `backend/tests/test_teams_library.py`, and the library cases in `test_teams_gate.py`.

### Adopted versions, and read and understood

Revision `0040`, `teams/library_versions.py`. **What is in force is on the item**: `TeamLibraryItem.body` for a page, the `is_current` `TeamLibraryFile` for a file. Every reader (page, download, kit guide and its print, background check form) reads those and needs no check of its own. A change to a page or file that is not in status `draft` is written only to its `TeamLibraryVersion` in state `draft`, and reaches the item in `adopt()`. Never write a draft onto the item or mark its file current.

- `PATCH` with `body`, and the replace-file route, choose by `in_force(item)`: in place for a draft item, beside it for one in force. `draft`, `has_draft`, `earlier` and `GET .../adopted/{version_id}` are the only responses that carry anything else, for `may_see_library_drafts` only. `test_teams_library_versions.py` calls every GET under `/api/teams` with real ids for every role and looks for the draft's text, file name and bytes.
- An item in force has one `adopted` version, a draft item none; `change_status` keeps them in step and refuses (409) while a draft waits. Links and references have no versions. Partial unique indexes allow one draft and one adopted version per item.
- `item.version` is the only save token, and a draft save bumps it. A draft save leaves `updated_at` alone, because members see it.
- `_drop_file` is the only place a discarded file is deleted. It keeps a file that any version names, or that is current.
- Migration `0040` made version 1 for every page and file out of draft, with `adopted_at`, `adopted_by` and `approved_by` null: nobody recorded them.
- `confirm_requested` asks teammates to confirm; `confirm_from_number` is the oldest version whose confirmation still counts, moved by "ask again". `TeamLibraryConfirmation` is per version and membership, so it works with no account (`recorded_by_*`). Nothing in training reads it.

## Teams: open actions and handing over

`teams/open_actions.py`, `teams/handover.py`, `routers/teams_open_actions.py`, `routers/teams_handover.py`, revision `0040`; rules under "OPEN ACTIONS" in `access.py`.

- `TeamOpenAction` holds at most one link (`LINKS`: one nullable column per kind). `readable_links` looks a title up by the linked record's own rule for each viewer, so an action never names a draft, a staff item or a callout to someone who can't open it. A new linkable kind goes in `LINKS`, `readable_links`, and the code that deletes that record (it must null the column: SQLite foreign keys are off).
- `closed_at` is the state. There is no reopen; a closed action accepts only `retest_on` and `retest_result`. Closing never writes to the linked record.
- Overdue compares `due_on` with the team's own day. The holder gets `own_action_overdue`, team administrators the `actions_overdue` count. No email.
- `hand_over` moves library ownership and open actions, in one transaction with one `membership.handed_over` history row. The client sends the list it showed; a difference is a 409. It must never touch `TeamGrant`, `held_by_membership_id` or a tag board's keeper.

Tests: `test_teams_open_actions.py`, `procedure_gate_cases.py`.

## Teams: background check steps

A record holds a step (`unknown`, `not_started`, `sent`, `submitted`, `approved`), a date for
each step and the served agency that checked. It never holds the form, a date of birth or a
result. There is no "not approved" step.

- **One module.** `teams/background_check.py` owns the setting keys, the step and date field
  names, `need()` (why a record still needs a check, or `renewal`), `fill_step_defaults()` and
  `detail_for()`. `routers/teams_members.py`, `teams_attention.py` and the roster all call it;
  never restate the rule in a router.
- **Setting.** `background_check.required` (off by default) decides whether anything is asked.
  Off, the steps are information only: no Needs attention row, no roster flag
  (`background_check_needed` is left out of the roster, as the Training counts are).
  `.agency_id`, `.form_id` and `.renew_months` are validated in
  `routers/teams_core.py::set_setting` (an active agency of the team; an adopted library item
  that is not staff-only; 1 to 120).
- **Who may write.** Staff over the record write any step through the profile route (the
  BACKGROUND group). A member's only write is `background_check = "submitted"` from
  `unknown`, `not_started` or `sent`, or from `approved` once the renewal is due, on their own
  record, with the setting on (`access.py::may_mark_background_submitted`). It carries no agency.
  The only date it may carry is `background_check_submitted_on`, the browser's local day, which
  the server accepts within one day of today's UTC date (else 422) and replaces with today's
  UTC date when none is sent; the submitted date is always set, so a renewal does not keep the
  last cycle's. `background_check_on` stays as history until staff approve again.
- **History** names the step only (`membership.background_check_changed`), never a date or the
  agency. A step's date or agency edited alone is listed by field name in `profile_updated`.
- **Import** still reads Yes and No (`LEGACY_ANSWERS`, as `approved` and `not_started`).
  Checked by is not imported: it is an id of this team's agencies.
- **Migration 0020** turns stored `yes` into `approved` (date kept) and `no` into
  `not_started`, and renames the hidden `background_check_required` row.
- Tests: `backend/tests/test_teams_background_check.py`,
  `frontend/src/utils/teamBackgroundCheck.test.ts`.

## Teams: custom fields

A team's own typed fields for local facts the shared record has no column for (door access, an IaR account, shirt issued, apparel size): revision `0011`, `app/teams/custom_fields.py` (kinds, value checks, loading and writing), `routers/teams_custom_fields.py` (definitions), with values on the existing member, export and import routes. `team_custom_fields` holds each definition: a `key` (a slug, unique per team, never changed and never reused, even after removal, which `custom_fields.key_was_used` checks against the `custom_field.removed` history rows), `label`, `help`, `kind` (`text`, `choice`, `yes_no`, `date`, `number`), `choices` (JSON `{code, label}`), `audience`, `editors`, `exportable`, `contact_detail`, `sort_order`, `archived_at` and a version. At most 30 active fields per team. `team_custom_values` holds one canonical string per record and field (choice code, `yes`/`no`, ISO date, plain decimal, or trimmed text up to 500 characters); **no row means unknown**, so a yes/no field is three-state and nothing defaults to no.

Access goes through the record's own field groups, in `access.py` only: `custom_field_read` (audience `staff` reads like `RESTRICTED`, so nobody reads one on their own record, `member` like `SKILLS`, `team` also reaches teammates who see the directory as `IDENTITY` does, or, for a field marked `contact_detail`, as `CONTACT` does: only while the member shares contact details with the team; never section leadership or a section share), `custom_field_write` (editors `staff`: roster staff in scope; editors `member`: also the member on their own record, as a direct edit like the other `SELF_EDITABLE` fields, since change requests cover only stage, title and unit number), `custom_field_export` / `custom_field_export_cell` (directory export: team-audience fields; full roster export: every exportable field, archived included) and `custom_field_in_own_download` (the member's JSON download: member and team audiences, archived included). Definitions are managed by `may_manage_custom_fields` (a team administrator, team not archived) and listed by `may_list_custom_fields`. An archived field is hidden from forms and imports; staff still read and export its values and nobody writes them. A field is removed only while no value exists, its kind changes only then, and a choice code a value uses cannot be removed.

Values ride on `PATCH /members/{id}/profile` as `custom_fields: {key: value | null}`: same profile version and stale check as the other profile fields (one version for both), and a `membership.profile_updated` history row that names the labels under `custom_fields`, never a value. The member response carries `custom_fields` on the member page only, and **only when the viewer reads at least one field there**; the roster carries none. Together with the export and import below, a team with no fields answers byte for byte as before (`test_teams_roster_snapshot.py`). Roster export columns are `custom:<key>`, off by default, showing the choice label or Yes/No, spreadsheet-safe. Import targets are the team's active fields as `custom:<key>` (group `team_fields`, suggested by label), built per team in `imports/rows.py::load_state`; values are parsed by the field's kind through the import's own date format, yes/no and choice value maps, blank is unknown, both update policies apply, and reversal restores the prior value or removes the row. Retention and **Remove contact details** delete the values of fields marked `contact_detail` and keep the rest. Each record value carries `help`, `contact_detail` and, when editable and a choice, its `choices`, so the member page needs no second request.

Screens: **Manage > More fields** (`components/teams/manage/FieldsTab.tsx`) is gated on the `change_settings` action, which is the same rule as `may_manage_custom_fields`; no new `TeamActions` key, so the roster snapshot stays unchanged. The member page shows a **Team fields** section on the About tab (`MemberTabs.tsx::TeamFieldsSection`) and saves edited values with the profile's Save. Form helpers are in `utils/teamFields.ts`. Tests: `backend/tests/test_teams_custom_fields.py`, the custom-field routes in `test_teams_gate.py`, and `frontend/src/utils/teamFields.test.ts`.

## Teams: coverage

`app/teams/coverage.py` works out which of a team's locations reach each other on every read (hub 5.6). Nothing is stored except what a person typed.

- **Two sources.** The team's nets that ran (`linked_nets`: never a draft, cancelled or demo net), for sites with `CoverageSite.team_location_id`; and `TeamCoverageResult` rows typed in from older reports.
- **The match counts only while the net belongs to the location's team.** Reads ignore any other `team_location_id`, so a net that changes team shows the new one nothing. `PUT /nets/{id}/coverage-sites` keeps a match when the field is left out (an older tab) and refuses a new one from somebody who can't read the team's whole list.
- **A net's sites are never matched by themselves.** `suggestion` offers the same name and a person saves it. Matching writes nothing the net's log prints, so it is not a correction.
- **Direction is never guessed**, and a pair with no result is untested, not "no path". A logged check-in is two-way (`site_coverage.check_in_contacts`).
- **The status is worked out from every path, then filtered for the viewer.** Working it out from what a member may read would turn a relay through an unsupported shelter into "Not reached".
- **The radio** is `CheckIn.radio_placement`, `radio_model` and the existing `power` text, set in the coverage dialog. Only `power` is a document field for corrections.
- `utils/netLog.ts::canRecordHeard` offers that dialog on checked-out rows while a log is held.

The map, PDF and CSV all read the same filtered coverage response. The server parses `position` locally and rounds members' positions before serialization. Only staff get the original `coordinates` field. The same Maidenhead parser keeps global check-in statistics at four-character precision.

`utils/coverageMap.ts` selects the latest result per other end and server-provided `channel_key`. The map loads Leaflet on demand. The print view mounts at Letter width and lets `utils/pdfExport.ts` wait for tiles and repeat table headings. Browser CSV files with user text use `utils/csv.ts::writeSpreadsheetCsv`. It applies the same formula-start guard as `app/utils_csv.py` and keeps numeric coordinates numeric.

Tests: `backend/tests/test_teams_coverage.py`, `frontend/src/utils/teamCoverage.test.ts`, `frontend/src/utils/coverageMap.test.ts`, `frontend/src/components/teams/coverage/CoveragePrintView.test.tsx`.

## Teams: deleting a team

`POST /teams/{id}/delete` (`app/teams/deletion.py`, revision `0053`) archives the team and sets `Team.delete_after` 30 days on. Restore clears it. In between it is an archived team in every other way, so no other rule needs to know. The daily job in `teams/retention.py` then runs `purge_due_teams`.

- **What goes is read from the models' foreign keys** by `services/net_purge.py::delete_table_rows`, never a list. A new Teams table needs a foreign key with `ondelete="CASCADE"` toward its team; one that should outlive the team needs `SET NULL`.
- **A new folder of uploads goes in `file_folders`.** It is the one list, since files have no foreign keys.
- Nets, schedules and a net's coverage sites stay, unlinked.
- **Restoring a backup taken during the 30 days** brings `delete_after` back with it, and the job removes the team again once that date is past. Clear the column first.

Tests: `backend/tests/test_team_deletion.py` puts a row in every table that hangs off a team.

## Teams: the printed binder

`/teams/{id}/binder` (`pages/teams/TeamBinder.tsx`) makes one PDF of the team's records. The server keeps only what goes in it (`TeamBinder`) and the newest copy each member made of each kind (`TeamBinderCopy`); see `app/teams/binder.py`.

- **Every part comes from that record's own endpoint**, so a binder can only hold what its reader may read. Never add an endpoint that gathers a binder's contents under a rule of its own.
- **A copy to hand out is read with `?seen_by=teammate`** (`routers/teams_core.py::seen_by_teammate`). `_require_access` then swaps the caller's access for `access.as_teammate`, which only takes away. It works on GETs that go through `_team_for`; a route that calls `load_team_access` itself ignores it, so a new read in `services/teamBinder.ts` goes in `READS` in `tests/test_teams_binder.py`, which compares it with a real teammate's answer.
- **`utils/teamBinder.ts::binderParts` turns the records into parts.** A part is what gets replaced when it changes: a library page, a radio plan, or a whole list. Its digest covers the words printed, never widths or row versions, so an edit that doesn't reach the paper doesn't ask for a reprint. Changing what a part prints makes every older copy read as changed.
- **`utils/pdfExport.ts::captureBookPart` and `saveBook`** capture each part by itself. A part starts on its own sheet and counts its own pages, which is what lets **Print what changed** replace one.
- A blank form is the app's own ICS view with empty rows and `rowHeight`. The row counts in `BinderPages.tsx` fill one page and no more.

## Teams: county sheets

`app/teams/county_sheets.py` builds one sheet per county for a section (hub 5.22, 5.23; revision `0049_county_sheets`).

- **Worked out on every read** from titles, profiles, agencies and schedules. `TeamCountySheet` stores only what no other record holds, as encrypted JSON, with the date it was confirmed.
- **Leadership goes through `teams_core.py::_share_people`**, the section share's own rule, so an email, phone or Winlink address needs that person's consent. `leaders: null` means the team turned leadership sharing off, which is not a gap.
- **Agencies by name only**, and never a `team_only` schedule.
- **What an EOC can work by radio** (`app/teams/site_radio.py`, revision `0059_site_radio`) is `TeamLocation.radio_capabilities`, an encrypted JSON list of band, mode, use, Winlink path and last test, plus `shares_station`. The vocabulary and rules are the member stations' (`teams/stations.py`), never a second list. `site_radio.eoc_radio` is the only read a section gets: a supported, unarchived EOC's name, lines, backup power and SHARES, while `section_share.eoc_radio` is on. `eocs: null` means not shared, which is not a gap; an EOC with no lines is. Nothing about SHARES beyond yes or no is stored: CISA keeps its frequencies and stations For Official Use Only. A county with no team here has the same fields under `eoc_radio` in its own JSON.
- **`TeamSectionCounty`** is the section's own list. While its `team_id` has an active link the team's sheet is shown and the section's `fields` are kept unread. A write with `fields: null` leaves them alone, so a form that never showed them can't blank them.
- A linked team missing from the list appears by itself, with `id: null`.
- The routes take `{section_id}`, like the section links, so the gate tests probe them as a section's.

Tests: `backend/tests/test_teams_county_sheets.py`, `backend/tests/test_teams_site_radio.py`, `backend/tests/county_gate_cases.py`, `frontend/src/utils/countySheets.test.ts`.

## Teams: section report

`app/teams/section_report.py` is ARRL ARES Form 4 ([instructions](https://ares.arrl.org/aresform4instructions.pdf), revision of 11-13-2024), built from what the section's counties reported for the month (revision `0054`). Every item from 4 to 15 is a sum and none can be typed over.

- **A linked team's month counts once it is submitted**, read from `TeamMonthlySubmission.snapshot` while `section_share.monthly_report` is on. Only the figures, the two texts and the EC's name leave the team. Never return more of the snapshot: it holds the activities and people.
- **`TeamSectionCountyReport`** is what the section typed in for a county. A team's own submitted month replaces it.
- **A missing figure is never 0.** A total carries `not_stated`, the counties that reported without it, and is null when none gave it.
- **Marking it as submitted** stores the whole response in `TeamSectionReport.snapshot`, so `build()` returns plain JSON values. The request carries the page's fingerprint and its count of missing counties; either one out of date is a 409.
- **Who.** `may_see_section_report` is `may_see_counties`; changing it needs `may_manage_counties`.
- The page shares its rows, header, month picker and page logic (`useMonthReport`) with Form 2, in `components/teams/report/`.

Tests: `backend/tests/test_teams_section_report.py`, with a month worked by hand, `backend/tests/county_gate_cases.py`, `frontend/src/utils/sectionReport.test.ts`, `frontend/src/components/teams/report/SectionReportForm.test.tsx`.

### Section meeting attendance

`app/teams/section_meetings.py` builds the 12-month grid from the section's meeting boards. It reads matching county appointments and arrivals in batches. The section's timezone sets the range and the appointment date. The county team's share preview uses the same match and returns that team's representatives only. Section support reads are recorded in the audit log.

Revision `0058` adds `team_section_meeting_counties` for entries made by the section. Writes take the section's team lock and check the entry version. The typed text uses the same encrypted field type as county sheet text. County removal and activity-import reversal explicitly remove these rows. Team purge follows their foreign keys. `test_teams_section_meetings.py` checks the query count as the grid grows, and `meeting_attendance_gate_cases.py` covers its routes.

### Section net check-ins

A check-in on a net whose `Net.team_id` is a section carries whom it is for: `CheckIn.represents` (the name as given), `represents_county_id`, `represents_as` (`agency`, `member`, `iss`, `general`) and `represents_remote` (revision `0069_section_net_check_ins`). `services/section_check_ins.py` validates it and carries over the station's last answer on that section's nets when a new check-in leaves it out. `NetResponse.section_net` (`GET /nets/{id}` only) is what shows the box and the For column; every other net is unchanged.

`services/section_participation.py::tally` is the one counter for the section's page, its CSV and text, and an incident: one check-in per station per net, the last answer on a net counts, rechecks apart, demo nets never. Counts belong to the county, not to its team, so unlinking a team loses nothing. A linked team that is not on the section's list of counties still gets a line.

### Incidents

`Incident` (revision `0070_incidents`) holds identity and status only. It owns no people and closing it closes nothing. Nets, tag boards and callouts point at it with `incident_id`; `purge` and team moves clear it.

- **Seen as one team.** Every route is `/teams/{team_id}/incidents/{id}`, and the answer is what that team may see: `incidents.detail` builds it, and `nets_seen` is the only place that decides on nets. A section sees a county's nets while the county's `section_share.net_participation` is on, and never its activities or deployments. A county sees its own check-ins and its own status line. Being linked adds nobody: `IncidentTeam` is made by a team's first act.
- **Periods** are never stored on a net. `period_at` works it out from the net's time, and the end belongs to the next period. A draft net may have no time at all (`net_time` returns None).
- **Status reports are append-only** and keep the questions as asked (`incident_status.py`, encrypted answers). No report reads "Not heard", never as all is well.
- **Reminders** (`incident_reminders.py`, first in the scheduler's loop, in its own `try`): `due` finds the nets, a person's own `IncidentReminder` replaces the team's choice, and a row in `incident_reminders_sent` is committed before the email goes, so nobody gets two. `GET /teams/nets-due` feeds `NetsDueBanner` and sends the background-request header.
- **Kinds of member** (`callouts.py::member_group`): active, iss, reserve, trainee, one per person. Deployments and reminders share `group_members` and `GroupsField.tsx`. Stand-by means reserve (Brad, 2026-12-26); there is no separate stage for it.
- `_shown` flushes before it reads the page back: sessions here don't autoflush, and the answer lacked the last net made. `test_teams_incidents.py` and `test_section_check_ins.py` run requests with production's session settings for that reason.

Tests: `backend/tests/test_section_check_ins.py`, `test_teams_incidents.py`, `incident_gate_cases.py`, `frontend/src/utils/incidents.test.ts`, `sectionNet.test.ts`.

### County leaders and team announcements

- **Who is a leader.** `teams/titles.py` reads the typed title, and `utils/countySheets.ts` `isEcTitle` follows the same rule. Both tests carry the same table of spellings, so change them together. A title grants nothing.
- **County leaders** (`teams/county_leaders.py`) is one more `MemberGroup`, offered only on a section's team. A `TeamCalloutRecipient` or `TeamAnnouncementRecipient` then points at a membership of the county's team, never a copy. `MemberTarget.section_groups` limits what the section reads of it to what the link and the person share. When the link, the sharing or the membership ends, `addressed` no longer finds them and they are treated as having left.
- **Announcements** (`teams/announcements.py`, revision `0072`) reuse a deployment's audience (`callouts.resolve_audience`, `components/teams/AudienceField.tsx`) and its email rule: the try is committed before the first one leaves, so none goes twice. There is no edit route, since the email has gone. The daily limit counts history rows, so deleting one doesn't make room.
- **The notice.** `GET /teams/announcements-now` feeds `AnnouncementsBanner`, once a minute with the background-request header. Hiding one is saved on the recipient's row, and no route returns who did.

### Incident and activity after-action reports

Revision `0071` adds the Maine Section *ARES/RACES/AUXCOM After Action Report - Debrief for Activations, Drills and Exercises* (221225) fields. The activity keeps its third question, `follow_up`, from the [FEMA After-Action Report/Improvement Plan](https://www.mass.gov/doc/template-after-action-report-and-improvement-plan-aarip/download). A null `objectives` means unanswered. The other choices are `met`, `not_met` and `none_set`.

- **Activities.** `activity_records.REPORT_FIELDS` contains only the five texts. Any text or a report attachment counts as a report. The activity PUT checks `model_fields_set` so an older tab can save the original three answers safely. Past-activity imports use `report_version` to detect edits and skip the six added columns when comparing old snapshots.
- **Starting a report.** The writer gets today's date in the team's time zone, their name and callsign, and their current roster titles. An incident starts with the team's name. When one of its activities has a written report and no other does, `blank.starts_from` names it. Its answers and objectives carry over, with follow-up at the end of `other`. Reading a blank form saves nothing.
- **Who sees it.** `GET /api/teams/{team_id}/incidents/{incident_id}/after-action` and the file route use the same filter in `teams/incident_after_actions.py`. The team's incident readers see its own report. Sending sets `sent_at` on that row. The section's county readers see it and later edits, even after unlinking. They also see reports the section entered under `/received`. Only county managers can change those entries. A hidden report ID returns 404.
- **No report yet.** The waiting list includes a listed county when its team took part or the section heard it on an incident net. The incident page reuses its participation tally and adds one query without report text for `after_action`.
- **Writes.** The team lock covers uniqueness and version checks, including on closed incidents. Use version 0 for a first PUT. Send the current version in JSON for edits and `POST /send`, in the upload form with `file`, and in the query for DELETE. Each write returns the full page. Team history holds the incident name and ID.
- **Files.** A report holds up to 10 (`library.MAX_RECORD_FILES`) in `incident_after_action_files`, under `DATA_DIR/team_after_actions/<team_id>/`. A file may be the whole report: a photo of a handwritten form, or one filled in elsewhere. Adding or removing one doesn't raise the report's `version`, so it never interrupts somebody typing. The owning team's storage total includes them, and backups copy the whole data folder. Removal and team purge clean up after commit, including files in county folders when the section's incident goes away.

The tests are in `backend/tests/test_teams_after_action.py` and `backend/tests/incident_gate_cases.py`.

## Teams: the exercise year

`app/teams/exercises.py` builds a team's calendar year for `GET /teams/{id}/exercises`; `year_page` is the one builder for the page, a section's counties and the CSV. An exercise is a drill, an activity with the `exercise` purpose, one marked `TeamExercise.counts_as_exercise`, or a net with a drill plan. A net and the first exercise linked to it are one line.

- `TeamExercise` (revision `0064_team_exercises`) belongs to exactly one planned date, activity or net. `planned.py` moves it to the activity on start (`move_to_board`) and copies it, without the messages passed, to a series' next date (`copy_to_next`). Null means not entered, never zero.
- Who took part is a confirmed arrival (`tag_boards.COUNTED`), or a net check-in matched by `hours.py::Roster.match`. A yearly count uses `_as_member`, which is looser than hours: a record made after the exercise still counts, because a new team enters its past exercises after its roster.
- A section reads `county_line` and `county_summary` only, under `section_share.exercises`. Never add a link, a person or a place to them. `test_teams_exercises.py` compares the response key by key and checks the query count, and `exercise_gate_cases.py` covers the routes.
- The types are FEMA HSEEP's (January 2020, tables 2.3 to 2.9), with a line each in `frontend/src/utils/exercises.ts`.

## Teams: section capabilities

`app/teams/section_capabilities.py` defines the common capabilities and builds the grid and search over `county_sheets.county_teams`. `may_see_section_capabilities` follows `may_see_counties`. The JSON and CSV routes take an optional `q` JSON search. Without it, the backup power and tested switches apply to the common columns.

- `section_share.capabilities` and `section_share.eoc_radio` are read independently for active links to unarchived teams. A support read records one audit event per team whose share was read, plus the section.
- Membership, stations, tests and equipment are loaded in batches. Station readiness is prepared once per active member, then `stations.search_member` classifies each set of requirements. The result carries only reported, tested, needs confirmation, not stated, and the active member count.
- EOC lines use the same capability definitions. Only fixed backup power satisfies the backup power switch. The report keeps the EOC lines and their test dates separate from the member counts.
- The county's Manage > Section preview uses the common member counts from the same builder. The section grid and search share their CSV builder, and the PDF prints a table per county. `test_teams_section_capabilities.py` pins the response fields and query count. `test_teams_gate.py` probes both routes.

## Teams: radio plans

A team's radio plan (`teams/radio_plans.py`, `routers/teams_radio_plans.py`,
revision `0038`) is `TeamRadioPlan` over its `TeamRadioPlanVersion`s, each with
`TeamRadioPlanEntry` lines in PACE order. A plan has at most one `draft` and
one `adopted` version (partial unique indexes; writers also hold the team
lock); the rest are `replaced`.

- **An adopted version is never written again**, except its `state` and a
  line's `frequency_id`. `channel` on a line is a copy of the shared
  frequency's settings, taken when the draft was saved, and is what the page
  and card print. Adopting does not refresh it: what someone reads is what
  they adopt. `shared_now` is the live entry when it reads differently.
- **`frequency_id` only ties a line to the shared list.** A merge moves it
  through the foreign key like any other table's. It has no unique constraint,
  so a plan listing both merged entries keeps both lines. Deleting the
  frequency clears it by hand (`routers/frequencies.py`), because SQLite does
  not enforce `SET NULL` and reuses ids. A plan is not a use that stops
  someone editing or deleting a shared frequency: the refusal would tell them
  the plan exists.
- **Access** is the library's tiers (`access.py` "RADIO PLANS"). Someone
  outside the team is refused before any plan is looked up, and a teammate
  gets the same 404 for a plan with only a draft as for a missing one.
- **`GET /teams/{id}/radio-plans/channels`** feeds the net and schedule forms.
  It answers 200 with an empty list to anyone who may not use the plans, for a
  missing team and for a team with none, so it can't be used to find out. It
  carries the frequency, plan names, roles and a changed flag, nothing else.
  `CommunicationPlanPanel` asks only when the form's Team field shows a team;
  `utils/radioPlan.ts::planChannelsFirst` returns the same array when there
  are no plan channels.
- Notes about lines that share a dependency or channel are worked out in
  `utils/radioPlan.ts::sharedNotes`. The server never refuses them.
- The card (`RadioPlanCardView`) is one `data-pdf-page`. A plan too
  long for the paper is laid out wider, then scaled down (`widenTallPages`). `withZone` adds the zone to typed lines that
  hold a clock time and name no zone.

**CSV import** (`imports/radio_plans.py`, kind `radio_plans`, gate
`may_edit_radio_plans`). One row per line, plans matched by name.

- **It writes drafts only**, through `new_plan` and `write_draft`, the
  editor's own writers. Keep it that way: nothing in it may call `adopt`.
- A plan spans rows, so the first of its rows writes the whole draft in its
  savepoint and the others record it. Every row of a plan carries the same
  fingerprint (plan, adopted version, matched entries), so a change after the
  preview holds back all of them.
- A draft beside an adopted version copies its windows and any blank plan
  text. A file equal to the adopted version writes nothing.
- Channels are validated by `FrequencyCreate` and matched by
  `services/frequency_entries.py::check_duplicate_frequency`; new ones are
  added by `new_frequency`, both shared with `POST /frequencies`. A near
  match is a note. New entries are on the site's shared list at once.
- Reversal deletes a draft only at the version the import left, then the
  entries it added that are unchanged and that no table with a foreign key to
  `frequencies.id`, JSON id column or correction snapshot names
  (`frequency.deleted` in the activity log).

Tests: `tests/test_teams_radio_plans.py`, `radio_plan_gate_cases.py`,
`tests/test_teams_import_radio_plans.py`, `utils/radioPlan.test.ts`.

## Teams: callouts

A callout (`teams/callouts.py`, `routers/teams_callouts.py`, revision `0039`)
is a call list and a record. `TeamCallout`
holds the exercise flag, the links and the version; `TeamCalloutRevision` what
was asked; `TeamCalloutRecipient` who that revision named;
`TeamCalloutAttempt` and `TeamCalloutAnswer` the calls and the answers.

- **Each fact is stored and counted by itself.** Reached, answered, available,
  assigned, present and authorized never set one another. `reached` in
  `callouts.counts` reads attempts only and the rest read answers only. No
  answer is "No answer yet". Don't add a field, count or color that merges
  two of them.
- **Emails** are `teams/callout_emails.py` (revision `0050`), sent after the
  response by `schedule_callout_emails`, to people on the version in force with a
  linked account (`User.notify_team_deployments`, on by default). Each recipient
  row holds `email_tried_at`, committed before sending so nothing goes twice, and
  `emailed_at`, set only when the mail server took it (`send_email` returns
  whether it did). `carry` decides what a new version sends: a change that asks
  again emails everyone, closing emails those told before, anything else nobody.
  The five-minute planned-activity job sends what a restart left, up to 30
  minutes old. Never count `emailed_at` as `reached`, and never put the
  instructions in the email.
- **A revision is never written again.** `add_revision` writes the next number
  with its own recipient rows: worked out anew when an audience is sent,
  copied from the last one (`carried`) when it is null. A late addition is a
  row on the current revision, with `added_at` and who. Identical content adds
  nothing. Closing is a revision at stage `closed`, and `closed_at` is set
  while that is the newest.
- **Only a new ask reopens the call list.** `asks_again` is true on the first
  revision, on a reopening, and when an `ASK_FIELDS` value changes. An answer to
  `asked_number` or later stands; closing asks nobody again.
- **The people are teammates when the revision is made.** Someone who leaves
  keeps their row and is counted under `left_team` only.
- **Answers and attempts are append only.** The latest by `at`, then id, is
  the answer. Both take the revision the person was reading, and a newer one
  is a 409.
- **Links are pointers.** `board_id` and `net_id` are checked to be the team's
  own and otherwise not read or written. `tests/test_teams_callouts.py`
  checks both directions.
- **Access** is `access.py` "CALLOUTS". A member gets the newest revision that
  named them (`visible_revision`) and 404 for any other callout. Phones and
  notes ask the record's own rules for each person. Site administrators get
  nothing, unlike the rest of Teams.
- **The request record** (`teams/service_requests.py`,
  `TeamServiceRequest`) hangs off a callout or a tag board, one each, with its
  own version. A blank field reads "Not recorded", and no rule reads any of it.
  On an agency, `may_activate`, `activation_by`, `mission_scope`,
  `reporting_chain` and `TeamAgencyAcceptor` are records in the same way.
- **History** (`callout.*`, `team.activity_request_recorded`) holds the title,
  number and exercise flag. Notes and instructions are encrypted
  (`TEAM_CALLOUT_PURPOSE`). An answer or attempt writes no history row; the
  row itself says who recorded it. Printing the list does write one.
- `utils/callouts.ts` has the words. The printed list (`CallListPrint`) repeats
  the exercise banner on every sheet.

Tests: `tests/test_teams_callouts.py`, `callout_gate_cases.py`,
`utils/callouts.test.ts`, `components/teams/callouts/CallListPrint.test.tsx`.

## Support page

`routers/support.py` serves the public `GET /support` and `/admin/support`; tables `support_settings` (one row), `support_costs`, `support_donations` (revision 0065). Call it `support` in code: "donations" already means equipment given to a team (`teams_ownership`).

- **Closed until a Ko-fi name is saved**, and then the public answer is only `{"open": false}`. The project is open source, so no name, amount or cost is in the code or docs as a default.
- `services/support.py::takes_donations` is the one test of whether to link to it. A link appears only in About and beside a deployment text's cost (`support_open` in the text preview). No banner, pop-up or goal bar.
- The app never contacts Ko-fi: the page builds `https://ko-fi.com/<name>` from a name the server has checked. Months are typed in as totals; never store a donor's name, email or message.
- Money is whole cents. Add up `yearCents` and divide only when showing a month (`utils/support.ts`).

Tests: `tests/test_support_page.py`, `utils/support.test.ts`.

## Teams: text messages

`services/texting.py` is the site's one Twilio account: settings (`TextingSettings`, one row, secrets encrypted), numbers, sending. `teams/texting.py` is who agreed. `routers/teams_texting.py` is the member's own sign-up and `routers/texting.py` the admin settings and the public read. `teams/callout_texts.py` sends deployments and reads replies; the two webhooks are in `routers/texting.py` (TEAM-ACTIVATION-CALLOUTS.md 5.15).

- **`TX.agreed(team_ids)` is the only test of who may be texted.** Ask it again when a text goes out. Never use `ok_to_text`, a phone on the roster, or an older answer.
- Only the member agrees. No route takes a member id. `TextConsent` keeps the exact words and is withdrawn, never deleted; it counts only while `number_key` still matches the account's `TextNumber`, so a merged or changed number carries nothing over. `change_stage` withdraws on leaving.
- The code is itself a text, and an unregistered number can send none (error 30034, or 30032 toll-free), so agreeing comes before confirming.
- Changing any word of `notice()` changes its version by itself. Move `NOTICE_DATE` too. Existing agreements stand on the words they were given.
- Count a text (`reserve`, or `callout_texts.queue`) and commit before sending it, and hold no lock while Twilio answers. No answer is stored as `unknown` and never sent again.
- Lock order: the team, then the settings row (`load_settings(lock=True)`), which also makes the monthly limit exact.
- A deployment's text is a `TextMessage` row in the transaction that saves the version: `waiting`, then `sending` (claimed by an `UPDATE` and committed before the text leaves), then Twilio's status. `uq_text_message_callout` keeps one version from texting a phone twice. `_claim` asks again whether it may go; a row it refuses is `skipped` with a `reason`.
- `settle` only moves a status forward, since Twilio's reports can come late or out of order. The report address carries our own id, so a text that got no answer is still matched.
- **Webhooks are checked against `FRONTEND_URL`, never the request's own address**, which the proxy changes. A reply is stored by `MessageSid`, so one delivered twice counts once.
- STOP goes through `phone_said_stop`: every team's agreement for that number ends and the number is unconfirmed. Error 21610 does the same, except on a code. START or UNSTOP goes through `phone_said_start`: only a consent whose latest row says `stop` comes back (a new row on the same words), for an account that had confirmed the number. `stop_final` marks a STOP that START must not undo: a number typed but never confirmed, a team since left, a merged account.
- A reply is an answer only when one confirmed account has the phone, one open deployment was texted to it, the last text that reached the phone was about that one (`_could_be_about`, whatever became of the others), and the whole message is a known word (`MEANINGS`). It answers the newest version Twilio says got there (`_version_read`). The text offers digits because YES is one of Twilio's own opt-in words.
- Texts and emails about a deployment go side by side, in the request (`_send_both`) and in the five-minute job (`PlannedEmailService`). One after the other, a hanging Twilio held the emails past their 30-minute cutoff and they never went.
- `EMAIL_ENABLED=false` stops texts too. Tests replace `X._post`; none reaches the network.

## Teams: issued items

What a team issued to a member (TEAM-ROSTER-DATA-POINTS.md sections 2 to 4), built in so a team administrator never makes team fields for it: revision `0012`, `app/teams/issued_items.py` (kinds, field rules, writes), `routers/teams_issued_items.py` (add, change, return, remove). `team_issued_items` holds one row per item: `kind` (`id_badge`, `uniform_shirt`, `vest`, `helmet`, `door_access`, `kit`, `other`), `name` (required only for `other`), `size` (shirt, vest, helmet), `number` (ID badge, door access; never a door code), `issued_on` (null is unknown and **nothing ever fills it in**), `returned_on` (set means returned; the row stays), `note`, created and updated by and at, and a version. `number` and `note` are `EncryptedText`. `issued_items.item_problem` is the one rule check, for the routes and the import.

Access is in `access.py`, over the record's own groups: `may_see_issued_items` (`RESTRICTED` in the viewer's groups, or the member on their own record), `may_see_issued_item_notes` (`RESTRICTED` only), `may_manage_issued_items` (`may_manage_member`). Section leadership is never consulted, whatever the share settings. Each route takes the **record's** version and moves it (`bump_membership`), like every Staff tab action, so an open page or an import preview sees the change; history rows `membership.item_issued/changed/returned/removed` carry the kind and item id only.

The member page sends `issued_items` (oldest first) and `actions.issued_items` on the detail read only; the roster never carries them. The Full roster export offers one `issued:<kind>` column per kind the team has recorded, group `issued_items`, off by default, cells listing the items still out ("L, issued 2026-03-04"); a team with no items is offered none, so the snapshot is unchanged. The directory export never offers them. The member's own JSON download includes their items without notes.

Import targets (group `issued_items`, `imports/targets.py::ISSUED_TARGETS`): `badge_issued`, `shirt_issued`, `vest_issued`, `door_access_issued` (kind `issued_date`: a date, or yes for an unknown date, no sets nothing), `badge_number`, `shirt_size` (text) and `door_access` (yes/no). `rows.py::_issued` plans each kind against the record's current item (`issued_items.current_of_kind`: the first one not returned; a second hand-added one is left alone), or a new item; "no" never returns or removes one. A team field with the same heading keeps the suggestion (`suggest_columns` sorts issued targets last). Commit writes through `add_item`/`change_item` (`service.py::_apply_issued`) and stores each kind's old and new values; reversal (`_restore_issued`) puts back fields still holding the imported value and removes an item the import made while it is unchanged, the same value rule as profile fields. `team_issued_items` is in the reversal's own-rows list. Retention and **Remove contact details** keep issued items and their notes: they are a custody record.

Screens: the **Issued items** section of the Staff tab (`components/teams/MemberIssuedItems.tsx`, dialogs for each action) and a read-only list on the member's own About tab (`IssuedItemsList`). The Manage tab for team fields is now **More fields**, after History. Helpers in `utils/issuedItems.ts`. Tests: `backend/tests/test_teams_issued_items.py`, `frontend/src/utils/issuedItems.test.ts`.

## Teams: equipment custody

Checkout, transfer, return, repair, missing and found for the team's register (`teams/assets.py`, `TeamEquipment`): revision `0023`, `app/teams/custody.py` (the rules and the one writer), `routers/teams_custody.py` (the routes), and the asset reads in `routers/teams_assets.py`. Screens: `pages/teams/TeamAssetPage.tsx` (`/teams/{id}/equipment/{asset id}`), `components/teams/equipment/CustodyDialog.tsx`, helpers in `utils/teamCustody.ts`.

- **Events are the record; the asset's columns are a cache.** `team_asset_custody_events` is append-only, one row per handoff (`initial`, `checkout`, `transfer`, `return`, `to_repair`, `from_repair`, `missing`, `found`, `correction`, `problem`), with a from side, a to side (member, location or typed place, kit, out for repair, missing) and the terms (purpose, `due_on`, or `ongoing` with `review_on`, acknowledgment). `TeamAsset.parent_id`, `held_by_membership_id`, `held_since` and `status` are written only by `custody.apply()`. `held_note` is written by nothing: an asset's `held_note` in the API is read from the newest event's note, and `0023` sets the column to NULL (STALE.md). **PATCH refuses these five fields** (the four above and `held_note`) with a 400 naming the custody action (`CUSTODY_FIELDS` in `teams_assets.py`); adding an item writes its `initial` row. `custody.cache_problems()` compares the cache with the newest events, and every custody test ends with it.
- **A kit moves with its contents.** A handoff of a kit stores a `manifest` (present, away, and on a return `came_back`, `not_back`, `damaged`); its contents get no rows of their own and read the kit's handoffs as `via_kit`. A return with something unticked records those items missing, top-down, last seen with the holder. Moving into a kit that is inside the item is refused (the containment rules are unchanged).
- **Concurrency.** Every write takes the team lock and checks the item's version; it bumps the item, its subtree and the old and new kit chains, so a race between a kit's handoff and one of its items ends in a 409. `request_id` is unique per team: a repeat returns the first event with 200 (201 the first time).
- **Contents changes bump the kit.** Registering an item into a kit, retiring or restoring one inside it, or recording one disposed of raises the version of every kit it sits in (`assets.py::touch_kits`), as a handoff in or out does, so a return form read before the change is a 409.
- **Corrections.** Only the item's newest row (other than a problem note) can be corrected (`check_correctable`, 409 otherwise): correcting an earlier one would undo the handoffs after it. A new kit named on a repair or missing row follows the containment rules (`_check_expected_kit`).
- **Kits that are away.** No handoff puts an item into, or takes one out of, a kit that is missing or out for repair (`_check_kit_on_hand`); a correction may. A retired item keeps its kit, so it is restored only while that kit is on hand (`check_restore_custody`). An item with a member (itself or in a kit they hold) or out for repair is not retired (`check_retire_custody`); a missing one may be, and a disposal is never refused for custody.
- **Maintenance triggers follow the move, not the route** (`maintenance.py::opened_by`): from a member to a place or kit opens after-return, from out for repair to anywhere on hand opens after-repair and asks the return-to-service check, from missing opens the pre-checkout check. A transfer and a correction count the same as a return or a from-repair. Marking an item damaged on a return never lifts it out of service.
- **Time.** `happened_at` may be up to 5 minutes in the future and not before the previous handoff (an `initial` row excepted, so a backdated first checkout works); `recorded_at` is the server's.
- **Who.** Rules are in `access.py`: `may_record_custody` (= `may_edit_equipment`), `may_see_custody` and `may_see_custody_terms` (staff, and the holder for their own item), `may_read_custody_timeline` (a holder reads only the rows naming them, `own_rows_only`; `may_read_custody_row` leaves names, terms and the acknowledgment out of a row that hands the item to someone else), `may_see_former_holder` (who still reads the name of a holder who left), `may_acknowledge_custody`, `may_report_equipment_problem`. An out-of-service item can't be handed to a member.
- **Reads.** Each asset carries `assignment`, `outer_kit`, `kit_assignment`, `custody` (terms, `overdue_since`, acknowledgment; staff and holder only), `held_by_me`, `holder_left` (staff only) and the action flags. The list takes `overdue` and `held_by_me`. Overdue is read, never acted on: nothing moves an item on its own.
- **Needs attention.** `equipment_acknowledge` and `own_equipment_overdue` (the holder; `item_kind` is `due` or `review`), `equipment_overdue` and `equipment_to_recover` (custody staff, counts). Their wording and links are in `utils/teams.ts::attentionRows`, which also has a test that none falls back to the library wording.
- **The migration** writes an `initial` row per asset from the register as it stood (`from_register`), encrypting notes and places, and clears the kit and holder of a missing or out-for-repair item that the old form left in a kit or with someone.
- **History.** `asset.custody_<kind>` names the item and the holder's callsign, never the note.

Tests: `backend/tests/test_teams_custody.py`, `test_teams_custody_gate.py` (races, every route, and a checker that rebuilds the cache from the events after each test), the custody routes in `test_teams_gate.py`, `frontend/src/utils/teamCustody.test.ts`.

## Teams: equipment owners, acquisition and donations

Owners, how an item came in, ownership history, donations and the paperwork around them (roadmap M3A-6, TEAM-ASSETS-CUSTODY.md "Owners, Acquisition, Donations and Disposal"): revision `0024_team_asset_owners`, `app/teams/ownership.py` (the rules and the one writer), `routers/teams_ownership.py` (the routes), access in `access.py`, the item reads in `routers/teams_assets.py`. Screens: `pages/teams/TeamOwners.tsx` (`/teams/{id}/equipment/owners`), `components/teams/equipment/OwnershipSection.tsx` (an item's **Ownership and value**), `OwnershipDialogs.tsx`, `OwnerDialog.tsx`, `GiveToTeamDialog.tsx`, `pages/teams/TeamDonationLetter.tsx`; helpers in `utils/teamOwnership.ts`.

- **Rows are the record; `team_assets.owner_id` is a cache**, the way custody is. `team_asset_ownership_events` is append-only (`acquired`, `transferred`, `disposed`). A correction is a new row with `corrects_event_id`; the effective history is the originals with the newest correction swapped in, and an original's `from` owner is derived from the previous effective row, never stored. `ownership.record()` is the only writer of `owner_id`; `ownership.cache_problems()` compares the two and the ownership tests end with it. PATCH refuses `owner_id`. `check_chain` validates the whole effective chain on every write (a transfer needs an owner first, a disposal is last, dates do not go backwards, no transfer to the same owner).
- **Disposal retires** the item through the existing retire rules (a kit with contents is refused) and changes no custody. `restore_blocked` explains why a disposed item cannot be restored; correcting the disposal away lifts it.
- **Who.** `may_see_ownership_records` (team administrator, equipment manager; a support admin gets the owner names only), `may_manage_ownership` (= `may_edit_equipment`), `attention_ownership`, `may_give_equipment_to_team`. The owner's name and type go with the register to everyone who reads it; the nonprofit details, the acquisition block, the history, documents, donations and reports go to the two staff groups only. `TeamAssetResponse.legal_owner` no longer exists: read `owner.name`. The column stays unwritten (STALE.md).
- **Money is whole cents** (`Cents`, at most $100 million). The forms take dollars (`utils/teamOwnership.ts::inputToCents`). EIN, address, notes, the insured note, the donor's name and address and the row's note are `EncryptedText`.
- **Documents** reuse the certificate handling: `library.check_upload` with `CERTIFICATE_TYPES`, `store_file` with `OWNERSHIP_DOCUMENT_DIR` (`team_ownership_documents/<team id>/`), downloaded as an attachment with `nosniff` and `no-store`. A row's document is set once and never removed; there is no asset purge route yet, so `ownership.document_paths()` is what a purge must delete after commit.
- **The letter** (`GET .../donation/letter`) carries no value, the donor's stated one included, by construction: the schema has no field for it. The statement text is the decided wording. The page draws it on `ReportPaper` and `exportElementToPdf`; the app sends nothing.
- **Form 8282.** `ownership.form_8282_due_on` is the disposal date plus 125 days, shown only for a donation with Section B signed, disposed within three years of receipt (`add_years`, Feb 29 counts as Mar 1; a disposal on the anniversary counts as within, which is unverified), unless the donor-stated-$500-or-less box is ticked or the reason is `consumed_distributed`. **Grant inventory** is `inventory_overdue`: grant-funded, not retired, last inventory missing or more than two years ago. Needs attention rows `form_8282` and `grant_inventory`; wording in `utils/teams.ts::attentionRows`.
- **Give to the team** (`POST /teams/{id}/members/{m}/equipment/{item}/give-to-team`) creates the asset, its `acquired` row (donated, today), the donation and removes the member's item in one transaction. A station that uses the item is a 409 naming it unless `unlink_stations`.
- **History.** `team.asset_owner_*`, `asset.ownership_*`, `asset.donation_*` (the Form 8282 action is `asset.donation_form_filed`; action names hold no digits) and `team.asset_report_exported`. Never money, an EIN, a donor's address or a note.

Tests: `backend/tests/test_teams_ownership.py`, the owner routes in `test_teams_gate.py`, `frontend/src/utils/teamOwnership.test.ts`.

## Team equipment maintenance

Revision `0025` adds the team maintenance plan exemptions, templates, tasks, versions, custody triggers, records, deferrals and evidence documents. The queue, readiness and attention reads share `teams/maintenance.py`. Fixed intervals advance one slot from the satisfied due date. Completion-based intervals advance from the work date. The team policy register's `timezone` sets the date boundary. Checkout reminders have no due date. Custody opens them when equipment comes back into stock. A qualifying work record closes them.

The equipment register returns maintenance read and management permissions. Staff also receive each item’s plan state and due flag from a batch lookup. The item screen reads readiness, then the plan and work history when its action flags allow them. Each work record carries the task name from its original edition. Tasks and records carry the viewer’s record and correction permissions. The queue and Letter work list use the team maintenance routes with the same filters. Documents use the authenticated evidence routes. Corrections append to the original item's history. The access rules live in `teams/access.py`. `readiness` answers `needs_attention` and `due_before_checkout` to every teammate and the task names only through `may_read_readiness_tasks`. Who may be named as performer or sweep operator is `may_name_equipment_member`, checked by `maintenance.check_named`. The API checks the assignment again on every write and download.

## Team antenna sweeps

Revision `0026` adds antenna systems, setup versions and sweep evidence. `teams/sweeps.py` derives sweep reminders from the latest effective sweep and custody moves. Corrections retain the setup version and replace the original only in effective history. The comparison route aligns exact frequencies and returns differences and per-reading limit flags. The operator supplies the result.

`services/teamSweeps.ts` reads the team or kit directory and the system history in batches. Use each response’s actions and eligible tasks. A task assignment can allow recording without disclosing the setup. Holding a component alone does not grant permission to write task records. The sweep route checks maintenance access for linked work and corrections, then calls `append_work` in the same transaction. Attachments use the saved sweep’s upload and download actions. `setup_view` leaves out a team location the viewer may not read.

## Team kit guides

Revision `0027` links a kit to a library page or file. The library owns visibility and revisions. The link stores the kit review snapshot and runtime. `teams/guides.py` compares that snapshot with the custody manifest. The list returns library data, review reasons, warning labels, open counts and actions together. `GuideSection` loads the reports for a selected guide on demand. Library item details include visible kits in `guide_kits`.

Use the write action for creating and linking a draft. It checks both equipment and library permissions. The guide PDF uses only the print route response. `GuidePaper` renders that response off screen through the Letter report exporter. Keep the full library body and asset details out of the print path. A file guide prints a cover only.

## Teams: member equipment

A member's own physical items (TEAM-MANAGEMENT-NOTES.md 5.9, roadmap M3-3), shared between their stations: revision `0018`, `app/teams/equipment.py` (lists, rules, loaders, the derived lines), `routers/teams_equipment.py` (add, change, remove) and the station routes' `item_ids`. Not the team's own register (`teams/assets.py`, `TeamEquipment`): that is team-owned gear with custody; these are member-owned and nothing here lends, reserves or moves one.

`team_member_equipment` holds one row per item: `category` (radio, computer, interface, antenna, mast, feed_line, battery, power_supply, other), `make_model`, `serial` (`EncryptedText`, same purpose key as the other restricted fields), `note`, `status` (`in_service` or `out_of_service`) with an optional `out_of_service_reason` that goes only with the second (an item put back in service loses its reason), `confirmed_on` (set on add and on any real change; there is no separate confirm route) and a per-row `version`. `team_station_equipment` is the link, unique per station and item. SQLite here enforces no foreign key, so removing a station deletes its links and removing an item deletes its links by hand.

Access is in `access.py` under the record's own groups: `may_see_member_equipment` and `may_change_member_equipment` are the stations rule (SKILLS read and write), `may_see_member_equipment_serials` is RESTRICTED or the member (the issued-item number rule; a support admin therefore reads serials, logged). The names carry `member_` because `may_see_equipment` is the team register's. Never teammates, out-of-scope staff or section leadership.

- **Stations use items.** `item_ids` on a station create or PATCH is the whole list; every id must be on the same member's list (422 otherwise, the same message for a missing id). A changed list moves the station's version and writes `equipment` in its history fields.
- **Removing an item a station uses** is a 409 naming the stations, unless the DELETE body says `unlink_stations: true`. The member page confirms in a dialog that names the stations and then sends the flag. Each unlinked station's version moves, so its setup and readiness are read again.
- **What deploying costs is derived on read, never stored** (`equipment.shared_lines`): `taken_from` on a portable or deployable station (items it shares with a home or vehicle station), `used_by` on the home or vehicle station (it is without them while that one is out), `also_used_by` on both stations of any other pair that shares (home and vehicle, kit and kit). Only the first two pairs say the item goes away.
- **Retest.** `stations.setup_snapshot` adds `equipment: [sorted item ids]` only when the station has items, and `setup_changes` compares it, so swapping an item reads "Changed since the last test: equipment". Editing an item in place is the same item and asks for nothing. A station with no items stores exactly the setup it always did (`test_a_station_without_items_stores_the_setup_it_always_did`).
- **The search.** `stations.evaluate_station` wraps the one match rule: a station using an out-of-service item answers a line, at best, "needs confirmation", and the line carries `equipment: [make and model]`. A line a stated fact rules out stays "does not match", and the member's best station still counts. Any out-of-service item counts, not only the one the line needs, because the app does not model which item supplies what. In `_weakness` a broken item is as far from a match as no combination.
- **Nothing new for a member with no items.** `equipment`, `shared` and the search line's `equipment` are left out when empty (`response_model_exclude_unset` on the station and search routes; the dicts already supply every older field), and `test_a_member_with_no_items_reads_exactly_as_before` pins the key sets. The member's own JSON download adds `equipment` with their own serial numbers (there is no staff-only note on an item).
- History: `membership.equipment_added`, `_changed`, `_removed` name the category, make and model and the fields changed, and a removal that unlinks names the stations; never the serial, the note or the reason.

Screens: the **Stations** tab (`components/teams/MemberStations.tsx`) shows Home, Vehicles and Deployable sections, then **Equipment** (`MemberEquipment.tsx`: striped rows, `ItemDialog`, the remove confirm). The station dialog's **Equipment** is a multi-select with a checkbox on every option and an inline **Add an item**; station cards list their items, the derived lines and "Needs repair". Helpers are in `utils/teamMemberEquipment.ts`. Tests: `backend/tests/test_teams_equipment.py`, the three equipment routes in `test_teams_gate.py`, `frontend/src/utils/teamMemberEquipment.test.ts`.

## Participants-only nets and blocking a station

`Net.participants_only` (and `NetTemplate.participants_only`, copied by
`build_net_from_template` like every shared column; migration 090) is a
**label, not a gate**. Self check-in stays open because a drill's volunteers
aren't known until the day. The net view shows `ParticipantsOnlyChip`, and
`CheckInFormDialog` and the check-in prompt say who the net is for.

The enforcement is `NetBlock` (`routers/net_blocks.py`, rule
`permissions.may_block_station`, sent as `NetActions.block_station`):

- `POST /nets/{id}/blocks {check_in_id}` deletes every check-in under that
  callsign on the net, records the block, and applies the net-wide chat mute
  through `chat.apply_net_mute` / `announce_net_mute` (the same helpers the
  shift-click mute uses, so the activity log and the repeated-mute alert see
  it). Each removed row is broadcast as `check_in_deleted`.
- `create_check_in` refuses a blocked callsign, or any check-in from or for a
  blocked account, unless the submitter passes
  `check_net_permission(..., ["NCS", "LOGGER"])`: net control can still check
  the station in by hand. `services/net_blocks.py::blocked_on_net` is the
  one lookup.
- `DELETE /nets/{id}/blocks/{block_id}` lifts the block and the chat mute;
  the removed rows stay removed.

Blocks are per net, like `ChatNetMute`. The app offers **Remove and block**
in the delete prompt (`hooks/useDeleteCheckInPrompt.tsx`, awaited by
`checkInActions.ts::handleDeleteCheckIn`), and lists blocks with Unblock on
the Net info card. Tests: `backend/tests/test_net_blocks.py`.

## Team only nets

`Net.team_only` and `NetTemplate.team_only` (revision 0029) keep a net linked
to a team to that team. Unlike `participants_only` the server enforces it.
`services/team_nets.py` holds the rule:

- In the team is a linked membership at a teammate stage
  (`teams/access.py::teammate_team_ids`). `permissions.runs_net` is everyone
  running the net, who always see it and take part: managers, any active
  `NetRole`, the schedule's staff and rotation, and `is_admin`.
- **Nets page**: `list_nets` adds `on_net_list(user)` to its query, so
  `limit` counts only nets the viewer gets. With `?template_id=` (the
  schedule's page) it is left out.
- **Traffic and own rows**: `check_traffic_nets` guards filing a form on the
  net and adding a log entry to one. `keeps_to_team` names the edits of a
  station's own row that need `may_take_part`; raising a hand and the off-net
  log ask it too.
- **Taking part**: `may_take_part` guards `create_check_in`, and sending,
  editing, reacting and image upload through `chat.py::_require_chat_open`.
  It goes by the signed-in account, never a typed callsign. The app reads the
  same answer as `NetResponse.may_take_part`; never work it out in the browser.
- **Nothing else changes.** Direct links, schedule pages, the calendar, feeds,
  emails, reports and statistics treat it as any other net. It is not a
  privacy setting: never describe it as one.
- **The switch needs a team.** `check_team_only` refuses a save that ends with
  the switch on and no team (422), so clearing the team takes turning it off
  in the same request. Moving to another team keeps it on for the new team. A
  team administrator's unlink is a 409 while it is on, and a clone by someone
  who can't keep the team link is a 403. Only deleting the team
  leaves the switch on with no team; that net is kept to the people running
  it (`is_team_only` doesn't look at the team), so a purge opens nothing.

`runs_net_filter` is `runs_net` as SQL: change them together. Tests:
`backend/tests/test_team_only_nets.py` asks every rule for every kind of viewer.

## Demo nets and deleting a net

People tried the app out with throwaway nets named "z..." (11 on production in
December 2026), which stayed in the net history and every statistic. A schedule
whose `schedule_type` is `'demo'` makes demo nets instead. The rules live in
`services/demo_nets.py`; the delete in `services/net_purge.py`.

**A demo net.** `Net.is_demo` and `Net.delete_after` (migration 107).
`is_demo` is set when the net is made from a Demo schedule
(`services/net_from_template.py::build_net_from_template`, shared by
**Create** and the scheduler) or cloned from a demo net
(`nets_export.py::clone_net`), and never changes after that. `NetResponse`
carries both columns.

- A Demo schedule is started by hand, like Ad-Hoc. `MANUAL_START_SCHEDULE_TYPES`
  is used where the code used to test for `'ad_hoc'` alone:
  `calculate_schedule_dates`, the rotation anchor, `resync_pending_duty_ncs`, and
  the scheduler's auto-create and staff-reminder loops.
- Creating one follows the same limits as any schedule (account age,
  participation, per day). They are there to stop spammers.
- A Demo schedule can become any other type (`PUT /templates/{id}`); the nets it
  already made stay demo nets and are still deleted. Another type can't become
  Demo: 400 with `DEMO_CONVERSION_REFUSED`.
- Subscribing to a Demo schedule is refused with 400 (`DEMO_SUBSCRIBE_REFUSED`).

**Listed, but not part of the club's record.** A demo net is listed, opened and
checked into like any net, and its own report and statistics page work. Every
other figure leaves it out with the filters in `demo_nets.py` (`real_nets()`,
`not_on_demo_net(column)`, `real_traffic_log_entries()`):

- global statistics (`statistics_global.py`: totals, windows, leaderboards, time
  series, traffic) and the check-in map (`statistics_geo.py`)
- a user's statistics (`statistics_user.py`: check-ins, nets participated, Nets as
  NCS, traffic handled) and both profile popups (`users.py`)
- `templates_core.py::count_nets_participated`, so a demo net never meets the
  schedule-creation participation requirement
- a schedule's statistics (`statistics_net.py::get_template_statistics`), unless
  the schedule is itself a Demo schedule
- the calendar and RSS feed (`services/schedule_occurrences.py::get_occurrences`)
- start notifications (`net_start.py`), distribution list reminders and copies
  (`distribution_list.py`, `net_closure.py::send_net_log`), and held-log
  reminders (`net_log_hold.py`). Auto-close never holds a demo net's log.

**The closing email** goes only to whoever closed the net
(`net_closure.py::closing_log_recipients`, given the closer by
`close_net_and_notify` and `schedule_net_log`'s `user_id`). Sending a held log
passes the sender. With no closer (auto-close, or Email log again to
subscribers) it goes to whoever held the log, else the net's manager. Their own
close-email settings still apply.

**When it is deleted.** `delete_after` is 24 hours after creation, then 24 hours
after the close (`close_net_and_notify`). Archiving does not stop it. The
scheduler's `_check_and_purge_demo_nets` (`ncs_reminder_service.py`) deletes:

- a demo net that isn't ACTIVE or LOBBY, once `delete_after` has passed (logged
  with reason `expired`)
- a demo net still ACTIVE or LOBBY with no check-in, chat or start for 24 hours
  (`get_last_activity_at`, else `created_at`; reason `abandoned`)
- a Demo schedule more than 24 hours old with no nets left

Someone can also delete one at once. `close_net` with `delete_demo: true` closes
the net with no email, deletes it, and answers 204 (400 on a net that isn't a
demo). `NetActions.delete_demo` (`permissions.may_delete_demo_net`) is true on a
demo net that isn't running for anyone who may close it or change its
lifecycle, and `DELETE /nets/{id}` accepts the same rule.

**Deleting a net, demo or not.** SQLite foreign keys are not enforced in this app
(nothing turns on `PRAGMA foreign_keys`), so `ondelete="CASCADE"` does nothing
and only ORM cascades removed rows. `DELETE /nets/{id}` was `db.delete(net)` until
2026-12-03 and left rows behind in every table without one. `net_purge.py` reads
what to delete from the models' foreign keys, like `account_merge.py::user_columns`:

- A foreign key with `ondelete="SET NULL"` is set to null and the row stays,
  except, for a demo net or Demo schedule only, those in `FORCE_DELETE`
  (`forms.net_id`): traffic filed on a demo net goes with it, while a net
  deleted by hand keeps its traffic.
- Every other foreign key to a deleted row deletes that row too, and so on down.
  Association rows (`net_frequencies`) go; users and frequencies never do.
- The activity log has no foreign keys, so its history stays. `purge_net` logs
  `net.deleted` with `status`, `reason` (`manual`, `closed`, `expired`,
  `abandoned`) and `demo`; the scheduler has no actor.
- After the commit it removes the net's chat images (`routers/chat.py`
  `UPLOADS_DIR/<net id>/`) and releases its logo with `release_logo`, which
  keeps a file another net or schedule still uses.
- Every purge broadcasts `net_deleted` to the net (see WebSocket).

`purge_template` does the same for a Demo schedule and every net made from it.
`DELETE /templates/{id}` does not use it: a real schedule's nets are its history.
`tests/test_demo_nets.py::test_purge_leaves_no_row_behind` builds one row in every
table with a foreign-key path to `nets` from the models themselves, purges, and
fails on any reference left to a missing row, so a new table is covered without
editing the test. Checked before shipping against a copy of beta's database
(a copy of production's): all 180 nets and 21 schedules purged with no error and
no new dangling reference.

## Check-in fields and profile values

A net turns its check-in fields on and off (`net.field_config`). Every
frontend path that builds a check-in payload passes it through
`utils/checkInFields.ts::withOnlyShownFields`, and callsign lookup fills
only shown fields. A value in a hidden field is one the NCS can't see or
clear, so it must never be sent: on 2026-09-29 a spotter number holding a
link was auto-filled into a hidden field, the spam guard rejected it, and
the form (which keeps its values after a failed save) refused every later
check-in too.

**Never type out the list of fields again.** Every form, the check-in list,
the phone list and inline edit go through
`utils/checkInFields.ts::DETAIL_FIELDS` (Spotter # through Notes;
Name and Location stay hand-placed because Site sits between them), and
the report's check-in log goes through `logColumns`. On the server, the
Export CSV, the closing email's table and CSV, and the ICS-309 email's
check-in CSV go through `services/check_in_columns.py`
(`net_log_fields`, `field_value`, `format_frequency`). A log shows a field
when the net turned it on and at least one check-in filled it in. Until
2026-10-29 each of these listed the fields by hand: Feedback had no box
anywhere, and the exports dropped custom fields such as FLDIGI (N1KWG's
net). The Export CSV keeps fixed built-in column names because the CSV
import matches on them; only custom-field columns and Frequency vary.

Profile values that get copied into check-ins are checked when the profile
is saved (`schemas.py::UserUpdate`): Name and Location reject a link or
email, and a spotter number must pass `utils.py::normalize_spotter_number`
(letters, digits, hyphens, spaces, up to 20; no per-state format, because
each NWS office assigns its own). The spotter rule sits on the Create/Update
schemas only, never on `CheckInBase`/`ContactBase`, because their Response
subclasses would then fail to read stored rows that predate the rule.

Admin field locks are one JSON list, `User.locked_fields`, drawn from
`models.py::LOCKABLE_USER_FIELDS` (migration 079 replaced the three
`*_locked` booleans). `update_my_profile` refuses a *change* to a locked
field, comparing through `_profile_value` so the Profile form's
whole-object resubmission of an unchanged value never trips it. A new
self-editable profile field should be added to `LOCKABLE_USER_FIELDS`, the
Edit User dialog, and `_LOCKED_FIELD_LABELS` together.

## UI Design Reference

Before adding any new UI element, read **[docs/DESIGN.md](DESIGN.md)**. It covers:
- Floating Action Button sizing and positioning rules
- Tab scrollability and swipe-to-switch pattern
- Icon color conventions for toolbar buttons
- Card action buttons (`CardActionButton`, management/standard row split,
  severity ordering, and the required `disableSpacing` on `CardActions`)
- Mobile touch targets and responsive breakpoints
- Net View toolbar row structure

---

## Starting the App

```bash
# Full stack — Linux/macOS
./run.sh                 # Interactive (prompts for update check)
./run.sh --service       # Systemd / headless mode
./start.sh               # What the installers and ectlogger.service still use

# Full stack — Windows
.\start.ps1

# Backend only
cd backend && source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Frontend only
cd frontend && npm run dev
```

**URLs**: Frontend :3000 | Backend :8000 | API Docs :8000/docs

---

## Running the Test Suite

Run these checks before every commit (CI enforces the same steps on push to main).

**Backend (pytest):**

```bash
cd backend
pip install -r requirements.txt -r requirements-test.txt  # first time only
pytest
```

**Frontend (typecheck + lint + build):**

```bash
cd frontend
npm run typecheck   # tsc --noEmit
npm run lint        # ESLint — must exit 0 (warnings are OK, errors are not)
npm run build       # vite build — confirms the bundle compiles
npx vitest run      # unit tests (utils, hooks, checkInActions); CI does not run these yet
```

CI runs both jobs on every push via `.github/workflows/ci.yml`.

### Frontend toolchain

Upgraded 2026-12-01 to clear `npm audit` (jsPDF advisories, GitHub #17): Vite 8,
`@vitejs/plugin-react` 6, Vitest 5, jsPDF 4, React Router 7.

- **Node 22.12 or later.** Vitest 5 needs `^22.12 || ^24 || >=26`; Vite 8 and
  plugin-react 6 need 20.19+ or 22.12+. Beta runs Node 26, and production's
  frontend is built on beta, so production's own Node version does not matter.
- **Vite 8 bundles with Rolldown and minifies with Oxc**, not esbuild/Rollup. The
  config keeps `build.reportCompressedSize: false` and the `write-version-file`
  plugin, both unchanged. A build took about 5 s instead of about 35 s on beta's
  host, with peak memory down from about 1.6 GB to 1.1 GB.
- **MUI 9** (2026-12-26, from 5). `react-is` is pinned to 18 in `package.json` `overrides`
  until React itself moves to 19 (MUI's own advice for React 18). Things that fail with no error:
  - `Typography` ignores a dotted color (`warning.main`, `text.secondary`). Use `warning`,
    `textSecondary` or `sx`. A lint rule catches a literal one.
  - `inputProps`, `InputProps` and `InputLabelProps` are gone from `TextField`: use `slotProps`
    (`htmlInput`, `input`, `inputLabel`). The typecheck misses them inside an object that is
    spread in. A component that sets `slotProps` itself must spread its caller's first.
  - `Autocomplete`'s `renderInput` params carry `slotProps`: spread `params.slotProps`, and
    `params.slotProps.htmlInput` when adding to it.
  - Icons have no `data-testid`, and joined class names such as `MuiChip-outlinedPrimary` are two
    classes now. Figure requests find a button by its label.
  MUI 9 supports Safari 17, Chrome 117 and Firefox 121 or later. The newest feature found in its
  code is `color-mix` (Safari 16.2), so 16.6 should still work; not tested there.
- **One Vite process per project.** Since Vite 8.4, a second `vite preview` (or
  `vite`, or `vite build`) for the same checkout and mode exits with "Found another
  Vite preview process for this project". Beta's service already runs `vite preview`
  from `/home/bradb/ectlogger/frontend`, so a second preview from that checkout (a
  test port, the docs screenshot frontend) needs `--bypass-lock`. A `vite build`
  while the preview runs is a different command and is not blocked.
- **Default browser target** is now Chrome/Edge 111, Firefox 114, Safari 16.4 (was
  Chrome 87, Safari 14). None of the 305 activity-log entries with a browser from the 120 days
  before the upgrade (beta's copy of production) came from an older one.
- **npm 12 blocks install scripts** unless allowed. `npm ci` warns that core-js's
  postinstall was blocked; that script only prints a donation banner.
- **React Router 7** is installed as `react-router-dom@7` (it re-exports
  `react-router`). No code changes: the app uses `<BrowserRouter>` with no splat
  routes and no `React.lazy`, so none of the v6 future flags needed code changes.

---

## Adding API Endpoints

1. Define Pydantic schemas in `schemas.py` with `Field()` validation
2. Add route in `routers/*.py` with `Depends(get_current_user)` and `Depends(get_db)`
3. Add client method in `frontend/src/services/api.ts`

Pattern for async DB queries (always eager-load to avoid lazy-load errors):
```python
result = await db.execute(
    select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
)
net = result.scalar_one_or_none()
```

Permission check helper:
```python
if not await check_net_permission(db, net, user, required_roles=["NCS", "LOGGER"]):
    raise HTTPException(status_code=403, detail="Permission denied")
```

**Repeatable query params (`status=a&status=b`).** A route can accept a list via
`status: Optional[List[NetStatus]] = Query(None)` — FastAPI parses both a single value and
repeated keys into a list, so existing single-status callers keep working unchanged. The catch
is on the frontend: axios's default array serialization (v1.x) turns `params: { status: ['a',
'b'] }` into `status[]=a&status[]=b`, which FastAPI does *not* bind to `List[...]` (it needs
bare repeated `status=a&status=b`). Build a `URLSearchParams` and `.append()` each value instead
of passing a plain array — axios passes a `URLSearchParams` instance through untouched. See
`netApi.listArchived` in `services/api.ts` (fetches both `archived` and `cancelled` nets this
way) and `list_nets` in `routers/nets_core.py`.

**Guest-readable net data.** A net's view and report pages are intentionally usable with no
account (see `docs/net-managers/reports-and-exports.md`, "This page needs no sign-in to view"), so
a GET that feeds either page should use `Depends(get_current_user_optional)` (`current_user:
Optional[User]`), not `Depends(get_current_user)`, unless the data is genuinely staff-only. When
a response includes free text a user typed (a check-in field, a chat message, an assembled
ICS-309 log entry), pass it through `redact_contact_info` (`app/utils.py`) whenever
`current_user is None` — it strips anything that looks like an email or phone number. A
callsign and licensee name are not redacted; both are already public via the FCC ULS. The
frontend's axios response interceptor (`services/api.ts`) only logs a user out on a 401 if a
token was actually being sent — a guest hitting a login-required resource should fail that one
request quietly, not get bounced off a page they're allowed to be on.

**401 means "you are not signed in", and nothing else.** That interceptor signs out any
user whose request carried a token and got a 401, so a signed-in endpoint must never answer
401 for a wrong current password or two-factor code: answer 403 with a message the screen
can show. Until 2026-11-15 Set password, two-factor setup/replace/disable, email change and
backup addresses all answered 401, and a typo signed the user out.
`tests/test_no_signed_in_401.py` fails on any 401 in a router outside the two sign-in
endpoints.

---

## Net toolbar preference

Alembic revision `0057` adds nullable `users.net_toolbar`. Null means the
account has never switched and gets the grouped bar. The self-profile update
`PUT /users/me` accepts `grouped` or `earlier` and rejects an explicit null.
`OwnUserResponse` includes the choice for self reads, self updates and sign-in.
Other user responses omit it. Account merges keep the surviving account's
choice. Guest choices stay in the browser.

The Users tab reads `GET /users/net-toolbar-counts` with the existing admin
guard. It returns `earlier`, `grouped` and `never_switched` totals for active
accounts with `last_active` within 90 days. The count request and preference
save use the background request header to leave `last_active` alone.

## Admin mode

An admin acts as a regular user until they enter a two-factor code, for one
browser session, and admin mode closes after 15 minutes with no request they
made themselves (Brad, 2026-11-15; design in
`docs/concepts/SIGN-IN-PROVIDERS-AND-ADMIN-MODE.md`).

- **`permissions.is_admin(user)` is the only check** for what someone may do.
  It needs the admin role and admin mode open. `get_current_user` (and
  `get_current_user_optional`) call `admin_mode.load_admin_mode` once per
  request, which records the answer on the user object; a `User` loaded any
  other way reads as not in admin mode. Never compare a user's `role` to
  `UserRole.ADMIN` to grant something: `tests/test_admin_mode.py` scans
  `backend/app` and fails on one. A check on the account's role itself (sign-in
  rules, who gets the `X-Admin-Mode-Closes-At` header) carries an
  `# admin-mode-ok: why` comment. Queries on the `User.role` column (which
  admins to email) are not affected.
- **Per browser session.** Every token carries a random `sid`
  (`auth.create_access_token`); rolling renewal keeps it. `AdminSession`
  (migration 103) holds one row per opening, keyed by `(user_id, sid)`.
  `POST /auth/admin-mode` checks the code (TOTP or backup) and gives a token
  without a `sid` a new one, returning it as `access_token`.
  `DELETE /auth/admin-mode` is Lock admin.
- **What keeps it open:** any request without `X-Background-Request: 1`, the
  same rule as `last_active`. A poll from a tab left open must not.
- **Refusals.** `get_admin_user` answers 403 `ADMIN_MODE_REQUIRED_DETAIL`;
  `services/api.ts` opens the code prompt (`AdminModeDialog.tsx`) and retries
  the request once. The two copies of that text, and of the 15 minutes, are
  checked against each other by `test_frontend_copies_match_the_server`.
- **In the app**, `AuthContext` gives `user.role` as `'admin'` only while admin
  mode is open, so every role check follows it; `isActualAdmin` is the
  account's role. It reads the closing time from the `X-Admin-Mode-Closes-At`
  header on each response, and at that time asks `/users/me` as a background
  request, so asking doesn't keep it open.
- **Tests.** `conftest.py` treats admins as already in admin mode, so tests
  about admin powers don't each open it; `tests/test_admin_mode.py` opts out
  with `@pytest.mark.real_admin_mode`. A test that calls a permission function
  with an admin it loaded itself wraps it in `in_admin_mode(user)`.
- **Docs screenshots** switch the demo admin to admin mode in
  `capture.mjs::tokenFor`.

## Sign in with Google, Microsoft and other OpenID Connect providers

Admins set providers up in **Admin → Security** (`components/admin/SignInProvidersSection.tsx`,
`/api/admin/sign-in-providers`, admin mode). Nothing is configured in `.env`. Code:
`routers/sign_in_providers.py` (routes), `services/sign_in_providers.py` (rules),
`models.py` `SignInProvider`, `UserIdentity`, `ProviderSignInCode` (migration 104).
Design and the decisions behind it: `docs/concepts/SIGN-IN-PROVIDERS-AND-ADMIN-MODE.md`.

**The flow.** The sign-in page's button (`components/SignInProviderButtons.tsx`) is a
full page load to `/api/auth/providers/<slug>/start`, which redirects to the provider.
The provider sends the browser to `.../<slug>/callback`, which finds the account and
redirects to the app's `/auth/provider?code=...` (`pages/ProviderSignIn.tsx`). The app
trades that code at `POST /auth/providers/exchange` for the usual token. **The token is
never put in a URL**: the code is single-use, good for two minutes, and stored only as a
hash. Where to return after sign-in is kept in the browser's `sessionStorage`
(`utils/signInProviders.ts`), never on the server.

**Which account a sign-in reaches** (`resolve_account`): the linked `UserIdentity`, else
the account whose primary or backup address matches a **verified** address, else a new
account through `routers/auth.py::get_or_create_user` (the first-magic-link path, keyed
`oauth_provider="email"` so a later magic link finds it), else nothing. Rules that must
not regress:

- **Never reach or create an account from an unverified address.** Google:
  `email_verified`. Microsoft: `xms_edov`, never `email_verified`, and the subject is
  `tid:oid`, never the email (an organization's admin can put any address on an
  account). Flags arrive as `true`, `1`, `"1"` or `"true"`.
- **`UserIdentity` is separate from `User.oauth_provider`/`oauth_id`**, which hold the
  magic-link address and are unique; reusing them would break the next magic link.
- **Linking from Profile** (`POST /auth/providers/<slug>/link`) returns a start address
  carrying a ten-minute single-use code, because the start address is a page load that
  can't see the user's token. The callback then links whatever address the provider
  holds, and refuses a provider account already linked to someone else.

**Authlib gotchas** (first read in 1.6.5's source; rechecked against 1.9.10, the floor in `requirements.txt`, on 2026-12-01):

- `parse_id_token` compares `iss` to the discovery document's `issuer` word for word
  unless `claims_options` is passed. Microsoft's multi-tenant issuer is a template
  (`https://login.microsoftonline.com/{tenantid}/v2.0`), so every real Microsoft token
  would fail. The callback always passes `issuer_claims_options`, which fills in
  `{tenantid}` from the token's `tid`. Passing `claims_options` drops Authlib's own
  `iss` check, so pass it for every provider, never only Microsoft.
- `authorize_access_token` verifies the ID token only when the saved state has a nonce.
  The callback refuses a sign-in whose response has no `userinfo`.
- PKCE is sent only when the client is registered with `code_challenge_method="S256"`.
- Since 1.8.0 Authlib's httpx client is built on `httpx2` and falls back to `httpx` with an
  `AuthlibDeprecationWarning` ("The httpx module is deprecated; please use httpx2") when
  `httpx2` is missing. We stay on `httpx`; the warning is harmless, and moving this app
  (`routers/feedback.py`, `routers/geocode.py`, this service) to `httpx2` is a separate change.
  Changelog: https://github.com/authlib/authlib/blob/main/docs/upgrades/changelog.rst
- Authlib keeps state, nonce and the PKCE verifier in `request.session`, so `main.py`
  adds Starlette's `SessionMiddleware`: cookie `ectlogger_signin`, path `/api/auth`, ten
  minutes, `SameSite=Lax` (the return from the provider is a cross-site page load),
  signed with a key derived from `SECRET_KEY`.

**The redirect address** is `<site>/api/auth/providers/<slug>/callback`, built by
`callback_url` from `X-Forwarded-Proto`/`X-Forwarded-Host`. uvicorn trusts forwarding
headers only from 127.0.0.1, and beta's proxy is on another host, so `request.url` alone
reads `http://`. Trusting the headers here is safe: the provider only sends people to an
address registered in its console, and the admin sees the exact address on screen.

**Two-factor.** A provider sign-in asks for no code (Brad, 2026-11-15: the provider
carries the second factor). An admin with no authenticator gets `mfa_setup_required`,
and still needs a code to open admin mode.

**Other details.**
- The client secret is encrypted with `fernet_for_purpose` and never returned; the admin
  list says only whether one is saved and readable. A provider whose secret can't be read
  (after a `SECRET_KEY` change) is left off the sign-in page.
- Removing a provider deletes its `UserIdentity` and code rows explicitly: SQLite
  doesn't enforce the `ON DELETE CASCADE`.
- `GOOGLE_`/`MICROSOFT_`/`GITHUB_CLIENT_ID`/`_SECRET` stay in `config.py`, ignored:
  pydantic-settings refuses unknown `.env` keys (`extra='forbid'`), and most installs
  still carry `.env.example`'s placeholders. `main.py` warns at startup when one holds a
  real value.
- No route here answers 401: a refused exchange is 400, a locked account 403 (`tests/test_no_signed_in_401.py`).

Tests: `backend/tests/test_sign_in_providers.py`, `frontend/src/utils/signInProviders.test.ts`.
How a real provider behaves is only shown by a real sign-in; see the design doc's open
questions.

## Activity log

`models.AuditEvent` (migration 088) is the admin-only record of who did what, from
where: Admin > Activity, served by `routers/audit.py`. Write to it with
`app/audit.py::record_event`, or `record_net_event` / `record_schedule_event`, which
tag the net's or schedule's id and name for you.

- **Log anything that destroys a record, changes who may do what, or touches an
  account's sign-in.** Not routine net activity: check-ins and chat are already the
  net's own record. A new endpoint in one of those categories is not done until it
  writes an event.
- **Call it before the commit that makes the change, never after.** It only adds the
  row to the session, so a refused or rolled-back change leaves no event, and a
  committed change always has one.
- **Pass `actor=None` for the scheduler** (auto-close, auto-archive); the tab shows
  "Automatic".
- **Record changes as `details={"changes": {field: [old, new]}}`**, built with
  `field_changes(obj, new_values, fields)` before applying them. It drops fields
  that didn't change, so a form that resubmits every field logs nothing on an
  unchanged save.
- **The IP address and browser come from a context variable** that
  `main.py::security_middleware` sets from `security.get_client_ip`, so no route
  needs a `Request` parameter for it.
- **Every action needs a label** in `frontend/src/utils/activityLog.ts`.
  `tests/test_activity_log_labels.py` scans the backend for `record_*event(db,
  "<action>"` and fails on any action without one.
- **Retention:** `AuditPruneService` blanks `ip`/`user_agent` after 365 days and
  deletes rows after 3 years (`AUDIT_IP_RETENTION_DAYS`, `AUDIT_RETENTION_DAYS`;
  decided 2026-10-23, CNIL deliberation 2021-122 as the reference).
- **Deleting an account calls `forget_user`**, which clears its id from every event
  and keeps the labels. SQLite gives the next new account the highest id after a
  delete, which would otherwise inherit the deleted account's history.

### Changing an account's email

Every change of `User.email` goes through
`services/account_email.py::apply_email_change`. A magic-link account is found by
`(oauth_provider, oauth_id)` before email (`routers/auth.py::get_or_create_user`),
and `oauth_id` holds the address it signed up with. Setting only `User.email` leaves
a link sent to the old address still signing in to the account. Self-service changes
(`POST /auth/email-change/request`, then `/confirm` from the link) send a 24-hour
signed token to the new address. The token carries the old address, which makes it
single-use. Both steps refuse while an admin's Email padlock is on.

### Backup sign-in addresses

An account signs in with its primary address (`User.email`, where all mail goes)
or any of up to `MAX_BACKUP_EMAILS` (3) backups in `user_emails`
(`models.UserEmail`, migration 092). Rules, all in `services/account_email.py`:

- **Find an account by address with `find_user_by_email`**, never `User.email`
  alone: magic link (`get_or_create_user`), the banned check in
  `_send_magic_link`, password login, admin invite and contact invite all use it.
  **Check an address is free with `email_in_use`**, which covers both columns. No
  database constraint spans the two tables, so these two functions are the
  constraint.
- **`oauth_id` only ever holds the primary.** `get_or_create_user` updates it
  only when the address signed in with is the primary. A backup written there
  would keep matching the `(oauth_provider, oauth_id)` lookup after it was removed.
- A backup row exists only once confirmed: the pending state is the 24-hour token
  (`create_backup_email_token`, salt `backup-email`) emailed to it, and confirming
  is idempotent. Make primary swaps the row with `User.email`
  (`make_backup_primary`), so no address is dropped.
- Request, remove and make primary need the two-factor code when enabled
  (`routers/auth.py::_require_mfa_code`, shared with email change) and honour the
  Email padlock. Each is logged (`user.backup_email_*`) and emailed to every
  address on the account (`notify_sign_in_address_change`), plus the removed one.
- Backups get security notices only: failed-sign-in alerts and password changes
  go to `account_addresses(user)`; net logs, reminders and digests stay on
  `User.email`.
- `delete_user` deletes the rows explicitly; SQLite doesn't enforce the CASCADE.

### Merging accounts

`services/account_merge.py::merge_accounts(db, source, target)` folds a second
account into an original one (Admin > Users > Merge into, `POST
/users/{target}/merge`, preview at `GET /users/{target}/merge-preview`). It does not
hard-code tables: `user_columns()` reads every foreign key to `users.id` from the
models, so a new table is merged with no change. For each column it first deletes
the source rows the target already has an equivalent of (same values on the other
columns of any unique constraint, or of a `SOFT_UNIQUE` key for the tables that
hold one row per account without a constraint), then repoints the rest. The
activity log's `actor_user_id`/`subject_user_id` and the `mentioned_user_ids` JSON
on chat messages have no foreign key and are handled by name;
`tests/test_account_merge.py` fails if any other column that looks like an account
id lacks a foreign key. The request's `choices` maps a `CHOOSABLE_FIELDS` name
to `source` or `target`; a field left out keeps the target's value, its blanks
filled from the source, and a blank is never chosen over a value. Passwords and
two-factor never move. The primary callsign not chosen goes into `callsigns`
(additional, still usable at check-in), not `previous_callsigns`. The source's
addresses become target backups (the 3-address limit applies to self-service adds
only), then the source is deleted; choosing the source's address swaps it with the
target's through `make_backup_primary` after that delete, since `User.email` is
unique. The endpoint needs a fresh admin TOTP code,
refuses a banned account and the admin's own, and logs `user.merged` with what
moved. Checked against a copy of production's database before shipping: 600
merges, no errors, no reference left behind.

`services/account_duplicates.py::find_possible_duplicates` (`GET /users/duplicates`,
the Users tab's **Possible duplicates** chip) finds the pairs to merge. Strong
matches flag a pair: same email ignoring case, an exact shared callsign
(primary/additional/previous), a callsign inside the other's email local part, or a
full name of two words or more. Weak matches only add a reason to a flagged pair:
a callsign that differs by /suffix (club station accounts such as WS1EC/HF) and a
shared `auth.signed_in` IP. The rule was set from production's accounts on
2026-10-27: first-name matches flagged 16 pairs of mostly different people, and
/suffix alone flagged the WS1EC station accounts; with the rule above it finds 5
pairs, all real. Fetched with the users list but not on its 30 s background poll.

**Deleting an account** (`services/account_delete.py::forget_account`, after
`teams/accounts.py::unlink_deleted_account`) reads the same foreign keys. A row whose
account column can't be null, or is declared `ON DELETE CASCADE`, goes; any other
column is set to null. So a new column naming an account needs a foreign key, and its
`nullable`/`ondelete` decide what a delete does. Net roles on a net that ended become
a `NetCallsignRole` (credit only), rotations are re-anchored, and a swap to the
account is deleted, because a swap with no replacement means a cancelled night.
Until 2026-12-26 the route listed tables by hand and missed net roles, staff,
rotations and admin sessions, which the next account given the id could have had.
Deleting 160 accounts from a copy of production's database left nothing behind.
Tests: `tests/test_account_delete.py`.

**Account ids can be reused, so every token that names one is dated.** `users`
has no `AUTOINCREMENT`, so SQLite gives the next new account the highest id again
once that account is deleted or merged away. A sign-in token carries only `sub`
(the id), so before 2026-10-28 a browser still signed in to the old account would
have opened the new one. `create_access_token` now adds `iat`, and
`auth.py::token_issued_to` refuses a token issued before the account's
`created_at` (to the second). Every route, the optional-auth routes and the net
WebSocket resolve the account through `dependencies.py::user_from_token_payload`,
so never look a token's `sub` up directly. A token from before `iat` is dated
from its `exp` less the session lifetime and is replaced (same expiry, with
`iat`) through `X-New-Token` on its next request. Backup-address links are
checked the same way from their signing time. The email-change link didn't
need it: it carries the address being replaced, which a different account
doesn't have. Production had no reused id when this shipped.

**Sign-in tokens are signed and checked in one place.** `auth.py::encode_jwt`
and `decode_jwt` are the only callers of joserfc (Authlib's JOSE library, which
replaced the unmaintained python-jose on 2026-12-01). Tokens are HS256 with
`SECRET_KEY`; any other `alg`, including `none`, is refused, and the
`ALGORITHM` setting is ignored. joserfc's `jwt.decode` checks only the
signature, so `decode_jwt` runs the claim checks itself
(`_AccessTokenClaims`), matching what python-jose 3.5.0 did by default: an
expired `exp` or a future `nbf` is refused with no leeway, `sub` must be a
string, and `iat` is only type-checked. `verify_token` turns any failure into
`None`, so a bad token is a 401, never a 500. `tests/test_jwt_tokens.py` keeps
tokens minted by python-jose and fails if they stop decoding, since that
would sign everybody out on deploy.

### Security alerts and IP locations

`app/security_alerts.py` emails on patterns in the activity log, with thresholds in
`AppSettings.signin_alert_*` / `mute_alert_*` (migration 089, Admin > Security).

- **`check_failed_sign_ins(db, user, mfa)`** runs after an `auth.password_failed` or
  `auth.mfa_failed` event is committed. It counts both actions for the account in
  the window and emails the owner and every admin. A two-factor failure (`mfa=True`)
  alerts on the first, since the password was right.
- **`check_mutes(db, muted)`** runs after a personal or net-wide mute is committed,
  counts *different* people, and emails admins only. Never the muted station: a
  net-wide mute is a shadow mute.
- **Throttling is an event too.** Each alert writes `alert.failed_sign_ins` /
  `alert.muted_often` for the subject, and no second alert goes out while one exists
  inside the window. No separate state table.
- **Personal mutes are logged with `private=True`**, which drops the actor, IP and
  browser (the tab shows "Another station"). The muter is stored only as
  `audit.private_actor_code(user_id)`, an HMAC of the id under `SECRET_KEY`, so
  distinct people can be counted without naming anyone (Brad, 2026-10-23). Net-wide
  mutes are staff moderation and keep their actor; `check_mutes` turns that actor
  into the same code so one person counts once across both kinds.

`app/geoip.py` gives every event a `location` ("City, Region, CC") at write time from
DB-IP's IP to City Lite `.mmdb` (CC BY 4.0, read with `maxminddb`). The lookup is
local, so no address leaves the server. Backups leave it out (`backup/archive.py::_leave_out`).
The file lives at `backend/data/geoip/`
(gitignored, `GEOIP_DB_PATH` overrides) and `AuditPruneService` refreshes it when it
is over 32 days old, unless `GEOIP_AUTO_DOWNLOAD=false`. A missing file means blank
locations, never an error. The license requires the "IP Geolocation by DB-IP" link
wherever locations are shown (`geoip.ATTRIBUTION_HTML`, and the caption under the
Activity tab). Pruning clears `location` together with `ip`.

---

## Teams pages load on demand

`pages/teams/index.ts` exports every Teams page, and `App.tsx` loads them as one
file the first time somebody opens one. They are about a quarter of the app
(264 KB of 1.28 MB compressed, 2026-12-24), and most visitors never open them.
A new Teams page goes in `index.ts` and gets a `teamsPage('Name')` line in
`App.tsx`; importing it directly puts it back in everyone's first download.

The same goes for the other pages few people open: Admin, the three statistics
pages, the net report, and ICS-205, 214 and 309 (`lazy()` lines in `App.tsx`).
The charts (recharts) come with them. jsPDF and html2canvas load with the first
PDF or image somebody saves, through `utils/loadPdfTools.ts`; eslint refuses a
direct import. With all of that the first download is 718 KB compressed instead
of 1,084 KB (2026-12-26). Net control's browser fetches the PDF libraries 10
seconds after an open net loads, so a PDF still saves if the connection drops.

A release deletes the old files, so a tab open from before it can ask for one
that is gone. `utils/reloadOnMissingFile.ts` answers Vite's `vite:preloadError`:
it reloads the page only when `version.json` says the server is on another build,
at most once a minute. The same event comes when the connection drops, and a
reload then would lose the net on the screen. A page that can't be downloaded
shows a message under the top bar, and going to another page clears it
(`ErrorBoundary` `resetKey`).

## Team binder PDFs

The binder reads adopted library files through the same download route as
the library. Handout reads carry `seen_by=teammate`. `teamBinderUploads.ts`
and `@cantoo/pdf-lib` load on demand when an export has selected PDF files.
The browser inserts the uploaded page drawings after their title sheet,
with a separate footer band inside each page's original crop and rotation.
The binder allows up to 200 uploaded pages and 50 MB of source PDF data.

The PDF import uses only the rendering content and resources of each page.
In the installed library, `PDFDocument.embedPages` passes a page leaf to
`PDFPageEmbedder.embedIntoContext`, which builds a Form XObject from its
content streams and rendering resources. The binder supplies a leaf without
annotations or actions and excludes active references from those resources.
The original document catalog and its attachments, scripts and interactive
form are outside that copy path. Tests use generated PDFs to check this path
and the fallbacks.

Library list responses identify each upload by its file ID and upload time.
The binder uses those and the adoption details for change tracking. Failed
PDFs go on the separate sheet, and the copy records the versions that fell
back. Existing Letter parts keep their digests. The `binder.paper_size`
policy defaults to Letter when a team has no setting row, and applies only
to the binder and pocket notebook.

## Reopening a closed net

`services/net_reopen.py`, `POST /nets/{id}/reopen` (`may_close_net`, revisions
`0051` and `0056`), for 24 hours after a net closes. It keeps `started_at`,
`start_notification_sent_at`, roles and check-ins, and clears `closed_at`,
`log_sent_at`, `log_revision` and the held-log columns, so a net on the air
again never counts its edits as corrections. Never reopen through `start_net`.

- `Net.log_replaces_sent_at` holds when the earlier log went out. The email
  (`net_logs.py` `replaces`), the ICS-309 and the report footer
  (`logRevision.ts::revisionFooter`) read it.
- `Net.log_emailed_digest` is a fingerprint of the closing log as it was emailed.
  `Net.reopen_state` is JSON that keeps it until the next close, with that log's
  close and send times. `close_net_and_notify` calls `settle_reclose`, which works
  the digest out again. The same digest sends nothing and puts those times back.
  A log corrected after it was sent has no digest, so it always goes. So does one
  whose digest failed: comparing logs never stops an email.
- The digest covers what the log emails say (`NetLog.email_kwargs`, plain and
  ICS-309) and the check-in rows, so a new section is compared without being
  listed. Anything put in `email_kwargs` must read the same twice: `_settled`
  sorts lists and sets, so the order rows come back in is never a change.
- `Net.close_recorded_at` is the moment of closing. `closed_at` is the net's
  end, which can be edited, so the 24 hours count from `close_recorded_at`
  (`reopen_until` in the API). It also names that one closing:
  `schedule_net_log(closing=...)` carries it, and an email waiting for an earlier
  closing is dropped.
- `services/net_claim.py::claim_net` is the first write of every change to a net's
  status (start, go live, close, reopen, delete, cancel, restore, archive, and the
  scheduler's own), and of send log, a group resend, an edited end time, long-stay
  answers and a CSV import that ends a net. It is one conditional UPDATE on the
  status, `close_recorded_at` and `reopened_at` that were read. The first of two
  requests goes on, and holds the others off until it commits; the second gets a
  409 (`claim_or_409`). Read what the change depends on after it, with
  `reload_net`. A new action that changes a net's status starts the same way.
- The scheduler decides again under the claim: auto-close and the demo sweep both
  recheck the net's last activity, since somebody may have used it meanwhile.
- A check-in edit takes the net with `lock_sent_log`, then reads the row again
  with `reread_check_in`, so two edits to one station both stay.
- `net_closure.py::archive_earlier_nets` files a schedule's closed nets when its
  next one is made, by hand or by the scheduler. A held log keeps its net closed.
- `Net.log_emailed_at` is when the closing's log started going out. `_take_net_log`
  sets it and reads the whole log in one transaction, committed before the first
  email, so nothing from a later closing gets in and a log that couldn't be read
  doesn't count as sent; it is tried again after 5 and 30 seconds. A check-in
  correction clears `log_emailed_digest`. `log_sent_at` is stamped just before, as the wait
  below ends. A net reopened between the two reached nobody, so its next close always sends.

### Undo: the wait before the log goes out

`services/net_log_due.py`, revision `0066`. A close sets `Net.log_due_at`
`CLOSE_LOG_WAIT` (5 minutes) ahead instead of emailing the log.

- The log goes out once, by whichever is first: `LogDueService` (its own loop,
  every 15 seconds, on the primary process), `POST /nets/{id}/send-log`, or
  archiving the net. Each calls `release_due_log`, a conditional UPDATE, then
  `email_released_log`. A new way to send it does the same.
- Undo is `POST /nets/{id}/reopen` with `{"undo": true}`, refused with 409 once
  the log has gone. It is logged as `net.close_undone`, not `net.reopened`, so
  it isn't one of the five reopenings a day.
- `log_sent_at` stays empty in the wait, so a correction isn't numbered. Anything
  that reads it as "the net has closed" is wrong for those minutes.
- It is not a held log. The report isn't a draft, chat keeps its grace window and
  the net can be archived. Never set `log_held_since` for it.
- The question about long stays goes with the log: a net is asked once, and an
  undone close must not use that up.
- `Net.log_due_user_id` is who closed it: a demo net's log goes to them alone.
- No wait: a held log, a CSV backfill (`closed_at`), a reclose with nothing
  changed, Email log again. Tests set the wait to zero in `conftest.py`;
  `test_net_log_due.py` puts it back.
- `PUT /nets/{id}` refuses a changed `status`, an empty end on a net that has
  ended, and an end on one that is running.
- `release_held_log` ends a hold for both the Send log button and the scheduler,
  and says when the net was reopened or its log sent meanwhile.
- `DELETE /nets/{id}?expected_status=` answers 409 when the net no longer has the
  status the person was shown. Without it, a running net that was reopened is
  refused; other running nets can still be deleted from the Nets page.
- Corrections to the replaced log get a negative `CheckInRevision.revision`.
  Every read of that table for a log filters `revision > 0`.
- The system chat message counts as activity, which restarts auto-close.

Tests: `backend/tests/test_net_reopen.py`, `test_net_overlap.py` (two requests at once, on separate sessions), `frontend/src/utils/netLog.test.ts`.

## Corrections after the log is sent

`Net.log_sent_at` and `Net.log_revision` mark the first sent copy as revision
1. Migration 109 backfills closed and archived nets without held logs. Edits
while a log is open or held remain live data. After sending,
`services/log_corrections.py` compares the document fields, atomically
increments the net's revision once per request, and stores before and after
snapshots for each affected check-in. A deletion retains its before snapshot;
`check_in_id` deliberately has no foreign key to the deleted row.
Checkout siblings and coverage-site removals share one revision per request.
A frequency merge records one revision in each affected sent net.

The check-in list accepts `revision` and includes correction, deletion and
revision-1 values. Reconstructed values go through the same guest redaction
as current values. `GET /nets/{id}/revisions` returns the revision dates,
actor callsigns, actions and field names, never raw snapshots. CSV export
keeps its importable body and appends `-revN` to a sent log's filename.

## Long stays nobody ended

`services/long_stays.py` finds check-ins of more than `LONG_STAY` (12 hours,
this project's choice) whose end nobody stated, and asks net control about
them when the net closes. `load_row_states(db, net)` gives each row's state for
any other feature that adds up hours:

| State | Meaning |
|---|---|
| `stated` | The row has its own check-out. Trusted at any length |
| `assumed` | Never checked out, or a check-out copied from another row of the callsign |
| `confirmed` | Net control answered: `CheckIn.stay_confirmed_at`, `stay_confirmed_by_id` |

- **A copied check-out is worked out, not stored.** It is a copy when a later
  row of the callsign has the same time, or was checked in within 5 seconds of
  it (a move). NetView's **Check out** button acts on the station's *oldest*
  open row and `update_check_in` copies it to the newer ones, so a flag set on
  the row that was clicked would trust Saturday's row over Sunday's.
  A copy is still trusted when the station's check-ins between the two rows are
  never 6 hours apart: a long shift with rechecks and one check-out is one visit.
- A person's rows are split into visits at a check-out of their own or 6 quiet
  hours (`QUIET_GAP`, also this project's choice). That affects grouping and
  the suggested time.
- **An ordinary net pays one small query at close** (`_could_have_long_stay`).
  `test_ordinary_close_is_byte_identical` holds its emails and exports to the
  same bytes. Keep both.
- `settle_at_close` saves answers sent with `POST /nets/{id}/close`
  (`long_stays`, `ended_at`) before the log is built. `GET` and
  `POST /nets/{id}/long-stays` list and save on any closed or archived net
  (`may_confirm_stays`; moving the end also needs `may_edit_net`). One request
  is one log correction and never emails the log.
- `ask_about_long_stays(db, nets)` is the only sender. It takes one or several
  nets, claims `Net.long_stays_asked_at` on each so nobody is asked twice, and
  sends each person one email covering all of theirs. Nets closed before this
  shipped and imported logs keep it null: no email and no "Not confirmed" mark.
- An earlier end (`ended_at`, Edit Net's **Save times**, an import that
  corrects the times) moves later check-outs back to it
  (`move_check_outs_to_end`).
- Setting a station back on the air clears its answer, so it is asked about
  again. The columns are revision `0004_long_stays`.

## Section calendar

`services/section_calendar.py` reads current active links and builds one set of
entries for the page, its month download, and the public subscription window.
It reads materialized planned dates without rolling the series. The optional
public team scope in `services/schedule_occurrences.py` keeps a hidden net's
slot occupied so it cannot reappear as a projection. The personal calendar
feed shares the iCalendar writer.

The feed uses [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545.html) sections
3.1, 3.3.5, 3.3.11, 3.6.1 and 3.8 for folding, UTC timestamps, text escaping
and events. [RFC 7986](https://www.rfc-editor.org/rfc/rfc7986.html) sections
5.3 and 5.7 cover opaque UIDs and the refresh hint. The public token is hashed
for lookup with an encrypted copy for display. The feed records when it was
last fetched, rejects tokens issued before the team was created, and is removed
when the team is deleted. Revision `0055_section_calendar` adds the feed
table and the opt-in flags.

## Database Migrations

Since 2026-12-06 the schema is changed by **Alembic** revisions in
`backend/alembic/versions/`. The numbered scripts in `backend/migrations/` stop
at 111 and stay only for databases older than that. Revision `0001` stands for
a database that has had all of them; `alembic/baseline_schema.sql` is
production's schema at that point, byte-identical to beta's.

### Changing the schema

1. Change `backend/app/models.py`.
2. Write the revision against a copy of a current database, never a real one:

   ```bash
   cd backend
   cp /home/bradb/ectlogger/backend/ectlogger.db /tmp/schema.db
   DATABASE_URL=sqlite:////tmp/schema.db venv/bin/python scripts/upgrade_db.py
   DATABASE_URL=sqlite:////tmp/schema.db venv/bin/alembic revision --autogenerate -m "add teams"
   ```

3. Read the file it wrote; autogenerate is a draft. It cannot see a rename
   (it writes a drop and an add), never moves data, and on SQLite rebuilds a
   table for most changes ("batch mode"). Two things a rebuild gets wrong, both
   found writing revision `0002`:
   - **A type change copies with `CAST`.** Changing a TEXT column holding
     `'2026-12-24 15:00:00'` to DATETIME stored `2026`. Never change the
     declared type of a column that holds data; add a column and copy instead.
   - **Inline `ON DELETE` is lost.** SQLAlchemy reads `ON DELETE` only from a
     separate `FOREIGN KEY` clause, and most of production's tables declare it
     inline, so a rebuilt table comes back without it. `0002`'s
     `_foreign_key_actions` reads `PRAGMA foreign_key_list` and puts it back;
     do the same for any table a revision rebuilds.
4. Schema only, never one instance's data: self-hosters run every revision
   (`backend/migrations/README.md`, "Migration content guidelines").
5. Run `tests/test_alembic.py`. It builds a database from the baseline, runs
   every revision and compares the result with the models, so it fails on a
   model change with no revision. `test_one_head` fails when two branches each
   added a revision on the same parent: run `venv/bin/alembic merge heads`.

### Running revisions

`backend/scripts/upgrade_db.py` brings any database up to the code:

- an empty database is built from the models and stamped at the newest
  revision;
- a database from before Alembic must have had migration 111 (it checks for
  the `calendar_feeds` table); it is stamped at `0001`, then upgraded;
- then every missing revision runs. `--check` changes nothing and exits 1
  when the database is behind.

`deploy-beta.sh` and `deploy-prod.sh` run `upgrade_db.py --check` whenever
backend files change, and on exit 1 back up the database and upgrade it before
restarting. They also install `requirements.txt` and `requirements-tested.txt` when
either changes. The first holds minimums, for anyone running their own server;
the second holds the exact versions the test suite last passed on, so beta and
production run what was tested. Its header says how to update it. A run is **not atomic** on SQLite: Python's `sqlite3` driver runs
schema changes made before the first data change outside the transaction, so
a failed revision is undone by restoring the backup.

At startup, `app.database.init_db` builds and stamps an empty database. On a
database Alembic manages it changes nothing and logs a warning when the
database is behind. On a database from before Alembic it does what it always
did (the fifth-week column patch, then `create_all`) until `upgrade_db.py`
stamps it; that branch is listed in `STALE.md`. Backups record the code's
revision (`alembic_revision` in the manifest); a restore refuses a backup from
newer code and says to run `upgrade_db.py` when the database is behind.

### What does not count as a difference on SQLite

`app/schema_compare.py` holds the rules autogenerate and the test share. On
SQLite these differences change nothing that is stored, and are left out:

- types with the same storage (Boolean as INTEGER, String as TEXT, an Enum as
  VARCHAR, DateTime as TIMESTAMP, and a DateTime in a TEXT column);
- foreign keys: SQLite enforces none here, and `purge_net` and the account
  merge read them from the models;
- `INTEGER PRIMARY KEY` reported as nullable (the rowid is never NULL).

**On PostgreSQL all three become real differences.** The cutover builds its
database from the models (an empty database is stamped at the newest
revision), so it starts correct, but the rules in `schema_compare.py` must
not be applied there, and they are not: each checks the dialect.

**New date-and-time columns use `app.types.UTCDateTime`**, not
`DateTime(timezone=True)`. It refuses a naive datetime when written, stores
UTC, and always returns an aware UTC value; SQLite hands `DateTime` back naive
whatever its `timezone` flag says. Existing columns move to it in the
UTC-Aware Datetime Hardening sweep (ROADMAP). A revision that adds one renders
it as `app.types.UTCDateTime()`; the revision template imports `app.types`.

`app.database.NAMING_CONVENTION` names indexes, foreign keys, check
constraints and primary keys the models leave unnamed. Unique constraints are
left out: production's are unnamed, and naming them would make every
`unique=True` column look missing until each table was rebuilt.

---

## AppSettings Singleton

Global settings live in a single `app_settings` row (id=1). Add new settings by:
1. Adding columns to `AppSettings` in `models.py`
2. Adding fields to `AppSettingsResponse` and `AppSettingsUpdate` in `schemas.py`
3. Updating `_build_settings_response()` and the `update_settings` handler in `routers/settings.py`
4. Writing a migration

Public settings (readable without auth) get a dedicated endpoint in `settings.py`;
admin-only settings go through the standard `GET /settings` / `PUT /settings` pair.

### Settings needed outside a request (in-process cache)

`gravatar_enabled` is read by `utils.get_avatar_url()`, which is called from
`UserResponse.from_orm()` — a **synchronous** serializer with no database session.
It therefore can't query `app_settings` at call time. The pattern used:

1. `utils.py` holds a module-level flag with `set_gravatar_enabled()` / `gravatar_is_enabled()`.
2. `main.py`'s lifespan primes it once at startup (`_load_gravatar_setting`), tolerating
   a database that predates the migration so an un-migrated instance still boots.
3. `routers/settings.py` calls the setter whenever an admin saves, so the cache
   never drifts from the stored value.

Use this only for settings genuinely needed outside request scope. It is per-process,
so a multi-process deployment updates the saving process immediately and the others on
their next restart — acceptable for a cosmetic switch, **not** acceptable for anything
security-relevant. Anything enforcing permissions must be read from the database inside
the request.

### Callsign lookup (HamDB.org)

`GET /users/lookup/{callsign}` answers from the account, then the saved `Contact`, and only
then, for a name or location neither has, from `services/hamdb.py`. It runs only when
`AppSettings.hamdb_lookup_enabled` is on (Admin > Security, off by default).

- **Never look up a callsign nobody entered.** HamDB's terms (https://hamdb.org/terms) ban
  filling a cache in bulk. Single lookups and a 24-hour cache are fine.
- **The weekly file comes first** (`services/hamdb_file.py`, `backend/cache/hamdb/`, 125 MB).
  A lookup in it takes about a millisecond; the live site, asked only about a callsign the
  file lacks, can take over 2 seconds. The activity log's daily job reads `manifest.json`
  when the last check is a week old and downloads when the SHA-256 changed. A new file is
  checked before it replaces the old one. It is outside `backend/data/` because backups copy
  all of that folder.
- Only first name and town leave the module. The API also returns a street address and
  coordinates, which are dropped in `parse()`.
- A lookup never raises and never takes more than 2 seconds. After two failures in a
  row HamDB is left alone for a minute, and the server sends at most 30 requests a minute.
- `hamdb_fields` in the response names the fields that came from HamDB. The check-in forms
  say so in a pop-up (`checkInActions.ts::hamDbMessage`), and the About dialog credits
  HamDB.org while the lookup is on.
- Correcting a callsign in the list replaces a row's value with HamDB's only when it is
  blank or is what HamDB gave for the old callsign in the same window
  (`checkInActions.ts::runInlineLookup`).

Tests: `backend/tests/test_hamdb_lookup.py`, `checkInActions.test.ts`.

### Avatars and Gravatar

`get_avatar_url()` returns a Gravatar URL **without checking whether the image exists**.
This is deliberate and should not be "fixed" back:

- The old existence probe issued a blocking `urllib` HTTP HEAD to gravatar.com per user,
  ~150-200 ms each, on all twelve endpoints returning `UserResponse` — including
  `/users/me`, which every authenticated page load hits. 66 users measured at 6.3 s.
- Because it was synchronous inside async handlers, it stalled the event loop for every
  other request while waiting.
- It was also unnecessary. Gravatar is designed for direct client-side embedding, with
  the `d=` parameter choosing the fallback. `d=404` makes Gravatar answer 404 when a user
  has no image, and MUI's `<Avatar>` renders its children (the user's initial) on **any**
  load failure — 404, ad-blocker, offline, DNS failure, or CSP violation alike.

So the browser already does this job: in parallel, cached, always current, with no
server-side TTL to go stale. Caching the probe server-side would have reintroduced a
staleness problem that not probing avoids entirely.

**CSP warning:** the HTML document is served by Caddy with no CSP today. The CSP set in
`main.py` applies only to API responses and has no `img-src`. If a CSP is ever added to
the served frontend, it must include `img-src https://www.gravatar.com` or every avatar
silently degrades to initials.

Admins can disable Gravatar entirely (Admin → Security → Profile Photos), which stops any
Gravatar URL reaching a browser — for isolated or privacy-restricted deployments.
Uploaded photos are served locally and are unaffected.

---

## Theming

Named color themes live in `frontend/src/theme/themes.ts` — a `THEMES` record
mapping a key (e.g. `'ocean'`) to a `{ name, light, dark }` definition, each
variant a flat `{ primary, secondary, background, paper }` hex set. `App.tsx`'s
`getDesignTokens(mode, themeKey)` reads from this constant instead of
hardcoding colors; everything else (typography, component overrides) is
shared across all themes.

**Resolution hierarchy**, computed in `ThemedApp` (`App.tsx`, mounted inside
`AuthProvider` specifically so it can read `useAuth().user`):
1. `user.theme` — the authenticated user's personal pick (`PUT /users/me`).
2. else the system default, fetched once from the public `GET /settings/theme`
   endpoint (`app_settings.default_theme`, admin-editable via Admin → Branding).
3. else `DEFAULT_THEME_KEY` (`'ectlogger-blue'`) as an offline/pre-fetch fallback.

Both `user.theme` (nullable) and `app_settings.default_theme` are validated
server-side against `VALID_THEME_KEYS` in `schemas.py` — keep that tuple in
sync with `THEMES`'s keys, plus the always-valid `'custom'` key (below).

**To add a new curated theme**: add one entry to `THEMES` (pick two accent
hues from a source palette, hand-tune a light/dark background pair) and add
its key to `VALID_THEME_KEYS` in `backend/app/schemas.py`. No migration,
endpoint, or component change is needed — `ThemeSwatchPicker.tsx` (shared by
Profile → Settings and Admin → Branding) renders `THEMES` generically.

### Branding (custom theme, custom logo, default appearance)

Unlike the curated `THEMES`, per-instance branding is admin-defined data, not
code, so it lives entirely in `app_settings` (Admin → Branding tab,
`AdminBrandingTab.tsx`):

- `default_color_mode` (`'light'`/`'dark'`) — only affects a browser's very
  first visit (no `themeMode` key in `localStorage` yet, tracked via a ref
  captured before the persist-effect in `ThemedApp` can write one); once a
  visitor toggles, their own browser's choice always wins from then on.
- `custom_theme_json` — a single admin-defined theme (not per-user-created),
  stored as JSON matching `CustomTheme` in `schemas.py` (mirrors
  `ThemeDefinition`'s shape: a name plus a light and a dark palette). Injected
  at runtime as the `'custom'` key wherever `THEMES` is rendered
  (`ThemeSwatchPicker`) or resolved (`getDesignTokens` in `App.tsx`) — it is
  never added to the static `THEMES` constant itself. `'custom'` is always
  accepted by `VALID_THEME_KEYS` even before an admin has configured one;
  selecting it with nothing configured just falls back to the default theme.
- `custom_logo_url` — path to an uploaded logo, served from `LOGO_DIR`
  (`app/utils.py`, mounted at `/api/logo` in `main.py`) via
  `POST`/`DELETE /settings/logo` (admin-only, modeled directly on
  `routers/users.py`'s avatar upload: Pillow resize/EXIF-transpose for
  raster formats, a light sanity check for SVG). `AppLogo.tsx` reads it from
  `ThemeContext` and renders an `<img>` in place of the built-in SVG
  wherever the component is used, with a small neutral backing circle for
  the `variant="nav"` case so an arbitrary uploaded image stays visible
  against any active theme's primary-colored AppBar.

---

## Date & Time Handling

ECTLogger deals with two fundamentally different kinds of time, and they are stored differently **on purpose**:

**1. Concrete net instances — stored in UTC.**
`Net.scheduled_start_time` (and `started_at`, `closed_at`, etc.) are absolute instants. They are stored in UTC and rendered in each viewer's local time:

- Manual creation converts the picker value with `new Date(...).toISOString()` (`CreateNet.tsx`).
- Template-created nets convert local → UTC before storage (`routers/templates.py`).
- The frontend renders with a per-user local/UTC choice (`formatDateTime(..., user.prefer_utc)` in `Dashboard.tsx`).

This is what makes multi-timezone nets correct: the net happens at one instant, and a viewer in any zone sees it converted to their own clock.

**2. Recurring schedule templates — stored as a local-time recurrence rule + IANA zone.**
`NetTemplate.schedule_config` holds `time` (e.g. `"19:00"`), `timezone` (e.g. `"America/New_York"`), and day/week fields. This is a *rule*, not a timestamp, and it must stay in local time.

> **Why not UTC?** A recurring rule like "every Thursday at 7 PM Eastern" cannot be expressed as a fixed UTC time, because daylight saving moves it twice a year (23:00 UTC in summer, 00:00 UTC in winter). Collapsing the rule to a single UTC offset would silently shift every net by an hour across a DST boundary. Storing local-time + IANA zone and converting **each computed occurrence** to UTC is exactly how the iCalendar standard handles this (RFC 5545: `DTSTART` + `TZID` + `RRULE`).

**The rule that prevents reminder/scheduling bugs:** `calculate_schedule_dates()` (in `routers/ncs_schedule.py`) projects *naive local* datetimes from the template rule. Any consumer that compares those projections against "now" must first convert with `template_local_to_utc(template, dt)` — never compare a naive local datetime against `datetime.utcnow()`. (This was the root cause of the June 2026 early/duplicate-reminder bug.)

**NCS rotation is computed, not stored — and its anchor moves when the roster is edited.**
There is no "whose turn is next" pointer anywhere in the database. `routers/ncs_schedule.py::compute_ncs_schedule()` replays every occurrence from an anchor date forward, incrementing a counter once per occurrence, and assigns `active_members[counter % len(active_members)]`. `get_rotation_anchor_date()` picks that anchor from one of two sources:

1. `NetTemplate.rotation_anchor_date` when set — stamped by `stamp_rotation_anchor()` from every route that changes the rotation's membership or order (add member, remove member, clear all, reorder, and the rotation-move step of a template merge).
2. `NetTemplate.created_at` when it is null — the original behavior, so any template whose roster has not been edited since migration 061 computes exactly as it always did.

**Why the anchor has to move.** Both the divisor (`len(active_members)`) and the position-to-operator mapping change the moment a roster is edited, but a creation-date anchor does not. The result is a permanent phase offset between the order a manager just arranged and the order the arithmetic produces — it never self-corrects, so the only remedy was a manual per-occurrence swap, forever. Re-anchoring at the edit makes the first occurrence *after* the edit belong to position 1 and the cycle continue normally from there.

**A swap changes one date unless it says otherwise.** `NCSScheduleOverride.shifts_rotation` (revision `0005_swap_shifts`, false by default) makes the counter hold on that date, so the replacement is an extra turn: the operator they replaced takes the next date and everyone after moves down one. Never make it the default. Clubs whose operators hold a numbered week (ME Dirigo Net) would lose their weeks.

**A new order can begin on a picked date.** `NetTemplate.rotation_start_date` (revision `0006_rotation_start`) sets the anchor to that date, and `compute_anchored_ncs_schedule` runs earlier dates on `previous_rotation_members`, counted from `previous_rotation_anchor`. Every route that changes the rotation calls `begin_rotation_edit()` **before** the change and `stamp_rotation_anchor()` after it. The first saves the order only if it has already run a net, so several edits in a row keep the order that was really in use. An order with no start date computes exactly as it did before.

**A trade is two swaps that name each other** in `NCSScheduleOverride.trade_date`; undoing one undoes both.

**Two different flooring rules, deliberately.** A `created_at` anchor is floored to local midnight, so a template created after that evening's net still counts that same-day occurrence as its first. A `rotation_anchor_date` is used at its exact time, so an edit made after tonight's net already ran cannot retroactively claim that net. Anything new that mutates rotation membership or order must call `stamp_rotation_anchor()` in the same transaction, or it reintroduces the offset.

**A roster edit alone does not touch a net that already exists — `resync_pending_duty_ncs()` is what does.** `_assign_duty_ncs()` (`ncs_reminder_service.py`) stamps a `NetRole(role="NCS", auto_assigned=True)` exactly once, when a net is auto-created ~24h ahead of its scheduled time. Re-anchoring the rotation fixes every *future* computed occurrence, but a net created before the edit already has its `NetRole` committed, and nothing revisits it — reported by Joel Huntress (AA1GM) as a net launching with the pre-fix NCS still staffed. `resync_pending_duty_ncs()` (`routers/ncs_rotation.py`) closes that gap: every route that calls `stamp_rotation_anchor()` also calls this afterward, and it recomputes the duty NCS for any DRAFT/SCHEDULED net (future `scheduled_start_time`, not yet in LOBBY/ACTIVE) belonging to the template. It only ever replaces a `NetRole` that is itself `auto_assigned=True` — if a human has assigned, started, or self-checked-into that net's NCS slot (`auto_assigned=False`), the net is skipped entirely rather than overwritten or duplicated. When the resync changes who's staffed, both the outgoing and incoming operator get a "schedule correction" email (`EmailService.send_ncs_duty_correction`).

Swaps (`POST`/`DELETE .../ncs-rotation/overrides`) call it too, since 2026-10-19: a net's staff are managed only on its schedule (the net's Staff dialog and Edit Net's Net Staff tab are read-only with `NCSStaffModal.tsx::ScheduleStaffButton`), so a swap is the one way to change who runs a net that already exists. **The resync reads the rotation and swaps with their own queries, never off the template.** The calling route has usually loaded the template already, and sessions keep objects across commits (`expire_on_commit=False`), so `template.rotation_members` / `.schedule_overrides` were still the lists from before the edit: removing the on-duty member through the API left them on duty (`tests/test_ncs_duty_resync.py`). Don't "fix" this with `populate_existing` on the template query either; that resets relationships the caller still uses and raises `MissingGreenlet`.

**Reminder windows must be one-sided, not ±tolerance:** `NCSReminderService._in_reminder_window()` (`ncs_reminder_service.py`) accepts `reminder_hours - catch_up_hours <= hours_until <= reminder_hours` — never earlier than the target lead time, only late enough to survive a missed poll tick. A symmetric `abs(hours_until - reminder_hours) <= catch_up_hours` window (the pre-2026-07-31 shape) fires on the *first* tick anywhere in that range, which in practice meant "1 hour" reminders consistently went out ~90 minutes before start, verified against real production sends. Any new reminder tier should reuse this helper rather than reintroducing a symmetric window.

**Comparing against a stored net instant:** helpers that do arithmetic on `Net.scheduled_start_time` must not assume it is naive. SQLite returns naive values, PostgreSQL returns tz-aware ones, and mixing the two raises `TypeError: can't compare offset-naive and offset-aware datetimes`. Normalize both sides first — `app/net_start.py::_as_naive_utc` is the pattern (auto-lobby's fire-time math uses it).

**Current storage caveat (see ROADMAP — "UTC-aware datetime hardening"):** on SQLite, `DateTime(timezone=True)` does not actually persist an offset, so UTC instants are stored *naive by convention*. That is why several frontend call sites defensively append `'Z'` before parsing, and why backend boundary helpers return naive UTC. This convention is fragile and would break under PostgreSQL (`timestamptz` returns tz-aware values); the roadmap item tracks standardizing on tz-aware UTC end-to-end.

---

## Schedule calendar

The Schedule page's **Calendar view** (`components/scheduler/ScheduleCalendar.tsx`) reads one endpoint, `GET /api/templates/calendar?start=&end=` (`routers/templates_calendar.py`), which returns every occurrence starting in the window. The merge itself lives in `app/services/schedule_occurrences.py::get_occurrences`, shared with the RSS feed (`/feed/schedule.xml`) so the two can never disagree about which nets are on. The feed filters out cancelled and finished occurrences; the calendar keeps them.

**Two sources, and the seam is now.**

- **Real `Net` rows** cover the past and any upcoming slot the scheduler has already created (about 24 hours ahead). Each is dated by `scheduled_start_time`, else `started_at`, else `created_at`, and carries its status, check-in count, and NCS from `services/ncs_attribution.py::load_ncs_attribution` (the same single rule the net list uses, see `format_ncs_attribution`).
- **Projections** come from each active daily/weekly/monthly schedule, **only from the current moment forward**. Never project into the past: a projection on a past date asserts a net was held that may have been cancelled, and names an NCS who never served. `calculate_schedule_dates` cannot look backwards anyway; do not "enable" earlier months by backdating its start date. Past months come from real rows alone.

**A real row always beats a projection for the same slot**, matched on the scheduler's own ±5 minute window (`ncs_reminder_service._get_or_create_scheduled_net`). Using the scheduler's rule rather than a looser same-day match means the calendar never hides a slot the scheduler would go on to fill with a second net. Two real rows in one slot are both shown: that is real duplicate data, not a projection collision (production had four such pairs when this shipped, e.g. nets 84/85).

**Cancelled has three sources and all render struck through**, never omitted: a `Net` with `NetStatus.CANCELLED`, an NCS override with no replacement on a projected date, and a schedule skip date (`is_skipped`, with the skip date's label as `cancel_reason`; see "Skip dates" below).

**Cost.** `compute_anchored_ncs_schedule` replays every occurrence from the rotation anchor to the window's end, so it runs once per schedule per request for the whole window, never per occurrence. The endpoint caps the window at 62 days (a month grid is 42) and paging at one year ahead. Against beta's copy of production the slowest month took 70 ms.

**Display timezone: the viewer's browser zone, deliberately.** The endpoint returns tz-aware UTC and `utils/calendarGrid.ts` places each occurrence on the viewer's own local day, because the question the calendar answers is "am I free that evening". This matches the page's existing "Times in <zone>" label. It is the opposite of reports and the planned Assignment Board, which use the net's zone; the divergence is intended, not an inconsistency bug. `resolve_display_tz` was considered and rejected: most accounts have no `timezone` on file, so it would mean UTC for nearly everyone.

**Where an occurrence goes.** Nets of a recurring or one-time schedule go on the grid. Nets with no schedule, or whose schedule is ad-hoc or not loaded (inactive), are listed below the grid as "Ad-hoc nets" for that month, so nothing held that month is left out. The page's filter hides a schedule's nets wherever they would go. The details popover reuses the page's own `renderScheduleCard`, so its buttons carry the same permission rules as the card view.

**Naming.** Call calendar exports **iCalendar** or **Calendar Feed**. ICS means Incident Command System here (ICS-309 ships today).

**Calendar downloads.** `utils/calendarExport.ts` builds single events in UTC and recurring schedule events in the schedule's local zone. It uses the browser's `Intl` timezone data to enumerate observances from the year before export through 50 years ahead in a VTIMEZONE. Beyond that window the generated timezone does not predict further transitions; changes to timezone law after export also require a new download. A schedule download is a snapshot, not a subscription. Skip rules and cancellations are not in the schedule response and are not included. The one-hour duration is a default, not a stored net duration. Projected occurrences link to the schedule until a net exists. Google template link parameters are not documented in an official Google reference found during implementation.

### Calendar feed

Each account can have one calendar feed. Signed-in `GET /api/calendar-feed` returns
its enabled state, the link under `settings.frontend_url`, its `webcal://`
equivalent, the time this link was issued, and the time of its last successful
fetch. `POST` issues a new link and resets the
fetch time. Replacing a link invalidates the previous one in the same transaction.
`DELETE` turns the feed off. Creating, replacing, and revoking a link each write
an activity event in that transaction.

Migration 111 adds `calendar_feeds`. The public route looks up the SHA-256 hash
of a token generated by `secrets.token_urlsafe(32)`. A separate Fernet-encrypted
copy lets the owner retrieve the URL again. If the encryption key changes, the
link still works by hash and its owner can replace it to get a readable copy.
The token in `GET /api/calendar-feed/{token}.ics` is the calendar reader's only
credential. Unknown and revoked links return the same 404, and so does a link
created before its account existed: account ids are reused, so a row left by a
deleted account must never read a newer account's schedules. One limit of 120
fetches per minute per IP covers all links, set for Google's shared fetchers
rather than for guessing, which a 256-bit token rules out. Uvicorn omits token paths from
access and trace logs. The installer's Caddy configuration skips them with
`log_skip /api/calendar-feed/*`. Existing reverse proxies with access logging
need the same exclusion before the feed is exposed.

`services/ical_feed.py` asks `get_occurrences` for active schedules the owner
subscribes to, from seven days before the fetch through the next 90 days
(exclusive end). Each date gets a concrete event so it can carry its own NCS
callsign and link. Refreshing replaces the calendar, dropping cancelled and
skipped dates. Each event lasts one hour. Its UTC timestamps identify a single
instant across timezone and daylight-saving changes. The UID is
`schedule-{template_id}-{UTC start in YYYYMMDDTHHMMSSZ}@{host}` with the host
from `settings.frontend_url`. A projected slot keeps its UID when the scheduler
creates the net at that start time. Both the event URL and the link in the
description then point to the net page. The feed suggests a six-hour refresh
interval under [RFC 7986 section 5.7](https://www.rfc-editor.org/rfc/rfc7986#section-5.7).

---

## Skip dates

GitHub #25 (Ken N1KWG, schedule 11): mark dates a recurring schedule does not meet, such as holidays, and choose per schedule what that does to the NCS rotation. Net managers build their own lists; there is no built-in holiday set (users are in the US and Canada, and every country, province and club differs).

**Data (migration 108).** `ScheduleSkipDate` (`schedule_skip_dates`): `label`, `rule`, and the rule's fields. `rule` is `date` (`on_date`), `yearly` (`month`/`day`; Feb 29 lands only in leap years), `nth_weekday` (`month`/`weekday`/`nth`, `nth` 1-5 or -1 for last; a 5th a month doesn't have lands nowhere) or `weekday_before` (`month`/`day`/`weekday`: the weekday on or before that date, Canada's Victoria Day). `weekday` is Python's, 0 = Monday. Fields a rule doesn't use are stored null (`skip_dates.normalized_fields`). `NetTemplate.skip_dates` has `cascade="all, delete-orphan"` because SQLite foreign keys are off here, so the ORM is what deletes them with the schedule; a schedule merge moves them, dropping exact duplicates (`same_rule`). `NetTemplate.rotation_skip_mode` (`sit_out` default, or `wait`) and `rotation_skip_mode_since`.

**One check: `services/skip_dates.py::is_skipped_occurrence(db, template, scheduled_utc)`.** An occurrence is skipped when a skip rule lands on its **local** date (the schedule's timezone, via `template_utc_to_local`), when the rotation has a cancel for that date (an `NCSScheduleOverride` with no replacement user or callsign), or when a CANCELLED net sits in the slot (+/- 5 minutes). It replaced `NCSReminderService._is_cancelled_occurrence`, which only knew the last of the three. Every scheduler path asks it: auto-create, the NCS, staff and subscriber reminders (the staff 1-hour reminder also auto-creates), the auto-lobby, and the distribution list reminder (`distribution_list.send_due_list_reminders`, left unstamped so it still goes if the skip is removed). The rule is that nothing happens on its own on a skipped date, even for a net someone made by hand there: they open its lobby themselves. Manual **Create** (`templates_subscriptions.create_net_from_template`) is a person asking for the net and ignores skip dates, as it ignores a cancelled occurrence.

Until 2026-12-03 a rotation cancel stopped only the NCS duty reminder: the day-before auto-create, the staff 1-hour reminder (and its auto-create) and the subscriber reminder still ran, though the Staff dialog's cancel is labelled **Cancel this net**. `tests/test_skip_dates_scheduler.py` has the three tests that failed on main.

**Rotation (`routers/ncs_schedule.py::compute_ncs_schedule`).** Callers pass `skips`, a `SkipSet` from `load_skip_set(db, template)` (or `load_skip_sets` for many schedules in three queries); every caller with a session does, and a new caller must too, or a skip date shows as an ordinary date and a `wait` schedule computes the wrong operator. A rule date or cancelled net is an entry with `is_cancelled` and `is_skipped` True and `skip_label` (a cancelled net's reason, else "Net cancelled"); an override on that date stays as `override_id` so it can be removed. A rotation cancel keeps its old shape (`is_cancelled`, `is_override`, no `is_skipped`).

- `sit_out`: a skipped date advances the rotation like any date, so the operator on duty misses it. This is how a rotation cancel always worked. Checked 2026-12-03 against production's rotation data (all 9 schedules, next 6 months): every assignment identical to main; the only change was net 213 (schedule 14, cancelled for Dec 3) now showing as skipped instead of naming its operator.
- `wait`: a skipped date on or after `rotation_skip_mode_since` (converted to local) does not advance the rotation, like a 5th-week slot. Dates before it were already sit-out; recounting them would move every later operator the moment a manager switched (`test_switching_to_wait_never_moves_a_date_by_itself`). A skipped date still to come does move the operators after it, which is the point of the choice. Switching back clears `since`. The 5th-week slot is unchanged in both modes, and the rotation anchor is untouched.
- `create_schedule_override` computes the "original" operator with the other dates' overrides included: in `wait` mode an earlier cancel decides who is on duty; in `sit_out` it gives the same answer as leaving them out.
- Adding, changing or removing a skip date, or changing the mode, calls `resync_pending_duty_ncs`, since in `wait` mode it moves the duty NCS of an already-created net.

**API (`routers/templates_skip_dates.py`).** `GET /templates/{id}/skip-dates` is public, like the calendar, and returns each rule with `next_dates` (where it lands in the next 12 months, the schedule's local today on) and `skipped_net_dates` (which of those the schedule meets), plus `rotation_skip_mode` and `can_edit`. `POST`, `PUT /{skip_id}`, `DELETE /{skip_id}` and `POST /copy` (from a schedule the user can also edit, skipping exact duplicates) need `check_template_permission`, refuse a non-recurring schedule, cap a schedule at 100 rules, and return the whole list. Labels are plain text, whitespace collapsed, 100 characters. `rotation_skip_mode` is set through `PUT /templates/{id}`. Activity log actions: `schedule.skip_date_added`, `schedule.skip_date_changed`, `schedule.skip_date_removed`, `schedule.skip_dates_copied`, `schedule.rotation_skip_mode_changed`.

**Frontend.** The schedule editor's Schedule tab (`components/create-schedule/SkipDatesSection.tsx`) shows the list on a saved Daily/Weekly/Monthly schedule only, since each change saves immediately; a new schedule says to save first. Wording of a rule and the form's checks are `utils/skipDates.ts` (+ `.test.ts`). The Staff dialog's Rotation tab has the **When a date is skipped** choice (`NCSStaffRotationTab.tsx`), the Schedule tab shows **Skipped** and the label (`NCSStaffScheduleTab.tsx`), and the calendar shows `Skipped: <label>` struck through. `GET /ncs-rotation/next` (the Schedule page's "(next)" NCS) returns the first date not skipped or cancelled.

---

## Schedule home page, subscribe links, and returning after sign-in

Every schedule has a public home page at `/scheduler/<schedule id>`
(`pages/ScheduleHome.tsx`): its details and Subscribe panel, the nets from it that are
running or created and not started, upcoming dates (with the NCS when it has a rotation),
staff, and the last ten closed or archived nets. Every path is built only by
`utils/scheduleLinks.ts`. The page reads only what a guest could already read:
`GET /templates/<id>`, `GET /nets/?template_id=<id>&status=...` (an additive filter on
`nets_core.py::list_nets`), the rotation schedule and the staff list, each of which
already strips email addresses for a guest. **Create** uses `schedule.can_create_net`,
the same server rule as the schedule card's button. Each section loads independently
(`Promise.allSettled`), so one refused read never blanks the page.

`/scheduler/<id>/live` (`pages/ScheduleLiveRedirect.tsx`) is the link a club puts on its
own website: it opens the net when exactly one LOBBY or ACTIVE net from the schedule
exists, and the home page otherwise (none, or two activations at once).

The subscribe link is still `/subscribe/<schedule id>`, because links already sent out
must keep working. It redirects to `/scheduler/<id>?subscribe=1`, which outlines the
Subscribe panel (`components/scheduler/ScheduleSubscribePanel.tsx`) and scrolls to it.
The separate subscribe page was retired for the home page on 2026-11-07; subscribing is
still one click on arrival. `GET /templates/<id>` takes optional auth and returns exactly
what the public list returns: both go through `_template_response_for_viewer` in
`routers/templates_core.py`, so a guest can never see more from one than from the other.

Two rules to keep:

- **Opening the link never subscribes anyone.** Subscribing is a click on the page, by a
  signed-in user, through the existing `POST /templates/<id>/subscribe`. A link that
  subscribed on load would let a crafted URL, or a chat app's link preview, subscribe
  somebody without their say.
- **The return path stays inside the site.** A signed-out visitor goes to
  `/login?redirect=/scheduler/<id>?subscribe=1` (URL-encoded). Password sign-in navigates there directly; the
  magic-link request carries it as `redirect`, and `email/auth.py` puts it on the emailed
  link, where `VerifyMagicLink.tsx` already honoured it for net-start emails. Because it
  ends up in an email, `utils.py::safe_redirect_path` accepts only a path starting with a
  single `/` (the schema rejects anything else with a 422), and
  `frontend/src/utils/redirectPath.ts` applies the same test on the way back in. Any new
  "sign in and come back" flow should reuse this parameter instead of adding another.
- **Every way to sign-in remembers the page.** Build the address with
  `redirectPath.ts::signInPath` (or `signInPathFromHere`), never a bare `/login`. The expired-session
  redirect in `api.ts`, `PrivateRoute` and the navbar's Login all use it. Until 2026-12-24 those three
  dropped it, so scanning an activity's QR code on a phone with an old session ended on the Nets page.
  Logout is the exception: it goes to the plain page.

No web-server rule is needed: Caddy's catch-all serves `index.html` for any path that is
not one of its proxied prefixes. A social-media preview of the link is therefore the
generic site preview, not the net's own name and logo.

Tests: `backend/tests/test_subscribe_link.py`, `backend/tests/test_nets.py::test_list_nets_template_id_filter`,
`frontend/src/utils/redirectPath.test.ts`.

## Operators without an account (callsign-only entries)

A schedule's staff list (`TemplateStaff`), rotation (`NCSRotationMember`), swaps
(`NCSScheduleOverride.original_callsign`/`replacement_callsign`) and fifth-week pick
(`NetTemplate.fifth_week_callsign`) can name a callsign that has no account yet:
`user_id` is NULL and `callsign` holds the normalized callsign (migration 081, which
rebuilds the two tables because SQLite cannot drop NOT NULL in place). A guest
check-in's NCS/Logger/Relay credit lives in its own table, `NetCallsignRole`. Everything
that names a person goes through `services/callsign_people.py`; the frontend's
counterparts are `utils/staffPeople.ts` (schedule people) and `utils/stationRoles.ts`
(net roles on the check-in list).

Rules to keep:

- **A callsign-only entry grants nothing.** Permission checks compare `user_id` with the
  signed-in account, and NULL never equals an id. The trap is the other direction:
  SQLAlchemy turns `col == None` into `IS NULL`, which matches *every* callsign-only row,
  so `permissions.py::is_active_template_staff` returns False for a None user id before
  querying. Never compare one of these columns to a value that can be None.
- **`NetCallsignRole` is never mixed into `GET /nets/{id}/roles`.** That list is what the
  frontend and about 160 backend call sites use to decide what someone may do. Callsign
  roles have their own endpoints (`/nets/{id}/callsign-roles`) and are merged only for
  display (`stationRoles.ts::mergeStationRoles`) and attribution
  (`services/ncs_attribution.py`, the one place that answers "who was NCS").
- **Never match two people on `user_id` alone**, on either side. Two callsign-only rows
  both have `user_id: null`. Use `samePerson` / `personKey` (`staffPeople.ts`) or
  `roleMatchesCheckIn` (`stationRoles.ts`).
- **Who has an account is for signed-in viewers.** The staff, rotation and schedule
  reads are public; for a guest `has_account` / `fifth_week_has_account` are always
  true and `invited` / `account_available` false, and the Staff dialog hides the
  chips. `user_id` is still null on those rows, so this is presentation, not a secret.
  `invited`, `account_available` and `available_account_name`/`_email` (masked) go
  only to team managers (`can_manage_schedule_team`), who are the ones who act on them.
- **Schedule entries match primary callsigns only**
  (`callsign_people.py::find_account_by_primary_callsign`), never extra or GMRS
  callsigns: those aren't unique and anyone can type one, so matching them let a
  stranger list a real operator's callsign as an extra and be resolved as staff on
  add, offered for Link, or linked by a typo fix. Check-ins still link on any callsign
  (`find_user_by_callsign`), but their credit roles are promoted only onto a primary.
- **A typed callsign proves nothing, so taking over is per schedule and gated.**
  `claim_callsign_placeholders` runs on sign-up (`auth.py::get_or_create_user`,
  `contacts.py` invite, admin create) and when an account's *primary* callsign actually
  changes (`PUT /users/me`, admin update); extra and GMRS callsigns are never matched.
  For each schedule naming the callsign, the entries are taken over only if the account
  signed in with the address *that schedule* invited it at (`TeamInvite`, latest per
  schedule and callsign), or a manager links it (`PATCH .../staff/{id}` with
  `link: true`). Otherwise a `held` `CallsignClaim` is written once (which is also what
  stops the manager being emailed again) and the row reports `account_available`.
  Before 2026-10-19 any profile edit took the entries over, which made a stranger
  schedule staff, and so able to make themselves co-manager, in one step.
- **Trust-level team changes need a manager.** Linking (including a typo fix onto an
  account's callsign), sending invites and changing co-manager go through
  `permissions.py::can_manage_schedule_team` (admin, schedule manager, active
  co-manager); plain staff pass `check_template_permission` for everything else.
- **Reversible.** A `linked` claim's `rows` JSON lists every row converted, so
  `revert_callsign_claim` replays it backwards and clears co-manager; callers then run
  `resync_pending_duty_ncs` so duty roles assigned in the window go back to the
  callsign. Ban and delete revert all of an account's claims, and ban moves the primary
  callsign to `User.banned_callsign` (it is unique) so the real operator can set it;
  unban restores it only if still free. A reverted claim is never
  re-taken automatically by that account; inactive accounts never claim, resolve or
  show as available.
- **Correcting a check-in's callsign onto an account** turns its credit into a real
  `NetRole` only when the editor passes `can_manage_net_roles`; otherwise the credit is
  dropped. A callsign role can only be given to a callsign checked in to that net.
- Invitations are one `TeamInvite` row per send: `INVITES_PER_DAY` (25) per inviter and
  `INVITES_PER_ADDRESS_PER_DAY` (3) per mailbox (`name+tag@` counts as `name@`), both
  checked before the entry is added. An invite is used up (`used_at`) once its
  entries are linked, so it never vouches for a later account at the same address
  (an admin deleting the first one, say). Deleting an account also deletes its
  `CallsignClaim` rows: SQLite reuses the id. Public responses never carry an email
  address or `invited`.

Tests: `backend/tests/test_callsign_placeholders.py`, `frontend/src/utils/staffPeople.test.ts`,
`frontend/src/utils/stationRoles.test.ts`, `frontend/src/components/netview/checkInSort.test.ts`.

## Training sessions

Help > Training (`frontend/src/components/TrainingDialog.tsx`) lists the live training
sessions an admin has posted. Documented for admins in `docs/admins/training-sessions.md`.

- **Table:** `training_sessions` (`models.TrainingSession`, migration 095): title,
  `starts_at`, optional `ends_at`, location, `online_url`, Markdown `details`, and
  `created_by_id` (a foreign key to users, `SET NULL`, so account merge picks it up).
  Times are naive UTC like every other stored instant; the schema turns the app's
  `...Z` string into naive UTC, the dialog turns it back into the viewer's clock.
- **Reads:** `GET /training/sessions` is open to guests (`get_current_user_optional`).
  A session is listed until `ends_at` passes, or until two hours after `starts_at` when
  it has no end (`OPEN_ENDED_SESSION_HOURS`), soonest first. Nothing is stored about
  "over": the filter runs on every read, so there is no cleanup job for sessions.
- **The online link is withheld from guests.** A signed-out response has
  `online_url: null` and `has_online_link: true`, so the dialog can say "Sign in to
  see the online meeting link" without a Zoom room ever being served to the open web.
  `online_url` must be an `http://` or `https://` link (schema validator), because the
  dialog renders it as a button; never relax that to other schemes.
- **Writes** (`POST`, `PUT`, `DELETE /training/sessions`) use `get_admin_user`, so they
  need the Admin role and enrolled MFA, like the rest of the admin panel. The dialog
  shows its edit controls from `user.role === 'admin'`, which follows "View as Regular
  User". A response never includes who posted a session.
- **Audit events:** `training.session_created`, `training.session_changed` (with
  `details.changes` from `field_changes`, nothing logged for an unchanged save) and
  `training.session_deleted`, labelled in `utils/activityLog.ts`.
- **The banner** (`components/TrainingBanner.tsx`, mounted in `App.tsx` under the
  update banner) announces the soonest session the viewer hasn't closed
  (`utils/trainingSessions.ts::pickBannerSession`), starting at local midnight
  `TRAINING_BANNER_LEAD_DAYS` (7) days before the session's date (`bannerStartsAt`).
  Midnight, not the session's time of day: a visitor who only comes for an evening
  net the week before would otherwise reach the site just before the banner appears
  (Brad, 2026-10-30). It shows only on the pages in
  `isTrainingBannerPage` (the top bar's main pages), never in a net or on a form. It
  reads the same list with `BACKGROUND_REQUEST_CONFIG` on load and every 30 minutes,
  so an open tab never counts as activity. Fixed purple, one shade per mode; see
  DESIGN.md "Sitewide Alert Banners".
- **Closing the banner** is saved per account: `POST /training/sessions/{id}/dismiss-banner`
  writes a `training_banner_dismissals` row (migration 096, unique per user and
  session), and the list returns `banner_dismissed` for the signed-in viewer. Brad
  asked for per-account so a closed announcement doesn't come back on another device
  (2026-10-30). The rows are deleted once their session is over or removed
  (`_prune_dismissals`, run on every dismiss, post and delete; SQLite doesn't enforce
  the CASCADE), and with the account on user delete. A guest's closes live in
  `localStorage` (`STORAGE_KEYS.TRAINING_BANNER_CLOSED`), trimmed to listed sessions.
- Tests: `backend/tests/test_training_sessions.py`, `frontend/src/utils/trainingSessions.test.ts`.

---

## Backups

Encrypted backups of the database, `backend/data/` and both `.env` files.
User-facing docs: `docs/admins/backups.md` (admin panel) and
`docs/self-hosting/backups.md` (restore, CLI, SFTP drop point).

| Piece | File |
|---|---|
| Key handling (age X25519, passphrase-wrapped) | `backend/app/backup/keys.py` |
| Build / verify / unpack one archive; `describe()` is the one check report the CLI and the admin panel show | `backend/app/backup/archive.py` |
| SECRET_KEY-derived Fernet keys, importable before any `.env` exists, so verify can test a backup's own `SECRET_KEY` against its two-factor secrets | `backend/app/derived_keys.py` |
| Retention (newest per day/week/month) | `backend/app/backup/retention.py` |
| Schedule and overdue rules (pure) | `backend/app/backup/schedule.py` |
| SFTP and S3 targets | `backend/app/backup/targets.py` |
| One run end to end, lock, alerts | `backend/app/backup/runner.py` |
| Web-service loop (overdue alert; `BACKUP_SCHEDULER=internal`) | `backend/app/backup/monitor.py` |
| Admin API | `backend/app/routers/backups.py` |
| CLI (cron, restore, setup) | `backend/scripts/backup.py` |
| Admin tab | `frontend/src/components/admin/AdminBackupsTab.tsx`, `components/admin/backups/` |

Design decisions worth keeping:

- **The web service never builds, uploads or decrypts a backup in its own
  process.** "Back up now" and "Check" start `scripts/backup.py`
  (`backup/process.py`), so cron and the admin panel share one code path and
  one `fcntl` lock (`backups/.backup.lock`). "Is one running?" is answered by
  the lock, never by a `running` row, which a killed process leaves behind.
- **Backups are encrypted to a public key; the passphrase is never stored.**
  `backup_settings.key_wrapped_identity` is the age private key wrapped with
  the passphrase (age's scrypt mode), and the same file sits beside the
  backups as `ectlogger-backup-key-<fp>.age`, so the stock `age` CLI can
  restore without ECTLogger. pyrage's passphrase mode is in-memory only,
  fine for a key and not for a backup; its recipient mode streams (measured
  flat at about 10 MB RSS for a 300 MB file). Verify therefore needs the
  passphrase typed in; it goes to the CLI on stdin, never argv.
- **The overdue alert runs in the web service, not cron**, because a missing
  cron entry is one of the failures it exists to catch.
- **SFTP host keys are pinned** (`backup_targets.trusted_host_key`); an
  untrusted or changed key refuses the connection and returns the fingerprint
  for an admin to confirm. Changing a target's host or port clears the pin.
- **An unanswered SFTP connection is tried three times, a minute apart**
  (`runner._upload_first`, only for `ConnectionFailed`), and the SSH handshake
  has its own 60-second limit. paramiko's `start_client(timeout=)` returns
  without an error when its time runs out, so check `initial_kex_done`.
- **Remote pruning is off by default** per target: a drop point the app can
  delete from is one an intruder on this server can delete from.
- The CLI's setup commands call `init_db()` (with `app.models` imported
  first, or `create_all` sees no tables) because `install.sh` runs them before
  the service has ever started. Writing that test is what found `init_db()`
  crashing on an empty SQLite database (fixed 2026-09-28,
  `tests/test_app_startup.py::test_init_db_builds_a_fresh_database`).
- Tests: `backend/tests/test_backups.py` (the stock-`age` interop test skips
  unless `age` is on `PATH`).

## Weekly dependency check

`backend/scripts/dependency_audit.py` looks for known advisories in the Python
packages the service runs and in `frontend/package-lock.json`, and emails every
active admin (the same `backup.runner.admin_emails` lookup the backup alerts
use) once a week. Admin-facing page: `docs/admins/dependency-check.md`.
Findings are never public: no issue, no page.

| Piece | File |
|---|---|
| Run both tools, parse, allowlist, subject | `backend/app/services/dependency_audit.py` |
| The email (tables only, sent through `send_email`) | `backend/app/email/dependency_audit.py` |
| CLI (cron, `--dry-run`, `--to`) | `backend/scripts/dependency_audit.py` |
| Accepted advisories | `backend/scripts/dependency_audit_accepted.json` |
| Tests, with real tool output in `tests/fixtures/dependency_audit/` | `backend/tests/test_dependency_audit.py` |

**What it does**

- **Python.** The pins come from the installed package metadata of the
  interpreter running the script (`importlib.metadata`, the data `pip freeze`
  prints, without pip, setuptools and wheel, which `pip freeze` also leaves
  out), so run it with `backend/venv/bin/python` and it audits what production
  runs. That list goes to
  `pip-audit --no-deps --disable-pip -r FILE --format json`. Per the
  [pip-audit README](https://github.com/pypa/pip-audit#readme), `--no-deps`
  needs every requirement exactly pinned, the exit code is 0 for none found
  and 1 for found, and a crash is also 1, so the script trusts the JSON and
  never the exit code. A package pip-audit cannot pin comes back with a
  `skip_reason` and is listed in the email as not checked.
- **Frontend.** `npm audit --package-lock-only --json` in `frontend/` reads
  `package-lock.json` only. npm's report has one entry per affected package;
  `via` holds the advisories on that package (objects) and the names of other
  affected packages it pulls in (strings), so only the objects are counted.
  The installed version and whether it is a build-only package come from the
  lock file. npm exits non-zero when it finds anything
  ([npm docs](https://docs.npmjs.com/cli/v10/commands/npm-audit)); an
  unreachable registry prints a JSON `error` and is treated as "could not
  run".
- **Email.** Subject `ECTLogger dependency check: all clear - Mon, Dec 7`,
  `... : N advisories - Mon, Dec 7`, or `... could not run - Mon, Dec 7`, sent
  every week. The date is the run day in America/New_York
  (`utils.format_net_date`), so the weekly emails do not thread (GitHub #19). If one half cannot run,
  the other half's findings are still in the body, the subject says "could not
  run", and the exit code is 2. Exit 3 means an email failed to send, 4 means
  there is no active admin.
- **Accepted advisories** are listed in their own table and are not counted.

**Server setup (once, as the service account, `ectlogger@app.ectlogger.us`)**

pip-audit lives in its own venv so it never becomes an app dependency:

```bash
python3 -m venv ~/ectlogger-audit-venv
~/ectlogger-audit-venv/bin/pip install pip-audit
```

Try it before scheduling, first as a dry run (prints the email, sends nothing),
then to one address:

```bash
cd ~/ectlogger/backend
venv/bin/python scripts/dependency_audit.py --dry-run
venv/bin/python scripts/dependency_audit.py --to you@example.com
```

Then `crontab -e` and add the line below. Debian's cron reads its schedule in
the server's time zone (UTC on production) and has no `CRON_TZ`, so `0 12 * * 1`
is Monday 7:00 AM Eastern standard time and 8:00 AM during daylight time.
`~/ectlogger-audit-venv/bin/pip-audit` is the default path; pass `--pip-audit`
for another. Cron's `PATH` is `/usr/bin:/bin`; if `which npm` shows anywhere
else, add `--npm /full/path/npm` to the line.

```
0 12 * * 1 cd $HOME/ectlogger/backend && venv/bin/python scripts/dependency_audit.py >> $HOME/dependency_audit.log 2>&1
```

Beta and alpha keep `EMAIL_ENABLED=false`, so a run there prints that nothing
was sent. Never enable it on beta to test this; use `--dry-run`.

**Accepting an advisory.** Add an object to
`backend/scripts/dependency_audit_accepted.json` with the advisory `id`, the
`package`, a `reason`, and the `date` (all four required, or the check reports
"could not run"). The id can be the one shown in the email or any alias of it
(a `CVE-` or `GHSA-` id); the package spelling is compared the way pip and npm
compare it. Commit it and deploy. Nothing is accepted at present: the first
two entries, python-jose `PYSEC-2026-4298` and ecdsa `PYSEC-2026-1325`, were
removed on 2026-12-01 when sign-in tokens moved to joserfc (see "Sign-in
tokens are signed and checked in one place" under "Merging accounts"). When
an accepted advisory stops being reported, the email says to delete its
entry.

## Background polling and `last_active`

Any request the app makes on a timer must be marked as a background request, and any
frequent poll should stop while the tab is hidden.

**Mark the request.** Spread `BACKGROUND_REQUEST_CONFIG` (`frontend/src/services/api.ts`)
into the axios call, which sets `X-Background-Request: 1`. The backend
(`backend/app/dependencies.py`) skips its `last_active` bookkeeping for those requests, so
that timestamp keeps meaning "this operator did something", not "this operator has a tab
open". Use it only for interval-driven calls — never for one caused by a click, a
navigation, or a form submit. The header is bookkeeping only and must never influence
authorization; `tests/test_last_active.py` pins that, along with the requirement that only
the exact value `1` counts.

**The catch-up after a WebSocket reconnect is background too.** A reconnect happens on its
own (a dropped connection, a sleeping device waking, the stale-connection watchdog), so
`useNetWebSocket.ts::resyncAfterReconnect` calls each loader with `background = true`, and
every `netResync` listener (chat, activity log, traffic panel, traffic detail, inbox badge)
does the same. The loaders take an optional `background` argument that defaults to off.
Until 2026-10-24 that refetch counted as activity: a tab left open overnight on an archived
net, on a laptop waking every ~15 minutes, kept its user showing as active and held up a
production deploy for three hours.

**Pause it while hidden.** Use `useVisibilityAwareInterval`
(`frontend/src/hooks/useVisibilityAwareInterval.ts`) instead of a bare `setInterval`. Browsers
throttle timers in hidden tabs but don't stop them, so a plain interval keeps hitting the
backend all night for nobody. The hook clears the interval when the tab is hidden and refetches
immediately on return, so what the operator sees when they come back is fresh either way.

**Never do this to the net WebSocket.** An NCS with the net in a background tab still needs
live events; only polling pauses.

Why this exists: the navbar traffic-inbox badge polls every 60s from every page, and every
authenticated request used to stamp `last_active`. One real user therefore showed as
active-within-the-minute continuously from the day they registered — a tab left open, not a
person at the keyboard — which silently defeated the pre-deploy "is anyone using prod right
now" safety check. Note the net-view "Online" indicator is unaffected either way: it comes from
live WebSocket connections (`ConnectionManager.get_online_users`), not from `last_active`.

Requests that do count save `last_active` at most once a minute per account
(`_stamp_last_active`). Every save takes SQLite's write lock and holds up all readers;
stamping each request made four people opening a team page together fail with "database
is locked" (ectteams, 2026-12-22). Never go back to a write per request. Admin mode's
idle clock is still saved every time, because it is a security timer.

## WebSocket

The net endpoint is `WS /api/ws/nets/{net_id}?token=<jwt>`.

A team's tag board (one activity) has `WS /api/ws/teams/tag-boards/{board_id}?token=<jwt>`.
It uses a separate `tag_board_manager` keyed by board ID. Each connection and
reconnect requires an active account with `may_see_tag_people`. The server
ignores client messages. A teammate who can only read the header polls
`GET /api/teams/{team_id}/tag-boards/{board_id}/header` with
`X-Background-Request: 1`. Board updates use `only_for_user_ids` so each
viewer receives their own actions and only the equipment they may see.
The net socket never receives a board update, even for a linked net.

The list of activities has `WS /api/ws/teams/tag-boards/team/{team_id}?token=<jwt>`
(`tag_list_manager`, `may_see_tag_boards`). It sends `tag_boards_changed` after
every committed change to any of the team's boards and carries nothing else, so
each viewer reads the list again as themselves. Whoever opens either socket reads again on every
`onopen`, the first included, since a change saved after the first read and
before that moment was sent to nobody. Both paths start with
`/api/ws/teams/tag-boards/` because `main.py::_omit_bearer_link` keeps that
prefix, and the token in it, out of the access log. Uvicorn logs the WebSocket
connection itself to `uvicorn.error`, where `_hide_socket_token` keeps the line
and replaces the token, for the net socket too.

**Activities.** A person reads "activity" for the meeting, drill, activation or
work session, and "tag board" for the live view inside it. In code both are a
`TeamTagBoard`; tables, routes and message types keep the older name.

- **A team may have several open** (revision 0034 dropped `uq_team_open_tag_board`,
  which allowed one). A drill and a meeting do overlap, and the index sent people
  to the wrong board. In its place, `POST /tag-boards` takes `seen_open_ids`, the
  open activities the person was shown. Under the team lock, any other open one
  refuses the start with 409 and `open_activities`, which also stops a double
  click. Don't assume one open board anywhere.
- **A person has one open tag across the team's open activities**, en route
  included. MySQL has no partial indexes and no index can span "board is open",
  so `tag_boards.new_visit` enforces it under the team lock. Every open visit is
  made there. **Never build an open `TeamMemberTag` anywhere else.** A tag left
  open on a closed board doesn't count.
- **Moving.** `_leave_elsewhere` answers 409 with `elsewhere`: the activity's name
  only when `may_see_tag_people` allows it (any member may start an activity, so
  its keeper must not learn where people are), and `reference`, an HMAC over the
  target board and that visit's id and version. The same request with
  `moving_from` set to it tags them out there and in here in one transaction. A
  reference to a visit that has since changed asks again, and `elsewhere: null`
  means they have already left. A tablet never moves anyone (`CANT_TAG`). A
  recorder who may not see them there can't send `at`: any typed time gets the
  one answer `MOVE_NOW`, or halving it would find when they arrived.
- **Voiding a visit that began as a move** (`void_tag`) puts the person back on
  the first visit in the same transaction, with a `restored` event beside the
  `out` it undoes. `_left_to_come_here` finds that `out` by its `recorded_at`,
  recorder and channel, which the two halves of a move share. Don't use the note:
  retention clears it. `GET .../tags/{id}/after-void` gives the dialog the answer
  beforehand. `restored` isn't contact, so "last heard" doesn't move.
- **`keeper` is null on an open board nobody is running** (`keepers_present`: the
  keeper is no longer a teammate, or the account is gone or inactive).
  `keeper_id` stays as it was.
- **`POST /{board_id}/guests` answers 409 with `on_roster`** when the name or
  callsign is a teammate's this recorder could tag in, until `not_on_roster` is
  sent. A name outside their picker is never mentioned.
- `teams_core._refuse_open_activities` keeps a team with an open board from being
  archived.
- **Kind.** `TeamTagBoard.kind` is null on boards from before 0034 that weren't
  meetings. `is_meeting` always agrees with it (`schemas.MEETING_KINDS`), and the
  meeting rules read `is_meeting`. `PUT /{board_id}/kind` corrects it, and crosses
  between the two sorts only while nobody is listed.
- `may_log_meeting` (**Add a past activity**, any kind) is for team administrators
  and whole-team roster managers, whatever `tag_board.who_may_open` says.
- `tag_boards.activity_url` and `utils/activities.ts::activityPath` spell the
  address, `/teams/{id}/activities/{board}`.

Tests: `backend/tests/test_teams_activities.py`, `frontend/src/utils/activities.test.ts`.
`backend/tests/test_teams_presence_gate.py` attacks all of it. Its `problems()`
replays every event and compares the result with the stored visits and the app's
answers, so **a new event kind that opens or ends a visit must be added to its
`replay()`**.

**Last heard, roll call and the overdue digest.** `teams/accountability.py`
works out last contact at read time, in a fixed number of queries per board.
It reads the linked net and never writes to it, and the net code never calls
the board, so an open board refetches every 60 s while time can change it.
Never trust `CheckIn.user_id` as proof of who checked in: it is looked up from
the typed callsign. `checked_in_by_id` is the account that made the row. A
row counts when that is the person's own account, or an account with an active
NCS or Logger role given before the row's time. `teams/tag_digest.py` runs once
a minute and emails the keeper, or the team administrators when the keeper can't
be emailed or is gone (`_recipients`); `TeamTagBoard.digest_sent_at` holds the last
send across restarts. `collect_overdue` makes the list and `deliver` sends it,
so another channel only needs a second `deliver`. Neither ever changes a tag.
Ending a roll call writes `roll_call_unanswered` for whoever is left; `POST
/{board_id}/roll-call/cancel` writes nothing about anyone and leaves answers
already given, which are real contact.
Tests: `backend/tests/test_teams_tag_board_accountability.py`.

**Expected arrival** (`TeamMemberTag.expected_in_at`, revision 0036) is when
someone en route should get there. Only `en_route` takes it:
`TeamMemberTagChange` refuses it on any other kind, null included, so arriving
can't erase it. A correction takes it only on a visit with `en_route_at`, and
one that changes nothing else is an `expected_in_changed` event.
`tag_boards.overdue` is `past_expected_out` or `past_arrival`, and
`past_arrival` applies only while the state is `en_route`, so the time stays on
the row after arrival and counts for nothing. `headers()` repeats the rule in
SQL; change both. Retention clears it with place and task (expected out stays),
and the CSV carries neither.
Tests: `backend/tests/test_teams_expected_arrival.py`.

**Exports and the sign-in sheet.** `teams/tag_exports.py` builds both from one
row per visit that was not voided. A row's ID is
`B{board}-M{membership}-{visit number}` and never changes. Each CSV download
writes a `TeamTagBoardExport` receipt, and a later one is named a re-run in its
filename and its Export number column. Contact columns follow the roster
export's rule, and the download needs `may_export_tag_board`. Cells go through
`utils_csv.spreadsheet_cell`. `teams/roster_templates.py` holds the agency
layouts (`TeamRosterTemplate`, revision 0031). Footer text is stored and
printed as given, and a layout with no source cannot be published. The PDF is
drawn in the browser (`components/teams/boards/SignInSheetPrint.tsx`). The
team's usual layout is the `tag_board.roster_template` setting. No column
mapping or report category is claimed; that is M4.
Tests: `backend/tests/test_teams_tag_exports.py`,
`frontend/src/utils/signInSheet.test.ts`.

**Meetings.** `teams/meetings.py` (revision 0032). A meeting is a
`TeamTagBoard` with `is_meeting`: its check interval starts at 0, it lends its
place to a new visit that names none, any attendee who is in may tag another
out (`attendee-out`, which takes only a version), and `everyone-out` writes one
ordinary departure per person. Each of those rules answers no on any other
board. `GET /{board_id}/code`, for any open board, returns its address and QR code from
`utils.qr_data_uri`, which two-factor setup also uses. A meeting logged
afterward is a board created closed, with `logged_at` set and the meeting's own
times in `opened_at` and `closed_at`, so it moves nobody and is never asked
about when another starts. Only that kind takes edits, voids and new people after it closes.
"I was there" (`POST /{board_id}/claims`, any closed board) is a
`TeamMemberTag` with `pending`. **Any new read of visits that counts, exports
or grants something must use `tag_boards.COUNTED`**, which leaves out voided
and pending visits. A pending visit is shown only to its author and whoever may
confirm it, and never makes its author a participant.
Tests: `backend/tests/test_teams_meetings.py`, `frontend/src/utils/meeting.test.ts`.

**Planned activities.** `teams/planned.py`, `routers/teams_planned.py` (revision
0046). A plan is a `TeamPlannedActivity`, never a `TeamTagBoard`, so hours,
reports, overdue checks and tablets can't take one for an open activity. A
person presses Start, and `start_plan` opens the board under the team lock and
sets `board_id`; a second press returns the same board.

- A repeating plan has a `TeamActivitySeries`, and lists one date at a time.
  `roll` makes the next after each write, when the list is read after a date went
  by, and before the emails below. The series keeps the clock time and the
  date it was counted from, so 7 PM stays 7 PM across a clock change and moving
  one date doesn't move the pattern. `nth` is 1 to 4, or -1 for the last one of the
  month; a 5th becomes -1. "This date and all later ones" ends the series and
  starts another.
- The QR code holds the plan's address. `detail` answers with `open_board_id` for
  any date of the series, so one printed code serves them all.
- Retention clears a plan's place with its board's. A series still repeating
  keeps its own.

**Emails about them** (`teams/planned_emails.py`, revision `0048`) go out the day
before and when a date people knew about is moved, cancelled or put back, to
teammates with a linked account (`User.notify_team_activities`, on by default).
`planned.py` writes the change on the row (`notice`, `moved_from`); a job every
five minutes sends it after ten quiet minutes, so several edits make one email
and an undone one makes none. The job also makes the next date of a series
nobody has looked at, or a quiet team would get no reminder. The agenda is never
in the email. `/auth/unsubscribe?list=team_activities` turns off these alone; a
new list goes in `routers/auth.py::EMAIL_LISTS`.

**Who's coming** (`teams/planned_answers.py`, revision `0050`). `TeamPlannedAnswer`
is one member's own answer (going, maybe, no) and the `starts_at` it was given
for. It counts only while that is still the plan's start, so moving a plan keeps
the answers and counts nobody at a time they never saw. Never read one as
attendance. Delete a plan with `drop_plan`, or its answers would turn up on a
later plan that reuses the id. `ask_answers`, off by default, adds one email 7
days before each date. A "no" for the current time skips the reminder.

Tests: `backend/tests/test_teams_planned.py`, `test_teams_planned_emails.py`, `test_teams_planned_answers.py`,
`frontend/src/utils/planned.test.ts`.

**Training on an activity** (revision `0060`, `teams/training_sessions.py`).
A date and its board carry the course references and trainer membership IDs.
The series supplies the next date's starting values. The Training page reads
the planned list, which resolves names for all dates together. Its calendar
download gets the course names from the same response. Section calendar
projections read their own fields.

Credit writes use the team lock and `may_manage_training_records` per
membership. The two unique indexes on session board, membership and course
cover catalog keys and team course IDs separately. Confirmed arrivals use
the board's counted-visit rule. A void and any training removals commit
together. The source name and date stay with the credit when a board is
removed. Past-activity import reversal clears the link explicitly because
SQLite can run without foreign key enforcement. Roster imports preserve an
exported source description without assigning a board ID.

**Notes, after-action report and files.** `teams/activity_records.py`. Every
teammate may read them (`may_read_activity_record`); who was there stays limited
as before. **The list carries only `has_notes` and `has_report`**; the text comes
with one activity. Each has its own version, and a stale save is a 409. History
says who saved, never what. The report's three parts follow the strengths, areas
for improvement and corrective actions of the After-Action Report/Improvement
Plan ([Massachusetts template](https://www.mass.gov/doc/template-after-action-report-and-improvement-plan-aarip/download),
[Missouri HSEEP template](https://sema.dps.mo.gov/docs/programs/executive/MERC/hseep-after-action-report-template.pdf)).
Files live in `data/team_activity_files` and count toward the team's storage.

**Sign-in tablets.** `teams/tag_devices.py` (revision 0033). A tablet stands in
a public room with nobody signed in, so its credential is not a session. A
pairing code (`TeamTagDeviceCode`, one per team, 45 bits, ten minutes, used
once) is traded for a 256-bit key, and both are stored only as SHA-256 hashes.
The key travels in `X-Tag-Device-Key`, which only `routers/tablet.py` reads, and
that router never looks at a sign-in token. **Never add an account route to that
file, or read that header anywhere else.** Each request loads the device again
into a `DeviceAccess`, and the `may_device_*` rules in `teams/access.py` take
nothing else.

- It reads the team's and its own name, the open meeting's name, place and QR
  code, and up to eight search results. An open board that isn't a meeting
  answers exactly as no board does. Everything it returns is public.
- **`tag_devices.served_meeting` alone decides which meeting a tablet serves.** The
  state, a search and a tag all ask it. With two meetings open the tablet serves
  the one with `on_tablets` (`POST /{board_id}/tablets`: its keeper or a team
  administrator), and until somebody chooses it serves neither and says `choose`.
  Closing the chosen meeting clears the flag. The choice is the team's, not each
  tablet's.
- A search result's id is an HMAC over the device, board, person, action and the
  person's current visit. It works for one tap and means nothing to any other route.
- A tag goes through `tag_boards.transition`, the same as a signed-in one, with
  `recorded_by_device_id` set, `recorded_by_id` null and channel `tablet`, which
  no request may send. **To name who recorded an event, use
  `tag_boards.recorder_names`**, not `recorded_by_id`.
- `accountability.py` leaves a tablet's events out of "last heard from".
- Limits: pairing 10 a minute and 50 an hour per address; search 20 a minute and
  200 an hour, tags 30 a minute, state 60 a minute, per tablet.
- A refused key or code never logs "Authentication failed": fail2ban acts on that
  line, and one revoked tablet would block the building's address.
- `App.tsx` draws `/tablet` instead of the app, outside the router and
  `AuthProvider`, with its own HTTP client (`services/tablet.ts`).

Tests: `backend/tests/test_teams_tag_devices.py`, `frontend/src/utils/tablet.test.ts`.

`ConnectionManager` in `main.py` tracks connections per net and broadcasts to every
socket on that net. Every message has the shape `type` / `data` / `timestamp`, plus a
`user_id` on relayed messages.

Messages come from two directions, which is easy to miss when tracing a bug:

**Server-originated** — a route handler calls `manager.broadcast(...)` after a database
write. These are the authoritative events:

| Type | Emitted by |
|---|---|
| `check_in` | `routers/check_ins.py::create_check_in` (client-relayed until 2026-08-30) |
| `status_change` | `routers/check_ins.py` — a station's status changed |
| `check_in_deleted` | `routers/check_ins.py` |
| `hand_raised_changed` | `routers/check_ins.py` |
| `net_started` / `net_lobby_opened` | `routers/nets_core.py` — one call site picks between them based on whether the NCS opened the lobby or went straight live. `net_lobby_opened` is also emitted by `app/net_start.py::auto_open_lobby` for a scheduler-opened lobby, where `started_by` is `null` because no human opened it. Both are handled in `hooks/useNetWebSocket.ts` |
| `net_status_change` | `routers/nets_core.py` (net closed) and `routers/nets_export.py` (net archived/unarchived) |
| `net_pause_change` | `net_pause.py` |
| `role_change` | `routers/nets_roles.py` |
| `can_hear_changed` | `routers/can_hear.py`, `routers/coverage_sites.py` — a "who can this station hear?" report, a net's coverage sites, an outside contact, or a repeater/node result was saved |
| `chat_message`, `chat_message_edited`, `chat_reaction`, `chat_image` | `routers/chat.py` — `chat_message_edited` carries the whole updated message (same shape as `chat_message`), so `Chat.tsx` replaces its copy by id instead of patching fields |
| `chat_net_mute_changed` | `routers/chat.py` — a staff member applied or lifted a net-wide chat mute (`data.active` true/false); keeps every already-open tab's mute banner/manage list live instead of only updating on next page load. Separate from `chat_message`'s own per-connection `only_for_user_ids` restriction, which is what actually keeps a net-wide-muted author's message off the wire to other viewers in the first place |
| `identity_verified_changed` | `routers/check_ins.py` — NCS/Logger confirmed or rejected a station's TOTP match on an authenticated net (`data.identity_verified` true/false); keeps every viewer's padlock icon live |
| `traffic_logged` | `routers/traffic_forms.py` — a form was filed on this net (`net_id` set); the per-net Traffic panel refetches its list and summary. Only fires when the form has a net; a standalone form has no connection group to notify |
| `traffic_log_changed` | `routers/traffic_log.py` — a chain-of-custody hop was appended to a form on this net (`net_id` set); the Traffic panel and the inbox badge refetch. Same not-fired-for-standalone-forms rule as `traffic_logged` |
| `off_net_log_changed` | `routers/off_net_log.py` — an off-net log entry was added, changed, reviewed or deleted. Carries only `net_id`, never entry content, so it is safe for guest connections; `OffNetLogDialog.tsx` refetches what the viewer may see |
| `net_deleted` | `services/net_purge.py::purge_net` (and `purge_template`, once per net): the net and everything in it was deleted: `DELETE /nets/{id}`, Close and delete on a demo net, or the scheduler's demo-net expiry. `data` is `net_id` and `template_id` (null for a net with no schedule); a viewer leaves the net's page |
| `ping` | `main.py` keepalive |
| `tag_board_changed` | `routers/teams_tag_boards.py` after open, guest addition, handover, a roll call starting, ending or being cancelled, a change to a meeting, or close. Board socket only. Also sent in place of `member_tag_changed` to a viewer who may not see that visit. `reload: true` means many rows changed. `data` holds the viewer's header. A handover includes the briefing and effective time in `handover`. Refresh the board for picker, roll call and close changes. |
| `tag_boards_changed` | `routers/teams_tag_boards.py` after any committed change to one of the team's boards. List socket only, with no data. |
| `member_tag_changed` | `routers/teams_tag_boards.py` after a transition, edit, void (and for the visit it puts back, on that board), heard entry, or an "I was there" sent or confirmed. Board socket only. `data` holds one current visit, including the held list and departure warning where allowed. `header` holds the updated counts and actions. |

**Client-originated (relayed, net socket only)** — the socket handler in `main.py` relays only the types
in `RELAYED_MESSAGE_TYPES`, and only from net control (`_may_relay`: `check_net_permission`
with NCS and Logger, asked for each message). It drops everything else, so a guest or a
station can't send other viewers a made-up `chat_message` or `net_status_change`. Until
2026-12-23 it relayed any type from anyone. The server doesn't check their contents; they
are peer-to-peer nudges telling other clients to refetch:

| Type | Sent by | Effect on receivers |
|---|---|---|
| `active_speaker` | `checkInActions.ts` | highlight the speaking station |
| `active_frequency` | `checkInActions.ts` | refetch the net |
| `bulk_check_in_status` | `components/BulkCheckIn.tsx`, renewed every 8 s while Bulk Add is open | show the "check-ins may arrive in bursts" notice |

Because relayed events are client-generated, a client that never sends one (or drops
offline mid-action) leaves other clients stale until their next poll or refetch. Do not
treat them as guaranteed delivery of a state change — the REST write is the source of
truth, and the relay is only a hint to go read it.

`useNetWebSocket.ts` handles both sets of net messages.

**Guest connections and PII.** The WS endpoint accepts connections with no `token`
(`user_id` becomes the guest sentinel `0`) so an anonymous viewer gets live updates on a
publicly-shared net, same as the REST reads. `ConnectionManager.broadcast` takes an optional
`guest_message` — when given, connections with `user_id == 0` receive it instead of `message`.
`chat.py::create_message` is the one caller today: it sends the raw chat text to authenticated
connections and a copy scrubbed by `redact_contact_info` (see `app/utils.py`) to guests, so a
live guest can't see a phone number or email arrive in real time that the REST `GET
/chat/nets/{id}/messages` would have redacted. Any future server-originated message type that
carries free text a user typed (not just structured state) needs the same treatment.

**Presence: who is online.** `ConnectionManager.get_online_users(net_id)` is the set of
signed-in accounts with a socket open on the net. It reaches the app only through the
public `GET /nets/{id}/stats`, and **never as it is**: `online_count` is its size, but
`online_user_ids` is filtered by `services/net_presence.py::visible_online_user_ids` to
accounts the net already names in public (a check-in, a net role, or a chat message on
that net). The public profile popup (`GET /users/{id}/popup`) turns any id into a
callsign, so until 2026-12-01 anyone, signed out, could list everyone watching a net,
including people who never checked in. Every consumer of `onlineUserIds` (online dots on
check-in rows, the roles dialog and chat authors, and the @mention list) draws only those
accounts, so the filter changes nothing on screen. Never return the raw set from a public
read, and never add viewer ids to a WebSocket payload; a new presence feature gets its own
endpoint behind a `may_*` rule.

**Who's watching (GitHub #20).** `GET /nets/{id}/watchers` (`routers/net_watchers.py`,
list built by `services/net_watchers.py::list_watchers`) is the one place a watcher is
named. Gated by `permissions.py::may_see_watchers`: an active NCS on the net, or an admin
with admin mode open (`is_admin`); never Logger, Relay, the net's manager or schedule
staff (Brad, 2026-12-01). The app gets the same answer as `actions.see_watchers`, which
makes the header's **Online** chip open a popover (`components/netview/WatchersChip.tsx`).
Response:

```json
{"watchers": [{"user_id": 12, "callsign": "W1AW", "name": "Pat"}], "hidden_count": 1, "guest_count": 2}
```

- A watcher is a signed-in account with a socket open on the net; several tabs count once,
  and the requester is left out.
- Anyone with a check-in row on the net (any status) is not a watcher, matched by
  `user_id` and by every callsign in `utils.user_callsigns`, so a station logged by
  callsign without its account linked is not listed.
- `User.hide_while_watching` (migration 106, off by default, Profile > Settings) moves an
  account from `watchers` to `hidden_count`.
- `callsign` falls back to the GMRS callsign, then the name, then "No callsign"; never
  `display_callsign`, which falls back to the email address.

There is no WebSocket message for it: the popover refetches when the 10 s stats poll
(`useNetData.ts`) updates `netStats` while it is open.

### Check-ins without a connection

`frontend/src/utils/checkInQueue.ts`, `backend/app/services/queued_check_ins.py`, revision
`0067`. The net page's check-in forms and Speed entry log through `sendOrQueue` (via
`checkInActions.ts::submitCheckIn`), never `checkInApi.create` directly.

- **Every check-in carries a `client_id`** made on the device (`CheckIn.client_id`, unique
  per net). `create_check_in` returns the row already logged when the same account sends an
  id again, before any other rule, so a lost answer never logs a station twice.
- **When it can't be reached** (no answer, 10 seconds, or 502 to 504 from the proxy) the
  entry goes to `localStorage`, one key per entry (`checkInQueue_<id>`), so two windows
  never overwrite each other. While one waits for a net, later ones queue behind it.
- **`CheckInQueueSender`** is mounted above the routes and sends on `online`, `netResync`,
  and every 15 s, from any page, one window at a time (Web Locks). Its requests are
  background requests. It sends only entries of the account that typed them.
- **Time.** The device sends `queued_seconds`, how long ago it was typed, never its clock
  time. An age from before the net opened (`opened_at`) is ignored and the arrival
  time used. Don't compare with `Net.created_at`: a schedule makes its nets a day ahead.
- **Placement.** The entry is judged against the station's rows as they were when it was
  typed (`station_at`): the usual rule then says duplicate, recheck, or move. A duplicate
  joins the row already there (`merge_into`): the earlier time, blanks filled, nothing
  overwritten, and `differences` in the response. It needs `may_edit_check_in`; anyone else
  gets the usual "already checked in". On a sent log it is a numbered correction.
- **A row of its own is checked out** when the station is known to have left since (`left_at`).
- `create_check_in` takes `lock_sent_log` before it reads the station's rows: when a link
  returns, several devices send the same station at once. The in-memory test database has one
  connection and can't show this; `test_queued_check_ins.py::race` uses a file.
- An entry for a held log (`paperLog`) sends no age: its time is the one on the paper.

### Reconnect and resync

Broadcasts are fire-and-forget. `ConnectionManager` sends to whoever is connected at
that instant and keeps no per-client history, so **every event emitted while a client
is disconnected is lost to that client permanently.** Nothing replays it.

This matters more than it sounds. A reconnected socket looks healthy, so a stale page
shows no symptom — the operator sees a normal-looking net that is quietly missing
check-ins, status changes, chat, and traffic. For ARES and SKYWARN deployments, where
a link dropping mid-net is routine, a silently stale log is the worst available
failure mode.

`useNetWebSocket.ts` therefore does three things:

1. **Reconnects indefinitely.** Exponential backoff (3s, 6s, 12s … capped at 30s) with
   no attempt ceiling. It previously gave up after 10 tries (~3.75 minutes), which left
   a dead page that still looked live. The effect cleanup stops retries when the page
   or net goes away, which is the only thing that should stop them.
2. **Reconnects immediately on the browser's `online` event**, cancelling any pending
   backoff, so a link that returns doesn't wait out a 30-second timer.
3. **Resyncs on every reconnect but not the first connect.** `hasConnectedRef`
   distinguishes them — the initial mount already fetches through `useNetData`, so
   resyncing there would just double every request.

The resync refetches net, check-ins, roles, stats, and can-hear reports directly, then
dispatches a **`netResync`** window `CustomEvent` with `detail: { netId }`.

**`netResync` is the contract for any panel that owns its own data.** Panels that fetch
independently can't be refreshed from the hook, so they listen for this event — the
same relay convention already used for `newChatMessage` and `trafficLogged`. Current
listeners:

| Listener | Refetches |
|---|---|
| `components/Chat.tsx` | the message thread |
| `components/ActivityLog.tsx` | the net's system/activity messages |
| `components/netview/TrafficPanel.tsx` | the per-net traffic list and summary |
| `components/traffic/TrafficDetail.tsx` | the open form's chain-of-custody timeline |
| `hooks/useTrafficInbox.ts` | the inbox badge count |

**If you add a panel that fetches its own data and updates from a WebSocket event, add
a `netResync` listener at the same time.** A panel that handles live events but ignores
resync is exactly the silent-hole bug this section exists to prevent. Filter on
`detail.netId` where the panel is net-scoped; refetch unconditionally where it isn't
(the inbox badge, an open form detail). Refetch wholesale rather than reasoning about
what was missed — every list involved dedupes by id, so a full refetch merges cleanly
and is far easier to get right than a diff.

**Do not "optimize" this into an incremental catch-up** (fetch only what is newer than
the last known id). Chat supports deletion and reactions, and check-ins can be deleted
and edited, so an incremental fetch would silently never remove a deleted message or
apply an edit made during the outage. The full refetch is a correctness requirement,
not laziness.

### Frontend build-version detection

A tab left open across a deploy keeps running the JS it loaded with — nothing tells it
a new build exists, and content-hashed asset filenames mean a stale tab can't even
fetch the new bundle by accident. Left alone this produces two symptoms: bug reports
that turn out to be an old client, and (worse) admin metrics skewed by old clients
missing newer instrumentation, e.g. the `X-Background-Request` header did not exist
before 2026-08-11, so any tab still running pre-that-date JS stamps `last_active` on
every background poll and never stops looking "active."

**How it works:**

1. `vite.config.ts` computes `getBuildId()` — the short git commit SHA, **not** a
   timestamp. A backend-only deploy that rebuilds the frontend from an unchanged
   commit must produce the identical id, or every deploy would falsely tell open tabs
   a new frontend shipped when nothing about the frontend actually changed.
2. The id is embedded in the JS bundle via `define: { __BUILD_ID__ }` (that tab's own
   version, fixed at load time) and separately written to `dist/version.json` by the
   `write-version-file` plugin's `closeBundle` hook (the server's *current* version,
   fetched fresh on every poll). These must stay two different mechanisms — embedding
   the server's current id in the same hashed bundle a stale tab is running would
   never update.
3. `hooks/useBuildVersion.ts` fetches `/version.json` with `cache: 'no-store'` — this
   depends on production sending `Cache-Control: no-cache` on non-hashed static files
   (Caddyfile), otherwise a browser-cached copy of `version.json` itself defeats the
   check. Polls via `useVisibilityAwareInterval` (5 minutes; a stale build is never as
   time-critical as the 10s maintenance banner, and this never auto-reloads, so there's
   no benefit to a tighter interval).
4. `components/UpdateAvailableBanner.tsx` shows a dismissible `info` banner with a
   Reload button when the ids differ. **Never auto-reload** — an operator mid check-in
   entry would lose it. Dismissal is keyed to the build id it was shown for, so the
   *next* deploy shows the banner again even if a previous one was dismissed.

Chat and the activity log are two panels rendering the same endpoint, so both refetch
it on resync. They cannot share state — a popped-out panel is a real `window.open`
document with its own React root (`usePoppedOutWindow.ts`), so no context spans them.
`chatApi.list` therefore coalesces concurrent in-flight requests per net in
`api/chat.ts`, handing each caller its own copy of the array. Deliberately scoped to
that one call; a blanket GET cache would change behavior for callers that legitimately
expect an independent read.

**What this does not do:** it does not let anyone keep working while disconnected.
Writes attempted offline fail, the optimistic status paint rolls back, and the change
is discarded rather than queued. Durable offline operation is a separate roadmap item
(see ROADMAP.md, "Offline-Capable Web Client") and needs client-generated IDs, an
IndexedDB queue, and a conflict rule before it is safe.

---

## Enabling and disabling outbound email

`EMAIL_ENABLED` in `backend/.env` is the master send switch. It defaults to
`true`, so production and fresh installs behave normally without setting it.

**To disable sending** (the correct state for alpha and beta):

```bash
# in backend/.env
EMAIL_ENABLED=false
```

then restart the backend (`sudo -n systemctl restart ectlogger`). Every send
becomes a no-op: `_send_suppressed()` in `app/email/base.py` logs the intended
recipient and subject and returns, and the caller carries on as if delivery
succeeded. Nothing raises, so net closes, user creation, and the reminder
service all behave exactly as they do in production.

Confirm it is off by watching the log during an action that sends mail:

```bash
journalctl -u ectlogger -f | grep EMAIL
# expect: [EMAIL] Suppressed email to someone@example.com (EMAIL_ENABLED=false): <subject>
```

**To temporarily enable sending on a test instance** — for example to verify a
new template actually renders in a mail client — set `EMAIL_ENABLED=true`,
point the `SMTP_*` settings at a real relay, restart, run the one action you
need, then **set it back to `false` and restart again**. While it is on, that
instance will mail whatever real addresses its database holds; beta's database
contains real user rows, so prefer a net or template whose only subscriber is
your own address.

**A test instance that must really send mail** (the Teams instance, where
invitations, sign-in links and notices are what is being tested) runs with
`EMAIL_ENABLED=true` plus a recipient allowlist instead:

```bash
# in backend/.env
EMAIL_ENABLED=true
EMAIL_RECIPIENT_ALLOWLIST=bradbrownjr+*@gmail.com,bradbrownjr@gmail.com
```

Patterns are comma-separated shell-style globs, matched case-insensitively by
`_recipient_allowed()` in `app/email/base.py`. A recipient matching none of them
is suppressed and logged exactly like `EMAIL_ENABLED=false`, with the reason
`not in EMAIL_RECIPIENT_ALLOWLIST`. Empty (the default) allows everyone, so
production never sets it. Pair it with a database of test fixtures rather than
a copy of production: the allowlist is the last line, not the only one.

Why this exists as well as the SMTP setting: beta has long pointed `SMTP_HOST`
at `127.0.0.1` so connections are refused. That works, but it is failure-based
protection — the message is fully composed and the real recipient list resolved
before anything stops it, and a single `SMTP_HOST` edit would start delivering
to real users with nothing else in the way. `EMAIL_ENABLED=false` stops the
send before any connection is attempted and is independent of SMTP config, so
the two together are belt and braces. Keep both in place on alpha and beta.

### How every email is built (headers, text part, inlined CSS, dated subjects)

All four senders in `app/email/base.py` go through `_build_message()`; never
build headers in a sender of its own.

- **Message-ID** is `email.utils.make_msgid(domain=<From domain>)`, so it is
  unique per message and in `SMTP_FROM_EMAIL`'s domain, and **Date** is
  `email.utils.formatdate(usegmt=True)`. Until 2026-12-01 there was no Date
  and the ID was `hash(to + subject)` in the SMTP host's domain, so every send
  of one subject to one person shared an ID (GitHub #22, a closing log lost at
  Outlook.com after our relay accepted it).
- **Body** is multipart/alternative: a text/plain copy made from the HTML by
  `html_to_text()` (stdlib `html.parser`), then the HTML. With attachments,
  that alternative is the first part of a multipart/mixed.
- **CSS is inlined once, in `_build_message()`** (`inline_css()`, the
  [css-inline](https://pypi.org/project/css-inline/) package): every
  `<style>` rule is copied into the `style` attribute of each element it
  matches, so a forwarded email keeps its look (many mail apps drop a
  `<style>` block on forward or ignore it, see
  [caniemail](https://www.caniemail.com/features/html-style/); GitHub #22).
  The `<style>` block stays, `@media` rules included, for apps that honour
  it, and remote stylesheets are never fetched. The text part is made from
  the HTML before inlining. If inlining raises, the error is logged and the
  HTML goes out as the template wrote it, so inlining never stops a send.
  Write templates with a normal `<style>` block; never hand-inline.
- **Email layouts are tables, never flexbox or CSS grid.** Classic Outlook
  for Windows renders neither, inlined or not
  ([flex](https://www.caniemail.com/features/css-display-flex/),
  [grid](https://www.caniemail.com/features/css-display-grid/)). The
  ICS-309 header is a table for this reason; its 5px gaps are spacer cells
  with `aria-hidden="true"`, which `html_to_text()` skips.
  `tests/test_email_css_inline.py` fails on `display: flex` or `grid` in
  `app/email/`.
- **Mind the size.** Gmail clips a message's HTML at about 102 KB
  (unverified against Google's own documentation; the figure comes from
  sender help pages such as SendGrid's). Inlining adds roughly 40 to 100
  per cent, so `net_logs.py` strips its templates' indentation at compile
  time (`_compact()`, the template text only, never a value put into it).
  The largest real closing email on 2026-12-01 was about 70 KB.
- **A per-net subject names the net's date** (GitHub #19: weekly emails with
  identical subjects threaded together, and a subscriber read last week's NCS).
  Use `utils.net_date_label(net, await utils.net_time_zone(db, net))` for the
  short form ("Thu, Dec 3"), or `utils.format_net_date(local_dt, long=True)`
  when you already hold a schedule-local datetime. `net_time_zone` is the
  schedule's zone, else the net manager's display zone, else UTC; it is the
  rule the distribution list's copies have used since they shipped. Never
  write `strftime("%A, %B %d, %Y")` again.

---

## Changelog (user-facing)

`frontend/src/changelog.json` is the **single source of truth**. Both the
in-app `ChangelogNotification.tsx` dialog and the `whats_new_service.py` digest
email read from this file. See [docs/DESIGN.md](DESIGN.md) for entry format rules.

Always run `date` before writing a changelog entry. Today's date (America/New_York):

```bash
date
```

---

## Deployment

See `docs/PRODUCTION-DEPLOYMENT.md` for full deploy steps.

Quick reference:
```bash
# Push, pull on prod, build frontend, restart
git push origin main
ssh ectlogger@app.ectlogger.us "cd ~/ectlogger && git pull origin main"
# Build on beta with production's API URL, then ship dist-prod/ over; never on
# production (out of memory). Full steps: .github/copilot-instructions.md, "Production".
cd /home/bradb/ectlogger/frontend && VITE_API_URL=https://app.ectlogger.us/api npx vite build --outDir dist-prod
ssh ectlogger@app.ectlogger.us "sudo -n /usr/bin/systemctl restart ectlogger"
ssh ectlogger@app.ectlogger.us "sudo -n /usr/bin/systemctl is-active ectlogger"
```

Passwordless sudo on production covers only: `restart ectlogger`, `is-active ectlogger`,
`status ectlogger`, `journalctl -u ectlogger *`, and Fail2Ban client commands.
Any other sudo operation (daemon-reload, service file edit) requires the ectlogger
account password.

---

## Environments

| Name | Host | Python | Notes |
|---|---|---|---|
| Production | `ectlogger@app.ectlogger.us` | 3.11.2 | Caddy, static build, port 8001 |
| Beta | `bradb@10.6.26.3` | 3.13 | Backend: uvicorn port 8000, auto-reload. Frontend: `vite preview` (static build) port 3000 — not a dev server, `npm run build` required after frontend changes |
| Alpha | `bradb@10.6.26.6` | 3.13 | Feature testing before beta; frontend serving mode unverified — check with `ps aux \| grep vite` before assuming HMR |
| Teams test instance | `ectteams.lynwood.us` (beta's container, `/home/bradb/ectlogger-teams`) | 3.13 | `feature/teams`; backend port 8002, `vite preview` port 3002; serves its own branch's docs at `/docs/` (below) |

### Docs for a test instance

`ectlogger.us` is built by GitHub Pages from `main`, so a feature branch's pages
aren't there until it merges. A test instance can serve its own branch's site
beside the app: build the frontend with `VITE_DOCS_ORIGIN` set to the instance's
address, so Help and every other docs link go there
(`frontend/src/utils/docsLinks.ts`; links in the code stay written as
`https://ectlogger.us/docs/...` so `check-docs.py` still checks them), then run
`scripts/build-branch-docs.sh`, which builds the site with Jekyll into
`frontend/dist/docs`. Production never sets `VITE_DOCS_ORIGIN`.

```bash
cd /home/bradb/ectlogger-teams/frontend
VITE_DOCS_ORIGIN=https://ectteams.lynwood.us npm run build
../scripts/build-branch-docs.sh
```

Jekyll is installed per user on beta (`GEM_HOME=~/.local/share/gems`), without
`em-websocket`: beta has no Ruby headers to compile it, and it is used only by
`jekyll serve`'s live reload, so a local empty stand-in gem satisfies the
dependency. Strict YAML on this Jekyll warns about four pages whose `summary`
holds an unquoted `: ` (GitHub Pages accepts them).

---

## Background the user pages no longer carry

On 2026-11-07 the plain-wording pass (`docs/DOC-STYLE.md` "Plain wording")
took bug history and code internals off the user pages, which now state only
the current rule. What they said is kept here, because some of it explains why
a rule exists.

**Statuses** (`docs/reference/station-statuses.md`, `docs/operators/status-and-checking-out.md`)
- The status list is read from `StationStatus` in `backend/app/models.py`,
  which has exactly nine values. The guide the reference page replaced invented
  an "Available" status, left out four real ones, and missed the "2nd NCS"
  marker; the old README listed two statuses that don't exist, omitted four
  that do, and named a net role that was never real.
- "2nd NCS" is not a role: every NCS holds the same `NetRole` value, `NCS`.

**Roles and permissions** (`docs/reference/roles-and-permissions.md`, `docs/net-control/roles-and-stepping-away.md`, `docs/admins/users-and-roles.md`)
- The page is checked against `backend/app/permissions.py`.
- Admin is enforced on every admin route (`get_admin_user`), not only at
  login. No permission check treats the global NCS account role differently
  from User. Ban sets `User.is_active` false.
- Stepping down flips `NetRole.is_active`; `check_net_permission` only honours
  active roles, so stepping down removes access, not just the label.
- 2026-08-30 (net 79): an off-week rotation member was auto-granted NCS with no
  choice, by checking in as a participant. That is why a self check-in is
  Standard unless NCS or Logger is chosen.
- 2026-09-05: NCS and Logger on a net started receiving the closing log; Relay
  was meant to from the same date, but a case-sensitive role comparison left it
  out until 2026-09-19.
- 2026-09-18 (net 95): plain staff with no co-manager flag and no rotation slot
  were shown NCS/Logger self-grant, Start, and the staff dialog but refused by
  the backend, so a schedule with staff and no rotation produced nets its own
  staff couldn't run. Eligibility widened to any active `TemplateStaff`.
- 2026-09-19: the Roles button stopped showing to staff who would be refused
  inside it. Until then Start checked the staff list alone, so a rotation
  member not also on the staff list couldn't start their own week's net.
- 2026-09-25: each toolbar and card button began following its own `may_*`
  rule. Before, one "can manage this net" check showed Close, Import, Edit,
  Go live, Archive, Cancel and Delete to staff who were then refused, and a
  Logger with no staff standing could close a net with no button to do it. An
  NCS who had stepped down kept four of these until then.
- 2026-10-18: the schedule's manager became a manager of every net from it;
  before, on a net a staff member made by hand, the schedule's manager had no
  controls.

**Check-in fields** (`docs/reference/check-in-fields.md`)
- Relayed By had no setting before 2026-10-23; the box was on every net.
- Before 2026-10-29, Feedback and custom fields (e.g. an FLDIGI checkbox) were
  missing from most exports, and Feedback had no box on any check-in form.
- `CustomField` and `CustomFieldValue` in the models are dead code. The real
  mechanism is the admin-defined field list served at `GET /api/settings/fields`.

**Emails** (`docs/reference/emails.md`)
- The page is read from the sending code. The traffic reminder has a
  per-message preference in the data model, on by default, treated as an
  operational obligation rather than a passive preference.

**Schedules and nets** (`docs/net-managers/`)
- Cancelling exists because deleting a scheduled net made the recurring
  schedule think its slot was never filled and recreate it, reminder email and
  all (see the Feature Registry's "Net cancellation" row).
- A schedule is a `NetTemplate`, and "owner" is the API's word for its
  manager, which is why "template" shows up in URLs and responses.

**Other**
- Geocoding goes through the backend so a browser can't hit Nominatim's rate
  limit directly, and results are cached (`routers/geocode.py`).
- Reacting to your own chat message is refused by the backend as well as hidden.
- Browser zoom on a short window was the cause of earlier reports that looked
  like missing menus; Diagnostics reports the zoom level for that reason.

## Teams: fields encrypted at rest

A team member's street address (`TeamMemberProfile.address`) and the
restricted staff note (`TeamMemberProfile.staff_note`) are stored encrypted,
so a copy of the database file holds no plain text for them
(TEAM-MANAGEMENT-NOTES.md asks this of high-sensitivity roster fields). The
column type is `app/encrypted_types.py::EncryptedText(purpose)`, a
SQLAlchemy `TypeDecorator` over `Text`: it encrypts on write and decrypts on
read, so routers, exports, retention and the member's own download see
plain strings and needed no change. A stored value is `enc1:` plus a Fernet
token; a value without the prefix is read as it is, and null stays null.
Switching a `Text` column to it needs no Alembic revision. Never filter or
compare these columns in SQL: every write produces a different token.

The key is derived from `SECRET_KEY` with a purpose of its own
(`models.TEAM_PROFILE_PURPOSE`, through `app/auth.py::fernet_for_purpose`),
the same scheme as two-factor secrets. **Changing `SECRET_KEY` makes these
values unreadable**: they read as empty and an error is logged. Back up
`SECRET_KEY` with the database, and restore both together. The next
encrypted columns (import rows) reuse the same type with their own purpose.

The custody events' `note`, `from_place` and `to_place`
(`TeamAssetCustodyEvent`, revision `0023`) use the same type and purpose.
`team_assets.held_note`, which held a plain copy of the handoff note, is no
longer written and `0023` clears it (STALE.md).

## Public mode

`contexts/PublicModeContext.tsx` holds the on/off setting (`usePublicMode()`), saved per browser under `STORAGE_KEYS.PUBLIC_MODE` and synced between tabs. It is toggled from the account menu in `Navbar.tsx`, which also shows the "Public" chip. `components/shared/Sensitive.tsx` is the one place values are hidden: the server sends the same data, and a hidden value is simply not rendered (not blurred). The reveal timer is `utils/revealTimer.ts`, and `utils/sensitiveFields.ts` holds the pattern used to find contact values inside system text. `utils/publicMode.test.ts` scans every `.tsx` source for raw contact fields in JSX, so a new place that shows an email, phone, address or IP must use `Sensitive` or be added to that test's allowlist with a reason. Exports are never hidden.

## Documentation site (ectlogger.us)

**The scheme, the voice, the figure rules, and the information architecture
live in [`docs/DOC-STYLE.md`](DOC-STYLE.md).** Read that before writing or
changing a page. This section is the build and the commands only.

The public site is built by GitHub Pages from `main`. There is no staging
site: whatever is on `main` is live within about a minute of the push. Layouts
live in `_layouts/`, the sidebar in `_data/nav.yml`, styles in
`assets/css/site.css`, and the pages themselves under `docs/`.

### Layouts

| Layout | Used by | What it adds |
|---|---|---|
| `shell` | Nothing directly | The document, header, footer, theme toggle. Every other layout inherits from it |
| `default` | The site root and anything outside `docs/` | A single content card |
| `docs` | Everything under `docs/`, by a default in `_config.yml` | Sidebar, search, breadcrumb, previous/next, page metadata footer |
| `landing` | `index.md` only | Full-bleed marketing sections, no card |

### Page front matter

Every new page under `docs/` carries this block. The fields after `summary`
come from ISO/IEC/IEEE 26514 document control, and the layout renders them in
a footer line so a reader can see how old a page is without digging.

```yaml
---
title: Checking in
summary: One sentence, shown under the title, in search results, and as the page description.
audience: Operators
kind: How-to
owner: KC1JMH
revised: 2026-09-18
review_by: 2027-09-18
applies_to: ECTLogger, hosted instance
permalink: /docs/operators/checking-in/
---
```

- **`kind`** is the Diataxis type and is one of **Tutorial**, **How-to**,
  **Reference**, or **Explanation**. A page does not mix modes. See
  [`DOC-STYLE.md`](DOC-STYLE.md) section 2 for the shape each one takes.
- **`permalink`** is optional where the file path already produces the right
  URL (`permalink: pretty` is set site-wide), but writing it explicitly means
  moving the file never silently breaks the sidebar.
- **`revised`** is a real review date, not the date of the last typo fix.
- **`review_by`** is when that page is next due a read, normally a year after
  `revised`.

### Checking the site before you commit

```bash
python3 scripts/check-docs.py
```

It verifies internal links, that every referenced figure exists on disk, that
every figure has alt text, that front matter is complete and `kind` is one of
the four valid values, that no page contains a bare Liquid brace, and that
every page is reachable from `_data/nav.yml`. It exits non-zero on any
problem, so it is safe to put in front of a commit. Run it after any
documentation change, and after a capture run, since a renamed shot id leaves
a page pointing at a figure that no longer exists.

### Regenerating the figures

```bash
scripts/docs-screenshots/run.sh                    # everything
scripts/docs-screenshots/run.sh --section admins   # one path
scripts/docs-screenshots/run.sh --only fields-table
```

That script reseeds the demo database, starts the demo backend on port 8100,
and runs `scripts/docs-screenshots/capture.mjs` against the demo frontend on
port 3100. Neither port is ever beta's. Each audience path keeps its own
requests in `scripts/docs-screenshots/requests/<path>.yml`; the field
reference is `scripts/docs-screenshots/README.md`.

`scripts/docs-screenshots/inspect.mjs` prints every visible `aria-label`,
button, table, and dialog on a page, which is how to find a selector rather
than guessing one from the source:

```bash
node scripts/docs-screenshots/inspect.mjs /nets/1 --as W1PINE --wait-for 'table:visible tbody tr'
node scripts/docs-screenshots/inspect.mjs /nets/1 --as W1PINE --ancestors 'span[aria-label="Bulk add multiple check-ins"]'
```

Seeded demo data: net 1 is the active ARES net (14 check-ins, every station
status, two active NCS, custom fields), net 2 is scheduled, net 3 is closed
with a full log. `W1PINE` is NCS, `K1COVE` Logger, `N1LAKE` Relay, `KC1HILL` a
participant, `W1DEMO` the admin.

### Example callsigns, names, and organizations

Every worked example, screenshot, and speed-entry sample uses the roster
below, and nothing else. Do not invent a callsign. The reasoning is in
[`DOC-STYLE.md`](DOC-STYLE.md) section 6.

| Callsign | Name | Stands in for |
|---|---|---|
| `W1PINE` | Alex Reed | Net Control, and the schedule owner through most of the guide |
| `K1COVE` | Dana Whitfield | Logger |
| `N1LAKE` | Marcus Ellery | Relay |
| `KC1HILL` | Priya Nandan | A regular participant; the "you" of the operator path |
| `W1PORT` | Joan Alderman | Second net control on a multi-frequency net |
| `N1ROVE` | Chris Baumann | Mobile station, for the status and location examples |
| `K1CAMP` | Terry Osgood | Shelter station, for the traffic examples |
| `W2FERN`, `N2OAKS`, `K3BASE`, `W1MILL`, `N1BIRD` | (filler) | Table filler, enough rows for a realistic log |
| `N0CALL` | (none) | Reserved for "not configured yet" examples only |

Organizations: **Example County ARES**, **Example County SKYWARN**, and the
**Tuesday Evening Club Net**. Locations stay real New England towns, because
the map pages need addresses that actually geocode and a town name is not
personal information.
