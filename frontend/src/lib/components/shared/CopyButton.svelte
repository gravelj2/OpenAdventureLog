<script lang="ts">
	// Fork: copy a value (an address, coordinates) without leaving the page. The value itself
	// stays plain, selectable text next to the button.
	import { t } from 'svelte-i18n';
	import ContentCopy from '~icons/mdi/content-copy';
	import { copyToClipboard } from '#lib';
	import { addToast } from '#lib/toasts.js';

	interface Props {
		text: string;
		/** Tooltip and accessible name, e.g. "Copy address". */
		label: string;
		/** Toast shown once copied. */
		copied: string;
	}

	let { text, label, copied }: Props = $props();

	async function copy() {
		try {
			await copyToClipboard(text);
			addToast('success', copied);
		} catch {
			addToast('error', $t('adventures.copy_failed'));
		}
	}
</script>

<div class="tooltip" data-tip={label}>
	<button type="button" class="btn btn-ghost btn-xs btn-square" aria-label={label} onclick={copy}>
		<ContentCopy class="h-4 w-4" />
	</button>
</div>
