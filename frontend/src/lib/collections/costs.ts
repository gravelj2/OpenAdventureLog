import type { Collection } from '#lib/types.js';
import { DEFAULT_CURRENCY, formatMoney, toMoneyValue } from '#lib/money.js';

export type CostCategory = 'lodging' | 'transportation' | 'location';

export type CostEntry = {
	currency: string;
	amount: number;
	category: CostCategory;
	/** Fork: an optional stop is listed with its cost but left out of the total. */
	optional?: boolean;
	/** What to call the entry when it is listed on its own (optional stops). */
	label?: string;
};

export type OptionalCost = { label: string; amount: number; formattedAmount: string };

export type CurrencyBreakdown = {
	currency: string;
	total: number;
	formattedTotal: string;
	categories: Array<{
		category: CostCategory;
		label: string;
		total: number;
		count: number;
		formattedTotal: string;
	}>;
	optional: OptionalCost[];
};

export function buildCostEntries(
	current: Collection | null,
	fallbackCurrency: string
): CostEntry[] {
	if (!current) return [];
	const entries: CostEntry[] = [];
	const fallback = fallbackCurrency || DEFAULT_CURRENCY;

	const push = (
		price: number | string | null | undefined,
		priceCurrency: string | null | undefined,
		category: CostCategory,
		extra: Pick<CostEntry, 'optional' | 'label'> = {}
	) => {
		if (price === null || price === undefined || price === '') return;
		const moneyValue = toMoneyValue(price, priceCurrency, fallback);
		if (moneyValue.amount === null || moneyValue.amount === undefined) return;
		entries.push({
			currency: moneyValue.currency || fallback,
			amount: moneyValue.amount,
			category,
			...extra
		});
	};

	// Fork (Phase 3): places count by the cost of their stops on the plan, never by the place's
	// own price. Same rule as the trip book (backend pdf/data.py cost_summary).
	const placeNames = new Map((current.locations ?? []).map((place) => [place.id, place.name]));
	for (const stop of current.itinerary ?? []) {
		if (stop.content_type !== 'location') continue;
		push(stop.price, stop.price_currency, 'location', {
			optional: Boolean(stop.is_optional),
			label: stop.title?.trim() || placeNames.get(stop.object_id) || ''
		});
	}
	for (const item of current.transportations ?? [])
		push(item.price, item.price_currency, 'transportation');
	for (const item of current.lodging ?? []) push(item.price, item.price_currency, 'lodging');

	return entries;
}

export function summarizeCostEntries(
	entries: CostEntry[],
	locale: string,
	labels: Record<CostCategory, string>
): CurrencyBreakdown[] {
	const currencyBuckets: Record<
		string,
		{
			total: number;
			categories: Record<CostCategory, { total: number; count: number }>;
			optional: { label: string; amount: number }[];
		}
	> = {};

	for (const { currency, amount, category, optional, label } of entries) {
		if (amount === null || amount === undefined || Number.isNaN(amount)) continue;
		const safeCurrency = currency || DEFAULT_CURRENCY;
		currencyBuckets[safeCurrency] ??= {
			total: 0,
			categories: {} as Record<CostCategory, { total: number; count: number }>,
			optional: []
		};

		const bucket = currencyBuckets[safeCurrency];
		if (optional) {
			bucket.optional.push({ label: label || labels[category], amount });
			continue;
		}
		bucket.total += amount;
		bucket.categories[category] ??= { total: 0, count: 0 };
		bucket.categories[category].total += amount;
		bucket.categories[category].count += 1;
	}

	const format = (value: number, currency: string) =>
		formatMoney({ amount: value, currency }, locale) || `${currency} ${value}`;

	return Object.entries(currencyBuckets)
		.map(([currency, data]) => ({
			currency,
			total: data.total,
			formattedTotal: format(data.total, currency),
			categories: Object.entries(data.categories).map(([categoryKey, info]) => {
				const category = categoryKey as CostCategory;
				return {
					category,
					label: labels[category],
					total: info.total,
					count: info.count,
					formattedTotal: format(info.total, currency)
				};
			}),
			optional: data.optional.map((entry) => ({
				...entry,
				formattedAmount: format(entry.amount, currency)
			}))
		}))
		.sort((a, b) => a.currency.localeCompare(b.currency));
}
