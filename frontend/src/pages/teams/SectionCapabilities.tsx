import { useState, type ReactNode } from 'react';
import { Link as RouterLink, useParams, useSearchParams } from 'react-router-dom';
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, CircularProgress, Container,
  Dialog, DialogActions, DialogContent, DialogTitle, Link, Paper, Stack, Tab, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, Tabs, Typography,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ReportFooter from '../../components/report/ReportFooter';
import ReportMasthead from '../../components/report/ReportMasthead';
import ReportPaper from '../../components/report/ReportPaper';
import ReportSectionTitle from '../../components/report/ReportSectionTitle';
import CapabilitySearchForm, { CapabilitySwitches } from '../../components/teams/CapabilitySearchForm';
import ReportHeader from '../../components/teams/report/ReportHeader';
import { table } from '../../components/teams/report/reportPrint';
import { useMonthReport } from '../../components/teams/report/useMonthReport';
import { useTeamWorkspace } from '../../components/teams/teamWorkspaceContext';
import { useAuth } from '../../contexts/AuthContext';
import { sectionCapabilitiesApi, type CapabilityCell, type CapabilityCounty, type CapabilityEoc,
  type SectionCapabilities as CapabilityData } from '../../services/sectionCapabilities';
import { recordDate } from '../../utils/dateUtils';
import { frozenCellTint, frozenTableProps, frozenTableSx } from '../../utils/frozenTable';
import {
  capabilityCountyKey, cellWord, eocPower, eocStatus, LINE_STATUS, memberDetail, noneText, readCapabilitySearch,
} from '../../utils/sectionCapabilities';
import { siteLineTested, siteLineText } from '../../utils/siteRadio';
import { teamViewKey } from '../../utils/teams';

const PRINT_ID = 'section-capabilities-print';
const REFUSED = "Only this section's leaders can see its capabilities.";
const activeMembers = (county: CapabilityCounty) => county.active_members === null ? '' : `${county.active_members} active members`;
const eocSummary = (eocs: CapabilityEoc[] | null, tested: boolean) => eocs === null ? 'Not shared' : !eocs.length ? noneText(tested) : '';
// Each line gives its own result, so the EOC has a status of its own only when there are no lines.
const eocText = (eoc: CapabilityEoc, tested: boolean) =>
  [eoc.name, !eoc.lines.length && eocStatus(eoc.status, tested), eocPower(eoc.backup_power)].filter(Boolean).join(' · ');
// "Worked Dec 5, 2026" already says it was tested. Only an unclear match needs a word more.
const lineText = (line: CapabilityEoc['lines'][number]) =>
  [siteLineText(line), line.status === 'not_sure' && LINE_STATUS.not_sure, siteLineTested(line)].filter(Boolean).join(' · ');
// A tested capability stands out, and one with nothing to show steps back.
const WORD_COLOR: Record<string, string> = { Tested: 'success.main', Reported: 'primary.main' };

function AskTheEc({ sectionId, county }: { sectionId: number; county: CapabilityCounty }) {
  return <Link component={RouterLink} to={`/teams/${sectionId}/counties?county=${capabilityCountyKey(county)}`}
    aria-label={`Ask the EC for ${county.name}`}>Ask the EC</Link>;
}

function Details({ cell, county, tested }: { cell: CapabilityCell; county: CapabilityCounty; tested: boolean }) {
  return (
    <Stack spacing={1} sx={{ overflowWrap: 'anywhere' }}>
      <Box>
        <Typography variant="subtitle2">Members</Typography>
        <Typography variant="body2">{memberDetail(cell.members, county.member_status)}</Typography>
        {county.active_members !== null && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>{activeMembers(county)}</Typography>}
      </Box>
      <Box>
        <Typography variant="subtitle2">Emergency operations centers (EOCs)</Typography>
        {eocSummary(cell.eocs, tested) && <Typography variant="body2">{eocSummary(cell.eocs, tested)}</Typography>}
        {/* Shared or section-entered EOCs have their own results and last tests. */}
        {cell.eocs?.map((eoc, index) => <Box key={index} sx={{ mt: 0.5 }}>
          <Typography variant="body2">{eocText(eoc, tested)}</Typography>
          {eoc.lines.map((line, lineIndex) => <Typography
            key={lineIndex}
            variant="body2"
            sx={{
              color: "text.secondary",
              pl: 2
            }}>
            {lineText(line)}
          </Typography>)}
        </Box>)}
      </Box>
    </Stack>
  );
}

// A county with nothing from its members says so once, under its name.
function CountyName({ county }: { county: CapabilityCounty }) {
  return (
    <Box>{county.name}{county.member_status !== 'shared' && <Typography
      variant="caption"
      sx={{
        color: "text.secondary",
        display: "block"
      }}>
      {county.member_status === 'no_team' ? 'No team' : 'Not shared'}
    </Typography>}</Box>
  );
}

function CapabilityPrint({ data, filters, searching, tested }: { data: CapabilityData; filters: string[]; searching: boolean; tested: boolean }) {
  return <Box aria-hidden sx={{ position: 'fixed', top: 0, left: '-10000px', width: 800 }}>
    <ReportPaper id={PRINT_ID}>
      <ReportMasthead eyebrow={searching ? 'County capability search' : 'Radio capabilities by county'} title={data.section_name}
        when={recordDate(data.made_on)} whenDetail={[searching && data.headings[0].definition, ...filters].filter(Boolean).join(' · ')} />
      {data.counties.map((county) => <Box key={capabilityCountyKey(county)} data-pdf-avoid-break="true" sx={{ overflowWrap: 'anywhere' }}>
        <ReportSectionTitle>{[county.name, activeMembers(county)].filter(Boolean).join(' · ')}</ReportSectionTitle>
        <Box component="table" sx={{ ...table, tableLayout: 'fixed' }}>
          <colgroup><col style={{ width: '16%' }} /><col style={{ width: '29%' }} /><col /></colgroup>
          <thead><tr><th>Capability</th><th>Members</th><th>EOCs</th></tr></thead>
          <tbody>{data.headings.map((heading, index) => {
            const cell = county.cells[index];
            return <tr key={heading.label}>
              <td><strong>{heading.label}</strong></td>
              <td>{memberDetail(cell.members, county.member_status)}</td>
              <td>{eocSummary(cell.eocs, tested)}{cell.eocs?.map((eoc, at) => <div key={at}>
                {eocText(eoc, tested)}{eoc.lines.map((line, lineIndex) => <div key={lineIndex}>{lineText(line)}</div>)}
              </div>)}</td>
            </tr>;
          })}</tbody>
        </Box>
      </Box>)}
      {/* Common column meanings travel with the printed copy. */}
      {!searching && <Box sx={{ fontSize: 11 }} data-pdf-avoid-break="true">
        <ReportSectionTitle>Bands and modes</ReportSectionTitle>
        {data.headings.map(({ label, definition }) => <div key={label}><strong>{label}</strong> · {definition}</div>)}
      </Box>}
      <ReportFooter generatedAt={recordDate(data.made_on)} credit="Made with ECTLogger" />
    </ReportPaper>
  </Box>;
}

// ========== THE COMMON GRID AND PHONE CARDS ==========
function Grid({ data, sectionId, tested }: { data: CapabilityData; sectionId: number; tested: boolean }) {
  const [selection, setSelection] = useState<{ county: CapabilityCounty; index: number }>();
  const label = (index: number) => data.headings[index].label;
  const openCell = (county: CapabilityCounty, cell: CapabilityCell, index: number) => {
    const word = cellWord(cell, county.member_status, tested);
    return <Button onClick={() => setSelection({ county, index })} aria-label={`${county.name}, ${label(index)}, ${word === '-' ? 'nothing shared' : word}`}
      sx={{ minHeight: 44, minWidth: 44, px: 0, justifyContent: 'flex-start', textTransform: 'none', whiteSpace: 'nowrap',
        color: WORD_COLOR[word] ?? 'text.secondary' }}>{word}</Button>;
  };

  return (
    <>
      {/* Wide screens scroll the table with the county and capability headings in view. */}
      <TableContainer component={Paper} {...frozenTableProps}
        sx={(theme) => ({ ...frozenTableSx(theme), display: { xs: 'none', md: 'block' } })}>
        <Table size="small" aria-label="Radio capabilities by county">
          <TableHead><TableRow>
            <TableCell scope="col">County</TableCell>
            {data.headings.map((heading) => <TableCell key={heading.label} scope="col"
              sx={{ px: 1, whiteSpace: 'nowrap' }} title={heading.definition}>{heading.label}</TableCell>)}
          </TableRow></TableHead>
          <TableBody>{data.counties.map((county) => <TableRow key={capabilityCountyKey(county)} sx={(theme) => ({
            '&:nth-of-type(odd)': { backgroundColor: theme.palette.action.hover, ...frozenCellTint(theme.palette.action.hover) },
          })}>
            <TableCell scope="row" role="rowheader" sx={{ minWidth: 190, maxWidth: 240, overflowWrap: 'anywhere' }}><CountyName county={county} /></TableCell>
            {county.cells.map((cell, index) => <TableCell key={label(index)} sx={{ px: 1 }}>{openCell(county, cell, index)}</TableCell>)}
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>

      {/* On a phone, a card per county keeps the same cells within reach. */}
      <Box sx={{ display: { xs: 'block', md: 'none' } }}>
        {data.counties.map((county) => <Accordion key={capabilityCountyKey(county)} disableGutters>
          <AccordionSummary expandIcon={<ExpandMoreIcon />} sx={{ minHeight: 44, overflowWrap: 'anywhere' }}><CountyName county={county} /></AccordionSummary>
          <AccordionDetails><Stack spacing={0.5}>
            {county.cells.map((cell, index) => <Box key={label(index)} sx={{ display: 'grid', alignItems: 'center', gap: 1,
              gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)' }}>
              <Typography variant="body2">{label(index)}</Typography>{openCell(county, cell, index)}
            </Box>)}
          </Stack></AccordionDetails>
        </Accordion>)}
      </Box>

      <Accordion disableGutters>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>Bands and modes in this table</AccordionSummary>
        <AccordionDetails><Stack spacing={0.5}>
          {data.headings.map(({ label: name, definition }) => <Typography variant="body2" key={name}>
            <strong>{name}</strong> · {definition}
          </Typography>)}
        </Stack></AccordionDetails>
      </Accordion>

      {/* Opening a cell shows how many members, and what each of the county's EOCs reported. */}
      {selection && <Dialog open fullWidth maxWidth="sm" aria-labelledby="capability-detail"
        onClose={() => setSelection(undefined)}>
        <DialogTitle id="capability-detail" sx={{ overflowWrap: 'anywhere' }}>{selection.county.name} · {label(selection.index)}</DialogTitle>
        <DialogContent><Stack spacing={2}>
          <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>{data.headings[selection.index].definition}</Typography>
          {tested && <Typography variant="body2">Tested only</Typography>}
          <Details tested={tested} county={selection.county} cell={selection.county.cells[selection.index]} />
          <AskTheEc sectionId={sectionId} county={selection.county} />
        </Stack></DialogContent>
        <DialogActions><Button sx={{ minHeight: 44 }} onClick={() => setSelection(undefined)}>Close</Button></DialogActions>
      </Dialog>}
    </>
  );
}

function Results({ sectionId, q, backupPower, tested, children }: {
  sectionId: number; q: string | null; backupPower: boolean; tested: boolean; children: ReactNode;
}) {
  const { hasBar } = useTeamWorkspace();
  const searching = q !== null;
  const filters = [backupPower && 'On backup power', tested && 'Tested only'].filter((label): label is string => Boolean(label));
  const api = sectionCapabilitiesApi(sectionId, searching ? { q } : { backup_power: backupPower, tested });
  const { data, loadError, error, clearError, printing, print, download } = useMonthReport<CapabilityData>({
    get: api.get, refused: REFUSED, printId: PRINT_ID,
    requestKey: q ?? `common:${backupPower}:${tested}`,
    pdf: (report) => ({
      filename: 'section-capabilities',
      pageFooter: `${report.section_name} · Capabilities · ${recordDate(report.made_on)}`,
    }),
  });

  return (
    <>
      <ReportHeader title="Radio capabilities"
        back={hasBar ? undefined : { to: `/teams/${sectionId}`, label: 'Back to the section' }}
        ready={Boolean(data?.counties.length)} printing={Boolean(printing)} onPdf={print}
        onCsv={() => void download(api.csv, 'section-capabilities.csv')} />
      {children}
      {loadError && <Alert severity="error">{loadError}</Alert>}
      {!data && !loadError && <CircularProgress aria-label="Loading section capabilities" />}
      {error && <Alert severity="error" onClose={clearError}>{error}</Alert>}
      {/* See the county structure even if its capability counts are missing. */}
      {data && !data.counties.length && <Alert severity="info">Add counties from Counties.</Alert>}
      {data && data.counties.length > 0 && (searching ? <Stack spacing={1.5} component="section" aria-label="Search results">
        <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>
          {[data.headings[0].definition, ...filters].join(' · ')}
        </Typography>
        {/* One result per county, including counties with missing or unshared reports. */}
        {data.counties.map((county) => <Paper component="section" variant="outlined" key={capabilityCountyKey(county)} sx={{ p: 2 }}>
          <Stack spacing={1}>
            <Stack
              direction="row"
              useFlexGap
              sx={{
                alignItems: "baseline",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: 1
              }}>
              <Typography component="h2" variant="h6" sx={{ overflowWrap: 'anywhere' }}>{county.name}</Typography>
              <AskTheEc sectionId={sectionId} county={county} />
            </Stack>
            <Details tested={tested} county={county} cell={county.cells[0]} />
          </Stack>
        </Paper>)}
      </Stack> : <Grid data={data} sectionId={sectionId} tested={tested} />)}
      {data && printing && <CapabilityPrint data={data} filters={filters} searching={searching} tested={tested} />}
    </>
  );
}

export default function SectionCapabilities() {
  const { teamId } = useParams();
  const { team, hasBar } = useTeamWorkspace();
  const { user, adminModeOpen } = useAuth();
  const [params, setParams] = useSearchParams();
  const viewKey = teamViewKey({ teamId, userId: user?.id, adminMode: adminModeOpen });
  const sectionId = Number(teamId);
  const q = params.get('q');
  const searching = q !== null || params.get('view') === 'search';
  const readSearch = readCapabilitySearch(q);
  const backupPower = searching ? readSearch.backup_power : params.get('backup_power') === 'true';
  const tested = searching ? readSearch.tested : params.get('tested') === 'true';
  const update = (patch: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key); });
    setParams(next);
  };
  const controls = <>
    {/* ========== OVERVIEW AND SEARCH ========== */}
    <Tabs value={searching ? 'search' : 'common'} aria-label="Section capability views"
      onChange={(_, next: string) => update({ view: next === 'search' ? next : undefined, q: undefined })}>
      <Tab value="common" label="Common capabilities" sx={{ minHeight: 44 }} />
      <Tab value="search" label="Search" sx={{ minHeight: 44 }} />
    </Tabs>
    {searching
      ? <CapabilitySearchForm key={`${viewKey}:${q}`} q={q} onSearch={(search) => update({ q: JSON.stringify(search), view: undefined })} />
      : <CapabilitySwitches backupPower={backupPower} tested={tested}
        onBackup={(enabled) => update({ backup_power: enabled ? 'true' : undefined })}
        onTested={(enabled) => update({ tested: enabled ? 'true' : undefined })} />}
  </>;

  return <Container maxWidth="lg" sx={{ mt: { xs: 2, sm: 4 }, mb: 4, pb: 12, px: { xs: 1, sm: 3 } }}>
    <Stack spacing={2}>
      {/* Keep the common filters mounted while a changed search loads. */}
      {team && !team.actions.see_section_capabilities ? <Alert severity="error">{REFUSED}</Alert>
        : searching && q === null ? <>
          <ReportHeader title="Radio capabilities" ready={false} printing={false} onPdf={() => undefined}
            back={hasBar ? undefined : { to: `/teams/${sectionId}`, label: 'Back to the section' }} />
          {controls}
        </> : <Results key={viewKey}
          sectionId={sectionId} q={q} backupPower={backupPower} tested={tested}>{controls}</Results>}
    </Stack>
  </Container>;
}
