"""Application dialogs"""

from typing import Callable, List, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
)

from ..i18n import tr
from ..models import PhotoItem
from . import icons
from .styles import Colors, Styles, qcolor


class ImageViewerDialog(QDialog):
    """Modal showing a photo large, with previous/next and rotate"""

    RESIZE_MARGIN = 15
    MIN_WIDTH = 420
    MIN_HEIGHT = 320
    CHROME_W = 64    # horizontal space around the image
    CHROME_H = 150   # header + footer + margins

    def __init__(self, photos: List[PhotoItem], index: int, parent=None,
                 on_rotate: Optional[Callable[[PhotoItem], None]] = None):
        super().__init__(parent)
        self.photos = photos
        self.index = index
        self.on_rotate = on_rotate
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setStyleSheet(Styles.viewer())

        self._resizing = False
        self._resize_edge = None
        self._drag_pos = None
        self._hover_edge = None

        # Max size = 90% of the screen the main window is on
        screen = (parent.screen() if parent is not None else None) or QGuiApplication.primaryScreen()
        self._screen_rect = screen.availableGeometry()
        self.max_w = int(self._screen_rect.width() * 0.9)
        self.max_h = int(self._screen_rect.height() * 0.9)

        self._setup_ui()
        self._show_photo(first=True)

    @property
    def photo(self) -> PhotoItem:
        return self.photos[self.index]

    def _setup_ui(self) -> None:
        outer = QVBoxLayout(self)
        m = self.RESIZE_MARGIN
        outer.setContentsMargins(m, m, m, m)

        frame = QFrame()
        frame.setObjectName("viewerFrame")
        frame.setMouseTracking(True)
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 140))
        frame.setGraphicsEffect(shadow)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("viewerTitle")
        header.addWidget(self.title, 1)
        self.position = QLabel()
        self.position.setObjectName("viewerInfo")
        header.addWidget(self.position)
        close_x = QPushButton("×")
        close_x.setObjectName("closeX")
        close_x.setCursor(Qt.CursorShape.PointingHandCursor)
        close_x.setAccessibleName(tr("close"))
        close_x.clicked.connect(self.close)
        header.addWidget(close_x)
        layout.addLayout(header)

        img_frame = QFrame()
        img_frame.setObjectName("viewerImage")
        img_layout = QVBoxLayout(img_frame)
        img_layout.setContentsMargins(12, 12, 12, 12)
        self.img_label = QLabel()
        self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_layout.addWidget(self.img_label)
        layout.addWidget(img_frame, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.prev_btn = self._icon_button("chevron_left", "←")
        self.prev_btn.clicked.connect(lambda: self._step(-1))
        footer.addWidget(self.prev_btn)
        self.next_btn = self._icon_button("chevron_right", "→")
        self.next_btn.clicked.connect(lambda: self._step(1))
        footer.addWidget(self.next_btn)
        info = QLabel(tr("press_esc"))
        info.setObjectName("viewerInfo")
        footer.addWidget(info, 1)
        rotate = QPushButton(tr("rotate"))
        rotate.setIcon(icons.icon("rotate", Colors.TEXT, 16))
        rotate.setCursor(Qt.CursorShape.PointingHandCursor)
        rotate.clicked.connect(self._rotate)
        footer.addWidget(rotate)
        close = QPushButton(tr("close"))
        close.setObjectName("primary")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.close)
        footer.addWidget(close)
        layout.addLayout(footer)

        outer.addWidget(frame)

    def _icon_button(self, name: str, label: str) -> QPushButton:
        btn = QPushButton()
        btn.setIcon(icons.icon(name, Colors.TEXT, 18))
        btn.setIconSize(QSize(18, 18))
        btn.setFixedWidth(44)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setAccessibleName(label)
        return btn

    # --- content ------------------------------------------------------------

    def _available(self, width: int, height: int):
        extra = self.RESIZE_MARGIN * 2
        return width - self.CHROME_W - extra, height - self.CHROME_H - extra

    def _show_photo(self, first: bool = False) -> None:
        self.title.setText(self.photo.filename)
        self.setWindowTitle(self.photo.filename)
        self.position.setText(f"{self.index + 1} / {len(self.photos)}")
        self.prev_btn.setEnabled(self.index > 0)
        self.next_btn.setEnabled(self.index < len(self.photos) - 1)

        if first:
            avail_w, avail_h = self._available(self.max_w, self.max_h)
        else:
            avail_w, avail_h = self._available(self.width(), self.height())
        dpr = self.devicePixelRatioF()
        pixmap = self.photo.get_full_image(int(max(1, avail_w) * dpr), int(max(1, avail_h) * dpr))
        if pixmap:
            pixmap.setDevicePixelRatio(dpr)
            self.img_label.setObjectName("")
            self.img_label.setPixmap(pixmap)
            if first:
                extra = self.RESIZE_MARGIN * 2
                w = max(self.MIN_WIDTH, min(int(pixmap.width() / dpr) + self.CHROME_W + extra, self.max_w))
                h = max(self.MIN_HEIGHT, min(int(pixmap.height() / dpr) + self.CHROME_H + extra, self.max_h))
                self.resize(w, h)
                center = self._screen_rect.center()
                self.move(center.x() - w // 2, center.y() - h // 2)
        else:
            self.img_label.setObjectName("viewerError")
            self.img_label.setText(tr("loading_error"))
            self.img_label.style().unpolish(self.img_label)
            self.img_label.style().polish(self.img_label)
            if first:
                self.resize(self.MIN_WIDTH + 80, self.MIN_HEIGHT + 40)

    def _step(self, delta: int) -> None:
        new = self.index + delta
        if 0 <= new < len(self.photos):
            self.index = new
            self._show_photo()

    def _rotate(self) -> None:
        self.photo.rotate()
        if self.on_rotate:
            self.on_rotate(self.photo)
        self._show_photo()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.close()
        elif key == Qt.Key.Key_Left:
            self._step(-1)
        elif key == Qt.Key.Key_Right:
            self._step(1)
        elif key == Qt.Key.Key_R:
            self._rotate()
        else:
            super().keyPressEvent(event)

    # --- frameless move / resize -------------------------------------------

    def _get_resize_edge(self, pos: QPoint) -> Optional[str]:
        rect, m = self.rect(), self.RESIZE_MARGIN
        left, right = pos.x() < m, pos.x() > rect.width() - m
        top, bottom = pos.y() < m, pos.y() > rect.height() - m
        vert = "top" if top else "bottom" if bottom else ""
        horiz = "left" if left else "right" if right else ""
        if vert and horiz:
            return f"{vert}-{horiz}"
        return vert or horiz or None

    def _update_cursor(self, edge: Optional[str]) -> None:
        cursors = {
            "left": Qt.CursorShape.SizeHorCursor, "right": Qt.CursorShape.SizeHorCursor,
            "top": Qt.CursorShape.SizeVerCursor, "bottom": Qt.CursorShape.SizeVerCursor,
            "top-left": Qt.CursorShape.SizeFDiagCursor, "bottom-right": Qt.CursorShape.SizeFDiagCursor,
            "top-right": Qt.CursorShape.SizeBDiagCursor, "bottom-left": Qt.CursorShape.SizeBDiagCursor,
        }
        if self._hover_edge != edge:
            self._hover_edge = edge
            self.update()
        self.setCursor(cursors.get(edge, Qt.CursorShape.ArrowCursor))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._hover_edge:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(qcolor(Colors.PRIMARY, 140), 3))
        r, m = self.rect(), self.RESIZE_MARGIN + 16
        edge = self._hover_edge
        if "left" in edge:
            painter.drawLine(2, m, 2, r.height() - m)
        if "right" in edge:
            painter.drawLine(r.width() - 2, m, r.width() - 2, r.height() - m)
        if "top" in edge:
            painter.drawLine(m, 2, r.width() - m, 2)
        if "bottom" in edge:
            painter.drawLine(m, r.height() - 2, r.width() - m, r.height() - 2)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._get_resize_edge(event.position().toPoint())
            if edge:
                self._resizing = True
                self._resize_edge = edge
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geometry = self.geometry()
            else:
                self._resizing = False
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._resizing and event.buttons() == Qt.MouseButton.LeftButton:
            self._do_resize(event.globalPosition().toPoint())
        elif event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        else:
            self._update_cursor(self._get_resize_edge(event.position().toPoint()))
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._resizing:
            self._resizing = False
            self._resize_edge = None
            self._show_photo()  # reload at the new size
        self._drag_pos = None
        event.accept()

    def leaveEvent(self, event) -> None:
        self._update_cursor(None)
        super().leaveEvent(event)

    def _do_resize(self, global_pos: QPoint) -> None:
        diff = global_pos - self._resize_start_pos
        geo = QRect(self._resize_start_geometry)
        edge = self._resize_edge
        if "right" in edge:
            geo.setWidth(min(max(self.MIN_WIDTH, geo.width() + diff.x()), self.max_w))
        if "left" in edge:
            new_w = min(max(self.MIN_WIDTH, geo.width() - diff.x()), self.max_w)
            geo.setLeft(geo.right() - new_w + 1)
        if "bottom" in edge:
            geo.setHeight(min(max(self.MIN_HEIGHT, geo.height() + diff.y()), self.max_h))
        if "top" in edge:
            new_h = min(max(self.MIN_HEIGHT, geo.height() - diff.y()), self.max_h)
            geo.setTop(geo.bottom() - new_h + 1)
        self.setGeometry(geo)
