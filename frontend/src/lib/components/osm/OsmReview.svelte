<script lang="ts">
	// Fork (Phase 4): the before/after list, changeset comment and on-site box shown before any save.
	import { t } from 'svelte-i18n';

	interface Props {
		before: Record<string, string>;
		changes: Record<string, string | null>;
		comment: string;
		verified: boolean;
	}

	let { before, changes, comment = $bindable(), verified = $bindable() }: Props = $props();
	const rows = $derived(Object.entries(changes));
</script>

<section class="space-y-2">
	<h2 class="text-sm font-semibold text-base-content/70">{$t('osm.your_changes')}</h2>
	{#if rows.length}
		<ul class="divide-y divide-base-300 rounded-xl border border-base-300 text-sm">
			{#each rows as [key, value] (key)}
				<li class="px-3 py-2">
					<code class="text-xs text-base-content/60">{key}</code>
					{#if before[key]}
						<p class="break-words text-error line-through">{before[key]}</p>
					{/if}
					<p class="break-words {value === null ? 'italic text-base-content/60' : 'text-success'}">
						{value ?? $t('osm.removed')}
					</p>
				</li>
			{/each}
		</ul>
	{:else}
		<p class="text-sm text-base-content/70">{$t('osm.no_changes')}</p>
	{/if}
</section>

<label class="flex flex-col" for="osm-comment">
	<span class="field-label">{$t('osm.comment')}</span>
	<input
		id="osm-comment"
		class="input w-full"
		maxlength="255"
		required
		minlength="3"
		placeholder={$t('osm.comment_placeholder')}
		bind:value={comment}
	/>
</label>
<label class="field-toggle" for="osm-verified">
	<input
		id="osm-verified"
		type="checkbox"
		class="checkbox checkbox-primary"
		bind:checked={verified}
	/>
	<span>{$t('osm.verified_on_site')}</span>
</label>
<p class="text-xs text-warning">{$t('osm.public_warning')}</p>
