import { useState } from 'react';
import { teamLibraryApi, type TeamLibraryFileSummary } from '../../../services/api';
import { blobErrorMessage, saveBlob } from '../../../utils/teamExport';
import { libraryDownloadName } from '../../../utils/teamLibrary';

// ========== LIBRARY FILE DOWNLOAD ==========
// The download route needs the sign-in header, so a plain link to it would be refused. The file is
// fetched as a blob and saved under the name it was uploaded with, the way the roster export is.
export default function useLibraryDownload(teamId: number) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState('');

  const download = async (itemId: number, file: Pick<TeamLibraryFileSummary, 'id' | 'file_name'>) => {
    if (busyId !== null) return;
    setBusyId(file.id);
    setError('');
    try {
      const response = await teamLibraryApi.downloadFile(teamId, itemId, file.id);
      saveBlob(response.data, libraryDownloadName(file.file_name));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the file.'));
    } finally {
      setBusyId(null);
    }
  };

  return { busyId, error, download, clearError: () => setError('') };
}
