import { Fragment } from 'react';
import { Box } from '@mui/material';
import ContactLink from '../../shared/ContactLink';
import Sensitive from '../../shared/Sensitive';
import type { HamExtension } from '../../../services/teamContacts';

/** Too long for a phone's column, so it may break after a dot. */
const packetAddress = (address: string) =>
  address.split(/(?<=\.)/).map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>);

/** The label level with the link and its button, in the same size of text. */
function LinkLine({ label, kind, value, person }: { label: string; kind: 'email' | 'phone'; value: string; person: string }) {
  return <Box component="span" sx={{ display: 'inline-flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1, maxWidth: '100%', '& a': { fontSize: 'inherit' } }}>
    {label}: <ContactLink kind={kind} value={value} person={person} />
  </Box>;
}

// ========== HOW TO REACH A STATION, A DESK OR A MEMBER ==========
// One line each, for what is given. Spans, so they also fit the county sheet and the binder.
// printing shows what Public mode hides on screen, and prints no links.
export default function ReachLines({ emails = [], phones = [], winlink, packet, extensions, person, printing = false }: {
  emails?: (string | null)[];
  /** Label and number: ['Cell', '207-555-0100']. */
  phones?: [string, string | null][];
  winlink: string | null;
  packet: string | null;
  extensions: HamExtension[] | null;
  /** Whose they are, for the call and email buttons. */
  person: string;
  printing?: boolean;
}) {
  return <>
    {emails.map((email) => email && <span key={email}>{printing ? `Email: ${email}` : <LinkLine label="Email" kind="email" value={email} person={person} />}</span>)}
    {phones.map(([label, phone]) => phone && <span key={label}>{printing ? `${label}: ${phone}`
      : <LinkLine label={label} kind="phone" value={phone} person={label === 'Phone' ? person : `${person}, ${label.toLowerCase()}`} />}</span>)}
    {winlink && <span>Winlink: {printing ? winlink : <Sensitive kind="email" value={winlink} />}</span>}
    {packet && <span>Packet BBS: {packetAddress(packet)}</span>}
    {extensions?.map(({ service, extension }) => <span key={`${service}:${extension}`}>{service}: {printing ? extension
      : <Sensitive kind="phone" value={extension} />}</span>)}
  </>;
}
