<script lang="ts">
	// Fork: the time picker of DateInput on its own, for times whose date comes from elsewhere
	// (a stop on a trip day). DateInput uses it too, so both look and behave the same.
	import type { Attachment } from 'svelte/attachments';
	import { page } from '$app/state';
	import ClockIcon from '~icons/mdi/clock-outline';
	import CloseIcon from '~icons/mdi/close';
	import { normalizeDateFormat, formatDisplayTime, prefersHour12 } from '#lib/dateFormat.js';
	import { attachPopoverFlip } from '#lib/utils/flipDropdown.js';

	interface Props {
		/** "HH:MM" (24-hour), or empty for no time. */
		value?: string | null;
		label?: string;
		id?: string;
		disabled?: boolean;
		readonly?: boolean;
		placeholder?: string;
		size?: 'xs' | 'sm' | 'md';
		clearable?: boolean;
		onchange?: (value: string) => void;
	}

	let {
		value = $bindable(''),
		label,
		id,
		disabled = false,
		readonly = false,
		placeholder = 'Pick a time',
		size = 'md',
		clearable = true,
		onchange
	}: Props = $props();

	const uid = $props.id();
	const uniqueId = $derived(id || `${uid}-time`);
	const popoverId = $derived(`${uniqueId}-popover`);
	const anchorName = $derived(`--${uniqueId.replace(/[^a-zA-Z0-9_-]/g, '')}`);

	const preference = $derived(normalizeDateFormat(page.data?.user?.date_format));
	const hour12 = $derived(prefersHour12(preference));
	const time = $derived(value ? value.substring(0, 5) : '');
	const hasTime = $derived(Boolean(time));
	const displayTime = $derived(hasTime ? formatDisplayTime(time, preference) : placeholder);
	const hourOptions = $derived(
		hour12
			? [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
			: Array.from({ length: 24 }, (_, index) => index)
	);
	const minuteOptions = Array.from({ length: 60 }, (_, index) => index);

	const clock = $derived.by(() => {
		const match = /^(\d{1,2}):(\d{2})/.exec(time || '00:00');
		const hours = Math.min(23, Math.max(0, Number(match?.[1] ?? 0) || 0));
		const minutes = Math.min(59, Math.max(0, Number(match?.[2] ?? 0) || 0));
		return {
			hours,
			minutes,
			period: hours >= 12 ? ('PM' as const) : ('AM' as const),
			hour12Value: hours % 12 === 0 ? 12 : hours % 12
		};
	});

	const sizeClass = $derived(size === 'xs' ? 'input-xs' : size === 'sm' ? 'input-sm' : '');
	const controlHeightClass = $derived(size === 'md' ? 'time-input-md' : '');
	const canClear = $derived(!!(clearable && hasTime && !readonly && !disabled));

	function to24Hour(hour: number, period: 'AM' | 'PM') {
		if (period === 'AM') return hour === 12 ? 0 : hour;
		return hour === 12 ? 12 : hour + 12;
	}

	function commit(hours: number, minutes: number) {
		value = `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`;
		onchange?.(value);
	}

	function selectHour(hour: number) {
		commit(hour12 ? to24Hour(hour, clock.period) : hour, clock.minutes);
	}

	function selectMinute(minute: number) {
		commit(clock.hours, minute);
	}

	function selectPeriod(period: 'AM' | 'PM') {
		commit(to24Hour(clock.hour12Value, period), clock.minutes);
	}

	function clear() {
		value = '';
		onchange?.('');
	}

	const scrollSelection: Attachment<HTMLElement> = (element) => {
		const detachFlip = attachPopoverFlip(element, () => document.getElementById(uniqueId), 360);
		const onToggle = (event: Event) => {
			if ((event as ToggleEvent).newState !== 'open') return;
			element.querySelectorAll('[aria-pressed="true"]').forEach((node) => {
				node.scrollIntoView({ block: 'center' });
			});
		};
		element.addEventListener('toggle', onToggle);
		return () => {
			detachFlip();
			element.removeEventListener('toggle', onToggle);
		};
	};
</script>

{#if label}
	<label class="field-label" for={uniqueId}>{label}</label>
{/if}

<div class={['time-input', canClear && 'join']}>
	<button
		type="button"
		id={uniqueId}
		popovertarget={popoverId}
		class={[
			'input time-input-button justify-start font-normal',
			sizeClass,
			controlHeightClass,
			canClear && 'join-item'
		]}
		style:anchor-name={anchorName}
		disabled={disabled || readonly}
		aria-label={label ? undefined : 'Time'}
	>
		<ClockIcon
			class={size === 'md' ? 'size-4 shrink-0 opacity-60' : 'size-3.5 shrink-0 opacity-60'}
		/>
		<span class={['truncate', !hasTime && 'text-base-content/50']}>{displayTime}</span>
	</button>
	{#if canClear}
		<button
			type="button"
			class={['input time-input-clear join-item', sizeClass, controlHeightClass]}
			onclick={clear}
			aria-label="Clear time"
		>
			<CloseIcon class="h-4 w-4" />
		</button>
	{/if}
</div>

<div
	{@attach scrollSelection}
	popover
	id={popoverId}
	class="dropdown time-popover bg-base-100 rounded-box shadow-lg"
	style:position-anchor={anchorName}
>
	<p class="mb-2 text-center text-base font-semibold tabular-nums">{displayTime}</p>
	<div class="time-picker">
		<div class="time-col">
			<span class="time-col-label">Hour</span>
			<div class="time-col-list">
				{#each hourOptions as hour (hour)}
					{@const selected =
						hasTime && (hour12 ? hour === clock.hour12Value : hour === clock.hours)}
					<button
						type="button"
						class={['btn btn-sm', selected ? 'btn-primary' : 'btn-ghost']}
						aria-pressed={selected}
						onclick={() => selectHour(hour)}
					>
						{hour12 ? hour : String(hour).padStart(2, '0')}
					</button>
				{/each}
			</div>
		</div>
		<div class="time-col">
			<span class="time-col-label">Minute</span>
			<div class="time-col-list">
				{#each minuteOptions as minute (minute)}
					{@const selected = hasTime && minute === clock.minutes}
					<button
						type="button"
						class={['btn btn-sm', selected ? 'btn-primary' : 'btn-ghost']}
						aria-pressed={selected}
						onclick={() => selectMinute(minute)}
					>
						{String(minute).padStart(2, '0')}
					</button>
				{/each}
			</div>
		</div>
		{#if hour12}
			<div class="time-col">
				<span class="time-col-label" aria-hidden="true">&nbsp;</span>
				<div class="flex flex-col gap-1">
					{#each ['AM', 'PM'] as const as period (period)}
						{@const selected = hasTime && clock.period === period}
						<button
							type="button"
							class={['btn btn-sm', selected ? 'btn-primary' : 'btn-ghost']}
							aria-pressed={selected}
							onclick={() => selectPeriod(period)}
						>
							{period}
						</button>
					{/each}
				</div>
			</div>
		{/if}
	</div>
</div>

<style>
	.time-input {
		display: flex;
		width: 100%;
		min-width: 0;
		align-items: stretch;
	}

	.time-input-button {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		flex: 1 1 auto;
		width: 100%;
		min-width: 0;
		max-width: none;
		padding-inline: 0.65rem;
	}

	.time-input-md {
		height: 3rem;
		min-height: 3rem;
		font-size: 1rem;
	}

	.time-input-clear {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 3rem;
		min-width: 3rem;
		max-width: 3rem;
		padding-inline: 0;
		flex: 0 0 3rem;
		cursor: pointer;
	}

	.time-input-clear.input-sm,
	.time-input-clear.input-xs {
		width: 2rem;
		min-width: 2rem;
		max-width: 2rem;
		flex-basis: 2rem;
	}

	.time-popover {
		padding: 0.75rem;
	}

	.time-picker {
		display: flex;
		align-items: flex-start;
		gap: 0.75rem;
	}

	.time-col {
		display: flex;
		flex-direction: column;
		gap: 0.35rem;
	}

	.time-col:has(.time-col-list) {
		min-width: 4.25rem;
	}

	.time-col-label {
		font-size: 0.75rem;
		line-height: 1rem;
		font-weight: 600;
		opacity: 0.6;
	}

	.time-col-list {
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		max-height: 14rem;
		overflow-y: auto;
		scrollbar-width: thin;
		padding-inline: 0.1rem;
	}

	.time-col-list .btn {
		width: 100%;
	}
</style>
