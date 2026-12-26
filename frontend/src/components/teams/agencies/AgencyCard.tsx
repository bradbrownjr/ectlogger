import { Box, Card, CardActions, CardContent, Chip, Stack, Typography } from '@mui/material';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import UnarchiveOutlinedIcon from '@mui/icons-material/UnarchiveOutlined';
import PersonAddAltOutlinedIcon from '@mui/icons-material/PersonAddAltOutlined';
import CardActionButton from '../../CardActionButton';
import ContactLink from '../../shared/ContactLink';
import { SensitiveText } from '../../shared/Sensitive';
import TitleLink from '../../shared/TitleLink';
import type { TeamAgency, TeamAgencyContact } from '../../../services/api';
import { personLabel } from '../../../utils/tagBoard';
import { agencyKindLabel, agreementLine, CONTACT_ROLE_LABELS, contactHeading } from '../../../utils/teamAgencies';

// ========== ONE CONTACT ROW ==========
// Name and title, the primary or alternate chip, and the staff's Edit button on one line; phones and the
// email under it as tap links. The note shows only when the server sent it (agency staff).
function ContactRow({ contact, manage, onEdit }: {
  contact: TeamAgencyContact; manage: boolean; onEdit: () => void;
}) {
  const { phone, phone_alt: phoneAlt, email } = contact;
  return (
    <Box component="li" sx={{ py: 0.75, '&:not(:last-of-type)': { borderBottom: 1, borderColor: 'divider' } }}>
      <Box sx={{ display: 'flex', alignItems: 'flex-start', columnGap: 1, minWidth: 0 }}>
        {/* The name and its chips wrap among themselves, so Edit stays at the right of the first line. */}
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1, flex: 1, minWidth: 0, pt: 0.5 }}>
          <Typography sx={{ fontWeight: 500, minWidth: 0, overflowWrap: 'anywhere' }}>
            <TitleLink onClick={manage ? onEdit : undefined}>{contactHeading(contact)}</TitleLink>
          </Typography>
          {contact.contact_role && <Chip size="small" variant="outlined" label={CONTACT_ROLE_LABELS[contact.contact_role]}
            color={contact.contact_role === 'primary' ? 'primary' : 'default'} sx={{ flexShrink: 0 }} />}
          {contact.may_activate && <Chip size="small" variant="outlined" label="May activate" sx={{ flexShrink: 0 }} />}
        </Box>
        {/* Agency staff only. Remove contact is in the form this opens. */}
        {manage && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${contact.name}`} onClick={onEdit} />}
      </Box>
      {(phone || phoneAlt || email) && <Stack
        direction="row"
        useFlexGap
        sx={{
          flexWrap: "wrap",
          columnGap: 1.5,
          minWidth: 0
        }}>
        {phone && <ContactLink kind="phone" value={phone} />}
        {phoneAlt && <ContactLink kind="phone" value={phoneAlt} />}
        {email && <ContactLink kind="email" value={email} />}
      </Stack>}
      {contact.notes && <Typography
        variant="body2"
        sx={{
          color: "text.secondary",
          overflowWrap: 'anywhere',
          whiteSpace: 'pre-wrap'
        }}>{contact.notes}</Typography>}
    </Box>
  );
}

// ========== ACTIVATING THE TEAM ==========
// Who there may activate the team, what it may do for them, who it reports to and which of the team's
// people may accept a request. Each line shows only when it is recorded; a record, not a permission.
function Activation({ agency }: { agency: TeamAgency }) {
  const lines = [
    // The contacts marked "May activate" are above; this is anyone else, in words.
    { label: 'May activate the team', text: agency.activation_by },
    { label: 'What the team may do', text: agency.mission_scope },
    { label: 'Reports to', text: agency.reporting_chain },
    // The server sends names only to someone who may see the team's directory.
    { label: 'May accept a request', text: agency.acceptors?.map(personLabel).join(', ') },
  ].filter((line) => line.text);
  if (!lines.length) return null;
  return (
    <Box component="dl" sx={{ m: 0, mt: 1, pt: 1, borderTop: 1, borderColor: 'divider' }}>
      {lines.map(({ label, text }) => <Box key={label} sx={{ mb: 0.5 }}>
        <Typography component="dt" variant="body2" sx={{
          color: "text.secondary"
        }}>{label}</Typography>
        <Typography component="dd" variant="body2" sx={{ m: 0, overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}><SensitiveText text={text} /></Typography>
      </Box>)}
    </Box>
  );
}

// ========== AGENCY CARD ==========
// Name, type chip, the agreement line (staff), the note (staff), then the contacts. Staff get the
// footer actions, ordered neutral, destructive, then the main action (DESIGN.md "Card Action Buttons").
export default function AgencyCard({ agency, manage, onEdit, onArchive, onRestore, onAddContact, onEditContact }: {
  agency: TeamAgency;
  manage: boolean;
  onEdit: () => void;
  onArchive: () => void;
  onRestore: () => void;
  onAddContact: () => void;
  onEditContact: (contact: TeamAgencyContact) => void;
}) {
  const agreement = agreementLine(agency);
  const open = !agency.archived;
  return (
    <Card variant="outlined" sx={{ display: 'flex', flexDirection: 'column', width: '100%', opacity: open ? 1 : 0.75 }}>
      <CardContent sx={{ flex: '1 1 auto', pb: 1 }}>
        <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1, flexWrap: 'wrap', mb: 0.5 }}>
          <Typography variant="h6" component="h2" sx={{ flex: '1 1 auto', minWidth: 0, overflowWrap: 'anywhere', lineHeight: 1.3 }}>
            <TitleLink onClick={manage && open ? onEdit : undefined}>{agency.name}</TitleLink>
          </Typography>
          <Chip size="small" label={agencyKindLabel(agency.kind)} />
          {!open && <Chip size="small" variant="outlined" label="Archived" />}
        </Box>
        {/* Staff only: the server sends the agreement and note to agency staff alone. */}
        {agreement.text && <Typography variant="body2" color={agreement.due ? 'warning.main' : 'text.secondary'}>{agreement.text}</Typography>}
        {agency.notes && <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            overflowWrap: 'anywhere',
            whiteSpace: 'pre-wrap'
          }}>{agency.notes}</Typography>}
        {agency.contacts.length
          ? <Box component="ul" sx={{ listStyle: 'none', m: 0, mt: 1, p: 0 }}>
            {agency.contacts.map((contact) => <ContactRow key={contact.id} contact={contact} manage={manage && open}
              onEdit={() => onEditContact(contact)} />)}
          </Box>
          : <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 1
          }}>No contacts yet.</Typography>}
        <Activation agency={agency} />
      </CardContent>
      {/* ========== CARD ACTIONS: agency staff only ========== */}
      {manage && <CardActions disableSpacing sx={{ flexWrap: 'wrap', justifyContent: 'space-between', gap: 0.5, pt: 0 }}>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
          {open ? <>
            <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip="Edit the agency" onClick={onEdit} />
            <CardActionButton icon={<ArchiveOutlinedIcon />} label="Archive" tooltip="Archive the agency" color="error" onClick={onArchive} />
            <CardActionButton icon={<PersonAddAltOutlinedIcon />} label="Add contact" color="primary" onClick={onAddContact} />
          </> : <CardActionButton icon={<UnarchiveOutlinedIcon />} label="Restore" tooltip="Restore the agency" color="primary" onClick={onRestore} />}
        </Box>
      </CardActions>}
    </Card>
  );
}
