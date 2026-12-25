import api from './api';

export interface MeetingRepresentative {
  name: string | null;
  callsign: string | null;
  titles: string[];
}

export interface SectionMeetingLine {
  date: string;
  name: string;
  who: MeetingRepresentative[];
  count: number;
}

export const attendanceLabels = {
  present: 'Present',
  not_recorded: 'Not recorded',
  not_shared: 'Not shared',
  no_ec: 'No EC',
  not_linked: 'Not linked yet',
};

export interface AttendanceCell {
  status: keyof typeof attendanceLabels;
  who: MeetingRepresentative[];
  count: number;
  represented_by: string | null;
  version: number;
}

export interface AttendanceCounty {
  county_id: number | null;
  team_id: number | null;
  name: string;
  cells: AttendanceCell[];
  attended: number;
  counted: number;
}

export interface AttendanceMeeting {
  id: number;
  name: string;
  date: string;
  open: boolean;
  may_open: boolean;
}

export interface MeetingAttendance {
  section_name: string;
  month: string;
  timezone: string;
  actions: { edit: boolean };
  meetings: AttendanceMeeting[];
  counties: AttendanceCounty[];
}

export function representativeLabel(person: MeetingRepresentative) {
  return [person.name, person.callsign, ...person.titles].filter(Boolean).join(', ');
}

export function sectionMeetingsApi(sectionId: number, month: string) {
  const path = `/teams/${sectionId}/meeting-attendance`;
  const params = { month: month || undefined };
  const entry = (boardId: number) => `${path}/${boardId}/counties`;
  return {
    get: () => api.get<MeetingAttendance>(path, { params }),
    csv: () => api.get<Blob>(`${path}.csv`, { params, responseType: 'blob' }),
    save: (boardId: number, county: AttendanceCounty, version: number, represented_by: string) =>
      api.put<MeetingAttendance>(entry(boardId), {
        ...(county.county_id !== null ? { county_id: county.county_id } : { team_id: county.team_id }),
        version, represented_by,
      }, { params }),
    remove: (boardId: number, countyId: number, version: number) =>
      api.delete<MeetingAttendance>(`${entry(boardId)}/${countyId}`, { params: { ...params, version } }),
  };
}
