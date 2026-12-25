import { Box } from '@mui/material';
import { ManagementButton as Button } from '../manage/ManagementControls';
import type { Visit } from '../../../services/teamTagBoards';
import { personLabel } from '../../../utils/tagBoard';
import MoreMenu from '../../shared/MoreMenu';
import type { Command } from './BoardDialog';

const wrap = { display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' };

export interface RowActions {
  row: Visit;
  acting: boolean;
  imOk: (row: Visit) => void;
  run: (command: Command) => void;
}
export function HeardButtons({ row, acting, imOk, run }: RowActions) {
  return <>
    {row.actions.im_ok && <Button variant="contained" busy={acting} onClick={() => imOk(row)}>I'm OK</Button>}
    {row.actions.heard && !row.actions.im_ok && <Button onClick={() => run({ row, kind: 'heard' })}>Heard</Button>}
  </>;
}

// ========== VISIT ACTIONS ==========
export function VisitButtons({ row, acting, imOk, run, confirm }: RowActions & { confirm: (row: Visit) => void }) {
  const a = row.actions;
  return <>
    {/* On your own row the self button stands in for the assisted one, so each action appears once. */}
    <Box sx={wrap}>
      {row.actions.im_ok && <Button variant="contained" busy={acting} onClick={() => imOk(row)}>I'm OK</Button>}
      {a.tag_in && <Button variant="contained" onClick={() => run({ row, kind: 'in', self: true })}>Tag me in</Button>}
      {a.tag_out && <Button variant="outlined" onClick={() => run({ row, kind: 'out', self: true })}>Tag me out</Button>}
      {a.assisted_in && !a.tag_in && <Button variant="outlined" onClick={() => run({ row, kind: 'in' })}>Tag in</Button>}
      {a.assisted_out && !a.tag_out && <Button variant="outlined" onClick={() => run({ row, kind: 'out' })}>Tag out</Button>}
      {/* At a meeting, another attendee. Whoever may tag anyone out has the fuller form above. */}
      {a.attendee_out && !a.assisted_out && <Button variant="outlined" onClick={() => run({ row, kind: 'attendee_out' })}>Tag out</Button>}
      {a.confirm && <Button variant="contained" busy={acting} onClick={() => confirm(row)}>Confirm</Button>}
      {a.void && row.pending && <Button variant="outlined" color="error" onClick={() => run({ row, kind: 'void' })}>Decline</Button>}
    </Box>
  </>;
}

export function VisitMoreButtons({ row, run, menu }: Pick<RowActions, 'row' | 'run'> & { menu?: boolean }) {
  const a = row.actions;
  const others = [
    a.move && { label: 'Move me', onClick: () => run({ row, kind: 'moved', self: true }) },
    a.assisted_move && !a.move && { label: 'Move', onClick: () => run({ row, kind: 'moved' }) },
    row.actions.heard && !row.actions.im_ok && { label: 'Heard from', onClick: () => run({ row, kind: 'heard' }) },
    a.edit && { label: 'Edit', onClick: () => run({ row, kind: 'edit' }) },
    a.void && !row.pending && { label: 'Void', danger: true, onClick: () => run({ row, kind: 'void' }) },
  ];
  if (menu) return <MoreMenu describedAs={`More for ${personLabel(row)}`} items={others} />;
  // The activity page already groups these controls inside the row's details.
  if (!others.some(Boolean)) return null;
  return <Box sx={wrap}>
    {others.map(item => item && <Button key={item.label} variant="outlined" color={item.danger ? 'error' : undefined} onClick={item.onClick}>{item.label}</Button>)}
  </Box>;
}
