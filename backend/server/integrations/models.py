from django.db import models
from django.contrib.auth import get_user_model
import uuid

User = get_user_model()

class ImmichIntegration(models.Model):
    server_url = models.CharField(max_length=255)
    api_key = models.CharField(max_length=255)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE)
    copy_locally = models.BooleanField(default=True, help_text="Copy image to local storage, instead of just linking to the remote URL.")
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)

    def __str__(self):
        return self.user.username + ' - ' + self.server_url
    
class WandererIntegration(models.Model):
    server_url = models.CharField(max_length=255)
    api_key = models.CharField(max_length=512)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='wanderer_integrations')
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)

    def __str__(self):
        return self.user.username + ' - ' + self.server_url
    
    class Meta:
        verbose_name = "Wanderer Integration"
        verbose_name_plural = "Wanderer Integrations"


class EndurainIntegration(models.Model):
    AUTH_PASSWORD = 'password'
    AUTH_METHOD_CHOICES = [
        (AUTH_PASSWORD, 'Password'),
    ]

    server_url = models.CharField(max_length=255)
    access_token = models.CharField(max_length=2048)
    refresh_token = models.CharField(max_length=2048)
    access_token_expires_at = models.BigIntegerField()
    refresh_token_expires_at = models.BigIntegerField(null=True, blank=True)
    endurain_user_id = models.BigIntegerField()
    username = models.CharField(max_length=255, blank=True, default='')
    auth_method = models.CharField(max_length=16, choices=AUTH_METHOD_CHOICES, default=AUTH_PASSWORD)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='endurain_integrations')
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} - {self.server_url}'

    class Meta:
        verbose_name = 'Endurain Integration'
        verbose_name_plural = 'Endurain Integrations'

class OsmConnection(models.Model):
    """
    Fork (Phase 4): a user's OpenStreetMap account, connected through OAuth 2 so their notes and
    edits go to OSM under their own name. The token is stored encrypted (``core.crypto``).
    """

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='osm_connection')
    osm_user_id = models.BigIntegerField()
    display_name = models.CharField(max_length=255)
    access_token = models.TextField(help_text='Encrypted; read it with OsmConnection.token.')
    scope = models.CharField(max_length=255, blank=True, default='')
    # Which OSM server the token belongs to, so a switch to or from the sandbox asks to reconnect.
    api_url = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)

    @property
    def token(self) -> str | None:
        """The plain access token, or None when the key changed since it was saved."""
        from core.crypto import decrypt

        return decrypt(self.access_token)

    def __str__(self):
        return f'{self.user.username} - {self.display_name}'

    class Meta:
        verbose_name = 'OpenStreetMap Connection'
        verbose_name_plural = 'OpenStreetMap Connections'
