<script lang="ts">
	// Fork (Phase 4): the tag fields of the edit and add forms.
	import { t } from 'svelte-i18n';
	import { OSM_FIELDS, fieldTag } from '#lib/osm/api.js';

	interface Props {
		/** The element's current tags; decides `website` or `contact:website`. */
		tags: Record<string, string>;
		values: Record<string, string>;
		skip?: string[];
	}

	let { tags, values = $bindable(), skip = [] }: Props = $props();

	const HINTS: Record<string, string> = {
		opening_hours: 'osm.opening_hours_hint',
		phone: 'osm.phone_hint',
		cuisine: 'osm.cuisine_hint'
	};
	const fields = $derived(
		OSM_FIELDS.filter((field) => !skip.includes(field.key)).map((field) => ({
			...field,
			tag: fieldTag(field, tags)
		}))
	);
</script>

<div class="space-y-3">
	{#each fields as field (field.tag)}
		<label class="flex flex-col" for={`osm-${field.tag}`}>
			<span class="field-label">
				{$t(`osm.field_${field.key}`)}
				{#if field.tag !== field.key}<span class="text-xs opacity-60">({field.tag})</span>{/if}
			</span>
			{#if field.input === 'wheelchair'}
				<select id={`osm-${field.tag}`} class="select w-full" bind:value={values[field.tag]}>
					<option value="">{$t('osm.wheelchair_unset')}</option>
					{#each ['yes', 'limited', 'no', 'designated'] as option (option)}
						<option value={option}>{$t(`osm.wheelchair_${option}`)}</option>
					{/each}
				</select>
			{:else}
				<input
					id={`osm-${field.tag}`}
					type={field.input}
					class="input w-full"
					maxlength="255"
					autocomplete="off"
					bind:value={values[field.tag]}
				/>
			{/if}
			{#if HINTS[field.key]}
				<span class="mt-1 text-xs text-base-content/60">{$t(HINTS[field.key])}</span>
			{/if}
		</label>
	{/each}
</div>
