import { Chip, CircularProgress, Typography } from '@mui/material';
import ArticleOutlinedIcon from '@mui/icons-material/ArticleOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import InsertDriveFileOutlinedIcon from '@mui/icons-material/InsertDriveFileOutlined';
import LinkIcon from '@mui/icons-material/Link';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import CardActionButton from '../../CardActionButton';
import type { TeamLibraryItem } from '../../../services/api';
import { formatFileSize, itemStatusLabel, KIND_LABELS, ownerLine, reviewDue, libraryDate } from '../../../utils/teamLibrary';
import CompactRow from './CompactRow';
import VisibilityChip from './VisibilityChip';
import TitleLink from '../../shared/TitleLink';

// ========== ONE OF A TEAM'S OWN MATERIALS ==========
// A file, link or page in "Our materials": its kind icon, title (which downloads, opens or reads it),
// edition, status, who may see it (for editors) and when its review is due on two lines; the
// description and owner when expanded, and for editors the buttons to change it (CompactRow).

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
  ].filter(Boolean).join(' · ');

  // ---------- The title opens the item: a file downloads, a link goes out, a page is read here ----------
  const file = item.kind === 'file' ? item.file : null;
  const title = <TitleLink variant="subtitle1" fontWeight="medium"
    to={item.kind === 'page' ? `/teams/${teamId}/library/${item.id}` : undefined}
    href={item.kind === 'link' ? item.url ?? undefined : undefined}
    onClick={file ? () => onDownload(item) : undefined}
    sx={file ? { display: 'inline-flex', alignItems: 'center', gap: 1 } : undefined}>
    {item.title}{file && busyFileId === file.id && <CircularProgress size={16} aria-label="Downloading" />}
  </TitleLink>;
  // With nothing to open, the plain name keeps the title size.
  const opens = item.kind === 'page' || (item.kind === 'link' && item.url) || file;
  const heading = opens ? title : <Typography variant="subtitle1" fontWeight="medium">{item.title}</Typography>;

  const details = [ownerLine(item)].filter(Boolean)[0];
  return <CompactRow label={item.title} icon={<Icon fontSize="small" aria-label={KIND_LABELS[item.kind]} role="img" />} title={heading}
    chips={<>
      {status && <Chip size="small" label={status} color={item.status === 'draft' ? 'default' : 'warning'} variant={item.status === 'draft' ? 'outlined' : 'filled'} />}
      {/* Only people who may change the library are told who else may see an item. */}
      {item.actions.edit && <VisibilityChip visibility={item.visibility} />}
      {reviewDue(item.review_on) && <Chip size="small" color="warning" variant="outlined" label="Review due" title={`Review by ${libraryDate(item.review_on)}`} />}
    </>}
    facts={facts ? <span>{facts}</span> : undefined}
    details={(item.description || details) ? <>
      {item.description && <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>{item.description}</Typography>}
      {details && <Typography variant="body2" color="text.secondary">{details}</Typography>}
    </> : undefined}
    actions={(item.actions.edit || item.actions.replace_file || item.actions.delete) ? <>
      {item.actions.edit && <CardActionButton icon={<EditOutlinedIcon />} label="Edit" tooltip={`Edit ${item.title}`} onClick={() => onEdit(item)} />}
      {item.actions.replace_file && <CardActionButton icon={<SwapHorizIcon />} label="Replace file" tooltip={`Replace the file of ${item.title}`} onClick={() => onReplace(item)} />}
      {item.actions.delete && <CardActionButton icon={<DeleteOutlineIcon />} label="Remove" color="error" tooltip={`Remove ${item.title}`} onClick={() => onRemove(item)} />}
    </> : undefined} />;
}
