import React, { useState, useEffect } from 'react';
import {
  Fab,
  Badge,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Typography,
  Box,
  Divider,
  Chip,
  IconButton,
  Tooltip,
  Link,
  useTheme,
  alpha,
  keyframes,
} from '@mui/material';
import InfoIcon from '@mui/icons-material/Info';
import CloseIcon from '@mui/icons-material/Close';
import NewReleasesIcon from '@mui/icons-material/NewReleases';
import BugReportIcon from '@mui/icons-material/BugReport';
import BuildIcon from '@mui/icons-material/Build';
import PaletteIcon from '@mui/icons-material/Palette';
import DescriptionIcon from '@mui/icons-material/Description';
import MenuBookIcon from '@mui/icons-material/MenuBook';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';
import RssFeedIcon from '@mui/icons-material/RssFeed';
import type { jsPDF } from 'jspdf';
import { useAuth } from '../contexts/AuthContext';
import api, { BACKEND_ORIGIN } from '../services/api';
import changelogData from '../changelog.json';
import { DOCS_ORIGIN } from '../utils/docsLinks';
import { loadPdfTools } from '../utils/loadPdfTools';
import { majorToAnnounce } from '../utils/changelogRelease';
import MajorReleaseNotice, { shimmer } from './MajorReleaseNotice';
import { attention } from '../utils/motion';

// Pulse animation for the changelog badge
const pulseAnimation = keyframes`
  0% {
    transform: scale(1);
    box-shadow: 0 0 0 0 rgba(244, 67, 54, 0.7);
  }
  50% {
    transform: scale(1.2);
    box-shadow: 0 0 0 6px rgba(244, 67, 54, 0);
  }
  100% {
    transform: scale(1);
    box-shadow: 0 0 0 0 rgba(244, 67, 54, 0);
  }
`;

// Sparkle animation for the Subscribe button when the user is NOT yet
// subscribed — gently rotates the AutoAwesome icon and brightens the text
// to draw the eye without being annoying.
const sparkleAnimation = keyframes`
  0%, 100% { transform: rotate(0deg) scale(1); opacity: 1; }
  50% { transform: rotate(15deg) scale(1.15); opacity: 0.85; }
`;
// ========== CHANGELOG DATA ==========
// The canonical changelog lives in frontend/src/changelog.json so the
// in-app dialog AND the backend "What's New" digest email both render
// the same content. Update changelog.json (bump "version" and prepend
// a new entry) when you ship a user-impacting change.

// Where the documentation site lives; item.docs paths are relative to it.
const DOCS_SITE = DOCS_ORIGIN;

// One part of a large item: a short heading and its points.
interface ChangelogTheme {
  title: string;
  points: string[];
}

interface ChangelogItem {
  text: string;
  // For an item too big to read as one paragraph, such as Teams. Most items have none.
  themes?: ChangelogTheme[];
  userImpact?: boolean;
  // Docs site permalink for the feature, e.g. "/docs/net-control/closing-the-net/".
  // Rendered as "Learn more" here and in the What's New email (email/digest.py).
  docs?: string;
  importance?: 'critical' | 'high' | 'medium' | 'low';
}

type ChangelogSectionType = 'feature' | 'improvement' | 'bugfix' | 'fix' | 'branding';

interface ChangelogSection {
  title: string;
  type: ChangelogSectionType;
  items: ChangelogItem[];
}

interface ChangelogEntry {
  version: string;
  date: string; // ISO date string: "YYYY-MM-DD"
  major?: string; // "ECTLogger Version 2": announced as a major release (utils/changelogRelease.ts)
  sections: ChangelogSection[];
}

const CHANGELOG_VERSION: string = (changelogData as { version: string }).version;
const CHANGELOG: ChangelogEntry[] = (changelogData as { entries: ChangelogEntry[] }).entries;

// Branding's purple, the same as email/digest.py. Not the theme's secondary
// color, which changes with each named theme (pink on the default one).
const BRANDING_COLOR = '#7b1fa2';

// Branding leads: a new logo or look is the first thing every user notices,
// so it tops the day's list. Same order as email/digest.py's type_priority.
const SECTION_PRIORITY: Record<'feature' | 'fix' | 'improvement' | 'branding', number> = {
  branding: 0,
  feature: 1,
  improvement: 2,
  fix: 3,
};

const IMPORTANCE_PRIORITY: Record<'critical' | 'high' | 'medium' | 'low', number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

const normalizeSectionType = (type: ChangelogSectionType): 'feature' | 'fix' | 'improvement' | 'branding' => {
  if (type === 'bugfix') return 'fix';
  return type;
};

const sortItemsForSection = (section: ChangelogSection): ChangelogItem[] => {
  const normalizedType = normalizeSectionType(section.type);
  if (normalizedType !== 'fix') {
    return section.items;
  }

  return section.items
    .map((item, index) => ({ item, index }))
    .sort((a, b) => {
      const aImportance = IMPORTANCE_PRIORITY[a.item.importance ?? 'medium'];
      const bImportance = IMPORTANCE_PRIORITY[b.item.importance ?? 'medium'];
      if (aImportance !== bImportance) {
        return aImportance - bImportance;
      }

      const aImpact = a.item.userImpact ? 0 : 1;
      const bImpact = b.item.userImpact ? 0 : 1;
      if (aImpact !== bImpact) {
        return aImpact - bImpact;
      }

      return a.index - b.index;
    })
    .map(({ item }) => item);
};

const getOrderedSections = (sections: ChangelogSection[]): ChangelogSection[] => {
  return sections
    .map((section, index) => ({
      section: {
        ...section,
        items: sortItemsForSection(section),
      },
      index,
    }))
    .sort((a, b) => {
      const aPriority = SECTION_PRIORITY[normalizeSectionType(a.section.type)];
      const bPriority = SECTION_PRIORITY[normalizeSectionType(b.section.type)];
      if (aPriority !== bPriority) {
        return aPriority - bPriority;
      }
      return a.index - b.index;
    })
    .map(({ section }) => section);
};

const EMOJI_REGEX = /\p{Extended_Pictographic}(?:\uFE0F|\u200D\p{Extended_Pictographic})*/gu;
const TWEMOJI_BASE_URL = 'https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72';
const emojiImageCache = new Map<string, string | null>();

const toTwemojiCodepoint = (emoji: string): string => {
  return Array.from(emoji)
    .map((char) => char.codePointAt(0))
    .filter((cp): cp is number => cp !== undefined && cp !== 0xfe0f)
    .map((cp) => cp.toString(16))
    .join('-');
};

const loadEmojiDataUrl = async (emoji: string): Promise<string | null> => {
  if (emojiImageCache.has(emoji)) {
    return emojiImageCache.get(emoji) ?? null;
  }

  try {
    const codepoint = toTwemojiCodepoint(emoji);
    if (!codepoint) {
      emojiImageCache.set(emoji, null);
      return null;
    }

    const response = await fetch(`${TWEMOJI_BASE_URL}/${codepoint}.png`);
    if (!response.ok) {
      emojiImageCache.set(emoji, null);
      return null;
    }

    const blob = await response.blob();
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result as string);
      reader.onerror = () => reject(new Error('Failed to convert emoji image to data URL'));
      reader.readAsDataURL(blob);
    });

    emojiImageCache.set(emoji, dataUrl);
    return dataUrl;
  } catch {
    emojiImageCache.set(emoji, null);
    return null;
  }
};

const splitByEmoji = (input: string): Array<{ type: 'text' | 'emoji'; value: string }> => {
  const parts: Array<{ type: 'text' | 'emoji'; value: string }> = [];
  let lastIndex = 0;

  for (const match of input.matchAll(EMOJI_REGEX)) {
    const start = match.index ?? 0;
    const value = match[0];
    if (start > lastIndex) {
      parts.push({ type: 'text', value: input.slice(lastIndex, start) });
    }
    parts.push({ type: 'emoji', value });
    lastIndex = start + value.length;
  }

  if (lastIndex < input.length) {
    parts.push({ type: 'text', value: input.slice(lastIndex) });
  }

  return parts;
};

const tokenizeLineForWrap = (input: string): Array<{ type: 'text' | 'emoji'; value: string }> => {
  const tokens: Array<{ type: 'text' | 'emoji'; value: string }> = [];
  for (const part of splitByEmoji(input)) {
    if (part.type === 'emoji') {
      tokens.push(part);
      continue;
    }

    const textTokens = part.value.match(/\S+|\s+/g) || [];
    for (const t of textTokens) {
      tokens.push({ type: 'text', value: t });
    }
  }
  return tokens;
};

const measureTokenWidth = (
  pdf: jsPDF,
  token: { type: 'text' | 'emoji'; value: string },
  emojiWidthPt: number,
): number => {
  if (token.type === 'emoji') {
    return emojiWidthPt;
  }
  return pdf.getTextWidth(token.value);
};

const wrapEmojiAwareLine = (
  pdf: jsPDF,
  text: string,
  maxWidth: number,
  emojiWidthPt: number,
): Array<Array<{ type: 'text' | 'emoji'; value: string }>> => {
  const tokens = tokenizeLineForWrap(text);
  const lines: Array<Array<{ type: 'text' | 'emoji'; value: string }>> = [];
  let currentLine: Array<{ type: 'text' | 'emoji'; value: string }> = [];
  let currentWidth = 0;

  for (const token of tokens) {
    const tokenWidth = measureTokenWidth(pdf, token, emojiWidthPt);
    const isLeadingWhitespace = token.type === 'text' && token.value.trim() === '' && currentLine.length === 0;
    if (isLeadingWhitespace) {
      continue;
    }

    if (currentWidth + tokenWidth > maxWidth && currentLine.length > 0) {
      lines.push(currentLine);
      currentLine = [];
      currentWidth = 0;
      if (token.type === 'text' && token.value.trim() === '') {
        continue;
      }
    }

    currentLine.push(token);
    currentWidth += tokenWidth;
  }

  if (currentLine.length > 0) {
    lines.push(currentLine);
  }

  return lines.length > 0 ? lines : [[{ type: 'text', value: '' }]];
};

const renderEmojiAwareLine = async (
  pdf: jsPDF,
  line: Array<{ type: 'text' | 'emoji'; value: string }>,
  x: number,
  y: number,
  emojiWidthPt: number,
): Promise<void> => {
  let cursorX = x;
  const emojiYOffset = 8;

  for (const token of line) {
    if (token.type === 'text') {
      if (token.value) {
        pdf.text(token.value, cursorX, y);
        cursorX += pdf.getTextWidth(token.value);
      }
      continue;
    }

    const emojiDataUrl = await loadEmojiDataUrl(token.value);
    if (emojiDataUrl) {
      pdf.addImage(emojiDataUrl, 'PNG', cursorX, y - emojiYOffset, emojiWidthPt, emojiWidthPt);
      cursorX += emojiWidthPt;
    } else {
      pdf.text(token.value, cursorX, y);
      cursorX += pdf.getTextWidth(token.value);
    }
  }
};


const ChangelogNotification: React.FC = () => {
  const theme = useTheme();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [hasUnread, setHasUnread] = useState(false);
  // The title of a major release this reader hasn't opened yet.
  const [major, setMajor] = useState<string | null>(null);
  // ========== "What's New" subscription state ==========
  // Mirrors user.notify_whats_new locally so the Subscribe button can
  // give immediate feedback after PUT /users/me succeeds.
  const [subscribed, setSubscribed] = useState<boolean>(!!user?.notify_whats_new);
  const [subscribeBusy, setSubscribeBusy] = useState(false);

  useEffect(() => {
    setSubscribed(!!user?.notify_whats_new);
  }, [user?.notify_whats_new]);

  // Dates in changelog.json represent the deployer's local calendar date.
  // Appending T12:00:00Z (noon UTC) keeps the displayed date correct for all
  // timezones from UTC-12 to UTC+12, avoiding the midnight-UTC off-by-one
  // that caused EDT users to see releases dated one day in the past.
  const formatChangelogDate = (isoDate: string): string => {
    const date = new Date(isoDate + 'T12:00:00Z'); // noon UTC = same calendar date everywhere
    return date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  };

  // Group same-date entries so they appear as a single block in the dialog.
  // CHANGELOG is ordered newest-first; we preserve section boundaries so
  // unrelated same-type sections never get blended together.
  const groupedEntries: { date: string; versions: string[]; major?: string; sections: ChangelogEntry['sections'] }[] = [];
  for (const entry of CHANGELOG) {
    const last = groupedEntries[groupedEntries.length - 1];
    if (last && last.date === entry.date) {
      last.versions.push(entry.version);
      last.major ??= entry.major;
      // Merge items into an existing section with the same type+title; otherwise append.
      for (const section of entry.sections) {
        const existing = last.sections.find(
          s => normalizeSectionType(s.type) === normalizeSectionType(section.type) && s.title === section.title
        );
        if (existing) {
          existing.items.push(...section.items);
        } else {
          last.sections.push({ ...section, items: [...section.items] });
        }
      }
    } else {
      groupedEntries.push({ date: entry.date, versions: [entry.version], major: entry.major, sections: entry.sections.map(s => ({ ...s, items: [...s.items] })) });
    }
  }

  useEffect(() => {
    const lastReadVersion = localStorage.getItem('changelog_last_read_version');
    if (lastReadVersion !== CHANGELOG_VERSION) {
      setHasUnread(true);
    }
    setMajor(majorToAnnounce(CHANGELOG, lastReadVersion));
  }, []);

  const handleOpen = () => {
    setOpen(true);
  };

  const handleClose = () => {
    setOpen(false);
    // Mark as read when dialog is closed
    localStorage.setItem('changelog_last_read_version', CHANGELOG_VERSION);
    setHasUnread(false);
    setMajor(null);
  };

  // ========== "What's New" subscription toggle ==========
  // Single click flips notify_whats_new on the user profile via PUT /users/me.
  // Hidden entirely when the user isn't authenticated (handled in render).
  const handleToggleSubscribe = async () => {
    if (!user || subscribeBusy) return;
    const next = !subscribed;
    setSubscribeBusy(true);
    try {
      // Auto-capture the browser's IANA timezone the first time the user
      // subscribes so the daily 8 AM digest fires in their local time
      // instead of the PST fallback. Safe to send every time; backend just
      // overwrites with the latest detected zone.
      const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      await api.put('/users/me', {
        notify_whats_new: next,
        ...(browserTz ? { timezone: browserTz } : {}),
      });
      setSubscribed(next);
    } catch (err) {
      console.error('Failed to update What\'s New subscription:', err);
    } finally {
      setSubscribeBusy(false);
    }
  };

  // ========== PDF EXPORT ==========
  // Styled PDF that mirrors the email design: blue header banner, colored
  // section headings with emoji icons (Twemoji images for correct rendering),
  // and tinted item backgrounds matching the in-app dialog.
  const buildChangelogPdf = async (
    groups: { date: string; versions: string[]; sections: ChangelogSection[] }[],
    title: string,
  ): Promise<jsPDF> => {
    const { jsPDF } = await loadPdfTools();
    const pdf = new jsPDF({ unit: 'pt', format: 'letter' });
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();
    const margin = 48;
    const contentWidth = pageWidth - margin * 2;
    let y = margin;

    const ensureRoom = (needed: number) => {
      if (y + needed > pageHeight - margin) {
        pdf.addPage();
        y = margin;
      }
    };

    // Type colors and emoji mirror email_service.py type_styles
    const TYPE_COLORS: Record<string, [number, number, number]> = {
      feature:     [ 46, 125,  50],  // #2e7d32 green
      improvement: [  2, 136, 209],  // #0288d1 blue
      fix:         [237, 108,   2],  // #ed6c02 orange
      bugfix:      [237, 108,   2],
      branding:    [123,  31, 162],  // #7b1fa2 purple
    };
    const TYPE_EMOJI: Record<string, string> = {
      feature:     '\u2728',
      improvement: '\uD83D\uDD27',
      fix:         '\uD83D\uDC1B',
      bugfix:      '\uD83D\uDC1B',
      branding:    '\uD83C\uDFA8',
    };

    // ---- Header banner (matches email gradient start color #1976d2) ----
    const headerH = 72;
    pdf.setFillColor(25, 118, 210);
    pdf.roundedRect(margin, y, contentWidth, headerH, 6, 6, 'F');

    pdf.setFont('helvetica', 'bold');
    pdf.setFontSize(20);
    pdf.setTextColor(255, 255, 255);
    await renderEmojiAwareLine(pdf, splitByEmoji(title), margin + 16, y + 28, 20);

    pdf.setFont('helvetica', 'normal');
    pdf.setFontSize(10);
    pdf.setTextColor(210, 230, 255);
    pdf.text(`Generated ${new Date().toLocaleString()}`, margin + 16, y + 52);

    y += headerH + 28;

    // ---- Entry groups ----
    for (const group of groups) {
      ensureRoom(50);

      pdf.setFont('helvetica', 'bold');
      pdf.setFontSize(14);
      pdf.setTextColor(33, 33, 33);
      pdf.text(formatChangelogDate(group.date), margin, y);
      y += 18;

      pdf.setFont('helvetica', 'normal');
      pdf.setFontSize(9);
      pdf.setTextColor(140, 140, 140);
      pdf.text(group.versions.map(v => `v${v}`).join('  \u00b7  '), margin, y);
      y += 18;

      const orderedSections = getOrderedSections(group.sections);
      for (const section of orderedSections) {
        ensureRoom(36);

        const normType = normalizeSectionType(section.type);
        const [r, g, b] = TYPE_COLORS[normType] ?? [50, 50, 50];
        const sectionEmoji = TYPE_EMOJI[normType] ?? '';

        // Colored left accent bar
        pdf.setFillColor(r, g, b);
        pdf.rect(margin, y - 12, 3, 16, 'F');

        // Section heading: emoji + title in type color
        pdf.setFont('helvetica', 'bold');
        pdf.setFontSize(12);
        pdf.setTextColor(r, g, b);
        await renderEmojiAwareLine(pdf, splitByEmoji(`${sectionEmoji} ${section.title}`), margin + 8, y, 12);
        y += 20;

        pdf.setFont('helvetica', 'normal');
        pdf.setFontSize(10);
        pdf.setTextColor(40, 40, 40);

        for (const item of section.items) {
          const emojiWidthPt = 10;
          const lineHeightPt = 13;
          const wrappedLines = wrapEmojiAwareLine(pdf, '\u2022 ' + item.text, contentWidth - 24, emojiWidthPt);
          // An item's themes: a heading in gray, then its points set in from it.
          const themeLines = (item.themes ?? []).flatMap((itemTheme) => [
            ...wrapEmojiAwareLine(pdf, itemTheme.title, contentWidth - 36, emojiWidthPt)
              .map((line, index) => ({ line, indent: 8, heading: true, gap: index === 0 ? 4 : 0 })),
            ...itemTheme.points.flatMap((point) =>
              wrapEmojiAwareLine(pdf, '\u2022 ' + point, contentWidth - 48, emojiWidthPt)
                .map((line) => ({ line, indent: 18, heading: false, gap: 0 }))),
          ]);
          const itemH = (wrappedLines.length + themeLines.length) * lineHeightPt + 6
            + themeLines.reduce((sum, { gap }) => sum + gap, 0);
          ensureRoom(itemH + 4);

          // Subtle tinted background per item (matches in-app dialog)
          pdf.setFillColor(245, 248, 255);
          pdf.roundedRect(margin + 8, y - 11, contentWidth - 8, itemH, 2, 2, 'F');

          for (const line of wrappedLines) {
            await renderEmojiAwareLine(pdf, line, margin + 14, y, emojiWidthPt);
            y += lineHeightPt;
          }
          for (const { line, indent, heading, gap } of themeLines) {
            y += gap;
            if (heading) pdf.setTextColor(110, 110, 110);
            await renderEmojiAwareLine(pdf, line, margin + 14 + indent, y, emojiWidthPt);
            pdf.setTextColor(40, 40, 40);
            y += lineHeightPt;
          }
          y += 6;
        }
        y += 10;
      }

      // Hairline divider between date groups
      pdf.setDrawColor(210, 220, 230);
      pdf.setLineWidth(0.5);
      pdf.line(margin, y, margin + contentWidth, y);
      y += 18;
    }

    return pdf;
  };

  const handleDownloadLatest = async () => {
    // Latest = the newest day-group (groupedEntries[0]).
    if (!groupedEntries.length) return;
    const latest = groupedEntries[0];
    const pdf = await buildChangelogPdf(
      [latest],
      `✨ ${latest.major ?? "What's New in ECTLogger"} — ${formatChangelogDate(latest.date)}`,
    );
    pdf.save(`ECTLogger_WhatsNew_${latest.date}.pdf`);
  };

  const handleDownloadAll = async () => {
    const pdf = await buildChangelogPdf(groupedEntries, '✨ ECTLogger Changelog');
    const now = new Date();
    const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    pdf.save(`ECTLogger_Changelog_${today}.pdf`);
  };

  const getTypeIcon = (type: string) => {
    switch (type) {
      case 'feature':
        return <NewReleasesIcon fontSize="small" sx={{ color: 'success.main' }} />;
      case 'improvement':
        return <BuildIcon fontSize="small" sx={{ color: 'info.main' }} />;
      case 'fix':
      case 'bugfix':
        return <BugReportIcon fontSize="small" sx={{ color: 'warning.main' }} />;
      case 'branding':
        return <PaletteIcon fontSize="small" sx={{ color: BRANDING_COLOR }} />;
      default:
        return null;
    }
  };

  // Section heading color, matching its icon above.
  const getTypeColor = (type: string) => {
    switch (type) {
      case 'feature':
        return 'success.main';
      case 'improvement':
        return 'info.main';
      case 'fix':
      case 'bugfix':
        return 'warning.main';
      case 'branding':
        return BRANDING_COLOR;
      default:
        return 'text.primary';
    }
  };

  return (
    <>
      {/* ========== FLOATING ACTION BUTTON ========== */}
      <Fab
        color="primary"
        onClick={handleOpen}
        sx={{
          position: 'fixed',
          bottom: 16,
          left: 16,
          zIndex: 1000,
        }}
        aria-label="What's new"
      >
        <Badge
          color="error"
          variant="dot"
          invisible={!hasUnread}
          sx={{
            '& .MuiBadge-badge': {
              right: -3,
              top: -3,
              ...(hasUnread && attention(`${pulseAnimation} 1.5s ease-in-out infinite`, {})),
            },
          }}
        >
          <InfoIcon />
        </Badge>
        {/* The light crossing the button, in a layer of its own so it can't clip the red dot. */}
        {major && <Box component="span" aria-hidden sx={{ ...shimmer, position: 'absolute', inset: 0, borderRadius: '50%', pointerEvents: 'none' }} />}
      </Fab>
      {/* Shows until What's New is opened, for a major release only */}
      {major && !open && <MajorReleaseNotice title={major} onOpen={handleOpen} />}

      {/* ========== CHANGELOG DIALOG ========== */}
      <Dialog
        open={open}
        onClose={handleClose}
        maxWidth="sm"
        fullWidth
        disableRestoreFocus
        slotProps={{
          paper: {
            // Default Dialog margin (32px/side) leaves too little width for the
            // footer's icon + Subscribe + OK row to fit without horizontal
            // scroll on a narrow phone -- match the tighter margin already used
            // by other net-control dialogs on mobile.
            sx: { maxHeight: '80vh', m: { xs: 1, sm: 4 } },
          }
        }}
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <NewReleasesIcon color="primary" />
            <Typography variant="h6">{major ?? "What's New in ECTLogger"}</Typography>
          </Box>
          <IconButton onClick={handleClose} size="small">
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent dividers>
          {/* Render one block per calendar day; same-day versions are merged into one heading */}
          {groupedEntries.map((group, groupIndex) => (
            <Box key={group.date} sx={{ mb: groupIndex < groupedEntries.length - 1 ? 3 : 0 }}>
              {/* Shows on the day of a major release, unless the dialog's title already says it */}
              {group.major && group.major !== major && <Typography variant="h6" component="h3" color="primary">{group.major}</Typography>}
              {/* Date + version chip(s) header */}
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1.5, flexWrap: 'wrap' }}>
                <Typography variant="subtitle1" sx={{
                  fontWeight: "bold"
                }}>
                  {formatChangelogDate(group.date)}
                </Typography>
                {/* Show a chip for each version in this day-group */}
                {group.versions.map((v) => (
                  <Chip
                    key={v}
                    label={`v${v}`}
                    size="small"
                    variant="outlined"
                    sx={{ height: 20, fontSize: '0.7rem' }}
                  />
                ))}
                {group.versions.includes(CHANGELOG_VERSION) && hasUnread && (
                  <Chip
                    label="NEW"
                    size="small"
                    color="error"
                    sx={{ height: 20, fontSize: '0.65rem', fontWeight: 'bold' }}
                  />
                )}
              </Box>

              {/* All sections for this date group */}
              {getOrderedSections(group.sections).map((section, sectionIndex) => (
                <Box key={sectionIndex} sx={{ mb: 2 }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 1 }}>
                    {getTypeIcon(section.type)}
                    <Typography variant="subtitle2" sx={{ color: getTypeColor(section.type) }}>
                      {section.title}
                    </Typography>
                  </Box>
                  <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
                    {section.items.map((item, itemIndex) => (
                      <Box
                        component="li"
                        key={itemIndex}
                        sx={{
                          mb: 0.5,
                          backgroundColor: alpha(theme.palette.primary.main, 0.08),
                          borderRadius: 1,
                          mx: -1,
                          px: 1,
                          py: 0.25,
                        }}
                      >
                        {/* Every item renders at the same weight. The "User
                            Impact" chip below and the impact-first sort order
                            already mark these items; adding a third signal made
                            the list look ragged and inconsistent. Matches the
                            PDF export, which has always used one weight for all
                            items. Do NOT reintroduce a conditional fontWeight. */}
                        <Typography variant="body2" sx={{ whiteSpace: 'pre-line' }}>
                          {item.text}
                          {/* Shows when the item names the docs page for its feature */}
                          {item.docs && (
                            <>
                              {' '}
                              <Link href={`${DOCS_SITE}${item.docs}`} target="_blank" rel="noopener noreferrer">
                                Learn more
                              </Link>
                            </>
                          )}
                          {item.userImpact && (
                            <Chip
                              label="User Impact"
                              size="small"
                              color="primary"
                              variant="outlined"
                              sx={{ ml: 1, height: 16, fontSize: '0.6rem' }}
                            />
                          )}
                        </Typography>
                        {/* Shows for an item split into themes: same text size and weight, headings in gray */}
                        {item.themes?.map((itemTheme) => (
                          <Box key={itemTheme.title} sx={{ mt: 0.75 }}>
                            <Typography variant="body2" sx={{
                              color: "text.secondary"
                            }}>{itemTheme.title}</Typography>
                            <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
                              {itemTheme.points.map((point) => (
                                <Typography key={point} component="li" variant="body2">{point}</Typography>
                              ))}
                            </Box>
                          </Box>
                        ))}
                      </Box>
                    ))}
                  </Box>
                </Box>
              ))}

              {groupIndex < groupedEntries.length - 1 && <Divider sx={{ mt: 2 }} />}
            </Box>
          ))}

          {/* Link to full changelog */}
          <Box sx={{ mt: 2, pt: 2, borderTop: 1, borderColor: 'divider' }}>
            <Typography variant="body2" align="center" sx={{
              color: "text.secondary"
            }}>
              For the complete changelog, see{' '}
              <a
                href="https://github.com/bradbrownjr/ectlogger/blob/main/docs/CHANGELOG.md"
                target="_blank"
                rel="noopener noreferrer"
                style={{ color: theme.palette.primary.main }}
              >
                docs/CHANGELOG.md
              </a>
            </Typography>
          </Box>
        </DialogContent>
        <DialogActions sx={{ justifyContent: 'space-between', px: { xs: 1, sm: 2 }, gap: 0.5 }}>
          {/* ========== LEFT GROUP: PDF download icon buttons ========== */}
          {/* Single page = latest day's changelog. Open book = entire changelog. */}
          <Box sx={{ display: 'flex', gap: { xs: 0, sm: 0.5 } }}>
            <Tooltip title="Download latest version's changelog (PDF)">
              <IconButton onClick={handleDownloadLatest} size="small" color="primary" aria-label="Download latest changelog as PDF" sx={{ p: { xs: 0.5, sm: 1 } }}>
                <DescriptionIcon />
              </IconButton>
            </Tooltip>
            <Tooltip title="Download entire changelog (PDF)">
              <IconButton onClick={handleDownloadAll} size="small" color="primary" aria-label="Download entire changelog as PDF" sx={{ p: { xs: 0.5, sm: 1 } }}>
                <MenuBookIcon />
              </IconButton>
            </Tooltip>
            <Tooltip title="Subscribe to changelog (RSS)">
              <IconButton
                component="a"
                href={`${BACKEND_ORIGIN}/feed/changelog.xml`}
                target="_blank"
                rel="noopener noreferrer"
                size="small"
                color="primary"
                aria-label="Subscribe to changelog RSS feed"
                sx={{ p: { xs: 0.5, sm: 1 } }}
              >
                <RssFeedIcon />
              </IconButton>
            </Tooltip>
          </Box>

          {/* ========== RIGHT GROUP: Subscribe + close ========== */}
          <Box sx={{ display: 'flex', gap: { xs: 0.5, sm: 1 }, alignItems: 'center' }}>
            {/* Subscribe button — only shown when authenticated. Sparkles when
                NOT yet subscribed to draw the eye, calmly green when active. */}
            {user && (
              <Tooltip
                title={
                  subscribed
                    ? "You're subscribed to the daily What's New digest. Click to unsubscribe."
                    : "Get a daily 8 AM email summarizing each day's new features and fixes."
                }
              >
                <span>
                  <Button
                    onClick={handleToggleSubscribe}
                    disabled={subscribeBusy}
                    variant={subscribed ? 'contained' : 'outlined'}
                    color={subscribed ? 'success' : 'primary'}
                    size="small"
                    sx={{ minWidth: 0, px: { xs: 1, sm: 2 } }}
                    startIcon={
                      <AutoAwesomeIcon
                        fontSize="small"
                        sx={{
                          ...(!subscribed && attention(`${sparkleAnimation} 2s ease-in-out infinite`, {})),
                        }}
                      />
                    }
                  >
                    {subscribed ? 'Subscribed' : 'Subscribe'}
                  </Button>
                </span>
              </Tooltip>
            )}
            {/* Matches Subscribe's size so the two buttons in this group read
                as one row, not two different scales. */}
            <Button onClick={handleClose} variant="contained" size="small" sx={{ minWidth: { xs: 48, sm: 64 } }}>
              OK
            </Button>
          </Box>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default ChangelogNotification;
