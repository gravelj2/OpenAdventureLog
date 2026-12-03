from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from adventures.providers.places.osm import lookup_places
from adventures.providers.wikipedia import fetch_summary
from adventures.services.places.search import first_tag, osm_contact_fields, osm_place_types
from core.osm_ids import parse_short_id


@dataclass
class PlaceDetails:
    description: Optional[str]
    name: Optional[str]
    formatted_address: Optional[str]
    types: List[str]
    website: Optional[str]
    phone_number: Optional[str]
    opening_hours: Optional[str]
    source: Optional[str]
    provider_used: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "description": self.description,
            "name": self.name,
            "formatted_address": self.formatted_address,
            "types": self.types,
            "website": self.website,
            "phone_number": self.phone_number,
            "opening_hours": self.opening_hours,
            "source": self.source,
            "provider_used": self.provider_used,
        }


def _language_code(language: Optional[str]) -> str:
    return (language or "en").strip().lower().replace("_", "-").split("-", 1)[0] or "en"


def _wikipedia_summary(tag: Optional[str], name: Optional[str], language: str) -> Optional[str]:
    """
    The summary for a place: from the article its ``wikipedia`` tag names (``fr:Musée du Louvre``)
    when that is in the reader's language, else by name in their language, else the tagged article.
    """
    tag_language, _, tag_title = (tag or "").partition(":")
    tag_language, tag_title = tag_language.strip().lower(), tag_title.strip()
    attempts = []
    if tag_title and tag_language == _language_code(language):
        attempts.append((tag_title, language))
    if name:
        attempts.append((name, language))
    if tag_title and tag_language and tag_language != _language_code(language):
        attempts.append((tag_title, tag_language))

    for title, lang in attempts:
        payload = fetch_summary(title, language=lang)
        if not payload.error and payload.data:
            return payload.data
    return None


def get_place_details(
    place_id: str,
    fallback_query: Optional[str] = None,
    language: str = "en",
) -> Dict[str, Any]:
    """
    A place's details by the ``place_id`` a search gave (an OSM id such as ``W123``): address,
    website, phone and opening hours from its OSM tags, and a description from Wikipedia.
    """
    if not place_id:
        return {"error": "place_id is required"}

    details = PlaceDetails(
        description=None,
        name=None,
        formatted_address=None,
        types=[],
        website=None,
        phone_number=None,
        opening_hours=None,
        source=None,
        provider_used=None,
    )

    wikipedia_tag = None
    osm_description = None
    if parse_short_id(place_id):
        payload = lookup_places(place_id, language=language)
        place = (payload.data or [None])[0] if not payload.error else None
        if place:
            tags = place.get("extratags") if isinstance(place.get("extratags"), dict) else {}
            contact = osm_contact_fields(tags)
            details.name = place.get("name") or None
            details.formatted_address = place.get("display_name")
            details.types = osm_place_types(place)
            details.website = contact["website"]
            details.phone_number = contact["phone_number"]
            details.opening_hours = contact["opening_hours"]
            details.source = details.provider_used = "osm"
            osm_description = contact["description"]
            wikipedia_tag = first_tag(tags, "wikipedia")

    summary = _wikipedia_summary(wikipedia_tag, details.name or fallback_query, language)
    if summary:
        details.description = f"### Background\n\n{summary}"
        details.source = details.provider_used = "osm+wikipedia" if details.source == "osm" else "wikipedia"
    elif osm_description:
        details.description = osm_description

    if not details.description and details.source is None:
        return {"error": "Unable to enrich place description"}

    return details.to_dict()
