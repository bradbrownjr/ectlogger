import axios from 'axios';
import type { Antenna, Sweep } from '../services/teamSweeps';

// ========== MAINTENANCE LINK ==========
// A correction keeps the original task even when the setup has changed.
export function sweepTask(
  system: { actions: Pick<Antenna['actions'], 'record_without_task'>; tasks?: Antenna['tasks'] },
  selected: number | null,
  original?: Pick<Sweep, 'task_id'>,
) {
  if (original) return original.task_id;
  if (!selected && system.actions.record_without_task) return null;
  return system.tasks?.find((task) => task.task_id === selected)?.task_id;
}

// ========== COMPARISON ==========
// Let the server order same-day corrections. Only the oldest test without a
// baseline needs a later partner supplied explicitly.
export async function compareSweeps<T>(
  request: (partner?: number) => Promise<T>,
  rows: { id: number; actions: Pick<Sweep['actions'], 'compare'> }[],
  current: number,
  partner?: number,
) {
  try {
    return await request(partner);
  } catch (error) {
    if (partner !== undefined || !axios.isAxiosError(error) || error.response?.status !== 404) throw error;
    const other = rows.find((row) => row.id !== current && row.actions.compare);
    if (!other) throw error;
    return request(other.id);
  }
}
