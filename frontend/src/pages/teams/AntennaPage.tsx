import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Alert,
  Button,
  CircularProgress,
  Container,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Pagination,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { teamAssetApi, type TeamAssetList } from '../../services/api';
import {
  antennaApi,
  type Antenna,
  type Comparison,
  type Edition,
  type Setup,
  type Sweep,
} from '../../services/teamSweeps';
import { libraryDate } from '../../utils/teamLibrary';
import { getErrorMessage } from '../../utils/apiErrors';
import { compareSweeps } from '../../utils/teamSweeps';
import FoldingFormSection from '../../components/forms/FoldingFormSection';
import BackArrow from '../../components/teams/BackArrow';
import TeamTrail from '../../components/teams/TeamTrail';
import TitleLink from '../../components/shared/TitleLink';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { Needed, ResultChip, SetupDialog } from '../../components/teams/sweeps/AntennaSection';
import SweepForm from '../../components/teams/sweeps/SweepForm';
import Evidence, { heading } from '../../components/teams/sweeps/Evidence';

type View = { system: Antenna; register: TeamAssetList; versions: Edition[]; rows: Sweep[] };
type Modal =
  | { kind: 'edit' | 'archive' }
  | { kind: 'record'; original?: Sweep }
  | { kind: 'review'; row: Sweep }
  | { kind: 'details'; row: Sweep; comparison?: Comparison };

function Parts({ team, setup }: { team: number; setup: Partial<Setup> }) {
  return (
    <Stack spacing={0.5}>
      <Typography>
        {/* Only setup readers, who are teammates, are sent the parts. */}
        {setup.components?.map((c, i) => (
          <span key={c.id}>
            {i ? ' · ' : ''}
            <TitleLink to={`/teams/${team}/equipment/${c.id}`}>{c.name}</TitleLink>
            {[c.make, c.model].filter(Boolean).map((part) => ' ' + part)}
          </span>
        ))}
      </Typography>
      <Typography variant="body2">
        {[setup.location_name || setup.place, setup.installation].filter(Boolean).join(' · ')}
      </Typography>
    </Stack>
  );
}

export default function AntennaPage() {
  const { teamId, systemId } = useParams();
  return <SystemPage key={teamId + '/' + systemId} team={Number(teamId)} id={Number(systemId)} />;
}

// ========== SYSTEM AND SETUP HISTORY ==========
function SystemPage({ team, id }: { team: number; id: number }) {
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState(false);
  const [revision, setRevision] = useState(0);
  const [view, setView] = useState<View>();
  const [modal, setModal] = useState<Modal>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [note, setNote] = useState('');
  const api = antennaApi(team);
  const close = () => {
    setModal(undefined);
    setNote('');
    setError('');
  };
  const saved = () => {
    close();
    setPage(1);
    setQuery('');
    setRevision((n) => n + 1);
  };
  useEffect(() => {
    let active = true;
    async function load() {
      const service = antennaApi(team);
      const { data: system } = await service.get(id);
      const [register, versions, rows] = await Promise.all([
        teamAssetApi.list(team).then((r) => r.data),
        system.actions.versions ? service.versions(id).then((r) => r.data) : [],
        system.actions.list_sweeps ? service.sweeps(id).then((r) => r.data.items) : [],
      ]);
      if (active) setView({ system, register, versions, rows });
    }
    load().catch((err) => {
      if (active) setError(getErrorMessage(err, 'Could not load the antenna system.'));
    });
    return () => {
      active = false;
    };
  }, [team, id, revision]);
  if (!view)
    return error ? <Alert severity="error">{error}</Alert> : <CircularProgress aria-label="Loading antenna system" />;
  const { system, register, versions, rows } = view;
  const back = '/teams/' + team + '/equipment' + (system.kit_id ? '/' + system.kit_id : '');
  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try {
      await work();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not complete the request.'));
    } finally {
      setBusy(false);
    }
  };
  const compare = (row: Sweep, partner?: number) =>
    run(async () => {
      const { data } = await compareSweeps((choice) => api.compare(id, row.id, choice), rows, row.id, partner);
      setModal({ kind: 'details', row: data.left, comparison: data });
    });
  const filtered = rows.filter((r) =>
    [heading(r), r.operator_label, r.instrument, r.result, r.review, r.summary]
      .join(' ')
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <Container maxWidth="lg" sx={{ py: 3, overflowWrap: 'anywhere', '& .MuiButton-root': { minHeight: 44 } }}>
      <TeamTrail />
      <Stack spacing={2}>
        <Stack
          direction="row"
          sx={{
            alignItems: "center",
            gap: 1
          }}>
          <BackArrow to={back} label={system.kit_id ? 'Back to the kit' : 'Back to the equipment list'} />
          <Typography variant="h5" component="h1">
            {system.name}
          </Typography>
        </Stack>
        {error && <Alert severity="error">{error}</Alert>}
        {/* Summary readers can see the latest result without the private setup. */}
        {!system.actions.read_setup && system.latest_result && (
          <Stack direction="row" sx={{
            gap: 1
          }}>
            <Typography>{libraryDate(system.latest_sweep_date)}</Typography>
            <ResultChip value={system.latest_result} />
          </Stack>
        )}
        {system.actions.read_setup && (
          <Paper component="section" sx={{ p: 2 }}>
            <Stack spacing={1}>
              <Stack
                direction="row"
                sx={{
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: 1
                }}>
                <Typography variant="h6" sx={{
                  mr: "auto"
                }}>
                  Setup version {system.setup_version}
                </Typography>
                {system.actions.edit && <Button onClick={() => setModal({ kind: 'edit' })}>Edit</Button>}
                {system.actions.archive && (
                  <Button color="error" onClick={() => setModal({ kind: 'archive' })}>
                    Archive
                  </Button>
                )}
              </Stack>
              {system.kit_name && (
                <Typography sx={{
                  color: "text.secondary"
                }}>
                  <TitleLink to={system.kit_id ? `/teams/${team}/equipment/${system.kit_id}` : undefined}>{system.kit_name}</TitleLink>
                </Typography>
              )}
              <Parts team={team} setup={system} />
              {system.notes && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{system.notes}</Typography>}
              {system.actions.versions && (
                <FoldingFormSection
                  id="setup-versions"
                  title="Setup versions"
                  optionCount={versions.length}
                  summary={'(' + versions.length + ')'}
                  chips={[]}
                  showLabel="Show"
                  expanded={expanded}
                  onExpandedChange={setExpanded}
                >
                  <Stack component="ul" sx={stripedRows}>
                    {versions.map((v) => (
                      <Stack component="li" key={v.id}>
                        <Typography sx={{
                          fontWeight: 600
                        }}>
                          Version {v.number} · {libraryDate(v.changed_at)}
                        </Typography>
                        <Parts team={team} setup={v} />
                      </Stack>
                    ))}
                  </Stack>
                </FoldingFormSection>
              )}
            </Stack>
          </Paper>
        )}
        <Needed system={system} />
        {/* ========== SWEEPS AND CORRECTIONS ========== */}
        {system.actions.list_sweeps && (
          <Paper component="section" sx={{ p: 2 }}>
            <Stack
              direction="row"
              sx={{
                alignItems: "center",
                flexWrap: "wrap",
                gap: 1,
                mb: 1
              }}>
              <Typography variant="h6" sx={{
                mr: "auto"
              }}>
                Sweeps
              </Typography>
              {system.actions.record_sweep && (
                <Button variant="contained" onClick={() => setModal({ kind: 'record' })}>
                  Record sweep
                </Button>
              )}
            </Stack>
            {rows.length > 0 && (
              <AdminFilterBar
                value={query}
                onChange={(v) => {
                  setQuery(v);
                  setPage(1);
                }}
                placeholder="Search sweeps…"
              />
            )}
            {!filtered.length && <Typography>{query ? 'No matching sweeps.' : 'No sweeps to show.'}</Typography>}
            <Stack component="ul" sx={stripedRows}>
              {filtered.slice((page - 1) * 10, page * 10).map((r) => (
                <Stack component="li" key={r.id}>
                  <Stack
                    direction="row"
                    sx={{
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: 1,
                      mt: 1
                    }}>
                    <Typography
                      sx={{
                        fontWeight: 600,
                        mr: "auto"
                      }}>
                      {/* The name does what Details does. */}
                      <TitleLink onClick={r.actions.read ? () => setModal({ kind: 'details', row: r }) : undefined}>{heading(r)}</TitleLink>
                    </Typography>
                    <ResultChip value={r.result} />
                  </Stack>
                  <Typography variant="body2">
                    {[
                      r.operator_label,
                      r.instrument,
                      r.review === 'reviewed' ? 'Reviewed' : 'Reported',
                      r.corrects_id ? 'Corrects #' + r.corrects_id : null,
                      r.superseded ? 'Superseded' : null,
                      r.record_id ? 'Maintenance record #' + r.record_id : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </Typography>
                  <Stack
                    direction="row"
                    sx={{
                      flexWrap: "wrap",
                      justifyContent: "flex-end"
                    }}>
                    {r.actions.read && <Button onClick={() => setModal({ kind: 'details', row: r })}>Details</Button>}
                    {r.actions.review && <Button onClick={() => setModal({ kind: 'review', row: r })}>Review</Button>}
                    {r.actions.correct && (
                      <Button onClick={() => setModal({ kind: 'record', original: r })}>Correct</Button>
                    )}
                    {r.actions.compare && (
                      <Button disabled={busy} onClick={() => compare(r)}>
                        Compare
                      </Button>
                    )}
                  </Stack>
                </Stack>
              ))}
            </Stack>
            {filtered.length > 10 && (
              <Pagination
                size="small"
                count={Math.ceil(filtered.length / 10)}
                page={page}
                onChange={(_, n) => setPage(n)}
              />
            )}
          </Paper>
        )}
      </Stack>
      {/* ========== ACTIONS ========== */}
      {modal?.kind === 'edit' && (
        <SetupDialog team={team} system={system} register={register} close={close} saved={saved} />
      )}
      {modal?.kind === 'record' && (
        <SweepForm
          team={team}
          system={system}
          register={register}
          original={modal.original}
          close={close}
          saved={saved}
        />
      )}
      {modal?.kind === 'details' && (
        <Evidence
          team={team}
          id={id}
          row={modal.row}
          comparison={modal.comparison}
          options={rows}
          choose={(partner) => compare(modal.row, partner)}
          close={close}
          saved={saved}
        />
      )}
      {(modal?.kind === 'archive' || modal?.kind === 'review') && (
        <Dialog open fullWidth onClose={busy ? undefined : close}>
          <DialogTitle>{modal.kind === 'archive' ? 'Archive this antenna system?' : 'Review sweep'}</DialogTitle>
          <DialogContent>
            {modal.kind === 'review' ? (
              <>
                <Typography>{heading(modal.row)}</Typography>
                <TextField
                  autoFocus
                  fullWidth
                  required
                  multiline
                  margin="normal"
                  label="Outcome note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </>
            ) : (
              system.name
            )}
            {error && <Alert severity="error">{error}</Alert>}
          </DialogContent>
          <DialogActions>
            <Button disabled={busy} onClick={close}>
              Cancel
            </Button>
            {modal.kind === 'review' ? (
              <Button
                disabled={busy || !note.trim()}
                onClick={() =>
                  run(async () => {
                    await api.review(id, modal.row.id, note);
                    saved();
                  })
                }
              >
                Mark reviewed
              </Button>
            ) : (
              <Button
                disabled={busy}
                color="error"
                onClick={() =>
                  run(async () => {
                    await api.archive(system);
                    navigate(back);
                  })
                }
              >
                Archive
              </Button>
            )}
          </DialogActions>
        </Dialog>
      )}
    </Container>
  );
}
