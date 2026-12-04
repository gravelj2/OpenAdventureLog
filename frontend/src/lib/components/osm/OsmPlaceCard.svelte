<script lang="ts">
	// Fork (Phase 4): improve OpenStreetMap from a place's page. Hidden until the server has an OSM app.
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { osmStatus, getOsmDetails, type OsmStatus, type OsmPlaceDetails } from '#lib/osm/api.js';
	import { readOpeningHours } from '#lib/osm/hours.js';
	import { formatDisplayTime, normalizeDateFormat } from '#lib/dateFormat.js';
	import OsmNoteDialog from './OsmNoteDialog.svelte';
	import OsmEditDialog from './OsmEditDialog.svelte';
	import OsmAddDialog from './OsmAddDialog.svelte';
	import MapMarkerPlus from '~icons/mdi/map-marker-plus';

	interface Props {
		locationId: string;
		placeName: string;
		latitude: number | string | null | undefined;
		longitude: number | string | null | undefined;
		osmType?: 'node' | 'way' | 'relation' | null;
		osmId?: number | null;
		/** The viewer owns the place, so it may be linked to an OSM element. */
		canLink: boolean;
		onLinked: (type: 'node' | 'way' | 'relation', id: number) => void;
	}

	let {
		locationId,
		placeName,
		latitude,
		longitude,
		osmType = null,
		osmId = null,
		canLink,
		onLinked
	}: Props = $props();

	let status = $state<OsmStatus | null>(null);
	let open = $state<'note' | 'edit' | 'add' | null>(null);

	const lat = $derived(Number(latitude));
	const lon = $derived(Number(longitude));
	const hasPoint = $derived(
		latitude !== null &&
			latitude !== undefined &&
			latitude !== '' &&
			Number.isFinite(lat) &&
			Number.isFinite(lon)
	);
	const linked = $derived(Boolean(osmType && osmId));

	// Fork: hours, website, phone and email as OSM has them, for anyone who can see the place.
	let details = $state<OsmPlaceDetails | null>(null);
	const dateFormat = $derived(normalizeDateFormat(page.data?.user?.date_format));
	const hours = $derived(
		readOpeningHours(details?.opening_hours, (hhmm) => formatDisplayTime(hhmm, dateFormat))
	);
	const missing = $derived(
		details ? (['opening_hours', 'website', 'phone'] as const).filter((key) => !details?.[key]) : []
	);
	const MISSING_LABELS = {
		opening_hours: 'osm.add_hours',
		website: 'osm.add_website',
		phone: 'osm.add_phone'
	} as const;

	async function loadDetails() {
		if (!linked) {
			details = null;
			return;
		}
		details = await getOsmDetails(locationId).catch(() => null);
	}

	$effect(() => {
		// Reload when the place gets linked (after adding it to OSM, or linking it).
		void osmType;
		void osmId;
		void loadDetails();
	});

	function closeDialog() {
		const edited = open === 'edit';
		open = null;
		if (edited) void loadDetails();
	}

	onMount(async () => {
		status = await osmStatus();
	});
</script>

{#if status?.configured && hasPoint}
	<section class="rounded-2xl border border-base-300 bg-base-100 p-4 sm:p-5">
		<h2 class="mb-2 flex items-center gap-2 font-semibold">
			<MapMarkerPlus class="h-5 w-5 text-success" />
			{$t('osm.title')}
			{#if status.sandbox}<span class="badge badge-warning badge-sm">{$t('osm.sandbox')}</span>{/if}
		</h2>
		{#if linked}
			<p class="text-sm text-base-content/80">
				{$t('osm.linked')} ·
				<a
					class="link link-primary"
					href={`${status.osm_url}/${osmType}/${osmId}`}
					target="_blank"
					rel="noopener noreferrer">{$t('osm.view_on_osm')}</a
				>
			</p>
		{:else}
			<p class="text-sm text-base-content/70">{$t('osm.not_linked')}</p>
		{/if}

		{#if details && (details.opening_hours || details.website || details.phone || details.email)}
			<dl class="mt-3 space-y-2 text-sm">
				{#if details.opening_hours}
					<div class="flex gap-3">
						<dt class="w-20 shrink-0 text-base-content/60">{$t('osm.hours')}</dt>
						<dd class="min-w-0">
							{#if hours === 'always'}
								{$t('osm.open_always')}
							{:else if hours}
								{#each hours as line (line.days)}
									<p>
										<span class="font-medium">{line.days}</span>
										{line.times === 'closed' ? $t('osm.closed') : line.times.join(', ')}
									</p>
								{/each}
							{:else}
								<span class="break-words select-text">{details.opening_hours}</span>
							{/if}
						</dd>
					</div>
				{/if}
				{#if details.website}
					<div class="flex gap-3">
						<dt class="w-20 shrink-0 text-base-content/60">{$t('osm.field_website')}</dt>
						<dd class="min-w-0 truncate">
							<a
								class="link link-primary"
								href={details.website}
								target="_blank"
								rel="noopener noreferrer">{details.website.replace(/^https?:\/\//, '')}</a
							>
						</dd>
					</div>
				{/if}
				{#if details.phone}
					<div class="flex gap-3">
						<dt class="w-20 shrink-0 text-base-content/60">{$t('osm.field_phone')}</dt>
						<dd><a class="link link-primary" href={`tel:${details.phone}`}>{details.phone}</a></dd>
					</div>
				{/if}
				{#if details.email}
					<div class="flex gap-3">
						<dt class="w-20 shrink-0 text-base-content/60">{$t('osm.field_email')}</dt>
						<dd class="min-w-0 truncate">
							<a class="link link-primary" href={`mailto:${details.email}`}>{details.email}</a>
						</dd>
					</div>
				{/if}
			</dl>
			<p class="mt-2 text-xs text-base-content/50">{$t('osm.details_public')}</p>
		{/if}
		{#if status.connected && missing.length}
			<p class="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-sm">
				{#each missing as key (key)}
					<button type="button" class="link link-primary" onclick={() => (open = 'edit')}>
						{$t(MISSING_LABELS[key])}
					</button>
				{/each}
			</p>
		{/if}

		{#if status.connected}
			<div class="mt-3 flex flex-wrap gap-2">
				<button type="button" class="btn btn-sm" onclick={() => (open = 'note')}>
					{$t('osm.report_problem')}
				</button>
				{#if linked}
					<button type="button" class="btn btn-sm btn-primary" onclick={() => (open = 'edit')}>
						{$t('osm.edit_details')}
					</button>
				{:else if canLink}
					<button type="button" class="btn btn-sm btn-primary" onclick={() => (open = 'add')}>
						{$t('osm.add_place')}
					</button>
				{/if}
			</div>
		{:else}
			<p class="mt-2 text-sm text-base-content/70">
				{$t('osm.connect_first')}
				<a class="link link-primary" href="/settings?tab=integrations">{$t('osm.open_settings')}</a>
			</p>
		{/if}
	</section>

	{#if open === 'note'}
		<OsmNoteDialog {lat} {lon} {placeName} sandbox={status.sandbox} onClose={() => (open = null)} />
	{:else if open === 'edit' && osmType && osmId}
		<OsmEditDialog {osmType} {osmId} {placeName} sandbox={status.sandbox} onClose={closeDialog} />
	{:else if open === 'add'}
		<OsmAddDialog
			{status}
			{locationId}
			{placeName}
			{lat}
			{lon}
			{onLinked}
			onClose={() => (open = null)}
		/>
	{/if}
{/if}
