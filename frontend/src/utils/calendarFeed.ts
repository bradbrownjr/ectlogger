// Google documents adding a calendar through "From URL":
// https://support.google.com/calendar/answer/37100?co=GENIE.Platform%3DDesktop&hl=en
// The prefilled cid link format is commonly used but is not documented there.
export function googleCalendarFeedUrl(webcalUrl: string): string {
  return `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalUrl)}`;
}
