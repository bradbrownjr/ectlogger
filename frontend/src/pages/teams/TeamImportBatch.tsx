import { useCallback, useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, CircularProgress, Container, Paper, Step, StepButton, Stepper, Stack, Typography } from '@mui/material';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import ColumnsStep from '../../components/teams/imports/ColumnsStep';
import ImportBatchFacts from '../../components/teams/imports/ImportBatchFacts';
import ReviewStep from '../../components/teams/imports/ReviewStep';
import ValuesStep from '../../components/teams/imports/ValuesStep';
import MemberDialog from '../../components/teams/MemberDialog';
import TeamError from '../../components/teams/TeamError';
import { useAuth } from '../../contexts/AuthContext';
import {
  teamApi, teamImportApi, type TeamImportCounts, type TeamImportDetail, type TeamImportMapping, type TeamUnitResponse,
} from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { monthLabel } from '../../utils/monthlyReport';
import { zoneName } from '../../utils/tagBoard';
import {
  PAST_ACTIVITIES_GUIDE, commitSummary, importCountParts, importedColumns, importError, importReversalSentence, initialMeaningChoices, mappingBody, meaningValueMaps,
  sameMapping, startingMapping, type MeaningChoices, importHasSource,
} from '../../utils/teamImports';
import { teamViewKey } from '../../utils/teams';

const STEPS = ['Columns', 'Values', 'Review'] as const;
const REVIEW = 2;
type Confirm = { kind: 'import' } | { kind: 'reverse' } | { kind: 'delete' } | { kind: 'clear'; target: number };

// Whether the importer has skipped a row or accepted a match, which saving a mapping clears. The detail
// carries no count of decisions, so the rows are read (200 at a time, stopping at the first) only when a
// changed mapping is about to be saved over an earlier one.
async function anyDecisions(teamId: number, batchId: number): Promise<boolean> {
  for (let offset = 0; ; offset += 200) {
    const { data } = await teamImportApi.rows(teamId, batchId, { offset, limit: 200 });
    if (data.rows.some((row) => row.decision !== null)) return true;
    if (offset + 200 >= data.total) return false;
  }
}

// ========== ONE IMPORT ==========
// Remounted (key) for each team, account and admin mode, like the roster, so rows loaded for one viewer are
// never shown to the next. Everything from the file lives in this page's state and its children's: nothing
// is cached, logged or put in the address (only the team and batch ids are).
export default function TeamImportBatch() {
  const { teamId, batchId } = useParams();
  const { user, adminModeOpen } = useAuth();
  return <ImportBatchPage key={teamViewKey({ teamId, memberId: batchId, userId: user?.id, adminMode: adminModeOpen })} />;
}

function ImportBatchPage() {
  const { teamId, batchId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const id = Number(teamId);
  const batch = Number(batchId);
  const validIds = Number.isSafeInteger(id) && id >= 1 && Number.isSafeInteger(batch) && batch >= 1;

  const [detail, setDetail] = useState<TeamImportDetail | null>(null);
  const [units, setUnits] = useState<TeamUnitResponse[]>([]);
  const [error, setError] = useState('');
  const [unavailable, setUnavailable] = useState(!validIds);
  const [revision, setRevision] = useState(0);
  const [step, setStep] = useState(0);
  // The draft the importer is editing; the saved mapping is whatever `detail` holds.
  const [columns, setColumns] = useState<Record<string, string>>({});
  const [dateFormat, setDateFormat] = useState<TeamImportMapping['date_format']>('YYYY-MM-DD');
  const [updatePolicy, setUpdatePolicy] = useState<TeamImportMapping['update_policy']>('fill_blanks');
  const [choices, setChoices] = useState<MeaningChoices>({});
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [dialogError, setDialogError] = useState('');
  const [notice, setNotice] = useState('');
  const firstLoad = useRef(true);

  // ---------- Fill the editing state from a batch as the server holds it ----------
  const applyDetail = useCallback((next: TeamImportDetail) => {
    const mapping = startingMapping(next);
    setDetail(next);
    setColumns(importedColumns(mapping.columns));
    setDateFormat(mapping.date_format);
    setUpdatePolicy(mapping.update_policy);
    setChoices(initialMeaningChoices(next.value_needs));
  }, []);

  // ---------- Load the batch and the team's units ----------
  useEffect(() => {
    if (!validIds) return undefined;
    let active = true;
    (async () => {
      try {
        const [loaded, unitList] = await Promise.allSettled([teamImportApi.get(id, batch), teamApi.units(id)]);
        if (!active) return;
        if (loaded.status === 'rejected') throw loaded.reason;
        const next = loaded.value.data;
        applyDetail(next);
        setError('');
        setUnits(unitList.status === 'fulfilled' ? unitList.value.data : []);
        // A draft never mapped starts at Columns; one that was goes back to Review. A finished one is Review only.
        if (firstLoad.current) setStep(next.status === 'draft' && next.mapping === null ? 0 : REVIEW);
        firstLoad.current = false;
      } catch (err) {
        if (!active) return;
        setDetail(null);
        if (axios.isAxiosError(err) && err.response?.status === 404) setUnavailable(true);
        else setError(getErrorMessage(err, 'Could not load the import.'));
      }
    })();
    return () => { active = false; };
  }, [id, batch, validIds, revision, applyDetail]);

  const reload = () => setRevision((value) => value + 1);
  const draft = detail?.status === 'draft';

  // ---------- Saving the columns and values ----------
  const currentBody = (from: TeamImportDetail) => mappingBody({ columns, dateFormat, updatePolicy, valueMaps: meaningValueMaps(choices) }, from.targets);
  const needsSave = (from: TeamImportDetail) => from.mapping === null || !sameMapping(currentBody(from), from.mapping);

  const saveOnce = async (from: TeamImportDetail): Promise<TeamImportDetail> => {
    const { data } = await teamImportApi.saveMapping(id, batch, { version: from.version, ...currentBody(from) });
    return data;
  };

  // Save what is unsaved on leaving Columns or Values, then move. Leaving Columns also saves the
  // server's suggestions for the values (they appear once the columns are saved), so the counts shown
  // on Values and Review are what the import would do, not "every row is an error" until Values is
  // saved. Values opens with those suggestions chosen, and the importer can change them there.
  const proceed = async (target: number) => {
    if (!detail) return;
    setBusy(true); setError(''); setNotice('');
    try {
      let current = detail;
      if (step < REVIEW && needsSave(current)) {
        current = await saveOnce(current);
        applyDetail(current);
      }
      if (step === 0) {
        const suggested = initialMeaningChoices(current.value_needs);
        const body = mappingBody({ columns: importedColumns(startingMapping(current).columns), dateFormat, updatePolicy, valueMaps: meaningValueMaps(suggested) }, current.targets);
        if (current.mapping !== null && !sameMapping(body, current.mapping)) {
          const { data } = await teamImportApi.saveMapping(id, batch, { version: current.version, ...body });
          current = data;
          applyDetail(current);
        }
      }
      setStep(target);
    } catch (err) {
      setError(importError(err, 'Could not save the columns.').message);
    } finally {
      setBusy(false);
    }
  };

  const go = async (target: number) => {
    if (!detail || busy || target === step || !draft) return;
    // A changed mapping clears the importer's row decisions; ask first, and only when there are some.
    if (step < REVIEW && detail.mapping !== null && needsSave(detail)) {
      setBusy(true);
      try {
        if (await anyDecisions(id, batch)) { setConfirm({ kind: 'clear', target }); return; }
      } catch (err) {
        setError(importError(err, 'Could not check the rows.').message);
        return;
      } finally {
        setBusy(false);
      }
    }
    await proceed(target);
  };

  // ---------- Commit, reverse and delete ----------
  const run = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setDialogError('');
    try { await action(); } catch (err) {
      setDialogError(importError(err, 'Could not finish that.').message);
    } finally { setBusy(false); }
  };

  const confirmed = () => {
    if (!detail || !confirm) return;
    if (confirm.kind === 'clear') {
      const { target } = confirm;
      setConfirm(null);
      void proceed(target);
    } else if (confirm.kind === 'import') {
      void run(async () => {
        const { data } = await teamImportApi.commit(id, batch, detail.version);
        setConfirm(null);
        setNotice(`Import finished. ${commitSummaryDone(data.counts)}`);
        reload();
      });
    } else if (confirm.kind === 'reverse') {
      void run(async () => {
        const { data } = await teamImportApi.reverse(id, batch, detail.version);
        setConfirm(null);
        setNotice(importReversalSentence(data.counts) ?? 'Import reversed.');
        reload();
      });
    } else {
      void run(async () => {
        await teamImportApi.remove(id, batch, detail.version);
        navigate(`/teams/${id}/roster/import`);
      });
    }
  };

  const onDecided = useCallback((version: number, counts: TeamImportCounts) => {
    setDetail((current) => (current ? { ...current, version, counts } : current));
  }, []);

  const parts = detail ? importCountParts(detail.counts) : null;
  const actionable = parts && detail ? parts.added + parts.updated + (detail.kind === 'members' ? 0 : parts.unchanged) : 0;
  // A past activity held for review is skipped by default, even when it's the only activity in the file.
  const canFinishSkipping = detail?.kind === 'past_activities' && !!parts && parts.review + parts.skipped > 0;
  const canReverse = detail?.status === 'committed' && !detail.purged;
  const reviewFilter = detail?.status === 'reversed' && (detail.counts.reversal?.kept ?? 0) > 0 ? 'kept' : undefined;
  const backTo = `/teams/${id}/roster/import`;

  return (
    <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
      <TeamTrail />
      <Stack spacing={2}>
      {unavailable && <Paper sx={{ p: { xs: 2, sm: 3 } }}><Typography variant="h5" component="h1" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <BackArrow to={backTo} label="Back to imports" />Import unavailable</Typography></Paper>}
      {error && <TeamError message={error} onReload={reload} />}
      {!detail && !error && !unavailable && <CircularProgress aria-label="Loading the import" />}
      {detail && parts && <>
        {/* ========== PAGE HEADER ========== */}
        <Box>
          <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere' }}>
            <BackArrow to={backTo} label="Back to imports" />Import
          </Typography>
          <Typography sx={{ overflowWrap: 'anywhere' }}>{detail.source_name}</Typography>
          {importHasSource(detail.kind) && <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              overflowWrap: 'anywhere'
            }}>Source: {detail.namespace}</Typography>}
        </Box>
        <ImportBatchFacts batch={detail} preferUtc={user?.prefer_utc} />
        {/* Past activities use the team's time zone, including for submitted months. */}
        {detail.kind === 'past_activities' && <Box>
          {detail.timezone && <Typography sx={{
            color: "text.secondary"
          }}>Dates and times are in {zoneName(detail.timezone)}.</Typography>}
          <Button href={PAST_ACTIVITIES_GUIDE} sx={{ minHeight: 44 }}>
            How to import past activities
          </Button>
        </Box>}
        {/* Submitted reports keep their figures when attendance changes. */}
        {draft && !!detail.submitted_months?.length && <Alert severity="info">
          This file has activities in a month whose report was already submitted: {detail.submitted_months.map(monthLabel).join(', ')}. The submitted figures stay the same.
        </Alert>}
        {notice && <Alert severity="success" onClose={() => setNotice('')}>{notice}</Alert>}
        {/* A radio plan import leaves drafts, which are adopted on the plans' own pages. */}
        {detail.kind === 'radio_plans' && detail.status === 'committed' && (detail.counts.created ?? 0) > 0 && <Alert severity="info"
          action={<Button color="inherit" component={RouterLink} to={`/teams/${id}/radio-plans`} sx={{ minHeight: 44 }}>Radio plans</Button>}>
          The imported plans are drafts until someone adopts them.
        </Alert>}

        {/* ========== STEPPER (a draft) ========== */}
        {draft && <Stepper nonLinear alternativeLabel activeStep={step} aria-label="Import steps">
          {STEPS.map((label, index) => <Step key={label}><StepButton disabled={busy} onClick={() => void go(index)}>{label}</StepButton></Step>)}
        </Stepper>}

        {/* ========== STEP 1: COLUMNS ========== */}
        {draft && step === 0 && <ColumnsStep detail={detail} columns={columns} dateFormat={dateFormat} updatePolicy={updatePolicy} disabled={busy}
          onColumns={setColumns} onDateFormat={setDateFormat} onUpdatePolicy={setUpdatePolicy} />}

        {/* ========== STEP 2: VALUES ========== */}
        {draft && step === 1 && <ValuesStep detail={detail} choices={choices} units={units} disabled={busy} onChoices={setChoices} />}

        {/* ========== STEP 3: REVIEW, OR THE ROWS OF A FINISHED IMPORT ========== */}
        {(!draft || step === REVIEW) && <ReviewStep key={detail.status} teamId={id} detail={detail} canDecide={Boolean(draft)} initialFilter={reviewFilter}
          onDecided={onDecided} onReload={reload} />}

        {/* ========== BUTTONS ========== */}
        {/* One right-aligned row: back out first, the main action last (DESIGN.md "Dialog Button Colors"). */}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, justifyContent: 'flex-end' }}>
          {draft && step > 0 && <Button variant="outlined" color="inherit" disabled={busy} onClick={() => void go(step - 1)} sx={{ minHeight: 44 }}>Back</Button>}
          {draft && <Button variant="outlined" color="error" disabled={busy} onClick={() => { setDialogError(''); setConfirm({ kind: 'delete' }); }} sx={{ minHeight: 44 }}>Delete draft</Button>}
          {draft && step < REVIEW && <Button variant="contained" color="primary" disabled={busy} onClick={() => void go(step + 1)}
            startIcon={busy ? <CircularProgress size={20} /> : undefined} sx={{ minHeight: 44 }}>Next</Button>}
          {draft && step === REVIEW && <Button variant="contained" color="primary" disabled={busy || (actionable === 0 && !canFinishSkipping)}
            onClick={() => { setDialogError(''); setConfirm({ kind: 'import' }); }} sx={{ minHeight: 44 }}>Import</Button>}
          {canReverse && <Button variant="contained" color="error" disabled={busy} onClick={() => { setDialogError(''); setConfirm({ kind: 'reverse' }); }} sx={{ minHeight: 44 }}>Reverse import</Button>}
        </Box>
        {draft && step === REVIEW && actionable === 0 && <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            textAlign: 'right'
          }}>
          No row will be added or updated yet.
        </Typography>}
        {detail.status === 'committed' && detail.purged && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          The original cells were removed, so this import can no longer be reversed.
        </Typography>}

        {/* ========== CONFIRMATIONS ========== */}
        {confirm?.kind === 'import' && <MemberDialog title="Import this file?" action="Import" busy={busy} error={dialogError} onReload={() => { setConfirm(null); reload(); }}
          onClose={() => setConfirm(null)} onSubmit={confirmed}>
          <Typography>{commitSummary(detail.counts, detail.kind)}</Typography>
          <Typography>
            {detail.kind === 'radio_plans' ? 'Each plan is saved as a draft. Members, nets and printed cards keep the adopted plan until someone adopts the draft.'
              : detail.kind === 'sweeps' ? 'This import records past tests only. It never completes a maintenance task.'
              : detail.kind === 'past_activities' ? 'Activities are saved as closed. To change existing details or attendance, open the activity.'
              : detail.kind === 'capabilities' ? 'Each new combination is added to its station.' : detail.mapping?.update_policy === 'update'
              ? 'Values that differ from what is on a record are replaced.'
              : 'A value already on a record is never changed.'}
          </Typography>
          {detail.kind === 'assets' && <Typography>Existing items keep their kit, holder, location, status and owner.</Typography>}
          {/* The shared list is the whole site's, so this part takes effect at once. */}
          {detail.kind === 'radio_plans' && <Typography>A channel missing from the site's shared frequency list is added to it now.</Typography>}
          {detail.kind === 'members' && <Typography>The import does not invite anyone, send email, link accounts or give permissions.</Typography>}
          {busy && <Typography aria-live="polite" sx={{
            color: "text.secondary"
          }}>Importing. Stay on this page until it finishes.</Typography>}
        </MemberDialog>}
        {confirm?.kind === 'reverse' && <MemberDialog title="Reverse this import?" action="Reverse" color="error" busy={busy} error={dialogError}
          onReload={() => { setConfirm(null); reload(); }} onClose={() => setConfirm(null)} onSubmit={confirmed}>
          <Typography>{detail?.kind === 'radio_plans'
            ? 'Drafts it made that nobody has changed or adopted are deleted, with any shared frequency it added that nothing else uses. The rest stay and are listed.'
            : detail?.kind === 'past_activities'
              ? 'This removes untouched activities and visits added by the import. Activities with later changes or linked records stay and are listed.'
            : 'Records it added that nobody has changed since are removed. Values it changed are put back unless someone changed them since; those stay and are listed.'}</Typography>
        </MemberDialog>}
        {confirm?.kind === 'delete' && <MemberDialog title="Delete this draft?" action="Delete draft" color="error" busy={busy} error={dialogError}
          onReload={() => { setConfirm(null); reload(); }} onClose={() => setConfirm(null)} onSubmit={confirmed}>
          <Typography>The file's rows are deleted. Nothing has been imported.</Typography>
        </MemberDialog>}
        {confirm?.kind === 'clear' && <MemberDialog title="Save these changes?" action="Save and clear" color="warning" busy={busy}
          onClose={() => setConfirm(null)} onSubmit={confirmed}>
          <Typography>Saving new columns or values clears the choices you made on the Review step: rows you skipped and matches you accepted.</Typography>
        </MemberDialog>}
      </>}
    </Stack></Container>
  );
}

// The result line after a commit: what happened, in the counts' own words.
function commitSummaryDone(counts: TeamImportCounts): string {
  const p = importCountParts(counts);
  const done = [p.added > 0 && `${p.added} added`, p.updated > 0 && `${p.updated} updated`, p.conflicts > 0 && `${p.conflicts} not imported`].filter(Boolean);
  return done.length ? `${done.join(', ')}.` : 'Nothing was added or updated.';
}
