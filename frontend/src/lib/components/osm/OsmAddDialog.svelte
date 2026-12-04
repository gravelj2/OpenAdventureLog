<script lang="ts">
	// Fork (Phase 4): add a missing place to OSM, after showing what is already mapped near it.
	import { t } from 'svelte-i18n';
	import { onMount, untrack } from 'svelte';
	import {
		createOsmPlace,
		osmErrorMessage,
		osmNearby,
		tagChanges,
		type OsmCandidate,
		type OsmChangeResult,
		type OsmStatus
	} from '#lib/osm/api.js';
	import OsmDialog from './OsmDialog.svelte';
	import OsmFields from './OsmFields.svelte';
	import OsmReview from './OsmReview.svelte';

	interface Props {
		status: OsmStatus;
		locationId: string;
		placeName: string;
		lat: number;
		lon: number;
		onLinked: (type: 'node' | 'way' | 'relation', id: number) => void;
		onClose: () => void;
	}

	let { status, locationId, placeName, lat, lon, onLinked, onClose }: Props = $props();

	let step = $state<'nearby' | 'form' | 'review' | 'done'>('nearby');
	let candidates = $state<OsmCandidate[] | null>(null);
	let checkToken = $state('');
	let placeType = $state('');
	// Starts from the place's name; the user confirms it against the sign.
	let values = $state<Record<string, string>>({ name: untrack(() => placeName) });
	let comment = $state('');
	let verified = $state(false);
	let busy = $state(false);
	let error = $state<string | null>(null);
	let result = $state<OsmChangeResult | null>(null);

	const tags = $derived(tagChanges({}, values));
	const typeLabel = $derived(status.place_types.find((p) => p.tag === placeType)?.label ?? '');
	const ready = $derived(Boolean(placeType && values.name?.trim()));

	onMount(async () => {
		try {
			const found = await osmNearby(lat, lon, placeName);
			candidates = found.candidates;
			checkToken = found.check_token;
		} catch (err) {
			error = osmErrorMessage(err, $t('osm.connect_failed'));
		}
	});

	async function link(candidate: OsmCandidate) {
		busy = true;
		error = null;
		try {
			const res = await fetch(`/api/locations/${locationId}/`, {
				method: 'PATCH',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ osm_type: candidate.type, osm_id: candidate.id })
			});
			if (!res.ok) throw new Error();
			onLinked(candidate.type, candidate.id);
			onClose();
		} catch {
			error = $t('osm.connect_failed');
		} finally {
			busy = false;
		}
	}

	async function save(event: SubmitEvent) {
		event.preventDefault();
		busy = true;
		error = null;
		try {
			result = await createOsmPlace({
				lat,
				lon,
				place_type: placeType,
				tags: Object.fromEntries(Object.entries(tags).filter(([, v]) => v !== null)),
				comment: comment.trim(),
				verified_on_site: verified,
				check_token: checkToken,
				location_id: locationId
			});
			onLinked('node', result.id);
			step = 'done';
		} catch (err) {
			error = osmErrorMessage(err, $t('osm.connect_failed'));
		} finally {
			busy = false;
		}
	}
</script>

<OsmDialog title={$t('osm.add_place')} subtitle={placeName} sandbox={status.sandbox} {onClose}>
	{#if step === 'done' && result}
		<div class="alert alert-success">{$t('osm.added')}</div>
		<div class="flex flex-wrap justify-end gap-2">
			<a class="btn btn-ghost" href={result.url} target="_blank" rel="noopener noreferrer">
				{$t('osm.view_on_osm')}
			</a>
			<button type="button" class="btn btn-primary" onclick={onClose}>{$t('about.close')}</button>
		</div>
	{:else if step === 'nearby'}
		<h2 class="font-semibold">{$t('osm.nearby_title')}</h2>
		{#if candidates === null}
			{#if error}
				<p class="text-error">{error}</p>
			{:else}
				<p class="flex items-center gap-2 text-sm">
					<span class="loading loading-spinner loading-sm"></span>{$t('osm.loading')}
				</p>
			{/if}
		{:else}
			<p class="text-sm text-base-content/70">
				{candidates.length ? $t('osm.nearby_desc') : $t('osm.nearby_none')}
			</p>
			<ul class="space-y-2">
				{#each candidates as candidate (`${candidate.type}${candidate.id}`)}
					<li
						class="flex items-center gap-3 rounded-xl border p-3 {candidate.same_name
							? 'border-primary'
							: 'border-base-300'}"
					>
						<div class="min-w-0 flex-1">
							<a
								class="link link-hover font-semibold"
								href={candidate.url}
								target="_blank"
								rel="noopener noreferrer">{candidate.name || candidate.kind}</a
							>
							<p class="truncate text-xs text-base-content/60">
								{[
									candidate.name ? candidate.kind : null,
									$t('osm.distance_m', { values: { n: candidate.distance } })
								]
									.filter(Boolean)
									.join(' · ')}
							</p>
						</div>
						<button
							type="button"
							class="btn btn-sm btn-outline"
							disabled={busy}
							onclick={() => link(candidate)}
						>
							{$t('osm.link_this')}
						</button>
					</li>
				{/each}
			</ul>
			{#if error}<p class="text-sm text-error">{error}</p>{/if}
			<div class="flex justify-end">
				<button type="button" class="btn btn-primary" onclick={() => (step = 'form')}>
					{$t('osm.add_new')}
				</button>
			</div>
		{/if}
	{:else if step === 'form'}
		<label class="flex flex-col" for="osm-place-type">
			<span class="field-label">{$t('osm.place_type')}</span>
			<select id="osm-place-type" class="select w-full" bind:value={placeType} required>
				<option value="" disabled>{$t('osm.pick_type')}</option>
				{#each status.place_types as option (option.tag)}
					<option value={option.tag}>{option.label}</option>
				{/each}
			</select>
		</label>
		<p class="text-xs text-base-content/60">{$t('osm.name_hint')}</p>
		<OsmFields tags={{}} bind:values />
		<p class="text-xs text-base-content/60">{$t('osm.position_hint')}</p>
		<div class="flex justify-between gap-2">
			<button type="button" class="btn btn-ghost" onclick={() => (step = 'nearby')}
				>{$t('osm.back')}</button
			>
			<button
				type="button"
				class="btn btn-primary"
				disabled={!ready}
				onclick={() => (step = 'review')}
			>
				{$t('osm.review')}
			</button>
		</div>
	{:else}
		<form class="space-y-4" onsubmit={save}>
			<p class="text-sm">
				<span class="font-semibold">{typeLabel}</span>
				<code class="ml-1 text-xs text-base-content/60">{placeType}</code>
			</p>
			<OsmReview before={{}} changes={tags} bind:comment bind:verified />
			{#if error}<p class="text-sm text-error">{error}</p>{/if}
			<div class="flex justify-between gap-2">
				<button type="button" class="btn btn-ghost" onclick={() => (step = 'form')}
					>{$t('osm.back')}</button
				>
				<button type="submit" class="btn btn-primary" disabled={busy || comment.trim().length < 3}>
					{#if busy}<span class="loading loading-spinner loading-sm"></span>{/if}
					{$t('osm.save_to_osm')}
				</button>
			</div>
		</form>
	{/if}
</OsmDialog>
