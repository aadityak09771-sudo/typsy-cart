from datetime import timedelta
import io
import logging
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from orders.models import Order, OrderBuildingPhotoUpload

logger = logging.getLogger(__name__)

MAX_BUILDING_PHOTO_BYTES = 3 * 1024 * 1024  # 3 MB
ALLOWED_IMAGE_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
PHOTO_RETENTION_HOURS = 24


class BuildingPhotoError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def validate_building_photo_file(uploaded_file) -> tuple[bytes, str, str]:
    """
    Validate JPG/PNG/WebP building photo file by extension/content-type,
    3 MB size cap, and real Pillow image decoding.
    Returns `(raw_bytes, ext, mime_type)`.
    """
    if uploaded_file is None:
        raise BuildingPhotoError("Please select an image file to upload.", status=400)

    size = getattr(uploaded_file, "size", None)
    if size is not None and size > MAX_BUILDING_PHOTO_BYTES:
        raise BuildingPhotoError(
            "Building photo must be 3 MB or smaller.",
            status=400,
        )

    content_type = str(getattr(uploaded_file, "content_type", "") or "").lower().strip()
    if content_type and content_type not in ALLOWED_CONTENT_TYPES:
        raise BuildingPhotoError(
            "Only JPG, PNG, and WebP images are allowed.",
            status=400,
        )

    raw_bytes = uploaded_file.read()
    if not raw_bytes:
        raise BuildingPhotoError("Uploaded image file is empty.", status=400)
    if len(raw_bytes) > MAX_BUILDING_PHOTO_BYTES:
        raise BuildingPhotoError("Building photo must be 3 MB or smaller.", status=400)

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise BuildingPhotoError(
            "Invalid or corrupted image file. Please upload a valid JPG, PNG, or WebP photo.",
            status=400,
        )

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise BuildingPhotoError(
            "Only JPG, PNG, and WebP images are allowed.",
            status=400,
        )

    ext, mime_type = ALLOWED_IMAGE_FORMATS[img_format]
    return raw_bytes, ext, mime_type


def _safe_storage_delete(file_path: str) -> bool:
    if not file_path:
        return True
    try:
        if default_storage.exists(file_path):
            default_storage.delete(file_path)
        return True
    except Exception as exc:
        logger.warning("Could not delete building photo '%s': %s", file_path, exc)
        return False


def stage_building_photo(
    uploaded_file,
    *,
    user=None,
    session_key: str = "",
    replace_token: str = "",
) -> OrderBuildingPhotoUpload:
    """
    Validate and store one staged building photo in default_storage before checkout,
    cleaning up any previous unattached staged upload for the same token/user.
    """
    raw_bytes, ext, mime_type = validate_building_photo_file(uploaded_file)
    now = timezone.now()
    upload_token = uuid.uuid4().hex
    storage_rel_path = f"order_building_photos/staged/{upload_token}.{ext}"
    saved_path = default_storage.save(storage_rel_path, ContentFile(raw_bytes))

    if replace_token:
        old_qs = OrderBuildingPhotoUpload.objects.filter(
            upload_token=replace_token,
            attached_order__isnull=True,
            deleted_at__isnull=True,
        )
        if user and getattr(user, "is_authenticated", False):
            old_qs = old_qs.filter(user=user)
        elif session_key:
            old_qs = old_qs.filter(session_key=session_key)
        for old in old_qs:
            _safe_storage_delete(old.file_path)
            old.deleted_at = now
            old.save(update_fields=["deleted_at"])
    elif user and getattr(user, "is_authenticated", False):
        # Prevent orphan duplicates for same customer staging another photo before ordering
        prior_qs = OrderBuildingPhotoUpload.objects.filter(
            user=user,
            attached_order__isnull=True,
            deleted_at__isnull=True,
        )
        for old in prior_qs:
            _safe_storage_delete(old.file_path)
            old.deleted_at = now
            old.save(update_fields=["deleted_at"])

    record = OrderBuildingPhotoUpload.objects.create(
        upload_token=upload_token,
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        session_key=session_key or "",
        file_path=saved_path,
        original_name=str(getattr(uploaded_file, "name", "") or "")[:255],
        content_type=mime_type,
        size_bytes=len(raw_bytes),
        expires_at=now + timedelta(hours=PHOTO_RETENTION_HOURS),
    )
    maybe_cleanup_expired_building_photos()
    return record


def attach_staged_photo_to_order(
    order: Order,
    upload_token: str,
    *,
    user=None,
    session_key: str = "",
) -> bool:
    """Attach a validated unattached staged photo to a newly created Order."""
    clean_token = str(upload_token or "").strip()
    if not clean_token:
        return False
    qs = OrderBuildingPhotoUpload.objects.select_for_update().filter(
        upload_token=clean_token,
        attached_order__isnull=True,
        deleted_at__isnull=True,
        expires_at__gt=timezone.now(),
    )
    if user and getattr(user, "is_authenticated", False):
        qs = qs.filter(user=user)
    elif session_key:
        qs = qs.filter(session_key=session_key)
    else:
        return False

    record = qs.first()
    if not record or not record.file_path:
        raise BuildingPhotoError(
            "Uploaded building photo expired or is unavailable. Please upload again.",
            status=400,
        )

    now = timezone.now()
    order.building_photo.name = record.file_path
    order.building_photo_uploaded_at = now
    order.building_photo_deleted_at = None
    order.save(
        update_fields=[
            "building_photo",
            "building_photo_uploaded_at",
            "building_photo_deleted_at",
        ]
    )

    record.attached_order = order
    record.save(update_fields=["attached_order"])
    return True


def delete_order_building_photo(order: Order, *, reason: str = "delivered") -> bool:
    """
    Idempotently remove an Order's temporary building photo from storage while preserving Order records.
    """
    if not order:
        return False

    paths_to_delete = []
    file_name = getattr(order.building_photo, "name", "") or ""
    if file_name:
        paths_to_delete.append(file_name)

    attached_uploads = list(
        OrderBuildingPhotoUpload.objects.filter(
            attached_order=order,
            deleted_at__isnull=True,
        )
    )
    for rec in attached_uploads:
        if rec.file_path and rec.file_path not in paths_to_delete:
            paths_to_delete.append(rec.file_path)

    if not paths_to_delete and order.building_photo_deleted_at is not None:
        return True

    deleted_ok = True
    for path in paths_to_delete:
        if not _safe_storage_delete(path):
            deleted_ok = False

    now = timezone.now()
    if file_name or order.building_photo_deleted_at is None:
        order.building_photo = ""
        if order.building_photo_deleted_at is None:
            order.building_photo_deleted_at = now
        order.save(update_fields=["building_photo", "building_photo_deleted_at"])

    if attached_uploads:
        OrderBuildingPhotoUpload.objects.filter(
            attached_order=order,
            deleted_at__isnull=True,
        ).update(deleted_at=now)

    logger.info(
        "Building photo deleted for Order #%s (reason=%s, storage_deleted=%s).",
        order.pk,
        reason,
        deleted_ok,
    )
    return deleted_ok


def get_order_building_photo_url(order: Order, *, request=None) -> str:
    """Return the protected endpoint URL for an active order's door/building photo."""
    if (
        not order
        or not order.pk
        or not getattr(order, "building_photo", None)
        or getattr(order, "building_photo_deleted_at", None)
    ):
        return ""
    path = f"/orders/api/building-photo/{order.pk}/"
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def get_staged_photo_record(
    upload_token: str,
    *,
    user=None,
    session_key: str = "",
):
    """Fetch an active unattached staged photo upload owned by the user or session."""
    clean_token = str(upload_token or "").strip()
    if not clean_token:
        return None
    qs = OrderBuildingPhotoUpload.objects.filter(
        upload_token=clean_token,
        attached_order__isnull=True,
        deleted_at__isnull=True,
        expires_at__gt=timezone.now(),
    )
    if user and getattr(user, "is_authenticated", False):
        qs = qs.filter(user=user)
    elif session_key:
        qs = qs.filter(session_key=session_key)
    else:
        return None
    return qs.first()


def delete_staged_photo_record(record: OrderBuildingPhotoUpload) -> bool:
    """Delete a staged photo's stored file and mark its upload record deleted."""
    if not record:
        return False
    deleted_ok = _safe_storage_delete(record.file_path)
    if not record.deleted_at:
        record.deleted_at = timezone.now()
        record.save(update_fields=["deleted_at"])
    return deleted_ok


def is_user_authorized_for_building_photo(user, order: Order) -> bool:
    """
    Strict access guard: ONLY the order customer, assigned delivery partner, or staff/admin.
    """
    if not user or not getattr(user, "is_authenticated", False) or not order:
        return False
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    if order.user_id is not None and order.user_id == user.id:
        return True
    assignment = getattr(order, "delivery_assignment", None)
    if (
        assignment
        and assignment.partner_id
        and assignment.partner.user_id == user.id
        and assignment.status in ("Assigned", "Accepted", "Picked Up", "Out for Delivery")
    ):
        return True
    return False


def cleanup_expired_building_photos(*, hours: int = PHOTO_RETENTION_HOURS, limit: int = 100) -> dict:
    """
    Delete staged abandoned uploads older than `expires_at` and any building photos on
    Cancelled / Delivery Failed / Delivered orders older than `hours`.
    """
    now = timezone.now()
    cutoff = now - timedelta(hours=hours)
    staged_deleted = 0
    orders_cleaned = 0

    expired_staged = list(
        OrderBuildingPhotoUpload.objects.filter(
            attached_order__isnull=True,
            deleted_at__isnull=True,
            expires_at__lte=now,
        ).order_by("id")[:limit]
    )
    for rec in expired_staged:
        _safe_storage_delete(rec.file_path)
        rec.deleted_at = now
        rec.save(update_fields=["deleted_at"])
        staged_deleted += 1

    expired_orders = list(
        Order.objects.filter(
            status__in=("Cancelled", "Delivery Failed", "Delivered"),
            created_at__lte=cutoff,
            building_photo_deleted_at__isnull=True,
        )
        .exclude(building_photo="")
        .exclude(building_photo__isnull=True)
        .order_by("id")[:limit]
    )
    for order in expired_orders:
        delete_order_building_photo(order, reason="expired_24h_cleanup")
        orders_cleaned += 1

    return {"staged_deleted": staged_deleted, "orders_cleaned": orders_cleaned}


def maybe_cleanup_expired_building_photos() -> None:
    """Throttled inline cleanup hook so stale photos purge even without external cron."""
    from django.core.cache import cache

    lock_key = "tc:photo_cleanup_last_run"
    if not cache.add(lock_key, "1", timeout=600):
        return
    try:
        cleanup_expired_building_photos(limit=25)
    except Exception:
        logger.exception("Inline building photo cleanup failed.")
