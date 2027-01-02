import { Link } from '@mui/material';
import type { LookupFilled } from './checkInActions';

// ========== HAMDB.ORG CREDIT ==========
// Helper text under a check-in field that HamDB.org filled in
// (backend/app/services/hamdb.py), so net control knows the value comes from
// the licence record and not from the station. Gone as soon as the field is
// changed by hand, or the station is logged.
//
// tabIndex -1: net control tabs from Name to Location while a station is
// talking, and the link must not be a stop on the way.
export function hamDbNote(field: 'name' | 'location', form: any, filled: LookupFilled | undefined) {
  if (!filled?.hamdb?.includes(field) || !form?.[field] || form[field] !== filled[field]) return undefined;
  return (
    <Link href="https://hamdb.org" target="_blank" rel="noopener noreferrer" tabIndex={-1} color="inherit" noWrap sx={{ display: 'block', mx: -1 }}>
      From HamDB.org
    </Link>
  );
}
