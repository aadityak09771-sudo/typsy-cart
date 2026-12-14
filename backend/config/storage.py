import logging
import os

import cloudinary.exceptions
import requests
from cloudinary_storage.storage import MediaCloudinaryStorage
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible

logger = logging.getLogger(__name__)


@deconstructible
class ResilientMediaStorage(MediaCloudinaryStorage):
    """
    Primary Cloudinary media storage with safe local MEDIA_ROOT fallback when
    Cloudinary rejects uploads (e.g., quota/plan limit or transient network error).
    Existing Cloudinary-hosted files continue resolving their Cloudinary URLs.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        media_root = str(getattr(settings, "MEDIA_ROOT", "") or "")
        if media_root:
            try:
                os.makedirs(media_root, exist_ok=True)
            except OSError:
                pass
        self._local_storage = FileSystemStorage(
            location=media_root or None,
            base_url=getattr(settings, "MEDIA_URL", "/media/"),
        )

    def is_local_file(self, name: str) -> bool:
        if not name:
            return False
        try:
            return self._local_storage.exists(name)
        except Exception:
            return False

    def _save(self, name, content):
        if hasattr(content, "seek"):
            try:
                content.seek(0)
            except Exception:
                pass

        try:
            return super()._save(name, content)
        except (cloudinary.exceptions.Error, requests.RequestException, OSError) as exc:
            logger.warning(
                "Cloudinary upload failed for %s (%s); falling back to local MEDIA_ROOT storage.",
                name,
                exc,
            )
            if hasattr(content, "seek"):
                try:
                    content.seek(0)
                except Exception:
                    pass
            normalized = self._normalise_name(name)
            local_name = self._local_storage.get_available_name(normalized)
            return self._local_storage._save(local_name, content)

    def _open(self, name, mode="rb"):
        if self.is_local_file(name):
            return self._local_storage._open(name, mode)
        return super()._open(name, mode)

    def url(self, name):
        if self.is_local_file(name):
            return self._local_storage.url(name)
        return super().url(name)

    def exists(self, name):
        if self.is_local_file(name):
            return True
        return super().exists(name)

    def size(self, name):
        if self.is_local_file(name):
            return self._local_storage.size(name)
        return super().size(name)

    def delete(self, name):
        if self.is_local_file(name):
            return self._local_storage.delete(name)
        return super().delete(name)
