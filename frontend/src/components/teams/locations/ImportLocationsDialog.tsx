import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, FormControl, InputLabel, MenuItem,
  Select, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import TemplateButtons from '../imports/TemplateButtons';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';
import Sensitive from '../../shared/Sensitive';
import { teamLocationApi, type TeamLocationImportPreview, type TeamLocationImportResult, type TeamLocationImportStatus, type TeamLocationType } from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { IMPORT_FIELDS, type ImportField } from '../../../utils/siteImport';
import {
  guessColumns, guessHeaderRow, guessSupportedColumn, MAX_IMPORT_ROWS, readImportedLocations, typeFromFileName, type ColumnMap,
} from '../../../utils/teamLocationImport';
import { LOCATION_TYPES, LOCATION_TYPE_LABELS } from '../../../utils/teamLocations';

const columnLetter = (i: number) => (i < 26 ? String.fromCharCode(65 + i) : `${String.fromCharCode(64 + Math.floor(i / 26))}${String.fromCharCode(65 + (i % 26))}`);
const STATUS_LABELS: Record<TeamLocationImportStatus, string> = { new: 'New', already_on_list: 'Already on the list', repeated: 'Repeated in the file' };
const PREVIEW_ROWS = 6;

// ========== IMPORT AN AGENCY'S SITE LIST ==========
// Team administrators load a shelter or point-of-distribution list from Excel or CSV. The server reads the file into
// rows (nothing saved); the columns are matched here with the same guesses the net sites use; the server then says
// what each row would do (new, already on the list, repeated in the file) before anything is created. A name already
// on the list is skipped untouched. Rows land not supported unless the sheet has a Supported column that says yes.
export default function ImportLocationsDialog({ teamId, onClose, onImported }: {
  teamId: number;
  onClose: () => void;
  onImported: (result: TeamLocationImportResult) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [sheets, setSheets] = useState<string[]>([]);
  const [sheet, setSheet] = useState('');
  const [rows, setRows] = useState<string[][]>([]);
  const [truncated, setTruncated] = useState(false);
  const [headerRow, setHeaderRow] = useState(0);
  const [columns, setColumns] = useState<ColumnMap | null>(null);
  const [supportedColumn, setSupportedColumn] = useState<number | null>(null);
  const [defaultState, setDefaultState] = useState('');
  const [type, setType] = useState<TeamLocationType>('shelter');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  const downloadTemplate = async (example: boolean) => {
    setDownloading(true);
    setDownloadError('');
    try {
      const response = await teamLocationApi.template(teamId, example);
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'],
        example ? 'locations-example.csv' : 'locations-template.csv'));
    } catch (err) {
      setDownloadError(await blobErrorMessage(err, 'Could not download the file.'));
    } finally {
      setDownloading(false);
    }
  };
  const [error, setError] = useState('');
  const [preview, setPreview] = useState<TeamLocationImportPreview>();

  const choose = (nextRows: string[][], header: number) => {
    setHeaderRow(header);
    setColumns(guessColumns(nextRows[header] || []));
    setSupportedColumn(guessSupportedColumn(nextRows[header] || []));
  };

  const load = async (chosen: File, sheetName?: string) => {
    setLoading(true);
    setError('');
    try {
      const { data } = await teamLocationApi.readFile(teamId, chosen, sheetName);
      setSheets(data.sheets);
      setSheet(data.sheet || '');
      setRows(data.rows);
      setTruncated(data.truncated);
      choose(data.rows, guessHeaderRow(data.rows));
    } catch (err) {
      setRows([]);
      setColumns(null);
      setError(getErrorMessage(err, "That file couldn't be read."));
    } finally {
      setLoading(false);
    }
  };

  const pickFile = (event: React.ChangeEvent<HTMLInputElement>) => {
    const chosen = event.target.files?.[0];
    event.target.value = '';
    if (!chosen) return;
    setFile(chosen); setSheets([]); setSheet(''); setRows([]); setColumns(null); setPreview(undefined);
    setType(typeFromFileName(chosen.name));
    void load(chosen);
  };

  const headers = rows[headerRow] || [];
  const read = useMemo(
    () => (columns && columns.name != null ? readImportedLocations(rows, headerRow, columns, supportedColumn, defaultState, type) : null),
    [rows, headerRow, columns, supportedColumn, defaultState, type],
  );
  const tooMany = (read?.items.length ?? 0) > MAX_IMPORT_ROWS;

  // The server's say on each row, asked again whenever the mapping changes. A reply for an older mapping is dropped.
  useEffect(() => {
    setPreview(undefined);
    if (!read || !read.items.length || tooMany) return undefined;
    let active = true;
    const timer = window.setTimeout(() => {
      teamLocationApi.previewImport(teamId, read.items)
        .then(({ data }) => { if (active) { setPreview(data); setError(''); } })
        .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not check the list against the team.')); });
    }, 300);
    return () => { active = false; window.clearTimeout(timer); };
  }, [read, tooMany, teamId]);

  const setColumn = (field: ImportField, value: number | null) => setColumns((prev) => (prev ? { ...prev, [field]: value } : prev));

  const submit = async () => {
    if (!read || saving) return;
    setSaving(true);
    setError('');
    try {
      const { data } = await teamLocationApi.importLocations(teamId, read.items);
      onImported(data);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not import the list.'));
      setSaving(false);
    }
  };

  const statusColor = (status: TeamLocationImportStatus) => (status === 'new' ? 'success' : 'default');

  return (
    <Dialog open fullWidth maxWidth="md" onClose={saving ? undefined : onClose} aria-labelledby="import-locations-title">
      <DialogTitle id="import-locations-title">Import a site list</DialogTitle>
      <DialogContent>
        <Typography variant="body2" sx={{ mb: 2 }}>
          Load an agency's shelter or distribution point list from Excel (.xlsx) or CSV. Match its columns to the location's
          name and address. The rest of its columns, such as capacity or a point of contact, are kept with each location. A
          name already on the list is left as it is.
        </Typography>
        <input ref={fileInput} type="file" hidden accept=".xlsx,.csv,text/csv" onChange={pickFile} />
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap', mb: 2 }}>
          <Button variant="outlined" startIcon={<UploadFileIcon />} sx={{ minHeight: 44 }} onClick={() => fileInput.current?.click()} disabled={loading || saving}>Choose file</Button>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              overflowWrap: 'anywhere'
            }}>{loading ? 'Reading…' : file ? file.name : 'No file chosen'}</Typography>
        </Box>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mb: 2 }}>
          <TemplateButtons label="Locations" disabled={downloading || saving} onDownload={downloadTemplate} />
        </Box>
        {downloadError && <Alert severity="error" sx={{ mb: 2 }}>{downloadError}</Alert>}
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        {/* Shows once the file has been read. */}
        {columns && rows.length > 0 && <>
          <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap', mb: 2 }}>
            {sheets.length > 1 && <FormControl size="small" sx={{ minWidth: 180 }}>
              <InputLabel id="import-location-sheet">Sheet</InputLabel>
              <Select labelId="import-location-sheet" label="Sheet" value={sheet} onChange={(e) => { setSheet(e.target.value); if (file) void load(file, e.target.value); }}>
                {sheets.map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
              </Select>
            </FormControl>}
            <FormControl size="small" sx={{ minWidth: 220, maxWidth: '100%' }}>
              <InputLabel id="import-location-header">Headings are on</InputLabel>
              <Select labelId="import-location-header" label="Headings are on" value={headerRow} onChange={(e) => choose(rows, Number(e.target.value))}>
                {rows.slice(0, 10).map((r, i) => <MenuItem key={i} value={i}>Row {i + 1}: {r.filter((c) => c.trim()).slice(0, 3).join(', ').slice(0, 50)}</MenuItem>)}
              </Select>
            </FormControl>
          </Box>

          <Typography variant="subtitle2" sx={{ mb: 1 }}>Columns</Typography>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr', md: '1fr 1fr 1fr' }, gap: 1.5, mb: 1 }}>
            {IMPORT_FIELDS.map(({ field, label }) => <FormControl key={field} size="small" required={field === 'name'}>
              <InputLabel id={`import-location-col-${field}`}>{label}</InputLabel>
              <Select<number | ''> labelId={`import-location-col-${field}`} label={label} value={columns[field] ?? ''}
                onChange={(e) => setColumn(field, e.target.value === '' ? null : Number(e.target.value))}>
                <MenuItem value=""><em>None</em></MenuItem>
                {headers.map((h, i) => <MenuItem key={i} value={i}>{columnLetter(i)}{h.trim() ? `: ${h.trim()}` : ''}</MenuItem>)}
              </Select>
            </FormControl>)}
            <FormControl size="small">
              <InputLabel id="import-location-col-supported">Supported</InputLabel>
              <Select<number | ''> labelId="import-location-col-supported" label="Supported" value={supportedColumn ?? ''}
                onChange={(e) => setSupportedColumn(e.target.value === '' ? null : Number(e.target.value))}>
                <MenuItem value=""><em>None</em></MenuItem>
                {headers.map((h, i) => <MenuItem key={i} value={i}>{columnLetter(i)}{h.trim() ? `: ${h.trim()}` : ''}</MenuItem>)}
              </Select>
            </FormControl>
            {/* Shows when the list has no state column. */}
            {columns.state == null && <TextField size="small" label="State for every location" placeholder="ME" value={defaultState}
              onChange={(e) => setDefaultState(e.target.value)} slotProps={{
              htmlInput: { maxLength: 20 }
            }} />}
          </Box>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              display: "block",
              mb: 2
            }}>
            The address, town and state become the location's address. Latitude and longitude, when the list has them,
            become its coordinates. A row is marked supported only when the Supported column says yes.
          </Typography>

          <FormControl size="small" sx={{ minWidth: 240, mb: 1 }}>
            <InputLabel id="import-location-type">Type for every location</InputLabel>
            <Select labelId="import-location-type" label="Type for every location" value={type} onChange={(e) => setType(e.target.value as TeamLocationType)}>
              {LOCATION_TYPES.map((t) => <MenuItem key={t} value={t}>{LOCATION_TYPE_LABELS[t]}</MenuItem>)}
            </Select>
          </FormControl>
          <Typography
            variant="body2"
            sx={{
              color: "text.secondary",
              display: "block",
              mb: 2
            }}>
            For an agency's full list, leave Supported unmatched and mark the locations you staff afterward. Locations the team
            does not support, and every address and note, are shown only to team staff.
          </Typography>

          {/* ---------- Preview ---------- */}
          {columns.name == null ? <Alert severity="warning">Choose the column that holds each location's name.</Alert>
            : read && <>
              <Alert severity={tooMany ? 'error' : 'info'} sx={{ mb: 1 }}>
                {read.items.length} {read.items.length === 1 ? 'row' : 'rows'} read.
                {preview && ` ${preview.new} new, ${preview.already_on_list} already on the list, ${preview.repeated} repeated in the file.`}
                {!preview && !tooMany && read.items.length > 0 && ' Checking against the list…'}
                {read.skipped > 0 && ` ${read.skipped} rows with no name are skipped.`}
                {truncated && ' Only the first 2,000 rows of the file were read.'}
                {tooMany && ` An import holds at most ${MAX_IMPORT_ROWS} rows. Split the file and import it in parts.`}
              </Alert>
              {read.items.length > 0 && <Box sx={{ overflowX: 'auto' }}>
                <Table size="small">
                  <TableHead><TableRow>
                    <TableCell>Name</TableCell><TableCell>Address</TableCell><TableCell>Supported</TableCell><TableCell>Other columns</TableCell><TableCell>Result</TableCell>
                  </TableRow></TableHead>
                  <TableBody>{read.items.slice(0, PREVIEW_ROWS).map((item, i) => <TableRow key={i} sx={{ '&:nth-of-type(odd)': { backgroundColor: 'action.hover' } }}>
                    <TableCell sx={{ overflowWrap: 'anywhere' }}>{item.name}</TableCell>
                    <TableCell sx={{ overflowWrap: 'anywhere' }}>{item.address && <Sensitive kind="address" value={item.address} />}</TableCell>
                    <TableCell>{item.is_supported ? 'Yes' : 'No'}</TableCell>
                    <TableCell>{Object.keys(item.details ?? {}).length}</TableCell>
                    <TableCell>{preview?.rows[i] && <Chip size="small" color={statusColor(preview.rows[i].status)} variant={preview.rows[i].status === 'new' ? 'filled' : 'outlined'} label={STATUS_LABELS[preview.rows[i].status]} />}</TableCell>
                  </TableRow>)}</TableBody>
                </Table>
              </Box>}
              {read.items.length > PREVIEW_ROWS && <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>and {read.items.length - PREVIEW_ROWS} more</Typography>}
            </>}
        </>}
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button variant="outlined" color="inherit" disabled={saving} onClick={onClose} sx={{ minHeight: 44 }}>Cancel</Button>
        <Button variant="contained" sx={{ minHeight: 44 }} disabled={!preview || preview.new === 0 || tooMany || saving}
          startIcon={saving ? <CircularProgress size={20} /> : undefined} onClick={() => void submit()}>
          {preview && preview.new > 0 ? `Import ${preview.new} ${preview.new === 1 ? 'location' : 'locations'}` : 'Import'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
