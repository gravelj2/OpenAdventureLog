<script lang="ts">
	// Fork (Phase 4): connect the user's OpenStreetMap account (settings > integrations).
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import { addToast } from '#lib/toasts.js';
	import {
		disconnectOsm,
		osmErrorMessage,
		osmStatus,
		startOsmConnect,
		type OsmStatus
	} from '#lib/osm/api.js';
	import MapMarkerPlus from '~icons/mdi/map-marker-plus';

	let status = $state<OsmStatus | null>(null);
	let busy = $state(false);

	onMount(async () => {
		status = await osmStatus(true);
	});

	async function connect() {
		busy = true;
		try {
			const { authorize_url } = await startOsmConnect();
			window.location.href = authorize_url;
		} catch (error) {
			addToast('error', osmErrorMessage(error, $t('osm.connect_failed')));
			busy = false;
		}
	}

	async function disconnect() {
		busy = true;
		try {
			await disconnectOsm();
			status = await osmStatus(true);
			addToast('success', $t('osm.disconnected'));
		} catch (error) {
			addToast('error', osmErrorMessage(error, $t('osm.connect_failed')));
		} finally {
			busy = false;
		}
	}
</script>

{#if status}
	<div class="rounded-xl border border-base-300 bg-base-200/60 p-5">
		<div class="flex items-start gap-4">
			<div class="w-10 h-10 shrink-0 rounded-lg bg-base-100 p-2 text-success">
				<MapMarkerPlus class="h-full w-full" />
			</div>
			<div class="min-w-0 flex-1">
				<div class="flex items-start justify-between gap-3">
					<h3 class="text-lg font-semibold">
						{$t('osm.title')}
						{#if status.sandbox}
							<span class="badge badge-warning badge-sm ml-1" title={$t('osm.sandbox_hint')}>
								{$t('osm.sandbox')}
							</span>
						{/if}
					</h3>
					{#if status.connected}
						<span class="badge badge-success badge-sm shrink-0">{$t('settings.connected')}</span>
					{:else if status.configured}
						<span class="badge badge-error badge-outline badge-sm shrink-0">
							{$t('settings.disconnected')}
						</span>
					{:else}
						<span class="badge badge-ghost badge-sm shrink-0">{$t('osm.not_configured')}</span>
					{/if}
				</div>
				<p class="text-sm text-base-content/80 mt-1">{$t('osm.connect_desc')}</p>
			</div>
		</div>

		<div class="mt-4 space-y-3">
			{#if !status.configured}
				<p class="text-sm text-base-content/70">{$t('osm.setup_hint')}</p>
				<code class="block break-all select-all rounded bg-base-100 px-2 py-1 text-xs">
					{status.redirect_uri}
				</code>
			{:else if status.connected}
				<p class="text-sm text-base-content/80">
					{$t('osm.connected_as', { values: { name: status.display_name ?? '' } })}
					·
					<a
						class="link link-primary"
						href={`${status.osm_url}/user/${encodeURIComponent(status.display_name ?? '')}`}
						target="_blank"
						rel="noopener noreferrer">{$t('osm.view_on_osm')}</a
					>
				</p>
				<button
					type="button"
					class="btn btn-sm btn-error btn-outline"
					disabled={busy}
					onclick={disconnect}
				>
					{$t('settings.integrations_hub.disconnect')}
				</button>
			{:else}
				<button type="button" class="btn btn-primary btn-sm" disabled={busy} onclick={connect}>
					{#if busy}<span class="loading loading-spinner loading-xs"></span>{/if}
					{$t('settings.integrations_hub.connect')}
				</button>
			{/if}
		</div>
	</div>
{/if}
