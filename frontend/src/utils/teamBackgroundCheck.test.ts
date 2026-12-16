import { describe, expect, it } from 'vitest';
import {
  backgroundActionText, backgroundChip, backgroundCountsText, backgroundDates, backgroundReasonLabel, backgroundRecordText,
  rosterHasBackground,
} from './teamBackgroundCheck';

describe('background check wording', () => {
  it('tells a member what to do for each step, and that the agency is waiting once it is submitted', () => {
    expect(backgroundActionText('not_started', 'Cumberland County EMA', true))
      .toBe('Background check: download the form, sign it and send it to Cumberland County EMA');
    expect(backgroundActionText('sent', 'Cumberland County EMA', true)).toContain('send it to Cumberland County EMA');
    expect(backgroundActionText('unknown', 'Cumberland County EMA', true)).toContain('download the form');
    expect(backgroundActionText('submitted', 'Cumberland County EMA', true))
      .toBe('Waiting for Cumberland County EMA to approve your background check');
    expect(backgroundActionText('renewal', 'Cumberland County EMA', true))
      .toBe('Background check due again: download the form, sign it and send it to Cumberland County EMA');
  });

  it('does not promise a download when the team set no form, and falls back when there is no agency', () => {
    expect(backgroundActionText('not_started', 'Cumberland County EMA', false))
      .toBe('Background check: get the form from your team, sign it and send it to Cumberland County EMA');
    expect(backgroundActionText('not_started', null, true)).toBe('Background check: download the form, sign it and send it to your team');
    expect(backgroundActionText('submitted', undefined, true)).toBe('Waiting for the agency to approve your background check');
  });

  it('says nothing when there is nothing to do', () => {
    expect(backgroundActionText(null, 'X', true)).toBeNull();
    expect(backgroundRecordText({ required: false, may_submit: false }, 'not_started')).toBeNull();
    expect(backgroundRecordText({ required: true, needed: null, may_submit: false }, 'approved')).toBe('Your background check is approved.');
    expect(backgroundRecordText({ required: true, needed: null, may_submit: false }, 'unknown')).toBeNull();
  });

  it('words the staff chip and counts', () => {
    expect(backgroundChip({ background_check_needed: 'sent' })).toBe('Background check: Sent');
    expect(backgroundChip({ background_check_needed: 'renewal' })).toBe('Background check: Renewal due');
    expect(backgroundChip({ background_check_needed: null })).toBe('');
    expect(backgroundReasonLabel('not_started')).toBe('Not started');
    expect(backgroundCountsText({ not_started: 3, submitted: 2 })).toBe('3 not started, 2 waiting on the agency');
    expect(backgroundCountsText({ unknown: 1, sent: 1, renewal: 1 })).toBe('1 not recorded, 1 with the form, 1 renewal due');
    expect(backgroundCountsText({ renewal: 2 })).toBe('2 renewals due');
  });

  it('lists the dates a record holds, and knows when the roster carries the flag', () => {
    expect(backgroundDates({ background_check_sent_on: '2026-11-02', background_check_submitted_on: null, background_check_on: '2026-12-01' }))
      .toEqual([['Sent', '2026-11-02'], ['Approved', '2026-12-01']]);
    expect(rosterHasBackground([{}, { background_check_needed: null }])).toBe(true);
    expect(rosterHasBackground([{}])).toBe(false);
  });
});
