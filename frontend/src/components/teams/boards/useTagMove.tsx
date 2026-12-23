import { useState } from 'react';
import { Alert, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import type { Elsewhere } from '../../../services/teamTagBoards';
import { elsewhereIn, moveQuestion } from '../../../utils/activities';
import { getErrorMessage } from '../../../utils/apiErrors';

interface Question {
  /** Null when they left the other activity after the question was asked. */
  elsewhere: Elsewhere | null;
  kind: 'in' | 'en_route';
  person?: string;
  /** Whether send carries a time somebody typed. */
  timed: boolean;
  /** now: leave the typed time out. */
  send: (movingFrom?: string, now?: boolean) => Promise<void>;
}

// ========== "TAG OUT THERE AND TAG IN HERE?" ==========
/** A person is at one activity at a time. ask() sends a tag, and if the server says they are at another one
 * puts the question up. A yes sends the same tag again, naming the visit the question was about. */
export function useTagMove() {
  const [question, setQuestion] = useState<Question>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  /** person: a name, or nothing for the viewer's own tag. Throws any other error. */
  const ask = async (kind: Question['kind'], person: string | undefined, send: Question['send'], timed = false) => {
    try {
      await send();
    } catch (err) {
      const elsewhere = elsewhereIn(err);
      if (elsewhere === undefined) throw err;
      setError('');
      setQuestion({ elsewhere, kind, person, send, timed });
    }
  };
  // Whoever can't see the other activity can only move them now.
  const nowOnly = Boolean(question?.elsewhere && question.elsewhere.activity === null);
  const yes = async () => {
    if (!question) return;
    setBusy(true);
    setError('');
    try {
      await question.send(question.elsewhere?.reference, nowOnly);
      setQuestion(undefined);
    } catch (err) {
      // Something changed there since: the question is put again as it is now.
      const elsewhere = elsewhereIn(err);
      if (elsewhere === undefined) setError(getErrorMessage(err, 'Could not save the change.'));
      else setQuestion({ ...question, elsewhere });
    } finally {
      setBusy(false);
    }
  };

  const here = question?.kind === 'en_route' ? 'En route' : 'Tag in';
  const held = question?.elsewhere?.held_equipment ?? [];
  const prompt = question && <MemberDialog title={question.elsewhere ? 'Move to this activity?' : `${here} here?`}
    action={question.elsewhere ? 'Move' : here} busy={busy} error={error} onClose={() => setQuestion(undefined)} onSubmit={() => void yes()}>
    <Typography>{moveQuestion(question.elsewhere, question.kind, question.person)}</Typography>
    {nowOnly && question.timed && <Alert severity="info">The move is recorded at the current time, not the time you entered.</Alert>}
    {/* Shows when they hold equipment and the viewer may know it. */}
    {!!held.length && <Typography variant="body2">Holding · {held.join(', ')}</Typography>}
    {question.elsewhere?.equipment_note && <Alert severity="warning">{question.elsewhere.equipment_note}</Alert>}
  </MemberDialog>;
  return { ask, prompt };
}
