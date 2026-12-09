import { Chip } from '@mui/material';
import VisibilityOutlinedIcon from '@mui/icons-material/VisibilityOutlined';
import type { TeamLibraryVisibility } from '../../../services/api';
import { visibilityLabel } from '../../../utils/teamLibrary';

// ========== VISIBILITY CHIP ==========
// Who can see a library item, shown to editors. The eye icon keeps it from
// reading as one of a reference's topic tags (ARES, US) beside it.
export default function VisibilityChip({ visibility }: { visibility: TeamLibraryVisibility }) {
  return <Chip size="small" variant="outlined" icon={<VisibilityOutlinedIcon />} label={visibilityLabel(visibility)}
    title="Who can see it" />;
}
