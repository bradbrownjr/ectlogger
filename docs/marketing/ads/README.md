# ECTLogger ads

Social media and Slack ads. `_config.yml` keeps this folder off the site, like the
video kit.

| Folder | Ad | Files |
|---|---|---|
| `on-the-air/` | Net logging, live now: "The log is done when the net is." | `on-the-air-letter.png`, `on-the-air-4x5.png` |
| `one-year/` | First year in figures: "One year on the air." | `one-year-letter.png`, `one-year-4x5.png` |
| `teams-coming-soon/` | Teams, coming soon: "Stand by for Teams." | `teams-coming-soon-letter.png`, `teams-coming-soon-4x5.png`; page two, "More to follow.": `teams-coming-soon-letter-2.png`, `teams-coming-soon-4x5-2.png`; both pages: `teams-coming-soon.pdf` |

**Which size where**

- `-letter.png` (1275 × 1650, the shape of a letter page): Slack, and Instagram, which
  takes upright posts as tall as 3:4.
- `-4x5.png` (1080 × 1350): Facebook, which crops feed images taller than 4:5.
- `.pdf` (letter): both pages of an ad that has two, for email and printing.

Both sizes carry the same text, except the Teams ad's page two: the 4:5 one lists 12 of
the 16 features so the text can be read on a phone. The 4:5 one crops the photo shorter.

## Changing an ad

The text and layout are in each folder's `letter.html` and `4x5.html`. Fonts and the
logo come from `../../training/video-kit/source/` (Barlow and Barlow Semi Condensed,
SIL Open Font License). Edit the HTML, then rebuild every PNG:

```bash
./render.sh                     # every ad
./render.sh teams-coming-soon   # one ad
```

Set `CHROME=/path/to/chrome-headless-shell` if Playwright's is not installed. The PDF
needs `pdfunite` (Debian's `poppler-utils`). A second page is `letter-2.html` and
`4x5-2.html`.

Check the result at both sizes: nothing may run into the footer, and no line may end
with one word on its own.

## The one-year figures

`one-year/` has no photo. Its figures came from production on 2026-12-22 and are
written into the HTML, so they do not update themselves:

- Nets (25) are the schedules on the Scheduler page. Scheduled nets are the weekly,
  monthly and one-time ones (16); ad hoc nets are the Ad-Hoc ones (9).
- Sessions, check-ins and stations are the Statistics page's all-time cards
  (`GET /api/statistics/global`, where "nets" means sessions): held only, demo nets
  left out.
- Sessions logged each month counts held sessions by start time, or by scheduled or created time for
  the 21 with no start time recorded. December 2026 is hatched because the month was
  not over.
- The states come from the names of the active weekly and monthly schedules.

## The photos

Each `photo.webp` was generated with the Nexarc image service (OpenAI
`gpt-image-2.5-sunburst`), then corrected by hand. To make an edit with the same
model, start from the generated image ID below rather than generating a new photo.

**`teams-coming-soon/photo.webp`**: a binder, a spreadsheet roster on a clipboard, a
coffee cup and a handheld on a worn EOC table, with a whiteboard behind. Generated as
`920e0d31-3ab0-46d3-96d1-c5708c6f9ce7`. The model put three antennas on a base unit at
the back left; an edit (`3c66191f-72ef-479b-bfd2-9f5b0728fe59`) removed them, and only
that patch was pasted back onto the original.

**`on-the-air/photo.webp`**: a pencilled net log on a clipboard, a mug, a wall clock and
a dusk window. Generated as `12ba38d7-9661-4e32-a232-e8bc6ff268dd`. Then:

1. A Yaesu FT-991A and MD-100 desk mic were added
   (`a794abb2-4481-4932-a7b9-ce3cf3ea9fd2`), using Yaesu's own product photos
   (`https://yaesu.com/assets/ft-991A.png`, `https://yaesu.com/AccessoryImages/MD-100A8X.jpg`)
   as references. The photos themselves are not kept here.
2. The mic faced the window. A second edit (`729ddeb4-0814-42c9-9ef0-89407f68ed61`)
   turned it toward the operator, and only the mic was pasted back.
3. The mic base read "RD-100". That label was softened so it cannot be read.
4. The radio showed 14.195, which is in the Extra-only part of 20 meters. The display
   was repainted by hand to 3.940 LSB, where Maine ARES runs its nets.
5. The clock had no hour hand and a curved second hand. Its hands were repainted by
   hand to 4:30, when the Maine Emergency Communications Net (MECN) meets on Sundays.
6. The mic cord went behind the radio and nothing was plugged in. An edit
   (`c6d081cf-f2b0-44ee-b1c1-0f38f5b64c4a`) ran the cord along the desk behind the
   clipboard; only the cord was pasted back. The plug in the MIC jack was cut from a
   photo of a real FT-991A and MD-100, scaled and toned to match. That photo is not
   kept here.

## Radio gear in an ad

Hams spot invented equipment at once, and it marks the whole ad as AI-made. Before
using a new photo, zoom in on every piece of gear:

- No antennas on tabletop gear. Image models add them where none belong.
- Use a real radio and mic, copied from the maker's photos.
- The radio's front and the mic's grille face the operator.
- A frequency on a display must be one the net would use: 2 m, 40 m or 75 m, in a
  General-class segment, with the right sideband (LSB below 10 MHz).
- No readable wrong model numbers, and a clock with real hands showing a real time.
- Cables go somewhere real. On the FT-991A the mic plugs into the rectangular RJ-45
  jack labelled MIC at the bottom of the left column, below KEY and PHONES, and the
  plug's boot hangs straight down. Image models draw a round 8-pin plug and put it
  in the headphone jack.

Fix a problem by editing that spot and pasting the patch onto the original, not by
generating the whole photo again. Small text on a display is more reliable painted by
hand than generated.

## The Teams ad's features

Everything on both pages is built for version 2, and page two follows its approved
changelog. Two things to keep right:

- "Coming soon" and "Coming in version 2" carry no date on purpose. Change both once
  version 2 is on production.
- Texting is left off until the phone number is approved.
