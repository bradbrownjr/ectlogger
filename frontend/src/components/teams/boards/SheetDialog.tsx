import { useEffect, useState } from 'react';
import {
  Autocomplete, Checkbox, FormControlLabel, MenuItem, Portal, Radio, RadioGroup, TextField, Typography,
} from '@mui/material';
import MemberDialog from '../MemberDialog';
import SignInSheetPrint from './SignInSheetPrint';
import { tagBoards, type Header, type Person, type Sheet, type SheetOptions } from '../../../services/teamTagBoards';
import { getErrorMessage } from '../../../utils/apiErrors';
import { exportPagesToPdf } from '../../../utils/pdfExport';
import { sheetDate, sheetFilename } from '../../../utils/signInSheet';
import { personLabel } from '../../../utils/tagBoard';

const PRINT_ID = 'tag-sign-in-sheet';

interface Props {
  team: number;
  /** Left out: a blank sheet made ahead of any board. */
  board?: Header;
  /** Earlier activity names, offered when there is no board. */
  names?: string[];
  dismiss: () => void;
}

// ========== SIGN-IN SHEET ==========
export default function SheetDialog({ team, board, names = [], dismiss }: Props) {
  const [blank, setBlank] = useState(!board || (!board.closed_at && !board.in_count));
  const [name, setName] = useState('');
  // The name the people were last looked up for, so typing doesn't ask on every letter.
  const [lookup, setLookup] = useState('');
  const [date, setDate] = useState('');
  const [options, setOptions] = useState<SheetOptions>();
  const [people, setPeople] = useState<Person[]>([]);
  const [layout, setLayout] = useState<number | ''>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [printing, setPrinting] = useState<{ sheet: Sheet; at: string }>();

  const boardId = board?.id;
  useEffect(() => {
    let active = true;
    // With a board, the server takes the name from it.
    tagBoards(team).sheetOptions(boardId, boardId ? undefined : lookup || undefined).then(({ data }) => {
      if (!active) return;
      setOptions(data);
      setPeople(data.people.filter(person => data.last_ids.includes(person.membership_id)));
      setLayout(current => current ?? data.default_template_id ?? '');
    }).catch(err => {
      if (active) setError(getErrorMessage(err, 'Could not load the sheet choices.'));
    });
    return () => { active = false; };
  }, [team, boardId, lookup]);

  const submit = async () => {
    setBusy(true);
    setError('');
    try {
      const { data } = await tagBoards(team).sheet({
        board_id: board?.id, blank, template_id: layout === '' || layout === undefined ? null : layout,
        ...(blank ? { membership_ids: people.map(person => person.membership_id) } : {}),
        ...(board ? {} : { name, on: date || null }),
      });
      setPrinting({ sheet: data, at: new Date().toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) });
    } catch (err) {
      setError(getErrorMessage(err, 'Could not make the sheet.'));
      setBusy(false);
    }
  };
  // Runs once the pages are drawn off screen.
  const download = async () => {
    try {
      await exportPagesToPdf(PRINT_ID, {
        filename: sheetFilename(printing!.sheet), addTimestamp: false, orientation: 'landscape',
      });
      dismiss();
    } catch (err) {
      setError(getErrorMessage(err, 'Could not make the PDF.'));
      setPrinting(undefined);
      setBusy(false);
    }
  };

  return (
    <>
      <MemberDialog title="Sign-in sheet" action="Download PDF" busy={busy} error={error}
        disabled={!options || (!board && !name.trim())} onClose={dismiss} onSubmit={submit}>
        {board ? <RadioGroup aria-label="Sheet contents" value={blank ? 'blank' : 'filled'}
          onChange={(_, value) => setBlank(value === 'blank')}>
          <FormControlLabel value="filled" control={<Radio />} label="Filled in from this activity" />
          <FormControlLabel value="blank" control={<Radio />} label="Blank, with expected people" />
        </RadioGroup> : <>
          <Autocomplete freeSolo options={names} inputValue={name} onInputChange={(_, value) => setName(value)}
            onChange={(_, value) => setLookup(value ?? '')}
            renderInput={params => <TextField {...params} required label="Meeting or event name"
              onBlur={() => setLookup(name.trim())} />} />
          <TextField type="date" label="Date" value={date} onChange={event => setDate(event.target.value)}
            slotProps={{
              inputLabel: { shrink: true }
            }} />
        </>}
        {/* A blank sheet lists who is expected; travel and times are written in by hand. */}
        {blank && options && <>
          <Autocomplete multiple disableCloseOnSelect options={options.people} value={people}
            onChange={(_, value) => setPeople(value)} getOptionLabel={personLabel}
            isOptionEqualToValue={(a, b) => a.membership_id === b.membership_id}
            renderOption={({ key, ...props }: React.HTMLAttributes<HTMLLIElement> & { key?: React.Key }, person, { selected }) => <li key={key} {...props}>
              <Checkbox checked={selected} sx={{ mr: 1 }} />{personLabel(person)}
            </li>}
            renderInput={params => <TextField {...params} label="Expected people" />} />
          {options.last_date && <Typography variant="body2" sx={{
            color: "text.secondary"
          }}>
            Starts with everyone on the {sheetDate(options.last_date)} activity of the same name.
          </Typography>}
        </>}
        <TextField
          select
          label="Layout"
          value={layout ?? ''}
          onChange={event => setLayout(event.target.value === '' ? '' : Number(event.target.value))}
          slotProps={{
            select: { displayEmpty: true },
            inputLabel: { shrink: true }
          }}>
          <MenuItem value="">Plain headings</MenuItem>
          {options?.templates.map(item => <MenuItem key={item.id} value={item.id}>
            {[item.title, item.agency].filter(Boolean).join(' · ')}
          </MenuItem>)}
        </TextField>
      </MemberDialog>
      {printing && <Portal>
        <div aria-hidden="true" style={{ position: 'fixed', left: -10000, top: 0 }}>
          <SignInSheetPrint id={PRINT_ID} sheet={printing.sheet} printedAt={printing.at} onReady={() => void download()} />
        </div>
      </Portal>}
    </>
  );
}
