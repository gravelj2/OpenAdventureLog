<script lang="ts">
	// Fork: "Add it to OpenStreetMap?" right after a place OSM does not know is saved. Shown only
	// to someone whose own OSM account is connected; otherwise the offer is dropped silently.
	import { t } from 'svelte-i18n';
	import { osmStatus, type OsmStatus } from '#lib/osm/api.js';
	import { osmOffer } from '#lib/osm/offer.svelte.js';
	import OsmDialog from './OsmDialog.svelte';
	import OsmAddDialog from './OsmAddDialog.svelte';

	let status = $state<OsmStatus | null>(null);
	let adding = $state(false);
	let ready = $state(false);

	const place = $derived(osmOffer.place);

	$effect(() => {
		if (!place) {
			ready = false;
			adding = false;
			return;
		}
		let cancelled = false;
		void osmStatus().then((value) => {
			if (cancelled) return;
			if (value?.configured && value.connected) {
				status = value;
				ready = true;
			} else {
				osmOffer.dismiss();
			}
		});
		return () => {
			cancelled = true;
		};
	});
</script>

{#if place && ready && status}
	{#if adding}
		<OsmAddDialog
			{status}
			locationId={place.id}
			placeName={place.name}
			lat={place.latitude}
			lon={place.longitude}
			onLinked={() => {}}
			onClose={() => osmOffer.dismiss()}
		/>
	{:else}
		<OsmDialog
			title={$t('osm.offer_title')}
			subtitle={place.name}
			sandbox={status.sandbox}
			onClose={() => osmOffer.dismiss()}
		>
			<p class="text-sm">{$t('osm.offer_desc')}</p>
			<p class="text-sm text-base-content/70">{$t('osm.public_warning')}</p>
			<div class="flex flex-wrap justify-end gap-2 pt-1">
				<button type="button" class="btn btn-ghost" onclick={() => osmOffer.dismiss()}>
					{$t('osm.offer_not_now')}
				</button>
				<button type="button" class="btn btn-primary" onclick={() => (adding = true)}>
					{$t('osm.add_place')}
				</button>
			</div>
		</OsmDialog>
	{/if}
{/if}
