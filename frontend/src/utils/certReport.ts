// ========== ANNUAL CERT REPORT HELPERS ==========

/** A date input reports each keystroke in the year (0002-06-30), so only a whole date in range is asked for. */
export function completeDate(value: string, latest: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && value >= '2000-01-01' && value <= latest;
}
