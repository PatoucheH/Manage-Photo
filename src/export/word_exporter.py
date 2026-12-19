"""Export photos to Word document"""

import io
import math
import os
from concurrent.futures import Future, ThreadPoolExecutor
from typing import List, Optional, Tuple

from PIL import Image
from PySide6.QtCore import QThread, Signal
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm

from ..models import PhotoItem
from ..models.photo import image_size, load_resized
from ..config import WordExportConfig

# Photos are decoded/resized in parallel (Pillow releases the GIL while doing so)
MAX_WORKERS = max(1, min(8, (os.cpu_count() or 2)))


class WordExporter(QThread):
    """Thread for Word export"""

    progress = Signal(int)
    completed = Signal(str)
    error = Signal(str)


    def __init__(self, photos: List[PhotoItem], path: str, photos_per_page: int, image_size: str = 'full'):
        super().__init__()
        # Snapshot (path, rotation) so later UI edits can't affect a running export
        self.photos = [PhotoItem(p.path, p.rotation) for p in photos]
        self.path = path
        self.ppp = photos_per_page
        self.image_size = image_size  # 'half', 'three_quarter', or 'full'
        self.config = WordExportConfig()

    def run(self) -> None:
        """Execute the export"""
        try:
            self._generate_word()
            self.completed.emit(self.path)
        except PermissionError:
            self.error.emit("file_locked")
        except Exception as e:
            self.error.emit(str(e))

    @staticmethod
    def _process(photo: PhotoItem, cell_w_px: int) -> Tuple[Optional[Tuple[int, int]], Optional[Image.Image]]:
        """Runs on a worker: (size fitted to the cell width, resized image)."""
        try:
            img_w, img_h = image_size(photo.path, photo.rotation)  # header only
        except Exception as e:
            print(f"Error reading photo {photo.path}: {e}")
            return None, None
        size = (cell_w_px, max(1, int(cell_w_px / (img_w / img_h))))
        try:
            return size, load_resized(photo.path, photo.rotation, *size)
        except Exception as e:
            print(f"Error placing photo {photo.path}: {e}")
            return size, None

    @staticmethod
    def _encode(composite: Image.Image, quality: int) -> io.BytesIO:
        buf = io.BytesIO()
        composite.save(buf, format='JPEG', quality=quality)
        buf.seek(0)
        return buf

    def _generate_word(self) -> None:
        """Generate the Word document"""
        doc = Document()

        # Configure page margins to 0 for proper centering
        for section in doc.sections:
            section.top_margin = Mm(0)
            section.bottom_margin = Mm(0)
            section.left_margin = Mm(0)
            section.right_margin = Mm(0)

        # Layout based on photos per page
        cols, rows = self.config.LAYOUTS.get(self.ppp, (2, 3))

        # Available area (A4 = 210x297mm)
        available_w_mm = 210

        # Gap between photos (FIXED, same horizontal and vertical)
        gap_mm = self.config.GAP_MM

        # Cell width, then size factor applied to cells only (not to gaps)
        cell_w_mm = (available_w_mm - gap_mm * (cols - 1)) / cols
        cell_w_mm *= self.config.IMAGE_SIZES.get(self.image_size, 1.0)

        # Convert mm to pixels
        mm_to_px = self.config.DPI / 25.4
        cell_w_px = int(cell_w_mm * mm_to_px)
        gap_px = int(gap_mm * mm_to_px)

        total = len(self.photos)
        num_pages = math.ceil(total / self.ppp)
        pages = [self.photos[i * self.ppp:(i + 1) * self.ppp] for i in range(num_pages)]

        prefetch = 2  # pages decoded ahead of the one being assembled
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            def submit(page: List[PhotoItem]) -> List[Future]:
                return [pool.submit(self._process, photo, cell_w_px) for photo in page]

            pending = [submit(pages[i]) for i in range(min(prefetch, num_pages))]
            encoded = []  # (Future[jpeg bytes], width_mm, height_mm) in page order
            done = 0
            for page_idx in range(num_pages):
                jobs = pending.pop(0)
                if page_idx + prefetch < num_pages:
                    pending.append(submit(pages[page_idx + prefetch]))

                results = []
                for future in jobs:
                    results.append(future.result())
                    done += 1
                    self.progress.emit(int(done / total * 99))

                # Row height = tallest photo in the row
                row_heights_px = []
                for row_idx in range(rows):
                    row = results[row_idx * cols:(row_idx + 1) * cols]
                    if row:
                        row_heights_px.append(max((s[1] for s, _ in row if s), default=0))

                composite_h_px = sum(row_heights_px) + gap_px * (len(row_heights_px) - 1)
                if composite_h_px <= 0:  # no readable photo on this page
                    continue
                composite_w_px = cols * cell_w_px + (cols - 1) * gap_px

                # Create composite image (white background)
                composite = Image.new('RGB', (composite_w_px, composite_h_px), (255, 255, 255))
                y_pos = 0
                for row_idx, row_h_px in enumerate(row_heights_px):
                    for col_idx, (_, img) in enumerate(results[row_idx * cols:(row_idx + 1) * cols]):
                        if img is not None:
                            x = col_idx * (cell_w_px + gap_px)
                            # Center vertically in the row
                            composite.paste(img, (x, y_pos + (row_h_px - img.height) // 2))
                    y_pos += row_h_px + gap_px

                # JPEG encoding also runs on the pool, while the next page is assembled
                encoded.append((pool.submit(self._encode, composite, self.config.JPEG_QUALITY),
                                composite_w_px / mm_to_px, composite_h_px / mm_to_px))

            # Insert each composite into the document, centered on its own page
            for n, (future, width_mm, height_mm) in enumerate(encoded):
                self._insert_composite(doc, future.result(), width_mm, height_mm, n > 0)

        doc.save(self.path)
        self.progress.emit(100)

    def _insert_composite(
        self,
        doc: Document,
        composite: io.BytesIO,
        width_mm: float,
        height_mm: float,
        new_page: bool = False
    ) -> None:
        """Insert the (JPEG-encoded) composite into the document using a centered table"""
        buf = composite

        if new_page:
            doc.add_page_break()

        # Calculate vertical offset to center the image on the page
        page_h_mm = 297  # A4 height
        vertical_offset = max(0, (page_h_mm - height_mm) / 2)

        # Add spacing paragraph for vertical centering
        spacing_para = doc.add_paragraph()
        spacing_para.paragraph_format.space_before = Mm(vertical_offset)
        spacing_para.paragraph_format.space_after = Mm(0)

        # Create a table with one cell to hold the image (better copy-paste centering)
        table = doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        # Remove table borders and set table width
        tbl = table._tbl
        tblPr = tbl.tblPr if tbl.tblPr is not None else OxmlElement('w:tblPr')

        # Set table width to match image (in twips: 1mm = 56.7 twips)
        tblW = OxmlElement('w:tblW')
        tblW.set(qn('w:w'), str(int(width_mm * 56.7)))
        tblW.set(qn('w:type'), 'dxa')
        tblPr.append(tblW)

        # Remove borders
        tblBorders = OxmlElement('w:tblBorders')
        for border_name in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
            border = OxmlElement(f'w:{border_name}')
            border.set(qn('w:val'), 'nil')
            tblBorders.append(border)
        tblPr.append(tblBorders)

        if tbl.tblPr is None:
            tbl.insert(0, tblPr)

        # Get the cell and add the image
        cell = table.cell(0, 0)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

        # Center the paragraph inside the cell
        para = cell.paragraphs[0]
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.space_before = Mm(0)
        para.paragraph_format.space_after = Mm(0)
        para.add_run().add_picture(buf, width=Mm(width_mm), height=Mm(height_mm))
