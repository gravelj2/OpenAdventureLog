from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from adventures.providers.wikipedia import fetch_summary


@dataclass
class PlaceDetails:
    description: Optional[str]
    name: Optional[str]
    formatted_address: Optional[str]
    types: List[str]
    website: Optional[str]
    phone_number: Optional[str]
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
            "source": self.source,
            "provider_used": self.provider_used,
        }


def get_place_details(
    place_id: str,
    fallback_query: Optional[str] = None,
    language: str = "en",
) -> Dict[str, Any]:
    if not place_id:
        return {"error": "place_id is required"}

    details = PlaceDetails(
        description=None,
        name=None,
        formatted_address=None,
        types=[],
        website=None,
        phone_number=None,
        source=None,
        provider_used=None,
    )

    wiki_payload = fetch_summary(fallback_query or "", language=language)
    wikipedia_summary = wiki_payload.data if not wiki_payload.error else None
    if wikipedia_summary:
        details.description = f"### Background\n\n{wikipedia_summary}"
        details.source = "wikipedia"
        details.provider_used = "wikipedia"

    if not details.description:
        return {"error": "Unable to enrich place description"}

    return details.to_dict()
