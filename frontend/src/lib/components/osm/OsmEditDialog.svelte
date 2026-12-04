<script lang="ts">
	// Fork (Phase 4): fix a place's details on OSM, starting from its live tags, with a review first.
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import {
		OsmRequestError,
		editOsmElement,
		formValues,
		getOsmElement,
		osmErrorMessage,
		tagChanges,
		type OsmChangeResult,
		type OsmElement
	} from '#lib/osm/api.js';
	import OsmDialog from './OsmDialog.svelte';
	import OsmFields from './OsmFields.svelte';
	import OsmReview from './OsmReview.svelte';

	interface Props {
		osmType: string;
		osmId: number;
		placeName: string;
		sandbox?: boolean;
		onClose: () => void;
	}

	let { osmType, osmId, placeName, sandbox = false, onClose }: Props = $props();

	let element = $state<OsmElement | null>(null);
	let values = $state<Record<string, string>>({});
	let step = $state<'form' | 'review' | 'done'>('form');
	let comment = $state('');
	let verified = $state(false);
	let busy = $state(false);
	let error = $state<string | null>(null);
	let notice = $state<string | null>(null);
	let result = $state<OsmChangeResult | null>(null);

	const changes = $derived(element ? tagChanges(element.tags, values) : {});
	const changed = $derived(Object.keys(changes).length > 0);

	onMount(async () => {
		try {
			element = await getOsmElement(osmType, osmId);
			values = formValues(element.tags);
		} catch (err) {
			error = osmErrorMessage(err, $t('osm.connect_failed'));
		}
	});

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (!element) return;
		busy = true;
		error = null;
		try {
			result = await editOsmElement(osmType, osmId, {
				version: element.version,
				changes,
				comment: comment.trim(),
				verified_on_site: verified
			});
			step = 'done';
		} catch (err) {
			if (err instanceof OsmRequestError && err.body.code === 'osm.conflict' && err.body.element) {
				// Start again from their version; the user's typed values stay in the form.
				element = err.body.element;
				notice = $t('osm.conflict');
				step = 'form';
			} else {
				error = osmErrorMessage(err, $t('osm.connect_failed'));
			}
		} finally {
			busy = false;
		}
	}
</script>

<OsmDialog title={$t('osm.edit_details')} subtitle={placeName} {sandbox} {onClose}>
	{#if step === 'done' && result}
		<div class="alert alert-success">{$t('osm.saved')}</div>
		<div class="flex flex-wrap justify-end gap-2">
			<a
				class="btn btn-ghost"
				href={result.changeset_url}
				target="_blank"
				rel="noopener noreferrer"
			>
				{$t('osm.view_changeset')}
			</a>
			<button type="button" class="btn btn-primary" onclick={onClose}>{$t('about.close')}</button>
		</div>
	{:else if !element}
		{#if error}
			<p class="text-error">{error}</p>
		{:else}
			<p class="flex items-center gap-2 text-sm">
				<span class="loading loading-spinner loading-sm"></span>{$t('osm.loading')}
			</p>
		{/if}
	{:else if step === 'form'}
		{#if notice}<div class="alert alert-warning text-sm">{notice}</div>{/if}
		<a
			class="link link-primary text-sm"
			href={element.url}
			target="_blank"
			rel="noopener noreferrer"
		>
			{$t('osm.view_on_osm')}
		</a>
		<OsmFields tags={element.tags} bind:values />
		<p class="text-xs text-base-content/60">{$t('osm.other_tags')}</p>
		<div class="flex justify-end">
			<button
				type="button"
				class="btn btn-primary"
				disabled={!changed}
				onclick={() => (step = 'review')}
			>
				{$t('osm.review')}
			</button>
		</div>
	{:else}
		<form class="space-y-4" onsubmit={save}>
			<OsmReview before={element.tags} {changes} bind:comment bind:verified />
			{#if error}<p class="text-sm text-error">{error}</p>{/if}
			<div class="flex justify-between gap-2">
				<button type="button" class="btn btn-ghost" onclick={() => (step = 'form')}>
					{$t('osm.back')}
				</button>
				<button
					type="submit"
					class="btn btn-primary"
					disabled={busy || !changed || comment.trim().length < 3}
				>
					{#if busy}<span class="loading loading-spinner loading-sm"></span>{/if}
					{$t('osm.save_to_osm')}
				</button>
			</div>
		</form>
	{/if}
</OsmDialog>
