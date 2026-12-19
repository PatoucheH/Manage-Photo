"""Configuration and constants for the application"""

# Supported image formats (compared in lower case)
SUPPORTED_FORMATS = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff')

# File dialog filter (Qt matches patterns case-insensitively on Windows/macOS)
FILE_DIALOG_FILTER = "Images (" + " ".join(f"*{ext}" for ext in SUPPORTED_FORMATS) + ")"

# Thumbnail size in pixels (square: rotating a thumbnail never needs a reload;
# large enough to stay sharp on high-DPI screens)
THUMB_SIZE = (320, 320)


class WordExportConfig:
    """Word export configuration"""
    PAGE_MARGIN_MM = 0  # No page margin
    GAP_MM = 2.4
    DPI = 150  # Resolution for composite image
    JPEG_QUALITY = 95  # JPEG quality

    # Available layouts: (columns, rows)
    LAYOUTS = {
        4: (2, 2),
        6: (2, 3),
        9: (3, 3)
    }

    # Image size options (percentage of cell size, gap stays fixed)
    IMAGE_SIZES = {
        'half': 0.50,           # Demi page (50%)
        'three_quarter': 0.75,  # 3/4 de page (75%)
        'full': 0.90            # Page complète (90% max pour ne jamais dépasser)
    }
