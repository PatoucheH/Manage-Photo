"""Custom widgets for the application"""

import time
from typing import Callable, List, Optional

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QPolygon
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QHBoxLayout, QLabel, QPushButton, QRubberBand, QScrollArea,
    QWidget
)

from ..i18n import tr
from ..models import PhotoItem
from . import icons
from .styles import SYSTEM_FONT, Colors, qcolor


def is_alive(obj) -> bool:
    """False once the underlying C++ object has been deleted."""
    return obj is not None and shiboken6.isValid(obj)


def ui_font(size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(SYSTEM_FONT)
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


class SelectionManager(QObject):
    """Tracks which photo indices are currently selected."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._selected = set()

    def selected(self):
        return sorted(self._selected)

    def count(self):
        return len(self._selected)

    def is_selected(self, index: int) -> bool:
        return index in self._selected

    def clear(self):
        if self._selected:
            self._selected.clear()
            self.changed.emit()

    def set_selection(self, indices):
        new = set(indices)
        if new != self._selected:
            self._selected = new
            self.changed.emit()

    def toggle(self, index: int):
        if index in self._selected:
            self._selected.discard(index)
        else:
            self._selected.add(index)
        self.changed.emit()


class ScrollZoneIndicator(QWidget):
    """Visual indicator for scroll zones while moving photos"""

    def __init__(self, direction: str, parent=None):
        super().__init__(parent)
        self.direction = direction  # "up" or "down"
        self.active = False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def set_active(self, active: bool):
        if self.active != active:
            self.active = active
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        strong = qcolor(Colors.PRIMARY, 150 if self.active else 70)
        clear = qcolor(Colors.PRIMARY, 0)
        gradient = QLinearGradient(0, 0, 0, rect.height())
        gradient.setColorAt(0, strong if self.direction == "up" else clear)
        gradient.setColorAt(1, clear if self.direction == "up" else strong)
        painter.fillRect(rect, gradient)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 200 if self.active else 120))
        cx, s = rect.width() // 2, 12
        if self.direction == "up":
            cy = rect.height() // 3
            points = [QPoint(cx, cy - s), QPoint(cx - s, cy + s // 2), QPoint(cx + s, cy + s // 2)]
        else:
            cy = rect.height() * 2 // 3
            points = [QPoint(cx, cy + s), QPoint(cx - s, cy - s // 2), QPoint(cx + s, cy - s // 2)]
        painter.drawPolygon(QPolygon(points))
        painter.end()


class AutoScrollArea(QScrollArea):
    """Scroll area that scrolls by itself when the pointer nears its top or
    bottom edge while photos are being moved or a selection rectangle drawn.
    The mouse wheel keeps working meanwhile."""

    EDGE = 80  # px from the edge where auto-scroll starts

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._speed = 0
        self._indicators = False
        self._top = ScrollZoneIndicator("up", self)
        self._bottom = ScrollZoneIndicator("down", self)

    def begin_auto_scroll(self, indicators: bool = False) -> None:
        self._indicators = indicators
        if indicators:
            self._place_indicators()
            for ind in (self._top, self._bottom):
                ind.show()
                ind.raise_()
        self._timer.start()

    def track(self, global_pos: QPoint) -> None:
        """Set the auto-scroll speed from the pointer position."""
        y = self.viewport().mapFromGlobal(global_pos).y()
        h = self.viewport().height()
        if y < self.EDGE:
            self._speed = -max(3, min(40, (self.EDGE - y) // 2))
        elif y > h - self.EDGE:
            self._speed = max(3, min(40, (y - (h - self.EDGE)) // 2))
        else:
            self._speed = 0
        self._top.set_active(self._speed < 0)
        self._bottom.set_active(self._speed > 0)

    def end_auto_scroll(self) -> None:
        self._timer.stop()
        self._speed = 0
        for ind in (self._top, self._bottom):
            ind.set_active(False)
            ind.hide()

    def _tick(self) -> None:
        if self._speed:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() + self._speed)

    def _place_indicators(self) -> None:
        vp = self.viewport().geometry()
        self._top.setGeometry(vp.x(), vp.y(), vp.width(), self.EDGE)
        self._bottom.setGeometry(vp.x(), vp.bottom() - self.EDGE + 1, vp.width(), self.EDGE)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_indicators()


class LoadMoreButton(QPushButton):
    """Button that also fires when moved photos are held over it"""

    load_triggered = Signal()

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("loadMore")
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self._fire)
        self._hovered = False

    def set_drag_hover(self, value: bool) -> None:
        if value == self._hovered:
            return
        self._hovered = value
        self.setProperty("dragHover", value)
        self.style().unpolish(self)
        self.style().polish(self)
        if value:
            self._timer.start()
        else:
            self._timer.stop()

    def _fire(self) -> None:
        self.set_drag_hover(False)
        self.load_triggered.emit()


class LayoutButton(QAbstractButton):
    """Photos-per-page choice drawn as a miniature page grid"""

    def __init__(self, count: int, cols: int, rows: int, parent=None):
        super().__init__(parent)
        self.count, self.cols, self.rows = count, cols, rows
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(76)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(f"{count} photos ({cols}×{rows})")
        self.setAccessibleName(f"{count} photos ({cols}×{rows})")

    def sizeHint(self):
        return QSize(80, 76)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        c = Colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(qcolor(c.PRIMARY_SOFT if on else c.CONTROL))
        border = c.PRIMARY if on or self.hasFocus() else (c.TEXT_MUTED if self.underMouse() else c.BORDER_STRONG)
        p.setPen(QPen(qcolor(border), 2 if on else 1))
        p.drawRoundedRect(r, 10, 10)

        cell_h = 7 if self.rows == 3 else 10
        cell_w, gap = 9, 2
        grid_w = self.cols * cell_w + (self.cols - 1) * gap
        grid_h = self.rows * cell_h + (self.rows - 1) * gap
        x0 = (self.width() - grid_w) / 2
        y0 = self.height() / 2 - grid_h - 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(c.PRIMARY if on else c.TEXT_MUTED))
        for i in range(self.count):
            cx = x0 + (i % self.cols) * (cell_w + gap)
            cy = y0 + (i // self.cols) * (cell_h + gap)
            p.drawRoundedRect(QRectF(cx, cy, cell_w, cell_h), 2, 2)

        p.setPen(qcolor(c.TEXT))
        p.setFont(ui_font(12, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, self.height() / 2 + 6, self.width(), 18),
                   Qt.AlignmentFlag.AlignCenter, f"{self.count} · {self.cols}×{self.rows}")
        p.end()


class PageHeader(QWidget):
    """'PAGE 2 ————' separator between groups of photos in the grid"""

    def __init__(self, number: int, parent=None):
        super().__init__(parent)
        self.number = number
        self.setFixedHeight(24)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event):
        p = QPainter(self)
        font = ui_font(12, QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        p.setFont(font)
        text = tr("page_label", n=self.number).upper()
        p.setPen(qcolor(Colors.TEXT_MUTED))
        tw = QFontMetrics(font).horizontalAdvance(text)
        p.drawText(QRect(0, 0, tw + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, text)
        p.fillRect(QRect(tw + 14, self.height() // 2, self.width() - tw - 14, 1), qcolor(Colors.BORDER))
        p.end()


class CardActions(QWidget):
    """View / rotate / remove buttons shown over the hovered card.

    One instance is shared by every card and moved onto the card under the
    mouse, so cards themselves have no child widgets at all.
    """

    def __init__(self):
        super().__init__()
        self.card = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self._buttons = []
        for name, tip, action in (("eye", "view", "_show_full_image"),
                                  ("rotate", "rotate", "_rotate"),
                                  ("trash", "delete", "_delete")):
            btn = QPushButton(self)
            btn.setObjectName("cardAction")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(16, 16))
            btn.clicked.connect(lambda _=False, a=action: self._run(a))
            btn.setProperty("tip", tip)
            row.addWidget(btn, 1)
            self._buttons.append((btn, name))
        self.hide()
        self.retranslate()
        self.refresh_theme()

    def _run(self, action: str) -> None:
        card = self.card
        if is_alive(card):
            getattr(card, action)()

    def retranslate(self) -> None:
        for btn, _ in self._buttons:
            text = tr(btn.property("tip"))
            btn.setToolTip(text)
            btn.setAccessibleName(text)

    def refresh_theme(self) -> None:
        for btn, name in self._buttons:
            btn.setIcon(icons.icon(name, "#FF9A90" if name == "trash" else "#FFFFFF", 16))

    def attach(self, card: "PhotoCard") -> None:
        self.card = card
        self.setParent(card)
        self.setGeometry(8, card.TILE_H - 8 - 32, card.width() - 16, 32)
        self.show()
        self.raise_()

    def detach(self, card: Optional["PhotoCard"] = None) -> None:
        """Take the buttons off `card` (any card if None), e.g. before it is deleted."""
        if card is None or self.card is card:
            self.hide()
            self.setParent(None)
            self.card = None


class PhotoMover(QObject):
    """Moves photos inside the grid by dragging them with the mouse.

    Unlike a system drag & drop (QDrag), the application keeps receiving
    every event meanwhile: the mouse wheel scrolls the grid, the grid also
    scrolls by itself near its edges, and Esc cancels.
    """

    def __init__(self, window: QWidget, scroll_area: AutoScrollArea, load_more: LoadMoreButton,
                 on_move: Callable[[List[int], int], None]):
        super().__init__(window)
        self.window = window
        self.scroll_area = scroll_area
        self.load_more = load_more
        self.on_move = on_move
        self.sources: List[int] = []
        self._source_cards: List["PhotoCard"] = []
        self._target: Optional["PhotoCard"] = None
        self._ghost = QLabel(window)
        self._ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._ghost.hide()
        scroll_area.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    @property
    def active(self) -> bool:
        return bool(self.sources)

    def start(self, cards: List["PhotoCard"], pixmap: QPixmap, global_pos: QPoint) -> None:
        self._source_cards = cards
        self.sources = [c.index for c in cards]
        for card in cards:
            card.set_drag_state("drag")
        self._ghost.setPixmap(pixmap)
        self._ghost.adjustSize()
        self._ghost.show()
        self._ghost.raise_()
        self.scroll_area.begin_auto_scroll(indicators=True)
        QApplication.instance().installEventFilter(self)
        self.move_to(global_pos)

    def move_to(self, global_pos: QPoint) -> None:
        if not self.active:
            return
        self._ghost.move(self.window.mapFromGlobal(global_pos) + QPoint(14, 14))
        self.scroll_area.track(global_pos)
        self._update_target(global_pos)

    def _on_scrolled(self) -> None:
        if self.active:
            self._update_target(QCursor.pos())

    def _update_target(self, global_pos: QPoint) -> None:
        widget = QApplication.widgetAt(global_pos)
        card = None
        over_load_more = False
        while widget is not None:
            if isinstance(widget, PhotoCard):
                card = widget
                break
            if widget is self.load_more:
                over_load_more = True
                break
            widget = widget.parentWidget()
        if card is not None and card.index in self.sources:
            card = None
        if card is not self._target:
            if is_alive(self._target):
                self._target.set_drag_state("")
            self._target = card
            if card is not None:
                card.set_drag_state("drop")
        self.load_more.set_drag_hover(over_load_more and self.load_more.isVisible())

    def finish(self) -> None:
        """Drop on the card under the pointer (if any)."""
        target = self._target
        sources = list(self.sources)
        self._cleanup()
        if is_alive(target) and sources:
            self.on_move(sources, target.index)

    def cancel(self) -> None:
        self._cleanup()

    def _cleanup(self) -> None:
        QApplication.instance().removeEventFilter(self)
        self.scroll_area.end_auto_scroll()
        self.load_more.set_drag_hover(False)
        self._ghost.hide()
        for card in self._source_cards + [self._target]:
            if is_alive(card):
                card.set_drag_state("")
        self._source_cards, self._target, self.sources = [], None, []

    def eventFilter(self, obj, event) -> bool:
        # While moving: Esc cancels, every other key is ignored (Delete, R...
        # would change the photo list under the move)
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self.cancel()
            event.accept()
            return True
        return False


class SelectableContainer(QWidget):
    """Grid background: drawing a rectangle selects every card it touches.

    The grid scrolls by itself when the rectangle reaches its top or bottom,
    and with the mouse wheel.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rubber = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self._origin = None
        self._base_selection = set()
        self.cards_provider = None  # callable -> list[PhotoCard]
        self.selection = None       # SelectionManager
        self.scroll_area: Optional[AutoScrollArea] = None

    def attach_scroll_area(self, area: AutoScrollArea) -> None:
        self.scroll_area = area
        area.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    def _card_under(self, widget):
        while widget is not None and widget is not self:
            if isinstance(widget, PhotoCard):
                return widget
            widget = widget.parentWidget()
        return None

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if (event.button() == Qt.MouseButton.LeftButton and self.selection is not None
                and self._card_under(self.childAt(pos)) is None):
            self._origin = pos
            self._rubber.setGeometry(QRect(self._origin, QSize()))
            self._rubber.show()
            if event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                self._base_selection = set(self.selection.selected())
            else:
                self._base_selection = set()
                self.selection.clear()
            if self.scroll_area is not None:
                self.scroll_area.begin_auto_scroll()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            if self.scroll_area is not None:
                self.scroll_area.track(event.globalPosition().toPoint())
            self._update_rubber(event.position().toPoint())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._origin is not None:
            self._rubber.hide()
            self._origin = None
            if self.scroll_area is not None:
                self.scroll_area.end_auto_scroll()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _on_scrolled(self) -> None:
        # The content moved under a still pointer: stretch the rectangle with it
        if self._origin is not None:
            self._update_rubber(self.mapFromGlobal(QCursor.pos()))

    def _update_rubber(self, pos: QPoint) -> None:
        rect = QRect(self._origin, pos).normalized()
        self._rubber.setGeometry(rect)
        if not self.cards_provider or self.selection is None:
            return
        hit = set(self._base_selection)
        for card in self.cards_provider():
            if not is_alive(card) or not card.isVisible():
                continue
            if rect.intersects(QRect(card.mapTo(self, QPoint(0, 0)), card.size())):
                hit.add(card.index)
        self.selection.set_selection(hit)


class PhotoCard(QWidget):
    """Photo tile: thumbnail, file name, selection badge.

    Painted by hand, with no style sheet and no child widgets (the hover
    buttons are one shared CardActions), so hundreds of cards stay cheap to
    create, restyle and repaint.

    Mouse: a click selects / deselects the photo (no Ctrl needed; Shift+click
    selects a range). Dragging a selected photo moves the whole selection;
    dragging an unselected photo moves that photo alone.
    """

    actions: Optional[CardActions] = None  # shared, set by the main window
    mover: Optional[PhotoMover] = None     # shared, set by the main window
    cards_provider: Optional[Callable[[], List["PhotoCard"]]] = None

    MIN_WIDTH = 168  # cards widen to fill the row
    TILE_H = 150
    HEIGHT = TILE_H + 28

    def __init__(
        self,
        photo: PhotoItem,
        index: int,
        on_delete: Callable[[int], None],
        on_rotate: Callable[[int], None],
        on_move: Optional[Callable[[List[int], int], None]] = None,
        selection: Optional[SelectionManager] = None,
        on_view: Optional[Callable[[int], None]] = None,
    ):
        super().__init__()
        self.photo = photo
        self.index = index
        self.on_delete = on_delete
        self.on_rotate = on_rotate
        self.on_move = on_move
        self.on_view = on_view
        self.selection = selection
        self._selected = False
        self._hover = False
        self._state = ""  # "", "drop", "drag"
        self._press_pos = None
        self._dragging = False
        self._handled_on_press = False
        self._last_toggle = 0.0       # time of the last click toggle
        self._selected_before = False  # selection state before a click sequence
        self._scaled = None  # (key, QPixmap) cache of the drawn thumbnail

        self.setFixedSize(self.MIN_WIDTH, self.HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(photo.filename)

    # --- appearance ---------------------------------------------------------

    def set_card_width(self, width: int) -> None:
        if width != self.width():
            self.setFixedSize(width, self.HEIGHT)
            self._scaled = None
            if self.actions is not None and self.actions.card is self:
                self.actions.attach(self)

    def refresh_theme(self) -> None:
        self.update()

    def refresh_image(self) -> None:
        self._scaled = None
        self.update()

    def set_selected(self, value: bool) -> None:
        if self._selected != value:
            self._selected = value
            self.update()

    def set_drag_state(self, state: str) -> None:
        if self._state != state:
            self._state = state
            self.update()

    def _thumb_pixmap(self, box: QRect) -> Optional[QPixmap]:
        source = self.photo.get_pixmap() if self.photo.thumbnail_loaded else None
        if source is None:
            return None
        dpr = self.devicePixelRatioF()
        key = (source.cacheKey(), box.width(), box.height(), dpr)
        if self._scaled is None or self._scaled[0] != key:
            scaled = source.scaled(
                int(box.width() * dpr), int(box.height() * dpr),
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            scaled.setDevicePixelRatio(dpr)
            self._scaled = (key, scaled)
        return self._scaled[1]

    def paintEvent(self, event) -> None:
        c = Colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        tile = QRectF(1, 1, self.width() - 2, self.TILE_H - 2)
        if self._state == "drag":
            p.setOpacity(0.45)

        # Tile + border
        if self._state == "drop":
            pen = QPen(qcolor(c.SUCCESS), 3)
        elif self._state == "drag":
            pen = QPen(qcolor(c.PRIMARY), 2, Qt.PenStyle.DashLine)
        elif self._selected:
            pen = QPen(qcolor(c.PRIMARY), 2)
        elif self._hover:
            pen = QPen(qcolor(c.TEXT_MUTED), 1)
        else:
            pen = QPen(qcolor(c.BORDER), 1)
        p.setPen(pen)
        p.setBrush(qcolor(c.SURFACE))
        p.drawRoundedRect(tile, 12, 12)

        # Thumbnail
        box = QRect(10, 10, self.width() - 20, self.TILE_H - 20)
        if self.photo.thumbnail_loaded and self.photo.get_pixmap() is None:
            p.setPen(qcolor(c.DANGER))
            p.setFont(ui_font(13))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, tr("error"))
        else:
            pix = self._thumb_pixmap(box)
            if pix is not None:
                w = pix.width() / pix.devicePixelRatio()
                h = pix.height() / pix.devicePixelRatio()
                target = QRectF(box.x() + (box.width() - w) / 2, box.y() + (box.height() - h) / 2, w, h)
                clip = QPainterPath()
                clip.addRoundedRect(target, 4, 4)
                p.save()
                p.setClipPath(clip)
                p.drawPixmap(target, pix, QRectF(pix.rect()))
                p.restore()

        # Drop marker: the moved photos will be inserted before this one
        if self._state == "drop":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(c.SUCCESS))
            p.drawRoundedRect(QRectF(-1, 6, 4, self.TILE_H - 12), 2, 2)

        # Selection badge
        if self._selected:
            badge = QRectF(self.width() - 32, 10, 22, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(c.PRIMARY))
            p.drawEllipse(badge)
            p.drawPixmap(badge.adjusted(5, 5, -5, -5).toRect(), icons.pixmap("check", "#FFFFFF", 12, 3.5))

        # File name
        font = ui_font(12)
        p.setFont(font)
        p.setPen(qcolor(c.TEXT_MUTED))
        name = QFontMetrics(font).elidedText(self.photo.filename, Qt.TextElideMode.ElideMiddle, self.width() - 4)
        p.drawText(QRect(2, self.TILE_H + 6, self.width() - 4, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.end()

    # --- actions ------------------------------------------------------------

    def _show_full_image(self) -> None:
        if self.on_view:
            self.on_view(self.index)

    def _rotate(self) -> None:
        self.photo.rotate()
        self.refresh_image()
        self.on_rotate(self.index)

    def _delete(self) -> None:
        self.on_delete(self.index)

    # --- events -------------------------------------------------------------

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover = True
        if self.actions is not None and not (self.mover is not None and self.mover.active):
            self.actions.attach(self)
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover = False
        if self.actions is not None:
            self.actions.detach(self)
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # The clicks of the double-click toggled the selection: undo them
            if self.selection is not None and self.selection.is_selected(self.index) != self._selected_before:
                self.selection.toggle(self.index)
            self._press_pos = None
            self._show_full_image()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._press_pos = event.position().toPoint()
        self._dragging = False
        self._handled_on_press = False
        if self.selection is not None and event.modifiers() & Qt.KeyboardModifier.ShiftModifier \
                and self.selection.count():
            # Shift+click: select the range from the first selected photo
            anchor = self.selection.selected()[0]
            lo, hi = sorted((anchor, self.index))
            self.selection.set_selection(set(self.selection.selected()) | set(range(lo, hi + 1)))
            self._handled_on_press = True
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if not (event.buttons() & Qt.MouseButton.LeftButton) or self._press_pos is None:
            return
        gpos = event.globalPosition().toPoint()
        if self._dragging:
            self.mover.move_to(gpos)
            return
        if (event.position().toPoint() - self._press_pos).manhattanLength() < QApplication.startDragDistance():
            return
        if self.mover is None or self.on_move is None:
            return
        self._dragging = True
        if self.actions is not None:
            self.actions.detach(self)
        cards = [self]
        if self.selection is not None and self.selection.is_selected(self.index) and self.cards_provider:
            cards = [c for c in self.cards_provider() if self.selection.is_selected(c.index)]
        self.mover.start(cards, self._ghost_pixmap(len(cards)), gpos)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._dragging:
            self._dragging = False
            self._press_pos = None
            self.mover.finish()
            return
        if self._press_pos is not None and not self._handled_on_press and self.selection is not None:
            # A plain click (no drag) adds or removes the photo from the selection
            now = time.monotonic()
            if now - self._last_toggle > QApplication.doubleClickInterval() / 1000:
                self._selected_before = self.selection.is_selected(self.index)
            self._last_toggle = now
            self.selection.toggle(self.index)
        self._press_pos = None

    def _ghost_pixmap(self, count: int) -> QPixmap:
        """Small picture of the card following the pointer (with a count badge)."""
        grab = self.grab(QRect(0, 0, self.width(), self.TILE_H))
        thumb = grab.scaled(
            int(110 * grab.devicePixelRatio()), int(100 * grab.devicePixelRatio()),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        thumb.setDevicePixelRatio(grab.devicePixelRatio())
        if count <= 1:
            return thumb
        dpr = thumb.devicePixelRatio()
        w, h = thumb.width() / dpr, thumb.height() / dpr
        result = QPixmap(int((w + 10) * dpr), int((h + 10) * dpr))
        result.setDevicePixelRatio(dpr)
        result.fill(Qt.GlobalColor.transparent)
        p = QPainter(result)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(0.5)
        p.drawPixmap(QPoint(8, 8), thumb)  # a second card behind: "several photos"
        p.setOpacity(1.0)
        p.drawPixmap(QPoint(0, 0), thumb)
        d = 26
        rect = QRect(int(w) - d + 6, 0, d, d)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(Colors.PRIMARY))
        p.drawEllipse(rect)
        p.setPen(QColor("white"))
        p.setFont(ui_font(13, QFont.Weight.Bold))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(count))
        p.end()
        return result
