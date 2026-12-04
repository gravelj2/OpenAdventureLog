import { describe, expect, it } from 'vitest';
import { parseOsmShortId } from './ids';

describe('parseOsmShortId', () => {
	it('reads the short form place search returns', () => {
		expect(parseOsmShortId('N123')).toEqual({ osm_type: 'node', osm_id: 123 });
		expect(parseOsmShortId(' W45 ')).toEqual({ osm_type: 'way', osm_id: 45 });
		expect(parseOsmShortId('R7')).toEqual({ osm_type: 'relation', osm_id: 7 });
	});

	it('ignores anything else', () => {
		for (const value of [null, undefined, '', 'N0', 'X12', 'n12', 'manual-1-2', 'ChIJabc', 12]) {
			expect(parseOsmShortId(value)).toBeNull();
		}
	});
});
