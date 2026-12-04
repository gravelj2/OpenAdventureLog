/**
 * Links that hand a place to the viewer's own map app (fork, Phase 2b).
 *
 * A browser cannot list the installed apps or read the system's default map app, so:
 * - Android opens `geo:` links with the default app (or asks which one to use);
 * - iOS and desktop browsers cannot open `geo:`, so they get the OpenStreetMap website;
 * - an account can pick its own apps (`map_link_template`: up to four templates separated by
 *   spaces, with {lat}, {lon} and {name}), which works for any app that has a URL scheme.
 */

export type MapLinkPlace = {
	latitude: number | string | null | undefined;
	longitude: number | string | null | undefined;
	name?: string | null;
};

export type MapLinkPresetId = 'geo' | 'organic' | 'transit' | 'osm';

export const MAP_LINK_PRESETS: { id: MapLinkPresetId; template: string }[] = [
	{ id: 'geo', template: 'geo:{lat},{lon}?q={lat},{lon}({name})' },
	{ id: 'organic', template: 'om://map?v=1&ll={lat},{lon}&n={name}' },
	// Directions from where you are now.
	{ id: 'transit', template: 'transit://directions?to={lat},{lon}' },
	{
		id: 'osm',
		template: 'https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}'
	}
];

const GEO_TEMPLATE = MAP_LINK_PRESETS[0].template;
const OSM_TEMPLATE = MAP_LINK_PRESETS[3].template;

/** Same rule as the backend (users/map_links.py): a link scheme that is not a script or data. */
const SCHEME_RE = /^([a-z][a-z0-9+.-]*):/i;
const BLOCKED_SCHEMES = new Set(['javascript', 'data', 'vbscript', 'file', 'blob', 'about']);

export function isUsableTemplate(template: string | null | undefined): template is string {
	if (!template) return false;
	const match = SCHEME_RE.exec(template.trim());
	if (!match || BLOCKED_SCHEMES.has(match[1].toLowerCase())) return false;
	if (/\s/.test(template.trim())) return false;
	return template.includes('{lat}') && template.includes('{lon}');
}

export function isAndroid(userAgent: string | null | undefined): boolean {
	return /\bAndroid\b/i.test(userAgent ?? '');
}

/** The template used when the account has not picked one. */
export function defaultMapLinkTemplate(userAgent: string | null | undefined): string {
	return isAndroid(userAgent) ? GEO_TEMPLATE : OSM_TEMPLATE;
}

function coordinates(place: MapLinkPlace): { lat: string; lon: string } | null {
	const lat = Number(place.latitude);
	const lon = Number(place.longitude);
	if (place.latitude === null || place.latitude === undefined || place.latitude === '') return null;
	if (place.longitude === null || place.longitude === undefined || place.longitude === '')
		return null;
	if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
	if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
	return { lat: String(lat), lon: String(lon) };
}

/** Percent-encodes a name for a URL, parentheses too (a `geo:` label sits inside them). */
function encodeName(name: string): string {
	return encodeURIComponent(name).replace(
		/[()!'*]/g,
		(ch) => `%${ch.charCodeAt(0).toString(16).toUpperCase()}`
	);
}

/** Fills a template for a place, or returns null when the place has no usable coordinates. */
export function fillMapLink(template: string, place: MapLinkPlace): string | null {
	const coords = coordinates(place);
	if (!coords) return null;
	const name = place.name?.trim() || `${coords.lat},${coords.lon}`;
	return template
		.replaceAll('{lat}', coords.lat)
		.replaceAll('{lon}', coords.lon)
		.replaceAll('{name}', encodeName(name));
}

/** The OpenStreetMap website at this place: works on every device and can be shared. */
export function osmWebLink(place: MapLinkPlace): string | null {
	return fillMapLink(OSM_TEMPLATE, place);
}

/** The OpenStreetMap website searching for a name, for places without coordinates. */
export function osmSearchLink(query: string): string {
	return `https://www.openstreetmap.org/search?query=${encodeURIComponent(query)}`;
}

/** The account's stored templates, in order; the stored value separates them with spaces. */
export function splitMapLinkTemplates(stored: string | null | undefined): string[] {
	return (stored ?? '').split(/\s+/).filter((template) => isUsableTemplate(template));
}

export type MapAppLink = {
	/** The preset it came from, or null for a custom link or the device default. */
	preset: MapLinkPresetId | null;
	href: string;
};

/** The "open in map app" links for this viewer: their own apps, else the device default. */
export function mapAppLinks(
	place: MapLinkPlace,
	userTemplates: string | null | undefined,
	userAgent: string | null | undefined
): MapAppLink[] {
	const chosen = splitMapLinkTemplates(userTemplates);
	if (!chosen.length) {
		const href = fillMapLink(defaultMapLinkTemplate(userAgent), place);
		return href ? [{ preset: null, href }] : [];
	}
	return chosen.flatMap((template) => {
		const href = fillMapLink(template, place);
		if (!href) return [];
		const preset = MAP_LINK_PRESETS.find((entry) => entry.template === template)?.id ?? null;
		return [{ preset, href }];
	});
}

/** The first of the viewer's map app links (see `mapAppLinks`). */
export function mapAppLink(
	place: MapLinkPlace,
	userTemplates: string | null | undefined,
	userAgent: string | null | undefined
): string | null {
	return mapAppLinks(place, userTemplates, userAgent)[0]?.href ?? null;
}

/** True for links the browser opens itself (a new tab makes sense), not an app's scheme. */
export function isWebLink(href: string): boolean {
	return /^https?:/i.test(href);
}
