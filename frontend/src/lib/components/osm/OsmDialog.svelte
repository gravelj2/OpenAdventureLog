<script lang="ts">
	// Fork (Phase 4): the frame the OpenStreetMap dialogs share.
	import { t } from 'svelte-i18n';
	import type { Snippet } from 'svelte';
	import Close from '~icons/mdi/close';

	interface Props {
		title: string;
		subtitle?: string | null;
		sandbox?: boolean;
		onClose: () => void;
		children: Snippet;
	}

	let { title, subtitle = null, sandbox = false, onClose, children }: Props = $props();
</script>

<dialog
	class="modal modal-bottom backdrop-blur-xs sm:modal-middle"
	{@attach (node) => node.showModal()}
	onclose={onClose}
>
	<div
		class="modal-box flex max-h-[90dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl p-0 sm:rounded-3xl"
		role="dialog"
		aria-labelledby="osm-dialog-title"
	>
		<header class="flex items-start gap-3 px-5 pt-5 pb-3">
			<div class="min-w-0 flex-1">
				<p class="text-xs font-semibold tracking-wide text-base-content/60 uppercase">
					{$t('osm.title')}
					{#if sandbox}
						<span class="badge badge-warning badge-xs ml-1">{$t('osm.sandbox')}</span>
					{/if}
				</p>
				<h1 id="osm-dialog-title" class="text-xl leading-tight font-bold">{title}</h1>
				{#if subtitle}
					<p class="truncate text-sm text-base-content/70">{subtitle}</p>
				{/if}
			</div>
			<button
				type="button"
				class="btn btn-ghost btn-circle btn-sm shrink-0"
				aria-label={$t('about.close')}
				onclick={onClose}
			>
				<Close class="h-5 w-5" />
			</button>
		</header>
		<div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 pb-5">
			{@render children()}
		</div>
	</div>
	<form method="dialog" class="modal-backdrop">
		<button type="button" aria-label={$t('about.close')} onclick={onClose}
			>{$t('about.close')}</button
		>
	</form>
</dialog>
