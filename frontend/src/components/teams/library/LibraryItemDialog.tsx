import { useEffect, useState } from 'react';
import { Alert, Autocomplete, Box, Button, Checkbox, CircularProgress, FormControlLabel, FormHelperText, MenuItem, Stack, TextField, Typography, useMediaQuery } from '@mui/material';
import { useTheme } from '@mui/material/styles';
import { useAuth } from '../../../contexts/AuthContext';
import MarkdownEditor from '../../shared/MarkdownEditor';
import MemberDialog from '../MemberDialog';
import { MemberDateField } from '../MemberFields';
import { useManagementMutation } from '../manage/managementRequests';
import FilePicker from './FilePicker';
import { taskListSx } from './pageStyles';
import GuideKits from './GuideKits';
import useLibraryDownload from './useLibraryDownload';
import {
  teamApi, teamLibraryApi, type LibraryReference, type TeamLibraryItem, type TeamLibraryItemDetail, type TeamLibraryItemKind,
  type TeamMemberResponse,
} from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { formatDate } from '../../../utils/dateUtils';
import {
  emptyItemDraft, fileProblem, formatFileSize, itemDraftFrom, itemDraftProblem, itemFields, itemPatch, LIBRARY_CATEGORIES,
  libraryPersonLabel, pinnedCategory, VISIBILITY_CHOICES, type ItemDraft,
} from '../../../utils/teamLibrary';
import { tidyMarkdown } from '../../../utils/markdownInsert';

// ========== ADD OR CHANGE A LIBRARY ITEM ==========
// One form for every kind of item a team library holds: an uploaded file, a link, a Markdown page, or a
// pinned shared reference. With `item` it changes that item (loading it first, for a page's text and
// the file history); without, it adds a new one of `kind`. Who may do either is the server's rule
// (access.may_edit_library); the buttons that open this form follow the item's `actions`.

function loadRoster(teamId: number): Promise<TeamMemberResponse[]> {
  return teamApi.roster(teamId).then(({ data }) => data.members);
}

export default function LibraryItemDialog({ teamId, kind, item, items, references, canPickPeople, onClose, onSaved }: {
  teamId: number;
  /** The kind to add; ignored when changing an item, whose kind never changes. */
  kind: TeamLibraryItemKind;
  item?: TeamLibraryItem;
  /** The team's items, for "Replaced by". */
  items: readonly TeamLibraryItem[];
  /** The shared references a new pin may pick from. */
  references: readonly LibraryReference[];
  /** Whether the viewer may see the team's directory, so owner and deputy can be picked. */
  canPickPeople: boolean;
  onClose: () => void;
  /** The library is read again after a save, and also when the Reload button closes the form. */
  onSaved: () => void;
}) {
  const theme = useTheme();
  const phone = useMediaQuery(theme.breakpoints.down('sm'));
  const { user } = useAuth();
  const itemKind = item?.kind ?? kind;
  const [detail, setDetail] = useState<TeamLibraryItemDetail>();
  const [loadError, setLoadError] = useState('');
  const [draft, setDraft] = useState<ItemDraft>(() => emptyItemDraft(kind));
  const [file, setFile] = useState<File | null>(null);
  const [picked, setPicked] = useState<LibraryReference | null>(null);
  const [roster, setRoster] = useState<TeamMemberResponse[]>();
  const [progress, setProgress] = useState<number | null>(null);
  const { busy, error, run } = useManagementMutation();
  const files = useLibraryDownload(teamId);

  // ---------- A change starts from the item as the server has it now ----------
  useEffect(() => {
    if (!item) return;
    let active = true;
    teamLibraryApi.item(teamId, item.id).then(({ data }) => {
      if (!active) return;
      setDetail(data);
      setDraft(itemDraftFrom(data));
    }).catch((err) => {
      if (active) setLoadError(getErrorMessage(err, 'Could not load the item.'));
    });
    return () => { active = false; };
  }, [teamId, item]);

  // ---------- Owner and deputy come from the team's roster, for those who may see it ----------
  useEffect(() => {
    if (!canPickPeople || itemKind === 'reference') return;
    let active = true;
    loadRoster(teamId).then((members) => { if (active) setRoster(members); }).catch(() => { if (active) setRoster([]); });
    return () => { active = false; };
  }, [teamId, canPickPeople, itemKind]);

  const set = <K extends keyof ItemDraft>(key: K, value: ItemDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const ready = !item || Boolean(detail);
  const fileIssue = file ? fileProblem(file.name, file.size) : null;
  const missing = itemDraftProblem(draft, itemKind)
    || (!item && itemKind === 'file' && (!file || fileIssue))
    || (!item && itemKind === 'reference' && !picked);

  // Anyone on the roster who can still hold the role, plus whoever holds it now.
  const peopleChoices = (current: number | null) => (roster ?? []).filter((member) =>
    member.id === current || member.stage === 'trainee' || member.stage === 'active' || member.stage === 'reserve');
  const personPicker = (label: string, key: 'owner_membership_id' | 'deputy_membership_id') => {
    const options = peopleChoices(draft[key]);
    return <Autocomplete options={options} value={options.find(({ id }) => id === draft[key]) ?? null}
      getOptionLabel={(member) => libraryPersonLabel(member) || 'Unnamed member'} isOptionEqualToValue={(a, b) => a.id === b.id}
      disabled={Boolean(busy)} onChange={(_, member) => set(key, member?.id ?? null)} noOptionsText="No one on the roster."
      renderInput={(params) => <TextField {...params} label={label} />} />;
  };

  const submit = () => void run('save', 'Could not save the item.', async () => {
    const fields = itemFields(draft);
    if (item && detail) {
      const before = itemDraftFrom(detail);
      // Text nobody touched is sent as it was: tidying it would start a draft of an adopted page.
      const body = itemKind === 'page' && draft.body !== before.body ? tidyMarkdown(draft.body) : draft.body;
      const patch = itemPatch(before, { ...draft, body }, itemKind);
      if (Object.keys(patch).length) await teamLibraryApi.updateItem(teamId, item.id, { ...patch, version: detail.version! });
    } else if (itemKind === 'file' && file) {
      setProgress(0);
      try { await teamLibraryApi.addFile(teamId, file, fields, setProgress); } finally { setProgress(null); }
    } else if (itemKind === 'link') {
      await teamLibraryApi.addItem(teamId, { ...fields, kind: 'link', url: draft.url.trim() });
    } else if (itemKind === 'page') {
      await teamLibraryApi.addItem(teamId, { ...fields, kind: 'page', body: tidyMarkdown(draft.body) });
    } else if (itemKind === 'reference' && picked) {
      await teamLibraryApi.addItem(teamId, { ...fields, kind: 'reference', reference_id: picked.id });
    }
    onSaved();
    onClose();
  });

  // An adopted page or file: its text or file changes as a draft, and its status waits for that draft.
  const adopted = Boolean(item && detail && detail.status !== 'draft' && (itemKind === 'page' || itemKind === 'file'));
  const waiting = Boolean(detail?.draft);
  const askable = (itemKind === 'page' || itemKind === 'file') && draft.status === 'adopted' && draft.visibility !== 'staff';
  const title = item ? `Edit ${item.title}` : { file: 'Upload a file', link: 'Add a link', page: 'Write a page', reference: 'Pin a shared reference' }[itemKind];
  const unpinned = references.filter((ref) => !items.some((other) => other.reference?.id === ref.id));
  const earlierFiles = (detail?.files ?? []).filter((row) => !row.is_current);

  return (
    <MemberDialog title={title} action="Save" busy={Boolean(busy)} disabled={!ready || Boolean(missing)} error={error}
      onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }}
      maxWidth={itemKind === 'page' ? 'md' : 'sm'} fullScreen={itemKind === 'page' && phone}>
      {loadError && <Alert severity="error">{loadError}</Alert>}
      {!ready && !loadError && <CircularProgress aria-label="Loading the item" />}
      {ready && <>
        {/* ---------- Pin: which shared reference ---------- */}
        {!item && itemKind === 'reference' && <Autocomplete options={unpinned} value={picked} disabled={Boolean(busy)}
          getOptionLabel={(ref) => `${ref.title} (${ref.organization})`} isOptionEqualToValue={(a, b) => a.id === b.id}
          noOptionsText={references.length ? 'Every shared reference is already pinned.' : 'No shared references.'}
          onChange={(_, ref) => {
            setPicked(ref);
            // The title and category follow the pick until the title is typed over.
            if (ref) setDraft((current) => ({
              ...current,
              title: !current.title.trim() || current.title === picked?.title ? ref.title : current.title,
              category: pinnedCategory(ref.category),
            }));
          }}
          renderInput={(params) => <TextField {...params} label="Shared reference" required autoFocus />} />}
        {/* ---------- Upload: which file ---------- */}
        {!item && itemKind === 'file' && <FilePicker file={file} problem={fileIssue} busy={Boolean(busy)} progress={progress} onPick={setFile} />}

        <TextField label="Title" required value={draft.title} disabled={Boolean(busy)} autoFocus={itemKind !== 'reference'}
          onChange={(event) => set('title', event.target.value)} slotProps={{
          htmlInput: { maxLength: 200 }
        }} />
        {itemKind !== 'reference' && <TextField select label="Category" value={draft.category} disabled={Boolean(busy)}
          onChange={(event) => set('category', event.target.value)}>
          {LIBRARY_CATEGORIES.map(({ id, label }) => <MenuItem key={id} value={id}>{label}</MenuItem>)}
        </TextField>}
        <TextField label={itemKind === 'reference' ? 'Note for this team' : 'Description'} multiline minRows={2} value={draft.description}
          disabled={Boolean(busy)} onChange={(event) => set('description', event.target.value)} slotProps={{
          htmlInput: { maxLength: 20000 }
        }} />
        {itemKind === 'link' && <TextField label="Web address" required type="url" value={draft.url} disabled={Boolean(busy)}
          helperText="Starts with http:// or https://" onChange={(event) => set('url', event.target.value)} slotProps={{
          htmlInput: { maxLength: 2000 }
        }} />}
        {itemKind === 'page' && <MarkdownEditor label="Page text" value={draft.body} disabled={Boolean(busy)} renderSx={taskListSx}
          helperText={`A line that starts with - [ ] shows as a checklist box.${adopted ? ' A new text is saved as a draft. Members read the adopted one until the draft is adopted.' : ''}`} onChange={(value) => set('body', value)} />}

        {itemKind !== 'reference' && <>
          <TextField label="Edition" value={draft.edition} disabled={Boolean(busy)} onChange={(event) => set('edition', event.target.value)}
            slotProps={{
              htmlInput: { maxLength: 200 }
            }} />
          <MemberDateField label="Effective date" value={draft.effective_on} disabled={Boolean(busy)} onChange={(event) => set('effective_on', event.target.value)} />
          <MemberDateField label="Review date" value={draft.review_on} disabled={Boolean(busy)} onChange={(event) => set('review_on', event.target.value)} />
          {canPickPeople && roster && <>{personPicker('Owner', 'owner_membership_id')}{personPicker('Deputy', 'deputy_membership_id')}</>}
        </>}

        {/* ---------- Status, and which item replaced this one ---------- */}
        <TextField select label="Status" value={draft.status} disabled={Boolean(busy) || waiting}
          helperText={waiting ? 'Adopt or discard the draft before changing this.' : draft.status === 'draft' ? 'Only team administrators and library editors see a draft.' : undefined}
          onChange={(event) => set('status', event.target.value as ItemDraft['status'])}>
          <MenuItem value="draft">Draft</MenuItem>
          <MenuItem value="adopted">Adopted</MenuItem>
          {(itemKind !== 'reference' || draft.status === 'superseded') && <MenuItem value="superseded">Replaced by</MenuItem>}
        </TextField>
        {draft.status === 'superseded' && <TextField select label="Replaced by" value={draft.superseded_by_id ?? ''} disabled={Boolean(busy)}
          onChange={(event) => set('superseded_by_id', event.target.value === '' ? null : Number(event.target.value))}>
          <MenuItem value="">Not chosen</MenuItem>
          {items.filter((other) => other.kind !== 'reference' && other.id !== item?.id)
            .map((other) => <MenuItem key={other.id} value={other.id} sx={{ whiteSpace: 'normal' }}>{other.title}</MenuItem>)}
        </TextField>}

        {/* The menu shows the label alone; what each choice means is the line under the box. */}
        <TextField select label="Who can see it" value={draft.visibility} disabled={Boolean(busy)}
          helperText={VISIBILITY_CHOICES.find((choice) => choice.value === draft.visibility)?.help}
          onChange={(event) => set('visibility', event.target.value as ItemDraft['visibility'])}
          slotProps={{
            select: { renderValue: (value) => VISIBILITY_CHOICES.find((choice) => choice.value === value)?.label }
          }}>
          {VISIBILITY_CHOICES.map(({ value, label, help }) => <MenuItem key={value} value={value} sx={{ whiteSpace: 'normal' }}>
            <Box><Typography>{label}</Typography><Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{help}</Typography></Box>
          </MenuItem>)}
        </TextField>

        {/* ---------- Read and understood: only for a page or file members can read now ---------- */}
        {item && (askable || draft.confirm_requested) && <Box>
          <FormControlLabel label="Ask members to confirm they have read it" sx={{ minHeight: 44 }}
            control={<Checkbox checked={draft.confirm_requested} disabled={Boolean(busy)} onChange={(event) => set('confirm_requested', event.target.checked)} />} />
          <FormHelperText>Team staff see who has and hasn&apos;t. It is not a training record.</FormHelperText>
        </Box>}

        {/* ---------- File history, for library editors ---------- */}
        {item && itemKind === 'file' && <Stack spacing={1}>
          <GuideKits team={teamId} kits={detail?.guide_kits} />
          <Typography variant="subtitle2" component="h3">Earlier files</Typography>
          {files.error && <Alert severity="error">{files.error}</Alert>}
          {earlierFiles.length ? earlierFiles.map((row) => <Box key={row.id} sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, flexWrap: 'wrap' }}>
            <Box sx={{ minWidth: 0 }}>
              <Typography sx={{ overflowWrap: 'anywhere' }}>{row.file_name}</Typography>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>{[formatDate(row.uploaded_at, user?.prefer_utc), row.uploaded_by, formatFileSize(row.size)].filter(Boolean).join(' · ')}</Typography>
            </Box>
            <Button variant="outlined" color="inherit" disabled={files.busyId !== null} onClick={() => void files.download(item.id, row)} sx={{ minHeight: 44 }}
              startIcon={files.busyId === row.id ? <CircularProgress size={20} /> : undefined}>Download</Button>
          </Box>) : <Typography sx={{
            color: "text.secondary"
          }}>No earlier files.</Typography>}
        </Stack>}
      </>}
    </MemberDialog>
  );
}
