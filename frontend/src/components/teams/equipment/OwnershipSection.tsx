import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert, Box, Button, Chip, CircularProgress, Paper, Stack, Typography } from '@mui/material';
import MoreMenu from '../../shared/MoreMenu';
import { stripedRows } from '../manage/ManagementControls';
import { useManagementMutation } from '../manage/managementRequests';
import { AcquisitionDialog, DonationDialog, OwnershipDialog, type OwnershipMode } from './OwnershipDialogs';
import {
  teamOwnerApi, teamOwnershipApi, type TeamAssetDetail, type TeamAssetOwnership, type TeamLibraryPerson, type TeamOwnershipEvent,
  type TeamOwnershipResult,
} from '../../../services/api';
import { getErrorMessage } from '../../../utils/apiErrors';
import { blobErrorMessage, saveBlob } from '../../../utils/teamExport';
import { libraryDate } from '../../../utils/teamLibrary';
import {
  acquisitionFacts, donationStatusLines, donorName, eventDetail, eventSource, eventTitle, INVENTORY_NOTE, isReplaced, mayAddDonation,
  moneyText,
} from '../../../utils/teamOwnership';

const panelPadding = { p: { xs: 2, sm: 3 } };

type Dialog =
  | { type: 'acquisition' }
  | { type: 'ownership'; mode: OwnershipMode; event?: TeamOwnershipEvent }
  | { type: 'donation'; event: TeamOwnershipEvent };

// ========== OWNERSHIP AND VALUE (an item's page, equipment staff only) ==========
// How the item came in, what it cost and is worth, who owns it now and who owned it before, with each
// row's document and donation details. Team administrators and equipment managers only: the server sends
// none of it to anyone else (`asset.actions.see_ownership`). A row is never edited: a correction is a new
// row that names the one it replaces, and the replaced one stays, struck through.
export default function OwnershipSection({ teamId, asset, onChanged }: {
  teamId: number;
  asset: TeamAssetDetail;
  /** Reload the item: its owner, retired state and version change with every ownership write. */
  onChanged: () => void;
}) {
  const navigate = useNavigate();
  const [ownership, setOwnership] = useState<TeamAssetOwnership>();
  const [members, setMembers] = useState<TeamLibraryPerson[]>([]);
  const [error, setError] = useState('');
  const [dialog, setDialog] = useState<Dialog>();
  const [attachTo, setAttachTo] = useState<number>();
  const fileInput = useRef<HTMLInputElement>(null);
  const action = useManagementMutation();
  const manage = asset.actions.manage_ownership;

  const load = useCallback(() => {
    teamOwnershipApi.history(teamId, asset.id).then(({ data }) => { setOwnership(data); setError(''); })
      .catch((err) => setError(getErrorMessage(err, 'Could not load the ownership history.')));
  }, [teamId, asset.id, asset.version]);
  useEffect(() => { load(); }, [load]);
  // The roster people a donation may name: the same list the owner form uses.
  useEffect(() => {
    if (!manage) return;
    teamOwnerApi.list(teamId).then(({ data }) => setMembers(data.member_choices ?? [])).catch(() => undefined);
  }, [teamId, manage]);

  const saved = (result: TeamOwnershipResult) => { setOwnership(result.ownership); onChanged(); };
  const reloadAll = () => { load(); onChanged(); };
  const closeDialog = () => { setDialog(undefined); action.clearError(); };

  // ---------- A row's document: private, so it is fetched with the sign-in header ----------
  const openDocument = (event: TeamOwnershipEvent) => void action.run(`doc-${event.id}`, 'Could not download the document.', async () => {
    try {
      const response = await teamOwnershipApi.downloadDocument(teamId, asset.id, event.id);
      saveBlob(response.data, event.document?.file_name ?? 'document');
    } catch (err) {
      throw new Error(await blobErrorMessage(err, 'Could not download the document.'));
    }
  });
  const attach = (file: File | undefined) => {
    const eventId = attachTo;
    setAttachTo(undefined);
    if (!file || eventId == null) return;
    void action.run(`attach-${eventId}`, 'Could not attach the document.', async () => {
      saved((await teamOwnershipApi.uploadDocument(teamId, asset.id, eventId, file)).data);
    });
  };

  // ---------- Marking the letter sent and Form 8282 filed: today's date, cleared by the same button's second use ----------
  const mark = (event: TeamOwnershipEvent, which: 'letter' | 'form') => void action.run(`${which}-${event.id}`, 'Could not record it.', async () => {
    const donation = event.donation;
    if (!donation) return;
    if (which === 'letter') await teamOwnershipApi.markAcknowledgmentSent(teamId, asset.id, event.id, donation.version);
    else await teamOwnershipApi.markForm8282Filed(teamId, asset.id, event.id, donation.version);
    reloadAll();
  });

  const a = asset.acquisition;
  const facts = a ? acquisitionFacts(a) : [];
  const current = ownership?.owner ?? asset.owner;

  return (
    <Paper component="section" aria-label="Ownership and value" sx={panelPadding}>
      <Stack
        direction="row"
        useFlexGap
        sx={{
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          columnGap: 1
        }}>
        <Typography variant="h6" component="h2">Ownership and value</Typography>
        {a?.inventory_overdue && <Chip size="small" color="warning" label="Inventory due" />}
      </Stack>
      {error && <Alert severity="error" sx={{ mt: 1 }}>{error}</Alert>}
      {action.error && <Alert severity="error" sx={{ mt: 1 }} onClose={action.clearError}>{action.error}</Alert>}
      {!ownership && !error && <CircularProgress aria-label="Loading the ownership history" size={24} sx={{ mt: 1 }} />}

      {/* ========== THE FACTS: how it came in, cost, value, insurance, grant details ========== */}
      {a && facts.length === 0 && <Typography
        sx={{
          color: "text.secondary",
          mt: 1
        }}>Nothing recorded about how it came in or what it is worth.</Typography>}
      {a && facts.length > 0 && <Box component="dl" sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'max-content 1fr' }, columnGap: 3, rowGap: { xs: 0.5, sm: 0.25 }, m: 0, mt: 1 }}>
        {facts.map((f) => <Box key={f.label} sx={{ display: 'contents' }}>
          <Typography
            component="dt"
            variant="body2"
            sx={{
              color: "text.secondary",
              mt: { xs: 0.5, sm: 0 }
            }}>{f.label}</Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0, overflowWrap: 'anywhere' }}>{f.value}</Typography>
        </Box>)}
      </Box>}
      {a?.inventory_overdue && <Typography
        variant="body2"
        sx={{
          color: "warning.main",
          mt: 1
        }}>
        {a.last_inventory_on ? `Last counted ${libraryDate(a.last_inventory_on)}.` : 'Never counted.'} {INVENTORY_NOTE}
      </Typography>}

      {/* ========== ACTIONS ========== */}
      {manage && ownership && <Stack
        direction="row"
        useFlexGap
        sx={{
          flexWrap: "wrap",
          gap: 1,
          mt: 2
        }}>
        <Button variant="outlined" sx={{ minHeight: 44 }} onClick={() => setDialog({ type: 'acquisition' })}>Edit details</Button>
        {/* Shows for an item with no owner row yet. */}
        <MoreMenu describedAs="More for ownership" items={[
          !ownership.disposed && !current && { label: 'Set the owner', onClick: () => setDialog({ type: 'ownership', mode: 'acquire' }) },
          !ownership.disposed && Boolean(current) && { label: 'Transfer ownership', onClick: () => setDialog({ type: 'ownership', mode: 'transfer' }) },
          !ownership.disposed && { label: 'Record disposal', danger: true, onClick: () => setDialog({ type: 'ownership', mode: 'dispose' }) },
        ]} />
      </Stack>}
      {ownership?.restore_blocked && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          mt: 1
        }}>{ownership.restore_blocked}</Typography>}

      {/* ========== OWNERSHIP HISTORY: newest first; a corrected row stays, struck through ========== */}
      {ownership && <>
        <Typography variant="subtitle1" component="h3" sx={{ mt: 2 }}>Ownership history</Typography>
        {ownership.events.length === 0
          ? <Typography sx={{
          color: "text.secondary"
        }}>No owner recorded yet.</Typography>
          : <Box component="ul" sx={stripedRows}>
            {ownership.events.map((event) => <Box component="li" key={event.id}>
              <Box sx={isReplaced(event) ? { textDecoration: 'line-through', color: 'text.secondary' } : undefined}>
                <Typography
                  sx={{
                    fontWeight: "medium",
                    overflowWrap: 'anywhere'
                  }}>{eventTitle(event)}</Typography>
                {eventDetail(event) && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>{eventDetail(event)}</Typography>}
                {event.note && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{event.note}</Typography>}
              </Box>
              {eventSource(event) && <Typography variant="body2" component="p" sx={{
                color: "text.secondary"
              }}>{eventSource(event)}</Typography>}

              {/* ---------- The row's document: a transfer memo, a bill of sale ---------- */}
              {event.document && <Stack
                direction="row"
                useFlexGap
                spacing={1}
                sx={{
                  alignItems: "center",
                  flexWrap: "wrap"
                }}>
                <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>Document: {event.document.file_name}</Typography>
                <Button size="small" sx={{ minHeight: 44 }} disabled={Boolean(action.busy)} onClick={() => openDocument(event)}>Download</Button>
              </Stack>}

              {/* ---------- Donation details, with the letter and Form 8282 steps ---------- */}
              {event.donation && <Box sx={{ mt: 0.5 }}>
                <Typography variant="body2">
                  Donated by {donorName(event.donation)}, received {libraryDate(event.donation.received_on)}: {event.donation.description}
                </Typography>
                {(event.donation.condition || event.donation.stated_value_cents != null) && <Typography variant="body2" sx={{
                  color: "text.secondary"
                }}>
                  {[event.donation.condition ? `Condition: ${event.donation.condition}` : '',
                    event.donation.stated_value_cents != null ? `Donor stated ${moneyText(event.donation.stated_value_cents)}` : ''].filter(Boolean).join(' · ')}
                </Typography>}
                {donationStatusLines(event.donation).map((line) => <Typography key={line.text} variant="body2" color={line.warn ? 'warning.main' : 'text.secondary'}>{line.text}</Typography>)}
              </Box>}

              {/* ---------- This row's buttons ---------- */}
              {manage && <Stack
                direction="row"
                useFlexGap
                sx={{
                  flexWrap: "wrap",
                  gap: 1,
                  mt: 0.5
                }}>
                <MoreMenu describedAs={`More for this entry, ${eventTitle(event)}`} disabled={Boolean(action.busy)} items={[
                  !event.document && !isReplaced(event) && { label: 'Attach a document', onClick: () => { setAttachTo(event.id); fileInput.current?.click(); } },
                  mayAddDonation(event, a?.acquired_how) && { label: 'Add donation details', onClick: () => setDialog({ type: 'donation', event }) },
                  Boolean(event.donation) && { label: 'Edit donation details', onClick: () => setDialog({ type: 'donation', event }) },
                  Boolean(event.donation?.letter_available) && { label: 'Print acknowledgment letter',
                    onClick: () => navigate(`/teams/${teamId}/equipment/${asset.id}/ownership/${event.id}/letter`) },
                  Boolean(event.donation?.letter_available && !event.donation.acknowledgment_sent_on) && { label: 'Mark letter sent', onClick: () => mark(event, 'letter') },
                  Boolean(event.donation?.form_8282_due_on && !event.donation.form_8282_filed_on) && { label: 'Mark Form 8282 filed', onClick: () => mark(event, 'form') },
                  !isReplaced(event) && { label: 'Correct', onClick: () => setDialog({ type: 'ownership', mode: 'correct', event }) },
                ]} />
              </Stack>}
            </Box>)}
          </Box>}
      </>}
      <input ref={fileInput} type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" hidden
        onChange={(e) => { attach(e.target.files?.[0]); e.target.value = ''; }} aria-label="Choose a document to attach" />

      {/* ========== DIALOGS ========== */}
      {dialog?.type === 'acquisition' && <AcquisitionDialog teamId={teamId} asset={asset} onClose={closeDialog} onSaved={reloadAll} />}
      {ownership && dialog?.type === 'ownership' && <OwnershipDialog teamId={teamId} asset={asset} mode={dialog.mode} event={dialog.event}
        ownerChoices={ownership.owner_choices} currentOwnerId={ownership.owner?.id ?? null} onClose={closeDialog} onSaved={saved} />}
      {dialog?.type === 'donation' && <DonationDialog teamId={teamId} asset={asset} event={dialog.event} donation={dialog.event.donation ?? undefined}
        memberChoices={members} onClose={closeDialog} onSaved={reloadAll} />}
    </Paper>
  );
}
