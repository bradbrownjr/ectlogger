import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { netApi } from '../services/api';
import { getErrorMessage } from '../utils/apiErrors';
import {
  buildAnswers, fromTimeInput, LongStayAnswer, LongStaysData, LongStayPerson, StayDrafts, stayError, stayKey,
} from '../utils/longStays';

// ========== ASKING ABOUT LONG STAYS ==========
// The list and what has been typed into it, for the Close Net window and the
// Check-out times window (LongStaysFields draws it). Loaded each time `open`
// turns true. A corrected end for the net reads the list again as if the net
// had ended then, without saving anything.

export interface LongStaysForm {
  data: LongStaysData | null;
  // Somebody was listed when the window opened. False on an ordinary net,
  // where nothing is drawn; stays true when a corrected end clears the list.
  asking: boolean;
  drafts: StayDrafts;
  setDrafts: (next: StayDrafts) => void;
  endValue: string;
  setEndValue: (value: string) => void;
  endError: string | null;
  // An impossible time is typed, or a new end is still being checked
  blocked: boolean;
  answers: LongStayAnswer[];
  // The corrected end as the server takes it, when one is given
  endedAt: string | null;
  loadError: string | null;
  reload: () => Promise<void>;
}

const RECHECK_DELAY_MS = 500;

export const useLongStays = (netId: number, open: boolean, preferUtc: boolean): LongStaysForm => {
  const [data, setData] = useState<LongStaysData | null>(null);
  const [asking, setAsking] = useState(false);
  const [drafts, setDrafts] = useState<StayDrafts>({});
  const [endValue, setEndValue] = useState('');
  const [endError, setEndError] = useState<string | null>(null);
  const [checkingEnd, setCheckingEnd] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  // Only the newest request may fill the list
  const latest = useRef(0);

  const endedAt = fromTimeInput(endValue, preferUtc)?.toISOString() ?? null;

  const load = useCallback(async (end: string | null) => {
    const request = ++latest.current;
    try {
      const response = await netApi.getLongStays(netId, end);
      if (request !== latest.current) return;
      setData(response.data);
      setEndError(null);
      setLoadError(null);
      if (response.data.people.length > 0) setAsking(true);
    } catch (error) {
      if (request !== latest.current) return;
      const message = getErrorMessage(error, 'Could not load the check-out times');
      if (end) setEndError(message); else setLoadError(message);
    } finally {
      if (request === latest.current) setCheckingEnd(false);
    }
  }, [netId]);

  useEffect(() => {
    latest.current += 1; // a reply to an earlier opening no longer counts
    setData(null);
    setAsking(false);
    setDrafts({});
    setEndValue('');
    setEndError(null);
    setLoadError(null);
    setCheckingEnd(false);
    if (open) load(null);
  }, [open, load]);

  // A changed end is checked once typing pauses
  const checkedEnd = useRef<string | null>(null);
  useEffect(() => {
    if (!open) { checkedEnd.current = null; return undefined; }
    if (endedAt === checkedEnd.current) return undefined;
    setCheckingEnd(true);
    const timer = setTimeout(() => { checkedEnd.current = endedAt; load(endedAt); }, RECHECK_DELAY_MS);
    return () => clearTimeout(timer);
  }, [open, endedAt, load]);

  const people = useMemo<LongStayPerson[]>(() => data?.people ?? [], [data]);
  const invalid = people.some((p) => p.stays.some((s) => stayError(drafts[stayKey(s)], s, preferUtc)));

  return {
    data, asking, drafts, setDrafts, endValue, setEndValue, endError,
    blocked: asking && (invalid || !!endError || checkingEnd),
    answers: asking ? buildAnswers(people, drafts, preferUtc) : [],
    endedAt: asking ? endedAt : null,
    loadError,
    reload: () => load(endedAt),
  };
};

/**
 * Who on a closed net is still unanswered, for its "Not confirmed" marks and
 * the Reports menu. One request when the net loads and one when its check-out
 * times change; none for a viewer who can't fix them.
 */
export const useUnconfirmedStays = (
  net: { id: number; status?: string; closed_at?: string | null; actions?: { confirm_stays?: boolean } } | null,
  checkIns: { id: number; status?: string; checked_out_at?: string | null }[],
): { people: LongStayPerson[]; setPeople: (people: LongStayPerson[]) => void } => {
  const [people, setPeople] = useState<LongStayPerson[]>([]);
  const wanted = !!net?.closed_at && (net.status === 'closed' || net.status === 'archived') && !!net.actions?.confirm_stays;
  const signature = wanted ? checkIns.map((c) => `${c.id}:${c.status}:${c.checked_out_at ?? ''}`).join() : '';
  const netId = net?.id;
  const closedAt = net?.closed_at;
  useEffect(() => {
    if (!wanted || !signature || netId == null) { setPeople([]); return undefined; }
    let current = true;
    netApi.getLongStays(netId, null, true)
      .then(({ data }) => { if (current) setPeople(data.people); })
      .catch(() => { if (current) setPeople([]); });
    return () => { current = false; };
  }, [wanted, signature, netId, closedAt]);
  return { people, setPeople };
};
