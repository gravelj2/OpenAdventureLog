<script lang="ts">
	import { enhance } from '$app/forms';
	import { t, locale } from 'svelte-i18n';
	import { CURRENCY_OPTIONS, currencyName } from '#lib/money.js';
	import {
		DATE_FORMAT_OPTIONS,
		DEFAULT_DATE_FORMAT,
		formatDateFormatPreview,
		normalizeDateFormat,
		type DateFormatPreference
	} from '#lib/dateFormat.js';
	import { getBasemapOptions } from '#lib';
	import {
		MAP_LINK_PRESETS,
		isUsableTemplate,
		splitMapLinkTemplates,
		type MapLinkPresetId
	} from '#lib/map/openIn.js';
	import type { ProfileVisibility, User } from '#lib/types.js';
	import SettingsCard from './SettingsCard.svelte';
	import SettingsSectionHeader from './SettingsSectionHeader.svelte';
	import SettingsSubsection from './SettingsSubsection.svelte';

	interface Props {
		user: User;
		/** Returns false to keep the current choice (the user backed out). */
		onProfileVisibilityChange: (next: ProfileVisibility) => boolean;
		/** False when the server is for signed-in users only (`ALLOW_PUBLIC_ACCESS`). */
		allowPublicAccess?: boolean;
	}

	let { user = $bindable(), onProfileVisibilityChange, allowPublicAccess = true }: Props = $props();
	let usaFlash = $state(false);

	// Who can see the profile, narrowest first (#1226).
	const PROFILE_VISIBILITY: { value: ProfileVisibility; label: string; hint: string }[] = [
		{
			value: 'private',
			label: 'settings.profile_visibility_private',
			hint: 'settings.profile_visibility_private_hint'
		},
		{
			value: 'signed_in',
			label: 'settings.profile_visibility_signed_in',
			hint: 'settings.profile_visibility_signed_in_hint'
		},
		{
			value: 'public',
			label: 'settings.profile_visibility_public',
			hint: 'settings.profile_visibility_public_hint'
		}
	];
	const profileVisibility = $derived<ProfileVisibility>(
		user.profile_visibility ?? (user.public_profile ? 'public' : 'private')
	);

	const dateFormatLabelKeys: Record<DateFormatPreference, string> = {
		locale: 'settings.date_format_locale',
		mdy: 'settings.date_format_mdy',
		dmy: 'settings.date_format_dmy',
		ymd: 'settings.date_format_ymd'
	};

	const selectedDateFormat = $derived(normalizeDateFormat(user.date_format || DEFAULT_DATE_FORMAT));

	const BASEMAP_CATEGORY_ORDER = [
		'Standard',
		'3D Terrain',
		'Satellite',
		'Topographic',
		'Clean',
		'Specialized'
	] as const;

	const availableBasemapOptions = getBasemapOptions();
	const defaultBasemapOption = availableBasemapOptions.find((option) => option.value === 'default');
	const showsStoredFallback = $derived(
		!availableBasemapOptions.some((option) => option.value === user.map_style)
	);

	const groupedBasemapOptions = BASEMAP_CATEGORY_ORDER.map((category) => ({
		category,
		options: availableBasemapOptions.filter((option) => option.category === category)
	})).filter((group) => group.options.length > 0);

	// Fork (Phase 2b): which app "Map app" opens. Presets are stored as their template, so a
	// stored template that matches no preset is a custom one.
	// Several apps may be picked; each gets its own button on a place. Nothing picked means
	// the device default. Stored as the templates separated by spaces.
	const MAP_LINK_APPS: { id: MapLinkPresetId; label: string }[] = [
		{ id: 'organic', label: 'settings.map_link_organic' },
		{ id: 'transit', label: 'settings.map_link_transit' },
		{ id: 'geo', label: 'settings.map_link_geo' }
	];
	const MAP_LINK_PLACEHOLDERS = ['{lat}', '{lon}', '{name}'];
	const storedMapLinks = splitMapLinkTemplates(user.map_link_template);
	const presetTemplate = (id: MapLinkPresetId) =>
		MAP_LINK_PRESETS.find((preset) => preset.id === id)?.template ?? '';
	let pickedMapApps = $state<MapLinkPresetId[]>(
		MAP_LINK_APPS.filter((app) => storedMapLinks.includes(presetTemplate(app.id))).map(
			(app) => app.id
		)
	);
	const storedCustomLink =
		storedMapLinks.find((link) => !MAP_LINK_PRESETS.some((preset) => preset.template === link)) ??
		'';
	let useCustomMapLink = $state(Boolean(storedCustomLink));
	let customMapLink = $state(storedCustomLink);
	const mapLinkTemplate = $derived(
		[
			...MAP_LINK_APPS.filter((app) => pickedMapApps.includes(app.id)).map((app) =>
				presetTemplate(app.id)
			),
			...(useCustomMapLink && isUsableTemplate(customMapLink.trim()) ? [customMapLink.trim()] : [])
		].join(' ')
	);
	const customMapLinkInvalid = $derived(
		useCustomMapLink && customMapLink.trim() !== '' && !isUsableTemplate(customMapLink.trim())
	);
</script>

<SettingsCard>
	<SettingsSectionHeader
		icon="👤"
		title={$t('settings.profile_info')}
		description={$t('settings.profile_info_desc')}
	/>

	<form method="post" action="?/changeDetails" use:enhance enctype="multipart/form-data">
		<SettingsSubsection
			title={$t('settings.personal_info')}
			description={$t('settings.personal_info_desc')}
			showDivider={false}
		/>

		<div class="grid grid-cols-1 md:grid-cols-2 gap-6">
			<div class="flex flex-col md:col-span-2">
				<label class="field-label" for="settings-username">{$t('auth.username')}</label>
				<input
					id="settings-username"
					type="text"
					bind:value={user.username}
					name="username"
					class="input input-primary w-full"
					placeholder={$t('settings.enter_username')}
				/>
			</div>
			<div class="flex flex-col">
				<label class="field-label" for="settings-first-name">{$t('auth.first_name')}</label>
				<input
					id="settings-first-name"
					type="text"
					bind:value={user.first_name}
					name="first_name"
					class="input input-primary w-full"
					placeholder={$t('settings.enter_first_name')}
				/>
			</div>
			<div class="flex flex-col">
				<label class="field-label" for="settings-last-name">{$t('auth.last_name')}</label>
				<input
					id="settings-last-name"
					type="text"
					bind:value={user.last_name}
					name="last_name"
					class="input input-primary w-full"
					placeholder={$t('settings.enter_last_name')}
				/>
			</div>
			<div class="flex flex-col md:col-span-2">
				<label class="field-label" for="settings-profile-pic">{$t('auth.profile_picture')}</label>
				<input
					id="settings-profile-pic"
					type="file"
					name="profile_pic"
					class="file-input file-input-primary w-full"
					accept="image/*"
				/>
			</div>
		</div>

		<fieldset class="mt-6 rounded-xl border border-base-300 bg-base-200/70 p-4">
			<legend class="px-1 font-semibold text-base-content">
				{$t('settings.profile_visibility')}
			</legend>
			<p class="field-hint">{$t('settings.profile_visibility_desc')}</p>
			<div class="mt-3 grid gap-2 sm:grid-cols-3">
				{#each PROFILE_VISIBILITY as option (option.value)}
					{@const unavailable = option.value === 'public' && !allowPublicAccess}
					<label
						class={[
							'flex cursor-pointer gap-3 rounded-lg border p-3',
							profileVisibility === option.value
								? 'border-primary bg-primary/10'
								: 'border-base-300 bg-base-100',
							unavailable && 'cursor-not-allowed opacity-60'
						]}
					>
						<input
							type="radio"
							name="profile_visibility"
							class="radio radio-primary radio-sm mt-0.5"
							value={option.value}
							checked={profileVisibility === option.value}
							disabled={unavailable}
							onchange={(e) => {
								if (onProfileVisibilityChange(option.value)) return;
								const kept = e.currentTarget.form?.querySelector<HTMLInputElement>(
									`input[name="profile_visibility"][value="${profileVisibility}"]`
								);
								if (kept) kept.checked = true;
							}}
						/>
						<span class="min-w-0">
							<span class="block text-sm font-semibold">{$t(option.label)}</span>
							<span class="block text-xs text-base-content/70">
								{unavailable ? $t('settings.profile_visibility_public_off') : $t(option.hint)}
							</span>
						</span>
					</label>
				{/each}
			</div>
			{#if profileVisibility !== 'private' && (user.shared_collection_count ?? 0) > 0}
				<p class="text-sm text-warning mt-3">
					{$t('settings.public_profile_sharing_warning', {
						values: { count: user.shared_collection_count ?? 0 }
					})}
				</p>
			{/if}
			{#if profileVisibility !== 'private' && (user.pending_collection_invite_count ?? 0) > 0}
				<p class="text-sm text-warning mt-2">
					{$t('settings.public_profile_invite_warning', {
						values: { count: user.pending_collection_invite_count ?? 0 }
					})}
				</p>
			{/if}
		</fieldset>

		<SettingsSubsection
			title={$t('settings.preferences')}
			description={$t('settings.preferences_desc')}
		/>

		<div class="grid grid-cols-1 md:grid-cols-2 gap-6">
			<div class="flex flex-col">
				<label class="field-label" for="date_format">{$t('settings.preferred_date_format')}</label>
				<select
					id="date_format"
					name="date_format"
					class="select select-primary w-full"
					value={selectedDateFormat}
					onchange={(e) => {
						user.date_format = normalizeDateFormat((e.currentTarget as HTMLSelectElement).value);
					}}
				>
					{#each DATE_FORMAT_OPTIONS as option (option)}
						<option value={option}>
							{$t(dateFormatLabelKeys[option])} ({formatDateFormatPreview(option)})
						</option>
					{/each}
				</select>
				<p class="field-hint">{$t('settings.preferred_date_format_desc')}</p>
			</div>
			<div class="flex flex-col">
				<label class="field-label" for="default_currency">{$t('settings.preferred_currency')}</label
				>
				<select
					id="default_currency"
					name="default_currency"
					class="select select-primary w-full"
					bind:value={user.default_currency}
				>
					{#each CURRENCY_OPTIONS as code (code)}
						<option value={code}>
							{code} - {currencyName(code, $locale)}
						</option>
					{/each}
				</select>
				<p class="field-hint">{$t('settings.preferred_currency_desc')}</p>
			</div>
			<div class="flex flex-col md:col-span-2">
				<label class="field-label" for="map_style">{$t('settings.default_map_style')}</label>
				<select
					id="map_style"
					name="map_style"
					class="select select-primary w-full"
					bind:value={user.map_style}
				>
					{#if showsStoredFallback}
						<option value={user.map_style} hidden>
							{defaultBasemapOption?.icon}
							{defaultBasemapOption?.label}
						</option>
					{/if}
					{#each groupedBasemapOptions as group (group.category)}
						<optgroup label={group.category}>
							{#each group.options as option (option.value)}
								<option value={option.value}>{option.icon} {option.label}</option>
							{/each}
						</optgroup>
					{/each}
				</select>
				<p class="field-hint">{$t('settings.map_style_desc')}</p>
			</div>
			<div class="flex flex-col md:col-span-2">
				<span class="field-label" id="map_link_label">{$t('settings.map_link')}</span>
				<div class="flex flex-wrap gap-x-5 gap-y-2" role="group" aria-labelledby="map_link_label">
					{#each MAP_LINK_APPS as app (app.id)}
						<label class="flex cursor-pointer items-center gap-2">
							<input
								type="checkbox"
								class="checkbox checkbox-primary checkbox-sm"
								value={app.id}
								bind:group={pickedMapApps}
							/>
							<span>{$t(app.label)}</span>
						</label>
					{/each}
					<label class="flex cursor-pointer items-center gap-2">
						<input
							type="checkbox"
							class="checkbox checkbox-primary checkbox-sm"
							bind:checked={useCustomMapLink}
						/>
						<span>{$t('settings.map_link_custom')}</span>
					</label>
				</div>
				<input type="hidden" name="map_link_template" value={mapLinkTemplate} />
				{#if useCustomMapLink}
					<input
						type="text"
						class="input input-primary w-full mt-2 font-mono text-sm"
						class:input-error={customMapLinkInvalid}
						aria-label={$t('settings.map_link_custom')}
						placeholder={'transit://directions?to={lat},{lon}'}
						autocapitalize="off"
						autocomplete="off"
						spellcheck="false"
						bind:value={customMapLink}
					/>
					<p class="field-hint">
						{$t('settings.map_link_custom_hint')}
						{#each MAP_LINK_PLACEHOLDERS as placeholder (placeholder)}
							<code class="mx-0.5">{placeholder}</code>
						{/each}
					</p>
					{#if customMapLinkInvalid}
						<p class="field-hint text-error">{$t('settings.map_link_custom_invalid')}</p>
					{/if}
				{/if}
				<p class="field-hint">{$t('settings.map_link_desc')}</p>
			</div>
		</div>

		<div
			class="mt-6 rounded-xl border border-base-300 bg-base-200/70 p-4"
			class:usa-flash={usaFlash}
			onanimationend={() => (usaFlash = false)}
		>
			<label class="flex items-start justify-between gap-4 cursor-pointer w-full">
				<span class="min-w-0">
					<span class="font-semibold text-base-content">{$t('settings.use_imperial')}</span>
					<p class="field-hint">{$t('settings.use_imperial_desc')}</p>
				</span>
				<input
					type="checkbox"
					checked={user.measurement_system === 'imperial'}
					name="measurement_system"
					class="toggle toggle-primary shrink-0 mt-0.5"
					onchange={() => {
						user.measurement_system = user.measurement_system === 'metric' ? 'imperial' : 'metric';
						// Replay the animation each time imperial is switched on.
						usaFlash = false;
						if (user.measurement_system === 'imperial')
							requestAnimationFrame(() => (usaFlash = true));
					}}
				/>
			</label>
		</div>

		<div class="flex justify-end pt-6 mt-8 border-t border-base-300">
			<button type="submit" class="btn btn-primary">{$t('settings.update')}</button>
		</div>
	</form>
</SettingsCard>

<style>
	@property --usa-angle {
		syntax: '<angle>';
		inherits: false;
		initial-value: 0deg;
	}

	/* A red, white and blue light that circles the box's border once when imperial is switched on. */
	.usa-flash {
		position: relative;
	}

	.usa-flash::before {
		content: '';
		position: absolute;
		inset: -1px;
		border-radius: inherit;
		padding: 3px;
		pointer-events: none;
		background: conic-gradient(
			from var(--usa-angle),
			transparent 0deg,
			#e5484d 40deg,
			#ffffff 80deg,
			#3e63dd 120deg,
			transparent 160deg
		);
		-webkit-mask:
			linear-gradient(#000 0 0) content-box,
			linear-gradient(#000 0 0);
		-webkit-mask-composite: xor;
		mask:
			linear-gradient(#000 0 0) content-box,
			linear-gradient(#000 0 0);
		mask-composite: exclude;
		animation: usa-spin 1.3s ease-in-out;
	}

	@keyframes usa-spin {
		from {
			--usa-angle: 0deg;
			opacity: 1;
		}
		85% {
			opacity: 1;
		}
		to {
			--usa-angle: 360deg;
			opacity: 0;
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.usa-flash::before {
			animation: none;
			display: none;
		}
	}
</style>
