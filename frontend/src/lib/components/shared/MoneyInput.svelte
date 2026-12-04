<script lang="ts">
	import type { MoneyValue } from '#lib/types.js';
	import { CURRENCY_OPTIONS, DEFAULT_CURRENCY } from '#lib/money.js';
	import { createEventDispatcher } from 'svelte';
	import { t } from 'svelte-i18n';
	import CurrencyDropdown from './CurrencyDropdown.svelte';

	interface Props {
		label: string | undefined;
		value: MoneyValue;
		currencyOptions?: string[];
		placeholder?: string;
		defaultCurrency?: string;
	}

	let {
		label,
		value = $bindable(),
		currencyOptions = CURRENCY_OPTIONS,
		placeholder = '0.00',
		defaultCurrency = DEFAULT_CURRENCY
	}: Props = $props();

	const dispatch = createEventDispatcher<{ change: MoneyValue }>();
	const suffix = Math.random().toString(36).slice(2, 8);
	const currencyId = `money-currency-${suffix}`;
	const amountId = `money-amount-${suffix}`;

	// Fork: a typed field, not a spinner. Accepts "12", "12.5", "12,50", "$12"; anything
	// else is marked invalid and leaves no amount.
	function parseAmount(text: string): number | null | undefined {
		const cleaned = text.replace(/[\s$€£¥]/g, '').replace(',', '.');
		if (cleaned === '') return null;
		if (!/^\d*\.?\d*$/.test(cleaned) || cleaned === '.') return undefined;
		return Number(cleaned);
	}

	function display(amount: number | null | undefined): string {
		return amount == null || Number.isNaN(amount) ? '' : String(amount);
	}

	let text = $state(display(value.amount));
	let invalid = $state(false);

	// Follow an amount set from outside (Clear, a reset form) without fighting the typing.
	$effect(() => {
		const amount = value.amount;
		const typed = parseAmount(text);
		if (typed !== undefined && typed !== (amount ?? null)) {
			text = display(amount);
			invalid = false;
		}
	});

	function updateAmount(event: Event) {
		text = (event.target as HTMLInputElement).value;
		const parsed = parseAmount(text);
		invalid = parsed === undefined;
		const amount = parsed ?? null;
		value.amount = amount;
		dispatch('change', { amount, currency: value.currency || defaultCurrency });
	}

	function updateCurrency(event: CustomEvent<string | null>) {
		const next: MoneyValue = {
			amount: value.amount,
			currency: event.detail || defaultCurrency
		};
		dispatch('change', next);
	}

	function clearValue() {
		dispatch('change', { amount: null, currency: defaultCurrency });
	}
</script>

<div class="flex flex-col">
	{#if label}
		<label class="field-label" for={amountId}>{label}</label>
	{/if}
	<div class="join w-full">
		<input
			id={amountId}
			type="text"
			inputmode="decimal"
			autocomplete="off"
			class={['input join-item min-w-0 flex-1 bg-base-100', invalid && 'input-error']}
			aria-invalid={invalid}
			{placeholder}
			value={text}
			oninput={updateAmount}
		/>
		<CurrencyDropdown
			id={currencyId}
			value={value.currency}
			{defaultCurrency}
			options={currencyOptions}
			on:change={updateCurrency}
		/>
		<button type="button" class="btn join-item bg-base-100" onclick={clearValue}>
			{$t('adventures.clear')}
		</button>
	</div>
</div>
