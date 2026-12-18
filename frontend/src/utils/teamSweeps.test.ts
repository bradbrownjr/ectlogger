import { describe, expect, it, vi } from 'vitest';
import { compareSweeps, sweepTask } from './teamSweeps';

describe('sweep tasks', () => {
  const holder = { actions: { record_without_task: true }, tasks: [] };
  const assigned = { actions: { record_without_task: false }, tasks: [{ task_id: 5, asset_id: 3, name: 'Sweep' }] };
  it('sends no task for a holder with no assignment', () => {
    expect(sweepTask(holder, 0)).toBeNull();
    expect(sweepTask(holder, 5)).toBeUndefined();
  });
  it('requires a task from the server for assignment-only access', () => {
    expect(sweepTask(assigned, null)).toBeUndefined();
    expect(sweepTask(assigned, 4)).toBeUndefined();
    expect(sweepTask(assigned, 5)).toBe(5);
  });
  it('preserves the original maintenance link or absence of one', () => {
    expect(sweepTask(assigned, 5, { task_id: 3 })).toBe(3);
    expect(sweepTask(assigned, 5, { task_id: null })).toBeNull();
  });
});

describe('comparison partners', () => {
  const rows = [
    { id: 3, actions: { compare: false } },
    { id: 2, actions: { compare: true } },
    { id: 1, actions: { compare: true } },
  ];
  const missing = { isAxiosError: true, response: { status: 404 } };
  it('uses the server default when there is one', async () => {
    const request = vi.fn().mockResolvedValue(1);
    expect(await compareSweeps(request, rows, 2)).toBe(1);
    expect(request).toHaveBeenCalledWith(undefined);
  });
  it('skips superseded evidence when the oldest test has no default', async () => {
    const request = vi.fn().mockRejectedValueOnce(missing).mockResolvedValue(2);
    await compareSweeps(request, rows, 1);
    expect(request).toHaveBeenLastCalledWith(2);
  });
  it('never retries a denial or changes an explicit selection', async () => {
    const denied = { isAxiosError: true, response: { status: 403 } };
    const request = vi.fn().mockRejectedValueOnce(denied).mockRejectedValue(missing);
    await expect(compareSweeps(request, rows, 1)).rejects.toBe(denied);
    await expect(compareSweeps(request, rows, 1, 2)).rejects.toBe(missing);
    expect(request).toHaveBeenCalledTimes(2);
  });
});
