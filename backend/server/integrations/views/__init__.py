"""Views for the external-service integrations."""

from .endurain import EndurainViewSet
from .immich import ImmichViewSet
from .integration import IntegrationStatusView
from .osm import OsmViewSet
from .wanderer import WandererViewSet

__all__ = ['EndurainViewSet', 'ImmichViewSet', 'IntegrationStatusView', 'OsmViewSet', 'WandererViewSet']
