import { useState } from 'react';
import { Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { useManagementMutation } from '../manage/managementRequests';
import FilePicker from './FilePicker';
import { teamLibraryApi, type TeamLibraryItem } from '../../../services/api';
import { fileProblem } from '../../../utils/teamLibrary';

// ========== REPLACE A FILE ==========
// A file item keeps its title, dates and place in the library; only its file changes. The earlier file
// stays as history for library editors (see "Earlier files" in the item's edit form). A file in force is not
// replaced at once: the new one waits as a draft until an editor adopts it on the item's page.
export default function ReplaceFileDialog({ teamId, item, onClose, onSaved }: {
  teamId: number;
  item: TeamLibraryItem;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const { busy, error, run } = useManagementMutation();
  const drafting = item.status !== 'draft';
  const problem = file ? fileProblem(file.name, file.size) : null;

  const submit = () => {
    if (!file || problem) return;
    void run('replace', 'Could not replace the file.', async () => {
      setProgress(0);
      try {
        await teamLibraryApi.replaceFile(teamId, item.id, file, item.version!, setProgress);
      } finally {
        setProgress(null);
      }
      onSaved();
      onClose();
    });
  };

  return (
    <MemberDialog title="Replace file" action={drafting ? 'Save draft' : 'Replace'} busy={Boolean(busy)} disabled={!file || Boolean(problem)} error={error}
      onClose={onClose} onSubmit={submit} onReload={() => { onSaved(); onClose(); }}>
      <Typography>{item.title}</Typography>
      {/* A file the team uses now stays in force until the new one is adopted. */}
      {drafting && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        {item.has_draft ? 'This takes the place of the draft file.' : 'The new file is saved as a draft.'} Members download the current one until the draft is adopted.
      </Typography>}
      <FilePicker file={file} current={item.file} problem={problem} busy={Boolean(busy)} progress={progress} onPick={setFile} />
    </MemberDialog>
  );
}
