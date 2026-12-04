import { describe, expect, it } from 'vitest';
import { readOpeningHours } from './hours';

const plain = (hhmm: string) => hhmm;

describe('readOpeningHours', () => {
	it('reads the common shape, one line per group of days', () => {
		expect(readOpeningHours('Mo-Fr 09:00-17:00; Sa 10:00-14:00; Su off', plain)).toEqual([
			{ days: 'Mon–Fri', times: ['09:00 – 17:00'] },
			{ days: 'Sat', times: ['10:00 – 14:00'] },
			{ days: 'Sun', times: 'closed' }
		]);
	});

	it('reads split hours, day lists, a whole week and midnight', () => {
		expect(readOpeningHours('Mo-Su 11:30-14:00,17:00-24:00; Sa,PH 10:00-02:00', plain)).toEqual([
			{ days: 'Every day', times: ['11:30 – 14:00', '17:00 – 00:00'] },
			{ days: 'Sat, Holidays', times: ['10:00 – 02:00'] }
		]);
	});

	it('reads a rule without days as every day', () => {
		expect(readOpeningHours('10:00-18:00', plain)).toEqual([
			{ days: 'Every day', times: ['10:00 – 18:00'] }
		]);
	});

	it('says always open for 24/7', () => {
		expect(readOpeningHours('24/7', plain)).toBe('always');
	});

	it('uses the viewer time format', () => {
		const lines = readOpeningHours('Mo 09:00-17:00', (t) => `<${t}>`);
		expect(lines).toEqual([{ days: 'Mon', times: ['<09:00> – <17:00>'] }]);
	});

	it('gives up on anything it cannot read for sure', () => {
		for (const value of [
			'',
			null,
			'Jan-Mar Mo-Fr 09:00-17:00',
			'Mo-Fr sunrise-sunset',
			'Mo-Fr 09:00-17:00 "by appointment"',
			'week 1-20 Mo 10:00-12:00',
			'Mo-Fr 9-5',
			'09:30-23:45; Jun 21-Sep 02: 09:00-00:45; Jul 14,Jul 15 off'
		]) {
			expect(readOpeningHours(value, plain)).toBeNull();
		}
	});
});
