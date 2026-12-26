import React from 'react';
import { Box, Typography } from '@mui/material';
import { createTheme, ThemeProvider } from '@mui/material/styles';
import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from 'recharts';
import AppLogo from '../AppLogo';
import { DEFAULT_REPORT_ACCENT } from '../report/ReportAccent';
import ReportFigures, { type ReportFigure } from '../report/ReportFigures';
import ReportMasthead from '../report/ReportMasthead';
import ReportSectionTitle from '../report/ReportSectionTitle';
import { SOCIAL_PAGE_MAX_HEIGHT_PX, SOCIAL_PAGE_WIDTH_PX } from '../report/SocialSummaryImages';
import { formatDate } from '../../utils/dateUtils';

const LIGHT_THEME = createTheme({ palette: { mode: 'light' } });
const SIDE_PADDING_PX = 36;
export const STATISTICS_FIGURES_PNG_ID = 'statistics-figures-png';
export const SCHEDULED_NETS_LABEL = 'Scheduled Nets';
export const AD_HOC_NETS_LABEL = 'Ad-hoc Nets';

interface StatisticsSocialImageProps {
  firstNetDate?: string;
  period: string;
  figures: ReportFigure[];
  scheduledNets: number;
  adHocNets: number;
  netsOverTime: { label: string; value: number }[];
}

// ========== FIGURES PNG ==========
// The fixed chart size keeps this single page within the social-image cap.
const StatisticsSocialImage: React.FC<StatisticsSocialImageProps> = ({
  firstNetDate, period, figures, scheduledNets, adHocNets, netsOverTime,
}) => {
  const total = scheduledNets + adHocNets;
  const split = [
    { label: SCHEDULED_NETS_LABEL, value: scheduledNets, color: DEFAULT_REPORT_ACCENT },
    { label: AD_HOC_NETS_LABEL, value: adHocNets, color: LIGHT_THEME.palette.secondary.dark },
  ];

  return (
    <ThemeProvider theme={LIGHT_THEME}>
      <Box aria-hidden sx={{ position: 'fixed', left: -20000, top: 0 }}>
        <Box
          id={STATISTICS_FIGURES_PNG_ID}
          sx={{
            width: SOCIAL_PAGE_WIDTH_PX,
            maxHeight: SOCIAL_PAGE_MAX_HEIGHT_PX,
            boxSizing: 'border-box',
            p: `34px ${SIDE_PADDING_PX}px 24px`,
            bgcolor: 'background.paper',
            color: 'text.primary',
            fontFamily: LIGHT_THEME.typography.fontFamily,
          }}
        >
          <ReportMasthead
            compact
            logo={<AppLogo size={84} variant="light" />}
            eyebrow={window.location.host}
            title="Statistics"
            when={`Figures as of ${formatDate(new Date().toISOString())}`}
            whenDetail={firstNetDate && `On the air since ${firstNetDate}`}
          />
          <ReportFigures figures={figures} />

          {/* Keep both counts readable even when one segment has little or no width. */}
          <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
            {split.map(({ label, value, color }) => (
              <Typography key={label} variant="body1" sx={{ color, fontWeight: 700 }}>
                {label}: {value.toLocaleString()}
              </Typography>
            ))}
          </Box>
          <Box sx={{ display: 'flex', height: 18, bgcolor: 'divider', borderRadius: 1, overflow: 'hidden' }}>
            {total > 0 && split.map(({ label, value, color }) => (
              <Box key={label} sx={{ width: `${100 * value / total}%`, bgcolor: color }} />
            ))}
          </Box>

          <ReportSectionTitle fontSize={15}>Nets, {period}</ReportSectionTitle>
          {netsOverTime.length > 0 ? (
            <AreaChart
              width={SOCIAL_PAGE_WIDTH_PX - 2 * SIDE_PADDING_PX}
              height={340}
              data={netsOverTime}
              margin={{ top: 8, right: 22, bottom: 4, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey="label" tick={{ fontSize: 14 }} interval="preserveStartEnd" minTickGap={24} />
              <YAxis tick={{ fontSize: 14 }} allowDecimals={false} />
              <Area
                type="monotone"
                dataKey="value"
                stroke={DEFAULT_REPORT_ACCENT}
                fill={DEFAULT_REPORT_ACCENT}
                fillOpacity={0.2}
                isAnimationActive={false}
              />
            </AreaChart>
          ) : (
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>No nets in this period.</Typography>
          )}
        </Box>
      </Box>
    </ThemeProvider>
  );
};

export default StatisticsSocialImage;
