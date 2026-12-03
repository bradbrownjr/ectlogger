import { describe, it, expect } from 'vitest';
import { didAdminModeTimeOut, shouldPromptForAdminMode } from './adminModeClose';

describe('shouldPromptForAdminMode', () => {
  it("only prompts for a person's first request", () => {
    expect(shouldPromptForAdminMode(false, false)).toBe(true);
    expect(shouldPromptForAdminMode(true, false)).toBe(false);
    expect(shouldPromptForAdminMode(false, true)).toBe(false);
    expect(shouldPromptForAdminMode(true, true)).toBe(false);
  });
});

describe('didAdminModeTimeOut', () => {
  it('detects a close that was not a manual lock', () => {
    expect(didAdminModeTimeOut(true, false, false)).toBe(true);
    expect(didAdminModeTimeOut(true, false, true)).toBe(false);
    expect(didAdminModeTimeOut(false, false, false)).toBe(false);
    expect(didAdminModeTimeOut(false, true, false)).toBe(false);
    expect(didAdminModeTimeOut(true, true, false)).toBe(false);
  });
});
