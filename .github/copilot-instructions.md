# ECTLogger - AI Coding Agent Instructions

## Project Overview

ECTLogger is a real-time radio net logging application for Emergency Communications Teams (ECT) and SKYWARN spotter nets. Full-stack app: **Python 3.13+ FastAPI async backend** + **React TypeScript frontend**. Target deployment: Debian Trixie.

## Planning and Collaboration Rules

- Treat every user question as requiring a direct answer — never treat questions as rhetorical.
- **Answer questions before making code changes.**
- Before implementing a feature or significant change, present:
  - A clear plan of action
  - Any open questions that affect implementation
  - Risks, concerns, or tradeoffs
- For large changes, get alignment on the plan before writing code.
- Prefer cohesive refactors over layered quick fixes.

## UI Design Reference

**Before adding any new UI element, read [`docs/DESIGN.md`](../docs/DESIGN.md).**

Key rules enforced there:
- All `<Fab>` components use the default `large` size (56 px). Never set `size="medium"` or `size="small"` on a FAB.
- All `<Tabs>` use `variant="scrollable" scrollButtons={false}` with responsive `minWidth`/`px` sx props, plus a touch swipe handler on the wrapping `<Paper>`.
- Icon color conventions for toolbar buttons are fixed — check the table before picking a color.
- Identical controls must look identical across pages (symmetry and uniformity principle).
- Minimum touch target 44 × 44 px for primary actions.
- One way in to each part of a page (never tabs and cards for the same areas), a few labelled buttons with the rest under **More**, a word on every button that does something, one name per thing, and 4.5:1 contrast. See DESIGN.md "Usability Rules and Their Sources".
- A new route needs a name in `utils/pageTitle.ts` for the browser tab.
- A list page's header is the title on the left and small icon `ToggleButtonGroup`s for sort and view on the right; its create action is the bottom-right FAB, not a header button. See DESIGN.md "List Page Header".
- No back link on a page the top bar leads to (a net, a schedule's page, a team's page); a page under one puts a small back arrow before its title, never a button on its own row. See DESIGN.md "Back Links".
- A searchable or filterable list uses `AdminFilterBar` for its search row and one row of `size="small"` chips for quick filters; the 44 px touch target is not for filter chips. A chip only narrows a list: never put a feature behind one. Whoever may use a feature sees its section and button. See DESIGN.md "Filter Rows".
- A list or table whose rows wrap or carry their own controls stripes every other row with `theme.palette.action.hover` (the shared `stripedRows` style for lists). See DESIGN.md "Striped Rows".
- A multi-select menu shows a checkbox on every option (MUI's Checkmarks pattern), so a chosen option never looks like the hovered one. See DESIGN.md "Multi-Select Menus".
- Card footer actions always use the shared `<CardActionButton>` (icon + one-word label), never a bare `<IconButton>`. Net and schedule cards split `<CardActions>` into a staff-gated management group and a view-only standard group; the standard group must never contain a mutating action. Order each group neutral → destructive → primary CTA last. `<CardActions>` is a wrapping flex row with `justifyContent: 'space-between'` so the groups share one row on wide cards (management left, standard right) and stack left-aligned when narrow — do not hardcode `flexDirection: 'column'` or a breakpoint. It must also carry `disableSpacing`, or MUI's sibling `margin-left: 8px` offsets the second group. See DESIGN.md "Card Action Buttons".
- In `ChangelogNotification.tsx`, every changelog item gets identical typography and an identical tinted background box. Item text is always `variant="body2"` at the default weight — never bold and never a conditional `fontWeight`. The ONLY thing `userImpact` changes visually is whether the "User Impact" chip is appended. Do NOT make the background or the text weight conditional.
- In `MaintenanceBanner.tsx`: always use `variant="filled"` on `<Alert>` (the standard variant is nearly invisible in dark mode), never wrap in `<Collapse>` (clips text), and poll at 10 s not 60 s. Uses `severity="error"` (red — a blocker). `UpdateAvailableBanner.tsx` follows the same layout/polling pattern but uses `severity="warning"` (yellow — a brief, non-blocking interruption). See DESIGN.md "Sitewide Alert Banners" for full rules and the color hierarchy.

**Before adding new development patterns, read [`docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md).**

It covers: file structure, migration template, AppSettings singleton pattern, deployment commands, and environment details.

---

## Architecture

### Backend (`backend/app/`)
- **FastAPI** with async/await using `AsyncSession` from SQLAlchemy
- **Entry point**: `main.py` - app init, CORS, rate limiting, WebSocket `ConnectionManager`, routers
- **Config**: `config.py` - Pydantic `Settings` reads from `backend/.env`
- **Database**: `database.py` - async SQLAlchemy (SQLite default, supports PostgreSQL/MySQL)
- **Auth**: Magic link email + OAuth2 → JWT tokens stored client-side

### Frontend (`frontend/src/`)
- **React 18** + TypeScript + Material-UI (MUI) + Vite
- **API client**: `services/api.ts` - Axios with JWT interceptor (auto-redirects on 401)
- **Auth state**: `contexts/AuthContext.tsx` - token in localStorage
- **Routing**: `App.tsx` - `PrivateRoute` wrapper for authenticated routes

### WebSocket (`main.py`)
- Net endpoint: `WS /api/ws/nets/{net_id}?token=<jwt>`
- Tag Board endpoint: `WS /api/ws/teams/tag-boards/{board_id}?token=<jwt>`. Separate `tag_board_manager`, only for viewers allowed by `may_see_tag_people`. Server-originated only: `tag_board_changed`, `member_tag_changed`. Routes broadcast after commit with `only_for_user_ids` and each viewer’s own actions and equipment visibility.
- `ConnectionManager` tracks connections per net, broadcasts to all clients
- Server-originated net types (a route handler calls `manager.broadcast` after a DB write): `check_in`, `status_change`, `check_in_deleted`, `hand_raised_changed`, `net_started`, `net_lobby_opened`, `net_status_change`, `net_pause_change`, `role_change`, `can_hear_changed`, `chat_message`, `chat_message_edited`, `chat_reaction`, `chat_image`, `chat_net_mute_changed`, `identity_verified_changed`, `traffic_logged`, `traffic_log_changed`, `off_net_log_changed`, `net_deleted`, `ping`
- Client-originated net types relayed verbatim by `main.py` (the server neither generates nor validates these): `active_speaker`, `active_frequency`, `bulk_check_in_status`
  - `check_in` was client-relayed until 2026-08-30: the checking-in operator's own browser sent it to notify everyone else after its REST call succeeded. A hiccup on *that one client's* socket at the wrong moment silently broke live sync for every other viewer while the system chat message (already server-broadcast) kept arriving fine — reported as the activity log bursting with new check-ins while the main table never moved. `check_ins.py::create_check_in` now broadcasts it directly, in line with how update/delete already did.
  - `bulk_check_in_status` (`data: {active: boolean}`) is a deliberate exception to preferring server-broadcast: `BulkCheckIn.tsx` sends it while its window is open (renewed every 8s) purely to drive the "check-ins may arrive in bursts" notice below the check-in table — cosmetic presence, not real check-in data, so client-relay is an acceptable pattern here. `useNetWebSocket.ts` self-clears the notice ~20s after the last renewal in case the sender's tab vanishes without sending `active: false`.
- Frontend connects when viewing active net, receives real-time updates
- Full table with emitting file per type: [`docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) "WebSocket"

## Domain Concepts

- **Net**: Radio session with lifecycle: DRAFT → SCHEDULED → ACTIVE → CLOSED
- **Check-in**: Station logging into active net (callsign, frequency, status)
- **Recheck**: Same callsign checking in again. `create_check_in` inserts a **new** `CheckIn` row with `is_recheck=True` and `parent_check_in_id` pointing at the callsign's root check-in — it does **not** update the existing row, and `GET /nets/{id}/check-ins` returns every row. The check-in list, report and closing email show **one row per station per place** (`services/station_rows.py::group_station_rows`, mirrored by `utils/stationRows.ts`), with the rows as that station's timeline; the ICS-309 and CSV export still list every row. This replaced the per-browser "Hide duplicate rows" toggle on 2026-10-31 (Brad: a coordinator wants which channels reach a station at each place). Never take a channel off a station: mark it offline (`StationChannelMark`). See DEVELOPMENT.md "Stations, rechecks and logged contacts"
- **Frequency**: Radio freq/mode or digital talkgroup - nets can have multiple
- **NetRole**: Per-net roles (NCS, Logger, Relay) separate from global `UserRole`

## Development

```bash
# Full stack (Windows)
.\start.ps1

# Full stack (Linux/macOS)  
./start.sh

# Backend only
cd backend && source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Frontend only
cd frontend && npm run dev
```

**URLs**: Frontend :3000 | Backend :8000 | API Docs :8000/docs

## Code Patterns

### Adding API Endpoints
1. Define Pydantic schemas in `schemas.py` with `Field()` validation
2. Add route in `routers/*.py` with `Depends(get_current_user)` and `Depends(get_db)`
3. Add client method in `frontend/src/services/api.ts`

### Database Queries
Always async with eager loading to avoid lazy-load errors:
```python
result = await db.execute(
    select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
)
```

### Permission Checks
```python
if not await check_net_permission(db, net, user, required_roles=["NCS", "LOGGER"]):
    raise HTTPException(status_code=403, detail="Permission denied")
```

**Role names are upper case.** `NetRole.role` is a plain `String(50)` holding
`"NCS"`, `"LOGGER"` or `"RELAY"`, and SQLite compares strings case-sensitively.
This example read `["ncs", "logger"]` until 2026-09-19 and five call sites had
copied it, so each of those checks matched no row at all and silently collapsed
to "the net's owner, or an admin" - which is how a net's own NCS and Logger lost
the Traffic panel and Relay operators stopped getting the closing log.
`check_net_permission` now upper-cases whatever it is given, and
`routers/nets_roles.py::assign_net_role` rejects anything outside
`VALID_NET_ROLES`, but a raw `NetRole.role ==` comparison in a query bypasses
both: write the upper-case spelling.

**Net actions have one rule each, shared by the endpoint and its button.**
`permissions.py` holds a pure `may_*` function per net action (edit, start,
close, import, lifecycle, claim NCS, manage roles, email subscribers, record
coverage) over a `NetAccess` loaded by `net_access()` / `load_net_access()`.
The endpoint calls
the rule, and `NetResponse.actions` sends the same answers to the app,
where `utils/netActions.ts::getNetActions` gates each toolbar and card button.
A new net action gets a rule and a `NetActions` field; never gate its button
on the broad `canManage`. Until 2026-09-25 that is exactly what the toolbar
did, so staff saw Close/Import/Edit/Archive buttons the server refused and a
Logger could close a net with no button to do it.

**The schedule's manager manages every net from it; `Net.owner_id` is credit.**
`permissions.py::is_schedule_manager` makes a schedule's owner a manager of
each of its nets (`_manager`, `check_net_permission`) and counts them as its
net staff (`is_active_template_staff`, so start and NCS/Logger self-grant).
This matters for a net a staff member made by hand with **Create Net**, which
makes that staff member the net's owner. **Never reassign `Net.owner_id` to
the schedule's manager**, on create or by migration: it is also the "nets you
ran" credit (Profile "Nets as NCS", the Archived Nets "Ran" filter), which
belongs to the operator who ran it. Added 2026-10-18 after net 109 left
N1KWG, the schedule's manager, with no controls on a net from their own
schedule.

## File Structure

- Models: singular (`User`, `Net`, `CheckIn`)
- Pages: PascalCase (`NetView.tsx`, `CreateNet.tsx`)  
- API routes: `/check-ins/nets/{net_id}/check-ins`

## Code Comments

**Always add clear comments** to improve maintainability:

- **Section headers**: Use `// ========== SECTION NAME ==========` for major UI sections (tables, forms, modals)
- **Conditional rendering**: Comment what triggers the condition (e.g., `{/* Shows when detached */}`)
- **Complex logic**: Explain business rules, especially permission checks and state transitions
- **API endpoints**: Document expected request/response in docstrings
- **Duplicate structures**: When similar code exists in multiple places (e.g., mobile vs desktop views), clearly label each instance

Example for repeated UI components:
```tsx
{/* ========== CHECK-IN LIST TABLE 1: Desktop Inline (attached) ========== */}
{/* This table displays when check-in list is NOT detached, on medium+ screens */}
<Table>...</Table>

{/* ========== CHECK-IN LIST TABLE 2: Mobile View ========== */}
{/* This table displays on small screens (xs) only */}
<Table>...</Table>
```

## Engineering Principles

- **DRY** — Don't Repeat Yourself. Extract shared logic rather than duplicating it.
- **SOLID** — Follow single-responsibility, open/closed, and dependency-inversion principles.
- **KISS** — Keep solutions simple, explicit, and maintainable. Favor clarity over cleverness.
- Favor clear architecture and extensibility over short-term shortcuts.
- Preserve architectural consistency — new code should match the patterns already established in the codebase.

## Root-Cause Policy

- Never patch symptoms. Always research and identify the root cause before implementing a fix.
- Resolve root causes thoroughly, even when the correct fix is more invasive than a quick workaround.
- Maintain a foundation-first mindset — a stable codebase matters more than shipping fast.

## Environment Setup

Copy `.env.example` to `backend/.env`:
- `SECRET_KEY` - JWT signing key (required)
- `SMTP_*` - Email config for magic links
- `DATABASE_URL` - defaults to `sqlite:///./ectlogger.db`

## Git Workflow

**IMPORTANT: Always commit and push changes to GitHub before deploying to any server.**

### Documentation Requirements

User-facing documentation lives in the documentation site under `docs/`, organized by
**audience path**, not by feature. `docs/USER-GUIDE.md` was retired on 2026-09-19 and
replaced by it; do not recreate a single all-audiences guide.

| Path | Directory | Who it is written for |
|---|---|---|
| Get started | `docs/start/` | Somebody who has never used ECTLogger, in three tutorials |
| Operators | `docs/operators/` | Anyone checking into a net |
| Net control | `docs/net-control/` | NCS, Logger, and Relay while a net is running |
| Net managers | `docs/net-managers/` | Whoever owns a net or a recurring schedule |
| Team leads | `docs/team-leads/` | Whoever runs a team's roster: its administrators and roster managers |
| Administrators | `docs/admins/` | The admin panel and the instance's own settings |
| Reference | `docs/reference/` | Lookup tables: statuses, permissions, fields, syntax, emails |
| About | `docs/about/` | What it is, known issues, how to get help |
| Training | `docs/training/` | Anyone learning ECTLogger from videos, live sessions, or slide decks |

`docs/training/video-kit/` is the OBS graphics kit for the training videos. It is
committed so it is backed up and can be pulled onto whatever machine records the
videos, and the Training page links to it on GitHub, but `_config.yml` keeps it off
the site because it is production material, not a page.

**When adding or changing a feature, name the paths it touches and update them:**

- **Every user-facing change updates at least one audience path.** A change nobody
  on any path would notice is not user-facing, and does not need a changelog entry
  either. If you cannot name the path, say so rather than inventing a page.
- **A roadmap item's `Docs:` line is where this gets decided**, at the moment the
  item is written rather than at the end when the budget is gone. New roadmap items
  for user-facing work carry one.
- `docs/CHANGELOG.md` — add an entry describing the change (format above).
- `README.md` — update the feature list only for genuinely new user-facing capability.
- `docs/DEVELOPMENT.md` — new technical patterns, APIs, or environment facts.
- **A page that documents an unshipped feature is a bug.** The site describes
  production. A feature baking on a branch gets its pages written on that branch and
  merged with it.

### Keeping Known Issues, the walkthrough, and the Roadmap current

These three are what a user reaches from the Help menu, and each had quietly gone
stale by 2026-10-30: Known Issues said "nothing open" through 46 bug fixes, the
walkthrough described a Dashboard tab and a Create Net button that had been gone
for months, and every design-doc link on the Roadmap was a 404. Brad asked for them
to stay current as the app changes (2026-10-30), so:

- **Known Issues (`docs/about/known-issues.md`).** When a defect is confirmed and is
  not fixed in the same change, add a row with its own anchor, name it on the page it
  affects with a link to that anchor (DOC-STYLE "Voice"), and file a GitHub issue
  labelled `known-issue`. When a Bug Fixes changelog item ships, clear any row it
  fixed. Either way, set the page's `revised` to that day. `check-docs.py` fails while
  the page's `revised` is older than the newest release with a Bug Fixes section, so a
  bug-fix release cannot go out without somebody looking at this page.
- **Start Walkthrough (`frontend/src/components/walkthroughSteps.ts`).** The cards
  name real screens and buttons. A change that renames, moves, or removes a nav item,
  toolbar button, check-in choice, or Help menu item a card names updates that card in
  the same change, and a new everyday feature gets a card on the path it belongs to
  (operator or net control). `walkthroughSteps.test.ts` fails if a card's Learn more
  link names a page that does not exist, and `check-docs.py` checks every
  `https://ectlogger.us/docs/` link anywhere in `frontend/src`.
- **Roadmap (`docs/ROADMAP.md`).** A new user-facing item gets a row in "At a glance"
  (one plain sentence, a stage, and its design doc if it has one); a shipped item
  leaves the table and its section together. Link design docs and other unpublished
  files by their GitHub URL, never a relative `.md` path: `docs/concepts/` is not
  published, and `check-docs.py` now fails on a relative link to anything the site
  does not publish.

**Before writing or changing a `docs/` page, read
[`docs/DOC-STYLE.md`](../docs/DOC-STYLE.md).** It is to the documentation site
what `docs/DESIGN.md` is to the UI: the information architecture, the page
shape for each Diataxis `kind`, the voice, the figure rules, the example
roster, the visual tokens, and the accessibility targets. The rules below are
the short version.

**Writing rules for `docs/` pages**, beyond the site-wide ones further down:

- Every page carries front matter: `title`, `summary`, `kind` (Tutorial, How-to,
  Reference, or Explanation — Diátaxis), `audience`, `owner`, `revised`, `review_by`,
  `applies_to`, and `permalink`. `scripts/check-docs.py` enforces this.
- Write for operators, not developers. The forbidden-terms list under "Changelog Item
  Format" applies here too.
- Em-dashes are used **sparingly** in `docs/` path pages, as a deliberate scoped
  exception to the baseline no-em-dash rule: never two in one sentence, and the
  `**Term** - definition` list pattern is exempt. See `docs/DOC-STYLE.md` "Voice".
- Any figure that tells the reader where to click or navigate carries a bright red box
  or underline, drawn at capture time from a selector, never by hand.

**Figures are regenerated by command, never edited by hand.** Declare the shot in
`scripts/docs-screenshots/requests/<path>.yml` and run
`scripts/docs-screenshots/run.sh --section <path>`. See that directory's `README.md`
for the field reference. Worth a full re-run after any release that changes the
check-in table, the net toolbar, or the card buttons.

**Before committing documentation, run the checker:**

```bash
python3 scripts/check-docs.py
```

It verifies internal links, that every referenced figure exists, that every figure has
alt text, that front matter is complete and `kind` is valid, that no page contains bare
Liquid braces, and that every page is reachable from the site navigation. It also fails
when the reference pages fall behind the code: every `StationStatus` (by its
`getStatusLabel` label) needs exactly one row in `docs/reference/station-statuses.md`, and
every `UserRole` and `VALID_NET_ROLES` entry must be named in
`docs/reference/roles-and-permissions.md` (net roles also need a glossary entry). Adding a
status or role therefore means documenting it in the same change.

### GitHub Pages / Jekyll Rules

All `.md` files in this repo are rendered by Jekyll via GitHub Pages. Jekyll processes Markdown through the Liquid template engine **before** converting it to HTML, which means any `{{` or `}}` sequence in a doc file is parsed as a Liquid variable — even inside backtick code spans.

**Never write bare `{{` or `}}` in docs.** This includes:
- JSX `sx` props: `sx={{ ... }}`
- Object literals: `{ key: { nested: value } }`
- Any double-brace construct in inline code or fenced code blocks

**Alternatives when documenting code patterns:**
- Describe the pattern in plain English instead of quoting JSX verbatim.
- If literal code is needed, wrap the block in `{% raw %}` / `{% endraw %}` tags — Jekyll strips these before rendering; they are invisible in the final output. (Note: they appear as literal text on GitHub.com's plain markdown view, so prefer plain-English descriptions in roadmap/changelog files and reserve `{% raw %}` for technical reference docs like DESIGN.md.)
- For single occurrences, split the braces with a zero-width space or describe the intent without the literal syntax.

This rule applies to: `docs/`, `README.md`, `CLAUDE.md`, and any other `.md` committed to the repo root or subdirectories.

### Changelog Notification (User-Impacting Changes)

When making **user-impacting changes** (new features, workflow changes, UI changes), update the in-app changelog:

1. Edit `frontend/src/changelog.json` — this is the **single source of truth**. The in-app `ChangelogNotification.tsx` dialog AND the backend `whats_new_service.py` daily digest email both read from this file, so they never drift apart.
2. **Always run `date` in the terminal first** to determine today's local date (default timezone: America/New_York, UTC-5 EST / UTC-4 EDT).
3. **Check whether today's date already has an entry** in `entries`. If it does, **add items to the existing sections** — do NOT create a new entry. Only create a new entry when no entry exists for today's date.
4. The top-level `version` and the entry's `version` field use format `YYYY.MM.DD`. The badge fires whenever the top-level `version` string changes from the value the user last saw. **Bump the suffix** (`b`, `c`, ...) any time you add changelog items to a version the user has already seen — i.e., the badge has already appeared and been cleared for the current version. Do not bump on every commit; only bump when users need to be notified of new content they haven't seen yet.
5. **Use only these four section titles and matching types — no others**, listed in display order:
   - `"Branding"` + `"type": "branding"`
   - `"New Features"` + `"type": "feature"`
   - `"Improvements"` + `"type": "improvement"`
   - `"Bug Fixes"` + `"type": "bugfix"`
   Put the feature name in the item text, not in the section title. Branding
   leads because a new logo or look is the most visible change a user sees
   (Brad, 2026-09-27). The dialog, its PDF export and the What's New email sort
   sections by type (`ChangelogNotification.tsx::SECTION_PRIORITY`,
   `email/digest.py::type_priority`), so keep the JSON in the same order too.
6. Each entry's `sections` array: `{ title, type, items: [{ text, userImpact? }] }`. Mark `userImpact: true` on items that directly affect user workflow.

### Changelog Item Format

Every changelog item must follow this pattern — no exceptions:

```
Category: Short label — Full sentence explaining what changed and why the user benefits.
```

**Rules:**

- **Category is always required.** Use the area of the app or scope the change affects: `Mobile`, `Profile`, `Archived Nets`, `Net View`, `Schedule`, `Admin`, `Check-in`, `Changelog PDF`, etc. Never write an item without a category prefix.
- **Use a colon** (not an em-dash) to separate the category from the label. `Profile: Net history` not `Profile — Net history`.
- **Always include the why.** The sentence after the dash answers: what can the user now do, or what problem went away? If it only says what changed technically and not why it helps, rewrite it.
- **Write for operators, not developers.** Forbidden terms: "drill-down", "component", "endpoint", "schema", "refactor", "overflow", "boolean flag", "modal". Use plain language: "your past nets", "the list narrows", "you can now jump to".
- **Group related changes under one item** when they serve the same user goal. Three UI changes that all help the user find past nets belong together, not as three separate entries.

### What NOT to log (as important as the format)

The changelog is a summary of what changed **for the user**, not a record of what we did. Three rules keep an entry readable:

1. **Never log a defect we introduced and fixed before it reached users.** If a redesign broke hover colors, dark mode, and a layout, and all three were fixed in the same release cycle, the net effect on the user is zero. Listing them reads as "we broke five things" and buries the changes that actually matter. They belong in git history. Only log a bug that users could actually hit in a released version.
2. **One user goal = one item**, no matter how many commits, files, or days it took. Labels on card buttons, splitting the staff row, and the wide-card layout are one item ("Redesigned card buttons"), not three.
3. **Nothing the user cannot perceive.** No "Under the Hood", no dependency bumps, no internal cleanups, no changelog-about-the-changelog. If you cannot finish the sentence "so you can now..." or "so that problem is gone", leave it out.

Before writing an entry, read it back as a user: if a reader would skim it, consolidate. An entry of 20+ items for one piece of work always means rules 1-3 were skipped. For reference, the 2026-07-28 UI/UX overhaul was written up as 24 items across two entries and consolidated down to 9 in one.

### Write to the theme, not the pieces

Rule 2 above says one user goal is one item. In practice the goal gets lost
because each piece of work is drafted as it finishes. Draft from the top down
instead:

1. **Name the theme first.** Before writing any item, say in one phrase what
   the day's changes add up to for a user ("reports put the net first"). Every
   change that serves that theme is one item, even when it spans formats (PDF
   and PNG), pages (a net's report and its statistics page), or several
   deploys in one day. Layout, page numbers, and images are slices of the
   theme, not items of their own.
2. **Say whether it's new or better.** Before choosing a verb, check whether
   users already had the thing. Something they already had is worded as an
   improvement ("now carry the net's logo", "waste less space", "fit a feed
   without cropping"). It is never announced as if it just arrived. A new
   capability is the only thing that "now lets you".
3. **Lead with the outcome, then the visible changes.** The label names the
   outcome ("Your net comes first"). The sentence names what a user will see,
   in their words. Leave out the mechanics that produced it, like aspect
   ratios, palettes, or which page renders what.
4. **Fold same-day follow-ups into what already shipped.** When more work on
   the theme lands after the entry went out, rewrite the shipped item to cover
   it and bump the version suffix. Don't append a second item beside it.
   Shipped wording is not frozen.

The 2026-09-26 report work is the reference case. It was first drafted as
three items: "Your net leads the report" (the PDF layout), "Numbered pages",
and "Images ready for social media". The last one also read as a new feature,
though Export PNG already existed. Brad pointed out the first two were the
same thing, and that all three were one theme: improving the reports and
putting the net first. It shipped as one item, "Reports: Your net comes
first", covering the PDF, its page numbers, the social images, and the
statistics page's exports. The real bug fixed alongside it stayed its own
item under Bug Fixes.

**In `CHANGELOG.md`**, the bold portion wraps the `Category: Label`, and a ` — ` separates it from the explanatory sentence:

```
* **Category: Label** — Sentence explaining the benefit.
```

**In `changelog.json`**, the entire item is one plain string in the same format:

```
"Category: Label — sentence explaining the benefit."
```

Both files must be updated together and must tell the same story.

**Exception: admin-only changes go in `docs/CHANGELOG.md` only.** A change only an
administrator sees (admin tools, admin mode, Admin panel settings) is never added to
`changelog.json`, so it raises no badge and sends no What's New email. If the change
also affects what end users see or do, it is not admin-only: it goes in both files
(Brad, 2026-11-19, for admin mode).

**Documentation changes readers would notice get a changelog item** (Brad, 2026-12-02):
a new page or section, new figures or icons, or a page corrected. Use the category
`Docs:` under Improvements, or Bug Fixes when a page was wrong. Typo fixes and
developer-only docs (`DEVELOPMENT.md`, `docs/concepts/`, this file) stay out. This
counts as perceivable for rule 3 under "What NOT to log".

**Always get Brad's approval on changelog wording before it ships.** Draft the
items, show them to Brad as plain text in the conversation, and commit or deploy
them only after he approves. This applies to every item in
`changelog.json`/`CHANGELOG.md`, because what reaches `main` reaches every user's
badge and the What's New email. Two things to check in every draft:
- **Get the section right.** A fix for something that should already have worked
  goes under Bug Fixes, not Improvements, even when the fix gives someone access
  they didn't have before.
- **Don't write anything that sounds like a security change when it isn't one.**
  Say what was wrong and that it now matches everything else ("the CSV export now
  follows the same rule as the other reports"), not "anyone, even signed-out
  visitors, can now...".

This rule was added 2026-09-25, after two items shipped without review. One was
filed under Improvements when it was a bug fix, and its wording announced the fix
as newly opening access to anyone.

Users see a red badge on the info icon (lower-left) until they view the changelog. The badge only reappears when the top-level `version` string changes, so only bump it when deploying user-facing changes. Subscribed users (Profile → "What's New emails") also receive a consolidated 8 AM email digest the morning after a release.

### Development Workflow

Brad approves twice: the plan (with its changelog wording) and production.
Three scripts carry everything between, so a deploy is never typed out by
hand (Brad, 2026-12-05). Read a script before changing what it does.

1. **Plan.** One message: the plan, risks, which tool/model/effort does each
   piece (global `CLAUDE.md` "Choosing who does the work"), and the draft
   changelog items. Wait for approval.
2. **Build.** Small fixes on `main`. A migration or a multi-part feature goes
   on `feature/<name>` (see "Long-Running Feature Branches"). Update the
   audience-path docs in the same change.
3. **Check:** `scripts/check-all.sh` (backend tests, frontend typecheck, lint
   and tests, docs checker; `--quick` skips the backend suite while
   iterating). Add the real-data smoke test below when the change assumes
   something about existing rows.
4. **Beta:** commit, push, then `scripts/deploy-beta.sh [branch]`. It checks
   out the branch, backs up the database and runs only the migrations the
   update adds, restarts the backend and rebuilds the frontend only when
   those changed, and checks `version.json`.
5. **Show Brad.** Capture the changed screens and any PDF on beta, **read them
   for accuracy first** (counts, struck or missing marks, layout, screen vs
   PDF), say what was checked and found, then send them. Automated tests
   don't see the PDF: on 2026-12-05 the renderings caught an ICS-309 strike
   that never reached the PDF, and Brad caught a count that included a
   deleted row.
6. **Production:** after Brad approves, `scripts/deploy-prod.sh [branch]`. It
   stops on a live net or an active user, merges the branch, runs
   `check-all.sh` on the merged code, pushes, backs up production's database
   and runs only the new migrations, builds the frontend with production's
   own `VITE_API_URL`, ships it, checks the live `version.json` and bundle,
   restarts the backend only when needed, brings beta to the same `main`,
   and finishes with `scripts/check-prod-live.sh`: service active, checkout
   at the commit, `/api/health` and `/api/nets/` (database) answering 200,
   home page, `version.json` and bundle correct, and no traceback, ERROR or
   5xx in the backend log since the deploy began. Run that script on its
   own any time to confirm production is healthy. **Deploy by default once approved**; when Brad says "hold prod",
   stop at beta and wait for him.

The manual commands further down (Production, Beta) are what the scripts
run, kept for when a script fails partway and a step has to be finished by
hand.

### Why This Matters
- Direct SCP to servers causes drift between repo and deployed code
- Production deploys via `git pull` - if repo is stale, wrong code gets deployed
- Keeps full history of changes for rollback if needed

### Real-Data Smoke Testing (Before Promoting a Data-Assumption Change to Prod)

Unit tests build their own fixtures, which means the developer controls the data shape — so a
test can only catch a bad assumption ("there's at most one active X per Y") if the developer
happens to construct a fixture that violates it. Production data routinely doesn't match a
clean mental model. **A pytest pass against synthetic fixtures is not evidence a data-shape
assumption is safe against production's actual rows.**

Concrete incident (2026-09-03): a new eligibility check used `scalar_one_or_none()` to test "does
an active NCS already exist on this net" — correct against every hand-built test fixture (which
never had more than one), but wrong against real data, where 18 production nets already had 2+
simultaneous active NCS roles (a legitimate pattern, not corrupt data — see net 15's multi-desk
SKYWARN exercise). `GET /nets/{id}` 500'd for all 18 nets for about 3.5 hours before a user report
caught it. Two unit tests with clean fixtures and a UI screenshot of one unrelated net had already
been called "tested on beta" — neither ever exercised the real duplicate-row shape sitting in
beta's own database the whole time.

**When to run this step**: any backend change to a function whose logic depends on how many rows
match a query, whether a field is ever null, or similar "this should always be true of the data"
assumptions — not routine feature work with no such assumption.

**How**: write a short throwaway script (see the pattern below) that imports the real function and
runs it against every relevant row already in beta's `ectlogger.db` (not a temp/in-memory test
DB), catching and reporting any exception instead of raising on first failure. Run it, read the
output, then discard the script — it doesn't need to become a permanent test suite member unless
the same assumption is worth guarding going forward with a real pytest case (do that too, as
happened here — see `backend/tests/test_ncs_auto_grant_gate.py`).

```python
# Adapt per-change: import the real function, iterate the real rows it touches,
# run it, and collect exceptions instead of stopping at the first one.
import asyncio, sys
sys.path.insert(0, "/home/bradb/ectlogger/backend")  # beta's actual backend path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from app.models import Net, NetRole                       # whatever the function touches
from app.permissions import is_eligible_for_ncs_auto_grant  # the function under test

async def main():
    engine = create_async_engine("sqlite+aiosqlite:////home/bradb/ectlogger/backend/ectlogger.db")
    errors = []
    async with AsyncSession(engine) as db:
        nets = (await db.execute(select(Net))).scalars().all()
        for net in nets:
            user_ids = (await db.execute(
                select(NetRole.user_id).where(NetRole.net_id == net.id).distinct()
            )).scalars().all()
            for user_id in user_ids:
                try:
                    await is_eligible_for_ncs_auto_grant(db, net, user_id)
                except Exception as e:
                    errors.append((net.id, net.name, user_id, repr(e)))
    print(f"{len(errors)} errors" if errors else "No errors.")
    for e in errors: print(e)

asyncio.run(main())
```

Run the same check against production's own database (read-only, no writes — it just calls the
function and reports exceptions) as part of the pre-deploy safety check, before restarting the
production service, since beta's copy can itself be stale (see "Refreshing beta's database from
production" below) and production can have rows beta doesn't have yet.

**For a plain SQL question about production (diagnosing a report), use
`scripts/prod-db-ro "SELECT ..."`** rather than a hand-written `ssh` one-liner. It
opens the database read-only and an SQLite authorizer refuses everything but reads
(writes, ATTACH, and PRAGMAs other than schema lookups), one statement per call. The
agent's auto-mode safety check refuses raw `ssh` reads of production unpredictably
and never lets the agent grant itself access, so Brad allowed this one script by its
absolute path in `.claude/settings.local.json` (2026-10-28). Keep it read-only: a
script on that allow rule that could write would skip the check entirely.

### Long-Running Feature Branches (Substantial Roadmap Items)

For a multi-phase roadmap feature (the kind with its own "Design questions to resolve" list and a multi-agent **Model:** line, e.g. Assisted Traffic Handling, MFA/TOTP, Teams), don't build directly on `main`:

1. **Create a dedicated branch** (`feature/<short-name>`) off `main` for the whole feature. All phases of the feature land as commits on this branch.
2. **Test on beta from the branch** until the feature is confirmed working there. Do not merge to `main` — and therefore never deploy to production — until beta confirms it.
3. **Merge to `main` and deploy to production only once beta confirms it.** This is the same beta-before-prod discipline already used for regular changes, just held at the branch level instead of per-commit.
4. **Changelog dates reflect the actual production release date, not the build date.** While work is happening on the feature branch (including on beta), do **not** add entries to `docs/CHANGELOG.md` or `frontend/src/changelog.json` yet. Write those entries when the branch is merged to `main` and deployed to production, dated (and versioned `YYYY.MM.DD`) for that actual deploy day — never backdated to whenever the commits were authored on the branch.
5. **Bug fixes made to get the feature shippable are not separate changelog items.** Any bug fixed while developing or stabilizing the feature branch — whether it's a defect the feature branch introduced or a pre-existing bug found along the way — gets folded into normal development and is not logged as its own changelog entry once the feature ships. Only the feature's user-facing capability is logged. (This extends the existing "never log a defect we introduced and fixed before it reached users" changelog rule to cover incidental bug fixes generally, not just self-introduced ones, for the duration of a feature branch.)

## Deployment Environments

### Production (app.ectlogger.us)
- **Host**: `ectlogger@app.ectlogger.us`
- **Python**: 3.11.2
- **Path**: `~/ectlogger`
- **Frontend**: Static files in `frontend/dist/` served by **Caddy**
- **Backend**: uvicorn on port 8001 (no auto-reload)
- **Reverse Proxy**: Caddy handles HTTPS, routes `/api/*` and `/ws/*` to backend
- **Service control**: passwordless sudo is configured for these exact commands:
  - `/usr/bin/systemctl restart ectlogger`
  - `/usr/bin/systemctl is-active ectlogger`
  - `/usr/bin/systemctl status ectlogger`
- **Pre-deploy safety check (required, every time)**: a production deploy restarts the backend,
  which drops in-flight WebSocket connections and briefly interrupts the API — never do this
  while a net is live or while a real user is actively on the site. Before touching production
  (merging to `main` with intent to deploy, or restarting the service), check both:
  ```bash
  ssh ectlogger@app.ectlogger.us "cd ~/ectlogger && python3 -c \"
  import sqlite3
  conn = sqlite3.connect('backend/ectlogger.db')
  cur = conn.cursor()
  cur.execute(\\\"SELECT id, name, status FROM nets WHERE UPPER(status) IN ('ACTIVE','LOBBY')\\\")
  print('Active/lobby nets:', cur.fetchall())
  cur.execute(\\\"SELECT callsign, last_active FROM users WHERE last_active > datetime('now', '-15 minutes') AND callsign != 'KC1JMH' ORDER BY last_active DESC\\\")
  print('Users active in last 15 min (excluding the developer):', cur.fetchall())
  \""
  ```
  **`UPPER(status)`, not `status`.** `Net.status` is a SQLAlchemy `Enum(NetStatus)`, which
  stores the member *name* (`ACTIVE`, `LOBBY`) and not the lower-case value the Python enum
  carries, and SQLite compares strings case-sensitively. This query read
  `status IN ('active','lobby')` until 2026-09-19, so it matched nothing and printed an empty
  list no matter what was running — the half of the check that exists specifically to protect
  people quietly monitoring a live net was answering "all clear" unconditionally. Same defect
  class as the lower-case `NetRole.role` literals fixed the same day; see "Role names are upper
  case" above. `UPPER()` is used rather than the correct literal so the check keeps working
  whichever way a future migration stores it.

  `KC1JMH` is the developer's own account — its activity is this workflow running, not a real
  user, so it's excluded from the user-activity check (it's still caught by the active-net check
  if it's actually running a net). If the net query returns any rows, or the user query returns
  anyone else, hold off — deploy to beta only and confirm timing with the user before touching
  prod. This applies even to changes that were already approved/tested; approval to ship isn't
  approval to ship at any specific moment.

  **What each half of that check actually means.** The two queries answer different questions and
  neither replaces the other:
  - **Active/lobby nets** is the one that protects people *quietly watching a net*. Someone
    monitoring a net may click nothing for an hour and still be very much present, so a live net
    is a hard stop on its own, regardless of what `last_active` says about anyone.
  - **`last_active`** means "this operator did something deliberate", not "has a tab open".
    Automatic polls send `X-Background-Request: 1` and are deliberately excluded from it
    (`backend/app/dependencies.py`), so an idle tab parked on the dashboard no longer keeps a
    user looking permanently active. Before this, one real user (`W1CPR`) showed as
    active-within-the-minute continuously from the day they registered, which made this check
    useless — it was reporting an open browser tab, not a person. **Never "fix" a future version
    of this by stamping `last_active` on polled endpoints again**; add the header to any new poll
    instead.
- **Deploy from GitHub**: use `scripts/deploy-prod.sh` (see "Development Workflow"); these are its steps, for finishing by hand when it fails partway:
  ```bash
  # 1. Pull latest from GitHub
  ssh ectlogger@app.ectlogger.us "cd ~/ectlogger && git pull origin main"

  # 2. Build frontend on BETA (not production — see "Building the production
  #    frontend on beta" below for why), targeting production's own API URL,
  #    then ship the built dist/ over as a tarball:
  cd /home/bradb/ectlogger/frontend && git pull origin main
  VITE_API_URL=https://app.ectlogger.us/api npx vite build --outDir dist-prod
  tar czf /tmp/prod-dist.tar.gz -C dist-prod .
  scp /tmp/prod-dist.tar.gz ectlogger@app.ectlogger.us:/tmp/prod-dist.tar.gz
  ssh ectlogger@app.ectlogger.us "cd ~/ectlogger/frontend && rm -rf dist && mkdir dist && tar xzf /tmp/prod-dist.tar.gz -C dist && rm /tmp/prod-dist.tar.gz"
  rm -rf /home/bradb/ectlogger/frontend/dist-prod /tmp/prod-dist.tar.gz

  # 2b. ALWAYS confirm the build actually produced a page, and that
  #     version.json is real JSON with the right commit, not an SPA fallback:
  ssh ectlogger@app.ectlogger.us "ls ~/ectlogger/frontend/dist/index.html ~/ectlogger/frontend/dist/assets/ && cat ~/ectlogger/frontend/dist/version.json"
  curl -s https://app.ectlogger.us/version.json   # must print {"buildId":"<prod HEAD>"}, not HTML

  # 3. Restart backend (for backend changes and migrations)
  ssh ectlogger@app.ectlogger.us "sudo -n /usr/bin/systemctl restart ectlogger"

  # 4. Verify
  ssh ectlogger@app.ectlogger.us "sudo -n /usr/bin/systemctl is-active ectlogger"
  ssh ectlogger@app.ectlogger.us "sudo -n /usr/bin/systemctl status ectlogger"
  ssh ectlogger@app.ectlogger.us "cd ~/ectlogger && git log --oneline -3"
  ```
- **Deploy verification**: after every deploy, confirm prod git log matches local with `ssh ectlogger@app.ectlogger.us "cd ~/ectlogger && git log --oneline -3"`.
- **Building the production frontend on beta, not production (standard since 2026-09-15).**
  Beta has plenty of RAM; production is a memory-constrained 1.8 GB VPS with no swap where the
  build itself was repeatedly OOM-killed (see the heap-cap incident history below — by
  2026-09-15 even `--max-old-space-size=1024` was killed at "rendering chunks" and lower caps
  hit V8's own heap-limit abort even earlier, with the site fully down — no `dist/index.html`
  at all — the whole time). Building on beta and shipping the artifact over avoids the OOM
  entirely and stops loading production's CPU/RAM for every frontend deploy.
  **The one thing that must not be skipped: override `VITE_API_URL` (and any other `VITE_*`
  env var) to production's own value when building.** Vite bakes `import.meta.env.VITE_*`
  values into the JS bundle at build time from whatever `.env` is present on the machine doing
  the build — beta's `.env` points at `https://ectbeta.lynwood.us/api`. A first attempt at this
  workflow (before 2026-09-15) copied a build made with beta's own `.env` straight to
  production, which shipped a bundle that called beta's API from production's origin and broke
  the site (CORS/wrong-backend errors) despite `dist/index.html` looking completely normal.
  Always pass `VITE_API_URL=https://app.ectlogger.us/api` (production's value from its own
  `frontend/.env`, check it hasn't changed) explicitly on the build command — never rely on
  beta's `.env` being right for a production build. `VITE_ALLOWED_HOSTS` does NOT need this
  treatment: it's only consumed by `vite.config.ts`'s dev/preview `server`/`preview` blocks,
  never baked into the built client bundle, and production serves the static build via Caddy
  (never `vite preview`), so it's irrelevant to the artifact being shipped.
  Build into `--outDir dist-prod` (not the default `dist/`) so this doesn't clobber beta's own
  live `vite preview` build. `writeVersionFile` in `vite.config.ts` reads the resolved
  `build.outDir` via `configResolved` (fixed 2026-09-15 — it used to hardcode `dist/version.json`
  regardless of `--outDir`, which silently omitted `version.json` from a custom-outDir build),
  so `dist-prod/version.json` is written automatically; no manual copy step needed. Always still
  do the 2b content-check above before considering the deploy done — a bundle built with the
  wrong API URL still produces a normal-looking `index.html` and a 200 status.
- **A killed frontend build takes the whole site down (happened 2026-09-03).** Production
  has 1880 MB RAM and **no swap**, and the bundle is ~2.9 MB unminified-chunk sized, so
  `npm run build` can be OOM-killed during "rendering chunks". Vite **empties `dist/`
  before it writes anything**, so a killed build leaves `dist/` with no `index.html` at
  all and Caddy serves nothing — a full outage, from a command whose only symptom was the
  single word `Killed` at the end of otherwise-normal build output. Always build with the
  current heap cap below and always verify `dist/index.html` exists afterward. If a build is
  ever killed, **re-run it immediately** — the site is down until one completes. Never walk
  away from a production build without checking its last lines. Adding swap to the host is
  tracked as Milestone 0.8 in [`docs/ROADMAP.md`](../docs/ROADMAP.md) — it needs an
  interactive sudo password, so it is Brad's task, not the agent's. Once swap is live, keep
  the heap cap and the post-build check anyway.
- **The working heap cap has already needed lowering once (2026-09-08).** A same-day deploy
  hit three consecutive `Killed` builds at `--max-old-space-size=1024` (the value that had
  worked on retry every previous time) with 1.2 GB free at rest per `free -m` — the transient
  peak during "rendering chunks" is now exceeding what it used to. A fourth attempt at
  `--max-old-space-size=896` succeeded first try. Likely cause: another app (`mepn`, ~120 MB
  RSS) now shares this host and wasn't part of the original 1.8 GB budget the 1024 cap was
  tuned against, and/or the bundle has grown since. **Current default is 896** (updated in the
  deploy command above); if builds start failing at 896 too, try a lower value before assuming
  something else broke, and treat that as another signal to prioritize Milestone 0.8 (swap) or
  finally code-split the bundle rather than keep chasing the cap downward indefinitely.
- **A build can also be killed LATE, which looks like success (happened 2026-09-03, second
  incident the same day).** `vite.config.ts` now sets `build.reportCompressedSize: false`
  because the gzip-size report was the build's peak-memory moment and got killed even at
  `--max-old-space-size=1024`. **Never turn that back on.** The lesson is the failure
  shape, not the setting: the kill landed *after* every chunk was written, so `dist/` had
  `index.html`, correct assets, a correct on-disk size, and the site served **200** — but
  `writeVersionFile`'s `closeBundle` hook runs after the size report, so `dist/version.json`
  was never written. Caddy's `try_files {path} /index.html` then answered `/version.json`
  with **index.html at HTTP 200**, so update detection was silently dead for every open tab
  while every check short of reading the body passed. When verifying a deploy, check
  `version.json`'s **content**, not its status code:
  `curl -s https://app.ectlogger.us/version.json` must print `{"buildId":"<prod HEAD>"}`,
  not HTML. A 200 from an SPA-fallback host proves nothing about whether a file exists.

### Beta (ectbeta.lynwood.us)
- **Host**: `10.6.26.3` (`bradb@10.6.26.3`) — **NOT an SSH target.** This is the
  same LXC container this coding session already runs in, as the same user
  (`bradb`). Do not `ssh` here; it will fail (key not authorized) or, worse,
  loop back to this same session. Run every beta command directly, exactly
  like Alpha/Production commands but without the `ssh <host>` prefix. The
  address is listed only so it's recognizable in logs/configs — never dial it.
- **Python**: 3.13
- **Purpose**: Testing new features before production deployment
- **Note**: Deploy new/incomplete features to beta ONLY until tested and confirmed working
- **Path**: `/home/bradb/ectlogger`
- **Frontend**: `vite preview` serving a static build on port 3000 — **not** a dev server. No HMR, no live reload. Confirmed 2026-07-28 via `ps aux` (`vite preview --host 0.0.0.0 --port 3000`). `npm run build` is REQUIRED after every frontend change, exactly like production — a plain `git pull` is not enough for frontend changes to appear.
- **Backend**: uvicorn on port 8000 (with auto-reload)
- **Deploy from GitHub**: use `scripts/deploy-beta.sh [branch]`; these are its steps:
  ```bash
  # First commit and push locally, then pull on beta
  # Note: beta is an LXC container on the same host — commands run directly, no SSH needed
  cd /home/bradb/ectlogger && git pull origin main

  # Build frontend (REQUIRED after any frontend change — git pull alone is not enough)
  cd /home/bradb/ectlogger/frontend && npm run build

  # Restart backend (passwordless sudo configured for these exact commands)
  sudo -n systemctl restart ectlogger
  sudo -n systemctl is-active ectlogger
  ```
- **Sudo**: passwordless sudo configured for `stop`, `start`, `restart`, `is-active`, `status` on the `ectlogger` service via `/etc/sudoers.d/ectlogger`. Use `sudo -n` (non-interactive).
- **Email**: two independent guards, and **both must stay in place**. `EMAIL_ENABLED=false` in `.env` makes every send a logged no-op before any connection is attempted, and `SMTP_HOST=127.0.0.1` makes connections fail anyway. Never set `EMAIL_ENABLED=true` on beta or alpha without the user explicitly asking — beta's database holds real user addresses. See `docs/DEVELOPMENT.md` "Enabling and disabling outbound email" for the temporary-enable procedure.
- **Database**: SQLite at `/home/bradb/ectlogger/backend/ectlogger.db`

#### Keeping beta's Python packages at or ahead of production

**Always upgrade beta when any Python package there is older than production's
(Brad, 2026-10-01).** `requirements.txt` sets minimums only (`fastapi>=0.104.0`),
so each venv keeps whatever it last installed, and beta silently fell behind:
FastAPI 0.121.3 on beta against 0.123.4 on production. FastAPI 0.122 changed a
missing bearer token from 403 to 401, so two tests failed on beta only, and
beta was not testing what production runs. Compare before any beta test whose
result you will rely on, and whenever a beta-only failure appears:

```bash
/home/bradb/ectlogger/backend/venv/bin/pip freeze | sort > /tmp/beta.txt
ssh ectlogger@app.ectlogger.us "~/ectlogger/backend/venv/bin/pip freeze" | sort > /tmp/prod.txt
diff /tmp/beta.txt /tmp/prod.txt
```

For each package where production's version is newer, install that exact version
on beta (`venv/bin/pip install "<pkg>==<prod version>"`), run `venv/bin/pip check`,
restart beta, and run the backend suite. Match production's version rather than
taking the latest, so beta tests what production runs. Beta being *ahead* is
fine (that is where an upgrade gets tested first); never downgrade production
to match beta. Packages that exist only on beta (pytest and friends) are
expected.

#### Refreshing beta's database from production

Beta has held a copy of production's database since 2026-08-11 (see `docs/DEVELOPMENT.md` if it
documents the original sync). It drifts further behind with every real production net, so
real-data smoke testing (above) against beta can silently miss rows that only exist in
production. Refresh it occasionally — there's no fixed schedule, just do it when beta feels stale
or before testing a change where recent data matters:

```bash
# 1. Back up beta's current DB first (never overwrite without a restorable copy)
cp /home/bradb/ectlogger/backend/ectlogger.db \
   /home/bradb/ectlogger/backend/ectlogger.db.bak-$(date +%Y%m%d)

# 2. Copy production's DB down (small SQLite file, ~1MB as of 2026-09-03)
scp ectlogger@app.ectlogger.us:~/ectlogger/backend/ectlogger.db \
    /home/bradb/ectlogger/backend/ectlogger.db

# 3. Copy the uploaded files the database points at (net logos, profile
#    pictures, chat images, team files). tar's -k keeps beta's own files as they are.
for d in net_logos avatars chat_images team_library; do
  (mkdir -p /home/bradb/ectlogger/backend/data/$d && cd /home/bradb/ectlogger/backend/data/$d && \
   ssh ectlogger@app.ectlogger.us "cd ~/ectlogger/backend/data/$d && tar cf - ." | tar xkf - 2>/dev/null)
done

# 4. Restart beta's backend so it picks up the new file
sudo -n systemctl restart ectlogger
sudo -n systemctl is-active ectlogger
```

**Step 3 is not optional.** Until 2026-12-05 this procedure copied only the
database, so beta's nets pointed at logo files it never had and their cards
showed a blank placeholder. That read as a broken-logo bug, but production was
fine. The same gap left profile pictures and chat images missing.

**This carries real user PII to a second host** — same tradeoff already accepted for beta since
2026-08-11, not a new one, but worth remembering each time. `EMAIL_ENABLED=false` /
`SMTP_HOST=127.0.0.1` in beta's `.env` live outside the DB file, so a DB-only copy never touches
them — but never set `EMAIL_ENABLED=true` on beta regardless (see the Email note above). Don't
automate this on a cron/timer without the user asking for it explicitly — it's a manual,
occasional refresh, not standing infrastructure, per the same "confirm before recurring
actions that touch shared/production-derived state" judgment as any other production-adjacent
change.

### Alpha (10.6.26.6)
- **Host**: `bradb@10.6.26.6`
- **Python**: 3.13
- **Path**: `/home/bradb/ectlogger`
- **Purpose**: Feature testing before beta
- **Frontend**: documented as Vite dev server on port 3000, but beta's identical-sounding entry turned out to actually be `vite preview` (static build) — alpha was unreachable (`No route to host`) when this was checked 2026-07-28, so this line is unverified. Confirm with `ps aux | grep vite` before assuming HMR works here; if it's also `vite preview`, `npm run build` is required after frontend changes.
- **Backend**: uvicorn on port 8000 (with auto-reload)

### Local Development
- Local machine is the IDE with SSH access to the 3 environments above
- No servers run locally; all testing done on alpha/beta/production

## Database Migrations

**Schema changes are Alembic revisions** in `backend/alembic/versions/` since
2026-12-06. Never add a numbered script to `backend/migrations/`: those stop at
111 and stay only for databases older than that. Write a revision with
`alembic revision --autogenerate` against a **copy** of a current database,
then read it: on SQLite a type change copies with `CAST` (it turned a stored
date into `2026`) and a rebuilt table loses inline `ON DELETE`. The deploy
scripts run `backend/scripts/upgrade_db.py` (backup first) and install new
packages from `requirements.txt`; run it by hand only when a script fails
partway. `tests/test_alembic.py` fails when a model changes with no revision,
or two branches leave two heads (`alembic merge heads`). Full workflow, and
the SQLite differences `app/schema_compare.py` ignores: DEVELOPMENT.md
"Database Migrations".

**Note**: `migrate.sh` is for URL configuration, NOT database migrations.

Fresh installations get the current schema from `models.py` and are stamped
at the newest revision on first start.

## Always/Never Memory Protocol

This file (`copilot-instructions.md`) is the agent's persistent memory for this project.

- If the user says to **always** or **never** do something, treat it as an instruction to update this file with that rule.
- If an instruction is not written here, assume it may be forgotten in future sessions.
- Capture always/never rules as clear, testable directives.

## Definition of Done

A change is complete when:

- It solves the validated root cause (not just the symptom).
- The implementation follows DRY, SOLID, and KISS principles.
- User-facing behavior is clear and appropriate for the audience (net operators, NCS, ECT staff).
- **The documentation pages for its audience paths exist and are correct**, and
  `python3 scripts/check-docs.py` reports no problems. A user-facing change that
  updates no audience path is not done. See Documentation Requirements for the
  path table and the front-matter rules.
- Related documentation is updated (`docs/CHANGELOG.md`, `README.md`,
  `docs/DEVELOPMENT.md` as applicable).
- Known Issues, the walkthrough cards, and the Roadmap's "At a glance" table still
  match the app (see "Keeping Known Issues, the walkthrough, and the Roadmap current").
- If user-impacting: `ChangelogNotification.tsx` version is bumped and an entry is added.
- Changes are committed and pushed to GitHub before being deployed to any server.

---

## Baseline additions (from agents-baseline)

The following sections were appended from the cross-project
`agents-baseline` standard. Some may duplicate rules already present
above — prune or merge as you review.

### Phase / Milestone Completion Guardrail

Never mark a phase, milestone, or roadmap item "complete" without:

1. Reading the full requirement section top-to-bottom.
2. Checking for "pending", "planned", or "deferred" — if any remain,
   the phase is **not** complete.
3. Verifying each requirement: code exists, tests pass, docs match.
4. Asking the user "Ready to mark X complete?" before flipping the flag.
5. If in doubt, leave it "in progress" and summarize done vs pending.

This is a learned rule — phases tend to get auto-completed prematurely
on multi-part work. The guardrail is a deliberate checkpoint.

### Regression Check Policy

- **Before every commit**, mentally run `git diff --stat`. If deletions
  outnumber additions, or any single file is shrinking by more than ~50
  lines, **explicitly audit** that no shipped behavior is being removed.
- A single commit removing **200+ lines** from one file requires a
  written justification in the commit body.
- Before any large file rewrite, list the named features / API routes /
  exported functions present in that file, then confirm each one
  survives. Cross-reference against the Feature Registry.
- Run the full local test/lint suite after any multi-file change.
- After pushing, watch CI. A regression that goes green locally but red
  in CI is still a regression — fix forward, don't disable the check.

### Implementation Discipline

- Only make changes that are directly requested or clearly necessary.
- Don't add features, refactor code, or make "improvements" beyond scope.
- Don't add docstrings, comments, or type annotations to code you
  didn't change.
- Don't add error handling for scenarios that can't happen. Validate at
  system boundaries only.
- Don't create helpers or abstractions for one-time operations.

### Subagent Usage

- Prefer subagents (e.g., `Explore`) for read-only multi-step research
  to avoid cluttering the main conversation. Safe to call in parallel.
- Specify thoroughness explicitly (quick / medium / thorough).
- Subagents are stateless — give them complete context in the prompt
  and tell them exactly what to return.

### Validate Locally Before Pushing

- CI ping-pong (push → wait → fix → push) is the slowest feedback loop.
- If a toolchain is missing locally, install it once rather than
  firefighting per CI run.
- Symptom of falling into the trap: "fix one error, push, new error,
  fix, push" cycle. Stop and audit holistically.

### Output style defaults

- No emoji in code, comments, commit messages, or generated docs unless
  explicitly requested.
- No em-dashes in source code or generated text — use commas, periods,
  or parentheses.
- **Never frame a gap as something a person didn't do** (UI text, changelog,
  emails, docs). Write "the check-out wasn't recorded", never "nobody recorded
  it" or "they forgot": the second is accusatory (Brad, 2026-12-23). Examples in
  `docs/DOC-STYLE.md` "Plain wording".
- **No filler phrasing in anything a user reads** (UI text, docs, emails,
  changelog, figure captions). Brad, 2026-11-07: it reads as AI-generated and
  makes the app look cheap and untrusted. The patterns, word lists, before/after
  pairs and sources are in `docs/DOC-STYLE.md` "Plain wording", and
  `scripts/check-docs.py` enforces the never-list. Reread every new string
  against it before showing it to Brad.

### Feature Registry

Maintain a compact checklist of shipped user-facing features keyed to
their primary implementation files. Before any large refactor, verify
every row touching the affected file column is preserved. File paths
reflect the post-Milestone-0.4 split (backend router facades, frontend
`components/<page>/` + `hooks/`) — see `docs/DEVELOPMENT.md` for the
split patterns themselves.

| Feature | Key file(s) | Key identifiers |
|---|---|---|
| Net lifecycle (draft→scheduled→lobby→active→closed→archived, or draft/scheduled→cancelled) | `backend/app/routers/nets_core.py`, `nets_export.py`; `frontend/src/pages/NetView.tsx`, `hooks/useNetData.ts` | `NetStatus` enum (includes `CANCELLED`), `POST /nets/{id}/start`, `/close`, `/archive`, `/cancel`, `/restore` |
| Net cancellation (soft, reversible) | `backend/app/routers/nets_export.py::cancel_net`/`restore_net`; `backend/app/services/skip_dates.py::is_skipped_occurrence`; `frontend/src/pages/Dashboard.tsx` (Cancel/Delete dialog, Archived Nets list) | Cancelling a draft/scheduled net sets `NetStatus.CANCELLED` + `cancelled_at`/`cancel_reason` instead of deleting the row (was `DELETE /nets/{id}`, which made the reminder scheduler see "no net for this slot" and silently recreate it — reminder email included). Shows in Archived Nets tagged "Cancelled"; `Restore` returns it to Scheduled (if `scheduled_start_time` set) or Draft. `is_skipped_occurrence` (which also covers skip dates and rotation cancels) gates every reminder, auto-create and auto-lobby loop in `ncs_reminder_service.py` so a cancelled occurrence is never recreated or reminded about |
| Manual "Create Net" from a schedule | `backend/app/routers/templates_subscriptions.py::create_net_from_template` | `POST /templates/{id}/create-net`; copies `net_frequencies` — regressed once (2026-07) when this import broke silently, see `test_templates.py`. A cancelled occurrence for the slot is not treated as "already exists" — a manual click here creates a fresh net for it |
| Automatic scheduled net creation | `backend/app/ncs_reminder_service.py::_get_or_create_scheduled_net` | Settings come from `app/services/net_from_template.py::build_net_from_template`, shared with the manual Create path: it copies every column `Net` and `NetTemplate` share except `NOT_COPIED_FROM_TEMPLATE`, so never add a hand-written copy list back (the two lists drifted until 2026-09-27 and auto-created nets lost "Keep chat open after net"; `tests/test_net_from_template.py`). Background job; catches its own exceptions and returns `None` on failure — check logs, not just HTTP responses, when debugging. **An auto-created net with no NCS assigned is intended, not a bug** — `_assign_duty_ncs` pre-assigns only when the schedule has an NCS **rotation**; with no rotation the net (and its auto-opened lobby) deliberately starts unstaffed, because clubs routinely don't know who is available until the night of, and whoever shows up claims it by checking themselves in as NCS (any active `TemplateStaff` is eligible — see the Backup NCS / Logger self-grant row). Never "fix" this by pre-assigning staff at creation time; if staff can't take an unstaffed net, the bug is in eligibility, not here. Confirmed by the user 2026-09-18 after the net 95 investigation |
| Auto-open lobby before scheduled start | `backend/app/net_start.py`; `backend/app/ncs_reminder_service.py::_check_and_auto_open_lobbies`/`_find_lobby_candidates`; `routers/nets_core.py::start_net` (no-scheduled-time branch); `routers/templates_subscriptions.py::create_net_from_template` (one-time start-time override) | `auto_lobby_minutes` on both `NetTemplate` and `Net` (null = off, `0` = enabled with no offset). Recurring schedules, and a one-time net given a start time, use the background job. Ad-Hoc, and a one-time net left with no start time, have no time to count down from; for them the setting only decides whether the **Open lobby** button is offered. **Open lobby and Start net are separate endpoints and buttons** (`POST /nets/{id}/open-lobby`, `POST /nets/{id}/start`, sharing `nets_core.py::_begin_net`; frontend rule in `utils/netStart.ts`). Until 2026-09-27 `/start` chose LOBBY or ACTIVE from the clock, so "Start net" usually opened a lobby and managers moved start times earlier to get one; never re-merge them. Start before the scheduled time confirms first (`components/EarlyStartDialog.tsx`). The one-time start-time field (`CreateNetFromTemplateRequest.scheduled_start_time`) is independent of the lobby toggle; filling it in is what switches which of the two behaviors applies. Background job matches DRAFT and SCHEDULED nets, not just SCHEDULED. Interacts with `_find_stale_nets` (an auto-opened lobby nobody attended must still be archived) and with `send_net_start_notifications` (silent for a background auto-open, sent immediately for any manual Start) |
| Close now, send the log later (held log) | `backend/app/services/net_closure.py::close_net_and_notify(hold_log=)`/`send_net_log`, `routers/nets_core.py::close_net`/`send_held_log`, `services/net_log_hold.py` (daily reminder), `email/net_log_hold.py`; `frontend/src/utils/netLog.ts`, `components/netview/DraftLogBanner.tsx`, `NetControlDialogs.tsx` (close dialog) | `Net.log_held_since`/`log_held_by_user_id`/`log_hold_reminded_at` (migration 091). Brad, 2026-10-24 (SET net 137): close so stations stop checking in and chatting, finish the log (offline logs, off-net review), then send. While held: no closing email, net control (NCS/Logger/manager) may still add check-ins (`create_check_in`), chat has no grace window (`chat.py::chat_is_open`), archive is refused (`archive_net`) and skipped by the next-net auto-archive, the report masthead and statistics page say "Draft copy" (`DRAFT_LOG_NOTICE`), and the net's managers, schedule manager/co-managers and the closer get one reminder per 24 h. `POST /nets/{id}/send-log` (may_close_net) sends the same email the close would have, from the log as it stands, and clears the hold. Auto-close always sends. Gate UI on `isLogOpen`/`canArchiveNet`, never on raw status. Tests: `backend/tests/test_net_log_hold.py`, `frontend/src/utils/netLog.test.ts` |
| Corrections after the log is sent | `backend/app/services/log_corrections.py`, `services/frequency_merge.py`, `routers/check_ins.py`, `routers/can_hear.py`, `routers/coverage_sites.py`, `routers/nets_core.py`, `routers/nets_export.py` | Migration 109 adds `Net.log_sent_at`, `Net.log_revision` and `CheckInRevision`. Only document-field changes after sending count. One request atomically increments the net counter once, with one history row per affected check-in. Deleted check-ins retain their before snapshot. Check-in reads accept `revision` and redact historical values for guests; the revisions endpoint returns field names, not snapshots. CSV keeps its importable body and names its revision in the filename. Tests: `backend/tests/test_log_corrections.py`. |
| Check-out times for long stays nobody ended | `backend/app/services/long_stays.py`, `routers/long_stays.py`, `email/long_stays.py`, `routers/nets_core.py::close_net`, `ncs_reminder_service.py::_check_and_close_inactive_nets`; `frontend/src/hooks/useLongStays.ts`, `utils/longStays.ts`, `components/netview/LongStaysFields.tsx`, `LongStaysDialog.tsx`, `StayNotConfirmed.tsx` | `CheckIn.stay_confirmed_at`/`stay_confirmed_by_id`, `Net.long_stays_asked_at` (revision `0004_long_stays`), `NetActions.confirm_stays`. More than 12 hours with no check-out of its own is asked about in the Close dialog; blank answers never block closing, and send one email per net, ever. The suggested time is filled in only by a click. A copied check-out is worked out from the callsign's other rows, never a stored flag. **A net with no long stay closes exactly as before** (one small query, byte-identical email and exports). Nets closed before it shipped and imported logs are never emailed about or marked, but their list opens from Reports. Answering never emails the log again. See DEVELOPMENT.md "Long stays nobody ended". Tests: `backend/tests/test_long_stays.py`, `frontend/src/utils/longStays.test.ts` |
| Auto-close net after inactivity | `backend/app/ncs_reminder_service.py::_check_and_close_inactive_nets`/`_find_auto_close_candidates`/`_last_activity_at`; `backend/app/services/net_closure.py::close_net_and_notify`/`get_last_activity_at`/`compute_auto_close_at`; `routers/nets_core.py::get_net`; `frontend/src/components/create-net/BasicInfoTab.tsx`; `frontend/src/components/create-schedule/ScheduleTab.tsx`; `frontend/src/components/netview/AutoCloseWarningBanner.tsx`; `frontend/src/hooks/useNetWebSocket.ts` | `auto_close_after_minutes` on both `NetTemplate` and `Net` (null = off, the default; 15-1440 range enforced in `schemas.py`, UI only offers 60/120/180/240). Scoped to `NetStatus.ACTIVE` only (never LOBBY). Last activity = max of the net's `started_at`, every `CheckIn.updated_at`/`checked_in_at`, and every `ChatMessage.created_at` (`get_last_activity_at`, shared by the scheduler and the endpoint below so they never disagree) -- check-ins and chat both reset the clock, so a quiet-but-monitored net is never closed out from under someone. On threshold breach, posts a custom system chat message ("Net automatically closed after N hour(s) of inactivity.") then calls `close_net_and_notify(..., post_chat_message=False)` so the closure email/ICS-309 looks exactly like a normal manual close -- the auto-close reason lives only in the chat message, never in the email. `NetResponse.auto_close_at` (only populated by `get_net`, not the list view) is `compute_auto_close_at`'s last-activity-plus-timeout preview, driving a dismissible warning banner (`AutoCloseWarningBanner.tsx`) that NetView shows once within 15 minutes of that time -- dismissal is keyed to `auto_close_at` itself (same pattern as `UpdateAvailableBanner.tsx`'s `dismissedFor`/build id) so a check-in or chat message that pushes the deadline back out and later drifts back into the window reopens it rather than staying dismissed. Since neither `check_in` nor `chat_message` WebSocket events otherwise refresh the `net` object, `useNetWebSocket.ts` takes an `autoCloseEnabled` flag (`net.auto_close_after_minutes != null`) and calls `fetchNet()` on both events only when it's true, so nets with the feature off (the default/common case) never pay for the extra fetch. History: added 2026-09-15 after net 92 (ME Dirigo Net) was left open for hours when NCS forgot to click Close; off by default since a long SKYWARN/ARES activation can legitimately go hours between check-ins. The warning banner followed the same day after net 94 ("Oops net") was opened on beta for testing and the user asked for advance warning before an auto-close fires. Tests: `backend/tests/test_net_auto_close.py` |
| Check-in CRUD + station rows | `backend/app/routers/check_ins.py`, `services/station_rows.py`, `services/station_place.py`, `routers/channel_marks.py`; `frontend/src/components/netview/CheckInTable.tsx`, `CheckInMobileList.tsx`, `StationChannels.tsx`, `StationTimeline.tsx`, `checkInActions.ts`, `utils/stationRows.ts` | Unified desktop/detached table (was 3 near-duplicate tables pre-0.4). One row per station per place (`station_place_key`), worked/listed/offline channel chips, a timeline of the rows behind it; row Delete removes them all, the timeline deletes one. `StationChannelMark` (migration 098). Coverage saves (can-hear, contacts, access) span `station_row_ids`, never one row. Statistics pages keep counting rows. **A heading sorts the viewer's own list** (`checkInListSort.ts`, `CheckInHeading.tsx`, GitHub #29): asc, desc, then back to the net's order (Callsign: whole call, then suffix); never saved, numbers stay from the net's order, reports and exports untouched. **The list follows arrivals only from its end** (`sneakInHighlight.ts::useFollowArrivals`, GitHub #28), never while a row is edited, a menu is open or the pointer just moved over it. Rows are memoized so typing stays quick on a big net: what the list draws comes from `hooks/useCheckInListData.ts` and its handlers from `hooks/useLatestHandlers.ts`; never pass it an inline function (DEVELOPMENT.md "Keeping the check-in list quick"). Tests: `backend/tests/test_station_rows.py`, `frontend/src/utils/stationRows.test.ts` |
| Check-ins without a connection (device queue) | `frontend/src/utils/checkInQueue.ts`, `components/CheckInQueueSender.tsx`, `components/netview/WaitingCheckInsChip.tsx`, `checkInActions.ts::submitCheckIn`; `backend/app/services/queued_check_ins.py`, `routers/check_ins.py::create_check_in`/`_merge_queued` | `CheckIn.client_id` (revision 0067), `queued_seconds`, response `merged`/`differences`. Log a check-in through `submitCheckIn`, never `checkInApi.create`, or it is lost when the link drops. Judged by the net's usual duplicate rule as of when it was typed (Brad, 2026-12-25: no number of minutes; the earlier time wins); a duplicate fills blanks and never overwrites the log. Only the account that typed an entry can see or send it. See DEVELOPMENT.md "Check-ins without a connection". Tests: `backend/tests/test_queued_check_ins.py`, `frontend/src/utils/checkInQueue.test.ts` |
| Check-in maps (live, report, statistics) | `frontend/src/hooks/useMappedCheckIns.ts` (the one pipeline); `utils/locationParser.ts` (parse/geocode), `utils/dualMap.ts` + `dualMap.test.ts` (cluster/overview split); consumers `components/CheckInMap.tsx`, `pages/NetReport.tsx`, `pages/NetStatistics.tsx`; `backend/app/routers/geocode.py` | **Which stations get mapped is decided in the hook, never in a consumer** -- checked-out stations ARE plotted (they took part in the net; the map records participation, not who is still on frequency), and there is NO cap on addresses geocoded (Nominatim rate limiting is serialized and cached server-side). All three consumers carried their own copy of this loop until 2026-09-18 and had drifted: the report filtered out CHECKED_OUT while the live map and statistics kept them, so `/nets/95/report` plotted 10 of net 95's 11 stations while `/statistics/nets/95` plotted 11 -- the user-reported bug. That filter was written as lowercase `'checked_out'` when the report map was added (`8d327d8`) and so never matched the DB's uppercase values; `8b06a94`, a commit titled "uppercase status comparisons", silently activated a filter that had never once fired. The statistics page separately still had a 10-address geocode cap already found and removed from the other two (station 11+ vanished with no indication), and `computeDualMapData` was copy-pasted into both pages. A consumer takes `mapped`/`unmapped`/`loading` from the hook and does not pre-filter `checkIns` on the way in; `CheckInMap` passes `enabled: open` since it stays mounted while closed. **Marker appearance is likewise central**: `utils/checkInMarkers.ts` holds the status/role palette, the role split (`getMarkerRoleIds`) and `buildMarkerLegend`; `utils/checkInMarkerIcon.ts` holds the Leaflet pin (split out only because the palette must stay DOM-free to be unit-testable -- Leaflet needs `window` at import). Never hardcode a marker color or hand-write a legend. The palette is keyed to `StationStatus` (`backend/app/models.py`) and nothing else: the two per-page copies it replaced colored invented statuses (`TACTICAL`/`MONITORING`/`CHECKING_OUT` on the report, `tactical`/`priority` on the live map) and so sent real ones to a default -- the report greyed `away`/`mobile`/`announcements`/`relay`, the live map drew `checked_out` in the checked-in green, and the report's legend named two statuses the app cannot produce while omitting every color actually on the map. `getMarkerRoleIds` also fixes two bugs in the derivation NetView hand-rolled: roles come back UPPERCASE so `r.role === 'Relay'` never matched (no relay station was ever colored, and its legend entry never appeared), and an un-filtered list ignores `is_active` so a station kept the NCS color after stepping down. Marker *shape* is deliberately not unified: the report/statistics SVG-in-`img` pin survives html2canvas export, the live map's CSS-rotated square does not. See `docs/DESIGN.md` "Check-in Map Markers" and `docs/DEVELOPMENT.md` "Check-in maps". Tests: `frontend/src/utils/checkInMarkers.test.ts`, `dualMap.test.ts` |
| NCS staff / rotation management | `backend/app/routers/ncs_rotation.py`, `ncs_schedule.py`; `frontend/src/components/NCSStaffModal.tsx` (parent) + `components/ncs-staff/*Tab.tsx` | `NCSRotationMember`, `TemplateStaff`, drag-reorder via `/ncs-rotation/members/reorder`. A swap changes its own date only, unless the manager picks "Move everyone down" (`NCSScheduleOverride.shifts_rotation`, revision `0005_swap_shifts`); never make that the default, since some clubs hold numbered weeks (tests: `test_swap_shifts_rotation.py`). "Trade dates" makes two linked swaps (`trade_date`). A new order can start on a later date (`NetTemplate.rotation_start_date`, `begin_rotation_edit` before every rotation change; tests: `test_rotation_start_date.py`). A net's staff are managed on its schedule only: in net context the dialog (and Edit Net's Net Staff tab) is read-only and opens the schedule's dialog on top via `ScheduleStaffButton`; swaps resync the already-created net (`resync_pending_duty_ncs`). The staff, rotation, schedule, next-NCS and override reads are **public** (guests open Staff from any schedule card), so their responses carry **no email address for anyone** and a guest gets first names via `public_display_name`. The `from_orm_with_user(s)` builders take a required `signed_in` argument so no caller can forget it. Until 2026-10-15 these returned every staff and rotation member's email and full name to signed-out requests (since Nov/Dec 2025). Tests: `backend/tests/test_staff_list_privacy.py` |
| Callsign-only staff, rotation and NCS credit (operators with no account yet) | `backend/app/services/callsign_people.py` (resolve, rename, claim, revert, invites); `routers/ncs_rotation.py`, `routers/nets_roles.py` (`/callsign-roles`), `routers/users.py` (`/callsign-claims`, ban revert); `services/ncs_attribution.py`; `email/team_invites.py`; `frontend/src/utils/staffPeople.ts`, `utils/stationRoles.ts`, `components/ncs-staff/AddStaffField.tsx`, `PlaceholderEditDialog.tsx`, `components/admin/CallsignClaimsSection.tsx` | `TemplateStaff`/`NCSRotationMember.user_id` nullable + `callsign`, `NetCallsignRole`, `CallsignClaim`, `TeamInvite` (migration 081). A callsign-only row grants nothing; `NetCallsignRole` is credit only and is **never** merged into `GET /nets/{id}/roles`. Never compare these `user_id` columns to a possibly-None value (`== None` is `IS NULL`, matching every callsign-only row), and never match two people or a role and a check-in on `user_id` alone (`samePerson`, `roleMatchesCheckIn`). Entries are taken over per schedule only when the account signs in with the address that schedule invited (`TeamInvite`) or a manager/co-manager links it; any other match (a profile edit) is a `held` `CallsignClaim` and grants nothing. Entries match **primary callsigns only** (`find_account_by_primary_callsign`): extra and GMRS callsigns aren't unique and anyone can type one. An invite is used up by its link. **Never auto-link on a typed callsign**: anybody can type one, and staff can edit the schedule. Linking, invites and co-manager changes need `can_manage_schedule_team`. Admins revert per claim; ban and delete revert all, and reverts resync pending duty NCS. See DEVELOPMENT.md "Operators without an account". Tests: `backend/tests/test_callsign_placeholders.py` |
| Schedule/template creation | `backend/app/routers/templates_core.py`, `templates_merge.py`, `templates_topics.py`; `frontend/src/pages/CreateSchedule.tsx` + `components/create-schedule/`, shared `components/forms/` | `NetTemplate`, `schedule_type`/`schedule_config` (local-time recurrence rule, see Date & Time Handling) |
| Schedule calendar (month view) | `backend/app/services/schedule_occurrences.py::get_occurrences` (shared with `routers/feeds.py`'s RSS feed); `routers/templates_calendar.py` (`GET /templates/calendar`, mounted before `templates_core` so `/{template_id}` doesn't capture it); `frontend/src/components/scheduler/ScheduleCalendar.tsx`, `utils/calendarGrid.ts` | Real `Net` rows for the past and already-created slots, projections **only from now forward** (never backdate `calculate_schedule_dates`), and a real row suppresses the projection within the scheduler's ±5 min slot window. Cancellations (`NetStatus.CANCELLED`, an override with no replacement) and skip dates render struck through, never omitted. Placed on the viewer's browser-local day, deliberately unlike reports. Nets with no recurring schedule go in the "Ad-hoc nets" list below the grid. The details popover reuses `Scheduler.tsx::renderScheduleCard`. See DEVELOPMENT.md "Schedule calendar". Tests: `backend/tests/test_schedule_occurrences.py`, `frontend/src/utils/calendarGrid.test.ts` |
| Schedule skip dates and the rotation's skip choice | `backend/app/services/skip_dates.py` (`is_skipped_occurrence`, `SkipSet`, `load_skip_set(s)`, rule math), `routers/templates_skip_dates.py`, `routers/ncs_schedule.py::compute_ncs_schedule` (`skips`), `ncs_reminder_service.py`, `services/distribution_list.py::send_due_list_reminders`, `services/schedule_occurrences.py`; `frontend/src/components/create-schedule/SkipDatesSection.tsx`, `utils/skipDates.ts`, `components/ncs-staff/NCSStaffRotationTab.tsx`, `NCSStaffScheduleTab.tsx` | `ScheduleSkipDate`, `NetTemplate.rotation_skip_mode`/`rotation_skip_mode_since` (migration 108). GitHub #25. **One check decides a skipped occurrence**: a skip rule on its local date, a rotation cancel (override with no replacement), or a CANCELLED net in the slot. Every scheduler loop asks `is_skipped_occurrence` (it replaced `_is_cancelled_occurrence`, which missed rotation cancels, so until 2026-12-03 a cancelled night was still auto-created and reminded about); nothing runs on its own on a skipped date, even for a hand-made net. Manual Create ignores skip dates. Every `compute_anchored_ncs_schedule` caller with a session passes `skips`. `sit_out` (default) advances the rotation as before (verified identical against production's rotations); `wait` holds it only for skipped dates on or after `rotation_skip_mode_since`, so switching never moves a date by itself. No built-in holiday sets (Brad: US and Canadian users, every list differs); managers build and copy their own. See DEVELOPMENT.md "Skip dates". Tests: `backend/tests/test_skip_dates.py`, `test_skip_dates_scheduler.py`, `frontend/src/utils/skipDates.test.ts` |
| Net creation (ad hoc) | `frontend/src/pages/CreateNet.tsx` + `components/create-net/` | Shares 4 form panels with CreateSchedule via `components/forms/` |
| Net/schedule logo upload, library, and reuse | `backend/app/utils.py::save_resized_logo`; `services/net_logos.py`; `routers/net_logos.py`; `routers/nets_core.py::upload_net_logo`, `routers/templates_core.py::upload_template_logo`; `frontend/src/components/NetLogoSection.tsx`, `components/logos/LogoLibraryDialog.tsx`, `UpdateOtherLogosDialog.tsx` | Files are named after their contents (`logo-<sha>.<ext>`) and shared: a schedule's nets point at its file, and **Choose Existing** (`POST /logos/apply`, only a logo already in use) points a net or schedule at any logo on the site. **Never unlink a logo by name or glob**; only `release_logo`, after commit, when no `Net`/`NetTemplate` still uses it. Until 2026-11-01 files were `net-{id}.*`/`template-{id}.*`, removed by glob, so replacing or removing a schedule's logo deleted or overwrote it under every past net from that schedule. After a replacement the manager is offered the other nets/schedules they can edit that still show the old one (`GET /logos/uses`). Saves back in whatever format was uploaded (PNG/JPEG/WebP): JPEG has no alpha channel, so normalizing to it flattened a transparent PNG onto black (fixed 2026-09-15); the format is read from `pil_image.format` *before* `ImageOps.exif_transpose`, which drops it when it rotates. The client-side crop (`NetLogoSection.tsx::getCroppedImg`) keeps PNG/WebP for the same reason. See DEVELOPMENT.md "Net and schedule logos". Tests: `backend/tests/test_logo_library.py`, `test_logo_upload_format.py` |
| Closing email sections (Reports tab) | `backend/app/services/report_sections.py` (catalogue, `resolve_sections`, `sections_for_recipient`), `email/net_logs.py` (shared Jinja partials, `build_*` vs `send_*`), `email/markdown.py`, `services/net_figures.py`, `services/closing_email_preview.py`, `routers/closing_email.py`; `frontend/src/components/forms/ReportsPanel.tsx`, `components/report/ExportSectionsDialog.tsx`, `utils/reportSections.ts`, `pages/NetReport.tsx` | `Net`/`NetTemplate.report_sections` (migration 101), a JSON list of section keys. **Null means never configured and must render exactly the email sent before the tab existed**: verified 2026-11-15 by rendering 284 closing emails from 142 real nets on main and on the branch, byte-identical. Keep that check for any change to the null path, comparing each email's text (`email/base.py::html_to_text`) rather than its bytes since 2026-12-01, when every email's CSS was inlined and the ICS-309 header became a table (201 real emails, 0 text differences). The key list lives once in the backend catalogue (`GET /api/report-sections`); the frontend never hard-codes labels. The first switch change saves every legacy key for the format, features off included, so turning a feature on later behaves as before. ICS-309 format: `ics309_log` in the resolved set, or the recipient's `notify_ics309`. Announcements are Markdown rendered by markdown-it-py and cleaned by nh3 to an email allowlist (no images, http/https/mailto links only); never pass them through unsanitized. Preview renders, never sends or writes, and needs edit permission. The report page follows the saved list (null shows all); the export picker is per file and never saved. Tests: `backend/tests/test_report_sections.py`, `frontend/src/utils/reportSections.test.ts` |
| Distribution list and sending the log again | `backend/app/services/distribution_list.py`, `services/net_closure.py::send_net_log`/`_send_list_copy`/`schedule_net_log`, `routers/nets_core.py::resend_log`, `email/reminders.py::send_list_reminder`, `email/base.py::get_distribution_list_footer`; `frontend/src/components/forms/DistributionListField.tsx`, `components/netview/ResendLogDialog.tsx` | `Net`/`NetTemplate.distribution_list`, `Net.list_reminder_sent_at` (migration 105). One group address (GitHub #15) that gets the reminder the day before and the log. Its copy is a guest's copy (`email_kwargs(redact=True)`: contact details scrubbed, no off-net log) with no unsubscribe link; never send it a member's copy. The address is returned only to people who can edit (`actions.edit`, template `can_manage`); others get `has_distribution_list`. Changes go in the activity log. **Email log again** (Reports menu, `may_close_net`): Me, Subscribers, Distribution list; group resends wait 10 minutes. See DEVELOPMENT.md "Distribution list and sending the log again". Tests: `backend/tests/test_distribution_list.py` |
| Net and schedule reports (masthead, logo accent, PDF page footers) | `frontend/src/components/report/*` (`ReportPaper`, `ReportMasthead`, `ReportFigures`, `ReportSectionTitle`, `ReportFooter`, `ReportAccent`); `pages/NetReport.tsx`, `pages/ScheduleStatistics.tsx`; `utils/pdfExport.ts::drawPageFooters`; `backend/app/logo_accent.py` | The net's logo and name lead every report; ECTLogger is only the footer credit. `logo_accent_colors` is derived from the logo file on each response (cached per mtime), never stored -- see DEVELOPMENT.md "Net and schedule reports" for why. Every accent comes from `ACCENT_PALETTE`, which `test_logo_accent.py` holds to 4.5:1 on white; grey/brown/yellow logos get `[]` and the report uses `DEFAULT_REPORT_ACCENT`. There is one net report: `NetStatistics.tsx`'s Export PDF and Export PNG open `/nets/{id}/report?export=pdf|png` rather than keeping layouts of their own. Social images are `SocialSummaryImages` (summary, split so no page exceeds 4:5) plus the report's own map block; the Graphs and Check-in Log per-section PNGs they replaced are gone. The schedule report's Net History and leaderboard tables are unbounded while exporting (they scroll on screen), or the PDF clips them. Every capture waits for the map's tiles to finish (`pdfExport.ts::waitForMapTiles`, 10 s cap); never go back to a fixed pause, which left grey squares in the PNG map whenever the tile server was slow (2026-10-15) |
| Backups (encrypted, scheduled, off-site, restore) | `backend/app/backup/` (`keys`, `archive`, `retention`, `schedule`, `targets`, `runner`, `monitor`, `process`); `backend/app/routers/backups.py`; `backend/scripts/backup.py`; `frontend/src/components/admin/AdminBackupsTab.tsx` + `components/admin/backups/` | `BackupSettings` (singleton), `BackupTarget`, `BackupRun` (migration 078). The passphrase is never stored: backups are age-encrypted to `key_recipient`, and the private key exists only passphrase-wrapped (`key_wrapped_identity`, and `ectlogger-backup-key-<fp>.age` beside the backups). The web service never builds/decrypts a backup itself; it starts the CLI (`backup/process.py`), which shares one `fcntl` lock with cron -- "running" means the lock is held, never a `running` row. `BACKUP_SCHEDULER` (`cron`/`internal`/`off`) and `BACKUP_DIR` are `.env`-only, never admin-editable. The overdue alert runs in the web service (`backup/monitor.py`) precisely because a dead cron entry is what it must catch. SFTP host keys are pinned; remote pruning is off by default. Downloads need a fresh TOTP code and email every admin. See DEVELOPMENT.md "Backups". Tests: `backend/tests/test_backups.py` |
| Weekly dependency check (pip-audit and npm audit, emailed to admins) | `backend/scripts/dependency_audit.py`, `app/services/dependency_audit.py`, `app/email/dependency_audit.py`, `scripts/dependency_audit_accepted.json`; `docs/admins/dependency-check.md` | Every Monday 7 AM Eastern from production's crontab (`0 12 * * 1`, UTC; Debian cron has no `CRON_TZ`). Recipients are every active admin via `backup.runner.admin_emails`. Sends every week: all clear, N advisories, or could not run (exit 2), each subject dated (`format_net_date`, America/New_York) so they do not thread. Python pins come from the running venv's metadata, audited by pip-audit from its own `~/ectlogger-audit-venv`; frontend from `npm audit --package-lock-only`. An accepted advisory needs id, package, reason and date in the JSON file and is listed apart, never counted. **Never public**: no GitHub issue, no page. Setup in DEVELOPMENT.md "Weekly dependency check". Tests: `backend/tests/test_dependency_audit.py` |
| Activity log (admin-only), security alerts, and self-service email change | `backend/app/audit.py` (`record_event`, `record_net_event`, `record_schedule_event`, `field_changes`, `forget_user`, `AuditPruneService`); `routers/audit.py`; `app/security_alerts.py`, `app/geoip.py`; `services/account_email.py`; `routers/auth.py` (`/auth/email-change/*`); `frontend/src/components/admin/AdminActivityTab.tsx`, `utils/activityLog.ts`, `pages/ConfirmEmailChange.tsx`, `components/profile/SecurityTab.tsx` | `AuditEvent` (migration 088, which folded in and dropped `admin_audit_log`). Any action that destroys a record, changes who may do what, or touches sign-in writes an event in the same transaction as the change; a new one needs a label in `activityLog.ts` (`tests/test_activity_log_labels.py` enforces it). IP and browser come from a context variable set in `main.py`'s middleware; they are blanked after 1 year, rows deleted after 3 (Brad, 2026-10-23). Readable by admins only, never net managers. Every `User.email` change goes through `apply_email_change`, which also moves `oauth_id`: a magic link is matched on `oauth_id` first, so changing only `email` left the old address able to sign in. Self-service change confirms from the new address and honours the admin Email padlock. **Security alerts** (`app/security_alerts.py`, `email/security_alerts.py`, migration 089) count activity-log events: failed sign-ins email the owner and admins, a station muted by several people emails admins only (never the station). Personal mutes are logged `private=True` with only `private_actor_code` for the muter, so they are counted and never named; never log a personal mute's actor. Each event's `location` comes from a local DB-IP Lite file (`app/geoip.py`); never call an online IP lookup service. See DEVELOPMENT.md "Activity log". Tests: `backend/tests/test_activity_log.py`, `test_security_alerts.py` |
| Backup sign-in addresses and account merge | `backend/app/services/account_email.py` (`find_user_by_email`, `email_in_use`, `account_addresses`, `make_backup_primary`), `services/account_merge.py` (`user_columns`, `merge_accounts`, `preview`), `services/account_duplicates.py` (`find_possible_duplicates`, `GET /users/duplicates`); `routers/auth.py` (`/auth/backup-emails/*`), `routers/users.py` (`/users/{id}/backup-emails`, `/users/{id}/merge`, `/merge-preview`); `frontend/src/components/profile/BackupEmailsSection.tsx`, `components/admin/BackupEmailsAdminSection.tsx`, `components/admin/MergeAccountDialog.tsx`, `pages/ConfirmEmailChange.tsx` (`kind=backup`) | `UserEmail` (migration 092). **Never look an account up by `User.email` alone** and never write a backup into `oauth_id`; one address belongs to one account across both columns, enforced only by `email_in_use`. Merge derives every account reference from the models' foreign keys, so a new `user_id`-style column must have a foreign key or `test_account_merge.py` fails. A primary callsign already held by another account gets `callsign_taken_message` (never the other address) and admins `alert.callsign_taken` (once a day per account), which links to the merge. A first name, a shared sign-in IP, or a /suffix-only callsign match never flags a duplicate pair on its own (clubs run per-station accounts like WS1EC/HF). Tests: `backend/tests/test_backup_emails.py`, `test_account_merge.py`, `test_account_duplicates.py`, `test_security_alerts.py` |
| Start Walkthrough (operator and net-control paths) | `frontend/src/components/WalkthroughModal.tsx`, `walkthroughSteps.ts` (+ `.test.ts`); launched from `Navbar.tsx` | Static cards, not a spotlight tour: a new user usually has no open net to point at. First sign-in (`User.walkthrough_seen` false) opens the operator path with "Next: running a net" at its end; Help > Start Walkthrough opens a chooser. Every card links its user-guide page, and the test fails if that page is gone. The Create a net card adds this instance's account-age and net-count limits from `GET /settings` (`netCreationLimitsText`), never hard-coded, and leaves them out for admins and early-access accounts. Keep the cards current (see "Keeping Known Issues, the walkthrough, and the Roadmap current") |
| Text messages (sign-up, deployments by text, replies) | `backend/app/services/texting.py`, `app/teams/texting.py`, `teams/callout_texts.py`, `routers/teams_texting.py`, `routers/texting.py`; `frontend/src/components/teams/MemberTexts.tsx`, `TextsAgreement.tsx`, `pages/Texting.tsx`, `components/admin/AdminTextingTab.tsx` | `TextingSettings` (Admin > Texting, never `.env`), `TextNumber`, `TextConsent`, `TextMessage`, `Team.texting_enabled` (revision 0061), `TextReply`, `Team.texting_limit` (0063). One Twilio account for the site, so STOP covers every team. Only the member agrees, on their own record; **`ok_to_text` is never consent**, and `teams/texting.py::agreed` is the only test of who may be texted, asked again at send time. The public `/texting`, `/texting/terms` and `/texting/privacy` pages are what Twilio reviews and share the member's own form component: keep the required words. See DEVELOPMENT.md "Teams: text messages". Tests: `backend/tests/test_teams_texting.py` |
| Support page (what the site costs, donations on Ko-fi) | `backend/app/routers/support.py`, `services/support.py`; `frontend/src/pages/Support.tsx`, `components/admin/AdminSupportTab.tsx`, `utils/support.ts`, links in `AboutModal.tsx` and `teams/callouts/AlsoText.tsx` | `SupportSettings`, `SupportCost`, `SupportDonation` (revision 0065). Closed, and linked from nowhere, until an administrator saves a Ko-fi name; no name or cost is a default in the code. Monthly totals only, never a donor. Nothing nags: no banner, pop-up, goal bar, or button beside a working control. The app never contacts Ko-fi. See DEVELOPMENT.md "Support page". Tests: `backend/tests/test_support_page.py`, `frontend/src/utils/support.test.ts` |
| Help > Training (sessions, materials, YouTube) | `backend/app/routers/training.py`; `frontend/src/components/TrainingDialog.tsx`; `docs/training/index.md` | `TrainingSession` (migration 095). Admins post, edit and remove sessions inside the dialog; a session drops off once it ends (two hours after its start when it has no end). The online meeting link is sent only to signed-in viewers; a guest gets `has_online_link` and a sign-in note, so a Zoom link is never posted publicly. Writes are logged in the activity log. A purple banner (`TrainingBanner.tsx`) announces a session from local midnight 7 days before its date (`bannerStartsAt`; not its time of day, or a visitor who only comes for an evening net a week earlier misses it), on the main pages only (`isTrainingBannerPage`), never in a net; a signed-in close is saved per account (`TrainingBannerDismissal`, migration 096) and deleted once the session is over. See DEVELOPMENT.md "Training sessions" |
| Template subscriptions / email digest | `backend/app/routers/templates_subscriptions.py`; `backend/app/email/digest.py` | `NetTemplateSubscription`, "What's New" opt-in |
| Net Script / Announcements / Notes panels (edit, PDF, pop-out) | `frontend/src/components/shared/MarkdownDocPanel.tsx` (the one panel); thin wrappers `components/NetScript.tsx`, `ScheduleAnnouncements.tsx`, `Announcements.tsx` (= Net Notes); `utils/markdownDocsPdf.tsx` + `components/netview/NetDocPrintView.tsx` (print layout); `pages/NetPaneWindow.tsx` (`/nets/{id}/pane/script|announcements|notes`) | Never fork the panel back into per-document copies: the three ~400-line copies drifted until 2026-10-15 (the script's own "Open in new window" converter rendered every `##` heading as `$2`, and wrote unescaped script text into a same-origin window). Floating, docked and popped-out are one component; the pop-out is a real pane window via `usePoppedOutWindow`, like Chat and Map. Each panel's PDF button and the Reports menu's Net script, Announcements and Net notes PDFs share `exportNetDocPdf`, which draws the page on the report parts (`ReportPaper`, `ReportMasthead` with the net's logo, `ReportFooter`) and prints where to get the latest copy: the schedule's page for announcements, the net's page otherwise (Brad, 2026-11-15, after the PDFs had no logo, small text and no source). The print view draws numbered-list markers from a CSS counter because html2canvas 1.4 misplaces native ones. The Script pencil saves to the net **and** its schedule (until 2026-10-15 only the schedule, so the edit vanished from the net on reload); Script and Notes pencils are gated on `actions.edit`, Announcements (schedule only) on `canManage` |
| Schedule home page, live link, and subscribe link | `frontend/src/pages/ScheduleHome.tsx`, `pages/ScheduleLiveRedirect.tsx`, `components/scheduler/ScheduleSubscribePanel.tsx`, `ShareLinkField.tsx`, `SubscribeLinkField.tsx`, `utils/scheduleLinks.ts`, `utils/redirectPath.ts`; `backend/app/routers/nets_core.py::list_nets` (`template_id`), `routers/templates_core.py::get_template`/`_template_response_for_viewer`; `backend/app/utils.py::safe_redirect_path`; `routers/auth.py::_send_magic_link`, `email/auth.py::send_magic_link` | `/scheduler/{schedule id}` is a public page for one schedule (details, Subscribe, nets on the air or created, upcoming dates, staff, past nets), and its address never changes, so a club can link it from its own site (GYX SKYWARN, 2026-11-07). `/scheduler/{id}/live` opens the net when exactly one LOBBY/ACTIVE net from the schedule exists, and the home page otherwise. Create on the page uses `can_create_net`, the schedule card's rule. The page must only use reads already public to a guest. `/subscribe/{id}` redirects to `/scheduler/{id}?subscribe=1` (links already sent out must keep working); staff copy it from Staff > Subscribers and the schedule editor's Net Staff tab. **Opening the link never subscribes anyone** -- it is always a click on the page by a signed-in user (Brad, 2026-10-13), so a crafted URL or a link preview cannot do it. A signed-out visitor goes through `/login?redirect=...` and returns; the `redirect` on a magic-link request ends up on an emailed link, so it is validated server-side to a same-site path and must stay that way. `GET /templates/{id}` is optional-auth and shares one response builder with the list, so a guest sees the same fields from both. See DEVELOPMENT.md "Schedule home page, subscribe links, and returning after sign-in". Tests: `backend/tests/test_subscribe_link.py`, `test_nets.py::test_list_nets_template_id_filter`, `frontend/src/utils/redirectPath.test.ts` |
| Chat (messages, reactions, images, edit/@mention/reply) | `backend/app/routers/chat.py`; `frontend/src/components/Chat.tsx`; `frontend/src/api/chat.ts` | WebSocket `chat_message` and `chat_message_edited` types. `ChatMessage` columns `edited_at`, `mentioned_user_ids` (JSON-as-Text, same pattern as `CheckIn.custom_fields`), `reply_to_message_id` (self-referential, migration 067). **Edit** (`PUT /chat/nets/{net_id}/messages/{id}`) is overwrite-only (no history table) and own-messages-only with **no admin override**, unlike delete: an admin rewriting a station's words would leave that callsign credited in the net log with wording it never sent, while deleting misattributes nothing. **@mentions** are resolved server-side on send *and* on edit, only against stations checked into that net with an account, so the highlight can never point at a stranger or a guest check-in; the author is always dropped from the list. **Replies** are Signal-style single-level quotes, never threads, and always mention the quoted message's author. `ChatMessageResponse.reply_to` is a denormalized `{id, callsign, message}` preview (140 chars) so the UI needs no second lookup; it is `None` when the quoted message was deleted, which the UI renders as a reply with no quote rather than an error (SQLite does not enforce the `SET NULL`, so a dangling id is a real shape). Both the reply preview and the message text go through `redact_contact_info` for guests in `_broadcast_chat_message` -- an edit path that skipped that would reintroduce exactly what the original send redacted. Mention/reply-jump highlights reuse `sneakInHighlight.ts`'s `sneakInFade`, and fire only on live WS events, never on the initial `fetchMessages()` load (otherwise every past mention flashes at once on each reload). Roster comes from the `checkIns` prop, passed at all three placements: `NetViewSidePanels.tsx` (attached + floating) and `NetPaneWindow.tsx` (popped-out window). Tests: `backend/tests/test_chat_edit_mention_reply.py`. **Reactions** carry `reactors` (callsigns, in the same order as the user ids in `reactions`), both built by `schemas.build_reaction_maps` for the message list and the `chat_reaction` broadcast; keep `reactions` as user ids, since older tabs read it. Labels come from `chat_user_label`, so they are only ever a callsign or a placeholder (`tests/test_chat_reactors.py`). **Personal chat mute** (`chat_mutes` table, migration 068; `GET/POST /chat/nets/{net_id}/mutes`, `DELETE /chat/nets/{net_id}/mutes/{muted_user_id}`) hides one station's messages from the muter's own view of one net only -- client-side filtering, since the payload already reached that browser and simply isn't rendered; no other viewer and never the exported net log is affected. Scoped to authenticated viewers only (posting requires auth, so every message has a real `user_id` -- there is no guest-authored message to mute, and a guest has no account to mute from). A muted author's quoted text is also redacted inside someone else's reply preview (matched by callsign, since `reply_to` carries no `user_id`), or a quoted meme would reappear there and defeat the mute. The banner above chat shows a live count and opens a manage/unmute list -- without it a mute set once and forgotten becomes a bug report. Tests: `backend/tests/test_chat_mute.py`. **Net-wide chat mute** (`chat_net_mutes` table, migration 069; `GET/POST /chat/nets/{net_id}/net-mutes`, `DELETE /chat/nets/{net_id}/net-mutes/{muted_user_id}`) is the staff-set, server-enforced counterpart: shift+click the same mute icon (NCS/Logger only, gated by `check_net_permission(..., ["NCS", "LOGGER"])` server-side regardless of what the client sends) hides a station for *every* viewer, not just the muter. One canonical row per `(net, muted_user_id)`, not per-applier -- any active NCS/Logger can lift a mute someone else applied; doesn't persist past the net. Enforced at broadcast time, not just client-side: `_broadcast_chat_message` checks `ChatNetMute` before broadcasting and, if the author is currently muted, passes `only_for_user_ids={author_id}` to `ConnectionManager.broadcast` (`main.py:213`) so the message is echoed back to the author's own connection only and never put on the wire to anyone else -- reusing the same per-connection mechanism as the guest-PII-redaction `guest_message` path, and meaning a muted spammer's images are never even fetched by other viewers' browsers, not just hidden after arriving. `GET /chat/nets/{id}/messages` and every export still return the message unfiltered -- only the live broadcast and each client's own rendering are affected, never the stored log. It's a shadow mute: the muted station is never told. Audit trail (`applied_by_user_id`/`created_at`) is staff-visible only -- non-staff viewers see that a station is muted for everyone but not who did it. A muted author's own reply-quote redaction and message rendering exempt their own view of their own words. Applying/lifting a mute also broadcasts `chat_net_mute_changed` (no message content, safe for every connection) so an already-open tab's banner/manage list updates live instead of only on next load -- the message-level `only_for_user_ids` restriction alone would keep new messages off the wire, but wouldn't tell an already-connected viewer's UI that a mute state changed at all. Tests: `backend/tests/test_chat_net_mute.py`. |
| Map and Station Coverage panels (docked, floating, maximized, popped out) | `frontend/src/components/netview/CoveragePanel.tsx`, `components/CheckInMap.tsx`, `components/shared/MaximizedPanel.tsx`, `components/FloatingWindow.tsx` (`actions`, `onMaximize`), `utils/frozenTable.ts`, `utils/coverageFrequencies.ts`; hosts `netview/NetViewSidePanels.tsx`, `pages/NetPaneWindow.tsx` | One component draws every mode, so a panel's own buttons (filter, PDF, CSV, show on map) are the same docked, floating, maximized and in its own window; only window controls differ. The pop-out window renders the real panel, never a copy of its contents (it had no buttons until 2026-10-31). Both open floating until docked (`MAP_DOCKED`/`COVERAGE_DOCKED` default false). Coverage tables are frozen (heading row and first column stay put); see DESIGN.md "A Panel Has the Same Buttons Everywhere" and "Frozen Tables" |
| Coverage sites and imported EMA site lists (staff-only) | `backend/app/routers/coverage_sites.py` (`_site_list`, `read_site_file`), `services/site_coverage.py::coverage_site_in_use`, `routers/check_ins.py::coverage_site_for_net`; `frontend/src/components/forms/CoverageSitesEditor.tsx`, `ImportSitesDialog.tsx`, `utils/siteImport.ts`, `utils/siteDrafts.ts` | `CoverageSite` (migrations 083, 085). An EMA's shelter/POD list is **not public** (Cumberland County EMA, 2026-10-21: a published list of possible shelters sends people to closed ones). Net staff see every site with address/notes/`details`; everyone else, guests included, sees only sites **in use** (supported, primary, infrastructure, or checked in at) and never notes or details; the rollup, report and closing email use only sites in use. A non-staff station can't place itself at a hidden site (check-in or can-hear). Never expose `address`/`notes`/`details` from another public read. xlsx parsing needs `defusedxml` installed (openpyxl's XML-bomb guard), and never evaluates formulas. No "copy sites from another net": Teams is that feature. Tests: `backend/tests/test_site_import.py`, `frontend/src/utils/siteImport.test.ts` |
| Demo nets and deleting a net (throwaway nets that delete themselves; every net delete) | `backend/app/services/demo_nets.py`, `services/net_purge.py`, `ncs_reminder_service.py::_check_and_purge_demo_nets`, `routers/nets_core.py::close_net` (`delete_demo`), `routers/nets_export.py::delete_net`, `permissions.py::may_delete_demo_net` | `NetTemplate.schedule_type == 'demo'` makes nets with `Net.is_demo` and `Net.delete_after` (migration 107), set in `build_net_from_template` and `clone_net` and never changed. Started by hand like Ad-Hoc (`MANUAL_START_SCHEDULE_TYPES`). Same creation limits as any schedule (Brad, 2026-12-03: they stop spammers). Listed and usable like any net, and its own report and statistics work, but every other figure leaves it out through `real_nets()`/`not_on_demo_net()`/`real_traffic_log_entries()`: global, geo, user and schedule statistics, profile popups, `count_nets_participated`, calendar and feed, subscriptions (400), start notifications, reminders, held-log reminders, distribution list. A new statistic or listing of the club's record uses the same filters. Closing email goes to the closer only (`closing_log_recipients`). Deleted 24 h after it closes (archiving doesn't stop it), 24 h after creation if it never runs, or after 24 h idle while open; empty Demo schedules after 24 h. Demo may become another type, never the reverse (`DEMO_CONVERSION_REFUSED`). **Every net delete goes through `purge_net`**, which derives what to delete from `Base.metadata` foreign keys because SQLite foreign keys are off here (`ondelete="CASCADE"` does nothing): SET NULL keys are nulled except `FORCE_DELETE` (`forms.net_id`) on a demo purge, everything else is deleted recursively, users and frequencies never; chat image files and an unused logo go after commit; `net.deleted` is logged and `net_deleted` broadcast. Never go back to `db.delete(net)`. See DEVELOPMENT.md "Demo nets and deleting a net". Tests: `backend/tests/test_demo_nets.py` (its purge test builds a row in every table hanging off `nets` from the models, so a new table is covered) |
| Reopen a net closed by mistake | `backend/app/services/net_reopen.py`, `services/net_closure.py`, `routers/nets_core.py`; `frontend/src/components/netview/ArchiveDialogs.tsx`, `NetViewHeader.tsx`, `utils/netLog.ts` | 24 hours, same start time and rows. Closing again sends the log as one that replaces the first, and sends nothing when no document field changed. See DEVELOPMENT.md "Reopening a closed net". Tests: `backend/tests/test_net_reopen.py` |
| Team coverage (which locations reach each other by radio) | `backend/app/teams/coverage.py`, `routers/teams_coverage.py`; `frontend/src/pages/teams/TeamCoverage.tsx`, `utils/teamCoverage.ts`, `utils/radioSetup.ts` | Read from the team's linked nets once a net's site is matched to a location (`CoverageSite.team_location_id`), plus results typed in. Teammates see supported locations only, and never notes |
| Planned activities: emails, RSVPs, and deployment emails | `backend/app/teams/planned_emails.py`, `planned_answers.py`, `callout_emails.py`, `email/team_planned.py`, `email/team_callout.py`; `frontend/src/utils/planned.ts` | Each kind has its own switch in Profile and its own unsubscribe link. What was sent is recorded before sending, so a restart never sends twice. An RSVP is a plan, never attendance |
| County sheets and the section's directory | `backend/app/teams/county_sheets.py`, `routers/teams_county_sheets.py`; `frontend/src/pages/teams/TeamCounties.tsx`, `utils/countySheets.ts` | Worked out on each read; leadership goes through the section share's own consent rule. See DEVELOPMENT.md "Teams: county sheets" |
| Team binder (one PDF, and the pages to replace) | `frontend/src/utils/teamBinder.ts`, `utils/teamBinderPdf.tsx`, `components/teams/binder/BinderPages.tsx`; `backend/app/teams/binder.py`, `routers/teams_core.py::seen_by_teammate` | Every part comes from that record's own endpoint; a copy to hand out is read with `?seen_by=teammate`, which only takes away. See DEVELOPMENT.md "Teams: the printed binder". Tests: `backend/tests/test_teams_binder.py` |
| Incidents, status board, net reminders, section net check-ins | `backend/app/teams/incidents.py`, `incident_status.py`, `incident_reminders.py`, `services/section_check_ins.py`, `services/section_participation.py`, `routers/teams_incidents.py`, `routers/teams_section_nets.py`; `frontend/src/pages/teams/TeamIncident.tsx`, `SectionNets.tsx`, `components/teams/incidents/`, `components/teams/GroupsField.tsx`, `components/netview/SectionNetField.tsx`, `components/NetsDueBanner.tsx` | An incident holds identity and status only; closing it closes nothing. `nets_seen` is the one rule for which nets a team sees; a county never sees another county's part. Status reports are append-only, and silence reads "Not heard", never OK. One reminder per person per net: the row in `incident_reminders_sent` is committed before sending. `tally` is the one counter of check-ins by county. Kinds of member (active, ISS, reserve, trainee) are shared with deployments. See DEVELOPMENT.md "Incidents". Tests: `backend/tests/test_teams_incidents.py`, `test_section_check_ins.py` |
| Deleting a team | `backend/app/teams/deletion.py`, `services/net_purge.py::delete_table_rows`, `services/team_nets.py`; `frontend/src/components/teams/manage/DeleteTeamDialog.tsx`, `components/teams/TeamArchivedNotice.tsx` | Archived at once, purged after 30 days by the daily job; what goes is read from the models' foreign keys. A Team only net with no team stays kept to the people running it: never make it read as an ordinary net. See DEVELOPMENT.md "Teams: deleting a team". Tests: `backend/tests/test_team_deletion.py` |
| Participants-only nets and removing/blocking a station | `backend/app/routers/net_blocks.py`, `services/net_blocks.py::blocked_on_net`, gate in `routers/check_ins.py::create_check_in`; `permissions.py::may_block_station`; `frontend/src/hooks/useDeleteCheckInPrompt.tsx`, `components/netview/ParticipantsOnlyChip.tsx`, `NetInfoDialog.tsx` | `Net`/`NetTemplate.participants_only`, `NetBlock` (migration 090). Participants only is a **label, not a gate**: self check-in stays open because a drill's volunteers aren't known ahead of time (Brad, 2026-10-23, net 137). The enforcement is Remove and block: deletes every row under the callsign, net-wide mutes chat via `chat.apply_net_mute`, and refuses later self check-ins by callsign or account; net control can still check the station in. Label says "Participants only", never "Closed net", which reads as the ended-net status. Tests: `backend/tests/test_net_blocks.py` |
| Team only nets (left off the Nets page, check-ins and chat for the team) | `backend/app/services/team_nets.py`, `permissions.py::runs_net`/`runs_net_filter`, `teams/access.py::teammate_team_ids`, `teams/activity.py::change_activity_team`; gates in `routers/check_ins.py::create_check_in` and `routers/chat.py::_require_chat_open`; `frontend/src/components/netview/TeamOnlyChip.tsx`, `forms/NetFeaturesPanel.tsx`, `hooks/useActivityTeam.ts` | `Net`/`NetTemplate.team_only` (revision 0029), `NetResponse.may_take_part`. Unlike Participants only, the server enforces it. Not a privacy setting: direct links, schedule pages, calendar, emails, reports and statistics are unchanged (Brad, 2026-12-18). Judged by the signed-in account, never a typed callsign; the people running the net always take part. It needs a team: clearing the team while it is on is a 422 and a team administrator's unlink a 409, so a net never opens to everyone as a side effect. Tests: `backend/tests/test_team_only_nets.py` |
| ICS-214 activity log (closed nets, net control) | `backend/app/services/ics214.py` (`build_activity_lines`, `build_resources`), `routers/ics214.py`; `frontend/src/pages/Ics214.tsx`, `components/ics214/ICS214PrintView.tsx`, `utils/ics214.ts`, `utils/pdfExport.ts::exportPagesToPdf`; Reports menu in `components/netview/NetViewHeader.tsx` | `Ics214Form`, `ActivityEntry` (migration 100), `NetActions.prepare_ics214` (= `may_close_net`). Every line is rendered from a logged event at read time, never from a roster or plan; only header overrides, hide/reword edits keyed by line `key`, and hand-written `ActivityEntry` lines are stored. Line keys must stay stable or saved edits are orphaned. "On the air from", never "arrived". The print view lays out its own pages so continuation sheets repeat blocks 1, 2 and 8. A closed net's report, ICS-309 PDF/CSV, ICS-214 and check-ins CSV are one **Reports** menu (2026-10-31); add a closed net's new download there, not to the bar. See DEVELOPMENT.md "ICS-214 activity log". Tests: `backend/tests/test_ics214.py`, `frontend/src/utils/ics214.test.ts` |
| ICS-205 radio plan (channel roles, repeater details, PDF) | `backend/app/services/channel_plan.py` (validators, `apply_channel_plan`, `copy_channel_plan`, `channel_plan_response`), `routers/nets_core.py`, `routers/templates_core.py`, `routers/frequencies.py`, `services/net_from_template.py`; `frontend/src/utils/channelPlan.ts`, `components/forms/ChannelPlanEditor.tsx`, `FrequencyRadioFields.tsx`, `pages/Ics205.tsx`, `components/ics205/ICS205PrintView.tsx` | `ChannelPlanEntry`, `Net`/`NetTemplate.ics205_enabled`/`ics205_special_instructions`, `Frequency.offset`/`tx_tone`/`rx_tone`/`bandwidth` (migration 102). Tones are validated against CISA's NIFOG (50 CTCSS, 104 DCS, 3-hex-digit P25 NAC); an offset needs an explicit sign, since the direction is never guessed. The frontend keeps its own copy of the tone, role and function lists, and `tests/test_ics205.py` fails if the two copies drift. Schedules copy their plan to nets on both create paths (`build_net_from_template`). Guests get `plan_role` only. The PDF follows FEMA v3.1. Zone Grp is left blank (FEMA leaves it to the Communications Unit Leader), Ch # is the line number, and Block 6 is the net's first NCS, never the net manager (Brad, 2026-11-15). Repeater hint ranges come from the ARRL band plan and 47 CFR 95.1763. Frequency chips and the plan editor share one details formatter (`formatFrequencyChip`/`withFrequencyDetails`). See DEVELOPMENT.md "ICS-205 communications plan". Tests: `backend/tests/test_ics205.py`, `frontend/src/utils/channelPlan.test.ts` |
| Merging shared frequency entries (admin) | `backend/app/services/frequency_merge.py` (`frequency_columns`, `merge_frequencies`, `possible_duplicates`), `routers/frequencies.py` (`/frequencies/admin/merge`, `/admin/merge/preview`, `possible_duplicate_ids` on `/admin/with-usage`); `frontend/src/components/admin/MergeFrequencyDialog.tsx`, `AdminFrequenciesTab.tsx`, `utils/frequencyMerge.ts` | Folds a near-copy into the entry to keep (production #35/#50: the copy had the offset and tone, and `check_duplicate_frequency` rightly can't refuse it, issue #14). References come from every foreign key to `frequencies.id`, so a new table is merged with no change; a row that would duplicate the kept entry's under a unique constraint or `SOFT_UNIQUE` (`net_frequencies`, `net_template_frequencies`) is deleted instead. JSON id lists are `JSON_ID_COLUMNS`, by name; never add a Text column of frequency ids without listing it there (the test fails). Picked values are validated as `FrequencyCreate` (422) and refused when they match a third entry (409). Possible duplicates compare the frequency as a number and the mode; they are a hint, since repeaters far apart share frequencies. Logged as `frequency.merged`. See DEVELOPMENT.md "Merging shared frequency entries". Tests: `backend/tests/test_frequency_merge.py`, `frontend/src/utils/frequencyMerge.test.ts` |
| Off-net log (a station's activity away from the net, on its ICS-309) | `backend/app/routers/off_net_log.py`; `services/ics309_log.py`; `permissions.py::may_log_off_net`/`may_review_off_net_log`; `frontend/src/components/netview/OffNetLogDialog.tsx`, close prompt in `netview/NetControlDialogs.tsx` | `OffNetLogEntry` (migration 087). Only on a net with `ics309_enabled` (the button is hidden and `add_off_net_entry` returns 400 otherwise): its entries go nowhere but the ICS-309, and it is an ARES tool, not for a social net (Brad, 2026-11-01, after it showed on ME Dirigo Net). Records that a contact happened, never its content (a Winlink message's text stays with the station; `message_id` matches a printed copy to its row). Staff entries are `accepted`; a checked-in station's own entry is `pending` with `from_station` forced to its check-in callsign, and stays off the ICS-309 until NCS/Logger/manager accepts it. Never shown to guests, including a guest's ICS-309 export. `build_ics309_rows` is the one ICS-309 row builder for the export and the closing email (they built separate copies until 2026-10-22). Tests: `backend/tests/test_off_net_log.py` |
| Drill plans (exercise plan, prepared ICS-213s, site packets) | `backend/app/routers/drill_plans.py`; `app/traffic/exercise.py`; `frontend/src/pages/DrillPlan.tsx`, `components/drill/`, `utils/drillPlan.ts`, `components/traffic/BlankIcs213Dialog.tsx` | `DrillPlan`/`DrillObjective`/`DrillEvent` (migration 084), `NetActions.run_drill`. Sending a prepared message files a DRILL `Form` through `traffic_forms.file_form`; the row's status is read from that form, never stored. Built net-scoped ahead of Teams: see `docs/concepts/TEAM-MANAGEMENT-NOTES.md` "Built Ahead of Teams" before building M5/M6. Tests: `backend/tests/test_drill_plans.py` |
| Activity statistics / drill-downs | `backend/app/routers/statistics_user.py`, `statistics_net.py`, `statistics_global.py`, `statistics_geo.py`; `frontend/src/pages/Profile.tsx` + `components/profile/ActivityTab.tsx`, `DrillDownTable.tsx` | `DrillDownTable` unifies what were 2 near-duplicate paginated tables |
| Profile identity + settings | `frontend/src/pages/Profile.tsx` + `components/profile/ProfileTab.tsx`, `SettingsTab.tsx`, `ProfileAvatarSection.tsx` | Shared `formData`/`handleSubmit` stay in the parent page — the two tabs submit the same `PUT /users/me` |
| Admin panel (6 tabs) | `frontend/src/pages/Admin.tsx` + `components/admin/*Tab.tsx` | Users, settings, feature flags, maintenance banner, Ko-fi config, changelog |
| Auth (magic link + password fallback + OAuth-registered-but-unimplemented → JWT) | `backend/app/routers/auth.py`, `app/auth.py`; `backend/app/email/auth.py` | `create_magic_link_token`, `create_access_token`. **Account ids get reused** (no AUTOINCREMENT), so a token is dated with `iat` and resolved only through `dependencies.py::user_from_token_payload`, which refuses one older than the account (`auth.py::token_issued_to`); never look up a token's `sub` directly (DEVELOPMENT.md "Merging accounts"). Password login (`POST /auth/login`) accepts callsign or email, bcrypt-hashed, 5-attempt/15-min lockout. OAuth client registration exists but the callback exchange is a `501` stub -- not a working login path. **Email is normalized (`app/utils.py::normalize_email` -- strip + lowercase) at every schema that accepts one** (`UserBase`, `AdminUserCreate`, `MagicLinkRequest`, `ContactBase`/`ContactUpdate`) and every raw lookup uses `func.lower(User.email) ==` against an already-normalized value, so `Name@Example.com` and `name@example.com` are the same account. Before 2026-09-14, only password login's `_find_by_identifier` lowercased -- the magic-link request/verify path and admin invite did not, so re-registering with different email capitalization silently created a second account with its own check-in history (migration `072_normalize_user_emails.py` lowercases existing rows, skipping and reporting any pair that already collides) |
| Two-factor authentication (TOTP) | `backend/app/routers/auth.py` (`_resolve_mfa`, `/auth/mfa/*`), `app/auth.py` (TOTP/Fernet helpers), `app/dependencies.py::get_admin_user`; `frontend/src/components/profile/SecurityTab.tsx` | Optional for regular users, required for admins -- enforced both at login (`_resolve_mfa`) and on every admin-only route (`get_admin_user` checks `mfa_enabled`, not just role). `MFA_SETUP_REQUIRED_DETAIL` string must stay in sync between backend and `frontend/src/services/api.ts`. Recovery: another admin via `POST /users/{id}/mfa/reset`, or `backend/scripts/reset_admin_mfa.py` if none exists. See `docs/PASSWORD-MFA.md` |
| Authenticated nets (TOTP station identity verification) | `backend/app/routers/check_ins.py` (`get_expected_code`, `verify_identity`, `_load_check_in_and_net_for_auth`), `app/auth.py::current_totp_codes`; `frontend/src/components/netview/IdentityVerifyDialog.tsx`, padlock icon in `CheckInTable.tsx`/`CheckInMobileList.tsx` | `Net.authenticated`/`NetTemplate.authenticated` (migration 070) is the per-net/schedule toggle, seeded on all net-creation paths (manual `templates_subscriptions.py::create_net_from_template` and scheduled `ncs_reminder_service.py`) same as every other template-seeded toggle. Builds on the TOTP/MFA system above but is otherwise independent: `current_totp_codes` (new -- the MFA system only ever *verified* a submitted code, never *displayed* the expected one) returns `(current, previous)` so NCS can still match a code that rolled over mid-read. Both endpoints are `check_net_permission(..., ["NCS", "LOGGER"])`-gated and 400 on a non-authenticated net; the raw secret is decrypted server-side via the existing `decrypt_mfa_secret` and never serialized into a response -- only the computed 6-digit code is. `CheckIn.identity_verified`/`identity_verified_at`/`identity_verified_by_id` record NCS's confirmation; `CheckInResponse.identity_verifiable` (computed from `user.mfa_enabled`, not stored) lets the client grey out the action for a station with no MFA rather than offering it and failing -- a check-in with no linked account (`user_id is None`) is always unverifiable, there being no secret to check. A reject explicitly clears the verified state (not just closes the dialog) so a bad match never leaves a stale confirmation. `identity_verified_changed` WebSocket broadcast keeps every viewer's padlock live, same pattern as `hand_raised_changed`. Tests: `backend/tests/test_authenticated_nets.py` |
| Email notifications (net lifecycle, reminders, logs) | `backend/app/email_service.py` (facade) + `app/email/{base,auth,net_lifecycle,reminders,net_logs,digest}.py` | `EmailService` facade class. The net-closure log email's recipient list (`services/net_closure.py::close_net_and_notify`) is the owner (if opted in) plus explicit `NetTemplateSubscription` subscribers plus — since 2026-09-05 — every active NCS/Logger/Relay on that specific net (also opted in via `email_notifications`/`notify_net_close`). Before that fix, running a net as NCS/staff did not by itself make you a recipient: a schedule's own on-duty NCS with no separate subscription row got no copy of the log for the net they just ran (reported 2026-09-04, net 84) |
| WebSocket real-time updates | `backend/app/main.py::ConnectionManager`; `frontend/src/hooks/useNetWebSocket.ts` | Tag Board (separate manager, server-originated only): `tag_board_changed`, `member_tag_changed`. Net server-originated: `check_in`, `status_change`, `check_in_deleted`, `hand_raised_changed`, `net_started`/`net_lobby_opened`, `net_status_change`, `net_pause_change`, `role_change`, `can_hear_changed`, `chat_message`/`chat_message_edited`/`chat_reaction`/`chat_image`/`chat_net_mute_changed`, `identity_verified_changed`, `traffic_logged`, `traffic_log_changed`, `net_deleted`, `ping`. Client-relayed: `active_speaker`, `active_frequency`, `bulk_check_in_status`. `useNetWebSocket.ts` also runs a client-side liveness watchdog (last-message timestamp + visibilitychange check) that force-reconnects a socket that looks OPEN but has gone silent past 2 heartbeat intervals — the failure mode a purely close/error-driven reconnect can't see |
| Online count and who's watching (NCS) | `backend/app/services/net_presence.py` (public stats), `services/net_watchers.py`, `routers/net_watchers.py`, `routers/nets_core.py::get_net_stats`, `permissions.py::may_see_watchers`; `frontend/src/components/netview/WatchersChip.tsx`, `utils/netWatchers.ts`, `components/profile/SettingsTab.tsx` | `ConnectionManager.get_online_users` is the raw set of signed-in sockets on a net and **never leaves the server as it is**. The public `GET /nets/{id}/stats` returns `online_count` (all of them) but names in `online_user_ids` only accounts with a check-in, net role or chat message on that net; until 2026-12-01 it named everyone, and the public profile popup turned any id into a callsign, so anyone could list who was watching a net. `GET /nets/{id}/watchers` (GitHub #20, W1BKW) names signed-in viewers not checked in (matched by account and `user_callsigns`), counts `User.hide_while_watching` accounts (migration 106, off by default) and guests without naming them, and leaves out the requester. `may_see_watchers` = active NCS on the net or `is_admin` (Brad, 2026-12-01); never widen it to Logger, Relay, managers or staff. `NetActions.see_watchers` makes the header's Online chip open the list. No WebSocket type: the popover refetches on the 10 s stats poll. See DEVELOPMENT.md "WebSocket" (Presence). Tests: `backend/tests/test_net_stats_privacy.py`, `test_net_watchers.py`, `frontend/src/utils/netWatchers.test.ts` |
| Bulk check-in burst notice | `frontend/src/components/BulkCheckIn.tsx` (sends `bulk_check_in_status`, renewed every 8s while open); `frontend/src/hooks/useNetWebSocket.ts` (`setBulkCheckInActive`, ~20s self-clear); `frontend/src/pages/NetView.tsx` + `NetPaneWindow.tsx` (render the notice below the check-in table, both attached/detached/pop-out variants) | Purely cosmetic live presence -- tells every connected viewer why the check-in table may be moving in clumps while someone runs Bulk Add, instead of it looking broken (see the `check_in` client-relay history above) |
| Permission checks (owner/admin/co-manager/staff) | `backend/app/permissions.py` | `check_net_permission`, `check_template_permission`, and the per-action `may_*` net rules behind `NetResponse.actions` (see "Net actions have one rule each" above) — used across nets/templates/check-ins routers. `check_net_permission` only honors an *active* `NetRole` (`is_active == True`) — stepping down to Standard via `toggle_self_net_role` actually revokes elevated access, not just the display |
| Admin mode (admins act as regular users until they enter a code) | `backend/app/admin_mode.py`, `permissions.py::is_admin`, `dependencies.py::get_current_user`/`get_admin_user`, `routers/auth.py` (`/auth/admin-mode`); `frontend/src/contexts/AuthContext.tsx`, `components/AdminModeDialog.tsx`, `services/api.ts` (code prompt and retry), `components/Navbar.tsx` (Switch to admin, Lock admin, Admin chip), `pages/Admin.tsx` | `AdminSession` (migration 103), token `sid` claim, `X-Admin-Mode-Closes-At` header. Per browser session; closes after 15 minutes with no request the admin made themselves (background polls don't count) or on Lock admin. **`is_admin` is the only check for what someone may do**: never compare a user's `role` to `UserRole.ADMIN` to grant something (`tests/test_admin_mode.py` fails on one; a check on the account's role itself carries `# admin-mode-ok`). The app shows `user.role` as `'admin'` only while open. Replaced "View as Regular User" (2026-11-15), which changed only the screen while the server kept full admin access. See DEVELOPMENT.md "Admin mode". Tests: `backend/tests/test_admin_mode.py` |
| Sign in with Google, Microsoft and other OpenID Connect providers | `backend/app/routers/sign_in_providers.py`, `services/sign_in_providers.py`, `main.py` (SessionMiddleware); `frontend/src/components/SignInProviderButtons.tsx`, `pages/ProviderSignIn.tsx`, `components/profile/LinkedSignInsSection.tsx`, `components/admin/SignInProvidersSection.tsx`, `utils/signInProviders.ts` | `SignInProvider`, `UserIdentity`, `ProviderSignInCode` (migration 104). Set up in Admin > Security, never `.env`. The callback hands the app a two-minute single-use code (`/auth/provider?code=`) traded at `POST /auth/providers/exchange`; never put a token in a URL. An unverified address never reaches or creates an account (Google `email_verified`, Microsoft `xms_edov` and subject `tid:oid`). `UserIdentity` is separate from `User.oauth_id`, which holds the magic-link address. Authlib 1.6.5 compares `iss` literally, failing every Microsoft multi-tenant token, so the callback always passes `issuer_claims_options`. No two-factor code after a provider sign-in; admin mode still needs one. Replaced the GitHub/Google/Microsoft 501 stub (issue #11); the old `*_CLIENT_*` settings stay in `config.py`, ignored, because pydantic-settings refuses unknown `.env` keys. See DEVELOPMENT.md "Sign in with Google, Microsoft and other OpenID Connect providers". Tests: `backend/tests/test_sign_in_providers.py`, `frontend/src/utils/signInProviders.test.ts` |
| NCS attribution (who is shown as "the NCS") | `backend/app/services/ncs_attribution.py::load_ncs_rows` (who counts) + `utils.py::format_ncs_attribution` (how it reads); callers `routers/nets_core.py` (net list cards + `get_net`), `routers/nets_export.py` (ICS-309 `radio_operator`), `services/net_closure.py` (closing email), `routers/statistics_net.py` (history and NCS leaderboard), `pages/NetReport.tsx` via `ncs_callsign` | Resolves `NetResponse.ncs_callsign` / `ncs_name`: **every active NCS, oldest assignment first**, callsigns comma-joined. **Once a net has ended, only an NCS who took part** (checked in, logged a check-in, or chatted); none reads "Not recorded", never the net manager. Closing or sending a held log with someone checked in and nobody credited asks "Who ran this net?" (`ncs_needed`, `_settle_ncs`); auto-close holds the log, asks the managers, and sends it after 24 h (`Net.log_hold_send_at`, migration 093). Added 2026-10-28 (Brad): a rotation pick who never turned up was credited and had to be removed by hand. See DEVELOPMENT.md "Who is credited as NCS"; tests `backend/tests/test_ncs_credit.py`. Two rules that must not regress: (1) filter `NetRole.is_active` — stepping down via `toggle_self_net_role` flips that flag instead of deleting the row, so an operator who stepped down must stop being credited; (2) order `assigned_at` **ASC**, never DESC — `_assign_duty_ncs` pre-assigns the rotation's scheduled pick ~24h before the net, so most-recent-wins meant *any* later grant outranked the person actually running it. All three sites used `assigned_at DESC LIMIT 1` with no `is_active` filter until 2026-09-03, which is why net 79's report/card/ICS-309 all credited Peter (an erroneous 13:53 grant) instead of Cory (scheduled, assigned 13:00) — the original user-reported bug. `ncs_name` is returned **only when there is exactly one** NCS: most accounts have no `name`, so joining names independently produced a shorter, misaligned list (net 15 rendered as 8 callsigns followed by 1 unrelated name; ICS-309 read "Peter / WO1J, NB1T, ..."). Regression tests: `backend/tests/test_ncs_attribution.py` |
| Operator profile popups (QRZ link, website, clickable callsign, guest profile) | `backend/app/routers/users.py::get_user_popup`/`get_user_popup_by_callsign`; `frontend/src/components/UserProfileDialog.tsx`, `Chat.tsx`, `netview/CheckInTable.tsx`, `netview/CheckInMobileList.tsx` | `User.website_url` (migration 071) is the optional outbound link shown on the popup alongside a QRZ.com link built from the callsign (no stored data, just a URL template). The callsign text next to the avatar is now clickable in all three call sites, not just the avatar -- except in the two check-in tables, where it's gated behind `!canManageCheckIns`: for NCS/Logger, clicking a callsign cell starts inline edit (`handleStartInlineEdit`), so the profile click would fight that; standard/view-only users get the popup instead. The **avatar** opens the popup for everyone including NCS/Logger (its click calls `stopPropagation` so the row doesn't enter inline edit); until 2026-09-27 it was gated the same way as the callsign, leaving staff no way to open a station's profile from the list. `GET /users/callsign/{callsign}/popup` is the guest-popup counterpart to the existing `GET /{user_id}/popup` for a check-in with no `user_id` (guest, or NCS/Logger-entered by voice) -- same public/unauthenticated shape, sourced from `Contact` (auto-populated on a callsign's first check-in) plus `CheckIn` rows matched directly by callsign instead of a User's alias set. 404s if the callsign has never checked in anywhere, same as an unknown `user_id` -- not a new enumeration surface. No `net_role` on the guest path: a callsign with no account can never hold a `NetRole` (see the Backup NCS / Logger self-grant row below). `frontend/src/utils/nameFieldGuard.ts::looksLikeUrl` extends the existing email guard to links too (a long URL in the Name field forces NCS to horizontally scroll the check-in list) -- applied at the same three sites as the email check, plus a fourth: `ProfileSetupDialog.tsx` escalates it to a hard block (`reason: 'spammy_name'`), reusing the dialog's existing global mount and disableEscapeKeyDown gate rather than adding a second mechanism, and offers the new Website field inline so the fix is one action. |
| Callsign lookup for new stations (HamDB.org) | `backend/app/services/hamdb.py`, `services/hamdb_file.py` (weekly file, asked first), `routers/users.py::lookup_by_callsign`; `frontend/src/components/netview/checkInActions.ts`, `components/AboutModal.tsx`, `components/admin/AdminSecurityTab.tsx` | `AppSettings.hamdb_lookup_enabled` (revision `0007_hamdb_lookup`), off by default. Fills only a name or town that neither the account nor the `Contact` has. Never send HamDB a callsign nobody entered (its terms ban bulk lookups), and never let its street address or coordinates out of `hamdb.py`. See DEVELOPMENT.md "Callsign lookup (HamDB.org)". Tests: `backend/tests/test_hamdb_lookup.py`, `checkInActions.test.ts` |
| Backup NCS / Logger self-grant | `backend/app/routers/check_ins.py::create_check_in` (grant block, after the auto-opened-lobby check); `permissions.py::is_eligible_for_ncs_auto_grant` and `is_eligible_for_logger_self_grant` (eligibility checks, one per grantable role) | Any active `TemplateStaff` member (the schedule's "Authorized Net Staff" — co-manager flag *not* required, see 2026-09-18 below) or active `NCSRotationMember` for a net's template is eligible to become `NetRole("NCS")` the moment they check *themselves* into any occurrence, even off-week — no separate "claim" step. The shared bar is `permissions.py::is_active_template_staff`; `is_co_manager` remains a strictly higher, schedule-ownership tier (ownership transfer, template merge, net archive/delete) that its own callers check separately — never re-narrow this helper to it. The net's **owner** (plus that same co-manager/rotation pool) is separately eligible to self-grant `NetRole("LOGGER")` the same way — added 2026-09-05 for the "owner opens the lobby as Logger while waiting for the scheduled NCS" workflow; unlike NCS eligibility this also works on ad hoc nets (no template needed) via the owner path. Eligibility does **not** depend on whether someone else already holds an active NCS role: a net can legitimately have many simultaneous active NCS (e.g. net 15, "GYX SKYWARN / Emergency Communications Exercise" — 8 different eligible staff each deliberately checked in as NCS within minutes of each other for their own desk). Restricted to self-check-in (`current_user.id == linked_user_id`); a staff-entered check-in (NCS/Logger logging someone in, e.g. by voice) never grants either role, always Standard — they can promote that station afterward via the check-in row's status dropdown instead (`checkInActions.ts::handleStatusChange`, already existed, no eligibility gate beyond `canManageCheckIns`). Scoped to template-based nets for the NCS path only; ad hoc nets have no co-manager/rotation pool. `CheckInCreate.self_role_choice` (`'standard' | 'participant' | 'ncs' | 'logger'`) gates the actual grant, and is **fail-safe**: it defaults to `'standard'` in the schema and the grant tests membership in `('ncs', 'logger')`, so only an affirmative "Check in as NCS"/"Check in as Logger" request grants anything — an omitted field, an explicit `null`, or any caller that simply forgets all check in as a participant. This field was a bool (`check_in_as_standard`) until 2026-09-05; before that, it defaulted to `False` until 2026-09-03, which made *omitting* the field a request for NCS and left correctness resting on ~7 scattered frontend literals staying right — never reintroduce a falsy/omittable default for either grantable role. `'participant'` (Check In as Participant, added 2026-10-28 after N1KWG on net 142) is the explicit opposite: on a self check-in it steps the person down from an NCS/Logger role already held there, refused for the only active NCS of an ACTIVE net (`permissions.py::is_sole_active_ncs`, shared with the toggle). Never make it the default either: `'standard'` must keep leaving roles alone so a recheck can't strip one (`tests/test_participant_step_down.py`). `NetResponse.current_user_ncs_eligible` / `current_user_logger_eligible` (same two helpers) drive whether each choice is even offered, unaffected by anyone else's current role status. They can also step down after the fact via the existing Acting as NCS/Standard toggle (`nets_roles.py::toggle_self_net_role`, requires an existing NCS role — cannot be used to gain NCS for the first time), which now actually changes backend permission thanks to the `is_active` fix above. `Claim NCS` (owner/admin-only recovery for orphaned nets) is intentionally unchanged/still narrow — the only recovery path on ad hoc nets. History: gated 2026-09-02 after the ME Dirigo Net incident (net 79, 2026-08-30, an off-week rotation member silently auto-granted NCS with no choice presented) by also blocking eligibility whenever anyone else was already active NCS; that block broke net 15's multi-desk pattern and crashed `GET /nets/{id}` outright for every net with 2+ active NCS rows (`scalar_one_or_none()` on a non-unique query, 18 nets on production) — removed 2026-09-03, since the actual incident is fully covered by the two default-to-Standard fixes above. `self_checkin_enabled=False` on a net (only NCS/Logger/owner/admin may submit *any* check-in, per `check_net_permission` in the gate at the top of `create_check_in`) used to block this self-grant path entirely for anyone not already holding one of those roles — a deadlock, since the whole point of self-grant is to let an eligible person become Logger/NCS *by* checking themselves in. Fixed 2026-09-09 (net 88: W1WNS, an eligible co-manager, got 403'd repeatedly and had to be manually promoted by the owner): the gate now also passes a self-check-in through when `self_role_choice` requests `ncs`/`logger` and the requester is actually eligible per the same two functions the grant itself uses — `matching_user`/`linked_user_id` were hoisted above the gate so it can check `linked_user_id == current_user.id` without a duplicate query. Widened 2026-09-18 (net 95, WSSM MOTA) from "active co-manager or rotation member" to **any active `TemplateStaff`**: that schedule had 3 active staff, no co-manager and no rotation, so its auto-created net had no `NetRole` at all (`_assign_duty_ncs` only draws from the rotation), its lobby auto-opened unstaffed, and none of the 3 could take net control — an admin had to use `Claim NCS`. Every net from that schedule since auto-create landed (46, 70, 95 — Jul/Aug/Sep) needed the same rescue. **The regression was not in `permissions.py`**: commit `563ccf5` (2026-06-18) replaced "a human clicks Create Net and `create_net_from_template` assigns them NCS" with the background auto-create job, and in that same commit gave plain active staff the `start_net` bypass and `can_manage=True` — so the frontend has offered them management controls ever since while `check_net_permission` (NetRole-only) refused them. `e76f482` (rotation-only duty assign) and `f1356ac` (self-grant for co-managers/rotation) each patched an adjacent case and left the plain-staff-no-rotation shape uncovered. Real-data check before shipping: 288 pairs evaluated, 0 exceptions; 70 newly-eligible pairs on production, only 4 on a still-open net (net 61's SKYWARN draft, its own staff). Both lookups in the helper are `.limit(1)` existence checks because `ncs_rotation_members` has **no** uniqueness constraint on `(template_id, user_id)` — `scalar_one_or_none()` there is the same latent `MultipleResultsFound` class as the 2026-09-03 outage (0 duplicate rows on production today, so this is preventive). Regression tests: `test_eligible_rotation_member_can_self_grant_logger_when_self_checkin_disabled`, `test_non_eligible_user_still_blocked_when_self_checkin_disabled`, `test_plain_active_staff_can_self_grant_ncs`, `test_plain_active_staff_can_self_grant_logger`, `test_inactive_staff_is_not_eligible`, `test_plain_staff_entered_checkin_still_grants_nothing`, `test_eligibility_tolerates_duplicate_rotation_rows` in `backend/tests/test_ncs_auto_grant_gate.py` |
