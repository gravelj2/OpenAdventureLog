"""Turn Overpass payloads into the recommendation result shape."""

from typing import Any, Dict, List, Optional

from core.geo import distance_km
from core.osm_ids import parse_ref, short_id

OSM_TYPE_TAGS = ('tourism', 'leisure', 'amenity', 'natural', 'historic', 'attraction', 'shop', 'sport')


def _distance_km(origin: Optional[tuple], lat: float, lon: float) -> Optional[float]:
    if not origin:
        return None
    try:
        return round(distance_km(origin[0], origin[1], float(lat), float(lon)), 2)
    except (TypeError, ValueError):
        return None


def parse_overpass(data: Dict[str, Any], origin: Optional[tuple], category: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for element in (data or {}).get('elements', []) or []:
        if element.get('type') not in ('node', 'way', 'relation'):
            continue
        tags = element.get('tags') or {}
        center = element.get('center') or {}
        lat = element['lat'] if element.get('lat') is not None else center.get('lat')
        lon = element['lon'] if element.get('lon') is not None else center.get('lon')
        name = tags.get('name') or tags.get('official_name') or tags.get('alt_name')
        if not name or lat is None or lon is None:
            continue
        if tags.get('disused') or tags.get('construction') or tags.get('abandoned'):
            continue
        types = [tags[k] for k in OSM_TYPE_TAGS if tags.get(k)]
        if not types:
            continue
        ref = parse_ref(element.get('type'), element.get('id'))
        if not ref:
            continue

        street = ' '.join(p for p in (tags.get('addr:street'), tags.get('addr:housenumber')) if p)
        address = ', '.join(
            p
            for p in (street, tags.get('addr:suburb') or tags.get('addr:neighbourhood'), tags.get('addr:city'),
                      tags.get('addr:state'), tags.get('addr:postcode'), tags.get('addr:country'))
            if p
        ) or None
        hours = tags.get('opening_hours')
        results.append(
            {
                'id': f"osm:{element['type']}:{element.get('id')}",
                'external_id': str(element.get('id')),
                'place_id': short_id(*ref),
                'source': 'osm',
                'category': category,
                'name': name,
                'description': tags.get('description') or tags.get('note'),
                'latitude': lat,
                'longitude': lon,
                'address': address,
                'distance_km': _distance_km(origin, lat, lon),
                'types': types,
                'primary_type': types[0],
                'opening_hours': [hours] if hours else None,
                'phone_number': tags.get('phone') or tags.get('contact:phone'),
                'website': tags.get('website') or tags.get('contact:website') or tags.get('url'),
                'photos': [tags['image']] if str(tags.get('image', '')).startswith('http') else [],
                'is_verified': bool(tags.get('wikipedia') or tags.get('wikidata')),
                'osm_type': ref[0],
                'osm_id': ref[1],
                'wikipedia': tags.get('wikipedia'),
                'wikidata': tags.get('wikidata'),
                'stars': tags.get('stars'),
                'cuisine': tags.get('cuisine'),
            }
        )
    return results
