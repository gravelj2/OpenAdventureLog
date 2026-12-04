<script lang="ts">
	// Fork (Phase 4): report a problem as a public OSM note at this spot.
	import { t } from 'svelte-i18n';
	import { osmErrorMessage, postOsmNote } from '#lib/osm/api.js';
	import OsmDialog from './OsmDialog.svelte';

	interface Props {
		lat: number;
		lon: number;
		placeName: string;
		sandbox?: boolean;
		onClose: () => void;
	}

	let { lat, lon, placeName, sandbox = false, onClose }: Props = $props();

	let text = $state('');
	let sending = $state(false);
	let error = $state<string | null>(null);
	let sent = $state<{ url: string } | null>(null);

	async function send(event: SubmitEvent) {
		event.preventDefault();
		sending = true;
		error = null;
		try {
			sent = await postOsmNote(lat, lon, text.trim());
		} catch (err) {
			error = osmErrorMessage(err, $t('osm.connect_failed'));
		} finally {
			sending = false;
		}
	}
</script>

<OsmDialog title={$t('osm.report_problem')} subtitle={placeName} {sandbox} {onClose}>
	{#if sent}
		<div class="alert alert-success">{$t('osm.note_sent')}</div>
		<div class="flex justify-end gap-2">
			<a class="btn btn-ghost" href={sent.url} target="_blank" rel="noopener noreferrer">
				{$t('osm.view_note')}
			</a>
			<button type="button" class="btn btn-primary" onclick={onClose}>{$t('about.close')}</button>
		</div>
	{:else}
		<form class="space-y-3" onsubmit={send}>
			<p class="text-sm text-base-content/80">{$t('osm.note_desc')}</p>
			<textarea
				class="textarea w-full"
				rows="5"
				maxlength="2000"
				required
				minlength="10"
				placeholder={$t('osm.note_placeholder')}
				bind:value={text}
			></textarea>
			<p class="text-xs text-warning">{$t('osm.public_warning')}</p>
			{#if error}<p class="text-sm text-error">{error}</p>{/if}
			<div class="flex justify-end">
				<button type="submit" class="btn btn-primary" disabled={sending || text.trim().length < 10}>
					{#if sending}<span class="loading loading-spinner loading-sm"></span>{/if}
					{$t('osm.note_send')}
				</button>
			</div>
		</form>
	{/if}
</OsmDialog>
