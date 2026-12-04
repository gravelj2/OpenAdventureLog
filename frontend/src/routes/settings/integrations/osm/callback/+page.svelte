<script lang="ts">
	// Fork (Phase 4): OpenStreetMap sends the browser back here after the user allows the app.
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { addToast } from '#lib/toasts.js';
	import { finishOsmConnect, osmErrorMessage } from '#lib/osm/api.js';

	let failed = $state<string | null>(null);

	onMount(async () => {
		const code = page.url.searchParams.get('code');
		const state = page.url.searchParams.get('state');
		if (!code || !state) {
			failed = page.url.searchParams.get('error_description') || $t('osm.connect_failed');
			return;
		}
		try {
			await finishOsmConnect(code, state);
			addToast('success', $t('osm.connected'));
			await goto('/settings?tab=integrations', { replaceState: true });
		} catch (error) {
			failed = osmErrorMessage(error, $t('osm.connect_failed'));
		}
	});
</script>

<svelte:head><title>{$t('osm.title')}</title></svelte:head>

<div class="flex min-h-[50vh] flex-col items-center justify-center gap-4 p-6 text-center">
	{#if failed}
		<p class="text-error">{failed}</p>
		<a class="btn btn-primary btn-sm" href="/settings?tab=integrations">
			{$t('osm.back_to_settings')}
		</a>
	{:else}
		<span class="loading loading-spinner loading-lg"></span>
		<p>{$t('osm.connecting')}</p>
	{/if}
</div>
