from django.contrib import admin
from allauth.account.decorators import secure_admin_login

from integrations.models import EndurainIntegration, ImmichIntegration, OsmConnection, WandererIntegration

admin.site.login = secure_admin_login(admin.site.login)

@admin.register(WandererIntegration)
class WandererIntegrationAdmin(admin.ModelAdmin):
    list_display = ('user', 'server_url', 'id')
    search_fields = ('user__username', 'server_url')
    autocomplete_fields = ('user',)
    readonly_fields = ('id',)

    fieldsets = (
        (None, {'fields': ('user', 'server_url', 'id')}),
        (
            'Credentials',
            {
                'classes': ('collapse',),
                'fields': ('api_key',),
                'description': 'API key is not shown in list views. Expand to view or rotate.',
            },
        ),
    )


@admin.register(ImmichIntegration)
class ImmichIntegrationAdmin(admin.ModelAdmin):
    list_display = ('user', 'server_url', 'copy_locally', 'id')
    list_filter = ('copy_locally',)
    search_fields = ('user__username', 'server_url')
    autocomplete_fields = ('user',)
    readonly_fields = ('id',)

    fieldsets = (
        (None, {'fields': ('user', 'server_url', 'copy_locally', 'id')}),
        (
            'Credentials',
            {'classes': ('collapse',), 'fields': ('api_key',)},
        ),
    )


@admin.register(EndurainIntegration)
class EndurainIntegrationAdmin(admin.ModelAdmin):
    list_display = ('user', 'server_url', 'username', 'auth_method', 'endurain_user_id', 'updated_at')
    list_filter = ('auth_method',)
    search_fields = ('user__username', 'server_url', 'username')
    autocomplete_fields = ('user',)
    readonly_fields = ('id', 'updated_at')

    fieldsets = (
        (None, {
            'fields': (
                'user',
                'server_url',
                'username',
                'auth_method',
                'endurain_user_id',
                'access_token_expires_at',
                'refresh_token_expires_at',
                'id',
                'updated_at',
            ),
        }),
        (
            'JWT tokens',
            {
                'classes': ('collapse',),
                'fields': ('access_token', 'refresh_token'),
            },
        ),
    )


@admin.register(OsmConnection)
class OsmConnectionAdmin(admin.ModelAdmin):
    list_display = ('user', 'display_name', 'osm_user_id', 'api_url', 'created_at')
    search_fields = ('user__username', 'display_name')
    # The token is encrypted and never shown; delete the row to disconnect someone.
    exclude = ('access_token',)
    readonly_fields = ('user', 'osm_user_id', 'display_name', 'scope', 'api_url', 'created_at')
