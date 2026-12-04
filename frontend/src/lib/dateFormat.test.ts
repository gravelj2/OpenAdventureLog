import { describe, expect, it } from 'vitest';
import { formatDisplayDate, formatWeekday } from './dateFormat.js';

describe('weekday', () => {
	it('names the day of the week of a date-only value', () => {
		expect(formatWeekday('2026-11-20', 'mdy')).toBe('Friday');
		expect(formatWeekday('2026-11-26T00:00:00Z', 'mdy')).toBe('Thursday');
		expect(formatWeekday(null, 'mdy')).toBe('');
		expect(formatWeekday('not a date', 'mdy')).toBe('');
	});

	it('can lead a full date', () => {
		expect(formatDisplayDate('2026-11-20', 'mdy', { weekday: 'long' })).toBe(
			'Friday, Nov 20, 2026'
		);
	});
});
