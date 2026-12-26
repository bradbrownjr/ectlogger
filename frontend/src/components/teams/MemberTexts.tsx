import { useEffect, useState } from 'react';
import { Alert, Button, Stack, TextField, Typography } from '@mui/material';
import { textingApi, type OwnTexting } from '../../services/api';
import { getErrorMessage } from '../../utils/apiErrors';
import { showNumber } from '../../utils/textNumbers';
import Sensitive, { SensitiveText } from '../shared/Sensitive';
import { Full, recordDate } from './MemberFields';
import TextsAgreement from './TextsAgreement';

// ========== TEXTS FROM ECTLOGGER ==========
// The member's own sign-up for this team's texts (backend teams/texting.py). They agree first, then
// confirm the number with a code; the code is a text too, so it waits until the site can send any.
// Shows nothing while the team offers no texts, unless they have a sign-up to stop.
export default function MemberTexts({ teamId }: { teamId: number }) {
  const [texts, setTexts] = useState<OwnTexting | null>(null);
  const [number, setNumber] = useState('');
  const [agreed, setAgreed] = useState(false);
  const [changing, setChanging] = useState(false);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const show = (data: OwnTexting) => {
    setTexts(data); setAgreed(false); setCode(''); setChanging(false);
    setNumber(showNumber(data.number ?? data.suggested_number));
  };

  useEffect(() => {
    let active = true;
    setTexts(null);
    // A read that fails leaves the section out; the rest of the record still works.
    textingApi.mine(teamId).then(({ data }) => { if (active) show(data); }).catch(() => {});
    return () => { active = false; };
  }, [teamId]);

  if (!texts || (!texts.offered && !texts.agreed_at)) return null;

  const run = async (action: () => Promise<{ data: OwnTexting }>) => {
    setBusy(true); setError('');
    try {
      show((await action()).data);
    } catch (err) {
      setError(getErrorMessage(err, 'Could not save this.'));
    } finally {
      setBusy(false);
    }
  };

  const signingUp = texts.offered && (!texts.agreed_at || changing);
  const current = <Sensitive kind="phone" value={showNumber(texts.number)} />;
  return (
    <Full><Stack spacing={1.5} component="section" aria-label="Texts from ECTLogger">
                                                      <Typography variant="subtitle1" component="h2">Texts from ECTLogger</Typography>

                                                      {/* ========== SIGNING UP, OR CHANGING THE NUMBER ========== */}
                                                      {signingUp && <>
                                                        <Typography variant="body2" sx={{
                                                          color: "text.secondary"
                                                        }}>
                                                          ECTLogger can text you when the team needs people. Okay to text, above, is about teammates texting you from their own phones.
                                                        </Typography>
                                                        {changing && texts.other_teams.length > 0 && <Alert severity="warning">
                                                          A new number also stops texts from {texts.other_teams.join(', ')}. Sign up again on your record there.
                                                        </Alert>}
                                                        <TextsAgreement notice={texts.notice_text ?? ''} number={number} onNumber={setNumber} agreed={agreed} onAgreed={setAgreed}
                                                          busy={busy} onSubmit={() => void run(() => textingApi.agree(teamId, number, texts.notice_version ?? ''))} />
                                                        {changing && <div><Button disabled={busy} onClick={() => show(texts)} sx={{ minHeight: 44 }}>Cancel</Button></div>}
                                                      </>}

                                                      {/* ========== SIGNED UP ========== */}
                                                      {texts.agreed_at && !changing && <>
                                                        {!texts.offered ? <Typography>Texts from this team are turned off. You signed up with {current}.</Typography>
                                                          : texts.confirmed ? <Typography>You get this team&apos;s texts at {current}. You signed up {recordDate(texts.agreed_at)}.</Typography>
                                                            : <Typography>You signed up {recordDate(texts.agreed_at)} with {current}, which isn&apos;t confirmed yet.</Typography>}
                                                        {/* The site's number is still being approved, so not even the code can go out. */}
                                                        {texts.offered && !texts.confirmed && !texts.can_confirm && <Alert severity="info">
                                                          ECTLogger can&apos;t send texts yet. Come back to confirm your number once it can.
                                                        </Alert>}
                                                        {texts.text_start_to && <Alert severity="warning">
                                                          This phone replied STOP to ECTLogger. Text START to <Sensitive kind="phone" value={showNumber(texts.text_start_to)} /> from it, then ask for another code.
                                                        </Alert>}
                                                        {texts.offered && !texts.confirmed && texts.can_confirm && <Stack
                                                          component="form"
                                                          direction="row"
                                                          useFlexGap
                                                          spacing={1}
                                                          onSubmit={(event) => { event.preventDefault(); void run(() => textingApi.confirm(teamId, code)); }}
                                                          sx={{
                                                            flexWrap: "wrap",
                                                            alignItems: "center"
                                                          }}>
                                                          {texts.code_sent && <>
                                                            <TextField label="Code from the text" value={code} disabled={busy} autoComplete="one-time-code" sx={{ width: 200 }}
                                                              onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))} slotProps={{
                                                              htmlInput: { inputMode: 'numeric' }
                                                            }} />
                                                            <Button type="submit" variant="contained" disabled={busy || code.length !== 6} sx={{ minHeight: 44 }}>Confirm</Button>
                                                          </>}
                                                          <Button type="button" variant={texts.code_sent ? 'text' : 'contained'} disabled={busy} sx={{ minHeight: 44 }}
                                                            onClick={() => void run(() => textingApi.sendCode(teamId))}>{texts.code_sent ? 'Send another code' : 'Text me a code'}</Button>
                                                        </Stack>}
                                                        <Stack direction="row" spacing={1}>
                                                          {texts.offered && <Button disabled={busy} onClick={() => { setError(''); setChanging(true); }} sx={{ minHeight: 44 }}>Change number</Button>}
                                                          <Button color="error" disabled={busy} onClick={() => void run(() => textingApi.stop(teamId))} sx={{ minHeight: 44 }}>Stop texts</Button>
                                                        </Stack>
                                                      </>}
                                                      {texts.texts_from && <Typography variant="body2" sx={{
                                                        color: "text.secondary"
                                                      }}>
                                                        Texts come from <Sensitive kind="phone" value={showNumber(texts.texts_from)} />.
                                                      </Typography>}
                                                      {error && <Alert severity="error" onClose={() => setError('')}><SensitiveText text={error} /></Alert>}
                                                    </Stack></Full>
  );
}
