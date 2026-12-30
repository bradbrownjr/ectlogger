import type { ReactNode } from 'react';
import { Box, Link, Typography } from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import Sensitive from '../../shared/Sensitive';
import PostOfficeView from '../postOffices/PostOfficeView';
import TeamStationView from '../postOffices/TeamStationView';
import { countyPostOffices, countyStations } from '../../../utils/postOffices';
import SiteRadioLines from '../SiteRadioLines';
import type { SectionCountyRow, SiteRadio, TeamSectionPerson } from '../../../services/api';
import { confirmedDay, isEc, NOT_SHARED, NOT_STATED, personLine, SECTION_FIELDS, SHEET_FIELDS } from '../../../utils/countySheets';
import { sharesText } from '../../../utils/siteRadio';
import { BACKUP_POWER_LABELS } from '../../../utils/teamLocations';

// ---------- One line of the sheet: what it is, and what it says ----------
function Line({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box data-pdf-avoid-break sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '190px 1fr' }, columnGap: 2, py: 0.75, borderBottom: 1, borderColor: 'divider' }}>
      <Typography component="dt" variant="body2" sx={{
        color: "text.secondary"
      }}>{label}</Typography>
      <Typography component="dd" sx={{ m: 0, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{children || <Box component="span" sx={{ color: 'text.secondary' }}>{NOT_STATED}</Box>}</Typography>
    </Box>
  );
}

// ---------- The EC or an alternate. Contact details only with that person's consent ----------
function Leader({ person, printing }: { person: TeamSectionPerson; printing: boolean }) {
  const { contact } = person;
  const hide = (kind: 'email' | 'phone', value: string) => (printing ? value : <Sensitive kind={kind} value={value} />);
  const phones = [contact?.phone_cell, contact?.phone_home].filter((phone): phone is string => Boolean(phone));
  return <Line label={isEc(person) ? 'EC' : 'Alternate'}>
    {personLine(person)} ({person.titles.join(', ')}){'\n'}
    {contact ? <>Email: {contact.email ? hide('email', contact.email) : NOT_STATED.toLowerCase()}{'\n'}
      Phone: {phones.length ? phones.map((phone, index) => <span key={phone}>{index > 0 && ', '}{hide('phone', phone)}</span>) : NOT_STATED.toLowerCase()}{'\n'}</>
      : <>Email, phone and Winlink: {NOT_SHARED.toLowerCase()}{'\n'}</>}
    License: {person.license_class || NOT_STATED.toLowerCase()}
    {contact && <>{'\n'}Winlink: {person.winlink_address || NOT_STATED.toLowerCase()}</>}
    {contact && person.packet_address && <>{'\n'}Packet address: {person.packet_address}</>}
    {contact && Boolean(person.post_offices?.length) && <>{'\n'}Own post offices<PostOfficeView nodes={person.post_offices ?? []} /></>}
  </Line>;
}

// ---------- What an EOC can work. name is absent for a county the section wrote down ----------
function EocLine({ eoc }: { eoc: SiteRadio & { name?: string } }) {
  return <Line label="EOC radio">
    {eoc.name && <span>{eoc.name}</span>}
    {eoc.lines.length ? <SiteRadioLines lines={eoc.lines} /> : <Box component="span" sx={{ display: 'block' }}>What works from here: {NOT_STATED.toLowerCase()}</Box>}
    <Box component="span" sx={{ display: 'block' }}>Backup power: {eoc.backup_power ? BACKUP_POWER_LABELS[eoc.backup_power] : NOT_STATED.toLowerCase()}</Box>
    <Box component="span" sx={{ display: 'block' }}>SHARES: {sharesText(eoc.shares_station)}</Box>
  </Line>;
}

// ========== ONE COUNTY'S SHEET ==========
// The team's own sheet, or what the section wrote down for a county with no
// team here. What isn't known is said, never left blank. printing shows
// contact details that Public mode hides on screen.
export default function CountySheetView({ row, printing = false }: { row: SectionCountyRow; printing?: boolean }) {
  if (row.source === 'not_shared') return (
    <Typography sx={{
      color: "text.secondary"
    }}>This team doesn&apos;t share its county sheet.</Typography>
  );
  const { sheet } = row;
  const nodes = countyPostOffices(row);
  const stations = countyStations(row);
  const typed = sheet?.fields ?? row.section_fields;
  return <Box component="dl" sx={{ m: 0 }}>
    {/* ---------- From the team's roster, agencies and schedules ---------- */}
    {sheet && <>
      {sheet.leaders === null && <Line label="EC and alternates">{NOT_SHARED}</Line>}
      {sheet.leaders && !sheet.leaders.some(isEc) && <Line label="EC">{row.vacant ? 'Vacant' : ''}</Line>}
      {sheet.leaders?.map((person, index) => <Leader key={index} person={person} printing={printing} />)}
      {sheet.leaders && sheet.leaders.every(isEc) && <Line label="Alternate">{''}</Line>}
      <Line label="Supported agencies">{sheet.agencies.join('\n')}</Line>
      <Line label="Nets on ECTLogger">{sheet.nets.length > 0 && sheet.nets.map((net, index) => <span key={net.id}>
        {index > 0 && '\n'}<Link component={RouterLink} to={`/scheduler/${net.id}`}>{net.name}</Link>{[' ' + net.when, ...net.frequencies].map((text) => `,${text.startsWith(' ') ? '' : ' '}${text}`).join('')}
      </span>)}</Line>
      {sheet.eocs === null && <Line label="EOC radio">{NOT_SHARED}</Line>}
      {sheet.eocs?.length === 0 && <Line label="EOC radio">{''}</Line>}
      {sheet.eocs?.map((eoc, index) => <EocLine key={index} eoc={eoc} />)}
    </>}
    {/* ---------- Typed by the section ---------- */}
    {row.section_fields && !sheet && SECTION_FIELDS.map(({ key, label }) => {
      const value = row.section_fields?.[key] ?? '';
      return <Line key={key} label={label}>{key === 'ec' && row.vacant ? 'Vacant' : key === 'contact' && value && !printing ? <Sensitive kind="phone" value={value} /> : value}</Line>;
    })}
    {row.section_fields && !sheet && <EocLine eoc={row.section_fields.eoc_radio} />}
    {typed && SHEET_FIELDS.map(({ key, label, link }) => <Line key={key} label={label}>
      {link && typed[key] ? <Link href={typed[key]} target="_blank" rel="noopener noreferrer">{typed[key]}</Link> : typed[key]}
    </Line>)}
    {stations.length > 0 && <Line label="Stations"><TeamStationView stations={stations} printing={printing} /></Line>}
    {nodes.length > 0 && <Line label="Post offices"><PostOfficeView nodes={nodes} /></Line>}
    <Line label="Last confirmed">{row.confirmed_at ? confirmedDay(row.confirmed_at) : 'Not confirmed yet'}</Line>
  </Box>;
}
