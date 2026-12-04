<script lang="ts">
	import { t } from 'svelte-i18n';
	import { page } from '$app/state';
	import { browser } from '$app/env';
	import MapMarker from '~icons/mdi/map-marker-radius';
	import MapOutline from '~icons/mdi/map-outline';
	import ShareVariant from '~icons/mdi/share-variant';
	import Bus from '~icons/mdi/bus';
	import {
		isWebLink,
		mapAppLinks,
		osmSearchLink,
		osmWebLink,
		type MapAppLink
	} from '#lib/map/openIn.js';

	interface Props {
		placeName?: string | null;
		latitude?: number | null;
		longitude?: number | null;
		className?: string;
		/** Hide the "Open in" label, e.g. where the context is already clear. */
		showLabel?: boolean;
	}

	let {
		placeName = null,
		latitude = null,
		longitude = null,
		className = '',
		showLabel = true
	}: Props = $props();

	let displayName = $derived(placeName?.trim() || null);
	let place = $derived({ latitude, longitude, name: displayName });
	let userAgent = $derived(browser ? navigator.userAgent : '');

	// Fork (Phase 2b): no Google or Apple links. The viewer's own map app (their account
	// setting, else geo: on Android), the OpenStreetMap website, and the system share sheet,
	// which lists the apps installed on iOS.
	let osmUrl = $derived(osmWebLink(place) ?? (displayName ? osmSearchLink(displayName) : null));
	let appLinks = $derived(
		mapAppLinks(place, page.data.user?.map_link_template, userAgent).filter(
			(link) => link.href !== osmUrl
		)
	);

	// One button per app the account picked (Settings > Profile > Open places in).
	function appButton(link: MapAppLink) {
		if (link.preset === 'organic') {
			return { name: 'Organic Maps', short: 'Organic Maps', href: link.href, icon: MapMarker };
		}
		if (link.preset === 'transit') {
			return { name: 'Transit', short: 'Transit', href: link.href, icon: Bus };
		}
		return {
			name: $t('detail.map_app'),
			short: $t('detail.map_app'),
			href: link.href,
			icon: MapMarker
		};
	}
	let canShare = $derived(browser && typeof navigator.share === 'function' && Boolean(osmUrl));

	// Fork: no Immich map link among these; Immich is still used for photos.
	const LINKS = $derived([
		...appLinks.map(appButton),
		...(osmUrl ? [{ name: 'OpenStreetMap', short: 'OSM', href: osmUrl, icon: MapOutline }] : [])
	]);

	async function share() {
		if (!osmUrl) return;
		try {
			await navigator.share({ title: displayName ?? undefined, url: osmUrl });
		} catch {
			// Closing the share sheet rejects; nothing to do.
		}
	}
</script>

<!-- One compact segmented control: no card, no repeated place name. -->
{#if LINKS.length}
	<div class="flex flex-wrap items-center gap-2 {className}">
		{#if showLabel}
			<span class="text-sm text-base-content/60">{$t('detail.open_in')}</span>
		{/if}
		<div class="join">
			{#each LINKS as link (link.href)}
				<a
					class="btn btn-sm join-item gap-1.5"
					href={link.href}
					target={isWebLink(link.href) ? '_blank' : undefined}
					rel="noopener noreferrer"
					title={link.name}
					aria-label={`${$t('detail.open_in')} ${link.name}`}
				>
					<link.icon class="h-4 w-4" />
					{link.short}
				</a>
			{/each}
			{#if canShare}
				<button
					type="button"
					class="btn btn-sm join-item gap-1.5"
					title={$t('detail.share_place')}
					aria-label={$t('detail.share_place')}
					onclick={share}
				>
					<ShareVariant class="h-4 w-4" />
					{$t('detail.share_place')}
				</button>
			{/if}
		</div>
	</div>
{/if}
