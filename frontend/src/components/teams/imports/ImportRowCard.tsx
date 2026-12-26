import { Box, Button, Chip, IconButton, Paper, Stack, Tooltip, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import type { TeamImportKind, TeamImportRow, TeamImportTarget } from '../../../services/api';
import {
  IMPORT_KINDS, choiceLabel, dependencyMessage, importPreviewValue, matchReason, outcomeColor, outcomeLabel, previewItemStatus, previewValueText, rowChoices, sensitiveKindFor,
} from '../../../utils/teamImports';
import Sensitive, { SensitiveText } from '../../shared/Sensitive';

// One layout for a field of the preview: label, current, new and status in a row from md up, stacked below.
const fieldSx = {
  display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'minmax(0, 0.8fr) minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.2fr)' },
  gap: { xs: 0.25, md: 2 }, py: 0.75, borderTop: 1, borderColor: 'divider',
} as const;

// A value from the file or the roster, hidden in Public mode when it is a contact detail.
function PreviewValue({ field, value }: { field: string; value: unknown }) {
  const text = previewValueText(field, value);
  const kind = sensitiveKindFor(field);
  return <Typography component="span" color={text === 'Blank' ? 'text.secondary' : 'text.primary'} sx={{ overflowWrap: 'anywhere' }}>
    {kind && text !== 'Blank' ? <Sensitive kind={kind} value={text} /> : <SensitiveText text={text} />}
  </Typography>;
}

// ========== ONE ROW OF THE IMPORT ==========
// The row's number, key, name, outcome and messages. Opening it shows what the import would do to each
// field (a draft) or did (a finished import). A draft's review rows always show their suggested matches
// with the choices; other rows offer theirs once opened. The values here are restricted data: drawn from
// the page's own state, never logged or kept.
export default function ImportRowCard({ row, name, kind, targets, headers, columns, draft, canDecide, busy, expanded, onToggle, onDecide }: {
  row: TeamImportRow;
  name: string;
  kind: TeamImportKind;
  targets: readonly TeamImportTarget[];
  headers: readonly string[];
  columns: Record<string, string>;
  draft: boolean;
  /** The viewer may change decisions (a draft only). */
  canDecide: boolean;
  busy: boolean;
  expanded: boolean;
  onToggle: () => void;
  onDecide: (decision: 'accept' | 'skip', matchMembershipId: number | null) => void;
}) {
  const choices = rowChoices(row);
  const hasDetail = (row.items?.length ?? 0) > 0 || Object.keys(row.applied ?? {}).length > 0 || (row.not_imported?.length ?? 0) > 0;
  const showChoices = draft && canDecide && (row.outcome === 'review' || expanded);
  const labelFor = (field: string) => targets.find((target) => target.key === field)?.label ?? choiceLabel(field);
  const recordLabel = choiceLabel(IMPORT_KINDS.find((entry) => entry.value === kind)?.record ?? 'record');
  const displayValue = (field: string, value: unknown, fromFile = false): unknown => {
    const header = Object.keys(columns).find((key) => columns[key] === field);
    const index = header ? headers.indexOf(header) : -1;
    return importPreviewValue(field, value, targets, fromFile && index >= 0 ? row.cells?.[index] : undefined);
  };
  const detailId = `import-row-${row.id}-detail`;

  return (
    <Paper variant="outlined" component="li" sx={{ p: 1.5, '&:nth-of-type(even)': { bgcolor: 'action.hover' } }}>
      {/* ========== ROW HEADING ========== */}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            minWidth: 64
          }}>Row {row.row_number}</Typography>
        <Typography sx={{ flex: '1 1 100px', minWidth: 0, overflowWrap: 'anywhere' }}>
          {name ? <SensitiveText text={name} /> : <Typography component="span" sx={{
            color: "text.secondary"
          }}>{kind === 'members' ? 'No name' : recordLabel}</Typography>}
          {row.key_value && <Typography component="span" variant="body2" sx={{
            color: "text.secondary"
          }}> Key: <SensitiveText text={row.key_value} /></Typography>}
        </Typography>
        <Chip size="small" color={outcomeColor(row.outcome)} label={outcomeLabel(row.outcome)} />
        {hasDetail && <Tooltip title={expanded ? 'Hide the fields' : 'Show the fields'}>
          <IconButton aria-label={`${expanded ? 'Hide' : 'Show'} the fields for row ${row.row_number}`} aria-expanded={expanded} aria-controls={detailId}
            onClick={onToggle} sx={{ minWidth: 44, minHeight: 44, transform: expanded ? 'rotate(180deg)' : 'none' }}>
            <ExpandMoreIcon />
          </IconButton>
        </Tooltip>}
      </Box>

      {/* ========== MESSAGES ========== */}
      {row.messages.length > 0 && <Stack component="ul" spacing={0.25} sx={{ m: 0, mt: 0.5, pl: 2.5 }}>
        {row.messages.map((message, index) => <Typography component="li" variant="body2" key={index} sx={{ overflowWrap: 'anywhere' }}>
          {(() => {
            const issue = row.dependency_errors?.find((entry) => entry.message_index === index);
            return issue ? <SensitiveText text={dependencyMessage(issue)} /> : <>{message.column ? <><b>{message.column}:</b> </> : null}<SensitiveText text={message.text} /></>;
          })()}
        </Typography>)}
      </Stack>}

      {/* ========== SUGGESTED MATCHES AND CHOICES ========== */}
      {showChoices && <Stack spacing={1} sx={{ mt: 1 }}>
        {choices.useRecord.length > 0 && <Typography variant="body2" sx={{
          color: "text.secondary"
        }}>Possible matches on the roster</Typography>}
        {choices.useRecord.map((match) => <Box key={match.membership_id} sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
          <Typography sx={{ flex: '1 1 200px', minWidth: 0, overflowWrap: 'anywhere' }}>
            <SensitiveText text={match.name || 'No name'} />{match.callsign ? `, ${match.callsign}` : ''}
            <Typography component="span" variant="body2" sx={{
              color: "text.secondary"
            }}> ({matchReason(match.by)})</Typography>
          </Typography>
          <Button variant="outlined" size="small" disabled={busy} onClick={() => onDecide('accept', match.membership_id)} sx={{ minHeight: 44 }}>Use this record</Button>
        </Box>)}
        <Stack direction="row" spacing={1} useFlexGap sx={{
          flexWrap: "wrap"
        }}>
          {/* A choice on a radio plan's line covers the whole plan. */}
          {choices.addNew && <Button variant="outlined" disabled={busy} onClick={() => onDecide('accept', null)} sx={{ minHeight: 44 }}>
            {row.duplicate_activity ? 'Import as a second activity' : kind === 'members' ? choices.addNewLabel : kind === 'radio_plans' ? 'Include plan' : 'Accept'}</Button>}
          {choices.skip && <Button variant="outlined" color="inherit" disabled={busy} onClick={() => onDecide('skip', null)} sx={{ minHeight: 44 }}>
            {row.duplicate_activity ? 'Skip activity' : kind === 'radio_plans' ? 'Skip plan' : 'Skip'}</Button>}
        </Stack>
      </Stack>}

      {/* ========== FIELD BY FIELD ========== */}
      {expanded && hasDetail && <Box id={detailId} sx={{ mt: 1 }}>
        {row.items && row.items.length > 0 && <Box component="ul" aria-label={`Fields for row ${row.row_number}`} sx={{ listStyle: 'none', p: 0, m: 0 }}>
          <Box component="li" aria-hidden sx={{ ...fieldSx, display: { xs: 'none', md: 'grid' }, borderTop: 0 }}>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>Field</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>{kind === 'members' ? 'On the roster now' : 'Current value'}</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>In your file</Typography>
            <Typography variant="body2" sx={{
              color: "text.secondary"
            }}>Result</Typography>
          </Box>
          {row.items.map((item) => {
            const status = previewItemStatus(item);
            return <Box component="li" key={item.field} sx={fieldSx}>
              <Typography sx={{ fontWeight: 500 }}>{item.label}</Typography>
              <Typography variant="body2"><Box component="span" sx={{ display: { xs: 'inline', md: 'none' }, color: 'text.secondary' }}>Now: </Box><PreviewValue field={item.field} value={displayValue(item.field, item.current)} /></Typography>
              <Typography variant="body2"><Box component="span" sx={{ display: { xs: 'inline', md: 'none' }, color: 'text.secondary' }}>In your file: </Box><PreviewValue field={item.field} value={displayValue(item.field, item.new, true)} /></Typography>
              <Typography variant="body2" color={status.applied ? 'success.main' : 'text.secondary'} sx={{ overflowWrap: 'anywhere' }}>
                {status.label}{status.note ? `. ${status.note}` : ''}
              </Typography>
            </Box>;
          })}
        </Box>}
        {row.not_imported && row.not_imported.length > 0 && <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mt: 1,
            overflowWrap: 'anywhere'
          }}>
          Columns kept only in the file: {row.not_imported.join(', ')}
        </Typography>}

        {/* What a finished import wrote: each field's old and new value. */}
        {row.applied && Object.keys(row.applied).length > 0 && <Box component="ul" aria-label={`What the import changed in row ${row.row_number}`} sx={{ listStyle: 'none', p: 0, m: 0 }}>
          {Object.entries(row.applied).map(([field, [before, after]]) => <Box component="li" key={field} sx={{ ...fieldSx, gridTemplateColumns: { xs: '1fr', md: 'minmax(0, 0.8fr) minmax(0, 1fr) minmax(0, 1fr)' } }}>
            <Typography sx={{ fontWeight: 500 }}>{labelFor(field)}</Typography>
            <Typography variant="body2"><Box component="span" sx={{ color: 'text.secondary' }}>Was: </Box><PreviewValue field={field} value={displayValue(field, before)} /></Typography>
            <Typography variant="body2"><Box component="span" sx={{ color: 'text.secondary' }}>Now: </Box><PreviewValue field={field} value={displayValue(field, after, true)} />
              {/* An imported title waits for a team administrator's review. */}
              {row.pending_review?.includes(field) && <Box component="span" sx={{ color: 'text.secondary' }}> (pending review)</Box>}</Typography>
          </Box>)}
        </Box>}
      </Box>}
    </Paper>
  );
}
