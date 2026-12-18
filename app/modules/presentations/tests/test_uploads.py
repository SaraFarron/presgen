import io

import pytest
from fastapi import UploadFile
from PIL import Image

from app.modules.presentations import uploads
from app.modules.presentations.uploads import UploadError


def image_bytes(
    size: tuple[int, int] = (3000, 2000), fmt: str = "JPEG", mode: str = "RGB"
) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, "white").save(buffer, format=fmt)
    return buffer.getvalue()


def upload(data: bytes, name: str = "page.jpg") -> UploadFile:
    return UploadFile(file=io.BytesIO(data), filename=name)


def test_photos_are_shrunk_to_a_jpeg_within_the_edge_limit() -> None:
    [photo] = uploads.read_photos([upload(image_bytes((3000, 2000)))])

    with Image.open(io.BytesIO(photo)) as image:
        assert image.format == "JPEG"
        assert image.size == (uploads.MAX_EDGE, 1067)


def test_png_with_transparency_is_accepted() -> None:
    [photo] = uploads.read_photos(
        [upload(image_bytes((100, 100), "PNG", "RGBA"), "page.png")]
    )

    with Image.open(io.BytesIO(photo)) as image:
        assert image.format == "JPEG"


def test_a_gif_is_refused() -> None:
    with pytest.raises(UploadError, match="JPEG, PNG, or WebP"):
        uploads.read_photos([upload(image_bytes((10, 10), "GIF"), "page.gif")])


def test_a_file_that_is_not_an_image_is_refused() -> None:
    with pytest.raises(UploadError, match="not a readable image"):
        uploads.read_photos([upload(b"hello", "page.jpg")])


@pytest.mark.parametrize("count", [0, uploads.MAX_PHOTOS + 1])
def test_photo_count_is_limited(count: int) -> None:
    photos = [upload(image_bytes((10, 10))) for _ in range(count)]

    with pytest.raises(UploadError, match="between 1 and"):
        uploads.read_photos(photos)


def test_oversized_photo_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "MAX_PHOTO_BYTES", 100)

    with pytest.raises(UploadError, match="larger than"):
        uploads.read_photos([upload(image_bytes((10, 10)))])


def test_template_must_be_a_pptx_file() -> None:
    with pytest.raises(UploadError, match=".pptx"):
        uploads.read_template(upload(b"%PDF", "deck.pdf"))
