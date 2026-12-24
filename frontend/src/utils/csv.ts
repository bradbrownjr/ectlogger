export const quoteCsvCell = (value: string): string => `"${value.replace(/"/g, '""')}"`;

/** The browser counterpart to backend/app/utils_csv.py. Only text can start a formula. */
export function writeSpreadsheetCsv(rows: ReadonlyArray<ReadonlyArray<string | number | null>>): string {
  return rows.map((row) => row.map((value) => {
    if (typeof value === 'number') return String(value);
    const text = value ?? '';
    return quoteCsvCell(/^[=+@\t\r-]/.test(text) ? `'${text}` : text);
  }).join(',')).join('\r\n');
}
