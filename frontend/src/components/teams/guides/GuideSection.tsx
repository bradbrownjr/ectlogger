import { useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  Pagination,
  Paper,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import AdminFilterBar from '../../admin/AdminFilterBar';
import TitleLink from '../../shared/TitleLink';
import { stripedRows } from '../manage/ManagementControls';
import useLibraryDownload from '../library/useLibraryDownload';
import { teamLibraryApi, type TeamLibraryItem } from '../../../services/api';
import {
  conditions,
  guideApi,
  type Guide,
  type GuideList,
  type Problem,
  type PrintGuide,
  type Measurement,
} from '../../../services/teamGuides';
import { getErrorMessage } from '../../../utils/apiErrors';
import { localDate } from '../../../utils/teams';
import { itemStatusLabel, libraryDate } from '../../../utils/teamLibrary';
import { problemCount, reviewed, runtimeLine } from '../../../utils/teamGuides';
import { exportToPdf } from '../../../utils/pdfExport';
import GuidePaper from './GuidePaper';

type DialogState =
  | { kind: 'Write a guide' }
  | { kind: 'Link a guide'; choices: TeamLibraryItem[] }
  | { kind: 'Runtime' | 'Unlink' | 'Report a problem' | 'Mark reviewed'; guide: Guide }
  | { kind: 'Problems'; guide: Guide; reports: Problem[] }
  | { kind: 'Resolve'; guide: Guide; report: Problem };

// ========== KIT GUIDE DIRECTORY ==========
export default function GuideSection({ team, kit }: { team: number; kit: number }) {
  const api = guideApi(team, kit);
  const navigate = useNavigate();
  const files = useLibraryDownload(team);
  const [list, setList] = useState<GuideList>();
  const [generation, reload] = useState(0);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<DialogState>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState<PrintGuide>();
  const report = useRef<HTMLDivElement>(null);
  const path = (id: number) => '/teams/' + team + '/library/' + id;
  useEffect(() => {
    let active = true;
    guideApi(team, kit)
      .list()
      .then(({ data }) => {
        if (active) setList(data);
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err, 'Could not load operating guides.'));
      });
    return () => {
      active = false;
    };
  }, [team, kit, generation]);
  const close = () => {
    setDialog(undefined);
    setError('');
  };
  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError('');
    files.clearError();
    try {
      await work();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not complete the guide request.'));
    } finally {
      setBusy(false);
    }
  };
  if (!list) return error ? <Alert severity="error">{error}</Alert> : null;
  if (!list.items.length && !list.actions.link && !list.actions.write) return null;
  const rows = list.items.filter((g) =>
    [g.item.title, ...g.reasons, runtimeLine(g)].join(' ').toLowerCase().includes(query.trim().toLowerCase()),
  );
  const link = () =>
    run(async () => {
      const { data } = await teamLibraryApi.list(team);
      const linked = new Set(list.items.map((g) => g.item.id));
      setDialog({
        kind: 'Link a guide',
        choices: data.items.filter((i) => ['file', 'page'].includes(i.kind) && !linked.has(i.id)),
      });
    });
  const print = (guide: Guide) =>
    run(async () => {
      const { data } = await api.print(guide);
      try {
        flushSync(() => setPrinting(data));
        const element = report.current?.firstElementChild;
        if (element instanceof HTMLElement)
          await exportToPdf(element, { filename: 'kit-guide', pageFooter: data.kit_name });
      } finally {
        setPrinting(undefined);
      }
    });
  const submit = (form: FormData) =>
    run(async () => {
      if (!dialog) return;
      const value = (name: string) => String(form.get(name) ?? '').trim();
      switch (dialog.kind) {
        case 'Link a guide':
          await api.link(Number(value('item')));
          break;
        case 'Write a guide': {
          const { data } = await api.write(value('title'));
          navigate(path(data.item_id));
          return;
        }
        case 'Runtime': {
          const measurement: Measurement = {};
          if (value('hours')) measurement.hours = Number(value('hours'));
          if (value('date')) measurement.measured_on = value('date');
          for (const key of Object.keys(conditions) as (keyof typeof conditions)[])
            if (value(key)) measurement[key] = value(key);
          await api.runtime(dialog.guide, measurement);
          break;
        }
        case 'Mark reviewed':
          await api.review(dialog.guide);
          break;
        case 'Unlink':
          await api.unlink(dialog.guide);
          break;
        case 'Report a problem':
          await api.report(dialog.guide, value('note'));
          break;
        case 'Resolve':
          await api.resolve(dialog.guide, dialog.report.id, value('note'));
          break;
        case 'Problems':
          return;
      }
      close();
      setPage(1);
      setQuery('');
      reload((n) => n + 1);
    });
  return (
    <Paper
      component="section"
      sx={{ p: { xs: 2, sm: 3 }, overflowWrap: 'anywhere', '& .MuiButton-root': { minHeight: 44 } }}
    >
      <Stack
        direction="row"
        sx={{
          flexWrap: "wrap",
          alignItems: "center",
          gap: 1,
          mb: 1
        }}>
        <Typography variant="h6" sx={{
          mr: "auto"
        }}>
          Operating guides
        </Typography>
        {/* Creation and linking have separate permissions. The two wrap together on a phone. */}
        <Box
          sx={{
            display: "flex",
            gap: 1
          }}>
          {list.actions.link && (
            <Button disabled={busy} onClick={link}>
              Link a guide
            </Button>
          )}
          {list.actions.write && <Button onClick={() => setDialog({ kind: 'Write a guide' })}>Write a guide</Button>}
        </Box>
      </Stack>
      {!dialog && (error || files.error) && <Alert severity="error">{error || files.error}</Alert>}
      {list.items.length > 0 && (
        <AdminFilterBar
          value={query}
          onChange={(v) => {
            setQuery(v);
            setPage(1);
          }}
          placeholder="Search operating guides…"
        />
      )}
      {!rows.length && (
        <Typography sx={{
          color: "text.secondary"
        }}>{query ? 'No matching guides.' : 'No operating guides yet.'}</Typography>
      )}
      <Stack component="ul" sx={stripedRows}>
        {rows.slice((page - 1) * 10, page * 10).map((g) => (
          <Stack key={g.id} component="li" spacing={0.5}>
            <Stack
              direction="row"
              sx={{
                flexWrap: "wrap",
                alignItems: "center",
                gap: 1
              }}>
              {/* The title does what Open does: a page is a link, a file downloads. */}
              <Typography
                sx={{
                  fontWeight: 600,
                  mr: "auto"
                }}>
                <TitleLink
                  to={g.actions.open && g.item.kind === 'page' ? path(g.item.id) : undefined}
                  onClick={g.actions.open && g.item.kind !== 'page' && g.item.file
                    ? () => files.download(g.item.id, g.item.file!) : undefined}
                >
                  {g.item.title}
                </TitleLink>
              </Typography>
              <Chip size="small" label={itemStatusLabel(g.item, () => undefined) ?? 'Adopted'} />
            </Stack>
            <Typography variant="body2">{reviewed(g)}</Typography>
            {/* The server computes all outstanding reasons, including manifest changes. */}
            {g.needs_review && (
              <Typography variant="body2" sx={{
                color: "warning.main"
              }}>
                Needs review{g.reasons.filter((r) => r !== reviewed(g)).map((reason) => ' · ' + reason)}
              </Typography>
            )}
            <Typography variant="body2">{runtimeLine(g)}</Typography>
            {/* Warning words are present only for staff. */}
            {!!g.possible_secrets?.length && (
              <Alert severity="warning">
                Check for private details before sharing. Possible credentials: {g.possible_secrets.join(', ')}
              </Alert>
            )}
            <Stack
              direction="row"
              sx={{
                flexWrap: "wrap",
                alignItems: "center"
              }}>
              {g.actions.list_reports ? (
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(async () => setDialog({ kind: 'Problems', guide: g, reports: (await api.reports(g)).data }))
                  }
                >
                  {problemCount(g.open_report_count)}
                </Button>
              ) : (
                <Typography>{problemCount(g.open_report_count)}</Typography>
              )}
              {g.actions.open &&
                (g.item.kind === 'page' ? (
                  <Button component={RouterLink} to={path(g.item.id)}>
                    Open
                  </Button>
                ) : (
                  <Button
                    disabled={!g.item.file || files.busyId !== null}
                    onClick={() => g.item.file && files.download(g.item.id, g.item.file)}
                  >
                    Open
                  </Button>
                ))}
              {g.actions.print && (
                <Button disabled={busy} onClick={() => print(g)}>
                  Print
                </Button>
              )}
              {g.actions.report && (
                <Button onClick={() => setDialog({ kind: 'Report a problem', guide: g })}>Report a problem</Button>
              )}
            </Stack>
            {/* Staff actions remain visible regardless of review status. */}
            <Stack direction="row" sx={{
              flexWrap: "wrap"
            }}>
              {g.actions.review && (
                <Button onClick={() => setDialog({ kind: 'Mark reviewed', guide: g })}>Mark reviewed</Button>
              )}
              {g.actions.runtime && <Button onClick={() => setDialog({ kind: 'Runtime', guide: g })}>Runtime</Button>}
              {g.actions.unlink && (
                <Button color="error" onClick={() => setDialog({ kind: 'Unlink', guide: g })}>
                  Unlink
                </Button>
              )}
            </Stack>
          </Stack>
        ))}
      </Stack>
      {rows.length > 10 && (
        <Pagination size="small" count={Math.ceil(rows.length / 10)} page={page} onChange={(_, n) => setPage(n)} />
      )}
      {/* ========== GUIDE ACTIONS ========== */}
      {dialog && (
        <Dialog
          open
          fullWidth
          onClose={busy ? undefined : close}
          slotProps={{
            paper: {
              component: 'form',
              onSubmit: (e: React.FormEvent<HTMLElement>) => {
                e.preventDefault();
                void submit(new FormData(e.currentTarget as HTMLFormElement));
              },
            }
          }}
        >
          <DialogTitle>{dialog.kind}</DialogTitle>
          <DialogContent dividers>
            <Stack
              spacing={2}
              sx={{
                mt: 1,
                overflowWrap: 'anywhere'
              }}>
              {'guide' in dialog && <Typography>{dialog.guide.item.title}</Typography>}
              {dialog.kind === 'Write a guide' && (
                <TextField
                  required
                  name="title"
                  label="Guide title"
                  helperText="Creates a draft in the team library."
                />
              )}
              {dialog.kind === 'Link a guide' &&
                (dialog.choices.length ? (
                  <TextField select required name="item" label="Library page or file" defaultValue="">
                    {dialog.choices.map((i) => (
                      <MenuItem key={i.id} value={i.id} sx={{ whiteSpace: 'normal' }}>
                        {i.title} · {i.kind === 'file' ? 'File' : 'Page'}
                      </MenuItem>
                    ))}
                  </TextField>
                ) : (
                  <Typography>No other pages or files to link.</Typography>
                ))}
              {dialog.kind === 'Unlink' && (
                <Typography>Remove this guide from the kit? The library keeps the document.</Typography>
              )}
              {dialog.kind === 'Mark reviewed' && (
                <Typography>Have you checked the guide against the kit’s contents?</Typography>
              )}
              {dialog.kind === 'Runtime' && (
                <>
                  <TextField
                    type="number"
                    name="hours"
                    label="Measured runtime (hours)"
                    defaultValue={dialog.guide.runtime.hours}
                    slotProps={{
                      htmlInput: { min: 0, step: 'any' }
                    }}
                  />
                  <TextField
                    type="date"
                    name="date"
                    label="Date measured"
                    defaultValue={dialog.guide.runtime.measured_on ?? localDate()}
                    slotProps={{
                      inputLabel: { shrink: true }
                    }}
                  />
                  {(Object.keys(conditions) as (keyof typeof conditions)[]).map((k) => (
                    <TextField key={k} label={conditions[k]} name={k} defaultValue={dialog.guide.runtime[k]} />
                  ))}
                </>
              )}
              {/* Read all reports in one request only when the count is opened. */}
              {dialog.kind === 'Problems' &&
                (!dialog.reports.length ? (
                  <Typography>No problems reported.</Typography>
                ) : (
                  <Stack component="ul" sx={stripedRows}>
                    {dialog.reports.map((r) => (
                      <Stack key={r.id} component="li">
                        <Typography variant="body2">{libraryDate(r.reported_at)}</Typography>
                        <Typography sx={{ whiteSpace: 'pre-wrap' }}>{r.problem}</Typography>
                        {r.resolved_at && (
                          <Typography>
                            Resolved {libraryDate(r.resolved_at)} · {r.resolution}
                          </Typography>
                        )}
                        {dialog.guide.actions.resolve && r.actions.resolve && (
                          <Button onClick={() => setDialog({ kind: 'Resolve', guide: dialog.guide, report: r })}>
                            Resolve
                          </Button>
                        )}
                      </Stack>
                    ))}
                  </Stack>
                ))}
              {dialog.kind === 'Resolve' && <Typography>{dialog.report.problem}</Typography>}
              {(dialog.kind === 'Report a problem' || dialog.kind === 'Resolve') && (
                <TextField
                  multiline
                  required
                  minRows={3}
                  name="note"
                  label={dialog.kind === 'Resolve' ? 'Resolution' : 'Problem'}
                />
              )}
              {error && <Alert severity="error">{error}</Alert>}
            </Stack>
          </DialogContent>
          <DialogActions sx={{ '& button': { minHeight: 44 } }}>
            <Button disabled={busy} onClick={close}>
              {dialog.kind === 'Problems' ? 'Close' : 'Cancel'}
            </Button>
            {dialog.kind !== 'Problems' && (
              <Button
                type="submit"
                variant="contained"
                disabled={busy || (dialog.kind === 'Link a guide' && !dialog.choices.length)}
              >
                {dialog.kind === 'Runtime' ? 'Save' : dialog.kind}
              </Button>
            )}
          </DialogActions>
        </Dialog>
      )}
      {/* Off-screen report uses the same light Letter exporter as the work list. */}
      {printing && (
        <Box ref={report} aria-hidden sx={{ position: 'absolute', left: -10000, width: 800 }}>
          <GuidePaper guide={printing} />
        </Box>
      )}
    </Paper>
  );
}
