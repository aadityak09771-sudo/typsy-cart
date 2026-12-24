import logging
import os

import cloudinary.api
import cloudinary.exceptions
import cloudinary.uploader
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

    def _local_candidate_names(self, name: str) -> list[str]:
        if not name:
            return []
        candidates = [name]
        try:
            norm = self._normalise_name(name)
            if norm and norm not in candidates:
                candidates.append(norm)
        except Exception:
            pass
        return candidates

    def _cloudinary_public_id_candidates(self, name: str) -> list[str]:
        if not name:
            return []
        normalized = self._normalise_name(name)
        prefixed = self._prepend_prefix(normalized)
        raw_candidates = [
            os.path.splitext(prefixed)[0],
            prefixed,
            os.path.splitext(normalized)[0],
            normalized,
        ]
        seen = []
        for cid in raw_candidates:
            clean = str(cid or "").strip("/")
            if clean and clean not in seen:
                seen.append(clean)
        return seen

    def is_local_file(self, name: str) -> bool:
        for cand in self._local_candidate_names(name):
            try:
                if self._local_storage.exists(cand):
                    return True
            except Exception:
                continue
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
        for cand in self._local_candidate_names(name):
            try:
                if self._local_storage.exists(cand):
                    return self._local_storage._open(cand, mode)
            except Exception:
                continue
        return super()._open(name, mode)

    def url(self, name):
        for cand in self._local_candidate_names(name):
            try:
                if self._local_storage.exists(cand):
                    return self._local_storage.url(cand)
            except Exception:
                continue
        return super().url(name)

    def exists(self, name):
        if not name:
            return False
        if self.is_local_file(name):
            return True
        try:
            rtype = self._get_resource_type(name)
            for pid in self._cloudinary_public_id_candidates(name):
                try:
                    cloudinary.api.resource(pid, resource_type=rtype)
                    return True
                except cloudinary.exceptions.NotFound:
                    continue
            return False
        except (cloudinary.exceptions.Error, requests.RequestException, OSError):
            try:
                return super().exists(name)
            except Exception:
                return False

    def size(self, name):
        for cand in self._local_candidate_names(name):
            try:
                if self._local_storage.exists(cand):
                    return self._local_storage.size(cand)
            except Exception:
                continue
        return super().size(name)

    def delete(self, name):
        if not name:
            return
        for cand in self._local_candidate_names(name):
            try:
                if self._local_storage.exists(cand):
                    self._local_storage.delete(cand)
            except Exception:
                pass
        try:
            primary_rtype = self._get_resource_type(name)
            resource_types = [primary_rtype] + [r for r in ("image", "raw") if r != primary_rtype]
            candidates = self._cloudinary_public_id_candidates(name)
            for rtype in resource_types:
                for pid in candidates:
                    res = cloudinary.uploader.destroy(pid, resource_type=rtype, invalidate=True)
                    if isinstance(res, dict) and res.get("result") == "ok":
                        return
        except (cloudinary.exceptions.Error, requests.RequestException, OSError) as exc:
            logger.warning("Cloudinary delete fallback for '%s': %s", name, exc)
            try:
                super().delete(name)
            except Exception:
                pass
