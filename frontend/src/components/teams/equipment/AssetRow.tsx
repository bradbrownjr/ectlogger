import { Box, Chip, Stack, Typography } from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import UnarchiveOutlinedIcon from '@mui/icons-material/UnarchiveOutlined';
import CardActionButton from '../../CardActionButton';
import type { TeamAsset } from '../../../services/api';
import { libraryDate } from '../../../utils/teamLibrary';
import {
  CATEGORY_LABELS, conditionColor, CONDITION_LABELS, makeModelLine, personLabel, statusColor, STATUS_LABELS,
  type EquipmentRow,
} from '../../../utils/teamEquipment';

// ========== ONE EQUIPMENT ITEM, WITH ITS CONTENTS ==========
// The item's name, what it is, its owner, condition and status chips, where it is usually kept, and its
// last known holder. A kit lists the items inside it below, indented, with their count. Buttons come from
// the item's `actions`: Edit and Retire for a current item, Restore for a retired one, and Add on a kit
// to put a new item inside it.

export interface AssetRowHandlers {
  onEdit: (asset: TeamAsset) => void;
  onAddInside: (asset: TeamAsset) => void;
  onRetire: (asset: TeamAsset) => void;
  onRestore: (asset: TeamAsset) => void;
}

function HolderLine({ asset }: { asset: TeamAsset }) {
  if (asset.held_with) return null; // shown once, on the kit that holds it
  if (!asset.holder) return null;
  const since = asset.held_since ? `, seen ${libraryDate(asset.held_since)}` : '';
  return <Typography variant="body2">Last known holder: {personLabel(asset.holder)}{since}</Typography>;
}

export default function AssetRow({ row, depth = 0, showDetails, ...handlers }: AssetRowHandlers & {
  row: EquipmentRow;
  depth?: number;
  showDetails: boolean;
}) {
  const { asset, children } = row;
  const facts = [CATEGORY_LABELS[asset.category] ?? asset.category, makeModelLine(asset)].filter(Boolean).join(' · ');
  const isKit = asset.category === 'kit';

  return <Box component="li" sx={{ listStyle: 'none', minWidth: 0, overflowWrap: 'anywhere' }}>
    <Box sx={{
      border: { xs: depth ? 0 : 1, md: 0 }, borderBottom: { xs: depth ? 0 : 1, md: depth ? 0 : 1 },
      // Responsive like the borders above, or the md border shorthand resets the colour to the text colour.
      borderColor: { xs: 'divider', md: 'divider' },
      borderRadius: { xs: depth ? 0 : 1, md: 0 }, mb: { xs: depth ? 0 : 1, md: 0 }, px: { xs: depth ? 0 : 1.5, md: 0 }, py: 1.5,
    }}>
      <Stack spacing={0.75}>
        <Box>
          <Typography variant="subtitle1" fontWeight="medium" component="h3">{asset.name}</Typography>
          <Typography variant="body2" color="text.secondary">{facts}</Typography>
        </Box>
        <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center">
          {asset.retired && <Chip size="small" variant="outlined" label="Retired" />}
          <Chip size="small" color={conditionColor(asset.condition)} variant={asset.condition === 'unknown' ? 'outlined' : 'filled'}
            label={CONDITION_LABELS[asset.condition] ?? asset.condition} />
          {asset.status !== 'in_service' && <Chip size="small" color={statusColor(asset.status)} label={STATUS_LABELS[asset.status] ?? asset.status} />}
          {isKit && <Chip size="small" variant="outlined" label={asset.content_count === 1 ? '1 item inside' : `${asset.content_count} items inside`} />}
        </Stack>
        <Typography variant="body2" color={asset.legal_owner ? 'text.primary' : 'text.secondary'}>
          {asset.legal_owner ? `Owner: ${asset.legal_owner}` : 'Owner not recorded'}
        </Typography>
        {asset.usual_location && <Typography variant="body2">Usually kept at: {asset.usual_location}</Typography>}
        <HolderLine asset={asset} />
        {/* Staff and equipment managers only; the server leaves these out for everyone else. */}
        {showDetails && asset.serial_number && <Typography variant="body2" color="text.secondary">Serial number {asset.serial_number}</Typography>}
        {showDetails && asset.held_note && <Typography variant="body2" color="text.secondary">Holder note: {asset.held_note}</Typography>}
        {showDetails && asset.notes && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{asset.notes}</Typography>}
        {(asset.actions.edit || asset.actions.retire || asset.actions.restore) && <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5}>
          {asset.actions.edit && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${asset.name}`} onClick={() => handlers.onEdit(asset)} />}
          {asset.actions.edit && isKit && <CardActionButton icon={<AddIcon />} label="Add" tooltip={`Add an item inside ${asset.name}`} onClick={() => handlers.onAddInside(asset)} />}
          {asset.actions.retire && <CardActionButton icon={<ArchiveOutlinedIcon />} label="Retire" color="error" tooltip={`Retire ${asset.name}`} onClick={() => handlers.onRetire(asset)} />}
          {asset.actions.restore && <CardActionButton icon={<UnarchiveOutlinedIcon />} label="Restore" tooltip={`Restore ${asset.name}`} onClick={() => handlers.onRestore(asset)} />}
        </Stack>}
      </Stack>

      {/* ========== CONTENTS: shows when this kit holds items in the current list ========== */}
      {children.length > 0 && <Box component="section" aria-label={`Contents of ${asset.name}`}
        sx={{ mt: 1, pl: { xs: 1.5, sm: 2 }, borderLeft: 2, borderColor: 'divider' }}>
        <Typography variant="body2" color="text.secondary" component="h4">Contents ({children.length})</Typography>
        <Box component="ul" sx={{ p: 0, m: 0 }}>
          {children.map((child) => <AssetRow key={child.asset.id} row={child} depth={depth + 1} showDetails={showDetails} {...handlers} />)}
        </Box>
      </Box>}
    </Box>
  </Box>;
}
