import { Link as RouterLink } from 'react-router-dom';
import { Alert, Button } from '@mui/material';
import type { TeamDetail } from '../../services/api';
import { formatReportShortDate } from '../../utils/dateUtils';

// ========== AN ARCHIVED TEAM, AND ONE SET TO BE DELETED ==========
/** At the top of the team's page. The button shows for whoever can restore it. */
export default function TeamArchivedNotice({ team }: { team: TeamDetail }) {
  if (!team.archived) return null;
  return <Alert severity={team.delete_after ? 'warning' : 'info'} action={team.actions.edit_team
    && <Button color="inherit" component={RouterLink} to={`/teams/${team.id}/manage?tab=team`} sx={{ minHeight: 44 }}>Restore</Button>}>
    {team.delete_after
      ? `This team will be deleted on ${formatReportShortDate(team.delete_after)}, with its records and files. Until then you can read it and download your own record.`
      : 'This team is archived. Its records can be read but not changed.'}
  </Alert>;
}
