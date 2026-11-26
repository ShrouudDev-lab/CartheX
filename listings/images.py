"""Listing photos: checked, decoded and re-encoded before they are stored publicly.

Re-encoding drops EXIF (GPS position of the seller's home, phone model), destroys anything
hidden or appended in the file, and refuses decompression bombs. Output is always JPEG.
"""
import io
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile

SIGNATURES = {
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.webp': (b'RIFF',),
}
ACCEPT = '.jpg,.jpeg,.png,.webp'
THUMB_SIDE = 640


def _encode(img, side, quality):
    from PIL import Image
    img = img.copy()
    img.thumbnail((side, side), Image.Resampling.LANCZOS)
    if img.mode in ('RGBA', 'LA', 'P'):
        img = img.convert('RGBA')
        bg = Image.new('RGB', img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert('RGB')
    out = io.BytesIO()
    img.save(out, format='JPEG', quality=quality, optimize=True, progressive=True)
    return out.getvalue()


def process_photo(f):
    """Return (full_jpeg_bytes, thumb_jpeg_bytes) or raise ValidationError."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    ext = os.path.splitext(f.name or '')[1].lower()
    if ext not in SIGNATURES:
        raise ValidationError('Photos acceptées : JPG, PNG ou WebP.')
    if f.size > settings.LISTING_PHOTO_MAX_BYTES:
        raise ValidationError('Photo trop lourde (4 Mo maximum).')
    f.seek(0)
    head = f.read(12)
    f.seek(0)
    if not any(head.startswith(sig) for sig in SIGNATURES[ext]) or (ext == '.webp' and head[8:12] != b'WEBP'):
        raise ValidationError('Le contenu de la photo ne correspond pas à son format.')
    Image.MAX_IMAGE_PIXELS = settings.LISTING_PHOTO_MAX_PIXELS
    try:
        with Image.open(f) as probe:
            probe.verify()
        f.seek(0)
        with Image.open(f) as img:
            if img.format not in {'JPEG', 'PNG', 'WEBP'}:
                raise ValidationError('Le contenu de la photo ne correspond pas à son format.')
            if img.width * img.height > settings.LISTING_PHOTO_MAX_PIXELS:
                raise ValidationError('Photo trop grande.')
            if min(img.width, img.height) < 200:
                raise ValidationError('Photo trop petite (200 pixels minimum de côté).')
            img = ImageOps.exif_transpose(img)
            full = _encode(img, settings.LISTING_PHOTO_MAX_SIDE, 84)
            thumb = _encode(img, THUMB_SIDE, 78)
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise ValidationError('Photo illisible ou corrompue.')
    return full, thumb


def save_photos(listing, processed, start=0):
    from .models import ListingPhoto
    from PIL import Image
    for i, (full, thumb) in enumerate(processed, start=start):
        with Image.open(io.BytesIO(full)) as im:
            w, h = im.size
        photo = ListingPhoto(listing=listing, position=i, width=w, height=h)
        photo.image.save('p.jpg', ContentFile(full), save=False)
        photo.thumb.save('t.jpg', ContentFile(thumb), save=False)
        photo.save()
