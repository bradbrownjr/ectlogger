import { useState } from 'react';
import { Box, Stack, Typography } from '@mui/material';
import MemberDialog from '../MemberDialog';
import { ManagementButton, ManagementFeedback } from '../manage/ManagementControls';
import { useManagementData, useManagementMutation } from '../manage/managementRequests';
import CountySheetView from './CountySheetView';
import SheetFields from './SheetFields';
import { countySheetApi, type CountySheet, type CountySheetFields } from '../../../services/api';
import { badLink, rowOfSheet } from '../../../utils/countySheets';

async function loadSheet(id: number) {
  return (await countySheetApi.get(id)).data;
}

// ========== THE TEAM'S COUNTY SHEET, on Manage > Section ==========
// Shown as the section reads it. Most of it comes from the roster, agencies
// and schedules, so only the lines nothing else holds are typed here.
export default function TeamSheetPanel({ teamId }: { teamId: number }) {
  const { data, error: loadError, reload } = useManagementData(teamId, loadSheet, 'Could not load the county sheet.');
  const [saved, setSaved] = useState<CountySheet>();
  const [draft, setDraft] = useState<CountySheetFields>();
  const { busy, error, run, clearError } = useManagementMutation();
  const sheet = saved ?? data;
  const close = () => { setDraft(undefined); clearError(); };
  const save = (action: string, change: { fields?: CountySheetFields; confirm?: boolean }) => void run(action, 'Could not save the county sheet.', async () => {
    setSaved((await countySheetApi.save(teamId, { version: sheet?.version ?? 0, ...change })).data);
    close();
  });

  return (
    <Stack spacing={1.5} component="section">
      <Typography variant="h6" component="h2">County sheet</Typography>
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        {sheet && !sheet.shared ? 'Not shared with the section. Turn on sharing above to send it.' : 'What your section reads about your county.'} The EC, agencies and nets come from the roster, Agencies and your schedules.
      </Typography>
      {!sheet && <ManagementFeedback error={loadError} label="Loading the county sheet" />}
      {sheet && <>
        <CountySheetView row={rowOfSheet(sheet)} />
        {!draft && error && <Typography color="error" role="alert">{error}</Typography>}
        {sheet.may_edit && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
          <ManagementButton variant="outlined" disabled={Boolean(busy)} onClick={() => { clearError(); setDraft(sheet.fields); }}>Edit</ManagementButton>
          <ManagementButton variant="contained" busy={busy === 'confirm'} disabled={Boolean(busy)} onClick={() => save('confirm', { confirm: true })}>Confirm it&apos;s correct</ManagementButton>
        </Box>}
      </>}
      {draft && <MemberDialog title="County sheet" action="Save" maxWidth="sm" busy={Boolean(busy)} error={error}
        disabled={badLink(draft.website) || badLink(draft.meeting_link)} onClose={close}
        onReload={() => { setSaved(undefined); close(); reload(); }} onSubmit={() => save('save', { fields: draft })}>
        <SheetFields value={draft} onChange={setDraft} />
      </MemberDialog>}
    </Stack>
  );
}
