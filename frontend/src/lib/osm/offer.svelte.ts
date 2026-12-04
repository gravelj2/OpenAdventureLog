/**
 * Fork: after a new place is saved that OpenStreetMap does not know (it was pinned by hand, not
 * picked from search), offer once to add it there too. The location window queues the offer
 * when it closes; `OsmOfferHost` in the root layout shows it, whichever page made the place.
 */

export type OsmOfferPlace = {
	id: string;
	name: string;
	latitude: number;
	longitude: number;
};

type LocationLike = {
	id?: string | null;
	name?: string | null;
	latitude?: number | string | null;
	longitude?: number | string | null;
	osm_type?: string | null;
	osm_id?: number | null;
};

class OsmOffer {
	place = $state<OsmOfferPlace | null>(null);

	/** Queue the offer for a place just created, if it has a point and no OSM element. */
	offerFor(location: LocationLike | null | undefined) {
		if (!location?.id || location.osm_id || location.osm_type) return;
		const latitude = Number(location.latitude);
		const longitude = Number(location.longitude);
		if (
			location.latitude === null ||
			location.latitude === undefined ||
			location.latitude === '' ||
			!Number.isFinite(latitude) ||
			!Number.isFinite(longitude)
		) {
			return;
		}
		this.place = {
			id: String(location.id),
			name: location.name?.trim() || '',
			latitude,
			longitude
		};
	}

	dismiss() {
		this.place = null;
	}
}

export const osmOffer = new OsmOffer();
