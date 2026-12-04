from django.db import transaction

from adventures.models import Collection, CollectionInvite
from adventures.services.account_data import clear_user_adventure_data


def _detach_sharing(user) -> None:
    """Remove the user from shared collections and pending invites."""
    for collection in Collection.objects.filter(shared_with=user):
        collection.shared_with.remove(user)
    CollectionInvite.objects.filter(invited_user=user).delete()


def _delete_profile_pic(user) -> None:
    if user.profile_pic:
        user.profile_pic.delete(save=False)


@transaction.atomic
def delete_user_account(user) -> None:
    """Permanently delete a user account and all associated data."""
    _detach_sharing(user)
    clear_user_adventure_data(user)
    _delete_profile_pic(user)
    user.delete()
