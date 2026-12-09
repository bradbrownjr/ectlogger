import type { ReactNode } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Box, Chip, CircularProgress, Link, Stack, Typography } from '@mui/material';
import ArticleOutlinedIcon from '@mui/icons-material/ArticleOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined';
import LinkIcon from '@mui/icons-material/Link';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import CardActionButton from '../../CardActionButton';
import type { TeamLibraryItem } from '../../../services/api';
import { formatFileSize, itemStatusLabel, KIND_LABELS, ownerLine, reviewDue, visibilityLabel, libraryDate } from '../../../utils/teamLibrary';

// ========== ONE OF A TEAM'S OWN MATERIALS ==========
// A file, link or page in "Our materials": its kind icon, title (which downloads, opens or reads it),
// edition, status, who may see it (for editors), when its review is due, its owner, and for editors
// the buttons to change it. Rows are outlined cards on a phone and a divided list from md up, as
// TeamNets.tsx draws its rows.

const KIND_ICONS = {
  file: InsertDriveFileOutlinedIcon,
  link: LinkIcon,
  page: ArticleOutlinedIcon,
  reference: LinkIcon,
} as const;

export default function LibraryItemRow({ teamId, item, titleOf, busyFileId, onDownload, onEdit, onReplace, onRemove }: {
  teamId: number;
  item: TeamLibraryItem;
  /** The title of another item by id, for "Replaced by {title}". */
  titleOf: (id: number) => string | undefined;
  /** The file being fetched now, so its title shows progress. */
  busyFileId: number | null;
  onDownload: (item: TeamLibraryItem) => void;
  onEdit: (item: TeamLibraryItem) => void;
  onReplace: (item: TeamLibraryItem) => void;
  onRemove: (item: TeamLibraryItem) => void;
}) {
  const Icon = KIND_ICONS[item.kind];
  const status = itemStatusLabel(item, titleOf);
  const facts = [
    item.edition,
    item.kind === 'file' && item.file && `${item.file.file_name} (${formatFileSize(item.file.size)})`,
    ownerLine(item),
  ].filter(Boolean).join(' · ');

  // ---------- The title opens the item: a file downloads, a link goes out, a page is read here ----------
  let heading: ReactNode;
  if (item.kind === 'link' && item.url) {
    heading = <Link href={item.url} target="_blank" rel="noopener noreferrer" variant="subtitle1" fontWeight="medium">{item.title}</Link>;
  } else if (item.kind === 'page') {
    heading = <Link component={RouterLink} to={`/teams/${teamId}/library/${item.id}`} variant="subtitle1" fontWeight="medium">{item.title}</Link>;
  } else if (item.kind === 'file' && item.file) {
    heading = <Link component="button" type="button" variant="subtitle1" fontWeight="medium" textAlign="left" onClick={() => onDownload(item)}
      sx={{ display: 'inline-flex', alignItems: 'center', gap: 1 }}>
      {item.title}{busyFileId === item.file.id && <CircularProgress size={16} aria-label="Downloading" />}
    </Link>;
  } else {
    heading = <Typography variant="subtitle1" fontWeight="medium">{item.title}</Typography>;
  }

  return <Box component="li" sx={{
    listStyle: 'none', display: 'flex', gap: 1.5, minWidth: 0, overflowWrap: 'anywhere',
    border: { xs: 1, md: 0 }, borderBottom: 1, borderColor: 'divider', borderRadius: { xs: 1, md: 0 },
    mb: { xs: 1, md: 0 }, px: { xs: 1.5, md: 0 }, py: 1.5,
  }}>
    <Box role="img" aria-label={KIND_LABELS[item.kind]} sx={{ color: 'text.secondary', pt: 0.25, flexShrink: 0 }}><Icon fontSize="small" /></Box>
    <Stack spacing={0.75} sx={{ minWidth: 0, flex: 1 }}>
      <Box>
        {heading}
        {facts && <Typography variant="body2" color="text.secondary">{facts}</Typography>}
      </Box>
      <Stack direction="row" useFlexGap flexWrap="wrap" spacing={0.5} alignItems="center">
        {status && <Chip size="small" label={status} color={item.status === 'draft' ? 'default' : 'warning'} variant={item.status === 'draft' ? 'outlined' : 'filled'} />}
        {/* Only people who may change the library are told who else may see an item. */}
        {item.actions.edit && <Chip size="small" variant="outlined" label={visibilityLabel(item.visibility)} />}
        {reviewDue(item.review_on) && <Chip size="small" color="warning" variant="outlined" label="Review due" title={`Review by ${libraryDate(item.review_on)}`} />}
      </Stack>
      {item.description && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{item.description}</Typography>}
      {/* ========== EDITOR ACTIONS: neutral, then destructive ========== */}
      {(item.actions.edit || item.actions.replace_file || item.actions.delete) && <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mx: -0.5 }}>
        {item.actions.edit && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${item.title}`} onClick={() => onEdit(item)} />}
        {item.actions.replace_file && <CardActionButton icon={<SwapHorizIcon />} label="Replace file" tooltip={`Replace the file of ${item.title}`} onClick={() => onReplace(item)} />}
        {item.actions.delete && <CardActionButton icon={<DeleteOutlineIcon />} label="Remove" color="error" tooltip={`Remove ${item.title}`} onClick={() => onRemove(item)} />}
      </Box>}
    </Stack>
  </Box>;
}
