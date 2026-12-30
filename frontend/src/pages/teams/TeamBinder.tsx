import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Checkbox, CircularProgress, Collapse, Container, FormControl, FormControlLabel, FormLabel, Link, Paper, Radio, RadioGroup, Stack, Typography } from '@mui/material';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import PictureAsPdfIcon from '@mui/icons-material/PictureAsPdf';
import BackArrow from '../../components/teams/BackArrow';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { type TeamDetail } from '../../services/api';
import { teamBinderApi, type BinderKind, type BinderRecords, type BinderSection, type TeamBinder as Binder } from '../../services/teamBinder';
import { getErrorMessage } from '../../utils/apiErrors';
import { formatDateTime, formatShortDateTime } from '../../utils/dateUtils';
import { usePageName } from '../../utils/pageTitle';
import {
  anyChange, BINDER_SECTIONS, binderParts, changesSince, choiceOf, chosenParts, copyParts, onPaper, PDF_FALLBACK_TEXT, sameChoice, separable, withPdfFallbacks,
  type BinderChanges, type BinderChoice, type BinderPart,
} from '../../utils/teamBinder';

const panelPadding = { p: { xs: 2, sm: 3 } };

/** "12 people", "2 plans": what a section holds, on its row. */
function sectionText(id: BinderSection, parts: BinderPart[]): string {
  const rows = parts[0]?.content.type === 'table' ? parts[0].content.rows.length : 0;
  const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  switch (id) {
    case 'roster': return count(rows, 'person', 'people');
    case 'radio_plans': {
      const plans = parts.filter((part) => part.content.type === 'plan').length;
      return parts.some((part) => part.key === 'post_offices')
        ? [plans > 0 && count(plans, 'plan', 'plans'), 'Team contacts'].filter(Boolean).join(', ')
        : count(plans, 'plan', 'plans');
    }
    case 'library': {
      const separate = parts.find((part) => part.content.type === 'separate');
      const pages = parts.length - (separate ? 1 : 0);
      const more = separate?.content.type === 'separate' ? separate.content.items.length : 0;
      return [pages > 0 && count(pages, 'document', 'documents'), more > 0 && `a list of ${count(more, 'file or link', 'files and links')} to print separately`].filter(Boolean).join(', and ');
    }
    case 'agencies': return parts[0]?.content.type === 'agencies' ? count(parts[0].content.agencies.length, 'agency', 'agencies') : '';
    case 'locations': return count(rows, 'location', 'locations');
    case 'equipment': return count(rows, 'item', 'items');
    case 'my_pages':
    case 'for_leaders': return parts.map((part) => part.title).join(', ');
    default: return parts.map((part) => part.title.split(' ')[0]).join(', ');
  }
}

// ---------- What is different since the last copy ----------
function Changed({ changes }: { changes: BinderChanges }) {
  const groups = [['Changed', changes.replace], ['New', changes.add], ['No longer in it', changes.remove]] as const;
  return <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
    {groups.filter(([, parts]) => parts.length > 0).map(([label, parts]) => <Typography key={label} component="li" sx={{ overflowWrap: 'anywhere' }}>
      <strong>{label}:</strong> {parts.map((part) => part.title).join(', ')}
    </Typography>)}
  </Box>;
}

// ========== THE TEAM'S BINDER ==========
// The team's records as one PDF, to print or to keep for when there is no internet. Its leaders choose what goes in it;
// each member makes their own copy, which holds only what they may read (backend app/teams/binder.py). The page
// remembers the last copy made and says what has changed since.
function BinderPage({ teamId }: { teamId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const { user } = useAuth();
  const [team, setTeam] = useState<TeamDetail>();
  usePageName(team?.name);
  const [binder, setBinder] = useState<Binder>();
  const [choice, setChoice] = useState<BinderChoice>();
  // A leader starts on the copy that is safe to leave lying about.
  const [kind, setKind] = useState<BinderKind>();
  const [records, setRecords] = useState<{ kind: BinderKind; data: BinderRecords }>();
  const [open, setOpen] = useState<BinderSection>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');

  useEffect(() => {
    let active = true;
    const fail = (err: unknown) => {
      if (active) setError(axios.isAxiosError(err) && err.response?.status === 404 ? 'Team unavailable.'
        : axios.isAxiosError(err) && err.response?.status === 403 ? "Only this team's members can see its binder." : getErrorMessage(err, 'Could not load the binder.'));
    };
    readTeam().then(({ data }) => { if (active) setTeam(data); }).catch(fail);
    teamBinderApi.get(teamId).then(({ data }) => {
      if (!active) return;
      setBinder(data); setChoice(choiceOf(data)); setKind(data.leader && data.may_print ? 'team' : 'own');
    }).catch(fail);
    return () => { active = false; };
  }, [readTeam, teamId]);

  // ---------- Read as whoever the copy is for ----------
  const load = useCallback(async (which: BinderKind, settings: Binder) => ({ kind: which, data: await teamBinderApi.records(teamId, which, settings) }), [teamId]);
  useEffect(() => {
    if (!kind || !binder) return undefined;
    let active = true;
    load(kind, binder).then((read) => { if (active) setRecords(read); })
      .catch((err) => { if (active) setError(getErrorMessage(err, "Could not load the team's records.")); });
    return () => { active = false; };
  }, [kind, binder, load]);

  const ready = records?.kind === kind ? records : undefined;
  const all = useMemo(() => (ready ? binderParts(ready.data) : []), [ready]);
  const parts = useMemo(() => (choice ? chosenParts(all, choice) : []), [all, choice]);
  const copy = binder?.copies.find((item) => item.kind === kind);
  const fallbacks = useMemo(() => copy?.parts.flatMap((part) => part.pdf_fallbacks ?? []) ?? [], [copy]);
  const changes = useMemo(() => (copy && ready && binder
    ? changesSince(copy.parts, onPaper(withPdfFallbacks(parts, fallbacks), binder.paper_size)) : undefined), [copy, ready, binder, parts, fallbacks]);
  const omittedPdfs = fallbacks.flatMap(({ key, digest, reason }) => {
    const part = parts.find((part) => part.key === key && part.digest === digest);
    return part ? [{ title: part.title, key, reason }] : [];
  });

  // ---------- Choosing ----------
  const toggleSection = (id: BinderSection) => setChoice((now) => now && ({
    ...now, sections: now.sections.includes(id) ? now.sections.filter((s) => s !== id) : [...now.sections, id] }));
  const togglePart = (key: string) => setChoice((now) => now && ({
    ...now, leftOut: now.leftOut.includes(key) ? now.leftOut.filter((k) => k !== key) : [...now.leftOut, key] }));

  const save = async () => {
    if (!binder || !choice || busy) return;
    setBusy('Saving');
    setError('');
    try {
      const { data } = await teamBinderApi.save(teamId, binder.version, choice.sections, choice.leftOut);
      setBinder(data);
      setChoice(choiceOf(data));
    } catch (err) { setError(getErrorMessage(err, 'Could not save the binder.')); }
    setBusy('');
  };

  // ---------- Making the PDF ----------
  const make = async (onlyChanges: boolean) => {
    if (!team || !kind || !choice || busy) return;
    setBusy('Reading the records');
    setError('');
    try {
      // Read again, so a page left open all day doesn't print this morning's roster.
      const settings = (await teamBinderApi.get(teamId)).data;
      const fresh = await load(kind, settings);
      setRecords(fresh);
      const now = chosenParts(binderParts(fresh.data), choice);
      const { exportBinder } = await import('../../utils/teamBinderPdf');
      const result = await exportBinder({
        team, parts: now, previous: onlyChanges ? settings.copies.find((item) => item.kind === kind)?.parts : undefined,
        paperSize: settings.paper_size,
        leaderCopy: settings.leader && kind === 'own', madeBy: user?.callsign || user?.name || 'a member', preferUtc: Boolean(user?.prefer_utc),
        body: async (itemId) => (await teamBinderApi.page(teamId, itemId, kind)).body ?? '',
        readFile: (itemId, fileId, remaining) => teamBinderApi.file(teamId, itemId, fileId, kind, remaining),
        onPart: (done, of) => setBusy(`Making part ${done} of ${of}`),
      });
      setBinder((await teamBinderApi.made(teamId, kind, copyParts(result.parts))).data);
    } catch (err) { setError(getErrorMessage(err, 'Could not make the binder.')); }
    setBusy('');
  };

  const notebook = async () => {
    if (!team || busy) return;
    setBusy('Making the pocket notebook');
    setError('');
    try {
      const [plans, { data }, { exportPocketNotebook }] = await Promise.all([
        teamBinderApi.plans(teamId), teamBinderApi.get(teamId), import('../../utils/teamPocketNotebook'),
      ]);
      exportPocketNotebook(team, plans, data.paper_size);
    } catch (err) { setError(getErrorMessage(err, 'Could not make the pocket notebook.')); }
    setBusy('');
  };

  const changed = binder && choice && !sameChoice(choice, choiceOf(binder));
  return (
    <Stack spacing={2}>
      {/* ========== TITLE ROW: back to the team ========== */}
      <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
        {!hasBar && <BackArrow to={`/teams/${teamId}`} label={team ? `Back to ${team.name}` : 'Back to the team'} />}
        Binder
        {!hasBar && team && <Typography
          component="span"
          variant="subtitle1"
          sx={{
            color: "text.secondary",
            minWidth: 0
          }}>{team.name}</Typography>}
      </Typography>
      <Typography>The team's records in one PDF, to print or to keep on a computer for when there's no internet.</Typography>
      {error && <Alert severity="error" onClose={() => setError('')}>{error}</Alert>}
      {!binder && !error && <CircularProgress aria-label="Loading the binder" />}

      {binder && choice && <>
        {/* ========== WHOSE COPY: only for someone who reads more than a teammate ========== */}
        {binder.leader && binder.may_print && <Paper component="section" sx={panelPadding}>
          <FormControl disabled={Boolean(busy)}>
            <FormLabel id="binder-copy">Who will read it?</FormLabel>
            <RadioGroup aria-labelledby="binder-copy" value={kind} onChange={(_, value) => setKind(value as BinderKind)}>
              <FormControlLabel value="team" sx={{ alignItems: 'flex-start', mt: 1 }} control={<Radio />} label={<Box sx={{ pt: 1 }}>
                Anyone on the team<Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Only what every teammate can see. Make this one to hand out, or for a kit or trailer.</Typography></Box>} />
              <FormControlLabel value="own" sx={{ alignItems: 'flex-start', mt: 1 }} control={<Radio />} label={<Box sx={{ pt: 1 }}>
                Your own copy<Typography variant="body2" sx={{
                color: "text.secondary"
              }}>Can include your stations, your training, and details you can see as a leader. Keep it with your other private records.</Typography></Box>} />
            </RadioGroup>
          </FormControl>
        </Paper>}

        {/* ========== THE LAST COPY, AND WHAT CHANGED ========== */}
        {copy && changes && <Paper component="section" aria-labelledby="last-copy" sx={panelPadding}><Stack spacing={1.5} sx={{
          alignItems: "flex-start"
        }}>
          <Typography id="last-copy" variant="h6" component="h2">Your last copy</Typography>
          <Typography title={formatDateTime(copy.made_at, Boolean(user?.prefer_utc))}>
            Made {formatShortDateTime(copy.made_at, Boolean(user?.prefer_utc))}. {anyChange(changes) ? 'Since then:' : 'Everything in it is still current.'}
          </Typography>
          {anyChange(changes) && <>
            <Changed changes={changes} />
            <Button variant="contained" startIcon={<PictureAsPdfIcon />} disabled={Boolean(busy)} onClick={() => void make(true)} sx={{ minHeight: 44 }}>Print what changed</Button>
          </>}
        </Stack></Paper>}

        {/* Shows the uploads that went on the separate sheet in the last copy. */}
        {omittedPdfs.length > 0 && <Alert severity="warning">
          These PDFs went on the Print these separately sheet.
          <Box component="ul" sx={{ m: 0, pl: 2.5, overflowWrap: 'anywhere' }}>
            {omittedPdfs.map(({ key, title, reason }) => <li key={key}>{title} ({PDF_FALLBACK_TEXT[reason]})</li>)}
          </Box>
        </Alert>}

        {/* ========== WHAT GOES IN IT ========== */}
        <Paper component="section" aria-labelledby="binder-contents" sx={panelPadding}>
          <Typography id="binder-contents" variant="h6" component="h2">What goes in it</Typography>
          {!ready && !error && <CircularProgress size={28} aria-label="Loading the team's records" sx={{ mt: 1 }} />}
          {ready && <Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0 }}>
            {BINDER_SECTIONS.map(({ id, label, empty }) => {
              // These pages are offered only in your own copy, under each record's read rule.
              if (id === 'my_pages' && (kind !== 'own' || !(binder.may_read_own_stations || binder.may_read_own_training))) return null;
              if (id === 'for_leaders' && (kind !== 'own' || !(binder.may_read_antenna_systems || binder.may_read_training_status))) return null;
              const inside = all.filter((part) => part.section === id);
              const singles = inside.filter(separable);
              const on = choice.sections.includes(id);
              return (
                <Box component="li" key={id} sx={{ py: 0.5, borderBottom: 1, borderColor: 'divider', '&:last-of-type': { borderBottom: 0 } }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <FormControlLabel disabled={!inside.length || Boolean(busy)} sx={{ flex: '1 1 auto', minWidth: 0, minHeight: 44, mr: 0 }}
                      control={<Checkbox checked={on && inside.length > 0} onChange={() => toggleSection(id)} />}
                      label={<Box sx={{ minWidth: 0, overflowWrap: 'anywhere' }}>{label}
                        <Typography variant="body2" sx={{
                          color: "text.secondary"
                        }}>{inside.length ? sectionText(id, inside) : empty}</Typography></Box>} />
                    {/* A library page or a radio plan can be left out by itself. */}
                    {singles.length > 0 && on && <Button size="small" sx={{ minHeight: 44, flexShrink: 0 }} aria-expanded={open === id} aria-label={`Choose from ${label}`}
                      endIcon={open === id ? <ExpandLessIcon /> : <ExpandMoreIcon />} onClick={() => setOpen(open === id ? undefined : id)}>Choose</Button>}
                  </Box>
                  <Collapse in={open === id && on} unmountOnExit><Box component="ul" sx={{ listStyle: 'none', p: 0, m: 0, pl: { xs: 2, sm: 4 } }}>
                    {singles.map((part) => <li key={part.key}><FormControlLabel disabled={Boolean(busy)} sx={{ minHeight: 44, mr: 0 }}
                      control={<Checkbox checked={!choice.leftOut.includes(part.key)} onChange={() => togglePart(part.key)} />}
                      label={<Box sx={{ overflowWrap: 'anywhere' }}>{part.title}</Box>} /></li>)}
                  </Box></Collapse>
                </Box>
              );
            })}
          </Box>}
          {/* ---------- Leaders keep the choice for the team ---------- */}
          {binder.updated_at && !changed && <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mt: 1.5
            }}>
            Chosen for the team{binder.updated_by ? ` by ${binder.updated_by}` : ''}, {formatShortDateTime(binder.updated_at, Boolean(user?.prefer_utc))}.</Typography>}
          {changed && !binder.may_change && <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              mt: 1.5
            }}>Your change is for this copy only.</Typography>}
          <Stack
            direction="row"
            useFlexGap
            spacing={1}
            sx={{
              flexWrap: "wrap",
              mt: 2
            }}>
            {binder.may_print && <Button variant={copy && changes && anyChange(changes) ? 'outlined' : 'contained'} startIcon={<PictureAsPdfIcon />}
              disabled={!parts.length || Boolean(busy)} onClick={() => void make(false)} sx={{ minHeight: 44 }}>Make the PDF</Button>}
            {binder.may_change && changed && <Button variant="outlined" disabled={!choice.sections.length || Boolean(busy)} onClick={() => void save()} sx={{ minHeight: 44 }}>Save for the team</Button>}
          </Stack>
          {binder.may_print && <Box sx={{ mt: 2 }}>
            <Button variant="outlined" startIcon={<PictureAsPdfIcon />} disabled={!team || Boolean(busy)}
              onClick={() => void notebook()} sx={{ minHeight: 44 }}>Pocket notebook</Button>
            <Typography
              variant="body2"
              sx={{
                color: "text.secondary",
                mt: 0.5
              }}>Print at actual size. Cut along the dashed lines and stack the numbered pages.</Typography>
          </Box>}
          {busy && <Box role="status" sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 1.5 }}><CircularProgress size={20} aria-hidden /><Typography>{busy}</Typography></Box>}
        </Paper>
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Uploaded PDFs from the <Link component={RouterLink} to={`/teams/${teamId}/library`}>library</Link> can go in the binder. Other files and links are listed on the Print these separately sheet.</Typography>
      </>}
    </Stack>
  );
}

export default function TeamBinder() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <BinderPage key={`${id}-${user?.id}-${adminModeOpen}`} teamId={id} />
  </Container>;
}
