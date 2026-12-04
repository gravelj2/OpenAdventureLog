"""
Your OpenStreetMap account, and the changes you send to OSM through it (fork, Phase 4).

Every write is one element, made inside the request you confirmed, under your own OSM account.
"""

from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from adventures.models import Location
from core.exceptions import APIError
from core.serializers import validated
from integrations.models import OsmConnection
from integrations.services.osm import auth, contribute

OSM_TYPE = OpenApiParameter('osm_type', str, OpenApiParameter.PATH, enum=['node', 'way', 'relation'])
OSM_ID = OpenApiParameter('osm_id', int, OpenApiParameter.PATH)
_ERRORS = OpenApiResponse(description='`osm.not_configured`, `osm.not_connected`, `osm.reconnect_required`, '
                          'or an error OpenStreetMap answered with (`osm.*`, with `osm_message`).')


class OsmStatusSerializer(serializers.Serializer):
    configured = serializers.BooleanField(help_text='The server has an OSM app (OSM_OAUTH_CLIENT_ID).')
    connected = serializers.BooleanField()
    display_name = serializers.CharField(allow_null=True)
    osm_url = serializers.CharField(help_text='The OSM website this server talks to (the sandbox while testing).')
    sandbox = serializers.BooleanField()
    redirect_uri = serializers.CharField(help_text='Register this as the OSM app\'s redirect URI.')
    place_types = serializers.ListField(child=serializers.DictField(), help_text='`{tag, label}` for new places.')
    editable_keys = serializers.ListField(child=serializers.CharField())


class OsmCallbackSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=512)
    state = serializers.CharField(max_length=128)


class OsmPointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class OsmNoteSerializer(OsmPointSerializer):
    text = serializers.CharField(max_length=2000, help_text='Public. Say what is wrong at this spot.')


class OsmNearbySerializer(OsmPointSerializer):
    name = serializers.CharField(required=False, allow_blank=True, max_length=255)


class OsmTagChangesField(serializers.DictField):
    child = serializers.CharField(allow_blank=True, allow_null=True, max_length=255)


class OsmEditSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1, help_text='The version you were shown.')
    changes = OsmTagChangesField(help_text='Tag -> new value; empty or null removes the tag.')
    comment = serializers.CharField(max_length=255, help_text='Your changeset comment.')
    verified_on_site = serializers.BooleanField(default=False, help_text='Adds `source=survey`.')


class OsmCreateSerializer(OsmPointSerializer):
    place_type = serializers.CharField(help_text='One `tag` from `place_types`, e.g. `amenity=cafe`.')
    tags = OsmTagChangesField()
    comment = serializers.CharField(max_length=255)
    verified_on_site = serializers.BooleanField(default=False)
    check_token = serializers.CharField(allow_blank=True, help_text='From `nearby/` at this spot.')
    location_id = serializers.UUIDField(required=False, allow_null=True,
                                        help_text='One of your places to link to the new OSM place.')


def _status(user) -> dict:
    connection = OsmConnection.objects.filter(user=user).first()
    usable = bool(connection and connection.api_url == settings.OSM_API_URL and connection.token)
    return {
        'configured': auth.configured(),
        'connected': auth.configured() and usable,
        'display_name': connection.display_name if connection else None,
        'osm_url': settings.OSM_URL,
        'sandbox': settings.OSM_URL != 'https://www.openstreetmap.org',
        'redirect_uri': auth.redirect_uri(),
        'place_types': [{'tag': f'{key}={value}', 'label': label} for key, value, label in contribute.PLACE_TYPES],
        'editable_keys': list(contribute.EDITABLE_KEYS),
    }


class OsmViewSet(viewsets.GenericViewSet):
    """Your OpenStreetMap account. Routed as a singleton."""

    openapi_tags = ['Integrations']
    queryset = OsmConnection.objects.none()
    serializer_class = OsmStatusSerializer

    def _token(self):
        return auth.connection_for(self.request.user).token

    @extend_schema(responses=OsmStatusSerializer)
    def retrieve(self, request):
        """Get your OpenStreetMap connection"""
        return Response(_status(request.user))

    @extend_schema(responses={204: OpenApiResponse(description='Disconnected (and revoked at OSM if it answered).')})
    def destroy(self, request):
        """Disconnect OpenStreetMap"""
        connection = OsmConnection.objects.filter(user=request.user).first()
        if connection:
            auth.disconnect(connection)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={200: inline_serializer('OsmAuthorize', fields={
        'authorize_url': serializers.CharField(help_text='Send the browser here.'),
    }), 404: _ERRORS})
    @action(detail=False, methods=['post'], url_path='authorize')
    def authorize(self, request):
        """Start connecting OpenStreetMap"""
        return Response({'authorize_url': auth.start_authorization(request)})

    @extend_schema(request=OsmCallbackSerializer, responses={200: OsmStatusSerializer, 400: _ERRORS})
    @action(detail=False, methods=['post'], url_path='callback')
    def callback(self, request):
        """
        Finish connecting OpenStreetMap

        Send the `code` and `state` OSM added to the redirect address.
        """
        data = validated(OsmCallbackSerializer, request.data)
        auth.finish_authorization(request, data['code'], data['state'])
        return Response(_status(request.user))

    @extend_schema(request=OsmNoteSerializer, responses={201: inline_serializer('OsmNote', fields={
        'id': serializers.IntegerField(), 'url': serializers.CharField(),
    }), 400: _ERRORS})
    @action(detail=False, methods=['post'], url_path='notes')
    def notes(self, request):
        """
        Report a problem to OpenStreetMap

        Opens a public OSM note at this spot under your account, for mappers to look into.
        """
        data = validated(OsmNoteSerializer, request.data)
        token = self._token()
        return Response(contribute.create_note(token, data['lat'], data['lon'], data['text']),
                        status=status.HTTP_201_CREATED)

    @extend_schema(
        methods=['GET'], parameters=[OSM_TYPE, OSM_ID],
        responses={200: inline_serializer('OsmElement', fields={
            'type': serializers.CharField(), 'id': serializers.IntegerField(), 'version': serializers.IntegerField(),
            'tags': serializers.DictField(child=serializers.CharField()),
            'lat': serializers.FloatField(allow_null=True), 'lon': serializers.FloatField(allow_null=True),
            'url': serializers.CharField(),
        }), 404: _ERRORS},
    )
    @extend_schema(
        methods=['POST'], parameters=[OSM_TYPE, OSM_ID], request=OsmEditSerializer,
        responses={200: inline_serializer('OsmChangeResult', fields={
            'changeset': serializers.IntegerField(), 'changeset_url': serializers.CharField(),
            'id': serializers.IntegerField(), 'version': serializers.IntegerField(), 'url': serializers.CharField(),
        }), 409: OpenApiResponse(description='`osm.conflict`: changed meanwhile; `element` has the new state.'),
            400: _ERRORS},
    )
    @action(detail=False, methods=['get', 'post'],
            url_path=r'elements/(?P<osm_type>node|way|relation)/(?P<osm_id>[0-9]+)')
    def element(self, request, osm_type=None, osm_id=None):
        """
        Read or edit an OpenStreetMap element

        GET reads it live from OSM. POST changes some of its tags (from `editable_keys`) in one
        changeset with your comment, only if it is still at the version you saw.
        """
        token = self._token()
        if request.method == 'GET':
            return Response(contribute.element_summary(contribute.read_element(osm_type, int(osm_id))))
        data = validated(OsmEditSerializer, request.data)
        return Response(contribute.edit_element(
            token, osm_type, int(osm_id), data['version'], data['changes'], data['comment'],
            data['verified_on_site'],
        ))

    @extend_schema(request=OsmNearbySerializer, responses={200: inline_serializer('OsmNearby', fields={
        'candidates': serializers.ListField(child=serializers.DictField()),
        'check_token': serializers.CharField(help_text='Send with `places/` to add a new place here.'),
    }), 400: _ERRORS})
    @action(detail=False, methods=['post'], url_path='nearby')
    def nearby(self, request):
        """
        Find places already on OpenStreetMap near a spot

        Shown before adding a place, so one that is already mapped gets fixed instead.
        """
        data = validated(OsmNearbySerializer, request.data)
        self._token()
        return Response(contribute.nearby(request.user, data['lat'], data['lon'], data.get('name') or ''))

    @extend_schema(request=OsmCreateSerializer, responses={201: inline_serializer('OsmCreated', fields={
        'type': serializers.CharField(), 'id': serializers.IntegerField(), 'version': serializers.IntegerField(),
        'changeset': serializers.IntegerField(), 'changeset_url': serializers.CharField(),
        'url': serializers.CharField(),
    }), 400: _ERRORS})
    @action(detail=False, methods=['post'], url_path='places')
    def places(self, request):
        """
        Add a new place to OpenStreetMap

        One point with its kind, name and optional details, after `nearby/` for the same spot.
        With `location_id`, that place of yours is linked to the new OSM place.
        """
        data = validated(OsmCreateSerializer, request.data)
        location = None
        if data.get('location_id'):
            location = Location.objects.filter(id=data['location_id'], user=request.user).first()
            if location is None:
                raise APIError('Place not found.', code='not_found', status=status.HTTP_404_NOT_FOUND)
        result = contribute.create_place(
            self._token(), request.user, data['lat'], data['lon'], data['place_type'], data['tags'],
            data['comment'], data['verified_on_site'], data['check_token'],
        )
        if location is not None:
            Location.objects.filter(pk=location.pk).update(osm_type='node', osm_id=result['id'])
        return Response(result, status=status.HTTP_201_CREATED)
