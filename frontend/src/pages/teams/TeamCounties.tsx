import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { Alert, Box, Button, Chip, CircularProgress, Collapse, Container, Fab, Paper, Stack, Tooltip, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import FileDownloadIcon from '@mui/icons-material/FileDownload';
import AdminFilterBar from '../../components/admin/AdminFilterBar';
import ReportFooter from '../../components/report/ReportFooter';
import ReportPaper from '../../components/report/ReportPaper';
import BackArrow from '../../components/teams/BackArrow';
import CountyPostOffices from '../../components/teams/counties/CountyPostOffices';
import CountyDialog from '../../components/teams/counties/CountyDialog';
import CountySheetView from '../../components/teams/counties/CountySheetView';
import { stripedRows } from '../../components/teams/manage/ManagementControls';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { countySheetApi, teamApi, type SectionCountyRow, type SectionDirectory, type TeamDetail, type TeamSectionLinkResponse } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { confirmedDay, countyMatches, ecText, missingText } from '../../utils/countySheets';
import { usePageName } from '../../utils/pageTitle';
import { exportElementToPdf } from '../../utils/pdfExport';
import { blobErrorMessage, saveBlob } from '../../utils/teamExport';
import { todayInput } from '../../utils/teamOwnership';

const PRINT_ID = 'county-sheet-print';
type Dialog = { row?: SectionCountyRow };

// ---------- One county: a line, and its sheet when opened ----------
function County({ row, onEdit, onPrint, printing, linked }: {
  row: SectionCountyRow; onEdit?: () => void; onPrint: () => void; printing: boolean; linked: boolean;
}) {
  const [open, setOpen] = useState(linked);
  const element = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (linked) element.current?.scrollIntoView({ block: 'start' });
  }, [linked]);
  const missing = missingText(row);
  return (
    <Box component="li" ref={element} sx={{ py: 0.75, scrollMarginTop: 120 }}>
      <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1 }}>
        <Stack spacing={0.25} sx={{ flex: '1 1 auto', minWidth: 0, overflowWrap: 'anywhere' }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
            <Typography variant="h6" component="h2" sx={{ fontSize: '1rem', lineHeight: 1.3 }}>{row.name}</Typography>
            {row.source === 'section' && <Chip size="small" label="Kept by the section" />}
            {row.vacant && <Chip size="small" color="warning" variant="outlined" label="Vacant" />}
          </Box>
          <Typography variant="body2">{ecText(row)}</Typography>
          {missing && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{missing}</Typography>}
          {row.source !== 'not_shared' && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            {row.confirmed_at ? `Confirmed ${confirmedDay(row.confirmed_at)}` : 'Not confirmed yet'}{row.missing.includes('confirmed') && row.confirmed_at ? ', over a year ago' : ''}
          </Typography>}
        </Stack>
        <Button size="small" sx={{ minHeight: 44, flexShrink: 0 }} aria-expanded={open} aria-label={`Sheet for ${row.name}`}
          endIcon={open ? <ExpandLessIcon /> : <ExpandMoreIcon />} onClick={() => setOpen(!open)}>Sheet</Button>
      </Box>
      <Collapse in={open} unmountOnExit>
        <Box sx={{ mt: 1, pl: { xs: 1, sm: 2 }, borderLeft: 2, borderColor: 'divider' }}>
          <CountySheetView row={row} />
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, pt: 1 }}>
            {/* The section's administrators and whole-team roster managers. */}
            {onEdit && <Button size="small" variant="outlined" sx={{ minHeight: 44 }} onClick={onEdit}>Edit</Button>}
            {row.source !== 'not_shared' && <Button size="small" variant="outlined" sx={{ minHeight: 44 }} disabled={printing} onClick={onPrint}>Download PDF</Button>}
          </Box>
        </Box>
      </Collapse>
    </Box>
  );
}

// ========== A SECTION'S COUNTIES ==========
// One row per county: its linked team's sheet, or what the section wrote down
// (backend app/teams/county_sheets.py). Section leadership only.
function CountiesPage({ sectionId }: { sectionId: number }) {
  const { hasBar, readTeam } = useTeamWorkspace();
  const [params] = useSearchParams();
  const target = params.get('county');
  const [section, setSection] = useState<TeamDetail>();
  usePageName(section?.name);
  const [data, setData] = useState<SectionDirectory>();
  const [links, setLinks] = useState<TeamSectionLinkResponse[]>([]);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [dialog, setDialog] = useState<Dialog>();
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState<SectionCountyRow>();

  const load = useCallback(() => {
    countySheetApi.counties(sectionId).then((response) => { setData(response.data); setError(''); })
      .catch((err) => setError(axios.isAxiosError(err) && [403, 404].includes(err.response?.status ?? 0)
        ? "Only this section's leaders can see its counties." : getErrorMessage(err, 'Could not load the counties.')));
  }, [sectionId]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    let active = true;
    readTeam().then((response) => { if (active) setSection(response.data); }).catch(() => undefined);
    teamApi.sectionLinks(sectionId).then((response) => { if (active) setLinks(response.data); }).catch(() => undefined);
    return () => { active = false; };
  }, [readTeam, sectionId]);

  const all = useMemo(() => data?.counties ?? [], [data]);
  const shown = useMemo(() => all.filter((row) => countyMatches(row, query)), [all, query]);

  const download = async () => {
    setBusy(true); setError('');
    try { saveBlob((await countySheetApi.workbook(sectionId)).data, `counties-${todayInput()}.xlsx`); } catch (err) {
      setError(await blobErrorMessage(err, 'Could not make the spreadsheet.'));
    } finally { setBusy(false); }
  };
  // The sheet is drawn off screen for the capture, so the page never turns white in dark mode.
  const print = async (row: SectionCountyRow) => {
    setPrinting(row); setError('');
    try {
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      await exportElementToPdf(PRINT_ID, { filename: `county-sheet-${row.name.replace(/[^A-Za-z0-9]+/g, '-').toLowerCase()}`, addTimestamp: false });
    } catch (err) { setError(getErrorMessage(err, 'Could not make the PDF.')); } finally { setPrinting(undefined); }
  };

  return (
    <Stack spacing={2}>
      {/* ========== PAGE HEADER ========== */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="h4" component="h1" sx={{ typography: { xs: 'h5', sm: 'h4' }, display: 'flex', alignItems: 'center', gap: 1, overflowWrap: 'anywhere', minWidth: 0 }}>
          {!hasBar && <BackArrow to={`/teams/${sectionId}`} label={section ? `Back to ${section.name}` : 'Back to the section'} />}
          Counties
          {!hasBar && section && <Typography
            component="span"
            variant="subtitle1"
            sx={{
              color: "text.secondary",
              minWidth: 0
            }}>{section.name}</Typography>}
        </Typography>
        {all.length > 0 && <Button color="inherit" startIcon={<FileDownloadIcon />} disabled={busy} sx={{ minHeight: 44 }} onClick={() => void download()}>Spreadsheet</Button>}
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {!data && !error && <CircularProgress aria-label="Loading the counties" />}
      {data && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        A linked team keeps its own county&apos;s sheet. For a county with no team here, the section keeps it.
      </Typography>}

      {/* ========== EVERY COUNTY ========== */}
      {data && <Paper component="section" aria-label="Counties" sx={{ p: { xs: 2, sm: 3 } }}>
        {all.length === 0 && <Typography sx={{
          color: "text.secondary"
        }}>No counties listed. Teams that link to this section are added here by themselves.</Typography>}
        {all.length > 0 && <>
          <AdminFilterBar value={query} onChange={setQuery} placeholder="Search counties, people and nets…" />
          {shown.length === 0 ? <Typography sx={{
            color: "text.secondary"
          }}>Nothing matches.</Typography>
            : <Stack component="ul" spacing={0.5} sx={stripedRows}>
              {shown.map((row) => {
                const key = row.id === null ? `team-${row.team_id}` : `county-${row.id}`;
                const linked = target === key;
                return <County key={`${key}:${linked}`} row={row} linked={linked} printing={Boolean(printing)} onPrint={() => void print(row)}
                  onEdit={data.may_edit ? () => setDialog({ row }) : undefined} />;
              })}
            </Stack>}
        </>}
      </Paper>}

      <CountyPostOffices rows={all} />

      {/* ========== FLOATING ACTION BUTTON: add a county ========== */}
      {data?.may_edit && <Tooltip title="Add a county"><Fab color="primary" aria-label="Add a county" sx={{ position: 'fixed', bottom: 16, right: 16 }}
        onClick={() => setDialog({})}><AddIcon /></Fab></Tooltip>}
      {dialog && <CountyDialog sectionId={sectionId} row={dialog.row} rows={all} links={links} onClose={() => setDialog(undefined)}
        onSaved={(directory) => { if (directory) setData(directory); else load(); }} />}

      {/* ========== THE PRINTED SHEET, off screen ========== */}
      {printing && <Box aria-hidden sx={{ position: 'absolute', left: -10000, top: 0, width: 800 }}>
        <ReportPaper id={PRINT_ID}>
          <Typography variant="h5" component="p">{printing.name}</Typography>
          <Typography
            sx={{
              color: "text.secondary",
              mb: 2
            }}>{['County information sheet', printing.team_name !== printing.name && printing.team_name, section?.name].filter(Boolean).join(', ')}</Typography>
          <CountySheetView row={printing} printing />
          <ReportFooter generatedAt={new Date().toLocaleString()} credit="Made with ECTLogger" />
        </ReportPaper>
      </Box>}
    </Stack>
  );
}

export default function TeamCounties() {
  const { teamId } = useParams();
  const { user, adminModeOpen } = useAuth();
  const id = Number(teamId);
  if (!Number.isSafeInteger(id) || id < 1) return <Container maxWidth="lg" sx={{ mt: 4 }}><Alert severity="info">Team unavailable.</Alert></Container>;
  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12 }}>
    {/* Sign-in and admin mode change what the server sends, so the page starts over when either does. */}
    <CountiesPage key={`${id}-${user?.id}-${adminModeOpen}`} sectionId={id} />
  </Container>;
}
