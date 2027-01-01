import { describe, it, expect } from 'vitest';
import { ms, percent, duration, timestamp, defaultRange } from './utils';
describe('formatting and ranges', () => {
  it('preserves missing measurements and real zeros', () => {
    expect(ms(null)).toBe('—');
    expect(percent(undefined)).toBe('—');
    expect(ms(0)).toBe('0 ms');
    expect(percent(0)).toBe('0.00%');
    expect(ms(NaN)).toBe('—');
  });
  it('formats measurements in backend units', () => {
    expect(ms(12.34)).toBe('12.3 ms');
    expect(percent(99.555)).toBe('99.56%');
  });
  it('only reports valid elapsed durations', () => {
    expect(duration('2027-01-01T00:00:00Z', '2027-01-01T00:00:02Z')).toBe(
      '2.00 s',
    );
    expect(duration('bad', 'bad')).toBe('Not available');
    expect(duration('2027-01-02', '2027-01-01')).toBe('Not available');
  });
  it('formats dates and handles unavailable timestamps', () => {
    expect(timestamp(null)).toBe('Not available');
    expect(timestamp('bad')).toBe('Not available');
    expect(timestamp('2027-01-01T12:00:00Z')).toContain('2027');
  });
  it('uses a seven-day reporting window', () => {
    const range = defaultRange();
    expect(Date.parse(range.end_at) - Date.parse(range.start_at)).toBe(
      7 * 86400000,
    );
  });
});
