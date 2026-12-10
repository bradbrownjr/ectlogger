import { describe, expect, it } from 'vitest';
import { CA_REGIONS, COUNTRY_CODES, US_REGIONS, countryName, countryOptions, countryValue, regionAfterCountryChange, regionChoices } from './teamPlaces';

describe('team places', () => {
  it('lists 249 unique ISO codes', () => {
    expect(COUNTRY_CODES).toHaveLength(249);
    expect(new Set(COUNTRY_CODES).size).toBe(249);
    expect(COUNTRY_CODES.every((code) => /^[A-Z]{2}$/.test(code))).toBe(true);
  });

  it('names countries and sorts by name', () => {
    expect(countryName('US')).toBe('United States');
    const names = countryOptions().map((option) => option.name);
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b, 'en')));
  });

  it('offers states for the US and provinces for Canada only', () => {
    expect(regionChoices('US')).toBe(US_REGIONS);
    expect(regionChoices('CA')).toBe(CA_REGIONS);
    expect(regionChoices('GB')).toBeNull();
    expect(regionChoices(null)).toBeNull();
    expect(US_REGIONS).toContain('Maine');
    expect(CA_REGIONS).toContain('Quebec');
  });

  it('keeps a region only while the new country allows it', () => {
    expect(regionAfterCountryChange('CA', 'Maine')).toBe('');
    expect(regionAfterCountryChange('US', 'Maine')).toBe('Maine');
    expect(regionAfterCountryChange('GB', 'Kent')).toBe('Kent');
  });

  it('sends only a listed country', () => {
    expect(countryValue('CA')).toBe('CA');
    expect(countryValue('ZZ')).toBeNull();
    expect(countryValue('')).toBeNull();
  });
});
