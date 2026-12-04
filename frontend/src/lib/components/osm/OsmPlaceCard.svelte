<script lang="ts">
	// Fork (Phase 4): improve OpenStreetMap from a place's page. Hidden until the server has an OSM app.
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import { osmStatus, type OsmStatus } from '#lib/osm/api.js';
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
		<OsmEditDialog
			{osmType}
			{osmId}
			{placeName}
			sandbox={status.sandbox}
			onClose={() => (open = null)}
		/>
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
