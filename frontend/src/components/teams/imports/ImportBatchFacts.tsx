import { Chip, Stack, Typography } from '@mui/material';
import type { TeamImportSummary } from '../../../services/api';
import TitleLink from '../../shared/TitleLink';
import { formatDate, formatShortDateTime } from '../../../utils/dateUtils';
import {
  CONFLICT_NOTE, importKindLabel, importCountParts, importCountsSentence, importReversalSentence, importStatusLabel, reconciledLabel, importHasSource,
} from '../../../utils/teamImports';

const STATUS_COLORS = { draft: 'default', committed: 'success', reversed: 'warning' } as const;

// ========== WHAT AN IMPORT DID, IN WORDS ==========
// Shared by the list of imports and the batch page: the status, who did it and when, the counts as a
// sentence, whether they add up, and when the file's original cells are removed. Words carry every fact;
// the chip colour only repeats the status. Counts only: no value from the file is shown here.
export default function ImportBatchFacts({ batch, preferUtc, showFile = false, to }: {
  batch: TeamImportSummary;
  preferUtc?: boolean;
  /** The list shows the file's name and its source; the batch page has them in its heading. */
  showFile?: boolean;
  /** The batch's page, so the file name in the list opens it. */
  to?: string;
}) {
  const reconciled = reconciledLabel(batch);
  const reversal = importReversalSentence(batch.counts);
  const conflicts = importCountParts(batch.counts).conflicts;
  return (
    <Stack spacing={0.5} sx={{ overflowWrap: 'anywhere' }}>
      <Stack
        direction="row"
        spacing={1}
        useFlexGap
        sx={{
          alignItems: "center",
          flexWrap: "wrap"
        }}>
        {showFile && <Typography component="span" variant="subtitle1"><TitleLink to={to}>{batch.source_name}</TitleLink></Typography>}
        <Typography component="span" variant="body2">{importKindLabel(batch.kind)}</Typography>
        <Chip size="small" color={STATUS_COLORS[batch.status] ?? 'default'} label={importStatusLabel(batch.status)} />
      </Stack>
      {showFile && importHasSource(batch.kind) && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>Source: {batch.namespace}</Typography>}
      <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Uploaded {batch.created_by ? `by ${batch.created_by} ` : ''}{formatShortDateTime(batch.created_at, preferUtc)}
        {batch.committed_at && `. Imported ${batch.committed_by ? `by ${batch.committed_by} ` : ''}${formatShortDateTime(batch.committed_at, preferUtc)}`}
        {batch.reversed_at && `. Reversed ${batch.reversed_by ? `by ${batch.reversed_by} ` : ''}${formatShortDateTime(batch.reversed_at, preferUtc)}`}
      </Typography>
      <Typography>{importCountsSentence(batch.counts)}{reversal ? `. ${reversal}` : ''}</Typography>
      {reconciled && <Typography variant="body2" color={batch.reconciled ? 'success.main' : 'error.main'}>{reconciled}</Typography>}
      {conflicts > 0 && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>{CONFLICT_NOTE}.</Typography>}
      {batch.source_purge_after && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>
        Original cells are removed on {formatDate(batch.source_purge_after, preferUtc)}.
      </Typography>}
      {batch.purged && <Typography variant="body2" sx={{
        color: "text.secondary"
      }}>The original cells have been removed.</Typography>}
    </Stack>
  );
}
