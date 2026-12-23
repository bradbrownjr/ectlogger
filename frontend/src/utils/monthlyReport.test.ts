import { describe, expect, it } from 'vitest';
import { changeLine, exactTime, formatValue, monthLabel, rowChoices, rowLabel, typedNumber, typedText } from './monthlyReport';

const categories = { '8': 'Exercises', '9': 'Training events', '10': 'Public service events', '15': 'Unclassified events' };

describe('monthly report words', () => {
  it('shows person-hours to one decimal and counts whole', () => {
    expect(formatValue('hours_9', 7)).toBe('7.0');
    expect(formatValue('count_9', 2)).toBe('2');
    expect(formatValue('nts_sessions', null)).toBe('');
    expect(exactTime(450)).toBe('7 h 30 min (450 minutes)');
    expect(exactTime(120)).toBe('2 h (120 minutes)');
    expect(exactTime(1)).toBe('1 min (1 minute)');
    expect(exactTime(0)).toBe('0 min (0 minutes)');
  });

  it('takes only a figure the server would', () => {
    expect(typedNumber('count_8', ' 3 ')).toBe(3);
    expect(typedNumber('hours_8', '5.5')).toBe(5.5);
    for (const text of ['', '5.5', '-1', '1e3', 'two']) expect(typedNumber('count_8', text)).toBeNull();
    expect(typedNumber('hours_8', '1000001')).toBeNull();
  });

  it('offers a net session only for a net', () => {
    expect(rowChoices({ net_id: 4 }, categories)).toEqual(['net', '8', '9', '10', '15', 'off']);
    expect(rowChoices({ net_id: null }, categories)).toEqual(['8', '9', '10', '15', 'off']);
    expect(rowLabel('9', categories)).toBe('9. Training events');
    expect(rowLabel('net', categories)).toBe('Net session (items 5 and 7)');
  });

  it('keeps following the draft when the text was saved as drafted', () => {
    expect(typedText('Maine ', 'Maine')).toBeNull();
    expect(typedText('', 'Maine')).toBe('');
    expect(typedText('Vermont', 'Maine')).toBe('Vermont');
  });

  it('says what changed since submitting', () => {
    expect(monthLabel('2026-11')).toBe('November 2026');
    expect(changeLine({ key: 'net_sessions', item: '5', label: 'Net sessions held', was: 2, now: 3 }))
      .toBe('Item 5, Net sessions held: 2 when submitted, 3 now.');
    expect(changeLine({ key: 'comments', item: '', label: 'Administrative and other comments', was: null, now: null }))
      .toBe('Administrative and other comments: the drafted text is different now.');
  });
});
