# ECTLogger UI Design Reference

This document records established UI patterns, conventions, and design principles.
Consult it before adding new UI elements so the app stays visually coherent.

---

## Logo

The ECTLogger logo is a radar scope: a green ring around a round face with radar rings and a sweep, contacts being tracked, an HF-style Yagi antenna, and a bold green checkmark. Redesigned 2026-09-27 in Claude Design; the source files live outside the repo in Brad's `ECTLogger Logos` folder.

**Single source:** `frontend/src/components/brand/logo.ts` holds the mark's geometry, its two palettes (`LOGO_LIGHT`, `LOGO_DARK`), and the wordmark's letter outlines and colors. Nothing else carries its own copy of the art.
**React components:** `AppLogo` (the mark) and `AppWordmark` (the name). Always use them together as a heading or in the nav bar.
**Generated copies:** `frontend/scripts/build-logo-assets.mjs` writes the favicon (`frontend/public/logo.svg`), the email header copy (`backend/app/email/logo_svg.py`), the docs-site header logo (`_includes/site-brand.html`, both versions, with `assets/css/site.css` showing the one for the page's mode), and reference files in `docs/assets/` (`logo.svg`, `logo-dark.svg`, `lockup-light.svg`, `lockup-dark.svg`). Change the art in `logo.ts`, then run `node scripts/build-logo-assets.mjs` from `frontend/`. The printed net script builds its copy at run time with `logoMarkSvg`.

### Usage

| Context | Component call | Notes |
|---|---|---|
| Navigation bar | `<AppLogo size={30} variant="nav" />` + `<AppWordmark height={22} variant="nav" />` | Light mode: light mark, white wordmark, because the bar takes each named theme's color and white is the one text color that clashes with none of them. Dark mode: the bar is neutral, so dark mark and green/off-white wordmark |
| Login page, About dialog, Branding tab | `<AppLogo />` (+ `<AppWordmark />`) | Default `auto`: follows light/dark mode |
| Net and schedule report footer credit | `<AppLogo size={16} variant="light" />` (in `ReportFooter`) | Always light: the report prints on white paper. Deliberately small; the net's own logo leads the report, see "Reports" |
| Email HTML bodies | `LOGO_SVG` from `app/email/logo_svg.py`, 28 px | Light mark. Some mail clients drop inline SVG, so headings never depend on it; email subjects keep the 📻 emoji |
| Printed Net Script | `logoMarkSvg(LOGO_LIGHT, 32, ...)` | Light mark, embedded in the generated HTML |
| Favicon | `frontend/public/logo.svg` | Light mark (generated) |
| Docs site (ectlogger.us) header | `{% include site-brand.html %}` in `_layouts/shell.html` | Same rule as the app's nav bar: light mark + white wordmark on the blue light-mode header, dark lockup colors on the dark header. The site's favicon is `docs/assets/logo.svg` |

### Palettes

- **Light** (`LOGO_LIGHT`): green ring `#2f7a3c`, cream face `#f6f8f4`, pale green radar rings, slate antenna, green `#34913f` sweep and checkmark. A solid badge, so it reads on white and on every theme's colored nav bar.
- **Dark** (`LOGO_DARK`): the same ring, dark radar face `#0f2616`, bright green `#6fd67f` sweep and checkmark.
- **Wordmark**: "ECT" bold, "Logger" regular. `WORDMARK_LIGHT` green `#1d5e2a` / slate `#3b4750`, `WORDMARK_DARK` `#6fd67f` / `#e6ebe4`, `WORDMARK_ON_COLOR` all white (nav bar, light mode).

A logo uploaded under Admin → Branding replaces the mark everywhere `AppLogo` draws it; the wordmark stays.

### Do not

- Recolor the checkmark to anything other than green — it is the brand accent.
- Stretch the logo non-uniformly (always set equal `width` and `height`).
- Color the nav bar wordmark with anything but white in light mode; a green or theme-colored name clashes with some named themes.
- Paste a copy of the logo SVG into a new file. Import it from `brand/logo.ts`, or generate it with the build script.
- Replace the logo with the 📻 emoji anywhere in the UI — the emoji is reserved for email subject lines only.

---

## Core Principles

### Symmetry and Uniformity
Identical controls must look identical across every page. Before adding a new
interactive element, find the nearest existing analogue in the codebase and match
it — size, spacing, color, icon scale, and tooltip behavior.

Common failure modes to avoid:
- Mixed explicit `size` props on the same component type (e.g., some `Fab` with
  `size="medium"`, others defaulting to `large`)
- Icons rendered at `fontSize="small"` in one context and unsized in another
- Spacing that varies between similar card types
- Action buttons that appear at different vertical positions across pages

### Fixed-answer fields require a dropdown, radio group, or select — never free text

If a field's valid answers come from a known, closed list — and no other answer would
ever be correct — the input must be a `<Select>`/dropdown, a radio group, or an
autocomplete constrained to that list. It must never be a plain `TextField` backed only
by an advisory validator or a help-text popover explaining the valid values.

A validator that flags a bad value after the fact, or a "?" / help icon that shows the
operator what they're supposed to type, are not substitutes for a constrained input —
they let a typo or an invalid value through in the first place. This matters most where
the value feeds a machine-readable protocol or a downstream export: a mistyped code can
produce output that reads as wrong (or fails silently) for every recipient, which is a
correctness bug wearing a UI costume.

Example: the ARRL Radiogram's HX handling-instructions field (`HxCodeField.tsx`,
`RadiogramAssist.tsx`) has ten valid codes (HXA to HXG, HXI, HXR and HXT); it was originally a free
`TextField` with a `validator: "hx_code"` and a help popover listing the codes as
reference text. That is exactly the pattern this rule forbids — it was replaced with a
dropdown of those codes (plus an inline numeric field for the three that take a
parameter). The general rule, not just this one field, is what to apply going forward.

This does not apply to fields where free text is genuinely open-ended (a name, a note, a
message body) or where the "valid" set is unbounded/local (e.g. a net/path name — see
`RelayMethod`'s `path_name` in the traffic-handling design, which is deliberately free
text because every deployment's local nets differ).

### Branding

The application name is **ECTLogger** — no spaces, camel-cased. Always paired with the logo when rendered as a heading or in the nav bar; never the logo alone, never the name alone in primary headings.

The 📻 FM radio emoji is **retired from the UI** and reserved only for email subject lines (where it aids recognition in an inbox). Use the `AppLogo` component everywhere else.

---

## Usability Rules and Their Sources

Added 2026-12-23 with the Teams review. Many people running a team are retired volunteers, and others expect the app to work like the ones on their phone. Each rule names what the source says and, separately, what ECTLogger does about it.

| The source says | What ECTLogger does |
|---|---|
| Hiding a site's main navigation cut its discoverability almost in half ([NN/g, hamburger menus](https://www.nngroup.com/articles/hamburger-menus/)) | The team bar stays in view on the dashboard and area pages. Related areas share named menus. See "One Way In" and "Few Buttons, Then More" |
| An icon needs a text label beside it, since few icons mean the same thing to everyone ([NN/g, icon usability](https://www.nngroup.com/articles/icon-usability/)) | A button that does something carries a word. Icon-only is for the sort and view toggles, the back arrow, the download icons in a report's or record's title row, and a dialog's own controls |
| Use at least 12-point type for older readers, and keep links from crowding each other ([NN/g, usability for seniors](https://www.nngroup.com/articles/usability-for-senior-citizens/), [improvements for seniors](https://www.nngroup.com/articles/usability-seniors-improvements/)) | Text on the Teams pages is `body2` (14px) or larger, body text is 16px, and buttons keep the 44px target. 14px is still under 12-point (16px), so put anything a person must act on in `body1` |
| About half of the older people studied keep written steps for the sites they use, so moving things costs them ([NN/g, improvements for seniors](https://www.nngroup.com/articles/usability-seniors-improvements/)) | Pages people already know keep their layout. Move a button only for a reason worth relearning it, and update its help page in the same change |
| Text needs 4.5:1 contrast, pages need a title that says what they are, and the same thing keeps the same name everywhere ([W3C, developing for older users](https://www.w3.org/WAI/older-users/developing/): 1.4.3, 2.4.2, 3.2.4) | See "Contrast", "Browser Tab Names" and "One Name per Thing" |

### One Way In

The team bar is the way into a team's areas. It stays below the team title on the dashboard and the first page of each area. It marks the current area and shows the same links to each viewer throughout the team. Use tabs for views of one thing, such as a member's record.

On the dashboard, deployment alerts that need an answer come first. Open activities come first among the panels. Each shows up to eight of the people in, starting with anyone overdue, and links to the activity for the rest. A row can link to the activity, record, or task it names. See `components/teams/TeamWorkspace.tsx` and `pages/teams/TeamHome.tsx`.

### Few Buttons, Then More

- **Show what most people will press**: one contained button for the likeliest next step, then up to three outlined ones.
- **Everything else goes under More** for actions, or **All areas** for team navigation. Each button has its label.
- **Never put these in More**: the page's main action, anything urgent (Heard, I'm OK, Report a problem), or a warning. On a page toolbar, the red closing action goes to the bottom of More on a phone, where the row holds two buttons.
- A list row has one main action. Its details and other actions open from the row, under **Details** or an arrow, with their labels.
- A count shows only when it isn't zero.
- Reference: `pages/teams/TeamAssetPage.tsx`. A page with more actions than that uses a [Page Toolbar](#page-toolbar).

### Section Lists

More than about six sections of settings are a list, each with its name and a line saying what it covers, not a row of tabs that scrolls out of sight. Each opens on its own with a back arrow to the list. Reference: `pages/teams/TeamManage.tsx`. The Admin panel keeps its tabs.

### One Name per Thing

| Use | Not |
|---|---|
| Roster | Members, for the page |
| Run by, or "the person running it" | Keeper |
| Member status | Stage, for a person. A deployment has a stage |
| Confirm record | Still correct |
| Library (a team's own), Shared library (everyone's) | Library for both |

Code and API names (`keeper`, `stage`) stay as they are.

### Contrast

Text and the icons that carry meaning are at least 4.5:1 on whatever is behind them, striped rows included. MUI's own light-mode orange (`#ed6c02`, 3.1:1 on white) and light blue (`#0288d1`, 3.9:1) are below that, so `theme/themes.ts` sets darker ones (`LIGHT_WARNING`, `LIGHT_INFO`), and `stripedRows` darkens blue links and buttons on a tinted row. `theme/contrast.test.ts` measures them. Use the theme's colors, never a hex value of your own.

### Keyboard Outline, Less Motion and High Contrast

The theme (`App.tsx::buildTheme`) turns on three things for every MUI control:

- **Outline.** The button reached with Tab gets a 2 px outline. A box that hides its overflow and is only as tall as its buttons cuts it off: draw it inside there, with `outlineOffset: '-2px'` on `&.Mui-focusVisible` (`PageToolbar.tsx`). Never set `outline: 'none'`.
- **Less motion.** Menus and dialogs open without moving when the device asks for that. An animation that repeats uses `attention()` from `utils/motion.ts`, which takes the still look that stands in for it, and scrolling to a row uses `scrollBehavior()`. A one-time color flash stays, because it tells the reader something.
- **Windows High Contrast.** The browser replaces colors, so nothing may depend on a fill alone: keep a border or a word. A color that is the thing being chosen keeps itself with `forcedColorAdjust: 'none'` (`ThemeSwatchPicker.tsx`).

### Browser Tab Names

Every route has a name in `utils/pageTitle.ts::PAGE_TITLES`; the test fails for one without. A page about one thing adds that thing's name with `usePageName(net?.name)`, so several open tabs can be told apart.

### Dates and Blank Values

- A date with a time on the Teams pages is `formatShortDateTime` ("Dec 22, 2026, 6:37 PM EST"), with no seconds.
- A list row leaves out a line that would only say "Unknown". A record's own page says **Not recorded**.

---

## Typography

MUI's default Roboto font stack is used throughout. Do not override `fontFamily` or set explicit `fontWeight` on page-level headings — use the variant's defaults so all pages look consistent.

### Page heading standard

Every top-level page heading uses this pattern:

{% raw %}
```tsx
<Typography variant="h4" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
  <SomeIcon sx={{ fontSize: 32, color: 'text.primary' }} />
  Page Title
</Typography>
```
{% endraw %}

On mobile (`xs`) the variant drops to `h5`; the icon scales proportionally (24 px on mobile, 32 px on desktop).

Each page icon carries `fontSize: 32` and `color: 'text.primary'` via its `sx` prop, as shown above.

| Page | Icon | Mobile label |
|---|---|---|
| Active Nets | `CellTowerIcon` | "Active" |
| Net Schedule | 📅 inline emoji | "Schedule" |
| Statistics | `BarChartIcon` | "Statistics" |

**Rules:**
- Never add `fontWeight="bold"` to a page `h4` heading — it makes that page visually heavier than its siblings.
- Never nest a heading inside a `<Box>` with a subtitle below it just to add an icon — use the flex Typography pattern above.
- Icons in page headings use `color: 'text.primary'`, not `color: 'primary.main'`, so they don't compete with action buttons.

### Type scale

| Role | Variant | Notes |
|---|---|---|
| Page title | `h4` (desktop) / `h5` (mobile) | With icon, flex row |
| Section title | `h5` or `h6` | No icon |
| Card title | `subtitle1` or `body1` with `fontWeight="medium"` | |
| Body / description | `body1` | Default weight |
| Caption / meta | `body2` or `caption` with `color="text.secondary"` | `body2` (14px) on the Teams pages; see "Usability Rules and Their Sources" |
| Chip / badge label | `caption` | |

### Professional UI
- Every interactive element has a visible affordance (hover state, cursor change,
  or tooltip).
- Destructive actions (delete, ban) use `color="error"`. Affirmative actions use
  `color="primary"` or `color="success"`. Dialog buttons follow the fuller
  scheme in "Dialog Button Colors" below.
- Loading states are always indicated — never leave a button or section blank
  while data is fetching. Use `<CircularProgress size={20} />` inline in buttons,
  `<CircularProgress />` centered in content areas.
- Empty states always have a message. Never render a blank box.

### Thoughtful UX
- Primary action per page/section should be the most visually prominent element.
- Secondary and tertiary actions are visually subordinate.
- Confirmation dialogs are required before irreversible actions (delete, archive,
  ban). Do not ask for confirmation on reversible actions.
- Inline editing is preferred over dialog editing for single-field changes.
- Snackbar messages confirm success or explain failure. Duration: 4 s for success,
  persistent (no auto-hide) is not used — keep messages brief enough for 4–6 s.

---

## Theme & Dark Mode Compliance

Every custom color (background, border, divider, hover state, text) must
render correctly in both light and dark mode. The app's theme toggle flips
MUI's `palette.mode` at runtime — a component that hardcodes light-mode hex
values will look broken (invisible, low contrast, or jarring bright-on-dark)
the moment a user switches themes, even if it looked fine during development
in light mode. This was the root cause of the July 2026 net-view toolbar bug:
the command bar's chrome was hardcoded to light-mode hex, so it stayed a
bright light-gray strip with near-black text in dark mode instead of adapting.

### Preferred approach: theme tokens

For anything MUI already themes, use the token instead of a literal hex value
— it resolves automatically per mode, no conditional needed:

| Instead of | Use |
|---|---|
| `'#ffffff'` / `'#1e1e1e'` background | `'background.paper'` or `'background.default'` |
| `'#000000'` / near-black text | `'text.primary'` |
| Muted gray text | `'text.secondary'` |
| Light gray border | `'divider'` |

### When a token doesn't fit: `useTheme()` + `palette.mode`

Some UI (dense toolbars with per-item brand colors, tinted status chips)
needs values MUI doesn't expose as a token. Gate those explicitly:

{% raw %}
```tsx
const theme = useTheme();
const isDarkMode = theme.palette.mode === 'dark';

sx={{
  backgroundColor: isDarkMode ? 'rgba(255,255,255,0.04)' : '#f7f8f9',
  borderColor: isDarkMode ? 'rgba(255,255,255,0.12)' : '#e4e6e9',
  color: isDarkMode ? '#e8eaed' : '#25282c',
}}
```
{% endraw %}

Saturated **semantic** hues — MUI's fixed warning/success/error/info palette
(e.g. `#ed6c02`, `#4caf50`) used to signal meaning ("this is destructive",
"this succeeded") — generally do **not** need a second dark-mode variant;
they already carry enough contrast on a dark surface. It's specifically
**neutral grays, near-black, and near-white** chrome — backgrounds, borders,
dividers, label text, hover states — that break in the opposite theme and
need explicit `isDarkMode` handling.

### Reference implementation

`NetViewHeader.tsx`'s command bar (see "Net View Toolbar" below) — the
strip's background, top/bottom border, group divider, hover state, and
neutral gray icons are all gated on `isDarkMode`; semantic-hued icons are
left unconditional.

### Before shipping

Toggle dark mode and check the new UI in both modes before considering a
change done — do not assume a literal color "probably" works in the other
theme just because it looked right in whichever mode you happened to be
testing in.

### Multi-theme compliance (named color themes)

The app also ships multiple named color themes (Profile → Settings; system
default in Admin → Themes — see `docs/DEVELOPMENT.md` "Theming"), not just
one fixed blue/pink palette with a dark variant. **A saturated hue meant to
read as "the app's brand color" is a different case from a semantic hue
above** — it must use the `primary.main` / `secondary.main` tokens (or
`theme.palette.primary.main` via `useTheme()`) instead of a literal hex, so
it follows whichever theme the viewer has selected. A hardcoded `#1976d2`
icon or link color is not a neutral choice anymore — it's specifically
*ectlogger-blue's* primary, and looks like a bug (a stray blue accent that
doesn't match anything else on screen) to a user running Forest, Ocean,
Sunset, or Berry. This is why the earlier example above no longer lists
`#1976d2` as a hardcode-safe brand hue — it used to be, before named themes
existed.

**Exception — printed, exported, and emailed HTML.** Net scripts
(`NetScript.tsx`), announcement printouts (`Announcements.tsx`,
`ScheduleAnnouncements.tsx`), and outbound email templates render a
standalone HTML string outside the app's React tree and MUI
`ThemeProvider` entirely — there is no theme to read at render time, and
arguably shouldn't be one: a printed net script or a digest email is a
fixed document, not a live view, so it intentionally keeps ECTLogger's
brand blue (`#1976d2`) regardless of the recipient's personal in-app theme
choice, the same way a PDF letterhead doesn't change per reader. Only the
in-app, on-screen rendering of that same content (e.g. the announcement
panel's on-screen heading color) needs to follow the active theme.

---

## Floating Action Buttons (FABs)

FABs appear at the bottom-right of pages that have primary creation/navigation actions.

### Sizing
All FABs use the MUI default size (`large`, 56 px). Do **not** set `size="medium"`
or `size="small"` on any FAB — this was a prior inconsistency that has been
corrected. The default large size gives a consistent 56 px touch target across
the app.

{% raw %}
```tsx
// Correct
<Fab color="primary" aria-label="create net" sx={{ position: 'fixed', bottom: 16, right: 16 }}>
  <AddIcon />
</Fab>

// Wrong — do not mix explicit size on some but not others
<Fab size="medium" ...>
```
{% endraw %}

### Positioning
FABs stack from right to left at `bottom: 16, right: 16`. Each subsequent FAB adds
64 px to `right` (56 px button + 8 px gap): 16 → 80 → 144 → 208.

### Page clearance
The What's New button (`ChangelogNotification.tsx`) is a FAB fixed at
`bottom: 16, left: 16` on every page, and page FABs sit at the bottom-right.
Any page whose content can scroll down to the bottom corners (a list, or a form
with its action buttons at the end) adds `pb: 12` (96 px) to its page
`Container`, so the last row can scroll clear of the 72 px the FABs occupy.
Dashboard, Scheduler, Create/Edit Net, and Create/Edit Schedule follow this;
without it, a form's Cancel/Next buttons end up underneath the info button on a phone.

---

## Tabbed Form Footer

The Cancel / Previous / Next / Save footer of the tabbed Create/Edit Net and
Create/Edit Schedule forms is one shared component,
`components/forms/FormWizardFooter.tsx`. Never hand-build this row on a page;
pass callbacks (omit `onPrevious`/`onNext` to hide them) and the submit
button(s) as children.

- **Desktop:** one row, navigation on the left, submit button(s) pushed right.
- **Phone (xs):** exactly two rows. Row 1 is Cancel | Previous | Next in equal
  thirds with no icons, and each button keeps its own column, so Next does not
  move when Previous is hidden on the first tab. Row 2 is the submit button(s)
  at full width; two submits split it evenly, and their labels may take two
  lines on the narrowest phones.
- A validation hint for a disabled Next (`nextHint`) sits under the navigation
  row, not inside a button column.
- The forms' `Paper` uses `p: xs 2, sm 3` so row 1 fits a 320 px phone.

### Color convention
| Role | color |
|---|---|
| Primary creation action (Create net, Create schedule) | `"primary"` |
| Secondary actions (Filter, Archive, Merge) | `"default"` |
| Active state (Filter is on) | `"primary"` |

### Tooltip
Every FAB must have a `<Tooltip>` with a concise label. The label should be a
verb phrase: "Create new net", "Filter nets", "View archived nets".

---

## Folding Form Sections (`FoldingFormSection.tsx`)

A long settings form groups its optional switches into sections, and a
section nobody uses folds away. The first use is the feature switches on the
Basic Info tab of the net and schedule forms
(`components/forms/NetFeaturesPanel.tsx`, shared by both forms so they cannot
drift): **General Net Features** is always open, while **Community Net
Features**, **ARES & EmComm Features** and **SKYWARN Features** fold.

- **One component.** Use `components/forms/FoldingFormSection.tsx` (an MUI
  `Accordion`, `variant="outlined"`, `elevation={0}`, `disableGutters`, with a
  rounded border and the default divider line hidden). Never hand-build
  another folding row.
- **The folded row says what is inside.** It shows the section title in
  bold, a muted "N options" count, the section's one-line caption, and a
  small outlined primary chip for each option that is on ("ICS-309",
  "Sites (3)", "RRI strips"). A folded section with chips tells the user
  something is set in there without opening it.
- **It reads as something to open.** "Show options" (or "Hide" when open)
  sits at the right in the primary color, beside the expand arrow. The whole
  row is the button (48 px tall, keyboard focusable, `aria-expanded`, and
  `aria-controls` pointing at the region).
- **Start open when in use.** A section starts open when any of its options
  is on, and folded otherwise, on create and on edit. A switch that is on by
  default and only refines another option (Hide muted stations from ICS-309,
  Allow stations to self-report) does not count, or the section would open
  on every new form. Keep the rule in a pure, tested helper
  (`utils/netFeatureSections.ts`), not in the component.
- **Decide once, after the data loads.** In edit mode the record loads after
  the first render, so the open/folded state stays undecided until the page
  says its data is loaded, then is set once. It is never folded again by
  the code: switching off the last option leaves the section open. The state
  lives on the page, not in the tab, because a tab unmounts when another tab
  is shown.
- **A long list folds the same way.** A list grouped by level (Teams
  training on Manage > Training and on a member's record) folds each level
  with the same component, passing `summary` ("20 items, 2 required",
  "6 of 6 required") in place of the option count and `showLabel="Show"`.
  Which levels start open is a pure helper (`utils/teamTraining.ts`
  `manageOpenLevels`, `memberOpenLevels`), decided once.
- **Not for required fields.** Anything the form insists on stays outside a
  folding section, and so does anything most users set every time.
- **Phone width.** The summary is a wrapping row: the title, the count, and
  "Show options" (always at the right edge, on its own line if the title
  leaves no room), then the caption and the chips, each on a full line of
  their own. Check it at 400 px.

---

## Dialog Button Colors

A dialog's buttons are colored by **what the action does**, so the color alone
says whether a click is safe. Adopted 2026-10-27 after the Close Net dialog drew
its everyday choice in red and a net manager (UFB New England, net 139) couldn't
tell which button to press.

| Style | MUI props | Means | Examples |
|---|---|---|---|
| Outline only | `variant="outlined" color="inherit"` | Back out or look; changes nothing | Cancel, Review |
| Blue solid | `variant="contained" color="primary"` | The ordinary next step, can be undone | Save, Start net |
| Green solid | `variant="contained" color="success"` | Finishes something and sends it out | Close and send the log, Send log |
| Orange solid | `variant="contained" color="warning"` | Goes ahead but leaves something unfinished, or carries a caveat | Finish the log later |
| Red solid | `variant="contained" color="error"` | Destroys something or can't be taken back | Delete, Remove and block, Cancel net |

- A second choice of the same kind next to a solid one is the **outlined** form
  of the same color (Accept all and send beside Close and send the log).
- **Red is only for destruction.** Closing a net is not destructive; deleting it
  is. A red everyday button teaches people to ignore red.
- Buttons sit on **one right-aligned row** (`flexWrap: 'wrap'`, so a narrow
  screen wraps instead of scrolling), ordered as in "Ordering within a row":
  back out first, the main action last.
- A button whose request takes a moment shows `<CircularProgress size={20} />`
  as its start icon, and the dialog's buttons are disabled until it finishes.
  Never leave a dialog clickable while its request runs: a second click reaches
  a server that already acted.
- Reference implementation: the Close Net dialog in
  `components/netview/NetControlDialogs.tsx`. Older dialogs are being moved to
  this scheme; follow it in any dialog you add or touch.

---

## Toolbar Icon Buttons

All toolbar buttons use `size="small"` with `variant="outlined"` (or
`variant="contained"` for the primary affirmative action in each context, such
as Start, Go Live, Check In, and Close Net). All icon buttons carry a `<Tooltip>`
so users can hover to reveal the function. Never add a toolbar icon without a tooltip.

Color conventions (all from MUI palette or literal hex):
| Color | Usage |
|---|---|
| Default MUI primary/success/error/warning | Standard affirmative, destructive, warning actions |
| `#4caf50` green | CSV export |
| `#2e7d32` dark green | CSV import |
| `#009688` teal | ICS-309 export |
| `#ff9800` orange | Statistics |
| `#9c27b0` purple | Audio stream, role management |

These conventions apply to the net view toolbar. Actions in a **card footer** use
`<CardActionButton>` instead — same colors, but always paired with a text label.
See Card Action Buttons below.

---

## Tooltip Positioning

Every `<Tooltip>` in the app gets its positioning behavior from a single
`MuiTooltip` theme default in `App.tsx` — never add per-instance `PopperProps`
or positioning `sx` overrides to work around a placement problem; fix (or
extend) the theme default instead, or the same problem resurfaces on the next
toolbar someone builds. Three things it enforces everywhere:

- **Tooltips never intercept the click meant for what they're covering.**
  `disableInteractive: true` gives every tooltip's popper `pointer-events:
  none`. Toolbars in this app pack icon-only buttons into dense rows (26 px
  desktop-dense, see the toolbar height exception above), so a tooltip
  routinely overlaps a neighboring button — without this, hovering one
  button's tooltip and moving to click made the cursor land on the
  tooltip's own (selectable) text instead of the button underneath. No
  tooltip in this app holds content worth hovering into (a link, a button),
  so there is no cost to always disabling that interactivity.
- **Tooltips stay below their anchor and inside the viewport.** `flip` is
  disabled (a tooltip never jumps above its button, which would cover the
  toolbar row itself) and `preventOverflow` runs with `altAxis: true` and
  `boundary: 'viewport'` — explicitly the browser viewport, not Popper's own
  default of "clippingParents". Toolbars here routinely clip their own
  overflow (the collapse ladder, a panel's icon row), and a `Tooltip`
  portals to `document.body` — it already renders outside that clipping
  visually, so leaving the boundary at its default squeezed the tooltip's
  computed position into that tiny clipped box instead of the actual
  screen.
- **Tooltips render correctly under NetView's short-viewport zoom.**
  NetView.tsx applies a CSS `zoom` to `<body>` to fit the logging panel on
  short screens (see "Net-Paused Indicator" area of this doc / `NetView.tsx`
  for the zoom logic itself). Popper.js has no notion of the non-standard
  `zoom` property — it only compensates for CSS `transform` scaling — so it
  measured the anchor's already-zoomed position and wrote that same number
  into the tooltip's own `top`/`left`, which the browser then zoomed a
  *second* time on paint, landing the tooltip almost exactly on top of its
  own anchor. The `compensateZoom` Popper modifier (in the same `App.tsx`
  theme default) divides the tooltip's computed position back up by the
  current zoom factor before it's written, undoing that double scaling. It
  no-ops everywhere zoom isn't active.

Per-instance `placement="top"` / `placement="right"` overrides (the check-in
status legend, `CheckInTable.tsx`'s status icons) are unaffected — an
explicit `placement` always wins over the theme default, as normal.

**Menu/Select dropdowns need the same zoom fix, via a different mechanism.**
Reported: opening the Traffic panel's Export menu on a short screen placed it
in the middle of the page instead of under its button — the exact same
double-scaling bug as above (`anchorEl.getBoundingClientRect()` is already
zoomed; writing that number onto another descendant of the zoomed body
zooms it again), but hitting `<Menu>`/`<Select>`, which are built on MUI's
`Popover`, not `Popper`. Popover's positioning math
(`Popover.js::getPositioningStyle`) is a private calculation with no
modifier pipeline — nothing to intercept before the wrong value lands in
the DOM, unlike Tooltip. `utils/zoomAwarePopovers.ts`'s
`watchZoomAwarePopovers()` corrects it after the fact instead, via a
`MutationObserver` watching for `.MuiPopover-paper` elements (Menu's own
class plus Select's dropdown, which is also Popover-based) and dividing
their `top`/`left` by the current zoom the same way the Tooltip modifier
does its own output, re-applying on every subsequent reposition (scroll,
resize, reopen). Started and stopped inside NetView's existing zoom effect
— the only page this zoom ever applies to — rather than run for the app's
whole lifetime, so the observer's cost isn't paid on pages that can never
be zoomed.

This is the one deliberate exception to "fix the theme default, don't patch
the DOM" above: Popover genuinely leaves no other way in.

**Never compare style strings to detect this correction's own echo.** The
observer necessarily sees the write it just made, so it has to tell its own
write apart from a fresh position from Popover. Comparing
`element.style.top` against the exact string that was written there does
*not* work: the browser re-serializes whatever float it is handed (write
`253.74999999999997px`, read back `253.75px`), so the echo goes
unrecognized and the paper is corrected again on every mutation. Each pass
divides by zoom again, so the coordinate compounds (x1.25 per pass at zoom
0.8) and runs away within a few hundred mutations. Reported from
production: every Menu and Select on the net view opened at roughly 1e23px
— completely off-screen — for anyone on a viewport under 800px tall, which
reads to the operator as a dropdown that does nothing at all, with no
console error to hint otherwise. Compare **numerically, with a tolerance**
(`isEchoOfOwnWrite`), and keep the divergence guard
(`isPlausiblePosition`) that refuses to write an implausible coordinate —
leaving a menu slightly misplaced is always better than flinging it
somewhere invisible, because a misplaced menu still tells the operator the
control works.

Note this bug is invisible at any viewport ≥ 800px tall, since the zoom is
never applied there — so it cannot be found by testing on a roomy monitor.
Verify dropdown changes at a short viewport specifically.

---

## Markdown Write/Preview Toggle

Net script, per-net notes, and schedule announcements are all markdown fields.
Every editor for these fields (the Create Net / Create Schedule form panels, and
the three floating net-view dialogs) offers a **Write / Preview** toggle so the
rendered output can be checked before saving.

- Rendering goes through the single shared component
  `frontend/src/components/shared/MarkdownRender.tsx` — never inline a second
  `ReactMarkdown` block. It wraps `react-markdown` + `remark-gfm` + `remark-breaks`
  + `remark-flexible-markers` (parses `==text==` into a `<mark>` element, styled
  as a classic yellow highlighter in both style `variant`s) and the
  delimiter-normalizing helper, and exposes two heading-style `variant`s
  (`bordered` for net script, `colored` for notes/announcements) matching the
  styles already established in the dialogs.
- The toggle is a `ToggleButtonGroup` (`size="small"`, `exclusive`), not a plain
  `IconButton` — its two states must both stay visible so the current mode is
  never ambiguous.
  - In the roomy Create Net / Create Schedule form panels
    (`NetScriptPanel.tsx`, `AnnouncementsPanel.tsx`), use text-labeled
    `ToggleButton`s ("Write" / "Preview") positioned top-right of the panel.
  - In the narrower floating dialogs (`NetScript.tsx`, `Announcements.tsx`,
    `ScheduleAnnouncements.tsx`), use icon-only `ToggleButton`s (`EditIcon` /
    `VisibilityIcon`, each wrapped in a `Tooltip`) inside the existing edit
    toolbar row, since horizontal space is tighter there. The toggle only
    appears while `editing` is true — Preview shows the live in-progress edit,
    not the last-saved value.
- Switching to Preview swaps out the formatting toolbar and textarea entirely
  (not a side-by-side split) — this matches the space-constrained dialogs and
  keeps behavior identical across all five editor locations.

---

## Tabs

### Scrollable tabs (required pattern)
Every tab row is `<ScrollableTabs>` (`components/shared/ScrollableTabs.tsx`),
never a bare MUI `<Tabs>`. Tabs stay on one line and never wrap; when they
don't fit, the row scrolls by whatever the user has:

- **Arrows** at each end (`scrollButtons="auto"`): shown only when the row
  overflows, and hidden below the `sm` breakpoint, where a finger swipe
  scrolls the row.
- **Click and drag** with a mouse. A release after a drag does not switch tabs.
- **The mouse wheel** while the pointer is over the row. Once the row reaches
  an end, the wheel scrolls the page again. Shift+wheel and trackpad sideways
  swipes scroll natively.

The component fixes `variant` and `scrollButtons`, so a page cannot set them.
Until 2026-11-15 this section required `scrollButtons={false}`, and a mouse
user could only reach Admin's last tabs with Shift+wheel, which few know;
four pages had already drifted to `"auto"` on their own.

{% raw %}
```tsx
<ScrollableTabs
  value={tabValue}
  onChange={(_, v) => setTabValue(v)}
  sx={{
    borderBottom: 1,
    borderColor: 'divider',
    '& .MuiTab-root': { minWidth: { xs: 72, sm: 100 }, px: { xs: 1, sm: 2 } },
  }}
>
```
{% endraw %}

Pair with responsive `minWidth` and `px` to shrink tabs before overflow is
needed. Admin uses `minWidth: { xs: 72, sm: 100 }`; Profile uses
`minWidth: { xs: 80, sm: 120 }` (fewer tabs, more room per tab).

### Swipe-to-switch (required for pages with tabs)
Wrap the `<Paper>` containing the tabs in touch handlers so users can swipe
horizontally to advance or retreat tabs. Only horizontal swipes are captured;
vertical scrolls pass through.

Also skip the swipe entirely when the gesture starts inside a nested
horizontally-scrollable element — a wide `<TableContainer>` on a narrow
screen, or the `<Tabs>` scroller itself when tabs overflow. Without this
check, dragging that content sideways reads as "dominant X, >50px" just like
an intentional tab swipe and steals the gesture from native scrolling mid-drag
(regressed on Admin's Users tab in 2026-07: swiping the wide user table kept
flipping tabs, made worse by that tab's slow reload). Detect it by walking up
from `e.target` to the `Paper` boundary at `touchstart` looking for
`scrollWidth > clientWidth`.

```tsx
const touchStartX = useRef<number | null>(null);
const touchStartY = useRef<number | null>(null);
const touchOnScrollable = useRef(false);

const handleTouchStart = (e: React.TouchEvent) => {
  touchStartX.current = e.touches[0].clientX;
  touchStartY.current = e.touches[0].clientY;
  touchOnScrollable.current = false;
  let el = e.target as HTMLElement | null;
  while (el && el !== e.currentTarget) {
    if (el.scrollWidth > el.clientWidth) {
      touchOnScrollable.current = true;
      break;
    }
    el = el.parentElement;
  }
};

const handleTouchEnd = (e: React.TouchEvent) => {
  if (touchStartX.current === null || touchStartY.current === null) return;
  const deltaX = e.changedTouches[0].clientX - touchStartX.current;
  const deltaY = e.changedTouches[0].clientY - touchStartY.current;
  touchStartX.current = null;
  touchStartY.current = null;
  if (touchOnScrollable.current) return;
  if (Math.abs(deltaX) < 50 || Math.abs(deltaY) > Math.abs(deltaX)) return;
  setTabValue(v => deltaX < 0 ? Math.min(v + 1, MAX_TAB_INDEX) : Math.max(v - 1, 0));
};

// On the Paper:
<Paper onTouchStart={handleTouchStart} onTouchEnd={handleTouchEnd}>
```

---

## Page Toolbar

`components/shared/PageToolbar.tsx`, for a page whose actions are used over and over: a team's page and an activity (Brad, 2026-12-24: rows of outlined buttons looked cluttered on a phone, and he wanted something like the net view's command bar). A page with one to three steps, such as a radio plan or a deployment, keeps [buttons](#few-buttons-then-more).

- **One row that never wraps.** Every button has its icon and its words. What doesn't fit, measured, moves into **More** in words, the lowest `keep` first. It is never cut down to a bare icon, which the net view does because it has three times the actions.
- **Order:** what is used all evening, then groups with a drop-down named for what they act on (People, Write up, Change, Download), then the red closing action at the right end.
- **The viewer's own action is not on it.** Tag me in and Apply are filled buttons above it, where somebody new looks first.
- 36 px high with a mouse, 44 px on a phone or any touch screen. The icon carries the primary color and the words the text color.
- Its background and border are theme tokens, so it needs no dark-mode case.

The team bar uses the same measured row for navigation. Overview and the section links come first, with the viewer's own record and staff links at the right. Each menu lists the areas with their short status. The current link has `aria-current="page"`, and its menu button takes the same highlight. Narrow screens put the links that do not fit into **All areas**, with two columns and touch rows of at least 44 px. Hide the bar in print. The sign-in tablet has its own route outside the app layout. The description shows on the overview only, so an area's own title stays near the top. The title and bar stay on screen while the team is read again, and each area's status is read again when somebody leaves that area (`components/teams/useTeamAreaData.ts`).

## Page Width

The team dashboard, team title and team bar use the full width, as the net view does. The dashboard has a two-thirds column for Open now, Coming up and Team nets, and a one-third column for Getting started, Needs attention and recent records, in that order. The panels stack on a phone, with Open now first. When there is nothing in the right column, the left fills the row.

Other pages use one of two `Container` widths.

| `maxWidth` | Used for |
|---|---|
| `lg` (1200 px) | Lists, records and tools, including Nets, Schedule and the contents of team area pages |
| `md` (900 px) | Forms and pages of reading text, so lines stay readable: applying, invitations, letters, the edit pages, a library page |

Loading and error states use the same width as the page.

## Net View Toolbar (NetViewHeader.tsx) — "Command Bar" (3a)

The per-net toolbar is a **full-width command bar** rendered as a sibling
above the check-in table / chat two-column body — not nested inside a `Grid
item`. This spans the entire page width so the check-in table header and the
Chat panel header land on the same top edge again.

### Title row

`display:flex; align-items:baseline; gap:10px`, above the command bar:

- **Net name** — `Typography variant="h5" component="h1"`, `flex:0 0 auto`,
  `white-space:nowrap`. Use the variant's default weight/size (do not
  hardcode a px value — see Typography rules above).
- **Description** — `flex:1 1 auto; min-width:40px`, ellipsis-truncated to
  one line, italic, `color:text.secondary`, prefixed `— `, dotted
  bottom border, `cursor:pointer`. Native `title` attribute carries the full
  text as a hover tooltip. Rendered only when `net.description` exists.
- **More / Hide toggle** — text button (info icon 16px + label), `12px/500`,
  `primary.main`, hover tint `rgba(25,118,210,.08)`. Clicking it (or the
  description itself) opens the full description in a **`Popover` anchored to
  the description element**, floating over the page. It must not render inline
  in normal flow — doing so pushed the command bar and the whole table/chat
  body down on expand and yanked them back up on collapse. Collapsed by
  default on every page load.
- **Status/stat/frequency chip cluster** — `flex:0 0 auto; ml:auto`, right end
  of the row. Status, countdown, duration, stations, rechecks, checked out,
  online, and guests, **plus the frequency chips**, which moved here from their
  own row below the toolbar. This consolidation — not a separate chip row — is
  what lets the table/chat panel headers line up. There is deliberately **no
  edit-times pencil here**: actual start/end time correction lives in the
  Basic Info tab of Edit net, where
  it sits with the rest of the net's fields instead of hiding behind an
  unlabelled icon among read-only chips.
- On mobile the chip cluster **wraps** onto additional lines rather than forcing
  the page into horizontal scroll.

### Command bar

The two layouts share the actions in `netToolbarItems.tsx`. Each definition
carries its permission, handler, tooltip, button state, earlier position,
and grouped position. `arrangeNetToolbar` places the visible actions.
Its tests compare the action sets for both layouts.

The grouped bar is the default. Its flush buttons use the theme's paper,
divider, text and action colors. A menu appears when it has an available
entry. A single panel appears as its own button. The Net menu always has
**Earlier toolbar**. Each menu has named entries and keyboard navigation.

- On the left, **Open lobby**, **Start net**, **Bulk add**, **Search**, **Map**,
  **Sites**, and **Traffic** come before **Panels**, **Net**, and **Reports**.
- **Panels** holds **Notes**, **Script**, **Announcements**, and **Coverage**.
  A tick marks an open panel.
- **Net** holds **Net info**, **Stats**, **Website**, **Audio**, **Topics**,
  **Drill plan**, and **Off-net**, then **Edit net**, **Roles**, and **Import**,
  then **Archive**, **Unarchive**, and red **Delete**. Each set has a line
  between it and the next. **Earlier toolbar** is last.
- **Reports** keeps its three sets of downloads for running the net, incident
  forms, and the finished log. Its contents and permissions stay the same.
- On the right, **Check in**, **Raise hand**, **I hear**, **Claim NCS**,
  **Go live**, and **Reopen** come before **You** and red **Close net**.
- **You** shows your status while checked in. **Away** takes precedence over
  **NCS**. An orange tint and a **Return** button mark a break. The menu
  shows **Acting as** for stations that can switch roles, then **Edit my
  check-in**, **Step away**, **Just listening**, and red **Check out**. The
  only active NCS still gets a confirmation before stepping away.

The earlier bar keeps the original Information and Management strips, their
divider and button order. Its **More** menu always contains **New toolbar**.
Both layouts are available under **Net toolbar** in Profile > Settings.

**Net info** opens the public net card for every viewer. It also lists
blocked stations with **Unblock** for those who may block. **Topics** opens the
prior topics and lets staff set the current topic. The panel and dialog
behavior belongs to their existing handlers.

### Collapse ladder

`NetToolbarBar` measures the row with a `ResizeObserver` and hidden button
samples. It uses post-zoom widths on both sides of the calculation because
Net View can scale to fit a short screen. The row stays on one line. The
lowest-priority buttons lose their labels first, then move into **More**.
On a phone, the grouped bar moves buttons into **More** before dropping
labels, and **I hear** goes before **Raise hand**. A menu that moves there opens from **More** with the same entries.
The earlier bar keeps its icon-first ladder.

**Open lobby**, **Start net**, **Check in**, **Go live**, **Close net**, and
the grouped bar's **Return** keep their labels and stay on the bar. The
topic and poll reminder is measured with **Start net** or **Go live**.
The grouped bar's buttons and menu entries have a 44 px touch target on a
phone or touch screen, and the earlier bar keeps its 30 px height on a phone
and 26 px elsewhere. Icon buttons keep their accessible names and tooltips.

When adding an action, give it a place in both layouts in the same
definition. Keep viewer permissions on that definition.

---

## Side-Panel Dialogs Belong to the Page, Not the Panel

A dialog opened from a side panel (Traffic, Coverage, Map, Script,
Announcements) must be **mounted by the host page** — `NetView.tsx` or
`NetPaneWindow.tsx` — with the panel receiving only a callback that opens it.
`CheckInFormDialog`, `CanHearDialog`, `RoleAssignmentDialog`, and
`FileTrafficDialog` all follow this; none of them is mounted inside a panel.

The reason is structural, not stylistic. Every one of these panels renders
**twice** in the tree — a docked copy inside its column and a floating copy
in a `FloatingWindow` — chosen by a `dockedPref` boolean (gated on `isXlUp`
too for the left-column panels; see "Docked Pane Width Gating" below). That
switch can happen automatically — an ordinary window resize, or plugging a
laptop into a projector, can cross the left column's xl breakpoint — which
unmounts one subtree and mounts the other. Anything the panel owned goes
with it. A compose dialog owned by the Traffic panel took a half-typed
radiogram with it every time.

Two rules follow:

1. **Dialog state lives on the page.** The panel gets `onCompose`-style
   props. A host that mounts no dialog should not render the button at all,
   rather than rendering one that does nothing.
2. **Report results by event, not by callback.** The panel that opened a
   dialog may be a sibling, a floating window, or closed by the time the
   dialog finishes. Dispatch a `CustomEvent` on `window` the way
   `useNetWebSocket.ts` already does (`trafficLogged`, `newChatMessage`), and
   let whichever instance is mounted pick it up.

For in-place editing inside a panel — the Script and Announcements editors —
there is no dialog to hoist, so the buffer is mirrored into `sessionStorage`
by `useEditDraft.ts` instead, and cleared the moment editing ends. Any new
panel with an inline editor should use that hook rather than a bare
`useState` pair.

---

## Floating Windows (react-rnd)

Every in-page floating window (`FloatingWindow`, `MarkdownDocPanel`,
`CheckInMap`, `BulkCheckIn`, `SearchCheckIns`) follows two rules, both in
`utils/floatingWindow.ts`:

1. **Pass `cancel={FLOATING_DRAG_CANCEL}` on the `<Rnd>`.** Inside a drag
   handle, react-draggable cancels the default action of `touchstart`, so on a
   touch screen a title-bar button shows its ripple but its click never fires.
   Until 2026-10-18 no floating window passed it, and every title-bar button
   (close, minimize, dock, pop-out, edit, PDF) was dead on phones.
2. **Keep position and size in `useFloatingRect`**, not a bare `useState`. It
   fits the window to the page when it opens and again on every resize or
   rotation (`fitFloatingRect`). Refit through `fitFloatingRect` too when
   restoring a saved size (un-minimize, un-maximize). `MarkdownDocPanel` had
   no fitting at all: it opened 500px wide off the right edge of a phone,
   and in landscape it dropped below the page and disappeared.

## A Panel Has the Same Buttons Everywhere

A Net View panel can be docked, floating, maximized, or popped out into its
own browser window, and its own buttons (filter, export, show on map) are the
same in all four. Only the window controls change: minimize, maximize,
detach or dock, pop out, close. Brad, 2026-10-31: Station Coverage's popped-out
window had no buttons at all, because `NetPaneWindow.tsx` drew its own copy of
the panel's contents, and the floating window showed the title twice.

- **One component draws every mode.** `CoveragePanel` takes a `mode`
  (`docked`, `floating`, `window`) and keeps maximized as its own state;
  `CheckInMap` does the same with `embedded`/`onUndock`. A pop-out window
  renders the real panel, never a hand-built copy of its contents.
- **On a floating window the panel's buttons go on the title bar**
  (`FloatingWindow`'s `actions`), not on a second header row under it.
- **Maximize is `shared/MaximizedPanel.tsx`**, for the map and Coverage
  alike, from docked or floating. It renders into `document.body`, so a docked
  pane's `overflow: hidden` can't clip it.
- **Map and Coverage open floating** until someone docks them: a map or a
  coverage grid in the column beside Chat was too squeezed to use.

## Striped Rows

A list or table whose rows wrap to two lines or carry their own controls
tints every other row, so the eye can follow a row from its text to its
buttons (Brad, 2026-12-15, after the Teams training lists read as one block
of text). A short list of one-line entries, cards and card grids are not
striped.

- **Token, not a color:** odd rows take `theme.palette.action.hover`, the
  same tint the net report's tables already use, so it works in light, dark
  and every named theme. Never a hard-coded grey.
- **One shared style:** a table row uses `'&:nth-of-type(odd)'` in its `sx`;
  a list of rows (`ul`/`li` or stacked `Box`es) uses the shared
  `stripedRows` style on the list's container
  (`components/teams/manage/ManagementControls.tsx`), never a hand-written
  index check, so a filtered or reordered list stays striped correctly.
- **Room for the stripe:** a striped row has horizontal and vertical padding
  (`px: 1`, `py: 0.5` or more) and a small radius, so the tint does not touch
  the text or the card's edge.
- **Highlights win:** a highlighted, selected or struck row keeps its own
  background; the stripe yields to it.
- A list built before this rule gets striped the next time it is changed.

## Frozen Tables

A table someone reads across and down, like the coverage grids, keeps its
heading row and first column in view while it scrolls (`utils/frozenTable.ts`).
Spread `frozenTableSx(theme)` and `frozenTableProps` on the `TableContainer`.

- **The table scrolls in its own box.** A sideways-scrolling table is its own
  scroll container, so its heading can't stick to the panel's scroll. The box
  is held to `FROZEN_TABLE_MAX_HEIGHT` of the nearest panel marked
  `frozenPanelSx` (a CSS size container), never a fixed pixel height. Don't
  mark a panel that has no height of its own, such as a docked pane on a
  phone: a size container with an auto height collapses to nothing.
- **Sticky cells are opaque.** The heading tint is drawn over the paper color.
  A row stripe or highlight reaches the frozen first cell through
  `frozenCellTint`, a CSS variable, because the table's own rule outranks a
  cell's `sx`.
- **The PDF prints it whole.** `frozenTableProps` carries
  `data-export-unbound`, which `pdfExport.ts` uses to lift the height limit
  and the sticky cells in the export copy.
- Not in the net report: that is a page, and its tables already print whole.

**A cell says one or two words.** (Brad, 2026-12-25, on the section's Meeting
attendance and Radio capabilities.) A grid is read across, so its cells hold the
answer ("Present", "Tested", "Not recorded") on one line, and opening the cell gives
the names, counts and dates. A heading is short too: the date without the year, or
"RMS gateway". What is the same for every column goes once above the table. Color the
answer someone is looking for and leave the rest gray, and list what each word means
on the user guide page.

---

## Docked Pane Width Gating

NetView's docked panes live in two different columns, and only one of them
is width-gated:

- **Left column** (Script, Announcements, Schedule Announcements) is a
  *new* column that only exists at xl+ — below that there simply isn't
  room for a third side-by-side slot alongside the check-ins and the
  existing right column. Its `xxxDocked` booleans stay `xxxDockedPref &&
  isXlUp`, and the "dock to layout" buttons that offer it stay gated the
  same way (`isXlUp ? handler : undefined`) so they don't render a button
  that does nothing below xl.
- **Right column** (Chat, Map, Coverage, Traffic, Activity Log) is the
  *existing* column — the two-column layout (check-ins + right) has worked
  from md up since before any of this docked/floating machinery existed,
  proven daily by Chat and Activity Log, neither of which has ever carried
  a width gate. Map, Coverage, and Traffic dock into that same column
  alongside them, so their `xxxDocked` booleans are plain `xxxDockedPref` —
  **no width gate at all** — and their "dock to layout" handlers are always
  passed, unconditionally.

The rule for anything new: **the xl gate belongs to the left column only.**
A panel docking into the right column never needs one, because the column
it's joining already works at any width that shows two columns side by
side (md+).

## Docked Pane Stacking Order

The right column's stacking order is fixed, not first-open-wins: **Chat**
first, then whichever of **Map / Coverage / Traffic** are currently open, then
**Activity Log last, always** — see the `panes.push` call order in
`NetViewSidePanels.tsx`. Activity Log is the net's running record; an NCS
should find it in the same place — the bottom of the stack — regardless of
which on-demand panels happen to be open that session, rather than having it
shuffle around as panels are opened and closed.

A pane that legitimately wants to fill available vertical height (Chat, and
Activity Log when expanded) uses the normal shared flex-grow pool
(`useResizableSplit`'s per-pane weight, defaulting to an equal 1:1 share,
user-resizable via the drag handles between panes). A pane whose content is
typically short and has nothing useful to grow into — Traffic's list of
pending items is the current example — should instead size to its own
content by default (`flex: '0 1 auto'` rather than the weighted
`${weight} 1 0px`) so it doesn't force a slab of blank space below a
three-row table just because the column happens to be taller than that.
`useResizableSplit.ts`'s `hasExplicitWeight(key)` distinguishes "never
touched" from "resolved to the fallback", so a pane can default to
content-hugging while still rejoining the normal weighted pool the moment a
user deliberately drags it — see the `paneFlex()` helper in
`NetViewSidePanels.tsx` for the pattern to copy for the next sparse-content
panel.

---

## Card Grids

Use CSS Grid with `auto-fit` instead of MUI `Grid container/item` for card layouts.
`auto-fit` collapses empty column tracks, so a page with 2 cards shows 2 comfortably
wide columns instead of 2 narrow cards with an empty third slot.

{% raw %}
```tsx
<Box
  sx={{
    display: 'grid',
    gridTemplateColumns: { xs: '1fr', sm: 'repeat(auto-fit, minmax(max(300px, calc(100% / 6 - 20px)), 1fr))' },
    gap: { xs: 2, sm: 3 },
  }}
>
  {items.map(item => (
    <Box key={item.id} sx={{ display: 'flex' }}>
      <ItemCard item={item} />
    </Box>
  ))}
</Box>
```
{% endraw %}

The `max(300px, calc(100% / 6 - 20px))` formula has two regimes:
- **Below ~1920 px**: `300px` dominates — auto-fit adds columns as the viewport widens.
- **Above ~1920 px**: `100%/6 - 20px` dominates — the minimum grows to prevent a 7th
  column from ever fitting, capping the grid at 6 on ultrawide monitors.

Column behaviour:

| Viewport | Columns |
|---|---|
| < ~600 px | 1 (xs override forces single column) |
| ~600–900 px | 2 |
| ~900–1200 px | 3 |
| ~1200–1500 px | 4 |
| ~1500–1920 px | 5 |
| 1920 px+ (ultrawide) | 6 (capped) |
| Any width, fewer items than columns | Items expand to fill (no gap) |

Do **not** use `auto-fill` for card grids — it preserves empty tracks, creating the
same gap problem that `auto-fit` solves.

---

## Card Action Buttons (`CardActionButton.tsx`)

Every action in a net or schedule card's footer uses the shared
`<CardActionButton>` — never a bare `<IconButton>`. Icon-only card actions were
replaced because they forced users to hover for a tooltip to learn what each
button did, and their hit areas were too small to tap reliably on a phone.

### The component

`CardActionButton` wraps an MUI `Button` in a `Tooltip` and enforces three things:

- **A one-word label** next to the icon (`View`, `Staff`, `Stats`, `Edit`,
  `Start`, `Cancel`, `Delete`, `Archive`, `Export`, `Report`, `Email`, `Info`,
  `Create`, `Subscribe`, `Unsubscribe`). Spell labels out — `Unsubscribe`, not
  `Unsub`. There is room.
- **A 44 px minimum touch target on mobile** via `minHeight: { xs: 44, sm: 32 }`,
  satisfying the touch-target rule below. Desktop stays compact at 32 px.
- **A tooltip on every button**, defaulting to the label when no longer
  `tooltip` string is supplied.

Color rules:

- Pass `color` (an MUI palette key) only for **semantic** actions, where the icon
  *and* label should both be tinted — `error` for Cancel/Delete, `success` for
  Start, `primary` for View/Create.
- For a **category tint** (statistics orange, export green, staff purple), leave
  `color` unset so the label stays neutral, and tint the icon alone via `sx` on
  the icon element. This keeps the color conventions in the Toolbar Icon Buttons
  table intact without shouting a whole button in orange.

### Two action groups: management and standard

Both `NetCard.tsx` and `ScheduleCard.tsx` split `<CardActions>` into two groups.
This exists because cards with six or seven actions crammed into one wrapping row
broke unpredictably at card widths.

| Group | Contains | Who sees it |
|---|---|---|
| **Management** (first in DOM) | Mutating actions — Create, Edit, Cancel, Delete, Start, Email, Archive, Export, Report | Only users passing the card's `canManage` / `isOwnerOrAdmin` / `can_create_net` gate |
| **Standard** (second in DOM) | View-only actions — View, Staff, Stats, Info, Subscribe/Unsubscribe | Everyone, including guests |

Subscribe/Unsubscribe on a net card manages the net's *schedule* subscription,
the same one as the schedule card, via the shared `ScheduleSubscribeButton`.

**Announcements is an info-list line, not a button.** Both cards show a
labelled `ScheduleAnnouncementsLink` (megaphone icon + "Announcements" link)
at the end of the info list, only when the schedule's announcements are not
blank. It lives there because the standard row is already full on a typical
364 px card: a fifth labelled button wrapped it to a second line. It opens
`ScheduleAnnouncementsDialog`, drawn on the report parts (`ReportPaper`,
`ReportMasthead`, `ReportFooter`) with an Export PDF button.

Managers get their controls first — leading the row on a wide card, on the top
line on a narrow one — instead of hunting past the view-only buttons everyone
else sees. A standard user sees only the second group, which is why it must stay
view-only — never move a mutating action into it.

### Width-responsive: one row when wide, stacked when narrow

The groups are **not** permanently stacked. `<CardActions>` is a wrapping flex
row with `justifyContent: 'space-between'`, which yields both behaviours from one
declaration and no breakpoint or measurement:

- **Both groups fit on one line** (wide cards — e.g. a lone net stretching the
  full grid width): `space-between` pushes them to opposite edges. Management sits
  flush left, standard flush right, filling what would otherwise be dead space.
- **They no longer fit side by side**: each group wraps onto its own line. A lone
  item on a flex line is placed at that line's *start*, so the stacked groups stay
  left-aligned exactly as before.
- **Only one group rendered** (non-staff): it sits alone at the left.

Because the trigger is the card's own width, cards in a dense multi-column grid
stack while a full-width card on the same page shares one row.

Keep each inner group at the default `flex: 0 1 auto`. Setting `flex-shrink: 0`
makes a group overflow the card instead of wrapping internally on narrow
viewports; the default lets an over-wide group wrap its own buttons once it is
alone on a line.

### Ordering within a row: by severity

Order actions **neutral → destructive → primary call-to-action last**, so the
button a user reaches for most is not adjacent to the one that destroys the net:

- Net cards (draft/scheduled): `Email`, `Edit`, `Cancel`, `Start`
- Schedule cards: `Create`, `Edit`, `Delete`

Schedule cards lead with `Create` because it is the primary action and holds the
left-most position it occupied before the row split — muscle memory beats a
strict severity sort here.

### Required: `disableSpacing` on `CardActions`

MUI's `CardActions` ships a CSS rule that applies `margin-left: 8px` to every
sibling after the first, assuming a horizontal row of buttons. That margin lands
on the **second group's wrapper**, offsetting it from the first — visible as
8 px of misalignment when the groups are stacked.

Always pass `disableSpacing` and supply your own `gap`:

{% raw %}
```tsx
<CardActions
  disableSpacing
  sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 0.5 }}
>
  <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
    {/* management group */}
  </Box>
  <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-start', gap: 0.5 }}>
    {/* standard group */}
  </Box>
</CardActions>
```
{% endraw %}

Verify by computed style, not by eye, at more than one width — when stacked, both
groups must report the same `left`; when sharing a row, the standard group's
`right` must sit flush with the card's content edge.

---

## List Page Header

A page that lists things (Nets, Schedule, Teams) opens with one header row, built the same way on each. Added 2026-12-08, after the Teams mock-up put its sort order in a "Sort by" box on its own line under the title and its create action in a header button.

- **Title on the left, list controls on the right**, in one row that wraps on a phone: `display: 'flex'`, `justifyContent: 'space-between'`, `alignItems: 'center'`, `flexWrap: 'wrap'`, `gap: 1`.
- **Sort order and view mode are small icon toggles**: a `ToggleButtonGroup` with `size="small"` and `exclusive`, one icon per choice (`fontSize="small"`), each with a tooltip saying what it does ("Sort alphabetically"). Sort comes before view mode. Never a select box or a row of its own.
- **Filter and feed links are small `IconButton`s** placed before the toggles. The filter button opens the page's filter row (see Filter Rows) and turns primary while it is open.
- **The create action is the page's FAB** at the bottom right with a tooltip ("Create new schedule", "Start a team"), never a button in the header. See Floating Action Buttons.
  - **Exception: a team's Activities page** (Brad, 2026-12-22). **Start an activity** is a labelled contained button at the top of the list, with no FAB. Whoever starts one is often new to the app and standing at a door, and the button sits beside **Plan an activity** (outlined) and **More**. **Add a past activity** is in the Past activities heading instead: beside the start button it was taken for the way to start a meeting (Brad, 2026-12-23). Use one or the other, never both. Reference: `components/teams/boards/Activities.tsx`.
- Reference: `pages/Scheduler.tsx`, "HEADER WITH SORT, FILTER, AND VIEW TOGGLE".

## Back Links

Added 2026-12-08, after the Teams pages each opened with a "← Teams" or "← Roster" button on a row of its own (Brad: Schedule and Nets have none, and the top bar is the way back).

- **A page the top bar leads to, or one opened straight from its list, has no back link**: the net view, a schedule's page, a team's page. The top bar's own item is the way back.
- **A team's area page** uses **Overview** in the team bar to go back to the dashboard. Its own toolbar goes below the team bar.
- **A detail page or form** puts a small back arrow before its title with `aria-label="Back to ..."`. The arrow goes up one level. See `components/report/ReportPageHeader.tsx`.
- **A deeper team page** uses `components/teams/TeamTrail.tsx` above the title in its `Container`. It links to the team and the area, such as "Example County ARES > Activities". The team name appears in the trail. `utils/teamTrail.ts` finds the area from the address.
- NN/g's advice is to link each parent level, keep the trail on one line and make its links big enough to tap ([breadcrumbs, 11 guidelines](https://www.nngroup.com/articles/breadcrumbs/)). Here the links are 44px tall and a long team name is cut short on a phone.

## Clickable Titles (`TitleLink.tsx`)

Added 2026-12-23, after the Teams lists named things that had a page or a window of their own and did nothing when clicked.

- **The name of a thing is the way into it.** In a list, card or table, a title with its own page or window is a link. Use `components/shared/TitleLink.tsx`, never a hand-styled `Link`, a text `Button` or a `Typography` with `onClick`.
- **Same look everywhere**: the text keeps its colour and underlines on hover, as a schedule card's name does. Keyboard focus shows the standard outline.
- **Use `to` whenever the thing has an address**, so middle click and Copy link work. `href` is for a document outside the app (new tab). `onClick` is only for a window or a download with no address.
- **Link only what this viewer may open**, using what the server already sends (`actions`, `may_*`). With no way in, `TitleLink` shows plain text. A title that opens an edit window follows the same rule as the row's Edit button, which stays.
- **A row that is clickable as a whole stays that way** and holds no second link or button.
- A link inside a sentence ("Reports to", "Moves with") is an ordinary `Link`, not a title.

## Filter Rows

A list that can be searched or narrowed gets one filter row above it, built the same way everywhere. Added 2026-12-08, after the Teams roster mock-up drew its saved-view chips at touch-target size: they wrapped onto a second row and pushed the list down.

- **The search box and its filters are `AdminFilterBar`** (`components/admin/AdminFilterBar.tsx`): a small search field with a search icon and a clear button, with any menus passed as children beside it. The row wraps, and on a phone the search box takes a full line of its own. Menus beside it are `size="small"` selects with a short label ("Training", "Capability"). Never hand-build another search row.
- **Quick filters are small chips in one row.** `size="small"`, `clickable`, outlined when off and filled primary when on, the same size as the net header's frequency chips. The label is a word or two with its count in parentheses ("Reserve (2)"); a longer explanation goes in a caption under the row for the selected chip. The row does not wrap: on a narrow screen it scrolls sideways (`flexWrap: 'nowrap'`, `overflowX: 'auto'`, each chip `flexShrink: 0`).
- **The 44 px touch target does not apply to filter chips.** It is for primary actions (see Mobile / Responsive). Making a chip 44 px tall turns a row of filters into a wall of buttons.
- **A chip only narrows the list; it is never the way into a feature.** Whoever may use a feature sees its section on the item's page and its button on the list page, whether or not the team or net has used it yet. A chip that finds the items still waiting on it ("Not reviewed") is a shortcut, not the entrance. Added 2026-12-16 (Brad), after the Teams maintenance pages showed an item's Maintenance section only when it was opened from the Not reviewed chip, and the Maintenance page's button only once a team had a task: a team starting out had no visible way in.

## Multi-Select Menus

A select that takes more than one value (`multiple`) shows a checkbox on every
option: a small `Checkbox` checked when the option is chosen, then the label in a
`ListItemText`. The menu's own highlight marks the option under the pointer as well
as chosen ones, so without the checkbox a chosen item and a hovered one look alike
(Brad, 2026-12-08, on the Start a team programs list). This is MUI's "Checkmarks"
pattern (mui.com/material-ui/react-select, Checkmarks). A single-value select has no
checkbox.

## Select-All Checkboxes

Any checkbox list long enough that "everything but these two" is a real
answer gets a select-all control. The first one is the "Who can this station
hear?" dialog (`CanHearDialog.tsx`, GitHub issue #7), and new lists follow it
so the control looks and behaves the same everywhere.

- **One tri-state checkbox, not two buttons.** Checked when every item is
  checked, `indeterminate` (the dash) when some are, empty when none are.
  Clicking it from empty or partial selects everything; clicking it when
  everything is checked clears everything. Never "Select all" and "Clear all"
  as separate buttons.
- **A flat list:** the checkbox sits above the list in a `FormControlLabel`,
  labelled **All stations** (or the list's own noun), at medium weight so it
  reads as a heading for the list rather than one more item.
- **A grid with one checkbox column per category** (per frequency, in the
  coverage dialog): one tri-state checkbox in each column's header, under the
  header text, covering that column only. Give it an `aria-label` naming the
  column, since it has no visible label of its own.
- **"All" means every item the list shows**, including greyed-out ones such
  as checked-out stations. If an item shouldn't be selectable at all, leave
  it out of the list, not out of select-all.

## Mobile / Responsive

### Touch targets
Minimum interactive touch target: 44 × 44 px (Apple HIG / WCAG). MUI `size="small"`
buttons are 30 px — only acceptable in dense data tables where space is the constraint.
Never use `size="small"` for primary actions accessible from a net view.

### Panels follow their own width

A panel can be docked, floating or in its own window, so the screen's width says little about its room. Inside one, use a container query: `containerType: 'inline-size'` on the panel's wrapper, and `'@container (max-width: 560px)'` in the `sx` of something inside it. In the check-in list the legend stays on one scrolling line at 700 px or less, and the Actions column stays pinned at every width, because net control works the list from it. At 560 px or less the cells tighten, and at 440 px or less the buttons stack three across, so the column doesn't cover the status or callsign. Never let the Actions column scroll away. Both lists draw the same buttons from `CheckInRowActions.tsx`. The phone list makes them 44 px; with less than 560 px for the list (a phone held upright) active speaker stays a button, because net control uses it on every station, and the rest open from a three-dot menu in words, Delete last. The entry boxes need no query: they wrap onto a second line before they get too narrow to read.

### Breakpoints in use
The app uses MUI's default breakpoints (`xs: 0, sm: 600, md: 900, lg: 1200`).
- Mobile-first content layout: single column at `xs`, two or three columns from `md`.
- Hiding elements on mobile: prefer `display: { xs: 'none', md: 'block' }` over
  conditional rendering so the DOM structure stays stable.
- No horizontal scroll on body. Tables and code blocks may scroll within a
  constrained container (`overflowX: 'auto'`).

### Paper padding on mobile
Use responsive padding on `<Paper>` to reclaim space on small screens:
{% raw %}
```tsx
<Paper sx={{ p: { xs: 2, sm: 4 } }}>
```
{% endraw %}

---

## Sitewide Alert Banners (`MaintenanceBanner.tsx`, `UpdateAvailableBanner.tsx`, `TrainingBanner.tsx`)

There are three sitewide banners, mounted one after another in `App.tsx` below the
navbar. They share the same layout pattern below but are deliberately different
levels:

| Banner | Severity | Color | Meaning |
|---|---|---|---|
| `MaintenanceBanner` | `error` | red | A blocker — features may not work at all. |
| `UpdateAvailableBanner` | `warning` | yellow | A brief, non-blocking interruption — reload when convenient. |
| `TrainingBanner` | none (custom `bgcolor`) | purple: `#7b1fa2` light, `#6b3fa0` dark | An announcement — nothing is wrong. Main pages only, never in a net. |

The training banner's purple is fixed, not taken from the theme, so it reads the
same in every theme. Each shade carries white text at 4.5:1 or better (8.2:1 and
7.4:1); the dark-mode one is softer so it doesn't glare against a dark page. Use it
for announcements only, never for anything a user has to act on.

Don't reuse `severity="error"` or `"warning"` for anything less urgent than these
two meanings, and don't add a third sitewide banner at `severity="info"` without
first checking whether it actually belongs at one of these two levels — the whole
point of the hierarchy is that color alone tells the user how urgent it is.

### Color / visibility
Always use `variant="filled"` on the MUI `<Alert>`. The default standard variant
applies a very low-opacity tint in dark mode — nearly invisible on a dark
background, regardless of severity. `variant="filled"` gives a solid high-contrast
background in both themes.

```tsx
// Correct
<Alert variant="filled" severity="error" ...>   {/* MaintenanceBanner */}
<Alert variant="filled" severity="warning" ...> {/* UpdateAvailableBanner */}

// Wrong — invisible in dark mode
<Alert severity="error" ...>
```

### Layout — no Collapse wrapper
Render the `<Alert>` directly inside the flex column; do **not** wrap it in MUI
`<Collapse>`. `Collapse` adds nested wrapper divs whose width does not automatically
stretch to fill the flex parent, causing the banner text to be clipped on pages
with wide content. The conditional `return null` pattern already handles show/hide.

{% raw %}
```tsx
// Correct — direct render, full flex width
if (!banner?.active || dismissed) return null;
return <Alert variant="filled" severity="error" sx={{ borderRadius: 0 }} ...>;

// Wrong — Collapse wrapper clips text on some pages
return <Collapse in><Alert ...></Collapse>;
```
{% endraw %}

### Polling interval
The public `/api/settings/maintenance-banner` endpoint is lightweight and
unauthenticated. Poll every **10 seconds** so enable/disable changes are
reflected within one poll cycle rather than requiring a page reload. 60-second
intervals leave users staring at a stale banner state for up to a minute.
`UpdateAvailableBanner` polls `/version.json` every **5 minutes** instead — a
stale build is never as time-critical, and it never auto-reloads, so there's no
benefit to a tighter interval.

### Dismissed state reset
`MaintenanceBanner` clears its `dismissed` flag on both transitions —
inactive→active AND active→inactive — so re-enabling the banner after an admin
disables it always shows it again without a page reload. `UpdateAvailableBanner`
keys dismissal to the build id it was shown for, so a *later* deploy shows the
notice again even if an earlier one was dismissed.

---

## Net-Paused Indicator (`NetView.tsx`)

When a net has an assigned NCS but none are actively present (all
away/not checked in — see `backend/app/net_pause.py`), the net view shows:

- A `3px solid` border in `info.main` (blue) framing the entire browser
  viewport (`position: fixed; inset: 0`, `zIndex: theme.zIndex.appBar + 1`,
  `pointerEvents: 'none'`) — not just the net's `Paper` card — so it's
  visible above the navbar too, applied whenever `net.paused_at` is set.
- A persistent `Alert variant="filled" severity="info"` banner directly
  below the command bar (not dismissible — it reflects live state and
  clears itself the instant the condition resolves, so there's nothing for
  the user to dismiss).

Unlike `MaintenanceBanner`, this state is per-net and derived from
`net.paused_at`/`net.total_paused_seconds` (refreshed via the `net_pause_change`
WebSocket message), not polled — no interval needed since it's pushed live.

---

## Sneak-In Arrival Highlight (`sneakInHighlight.ts`)

When a station checks itself in through the app — as opposed to NCS/Logger
typing it in on their behalf — the check-in tables (`CheckInTable.tsx`,
`CheckInMobileList.tsx`) draw a brief, inobtrusive attention cue so staff
running the net largely by voice still notice the new arrival:

- The row plays a **single-shot fade** (`sneakInFade` keyframe: transparent →
  `rgba(255, 193, 7, 0.55)` at 15% → transparent, `2500ms ease-out`, no
  `infinite`) instead of a looping shimmer — it should settle back to the
  row's normal styling once it's had its moment, not keep pulsing.
- If the row isn't currently within the table's visible scroll bounds when
  it arrives, a small `KeyboardArrowDownIcon` badge fades in/out at the
  bottom-right of the table (`position: absolute` inside the `position:
  relative` scroll container — this keeps it pinned to the visible viewport
  edge instead of scrolling away with the content, the same technique used
  for a "scroll to bottom" button over a scrollable chat panel) for the same
  2500ms duration.
- Reuses the same yellow "needs attention" hue as `NetViewHeader.tsx`'s
  `shimmerYellow`, so the color reads consistently across the app even
  though this animation is one-shot rather than looping.

"Self check-in" is detected purely from data already on `CheckInResponse` —
`user_id != null && user_id === checked_in_by_id` — the same signal the
backend uses to gate NCS/Logger self-grant eligibility. A staff-entered
check-in naturally has `checked_in_by_id` pointing at the staff member
instead, so no extra flag is needed. The viewer's own check-in never
triggers the highlight (no point flashing "you checked in" back at
yourself), and the very first population of the check-in list (page load,
reconnect, net switch) never flashes either — only genuinely new arrivals
after a baseline is established do. A row whose status leaves Away for anything
but Checked out flashes too, except to the station itself (`rowsToFlash`).

**The list follows new check-ins only from its end** (`useFollowArrivals`, GitHub
#28), as chat does. Scrolled anywhere else it stays put and the arrow points the
way. It never moves while a row is being edited, a row's menu is open, or the
pointer has just moved over the list. There is no setting for it.

## Sorting the Check-In List by a Heading

Every heading but Actions sorts the viewer's own list (`CheckInHeading.tsx`,
GitHub #29), on the desktop, phone and popped-out lists alike:

- A heading's clicks go through its orders and then back to the net's own order,
  because the net's order (net control first) is not a column. A click on # goes
  straight back.
- The arrow is drawn on the sorted column only (`hideSortIcon`). MUI otherwise
  holds an empty arrow's width in every column, and this table is wide already.
- A row's number stays its number in the net's order.
- The order isn't saved, so a reload never opens a live net in an order that
  hides who just checked in.

---

## What's New / Changelog (`frontend/src/changelog.json`)

Add an entry to the **current release version** object whenever a user-facing
change ships. Section `type` values:

| Type | When to use |
|---|---|
| `feature` | Brand-new capability |
| `improvement` | UX/performance improvement to existing functionality |
| `bugfix` | Bug fix |

Entries are shown in priority order: `feature` → `improvement` → `bugfix`.
Keep item text to 1–2 sentences focused on user impact. Avoid internal
implementation details.

The `whats_new_service.py` daily digest email reads the same file — do not
maintain a separate list.

### Major releases

An entry with a `major` title, such as "ECTLogger Version 2", is announced: the title heads the dialog, that day's block, the PDF and the What's New email with its subject line. Until the reader opens What's New, `MajorReleaseNotice.tsx` shows a banner whose arrow points at the button, and a light crosses both. The light stops under `prefers-reduced-motion`. The banner is for a release this large only, never an ordinary one, and stops 60 days after the release (`utils/changelogRelease.ts`).

### Entry length is a design constraint

An entry is read in a dialog, top to bottom, by someone who wants to get back
to their net. Length is the main thing that stops it being read at all, so what
gets left out matters as much as how items are worded:

- **Do not log a defect introduced and fixed before it reached users.** A
  redesign that broke hover colors and dark mode, both fixed in the same cycle,
  is a net change of zero for the user. Listing those fixes reads as a list of
  our mistakes and pushes the real changes off the screen. Log only bugs that
  users could hit in a released version.
- **One user goal is one item**, regardless of how many commits or days it took.
- **Omit anything the user cannot perceive** — internal cleanups, dependency
  bumps, changelog items about the changelog itself.
- **Prefer one merged entry over consecutive daily entries for the same piece of
  work.** A multi-day overhaul reads as one story; splitting it by date makes
  the reader reconstruct it themselves.

If an entry passes ~10 items for a single body of work, it needs consolidating.
Worked example: the 2026-07-28 UI/UX overhaul first landed as 24 items across
two dated entries, and was consolidated to 9 items in one — five self-inflicted
regressions dropped, three card-button items merged into one, two mobile items
merged, and two internal items removed.

### Item rendering rules (`ChangelogNotification.tsx`)

**Every item gets identical typography and an identical tinted background box.**
Item text is always `variant="body2"` at the default weight — never bold, never
a heavier `fontWeight`, and never conditional on `userImpact`. The single
permitted difference between items is the "User Impact" chip appended to the
text of flagged items.

**An item too big for one paragraph is split into themes.** Give it `themes`, a
list of `title` and `points`. The text stays one or two sentences, and each theme
is a short gray heading over bullet points at the same size and weight, inside the
item's own box. The PDF, the What's New email and the RSS feed draw the same
themes. Use it only for a release-sized item such as Teams; an ordinary item is
one sentence and has none. A point has no period at the end.

`userImpact` therefore controls exactly one visual thing: whether that chip is
rendered. It also controls sort order (flagged items sort first), which is
behavior rather than styling.

Rationale: a flagged item is already marked twice — it sorts to the top and it
carries a chip. Weighting the text as well was a third signal, and because
flagged and unflagged items sit adjacent in the same list it read as a ragged
mix of bold and non-bold bullets rather than as emphasis. Uniform weight also
matches the PDF export in the same component, which has always rendered every
item at one weight with bold reserved for section headings.

{% raw %}
```tsx
// Correct — one weight for every item, background always applied
<Typography variant="body2">{item.text}{item.userImpact && <Chip label="User Impact" ... />}</Typography>
sx={{ backgroundColor: alpha(theme.palette.primary.main, 0.08), borderRadius: 1, ... }}

// Wrong — ragged mix of weights down the list
sx={{ ...(item.userImpact && { fontWeight: 500 }) }}

// Wrong — inconsistent appearance for non-userImpact items
...(item.userImpact && { backgroundColor: ... })
```
{% endraw %}

The same rule governs the **Markdown** changelog: in `docs/CHANGELOG.md` every
item is `* **Category: Label** — sentence.`, where the bold wraps the
`Category: Label` and nothing else. Bold is structural there (it marks the
label segment of every item without exception), not a per-item emphasis — so
no item is ever fully bold and no item ever lacks the bold label.

---

## Paginated and Searchable Lists

Any list that may grow unbounded over time must be paginated and searchable.
Apply this standard whenever introducing a dialog, page, or panel that renders
user-generated records (topics, check-ins, logs, messages, templates, etc.).

### When to apply

Apply pagination and search when **any** of the following are true:

- The list has no natural upper bound (user-generated content that accumulates)
- The list is expected to exceed ~15 rows in normal use
- Rows contain freeform text that users will need to scan or find by keyword

Short, bounded lists (e.g., a fixed set of roles, a 3-item dropdown) do not
need this treatment.

### Layout rules

**Search bar:**

- Always-visible `TextField` with a `SearchIcon` start adornment
- `size="small"`, `fullWidth`, placed directly above the list
- Placeholder: `"Search [items]..."` (e.g., `"Search topics..."`)
- Client-side filtering on every keystroke; reset page to 1 on change
- Show a centered empty-state message when the filter returns no results,
  including the search term (e.g., `No topics match "foo".`)
- Hide the search bar entirely when the list is still loading or empty

**Pagination:**

- Page size: **25 rows** for dialog lists; 50 rows is acceptable for full-page
  tables where the user is actively browsing.
- Use MUI `Pagination` with `size="small"` and `color="primary"`
- Place pagination in the dialog footer (`DialogActions`) or at the bottom of
  the page section, left-aligned, with any footer actions (Close, Save) on the
  right.
- When only one page exists, replace the `Pagination` control with a plain
  result-count label (`"N topics"` or `"N matching 'query'"`).
- `pageCount` must be at least 1: `Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))`

**Row layout for timestamped records:**

When each row has a date/timestamp and a content field, place them on a single
horizontal line:

- Date: `Typography variant="body2" color="text.secondary"`, fixed width (e.g.,
  `width: 100`), `flexShrink: 0` so it never wraps
- Content: `Typography variant="body1"`, fills remaining space
- Container: `display: 'flex', alignItems: 'baseline', gap: 2`
- Rows separated by `Divider` (not padding-only), except after the last row

This keeps dates scannable in a left-anchored column while giving full width
to the content.

A full-width table that users browse and tick (the Communication Plan's
frequency list, the admin Contacts table) uses MUI `TablePagination` under
the table instead, with **25 / 50 / All** and the label "Per page:". The
search and any "Selected only" switch apply to the whole list before
paging, reset to the first page when they change, and checked boxes are page
state that survives paging. An inline add row stays on every page.

### Reference implementation

`frontend/src/components/TopicHistory.tsx` — dialog list with search, 25-row
pagination, and the date-left / content-right row layout.

---

## Public Mode (`Sensitive.tsx`)

Every email address, phone number, street address or IP address the app shows goes through `<Sensitive kind="email" | "phone" | "address" | "ip" value={...} />` from `components/shared/Sensitive.tsx`. With Public mode on it renders a fixed-width bar with an accessible label ("Email address hidden") and no value in the DOM; a click reveals it for `PUBLIC_REVEAL_MS` (10 seconds). Use `SensitiveTextField` for an editable input holding one, and `SensitiveText` for system text that may contain one. Text inside a button or link cannot hold the bar (no nested buttons), so mask it with `maskContacts` instead. Never blur text instead of hiding it, and never put a value in a tooltip or `aria-label` while Public mode is on. A native `confirm()` cannot show a bar, so leave the address out of its wording when Public mode is on.

Not hidden: check-in locations, callsigns, names, free text people type, and exports. `frontend/src/utils/publicMode.test.ts` reads every `.tsx` file and fails when JSX renders `{user.email}` or a similar field directly. Off-screen print views that build a PDF are on its short allowlist, each with its reason.

---

## Check-in Map Markers

Every check-in map draws a station in the same color, from one palette:
`frontend/src/utils/checkInMarkers.ts`. Never hardcode a marker color, and
never write a per-page legend.

### Rules

- **Color comes from `getCheckInMarkerColor(checkIn, roles)`.** Role outranks
  status (an NCS who is checked in draws as NCS), because on a map the first
  question is who is running the net.
- **The palette is keyed to `StationStatus`** (`backend/app/models.py`) and
  nothing else. Before adding a key, confirm the backend can actually produce
  that value. Two earlier hand-written copies colored `TACTICAL`,
  `MONITORING`, `CHECKING_OUT` and `priority`, none of which exist, and so
  quietly sent real statuses (`away`, `mobile`, `announcements`,
  `checked_out`) to a default color.
- **Legends are generated, never hand-listed.** `buildMarkerLegend(checkIns,
  roles, getStatusLabel)` returns exactly the colors present on that map. A
  hardcoded legend drifts in both directions: it names statuses nobody used and
  omits the color the reader is actually looking at.
- **Status labels come from `getStatusLabel`**
  (`components/netview/checkInStatusHelpers.ts`), so a status reads the same
  word in the check-in table, the legend, and the report's status badge.
- **Fixed hex values, not theme tokens.** These colors are also legend swatches
  drawn over map tiles, and the report is a print document whose tiles are
  always light. A net's record must not look different depending on the
  viewer's theme. This is the documented exception to the theme-token rule in
  "Theme & Dark Mode Compliance" above.

### Marker shape

The report and statistics maps use the SVG pin from
`utils/checkInMarkerIcon.ts`; the live map (`CheckInMap.tsx`) keeps a
CSS-rotated square. That divergence is deliberate: both pages capture their map
through html2canvas for PDF/PNG export, which renders an `img`-wrapped SVG
reliably and a CSS-transformed div unreliably. Same colors, different shape.

### Map tiles

Every check-in map's base tiles come from `utils/mapTiles.ts`
(`MAP_TILE_URL`, `MAP_TILE_ATTRIBUTION`, `getMapTileClassName`). Never point a
`TileLayer` at a different tile server or hand-roll a light/dark URL switch.

Dark mode does not use a separate tile server. It reuses the same
OpenStreetMap tiles as light mode and darkens them with a CSS `filter`
(`getMapTileClassName`'s `dark-mode-map-tiles` class, defined in
`mapTiles.css`), applied only to the Leaflet tile pane so markers keep their
real colors. An earlier version pointed dark mode at CARTO's free, anonymous
`dark_all` raster endpoint — no API key exists anywhere in this project — and
that endpoint's anonymous quota ran out, permanently covering every dark-mode
map (live and exported) in a watermarked "API KEY REQUIRED" tile. The CSS
filter has no external dependency and can't run out of quota.

An export never shows the dark filter: `utils/pdfExport.ts` removes the
`dark-mode-map-tiles` class from the copy it captures, so the report maps
use the theme's tiles on screen and plain tiles on paper. `CheckInMap.tsx`
captures its live map instead, and still passes `suppressDark: true` while
it exports.

## Reports (`components/report/`)

The net report (`NetReport.tsx`) and the schedule report
(`ScheduleStatistics.tsx`) share one set of parts, so the two PDFs read as the
same kind of document:

- **`ReportPaper`** is the report's page. On screen it follows the app theme
  like every other page; nobody reading statistics in dark mode should be hit
  with a white page. Only the export is light: `utils/pdfExport.ts` recolors
  an off-screen copy (see DEVELOPMENT.md "Net and schedule reports"). It
  provides the accent colors to everything inside it. Until 2026-10-04 it was
  forced white on screen as well, and the MUI surfaces it didn't override
  (sticky table headings) came out black on black in dark mode.
- **`ReportMasthead`** leads with the net's (or schedule's) logo at 148 px,
  the name as the title, the report type as a small uppercase label above it,
  and the date line below. With no logo the title takes the full width; there
  is no placeholder image.
- **`ReportFigures`** is the headline-numbers row: hairline dividers, one
  accent color, two by two on a phone. Not four colored cards.
- **`ReportSectionTitle`** is every section heading: uppercase label, a
  hairline to the right edge, and any buttons (PNG, Expand) after it.
- **`ReportFooter`** is the only place ECTLogger appears: a 16 px mark and one
  line of 11 px text. The net is the subject of the report; the app is a
  footnote.

**Accent colors come only from the API** (`logo_accent_colors`, picked by
`backend/app/logo_accent.py` from a vetted palette that is readable on white).
Those are the print colors. On a dark theme, `getScreenReportAccent` lightens
each just enough to reach 4.5:1 on the dark page, and `ReportPaper` tells the
export to put the print color back. Never color report text from
`theme.palette.primary`: it differs per theme and would print differently
depending on who exported. The fallback is the fixed `DEFAULT_REPORT_ACCENT`. Semantic colors (status badges, the status pie) stay
semantic; only single-series graphs and the report's own chrome take the
accent.

These parts color text with theme tokens (`text.primary`, `text.secondary`,
`divider`), never hard-coded print greys, which vanish on a dark page.
`SocialSummaryImages` is the exception: it exists only as white images, so it
renders under a light theme of its own.

### Social-media images (`SocialSummaryImages`)

Export PNG posts a net as a **summary image** (compact masthead, one slim
figures line, the graphs, and a two-column check-in list) plus the **map**
with the same compact masthead. Rules:

- **No image taller than 4:5.** That is the tallest shape Facebook and
  Instagram show uncropped in a feed. A list that does not fit continues on
  "2 of 2" images, each repeating the masthead so it stands alone.
- **The list is the point of the summary**, so everything above it is kept
  short: the masthead's `compact` sizes and the figures row's `compact` one-line
  form exist for this.
- **Leave out a graph with one category** (every station one status, every
  check-in one frequency). It says nothing in a post; the report still shows it.
- **Callsign, name and town only** in the list. Times, statuses and notes
  belong in the report and PDF.
