import { describe, expect, it } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import { render } from 'vitest-browser-svelte';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../locales/en.json';
import MoneyInput from './MoneyInput.svelte';

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

describe('MoneyInput', () => {
	it('shows the amount it was given', async () => {
		render(MoneyInput, {
			label: 'Price',
			value: { amount: 12.5, currency: 'USD' }
		});
		await expect.element(page.getByRole('textbox', { name: 'Price' })).toHaveValue('12.5');
	});

	it('shows the placeholder when there is no amount', async () => {
		render(MoneyInput, { label: 'Price', value: { amount: null, currency: 'USD' } });
		const field = page.getByRole('textbox', { name: 'Price' });
		await expect.element(field).toHaveValue('');
		await expect.element(field).toHaveAttribute('placeholder', '0.00');
		await expect.element(field).toHaveAttribute('inputmode', 'decimal');
	});

	it('reads a typed amount and marks one it cannot read', async () => {
		const value = { amount: null as number | null, currency: 'USD' };
		render(MoneyInput, { label: 'Price', value });
		const field = page.getByRole('textbox', { name: 'Price' });

		await userEvent.fill(field, '$12,50');
		expect(value.amount).toBe(12.5);
		await expect.element(field).toHaveAttribute('aria-invalid', 'false');

		await userEvent.fill(field, '12a');
		expect(value.amount).toBeNull();
		await expect.element(field).toHaveAttribute('aria-invalid', 'true');
	});
});
