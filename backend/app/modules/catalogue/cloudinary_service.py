"""Cloudinary integration for product image upload, optimization and deletion."""

import logging
import uuid
from dataclasses import dataclass

import cloudinary
import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode

logger = logging.getLogger("app.catalogue.cloudinary")

ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


@dataclass(frozen=True)
class UploadedProductImage:
    url: str
    public_id: str


def _configure(settings: Settings) -> None:
    cloud_name = (settings.cloudinary_cloud_name or "").strip()
    api_key = (settings.cloudinary_api_key or "").strip()
    api_secret = (settings.cloudinary_api_secret or "").strip()
    if not cloud_name or not api_key or not api_secret:
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            "Cloudinary is not configured. Set CLOUDINARY_CLOUD_NAME, "
            "CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET in backend .env.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def upload_product_image(
    *,
    content: bytes,
    content_type: str | None,
    product_id: uuid.UUID,
    settings: Settings,
) -> UploadedProductImage:
    """Validate and upload a product image to Cloudinary with optimized delivery URL."""
    normalized_type = (content_type or "").lower().split(";")[0].strip()
    if normalized_type not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Unsupported image format. Upload a JPEG, PNG or WebP image.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if not content:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Image file is empty.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if len(content) > MAX_IMAGE_BYTES:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Image file is too large. Maximum allowed size is 5 MB.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    _configure(settings)

    folder = (settings.cloudinary_folder or "smart-retail/products").strip("/")
    public_id = f"{folder}/product-{product_id}-{uuid.uuid4().hex[:8]}"

    try:
        upload_result = cloudinary.uploader.upload(
            content,
            public_id=public_id,
            resource_type="image",
            overwrite=True,
        )
        stored_public_id = str(upload_result["public_id"])

        # Build an optimized, square auto-cropped delivery URL for fast mobile & web display.
        optimized_url, _ = cloudinary_url(
            stored_public_id,
            fetch_format="auto",
            quality="auto",
            width=500,
            height=500,
            crop="auto",
            gravity="auto",
            secure=True,
        )
        final_url = optimized_url or str(upload_result["secure_url"])
        return UploadedProductImage(url=final_url, public_id=stored_public_id)
    except AppError:
        raise
    except Exception as exc:
        logger.exception("cloudinary_upload_failed", extra={"product_id": str(product_id)})
        raise AppError(
            ErrorCode.INTERNAL_ERROR,
            "Failed to upload image to Cloudinary. Check server credentials and try again.",
            status.HTTP_502_BAD_GATEWAY,
        ) from exc


def delete_product_image(*, public_id: str | None, settings: Settings) -> None:
    """Best-effort removal of a previously uploaded Cloudinary asset."""
    if not public_id:
        return
    try:
        _configure(settings)
        cloudinary.uploader.destroy(public_id, resource_type="image")
    except Exception:
        logger.warning("cloudinary_delete_failed", extra={"public_id": public_id})
