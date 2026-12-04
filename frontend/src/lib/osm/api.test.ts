import { describe, expect, it } from 'vitest';
import { tagChanges } from './api';

describe('tagChanges', () => {
	it('lists only changed tags, with null for a removed one', () => {
		expect(
			tagChanges(
				{ name: 'Café Lune', website: 'https://old.example', phone: '+33 1' },
				{ name: 'Café Lune', website: 'https://new.example', phone: '  ', opening_hours: '' }
			)
		).toEqual({ website: 'https://new.example', phone: null });
	});

	it('ignores spacing the server would remove', () => {
		expect(tagChanges({ name: 'Café Lune' }, { name: '  Café   Lune ' })).toEqual({});
	});
});

import { formValues } from './api';

describe('formValues', () => {
	it("keeps a place's contact: scheme", () => {
		const values = formValues({ name: 'Lune', 'contact:website': 'https://lune.example' });
		expect(values['contact:website']).toBe('https://lune.example');
		expect(values.website).toBeUndefined();
		expect(values.phone).toBe('');
	});
});
