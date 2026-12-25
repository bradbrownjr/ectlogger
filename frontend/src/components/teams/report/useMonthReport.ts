import { useEffect, useState } from 'react';
import axios from 'axios';
import type { AxiosResponse } from 'axios';
import { getErrorMessage } from '../../../utils/apiErrors';
import { exportElementToPdf } from '../../../utils/pdfExport';
import { blobErrorMessage, filenameFromDisposition, saveBlob } from '../../../utils/teamExport';

// ========== ONE MONTH OF AN ARES REPORT ==========
// Loading, changing, and saving copies of a month, for the team's Form 2 and the
// section's Form 4. The page is remounted (key) for another month or viewer.
export function useMonthReport<T>({ get, refused, printId, pdf, requestKey }: {
  get: () => Promise<{ data: T }>;
  /** Shown to somebody who may not read it. */
  refused: string;
  printId: string;
  pdf: (data: T) => { filename: string; pageFooter: string };
  /** A change loads a fresh report without remounting its filters. */
  requestKey?: string;
}) {
  const [loaded, setLoaded] = useState<{ key?: string; data?: T; loadError?: string }>();
  const current = loaded?.key === requestKey ? loaded : undefined;
  const { data, loadError = '' } = current ?? {};
  const setData = (next: T) => setLoaded({ key: requestKey, data: next });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [printing, setPrinting] = useState('');

  useEffect(() => {
    let active = true;
    get().then(({ data: next }) => { if (active) setLoaded({ key: requestKey, data: next }); }).catch((err) => {
      if (!active) return;
      const status = axios.isAxiosError(err) ? err.response?.status : undefined;
      const message = status === 403 ? refused : status === 404 ? 'Team unavailable.' : getErrorMessage(err, 'Could not load the report.');
      setLoaded({ key: requestKey, loadError: message });
    });
    return () => { active = false; };
    // Once per request. Monthly pages key their mount by team, month and viewer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey]);

  // A change answers with the whole report. A refusal because it changed under
  // the reader (409) reloads it, so the next try is against what is there.
  const send = async (request: () => Promise<{ data: T }>, failed: string) => {
    setBusy(true); setError('');
    try {
      setData((await request()).data);
      return true;
    } catch (err) {
      setError(getErrorMessage(err, failed));
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        await get().then(({ data: next }) => setData(next)).catch(() => undefined);
      }
      return false;
    } finally {
      setBusy(false);
    }
  };

  const download = async (request: () => Promise<AxiosResponse<Blob>>, filename: string) => {
    setError('');
    try {
      const response = await request();
      saveBlob(response.data, filenameFromDisposition(response.headers['content-disposition'], filename));
    } catch (err) {
      setError(await blobErrorMessage(err, 'Could not download the report.'));
    }
  };

  // The print view is drawn only while a PDF is being made.
  useEffect(() => {
    if (!printing || !data) return;
    exportElementToPdf(printId, { ...pdf(data), addTimestamp: false })
      .catch(() => setError('Could not make the PDF.'))
      .finally(() => setPrinting(''));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printing]);

  return {
    data, loadError, error, busy, printing, send, download,
    clearError: () => setError(''), print: () => setPrinting(new Date().toLocaleString()),
  };
}
