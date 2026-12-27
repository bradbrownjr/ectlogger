import { Box, Chip, Paper, Stack, Typography } from '@mui/material';
import EventOutlinedIcon from '@mui/icons-material/EventOutlined';
import { dashboardHeading } from '../dashboardHeading';
import { activitySections } from '../teamAreas';
import { ManagementButton as Button, stripedRows } from '../manage/ManagementControls';
import TitleLink from '../../shared/TitleLink';
import type { Planned } from '../../../services/teamPlanned';
import { kindLabels, plannedPath } from '../../../utils/activities';
import { comingText, isToday, planWhen, repeatLabel } from '../../../utils/planned';
import { ComingAnswer } from './ComingAnswer';

// ========== COMING UP ==========
// Planned activities, soonest first: on the Activities page all of them, on the team's page the next two.
export default function ComingUp({ team, plans, empty, start, record, answered, dashboard }: {
  team: number;
  dashboard?: boolean;
  plans: readonly Planned[];
  /** Said when there are none. Left out: nothing shows. */
  empty?: string;
  start: (plan: Planned) => void;
  /** Opens Add a past activity, filled in, for one that passed without being started. */
  record?: (plan: Planned) => void;
  /** The viewer said whether they are coming. */
  answered: () => void;
}) {
  if (!plans.length && !empty) return null;
  return (
    <Paper component="section" aria-labelledby={activitySections.coming} variant={dashboard ? 'outlined' : undefined} sx={dashboard ? undefined : { p: { xs: 2, sm: 3 } }}>
      {dashboard ? <Box sx={dashboardHeading}>
        <EventOutlinedIcon color="primary" fontSize="small" />
        <Typography id={activitySections.coming} component="h2" variant="subtitle1">Coming up</Typography>
      </Box> : <Typography id={activitySections.coming} tabIndex={-1} component="h2" variant="h6" gutterBottom>Coming up</Typography>}
      {!plans.length && <Typography sx={{
        color: "text.secondary"
      }}>{empty}</Typography>}
      <Stack component="ul" spacing={0.5} sx={[stripedRows, Boolean(dashboard) && { p: 1 }]}>
        {plans.map(plan => <Box component="li" key={plan.id} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', justifyContent: 'space-between' }}>
          <Box sx={{ minWidth: 0, flex: '1 1 220px', overflowWrap: 'anywhere' }}>
            <Typography component="h3" sx={{ textDecoration: plan.cancelled ? 'line-through' : undefined }}><TitleLink to={plannedPath(team, plan.id)}>{plan.name}</TitleLink></Typography>
            <Typography variant="body2">{planWhen(plan)}</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>
              {[kindLabels[plan.kind], plan.place, plan.repeat && repeatLabel(plan.repeat, plan.repeat_last, plan.repeat_from)].filter(Boolean).join(' · ')}
            </Typography>
            {!plan.cancelled && !plan.past && comingText(plan) && <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{comingText(plan)}</Typography>}
          </Box>
          <ComingAnswer team={team} plan={plan} done={answered} />
          {plan.cancelled && <Chip size="small" label="Cancelled" />}
          {/* Passed and never started. Only those who can record or remove it are sent it. */}
          {plan.past && <Chip size="small" variant="outlined" label="Not started here" />}
          {plan.actions.start && isToday(plan) && <Button variant="contained" aria-label={`Start ${plan.name}`} onClick={() => start(plan)}>Start</Button>}
          {plan.actions.record && record && <Button variant="outlined" aria-label={`Add ${plan.name} to past activities`} onClick={() => record(plan)}>Add to past</Button>}
        </Box>)}
      </Stack>
    </Paper>
  );
}
