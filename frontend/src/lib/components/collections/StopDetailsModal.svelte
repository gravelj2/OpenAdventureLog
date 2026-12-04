<script lang="ts">
	// Fork: "Edit this stop" for reading. The Read tab opens it from a stop's title; the place
	// name in it links to the place's own page and the address stays selectable text.
	import { t } from 'svelte-i18n';
	import type { Collection, CollectionItineraryDay, Location } from '#lib/types.js';
	import { formatMoney, toMoneyValue } from '#lib/money.js';
	import {
		formatDisplayDate,
		formatDisplayTime,
		type DateFormatPreference
	} from '#lib/dateFormat.js';
	import { clockValue, recordedVisitId, type PlanRow } from '#lib/collections/plan.js';
	import Close from '~icons/mdi/close';
	import MapMarker from '~icons/mdi/map-marker';
	import CalendarBlank from '~icons/mdi/calendar-blank';
	import ClockOutline from '~icons/mdi/clock-outline';
	import Cash from '~icons/mdi/cash';
	import CheckCircle from '~icons/mdi/check-circle';

	interface Props {
		row: PlanRow;
		days: CollectionItineraryDay[];
		dateFormat: DateFormatPreference;
		collection?: Collection;
		onClose: () => void;
	}

	let { row, days, dateFormat, collection, onClose }: Props = $props();

	const item = $derived(row.item);
	const place = $derived(row.object as Location | null);
	const placeName = $derived(place?.name || $t('itinerary.item_not_found'));
	const stopTitle = $derived(item?.title?.trim() || null);
	const address = $derived(place?.location ?? null);

	function dayLabel(index: number): string {
		const day = days.find((d) => d.index === index);
		const title = $t('itinerary.day_n', { values: { n: index } });
		if (!day) return title;
		const date = day.date ? formatDisplayDate(day.date, dateFormat, { weekday: 'long' }) : '';
		return [title, date, day.name].filter(Boolean).join(' · ');
	}

	const when = $derived.by(() => {
		if (item?.is_global) return [$t('itinerary.trip_wide')];
		if (!item?.day_index) return [$t('itinerary.ideas')];
		const lines = [dayLabel(item.day_index)];
		if (item.span_end_index && item.span_end_index > item.day_index) {
			lines.push(`→ ${dayLabel(item.span_end_index)}`);
		}
		return lines;
	});

	const time = $derived.by(() => {
		const parts = [clockValue(item?.start_time), clockValue(item?.end_time)]
			.filter(Boolean)
			.map((value) => formatDisplayTime(value, dateFormat));
		return parts.length ? parts.join(' – ') : null;
	});

	const cost = $derived(
		item?.price !== null && item?.price !== undefined && item.price !== ''
			? formatMoney(toMoneyValue(item.price, item.price_currency))
			: null
	);

	const visit = $derived.by(() => {
		const id = collection ? recordedVisitId(collection, item) : (item?.logged_visit ?? null);
		if (!id) return null;
		const found = (place?.visits ?? []).find((entry) => String(entry.id) === String(id));
		if (!found) return null;
		const date = found.start_date
			? formatDisplayDate(found.start_date.slice(0, 10), dateFormat, { weekday: 'long' })
			: '';
		return [date, found.title?.trim()].filter(Boolean).join(' · ') || $t('itinerary.visited');
	});
</script>

<dialog
	class="modal modal-bottom backdrop-blur-xs sm:modal-middle"
	{@attach (node) => node.showModal()}
	onclose={onClose}
>
	<div
		class="modal-box flex max-h-[90dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl border border-base-300 bg-base-100 p-0 shadow-2xl sm:rounded-3xl"
		role="dialog"
		aria-labelledby="stop-details-title"
	>
		<header class="flex items-start gap-3 px-5 pt-5 pb-3">
			<div class="shrink-0 rounded-2xl bg-primary/10 p-2.5 text-primary">
				<MapMarker class="h-6 w-6" />
			</div>
			<div class="min-w-0 flex-1">
				<p class="text-xs font-semibold tracking-wide text-base-content/60 uppercase">
					{$t('itinerary.stop_details')}
				</p>
				<h1 id="stop-details-title" class="text-xl leading-tight font-bold break-words">
					{stopTitle ?? placeName}
				</h1>
				{#if item?.is_optional}
					<span class="badge badge-outline badge-sm mt-1">{$t('itinerary.optional')}</span>
				{/if}
			</div>
			<button
				type="button"
				class="btn btn-ghost btn-circle btn-sm shrink-0"
				aria-label={$t('about.close')}
				onclick={onClose}
			>
				<Close class="h-5 w-5" />
			</button>
		</header>

		<dl class="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 pb-5">
			<div class="flex gap-3">
				<dt class="mt-0.5 shrink-0 text-base-content/60">
					<MapMarker class="h-5 w-5" />
					<span class="sr-only">{$t('itinerary.where')}</span>
				</dt>
				<dd class="min-w-0">
					{#if place}
						<a href={`/locations/${row.objectId}`} class="link-hover font-semibold">{placeName}</a>
					{:else}
						<span class="font-semibold">{placeName}</span>
					{/if}
					{#if address}
						<p class="text-sm text-base-content/70 select-text">{address}</p>
					{/if}
				</dd>
			</div>

			<div class="flex gap-3">
				<dt class="mt-0.5 shrink-0 text-base-content/60">
					<CalendarBlank class="h-5 w-5" />
					<span class="sr-only">{$t('itinerary.when')}</span>
				</dt>
				<dd class="min-w-0">
					{#each when as line (line)}
						<p>{line}</p>
					{/each}
				</dd>
			</div>

			{#if time}
				<div class="flex gap-3">
					<dt class="mt-0.5 shrink-0 text-base-content/60">
						<ClockOutline class="h-5 w-5" />
						<span class="sr-only">{$t('itinerary.start_time')}</span>
					</dt>
					<dd>{time}</dd>
				</div>
			{/if}

			{#if cost}
				<div class="flex gap-3">
					<dt class="mt-0.5 shrink-0 text-base-content/60">
						<Cash class="h-5 w-5" />
						<span class="sr-only">{$t('itinerary.stop_cost')}</span>
					</dt>
					<dd>{cost}</dd>
				</div>
			{/if}

			{#if visit}
				<div class="flex gap-3">
					<dt class="mt-0.5 shrink-0 text-success">
						<CheckCircle class="h-5 w-5" />
						<span class="sr-only">{$t('itinerary.linked_visit')}</span>
					</dt>
					<dd>{visit}</dd>
				</div>
			{/if}
		</dl>
	</div>
	<form method="dialog" class="modal-backdrop">
		<button type="button" aria-label={$t('about.close')} onclick={onClose}
			>{$t('about.close')}</button
		>
	</form>
</dialog>
