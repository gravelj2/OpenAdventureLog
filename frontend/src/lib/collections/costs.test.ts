import { describe, expect, it } from 'vitest';
import type { Collection } from '#lib/types.js';
import { buildCostEntries, summarizeCostEntries } from './costs';

const labels = { lodging: 'Stays', transportation: 'Transport', location: 'Places' };

function trip(): Collection {
	return {
		locations: [
			{ id: 'eiffel', name: 'Eiffel Tower', price: 99, price_currency: 'USD' },
			{ id: 'louvre', name: 'Louvre', price: 17, price_currency: 'EUR' }
		],
		lodging: [{ price: '540', price_currency: 'EUR' }],
		transportations: [
			{ price: 780, price_currency: 'USD' },
			{ price: null, price_currency: 'USD' }
		],
		itinerary: [
			{
				content_type: 'location',
				object_id: 'eiffel',
				title: 'Summit',
				price: '31',
				price_currency: 'USD'
			},
			{ content_type: 'location', object_id: 'eiffel', title: null, price: null },
			{
				content_type: 'location',
				object_id: 'louvre',
				is_optional: true,
				price: '22',
				price_currency: 'EUR'
			},
			{ content_type: 'lodging', object_id: 'hotel', price: '999', price_currency: 'EUR' }
		]
	} as unknown as Collection;
}

describe('trip costs (fork, Phase 3)', () => {
	it('counts stops, not places, and lists optional stops apart', () => {
		const summary = summarizeCostEntries(buildCostEntries(trip(), 'USD'), 'en-US', labels);
		const byCurrency = Object.fromEntries(summary.map((group) => [group.currency, group]));

		expect(byCurrency.USD.total).toBe(811);
		expect(byCurrency.USD.categories.map((c) => [c.category, c.count])).toEqual([
			['location', 1],
			['transportation', 1]
		]);
		expect(byCurrency.EUR.total).toBe(540);
		expect(byCurrency.EUR.optional.map((o) => [o.label, o.amount])).toEqual([['Louvre', 22]]);
	});

	it('shows a currency that only has optional stops', () => {
		const onlyOptional = {
			locations: [{ id: 'a', name: 'Spa' }],
			itinerary: [
				{
					content_type: 'location',
					object_id: 'a',
					is_optional: true,
					title: 'Massage',
					price: 60,
					price_currency: 'CHF'
				}
			]
		} as unknown as Collection;
		const [chf] = summarizeCostEntries(buildCostEntries(onlyOptional, 'USD'), 'en-US', labels);
		expect([chf.currency, chf.total, chf.optional[0].label]).toEqual(['CHF', 0, 'Massage']);
	});

	it('a zero cost is a real cost', () => {
		const free = {
			locations: [{ id: 'a', name: 'Park' }],
			itinerary: [{ content_type: 'location', object_id: 'a', price: 0, price_currency: 'EUR' }]
		} as unknown as Collection;
		const [eur] = summarizeCostEntries(buildCostEntries(free, 'USD'), 'en-US', labels);
		expect([eur.total, eur.categories[0].count]).toEqual([0, 1]);
	});
});
