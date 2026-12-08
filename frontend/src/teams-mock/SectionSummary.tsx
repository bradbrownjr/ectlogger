import { Box, Chip, Divider, Paper, Stack, Typography } from '@mui/material';
import { dateFromToday, type SectionShare, type Team } from './fixtures';

function SummaryFigures({ figures }: { figures: readonly { label: string; value: number | string }[] }) {
  return (
    <Box
      component="dl"
      sx={{
        m: 0, display: 'grid', gap: 2,
        gridTemplateColumns: { xs: 'repeat(2, minmax(0, 1fr))', sm: 'repeat(auto-fit, minmax(120px, 1fr))' },
      }}
    >
      {figures.map(({ label, value }) => (
        <Box key={label}>
          <Typography component="dt" variant="body2" color="text.secondary">{label}</Typography>
          <Typography component="dd" variant="body1" sx={{ m: 0 }}>{value}</Typography>
        </Box>
      ))}
    </Box>
  );
}

// ========== SUMMARY SHARED WITH THE SECTION ==========

export default function SectionSummary({ team, share }: { team: Team; share: SectionShare }) {
  const today = dateFromToday(0);
  const lastMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);
  const monthLabel = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(lastMonth);
  const report = share.report;
  const leadership = team.members.filter(({ title }) => title);
  const representative = team.members.find(({ id }) => id === share.representative);
  const alternate = team.members.find(({ id }) => id === share.alternate);
  const panelPadding = { p: { xs: 2, sm: 3 } };

  return (
    <>
      {/* ========== MONTHLY REPORT AND SECTION PARTICIPATION ========== */}
      <Paper component="section" sx={panelPadding}>
        <Stack spacing={2} divider={<Divider />}>
          <Stack spacing={1}>
            <Stack direction="row" alignItems="center" useFlexGap flexWrap="wrap" spacing={1}>
              <Typography variant="h6" component="h2">{monthLabel} report</Typography>
              <Chip
                size="small"
                label={report.submitted ? 'Submitted' : 'Not submitted'}
                color={report.submitted ? 'success' : 'warning'}
                variant="outlined"
              />
            </Stack>
            {/* Report figures are shared after submission. */}
            {report.submitted && (
              <>
                <SummaryFigures figures={[
                  { label: 'Total hours', value: Object.values(report.hours).reduce((sum, hours) => sum + hours, 0) },
                  { label: 'Members', value: report.members },
                  { label: 'Nets', value: report.nets },
                  { label: 'Drills', value: report.drills },
                  { label: 'Events', value: report.events },
                ]} />
                <Typography variant="body2" color="text.secondary">
                  {Object.entries(report.hours).map(([category, hours]) => `${category} ${hours} h`).join(' · ')}
                </Typography>
              </>
            )}
          </Stack>
          <Stack spacing={1}>
            <Typography variant="h6" component="h2">Section participation</Typography>
            <SummaryFigures figures={[
              { label: 'Meeting attendee', value: representative?.name ?? 'No one attended' },
              { label: 'Meeting alternate', value: alternate?.name ?? 'None named' },
              { label: 'Deputy named', value: share.deputyNamed ? 'Yes' : 'No' },
              { label: 'Net check-ins', value: share.netCheckIns },
              { label: 'Net participants', value: share.netParticipants },
            ]} />
          </Stack>
        </Stack>
      </Paper>

      {/* ========== SHARED LEADERSHIP AND CAPABILITIES ========== */}
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2 }}>
        <Paper component="section" sx={panelPadding}>
          <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Leadership</Typography>
          <Stack component="ul" spacing={1} sx={{ listStyle: 'none', p: 0, m: 0 }}>
            {leadership.map(({ id, name, callsign, title }) => (
              <Box component="li" key={id}>
                <Typography>{name}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {[callsign, title].filter(Boolean).join(' · ')}
                </Typography>
              </Box>
            ))}
          </Stack>
        </Paper>
        <Paper component="section" sx={panelPadding}>
          <Typography variant="h6" component="h2" sx={{ mb: 1 }}>Capabilities</Typography>
          <SummaryFigures figures={share.capabilities.map(({ label, count }) => ({ label, value: count }))} />
        </Paper>
      </Box>
    </>
  );
}
