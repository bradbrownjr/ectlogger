import { Box, Card, CardContent, Checkbox, Chip, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material';
import type { TeamMemberResponse } from '../../services/api';
import { askedText } from '../../utils/teamAskUpdate';
import { DEPLOYMENT_LABELS, memberLabel } from '../../utils/teams';
import { backgroundChip } from '../../utils/teamBackgroundCheck';
import { rosterTrainingChips, rosterTrainingLevel } from '../../utils/teamTraining';
import Sensitive from '../shared/Sensitive';
import TitleLink from '../shared/TitleLink';
import { MemberBadges, recordDate } from './MemberFields';

// The name keeps a touch-sized target in the table and on a phone.
const nameTarget = { display: 'inline-flex', alignItems: 'center', minHeight: 44 };

const titleText = (member: TeamMemberResponse) => member.titles?.join(', ') ?? '';

// Last confirmed, plus the review state once the team has a review period (the API sends review_status
// only then, so a team with none reads exactly as before).
// Empty when there is nothing to say, so a phone row leaves the line out.
const confirmedCell = (member: TeamMemberResponse) => [member.last_confirmed_at ? recordDate(member.last_confirmed_at) : '',
  member.review_status === 'overdue' ? 'review overdue' : member.review_status === 'due' ? 'review due soon' : '', askedText(member)].filter(Boolean).join(' · ');

const deploymentCell = (member: TeamMemberResponse) => member.deployment && member.deployment !== 'unknown'
  ? memberLabel(DEPLOYMENT_LABELS, member.deployment) : '';
const NotRecorded = () => <Typography variant="body2" component="span" sx={{
  color: "text.secondary"
}}>Not recorded</Typography>;

// Training chips beside the stage (staff, once the team has chosen its training): the Task Book level
// ("Basic", when one is signed), "Missing 2", "Due soon". Once the team asks for a background check, a
// record that still needs one carries its step ("Background check: Sent").
function Badges({ member }: { member: TeamMemberResponse }) {
  const chips = rosterTrainingChips(member);
  const level = rosterTrainingLevel(member);
  const background = backgroundChip(member);
  return (
    <Stack direction="row" useFlexGap spacing={0.5} sx={{
      flexWrap: "wrap"
    }}>
      <MemberBadges member={member} />
      {level && <Chip size="small" color="primary" variant="outlined" label={level} aria-label={`Task Book level: ${level}`} />}
      {chips.map((label) => <Chip key={label} size="small" color="warning" variant="outlined" label={label} />)}
      {background && <Chip size="small" color="warning" variant="outlined" label={background} />}
    </Stack>
  );
}

// Each value goes through Sensitive, which hides it in Public mode.
function ContactList({ email, phones, empty }: { email?: string | null; phones: (string | null | undefined)[]; empty?: string }) {
  const parts = [
    email ? <Sensitive key="email" kind="email" value={email} /> : null,
    ...phones.map((phone, index) => (phone ? <Sensitive key={`phone-${index}`} kind="phone" value={phone} /> : null)),
  ].filter(Boolean);
  if (!parts.length) return <>{empty}</>;
  return <>{parts.map((part, index) => <span key={index}>{index > 0 && ' · '}{part}</span>)}</>;
}

// Email and phone numbers arrive only when the member shares them with this viewer.
function ContactCell({ member }: { member: TeamMemberResponse }) {
  return <ContactList email={member.email} phones={[member.phone_cell, member.phone_home]} empty="Not shared" />;
}

// ========== ROSTER TABLE AND PHONE LIST ==========
// Columns appear only when the API sent the field, so each viewer sees exactly what they may read.
export default function RosterList({ members, staff, profilePath, reasons, selection }: {
  members: TeamMemberResponse[];
  /** Station search (staff): why each member is in their group, by membership id. Adds a column. */
  reasons?: Map<number, string>;
  /** True for roster staff (actions.see_full_roster): adds the staff columns. */
  staff: boolean;
  profilePath: (member: TeamMemberResponse) => string;
  /** Roster staff: ticked records, for actions on several at once. Only records they manage get a box. */
  selection?: { ids: ReadonlySet<number>; onChange: (ids: number[], on: boolean) => void };
}) {
  const has = (field: keyof TeamMemberResponse) => members.some((member) => member[field] !== undefined);
  const showTitle = has('titles');
  const showUnit = has('unit_number');
  const showCallsign = has('callsign');
  // Teammates see contact details only for members who share them; staff read them on the profile.
  const showContact = !staff;
  const showDeployment = staff && has('deployment');
  const showConfirmed = staff && has('last_confirmed_at');
  const showBadges = staff && has('stage');
  const selectable = selection ? members.filter((member) => member.actions.manage).map((member) => member.id) : [];
  const ticked = selectable.filter((id) => selection?.ids.has(id)).length;
  const box = (member: TeamMemberResponse) => member.actions.manage && <Checkbox checked={Boolean(selection?.ids.has(member.id))}
    onChange={(event) => selection?.onChange([member.id], event.target.checked)}
    slotProps={{ input: { 'aria-label': `Select ${member.name || 'Unnamed'}` } }} />;
  const boxAll = <Checkbox checked={selectable.length > 0 && ticked === selectable.length} indeterminate={ticked > 0 && ticked < selectable.length}
    disabled={!selectable.length} onChange={(event) => selection?.onChange(selectable, event.target.checked)}
    slotProps={{ input: { 'aria-label': 'Select everyone listed' } }} />;

  return (
    <>
      {/* ========== ROSTER LIST 1: Table (md and wider) ========== */}
      <TableContainer sx={{ display: { xs: 'none', md: 'block' } }}>
        <Table size="small">
          <TableHead><TableRow>
            {selection && <TableCell padding="checkbox">{boxAll}</TableCell>}
            <TableCell>Name</TableCell>
            {showCallsign && <TableCell>Callsign</TableCell>}
            {showTitle && <TableCell>Title</TableCell>}
            {showUnit && <TableCell>Unit number</TableCell>}
            {showBadges && <TableCell>Status and participation</TableCell>}
            {showDeployment && <TableCell>Deployment</TableCell>}
            {showConfirmed && <TableCell>Last confirmed</TableCell>}
            {showContact && <TableCell>Contact</TableCell>}
            {reasons && <TableCell>Why</TableCell>}
          </TableRow></TableHead>
          <TableBody>{members.map((member) => (
            <TableRow key={member.id} hover selected={selection?.ids.has(member.id)}>
              {selection && <TableCell padding="checkbox">{box(member)}</TableCell>}
              <TableCell>
                <TitleLink to={profilePath(member)} fontWeight={500} sx={nameTarget}>{member.name || 'Unnamed'}</TitleLink>
              </TableCell>
              {showCallsign && <TableCell>{member.callsign}</TableCell>}
              {showTitle && <TableCell>{titleText(member)}</TableCell>}
              {showUnit && <TableCell>{member.unit_number ?? ''}</TableCell>}
              {showBadges && <TableCell><Badges member={member} /></TableCell>}
              {showDeployment && <TableCell>{deploymentCell(member) || <NotRecorded />}</TableCell>}
              {showConfirmed && <TableCell>{confirmedCell(member) || <NotRecorded />}</TableCell>}
              {showContact && <TableCell sx={{ overflowWrap: 'anywhere' }}><ContactCell member={member} /></TableCell>}
              {reasons && <TableCell sx={{ overflowWrap: 'anywhere' }}>{reasons.get(member.id) ?? ''}</TableCell>}
            </TableRow>
          ))}</TableBody>
        </Table>
      </TableContainer>
      {/* ========== ROSTER LIST 2: Phone rows (below md) ========== */}
      <Stack spacing={1} sx={{ display: { xs: 'flex', md: 'none' } }}>
        {selection && selectable.length > 0 && <Box sx={{ display: 'flex', alignItems: 'center' }}>{boxAll}<Typography variant="body2">Select all</Typography></Box>}
        {members.map((member) => (
          <Card variant="outlined" key={member.id}>
            <CardContent sx={{ overflowWrap: 'anywhere', py: 1, '&:last-child': { pb: 1.5 } }}>
              <Box sx={{ display: 'flex', alignItems: 'center', ml: selection && member.actions.manage ? -1.25 : 0 }}>
                {selection && box(member)}
                <TitleLink to={profilePath(member)} fontWeight={500} sx={nameTarget}>{member.name || 'Unnamed'}</TitleLink>
              </Box>
              <Typography variant="body2" sx={{
                color: "text.secondary"
              }}>
                {[member.callsign, titleText(member), member.unit_number != null ? `Unit ${member.unit_number}` : ''].filter(Boolean).join(' · ') || 'No callsign'}
              </Typography>
              {showBadges && <Box sx={{ mt: 1 }}><Badges member={member} /></Box>}
              {showDeployment && deploymentCell(member) && <Typography variant="body2" sx={{ mt: 1 }}>Deployment: {deploymentCell(member)}</Typography>}
              {showConfirmed && confirmedCell(member) && <Typography variant="body2">Last confirmed: {confirmedCell(member)}</Typography>}
              {showContact && <Typography variant="body2" sx={{ mt: 1 }}><ContactCell member={member} /></Typography>}
              {/* Shows while the station search is on: why the member is in this group. */}
              {reasons?.get(member.id) && <Typography
                variant="body2"
                sx={{
                  color: "text.secondary",
                  mt: 1
                }}>{reasons.get(member.id)}</Typography>}
            </CardContent>
          </Card>
        ))}
      </Stack>
    </>
  );
}
