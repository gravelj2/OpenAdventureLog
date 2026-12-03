"""The recommendation categories and the OpenStreetMap tags that find them."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Category:
    key: str
    # (OSM tag, regex of accepted values). A value of ``.+`` accepts any value of the tag.
    osm_selectors: Tuple[Tuple[str, str], ...]
    is_lodging: bool = False


CATEGORIES: Dict[str, Category] = {
    c.key: c
    for c in (
        Category(
            'attractions',
            (('tourism', 'attraction|viewpoint'), ('historic', 'monument|castle|memorial|ruins|archaeological_site|fort')),
        ),
        Category(
            'culture',
            (('tourism', 'museum|gallery'), ('amenity', 'theatre|arts_centre')),
        ),
        Category(
            'nature',
            (('leisure', 'park|garden|nature_reserve'), ('natural', 'beach|peak|waterfall')),
        ),
        Category(
            'food',
            (('amenity', 'restaurant|fast_food'), ('shop', 'bakery')),
        ),
        Category(
            'nightlife',
            (('amenity', 'cafe|bar|pub|nightclub'),),
        ),
        Category(
            'lodging',
            (('tourism', 'hotel|motel|guest_house|hostel|camp_site'),),
            is_lodging=True,
        ),
        Category(
            'activities',
            (('tourism', 'zoo|aquarium|theme_park'), ('leisure', 'water_park'), ('amenity', 'marketplace')),
        ),
    )
}

# Names older API clients still send.
ALIASES: Dict[str, str] = {'tourism': 'attractions'}

CATEGORY_CHOICES: List[str] = [*CATEGORIES.keys(), *ALIASES.keys()]


def get_category(key: str) -> Optional[Category]:
    return CATEGORIES.get(ALIASES.get(key, key))


def resolve_category_key(key: str) -> str:
    return ALIASES.get(key, key)
