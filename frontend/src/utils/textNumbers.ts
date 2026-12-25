/** +12075550123 as (207) 555-0123. Anything else is shown as it is. */
export function showNumber(number: string | null | undefined): string {
  const parts = /^\+1(\d{3})(\d{3})(\d{4})$/.exec(number ?? '');
  return parts ? `(${parts[1]}) ${parts[2]}-${parts[3]}` : number ?? '';
}

/** The pages on this site that a phone company or Twilio asks for. */
export const TEXTING_PAGES = { signUp: '/texting', terms: '/texting/terms', privacy: '/texting/privacy' } as const;
