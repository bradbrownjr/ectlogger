import { describe, expect, it } from 'vitest';
import { guessColumns, guessHeaderRow, guessSupportedColumn, readImportedLocations, typeFromFileName } from './teamLocationImport';

const ROWS = [
  ['Example County shelters 2026'],
  ['Site Name', 'Street', 'Municipality', 'Supported', 'Capacity', 'Lat', 'Long'],
  ['Riverside School shelter', '1 Example Rd', 'Exampleton', 'Yes', '150', '43.1', '-70.2'],
  ['Lakeview Middle School', '2 Example Rd', 'Lakeview', 'no', '200', '', ''],
  ['', 'orphan row', '', '', '', '', ''],
  ['Cove Hall', '', 'Cove', '', '', '', ''],
];

describe('readImportedLocations', () => {
  const header = guessHeaderRow(ROWS);
  const map = guessColumns(ROWS[header]);
  const supported = guessSupportedColumn(ROWS[header]);

  it('finds the headings, the columns and the supported column', () => {
    expect(header).toBe(1);
    expect(map.name).toBe(0);
    expect(supported).toBe(3);
  });

  it('shapes each row as a location, in file order, counting the rows it skips', () => {
    const { items, skipped } = readImportedLocations(ROWS, header, map, supported, 'ME', 'shelter');
    expect(skipped).toBe(1);
    expect(items.map((i) => i.name)).toEqual(['Riverside School shelter', 'Lakeview Middle School', 'Cove Hall']);
    // Street, then town and state, make the address; both coordinates make the coordinates.
    expect(items[0]).toMatchObject({ address: '1 Example Rd, Exampleton, ME', coordinates: '43.1, -70.2', location_type: 'shelter' });
    expect(items[2]).toMatchObject({ address: 'Cove, ME', coordinates: null });
  });

  it('marks a row supported only when the supported column says yes, rows lining up past a skipped one', () => {
    const { items } = readImportedLocations(ROWS, header, map, supported, '', 'shelter');
    expect(items.map((i) => i.is_supported)).toEqual([true, false, false]);
  });

  it('is not supported at all without a supported column, and keeps the other columns', () => {
    const { items } = readImportedLocations(ROWS, header, map, null, '', 'pod');
    expect(items.every((i) => i.is_supported === false)).toBe(true);
    expect(items[0].details).toMatchObject({ Capacity: '150', Supported: 'Yes' });
  });

  it('reads the supported column into the flag and does not keep it as an extra column', () => {
    const { items } = readImportedLocations(ROWS, header, map, supported, '', 'shelter');
    expect(items[0].details).toEqual({ Capacity: '150' });
  });
});

describe('guessSupportedColumn and typeFromFileName', () => {
  it('reads staffed, supported and we staff headings, and nothing else', () => {
    expect(guessSupportedColumn(['Name', 'Staffed?'])).toBe(1);
    expect(guessSupportedColumn(['Name', 'We staff'])).toBe(1);
    expect(guessSupportedColumn(['Name', 'Capacity', 'Notes'])).toBeNull();
  });
  it('guesses the type from the file name, with shelter as the usual list', () => {
    expect(typeFromFileName('Cumberland PODs 2026.xlsx')).toBe('pod');
    expect(typeFromFileName('Hospital list.csv')).toBe('hospital');
    expect(typeFromFileName('sites.csv')).toBe('shelter');
  });
});
