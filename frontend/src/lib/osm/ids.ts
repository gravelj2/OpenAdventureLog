/** Fork: OpenStreetMap element ids in their short form (`N123`), as place search returns them. */

export type OsmRef = { osm_type: 'node' | 'way' | 'relation'; osm_id: number };

const TYPES = { N: 'node', W: 'way', R: 'relation' } as const;

/** `'W123'` -> `{ osm_type: 'way', osm_id: 123 }`; null for anything else (backend: core/osm_ids.py). */
export function parseOsmShortId(value: unknown): OsmRef | null {
	const match = /^([NWR])([1-9][0-9]{0,18})$/.exec(String(value ?? '').trim());
	if (!match) return null;
	const id = Number(match[2]);
	if (!Number.isSafeInteger(id)) return null;
	return { osm_type: TYPES[match[1] as keyof typeof TYPES], osm_id: id };
}
