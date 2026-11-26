import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateStorage(FileSystemStorage):
    """File storage with no public URL; the folder comes from settings.PRIVATE_MEDIA_ROOT.

    Files are owner-only on disk (0600 / 0700), so other accounts on the server cannot read them.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault('file_permissions_mode', 0o600)
        kwargs.setdefault('directory_permissions_mode', 0o700)
        super().__init__(**kwargs)

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(settings.PRIVATE_MEDIA_ROOT)

    def url(self, name):
        raise ValueError('Les documents privés n’ont pas d’adresse publique.')


private_storage = PrivateStorage()
