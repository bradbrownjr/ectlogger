export type SensitiveKind = 'email' | 'phone' | 'address' | 'ip';

export function contactFieldKind(field: string): SensitiveKind | undefined {
  const name = field.replace(/([a-z])([A-Z])/g, '$1_$2').toLowerCase().replace(/[^a-z0-9]+/g, '_');
  if (/(^|_)(ip|ip_address|ipv4|ipv6)$/.test(name)) return 'ip';
  if (/(^|_)(email(s|_address|_at_link)?|e_mail|distribution_list)$/.test(name)) return 'email';
  if (/(^|_)(phone(_number)?|telephone|mobile|tel)$/.test(name)) return 'phone';
  if (/(^|_)(address(_[12])?|street(_address)?)$/.test(name)) return 'address';
}

// Some system labels and imported values arrive already formatted. Only scan
// these at known display sites. Chat, notes and other free text bypass this.
const contacts = /(?<email>[\w.!#$%&'*+/=?^\x60{|}~-]+@[\w-]+(?:\.[\w-]+)+(?![\w-]))|(?<ip>(?<![\w.:])(?:\d{1,3}(?:\.\d{1,3}){3}|(?:[\da-f]{0,4}:){2,}[\da-f:]{0,39}(?:\.\d{1,3}){0,3})(?![\w.:]))|(?<phone>(?<![\w\d])(?:\+?1[ .-]?)?(?:\(\d{3}\)[ .-]?|\d{3}[ .-]?)\d{3}[ .-]?\d{4}(?!\d))|(?<address>\b\d+[A-Z]? +(?:[\w.'-]+ +){1,6}(?:street|st\.?|road|rd\.?|avenue|ave\.?|lane|ln\.?|drive|dr\.?|boulevard|blvd\.?|way|court|ct\.?|place|pl\.?|highway|hwy\.?|terrace|ter\.?|circle|cir\.?|trail|trl\.?)\b)/gi;

export function contactMatches(text: string) {
  return Array.from(text.matchAll(contacts), (match) => ({
    value: match[0],
    index: match.index!,
    kind: Object.entries(match.groups!).find(([, value]) => value !== undefined)![0] as SensitiveKind,
  }));
}

/** Plain-text version of the hiding, for text that sits inside a button or a
 *  link, where a reveal bar cannot nest. Public mode shows a dash run instead. */
export function maskContacts(text: string, enabled: boolean): string {
  if (!enabled || !text) return text;
  return text.replace(contacts, '••••••');
}
