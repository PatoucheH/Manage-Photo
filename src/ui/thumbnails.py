"""Background thumbnail loading (keeps the UI responsive while importing photos)"""

from typing import Dict

from PySide6.QtCore import QObject, QThreadPool, Signal
from PySide6.QtGui import QImage

from ..models import PhotoItem
from ..models.photo import load_thumbnail


class ThumbnailLoader(QObject):
    """Decodes thumbnails on a thread pool and notifies the GUI thread."""

    loaded = Signal(object)  # PhotoItem

    _done = Signal(str, object)  # internal: path, QImage | None (emitted from workers)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pending: Dict[str, PhotoItem] = {}
        self._done.connect(self._on_done)

    def request(self, photo: PhotoItem) -> None:
        """Queue a thumbnail load unless it is already loaded or in flight."""
        if photo.thumbnail_loaded or photo.path in self._pending:
            return
        self._pending[photo.path] = photo
        self._pool.start(lambda path=photo.path: self._load(path))

    def _load(self, path: str) -> None:
        """Runs on a worker thread."""
        image = load_thumbnail(path)
        try:
            self._done.emit(path, image)
        except RuntimeError:
            pass  # loader already destroyed (application closing)

    def _on_done(self, path: str, image) -> None:
        photo = self._pending.pop(path, None)
        if photo is None:
            return
        if not photo.thumbnail_loaded:
            photo.set_thumbnail(image if isinstance(image, QImage) else None)
        self.loaded.emit(photo)

    def forget(self, photo: PhotoItem) -> None:
        """Drop interest in a photo (e.g. it was removed from the list)."""
        if self._pending.get(photo.path) is photo:
            del self._pending[photo.path]

    def cancel_all(self) -> None:
        """Forget every pending load (queued ones are dropped)."""
        self._pool.clear()
        self._pending.clear()

    def shutdown(self) -> None:
        """Cancel queued loads and wait for running ones (call before closing)."""
        self._pool.clear()
        self._pool.waitForDone()
        self._pending.clear()
