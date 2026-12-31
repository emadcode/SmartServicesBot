"""Bounded raster decoding for uploaded receipts and remote images."""
import io

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


def open_safe_raster(raw, *, max_bytes=MAX_IMAGE_BYTES, max_pixels=MAX_IMAGE_PIXELS):
    """Whitelist the actual file format and bound pixels before decoding."""
    from PIL import Image
    if not isinstance(raw, (bytes, bytearray)) or not raw or len(raw) > max_bytes:
        raise ValueError("Image size exceeds limit")
    image = Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP", "GIF"))
    if image.width <= 0 or image.height <= 0 or image.width * image.height > max_pixels or image.mode == "I":
        image.close()
        raise ValueError("Image dimensions or mode not supported")
    return image
