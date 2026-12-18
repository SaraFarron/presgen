import io

from fastapi import UploadFile
from PIL import Image, ImageOps

MB = 1024 * 1024
MAX_PHOTOS = 8
MAX_PHOTO_BYTES = 15 * MB
MAX_TEMPLATE_BYTES = 25 * MB
# Photos are shrunk to this long side before they go to the model. Providers cap the
# size of a request, and a phone photo is much larger than the text on the page needs.
MAX_EDGE = 1600
PHOTO_FORMATS = {"JPEG", "PNG", "WEBP"}


class UploadError(Exception):
    """An upload that cannot be used. The message is safe to show."""


def read_photos(uploads: list[UploadFile]) -> list[bytes]:
    if not 1 <= len(uploads) <= MAX_PHOTOS:
        raise UploadError(f"Upload between 1 and {MAX_PHOTOS} photos.")
    return [_shrink(_read(upload, MAX_PHOTO_BYTES, "photo")) for upload in uploads]


def read_template(upload: UploadFile) -> bytes:
    if not (upload.filename or "").lower().endswith(".pptx"):
        raise UploadError("The template must be a .pptx file.")
    return _read(upload, MAX_TEMPLATE_BYTES, "template")


def _read(upload: UploadFile, limit: int, label: str) -> bytes:
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise UploadError(f"A {label} is larger than {limit // MB} MB.")
    return data


def _shrink(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in PHOTO_FORMATS:
                raise UploadError("Photos must be JPEG, PNG, or WebP.")
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((MAX_EDGE, MAX_EDGE))
            out = io.BytesIO()
            oriented.convert("RGB").save(out, format="JPEG", quality=85)
    except (OSError, Image.DecompressionBombError) as exc:
        raise UploadError("One of the photos is not a readable image.") from exc
    return out.getvalue()
