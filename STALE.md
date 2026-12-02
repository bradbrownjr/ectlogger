# Stale code: deferred cleanup

Intentional technical debt: temporary implementations and compatibility shims
kept on purpose, each with a condition for removing it.

## MUI icon import alias for Vite 8

**What:** `frontend/vite.config.ts`, the `resolve.alias` entry that points
`@mui/icons-material/<Icon>` at `@mui/icons-material/esm/<Icon>`.

**Why it still exists:** MUI v5 ships each icon as a CommonJS file. Vite 8 hands a
default import of CommonJS over as the whole `module.exports` object, so without the
alias every icon renders as an object and React throws error #130 on every page.

**Remove when:** `@mui/icons-material` in `frontend/package.json` is 6.x or later
(its exports map resolves the ES module copy itself). Remove the alias, run
`npm run build`, and open a page with icons to confirm.

**Added:** 2026-12-01, commit 24edb4a.
