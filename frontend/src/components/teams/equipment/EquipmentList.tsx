import { useState, type ReactNode } from 'react';
import {
  Box, Chip, IconButton, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Tooltip, Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import ArchiveOutlinedIcon from '@mui/icons-material/ArchiveOutlined';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import UnarchiveOutlinedIcon from '@mui/icons-material/UnarchiveOutlined';
import type { TeamAsset } from '../../../services/api';
import { libraryDate } from '../../../utils/teamLibrary';
import {
  CATEGORY_LABELS, conditionColor, CONDITION_LABELS, makeModelLine, personLabel, statusColor, STATUS_LABELS,
  type FlatEquipmentRow,
} from '../../../utils/teamEquipment';

// ========== THE EQUIPMENT LIST ==========
// One list of rows (kits with their contents nested under them, folded until opened) drawn twice:
// a compact table from md up, and tight two-line cards below it. Details (owner, serial number,
// notes) open from a row's chevron. Buttons come from the item's `actions`.

export interface AssetHandlers {
  onEdit: (asset: TeamAsset) => void;
  onAddInside: (asset: TeamAsset) => void;
  onRetire: (asset: TeamAsset) => void;
  onRestore: (asset: TeamAsset) => void;
}

interface ListProps extends AssetHandlers {
  rows: FlatEquipmentRow[];
  showDetails: boolean;
  onToggleKit: (assetId: number) => void;
}

function Chips({ asset }: { asset: TeamAsset }) {
  return <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center">
    {asset.retired && <Chip size="small" variant="outlined" label="Retired" />}
    <Chip size="small" color={conditionColor(asset.condition)} variant={asset.condition === 'unknown' ? 'outlined' : 'filled'}
      label={CONDITION_LABELS[asset.condition] ?? asset.condition} />
    {asset.status !== 'in_service' && <Chip size="small" color={statusColor(asset.status)} label={STATUS_LABELS[asset.status] ?? asset.status} />}
  </Stack>;
}

// Shown once, on the kit that holds the item.
function holderText(asset: TeamAsset): string {
  if (asset.held_with || !asset.holder) return '';
  return `${personLabel(asset.holder)}${asset.held_since ? `, seen ${libraryDate(asset.held_since)}` : ''}`;
}

function Buttons({ asset, ...handlers }: { asset: TeamAsset } & AssetHandlers) {
  const isKit = asset.category === 'kit';
  const button = (label: string, icon: ReactNode, onClick: () => void, color?: 'error') => <Tooltip title={label}>
    <IconButton size="small" aria-label={label} color={color} onClick={onClick}>{icon}</IconButton>
  </Tooltip>;
  return <Stack direction="row" spacing={0} justifyContent="flex-end" sx={{ flexShrink: 0 }}>
    {asset.actions.edit && button(`Edit ${asset.name}`, <EditOutlinedIcon fontSize="small" />, () => handlers.onEdit(asset))}
    {asset.actions.edit && isKit && button(`Add an item inside ${asset.name}`, <AddIcon fontSize="small" />, () => handlers.onAddInside(asset))}
    {asset.actions.retire && button(`Retire ${asset.name}`, <ArchiveOutlinedIcon fontSize="small" />, () => handlers.onRetire(asset), 'error')}
    {asset.actions.restore && button(`Restore ${asset.name}`, <UnarchiveOutlinedIcon fontSize="small" />, () => handlers.onRestore(asset))}
  </Stack>;
}

// "N inside" toggle on a kit; starts folded.
function InsideToggle({ row, onToggleKit }: { row: FlatEquipmentRow; onToggleKit: (id: number) => void }) {
  if (row.inside === 0) return null;
  return <Chip size="small" variant="outlined" clickable color={row.open ? 'primary' : 'default'} aria-expanded={row.open}
    label={`${row.inside} inside`} onClick={() => onToggleKit(row.asset.id)}
    deleteIcon={<ExpandMoreIcon sx={{ transform: row.open ? 'rotate(180deg)' : undefined }} />} onDelete={() => onToggleKit(row.asset.id)} />;
}

// What the row hides until opened: owner, where it is kept, and what only staff are sent.
function Details({ asset, showDetails }: { asset: TeamAsset; showDetails: boolean }) {
  return <Stack spacing={0.25}>
    <Typography variant="body2" color={asset.legal_owner ? 'text.primary' : 'text.secondary'}>{asset.legal_owner ? `Owner: ${asset.legal_owner}` : 'Owner not recorded'}</Typography>
    {asset.usual_location && <Typography variant="body2">Usually kept at: {asset.usual_location}</Typography>}
    {holderText(asset) && <Typography variant="body2">Last known holder: {holderText(asset)}</Typography>}
    {showDetails && asset.serial_number && <Typography variant="body2" color="text.secondary">Serial number {asset.serial_number}</Typography>}
    {showDetails && asset.held_note && <Typography variant="body2" color="text.secondary">Holder note: {asset.held_note}</Typography>}
    {showDetails && asset.notes && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{asset.notes}</Typography>}
  </Stack>;
}

function DetailsToggle({ open, name, onClick }: { open: boolean; name: string; onClick: () => void }) {
  return <Tooltip title={open ? 'Hide details' : 'Show details'}>
    <IconButton size="small" aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} details of ${name}`} onClick={onClick}
      sx={{ transform: open ? 'rotate(180deg)' : undefined }}><ExpandMoreIcon fontSize="small" /></IconButton>
  </Tooltip>;
}

export default function EquipmentList({ rows, showDetails, onToggleKit, ...handlers }: ListProps) {
  // Which rows have their details open. Per item, kept while the list redraws.
  const [detailIds, setDetailIds] = useState<Set<number>>(new Set());
  const toggleDetails = (id: number) => setDetailIds((current) => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  return <>
    {/* ========== EQUIPMENT LIST 1: Table (md and wider) ========== */}
    <TableContainer sx={{ display: { xs: 'none', md: 'block' } }}>
      <Table size="small" aria-label="Equipment">
        <TableHead><TableRow>
          <TableCell>Name</TableCell><TableCell>Category</TableCell><TableCell>Condition and status</TableCell>
          <TableCell>Last known holder</TableCell><TableCell>Usually kept at</TableCell><TableCell align="right">Actions</TableCell>
        </TableRow></TableHead>
        <TableBody>{rows.map((row) => {
          const { asset } = row;
          const open = detailIds.has(asset.id);
          const facts = makeModelLine(asset);
          return [
            <TableRow key={asset.id} hover sx={open ? { '& > td': { borderBottom: 0 } } : undefined}>
              <TableCell sx={{ pl: 2 + row.depth * 3, minWidth: 220 }}>
                <Stack direction="row" spacing={1} alignItems="center" useFlexGap flexWrap="wrap">
                  <Typography fontWeight="medium" component="span" sx={{ overflowWrap: 'anywhere' }}>{asset.name}</Typography>
                  <InsideToggle row={row} onToggleKit={onToggleKit} />
                </Stack>
                {facts && <Typography variant="body2" color="text.secondary">{facts}</Typography>}
              </TableCell>
              <TableCell>{CATEGORY_LABELS[asset.category] ?? asset.category}</TableCell>
              <TableCell><Chips asset={asset} /></TableCell>
              <TableCell sx={{ overflowWrap: 'anywhere' }}>{holderText(asset)}</TableCell>
              <TableCell sx={{ overflowWrap: 'anywhere' }}>{asset.usual_location}</TableCell>
              <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                <Box sx={{ display: 'inline-flex', alignItems: 'center' }}>
                  <Buttons asset={asset} {...handlers} />
                  <DetailsToggle open={open} name={asset.name} onClick={() => toggleDetails(asset.id)} />
                </Box>
              </TableCell>
            </TableRow>,
            open && <TableRow key={`${asset.id}-details`}><TableCell colSpan={6} sx={{ pl: 2 + row.depth * 3, pt: 0 }}><Details asset={asset} showDetails={showDetails} /></TableCell></TableRow>,
          ];
        })}</TableBody>
      </Table>
    </TableContainer>

    {/* ========== EQUIPMENT LIST 2: Cards (below md) ========== */}
    <Box component="ul" aria-label="Equipment" sx={{ display: { xs: 'block', md: 'none' }, m: 0, p: 0 }}>
      {rows.map((row) => {
        const { asset } = row;
        const open = detailIds.has(asset.id);
        const facts = [CATEGORY_LABELS[asset.category] ?? asset.category, makeModelLine(asset)].filter(Boolean).join(' · ');
        return <Box component="li" key={asset.id} sx={{ listStyle: 'none', border: 1, borderColor: 'divider', borderRadius: 1, p: 1, mb: 0.75, ml: row.depth * 2, minWidth: 0, overflowWrap: 'anywhere' }}>
          <Stack direction="row" alignItems="flex-start" justifyContent="space-between" spacing={0.5}>
            <Box sx={{ minWidth: 0 }}>
              <Typography fontWeight="medium" component="h3">{asset.name}</Typography>
              <Typography variant="body2" color="text.secondary">{facts}</Typography>
            </Box>
            <Stack direction="row" alignItems="center" sx={{ flexShrink: 0 }}>
              <Buttons asset={asset} {...handlers} />
              <DetailsToggle open={open} name={asset.name} onClick={() => toggleDetails(asset.id)} />
            </Stack>
          </Stack>
          <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center" sx={{ mt: 0.5 }}>
            <Chips asset={asset} />
            <InsideToggle row={row} onToggleKit={onToggleKit} />
          </Stack>
          {open && <Box sx={{ mt: 1 }}><Details asset={asset} showDetails={showDetails} /></Box>}
        </Box>;
      })}
    </Box>
  </>;
}
