import { useEffect, useRef, useState, type ChangeEvent, type ReactNode } from 'react';
import { Alert, Box, ButtonBase, Dialog, DialogContent, DialogTitle, IconButton, Stack, Typography, type ButtonProps } from '@mui/material';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import CloseIcon from '@mui/icons-material/Close';
import MemberDialog from '../MemberDialog';
import { ManagementButton, stripedRows } from '../manage/ManagementControls';
import TitleLink from '../../shared/TitleLink';
import { isPicture } from '../../../utils/afterAction';
import { teamTime } from '../../../utils/tagBoard';
import { blobErrorMessage, saveBlob } from '../../../utils/teamExport';
import { fileProblem, formatFileSize, namedForItsType, PHOTO_OR_FILE_ACCEPT } from '../../../utils/teamLibrary';

// ========== FILES ON A REPORT ==========
// A photo of a form filled in by hand shows on the page. Anything else downloads.

export interface AttachedFile { id: number; file_name: string; content_type?: string; size: number; added_by: string | null; added_at: string }

/** Chooses files and checks each before it is sent. */
export function AttachButton({ label, describes, busy, progress, onFiles, onProblem, multiple = true, variant = 'outlined' }: {
  label: string; describes: string; busy?: boolean; progress?: number; multiple?: boolean; variant?: ButtonProps['variant'];
  onFiles: (files: File[]) => void; onProblem: (problem: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    const files = [...(event.target.files ?? [])].map(namedForItsType);
    event.target.value = '';
    const problem = files.map((file) => ({ file, text: fileProblem(file.name, file.size) })).find(({ text }) => text);
    if (problem) onProblem(files.length > 1 ? `${problem.file.name}: ${problem.text}` : problem.text!);
    else if (files.length) onFiles(files);
  };
  return <>
    <ManagementButton variant={variant} startIcon={<AttachFileIcon />} busy={busy} onClick={() => input.current?.click()}>
      {progress === undefined ? label : progress < 100 ? `Uploading ${progress}%` : 'Saving'}
    </ManagementButton>
    <input ref={input} type="file" hidden multiple={multiple} accept={PHOTO_OR_FILE_ACCEPT} aria-label={describes} onChange={pick} />
  </>;
}

function Picture({ file, load }: { file: AttachedFile; load: (file: AttachedFile) => Promise<Blob> }) {
  const [url, setUrl] = useState('');
  const [open, setOpen] = useState(false);
  const loader = useRef(load);
  useEffect(() => {
    let made = '';
    let active = true;
    loader.current(file).then((blob) => { if (active) { made = URL.createObjectURL(blob); setUrl(made); } }).catch(() => { /* The name below still downloads it. */ });
    return () => { active = false; if (made) URL.revokeObjectURL(made); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file.id]);
  if (!url) return null;
  return <>
    <ButtonBase onClick={() => setOpen(true)} aria-label={`Open ${file.file_name} larger`} sx={{ display: 'block', mb: 0.5, border: 1, borderColor: 'divider' }}>
      <Box component="img" src={url} alt="" sx={{ display: 'block', maxWidth: '100%', height: 200, objectFit: 'contain' }} />
    </ButtonBase>
    {open && <Dialog open maxWidth="lg" onClose={() => setOpen(false)} aria-label={file.file_name}>
      <DialogTitle sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 1, overflowWrap: 'anywhere' }}>{file.file_name}
        <IconButton aria-label="Close" onClick={() => setOpen(false)}><CloseIcon /></IconButton></DialogTitle>
      <DialogContent><Box component="img" src={url} alt={file.file_name} sx={{ display: 'block', maxWidth: '100%' }} /></DialogContent>
    </Dialog>}
  </>;
}

export function FileList({ files, zone, load, remove, busy, error }: {
  files: readonly AttachedFile[]; zone: string; load: (file: AttachedFile) => Promise<Blob>;
  /** Left out for somebody who may not change them. */
  remove?: (file: AttachedFile) => Promise<void>; busy?: boolean; error?: ReactNode;
}) {
  const [removing, setRemoving] = useState<AttachedFile>();
  const [failed, setFailed] = useState('');
  const download = async (file: AttachedFile) => {
    setFailed('');
    try { saveBlob(await load(file), file.file_name); } catch (err) { setFailed(await blobErrorMessage(err, 'Could not download the file.')); }
  };
  if (!files.length) return null;
  return <>
    {failed && <Alert severity="error" onClose={() => setFailed('')}>{failed}</Alert>}
    <Stack component="ul" sx={stripedRows}>
      {files.map((file) => <Box component="li" key={file.id} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
        <Box sx={{ minWidth: 0, flex: '1 1 200px' }}>
          {isPicture(file) && <Picture file={file} load={load} />}
          <Typography><TitleLink onClick={() => void download(file)}>{file.file_name}</TitleLink></Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
            {[formatFileSize(file.size), file.added_by && `Added by ${file.added_by}`, teamTime(file.added_at, zone)].filter(Boolean).join(' · ')}
          </Typography>
        </Box>
        {remove && <ManagementButton aria-label={`Remove ${file.file_name}`} disabled={busy} onClick={() => setRemoving(file)}>Remove</ManagementButton>}
      </Box>)}
    </Stack>
    {removing && remove && <MemberDialog title="Remove this file?" action="Remove" color="error" busy={Boolean(busy)} error={error} onClose={() => setRemoving(undefined)}
      onSubmit={() => void remove(removing).then(() => setRemoving(undefined))}>
      <Typography>{removing.file_name} is deleted for everyone and can't be brought back.</Typography>
    </MemberDialog>}
  </>;
}
