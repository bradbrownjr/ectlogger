import { useEffect, useState } from 'react';
import { Alert, Box, Checkbox, FormControlLabel, LinearProgress, Link, Stack, Typography } from '@mui/material';
import { teamCalloutApi, type TextPreview, type TextPreviewInput } from '../../../services/teamCallouts';
import { getErrorMessage } from '../../../utils/apiErrors';
import { textCost, WITHOUT_TEXT } from '../../../utils/callouts';
import { SUPPORT_PAGE } from '../../../utils/support';
import { personLabel } from '../../../utils/tagBoard';

const TYPING_MS = 500;
const people = (n: number) => (n === 1 ? '1 person' : `${n} people`);

// ========== ALSO TEXT PEOPLE ==========
// Off each time. Ticking it shows the exact text, who gets none and what it costs, from the server
// (backend teams/callout_texts.py), which works it all out again when the deployment is saved.
// ask: what is about to be saved, or null while something it needs is still blank.
export default function AlsoText({ teamId, ask, label = 'Also text people', checked, onChange }: {
  teamId: number; ask: TextPreviewInput | null; label?: string; checked: boolean; onChange: (checked: boolean) => void;
}) {
  const [shown, setShown] = useState<TextPreview>();
  const [error, setError] = useState('');
  const wanted = checked && ask ? JSON.stringify(ask) : '';
  useEffect(() => {
    setShown(undefined);
    setError('');
    if (!wanted) return undefined;
    let active = true;
    const timer = window.setTimeout(() => {
      teamCalloutApi(teamId).previewText(JSON.parse(wanted) as TextPreviewInput)
        .then(({ data }) => { if (active) setShown(data); })
        .catch((err) => { if (active) setError(getErrorMessage(err, 'Could not work out the text.')); });
    }, TYPING_MS);
    return () => { active = false; window.clearTimeout(timer); };
  }, [teamId, wanted]);

  const short = shown && shown.count > shown.left;
  return (
    <Box>
      <FormControlLabel control={<Checkbox checked={checked} onChange={(event) => onChange(event.target.checked)} />} label={label} sx={{ minHeight: 44 }} />
      {checked && <Stack spacing={1} sx={{ pl: { sm: 4 } }}>
        {!ask && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Fill in the title and who it goes to, and the text is shown here.</Typography>}
        {ask && !shown && !error && <LinearProgress aria-label="Working out the text" />}
        {error && <Alert severity="error">{error}</Alert>}
        {shown && <>
          <Box component="blockquote" sx={{ m: 0, p: 1.5, borderLeft: 4, borderColor: 'primary.main', bgcolor: 'action.hover', overflowWrap: 'anywhere' }}>{shown.body}</Box>
          <Typography variant="body2">{shown.count ? `${people(shown.count)} will get this text.` : 'Nobody here will get a text.'}{shown.without.length > 0 && ' Call the others.'}</Typography>
          {shown.without.length > 0 && <Box component="details">
            <Typography component="summary" variant="body2" sx={{ cursor: 'pointer', py: 0.5 }}>No text for {people(shown.without.length)}</Typography>
            <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
              {shown.without.map((person) => <Typography component="li" variant="body2" key={person.membership_id}>{personLabel(person)}: {WITHOUT_TEXT[person.reason]}</Typography>)}
            </Box>
          </Box>}
          {short ? <Alert severity="warning">This needs {shown.count} texts, and {shown.left} are left this month. Clear {label}, and call them.</Alert>
            : shown.count > 0 && <Alert severity="info">
              {textCost(shown.cost)}
              {/* A new tab, so what is typed here isn't lost. */}
              {shown.support_open && <> If ECTLogger helps your team, please consider a <Link href={SUPPORT_PAGE} target="_blank" rel="noopener">donation</Link> toward its costs.</>}
            </Alert>}
        </>}
      </Stack>}
    </Box>
  );
}
