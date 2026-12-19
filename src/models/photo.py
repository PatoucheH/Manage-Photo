"""Photo data model and fast image loading helpers"""

import os
from dataclasses import dataclass, field
from typing import Optional, Tuple

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QTransform

from ..config import THUMB_SIZE

RESAMPLE = Image.Resampling.LANCZOS

# Clockwise rotation (degrees) -> lossless PIL transpose
_TRANSPOSE = {
    90: Image.Transpose.ROTATE_270,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_90,
}


def to_rgb(img: Image.Image) -> Image.Image:
    """Convert any PIL image to RGB, flattening transparency onto white."""
    if img.mode == 'RGB':
        return img
    if img.mode in ('RGBA', 'LA', 'P'):
        if img.mode == 'P':
            img = img.convert('RGBA')
        bg = Image.new('RGB', img.size, (255, 255, 255))
        if 'A' in img.getbands():
            bg.paste(img, mask=img.split()[-1])
        else:
            bg.paste(img)
        return bg
    return img.convert('RGB')


def apply_rotation(img: Image.Image, rotation: int) -> Image.Image:
    """Rotate clockwise by a multiple of 90 degrees (fast, lossless)."""
    op = _TRANSPOSE.get(rotation % 360)
    return img.transpose(op) if op is not None else img


def rotated_size(size: Tuple[int, int], rotation: int) -> Tuple[int, int]:
    """Image size once rotated."""
    w, h = size
    return (h, w) if rotation % 180 else (w, h)


# EXIF orientation tag -> transpose that makes the photo upright (phones store
# portrait shots sideways and set this tag instead of rotating the pixels)
_EXIF_OPS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def exif_orientation(img: Image.Image) -> int:
    """EXIF orientation (1 = upright). Reads the file header only."""
    try:
        value = img.getexif().get(0x0112, 1)
        return value if value in _EXIF_OPS else 1
    except Exception:
        return 1


def _upright_size(img: Image.Image, orientation: int) -> Tuple[int, int]:
    w, h = img.size
    return (h, w) if orientation in (5, 6, 7, 8) else (w, h)


def image_size(path: str, rotation: int = 0) -> Tuple[int, int]:
    """Displayed size of a photo (EXIF orientation and user rotation applied)."""
    with Image.open(path) as img:
        return rotated_size(_upright_size(img, exif_orientation(img)), rotation)


def load_resized(path: str, rotation: int, width: int, height: int) -> Image.Image:
    """Open an image and return it upright, rotated and resized to exactly
    width x height (RGB).

    JPEG files are decoded directly at a reduced scale (DCT scaling), which is
    many times faster than decoding the full-resolution photo.
    """
    with Image.open(path) as img:
        orientation = exif_orientation(img)
        swap = (orientation in (5, 6, 7, 8)) != bool(rotation % 180)
        pre_w, pre_h = (height, width) if swap else (width, height)  # size as stored
        # Same oversampling margin Pillow uses for thumbnail() (reducing_gap=2)
        img.draft(None, (pre_w * 2, pre_h * 2))
        img = to_rgb(img)
        img = img.resize((max(1, pre_w), max(1, pre_h)), RESAMPLE)
    if orientation in _EXIF_OPS:
        img = img.transpose(_EXIF_OPS[orientation])
    return apply_rotation(img, rotation)


def pil_to_qimage(img: Image.Image) -> QImage:
    """Convert an RGB PIL image to a QImage that owns its pixels."""
    data = img.tobytes("raw", "RGB")
    return QImage(data, img.width, img.height, 3 * img.width, QImage.Format.Format_RGB888).copy()


def load_thumbnail(path: str) -> Optional[QImage]:
    """Load an unrotated thumbnail (thread-safe: returns a QImage, not a QPixmap)."""
    try:
        with Image.open(path) as img:
            orientation = exif_orientation(img)
            img.thumbnail(THUMB_SIZE, RESAMPLE)  # uses draft() internally for JPEG
            img = to_rgb(img)
        if orientation in _EXIF_OPS:
            img = img.transpose(_EXIF_OPS[orientation])
        return pil_to_qimage(img)
    except Exception as e:
        print(f"Error loading {path}: {e}")
        return None


@dataclass(eq=False)
class PhotoItem:
    """Represents a photo with its metadata"""
    path: str
    rotation: int = 0
    _thumb: Optional[QImage] = field(default=None, repr=False)   # unrotated thumbnail
    _thumb_failed: bool = field(default=False, repr=False)
    _pixmap: Optional[QPixmap] = field(default=None, repr=False)  # rotated, display-ready

    @property
    def filename(self) -> str:
        """Returns the filename"""
        return os.path.basename(self.path)

    @property
    def thumbnail_loaded(self) -> bool:
        return self._thumb is not None or self._thumb_failed

    def set_thumbnail(self, image: Optional[QImage]) -> None:
        """Store a thumbnail produced by a background loader."""
        if image is None or image.isNull():
            self._thumb, self._thumb_failed = None, True
        else:
            self._thumb, self._thumb_failed = image, False
        self._pixmap = None

    def rotate(self, degrees: int = 90) -> None:
        """Rotate clockwise (the cached thumbnail is reused)"""
        self.rotation = (self.rotation + degrees) % 360
        self._pixmap = None

    def get_pixmap(self) -> Optional[QPixmap]:
        """Returns the thumbnail as QPixmap (GUI thread only)"""
        if self._pixmap is not None:
            return self._pixmap
        if not self.thumbnail_loaded:
            self.set_thumbnail(load_thumbnail(self.path))
        if self._thumb is None:
            return None
        pixmap = QPixmap.fromImage(self._thumb)
        if self.rotation:
            # Square thumbnail box: rotating the thumbnail equals a fresh load
            pixmap = pixmap.transformed(
                QTransform().rotate(self.rotation),
                Qt.TransformationMode.SmoothTransformation
            )
        self._pixmap = pixmap
        return pixmap

    def get_full_image(self, max_width: int, max_height: int) -> Optional[QPixmap]:
        """Returns the image scaled to fit within max dimensions (never upscaled)"""
        try:
            img_w, img_h = image_size(self.path, self.rotation)
            scale = min(max_width / img_w, max_height / img_h, 1.0)
            img = load_resized(self.path, self.rotation, int(img_w * scale), int(img_h * scale))
            return QPixmap.fromImage(pil_to_qimage(img))
        except Exception:
            return None

    def clear(self) -> None:
        """Free memory"""
        self._thumb = None
        self._thumb_failed = False
        self._pixmap = None
