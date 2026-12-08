import axios from 'axios';
import { useEffect, useRef, useState } from 'react';
import { getErrorMessage } from '../../../utils/apiErrors';

// Reload after a collection changes. Ignore replies from a view that has closed.
export function useManagementData<T>(teamId: number, load: (id: number) => Promise<T>, fallback: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    load(teamId).then((result) => {
      if (active) setData(result);
    }).catch((err) => {
      if (active) setError(getErrorMessage(err, fallback));
    });
    return () => { active = false; };
  }, [teamId, load, fallback, revision]);

  return {
    data, error,
    reload: () => { setData(undefined); setError(''); setRevision((value) => value + 1); },
  };
}

// Keep a modal open on API failure, with its input and the server's message intact.
export function useManagementMutation() {
  const lock = useRef(false);
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState('');

  async function run(action: string, fallback: string, mutate: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(action);
    setError('');
    try {
      await mutate();
    } catch (err) {
      setError(getErrorMessage(err, err instanceof Error && !axios.isAxiosError(err) ? err.message : fallback));
    } finally {
      lock.current = false;
      setBusy(undefined);
    }
  }

  return { busy, error, run, clearError: () => setError('') };
}
