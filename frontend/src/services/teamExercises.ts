import api from './api';

// ========== A TEAM'S EXERCISES FOR A YEAR (backend teams/exercises.py) ==========
export type ExerciseType = 'seminar' | 'workshop' | 'tabletop' | 'game' | 'drill' | 'functional' | 'full-scale';
export type ExerciseMode = 'at_table' | 'from_home' | 'deployed';
export type ExerciseKind = 'planned' | 'board' | 'net';

export interface ExerciseLine {
  name: string;
  date: string;
  status: 'planned' | 'started' | 'finished';
  exercise_type: ExerciseType | null;
  modes: ExerciseMode[];
  took_part: number;
  message_goal: number | null;
  messages_passed: number | null;
  /** Null until it is finished, and for a net with no activity to write one on. */
  report_written: boolean | null;
  to_fix: number;
}

export interface ExerciseCounty {
  name: string;
  status: 'shared' | 'not_shared' | 'no_team';
  finished: number | null;
  planned: number | null;
  took_part: number | null;
  messages_passed: number | null;
  exercises: ExerciseLine[];
}

export interface ExercisePerson { membership_id: number; name: string | null; callsign: string | null }
export interface ExerciseProgress { year: number; count: number; goal: number | null }

export interface TeamExercise extends ExerciseLine {
  kind: ExerciseKind;
  id: number;
  url: string | null;
  /** Null when this viewer may not read who was there. */
  people: ExercisePerson[] | null;
  may_edit: boolean;
}

export interface ExerciseYear {
  year: number;
  current_year: number;
  team_name: string;
  goal: number | null;
  finished: number;
  own: ExerciseProgress | null;
  member_goal: number | null;
  members: (ExercisePerson & { count: number })[] | null;
  exercises: TeamExercise[];
  /** A section's page only. */
  counties: ExerciseCounty[] | null;
}

export interface ExerciseChange {
  exercise_type: ExerciseType | null;
  modes: ExerciseMode[];
  message_goal: number | null;
  messages_passed: number | null;
  counts_as_exercise: boolean;
  version: number;
}
export interface ExerciseEditor extends ExerciseChange { may_mark: boolean; filed_messages: number | null }

export function exercisesApi(teamId: number) {
  const path = `/teams/${teamId}/exercises`;
  return {
    get: (year?: string) => api.get<ExerciseYear>(path, { params: { year: year || undefined } }),
    csv: (year?: string) => api.get<Blob>(`${path}.csv`, { params: { year: year || undefined }, responseType: 'blob' }),
    read: (kind: ExerciseKind, id: number) => api.get<ExerciseEditor>(`${path}/${kind}/${id}`),
    save: (kind: ExerciseKind, id: number, data: ExerciseChange) => api.put<ExerciseEditor>(`${path}/${kind}/${id}`, data),
  };
}
