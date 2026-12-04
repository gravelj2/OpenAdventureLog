/**
 * The app's OpenStreetMap features (fork, Phase 4): connecting an account, notes, tag edits and
 * new places. Every write is one element the user confirmed, under their own OSM account.
 */

export type OsmStatus = {
	configured: boolean;
	connected: boolean;
	display_name: string | null;
	osm_url: string;
	sandbox: boolean;
	redirect_uri: string;
	place_types: { tag: string; label: string }[];
	editable_keys: string[];
};

export type OsmElement = {
	type: 'node' | 'way' | 'relation';
	id: number;
	version: number;
	tags: Record<string, string>;
	lat: number | null;
	lon: number | null;
	url: string;
};

export type OsmChangeResult = {
	changeset: number;
	changeset_url: string;
	id: number;
	version: number;
	url: string;
};

export type OsmCandidate = {
	type: 'node' | 'way';
	id: number;
	name: string;
	kind: string | null;
	distance: number;
	same_name: boolean;
	url: string;
};

export type OsmError = {
	detail?: string;
	code?: string;
	osm_message?: string;
	element?: OsmElement;
};

export class OsmRequestError extends Error {
	constructor(
		public status: number,
		public body: OsmError
	) {
		super(body.detail || 'OpenStreetMap request failed');
	}
}

const BASE = '/api/integrations/osm';

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
	const res = await fetch(`${BASE}${path}`, {
		method,
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body)
	});
	if (res.status === 204) return undefined as T;
	const data = await res.json().catch(() => ({}));
	if (!res.ok) throw new OsmRequestError(res.status, data as OsmError);
	return data as T;
}

let statusPromise: Promise<OsmStatus | null> | null = null;

/** The server's OSM setup and this user's connection; fetched once per page load. */
export function osmStatus(refresh = false): Promise<OsmStatus | null> {
	if (!statusPromise || refresh) {
		statusPromise = call<OsmStatus>('/').catch(() => null);
	}
	return statusPromise;
}

export const startOsmConnect = () => call<{ authorize_url: string }>('/authorize/', 'POST');
export const finishOsmConnect = (code: string, state: string) =>
	call<OsmStatus>('/callback/', 'POST', { code, state });
export const disconnectOsm = () => call<void>('/', 'DELETE');

export const postOsmNote = (lat: number, lon: number, text: string) =>
	call<{ id: number; url: string }>('/notes/', 'POST', { lat, lon, text });

/** Hours, website, phone and email of the OSM element a place is linked to (fork). */
export type OsmPlaceDetails = {
	type: 'node' | 'way' | 'relation';
	id: number;
	url: string;
	opening_hours: string | null;
	website: string | null;
	phone: string | null;
	email: string | null;
};

export async function getOsmDetails(locationId: string): Promise<OsmPlaceDetails | null> {
	const res = await fetch(`/api/locations/${locationId}/osm-details/`);
	if (!res.ok) return null;
	return (await res.json()) as OsmPlaceDetails;
}

export const getOsmElement = (type: string, id: number) =>
	call<OsmElement>(`/elements/${type}/${id}/`);

export const editOsmElement = (
	type: string,
	id: number,
	body: {
		version: number;
		changes: Record<string, string | null>;
		comment: string;
		verified_on_site: boolean;
	}
) => call<OsmChangeResult>(`/elements/${type}/${id}/`, 'POST', body);

export const osmNearby = (lat: number, lon: number, name: string) =>
	call<{ candidates: OsmCandidate[]; check_token: string }>('/nearby/', 'POST', { lat, lon, name });

export const createOsmPlace = (body: {
	lat: number;
	lon: number;
	place_type: string;
	tags: Record<string, string | null>;
	comment: string;
	verified_on_site: boolean;
	check_token: string;
	location_id?: string | null;
}) => call<OsmChangeResult & { type: 'node' }>('/places/', 'POST', body);

/** The message to show for a failed OSM request. */
export function osmErrorMessage(error: unknown, fallback: string): string {
	if (error instanceof OsmRequestError) {
		const detail = error.body.detail || fallback;
		return error.body.osm_message ? `${detail} (${error.body.osm_message})` : detail;
	}
	return fallback;
}

/**
 * Tag changes between what OSM has and what the form holds: only keys that differ, with
 * `null` for a removed tag. Values are trimmed and inner spaces collapsed, as the server does.
 */
export function tagChanges(
	before: Record<string, string>,
	after: Record<string, string>
): Record<string, string | null> {
	const changes: Record<string, string | null> = {};
	for (const [key, raw] of Object.entries(after)) {
		const value = raw.split(/\s+/).filter(Boolean).join(' ');
		const old = before[key] ?? '';
		if (value !== old) changes[key] = value || null;
	}
	return changes;
}

/** The fields the edit and add forms show. `alt` is the `contact:` form some places use instead. */
export const OSM_FIELDS: {
	key: string;
	alt?: string;
	input: 'text' | 'url' | 'tel' | 'email' | 'wheelchair';
}[] = [
	{ key: 'name', input: 'text' },
	{ key: 'opening_hours', input: 'text' },
	{ key: 'website', alt: 'contact:website', input: 'url' },
	{ key: 'phone', alt: 'contact:phone', input: 'tel' },
	{ key: 'email', alt: 'contact:email', input: 'email' },
	{ key: 'cuisine', input: 'text' },
	{ key: 'wheelchair', input: 'wheelchair' }
];

/** The tag a field edits on this element: keep a place's existing `contact:` scheme. */
export function fieldTag(field: (typeof OSM_FIELDS)[number], tags: Record<string, string>): string {
	return field.alt && tags[field.alt] !== undefined && tags[field.key] === undefined
		? field.alt
		: field.key;
}

/** Form values for an element's current tags, one per field. */
export function formValues(tags: Record<string, string>): Record<string, string> {
	return Object.fromEntries(
		OSM_FIELDS.map((f) => [fieldTag(f, tags), tags[fieldTag(f, tags)] ?? ''])
	);
}
