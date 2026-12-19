"""Main application window"""

import math
import os
from typing import Dict, Iterable, List

from PySide6.QtCore import QByteArray, QEvent, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QProgressDialog, QPushButton, QScrollArea, QVBoxLayout, QWidget
)

from ..config import FILE_DIALOG_FILTER, SUPPORTED_FORMATS, WordExportConfig
from ..export import WordExporter
from ..i18n import Language, Translations, tr
from ..models import PhotoItem
from . import icons
from .dialogs import ImageViewerDialog
from .styles import DARK, LIGHT, Colors, Styles, palette, qcolor, set_theme
from .thumbnails import ThumbnailLoader
from .widgets import (
    AutoScrollArea, CardActions, LayoutButton, LoadMoreButton, PageHeader, PhotoCard, PhotoMover,
    SelectableContainer, SelectionManager
)

# Number of photos to show at a time (more with "Load more")
PHOTOS_BATCH_SIZE = 60

SIZE_KEYS = ('half', 'three_quarter', 'full')


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def scan_folder(folder: str) -> List[str]:
    """Supported images directly inside a folder, sorted by name."""
    try:
        with os.scandir(folder) as entries:
            files = [
                e.path for e in entries
                if e.name.lower().endswith(SUPPORTED_FORMATS) and not e.name.startswith('.')
                and e.is_file()
            ]
    except OSError:
        return []
    return sorted(files, key=lambda p: os.path.basename(p).lower())


class PhotoManagerApp(QMainWindow):
    """Main application"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Photo Manager")
        self.setMinimumSize(960, 640)
        self.setAcceptDrops(True)

        self.settings = QSettings("PhotoManager", "PhotoManager")
        lang = self.settings.value("language", "fr")
        Translations.set_language(Language.ENGLISH if lang == "en" else Language.FRENCH)
        set_theme(self.settings.value("theme", DARK))

        self.photos: List[PhotoItem] = []
        self._cards: List[PhotoCard] = []
        self._card_by_photo: Dict[int, PhotoCard] = {}  # id(photo) -> card (cards are reused)
        self._page_headers: List[PageHeader] = []
        self._photos_displayed = 0
        self._grid_cols = (0, 0)
        self.export_thread = None

        self._selection = SelectionManager()
        self._selection.changed.connect(self._on_selection_changed)

        self._thumbs = ThumbnailLoader(self)
        self._thumbs.loaded.connect(self._on_thumbnail_loaded)

        self._relayout_timer = QTimer(self)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.setInterval(60)
        self._relayout_timer.timeout.connect(self._relayout_if_needed)

        Translations.add_listener(self._on_language_changed)

        PhotoCard.actions = self._card_actions = CardActions()
        self._setup_ui()
        self._setup_shortcuts()
        self._apply_theme()
        self._on_language_changed()
        self._restore_geometry()
        self._update_view()

    # ------------------------------------------------------------------ UI

    def _setup_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._setup_sidebar(root)
        self._setup_content(root)

    @staticmethod
    def _section_label() -> QLabel:
        label = QLabel()
        label.setObjectName("sectionLabel")
        return label

    def _setup_sidebar(self, parent: QHBoxLayout) -> None:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(300)
        outer = QVBoxLayout(sidebar)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        inner = QWidget()
        inner.setObjectName("sidebarInner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 24, 20, 12)
        lay.setSpacing(24)

        # Logo row
        top = QHBoxLayout()
        top.setSpacing(12)
        self.logo = QLabel()
        self.logo.setFixedSize(36, 36)
        top.addWidget(self.logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title_label = QLabel()
        self.title_label.setObjectName("appTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("appSubtitle")
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        top.addLayout(titles, 1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("iconBtn")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        top.addWidget(self.theme_btn)
        lay.addLayout(top)

        # Add photos
        add = QVBoxLayout()
        add.setSpacing(10)
        self.add_section_label = self._section_label()
        add.addWidget(self.add_section_label)
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        dz = QVBoxLayout(self.drop_zone)
        dz.setContentsMargins(14, 14, 14, 14)
        dz.setSpacing(12)
        self.drop_hint = QLabel()
        self.drop_hint.setObjectName("hint")
        self.drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_hint.setWordWrap(True)
        dz.addWidget(self.drop_hint)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.folder_btn = QPushButton()
        self.folder_btn.setObjectName("primary")
        self.folder_btn.setMinimumHeight(44)
        self.folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_btn.clicked.connect(self._add_folder)
        self.files_btn = QPushButton()
        self.files_btn.setMinimumHeight(44)
        self.files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.files_btn.clicked.connect(self._add_files)
        btns.addWidget(self.folder_btn)
        btns.addWidget(self.files_btn)
        dz.addLayout(btns)
        add.addWidget(self.drop_zone)
        lay.addLayout(add)

        # Photos per page
        ppp = QVBoxLayout()
        ppp.setSpacing(10)
        self.ppp_section_label = self._section_label()
        ppp.addWidget(self.ppp_section_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.ppp_group = QButtonGroup(self)
        try:
            saved_ppp = int(self.settings.value("photos_per_page", 6))
        except (TypeError, ValueError):
            saved_ppp = 6
        for count, (cols, rows) in WordExportConfig.LAYOUTS.items():
            btn = LayoutButton(count, cols, rows)
            btn.setChecked(count == saved_ppp)
            self.ppp_group.addButton(btn, count)
            row.addWidget(btn)
        if self.ppp_group.checkedId() == -1:
            self.ppp_group.button(6).setChecked(True)
        self.ppp_group.idToggled.connect(self._on_ppp_changed)
        ppp.addLayout(row)
        lay.addLayout(ppp)

        # Image size
        size = QVBoxLayout()
        size.setSpacing(10)
        self.size_section_label = self._section_label()
        size.addWidget(self.size_section_label)
        seg = QFrame()
        seg.setObjectName("segmentGroup")
        seg_l = QHBoxLayout(seg)
        seg_l.setContentsMargins(4, 4, 4, 4)
        seg_l.setSpacing(2)
        self.size_group = QButtonGroup(self)
        saved_size = self.settings.value("image_size", "full")
        self.size_buttons = {}
        for i, key in enumerate(SIZE_KEYS):
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(key == saved_size)
            self.size_group.addButton(btn, i)
            seg_l.addWidget(btn, 1)
            self.size_buttons[key] = btn
        if self.size_group.checkedId() == -1:
            self.size_buttons['full'].setChecked(True)
        self.size_group.idToggled.connect(self._on_size_changed)
        size.addWidget(seg)
        lay.addLayout(size)
        lay.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        # Pinned footer: summary, export, clear + language
        footer = QWidget()
        footer.setObjectName("sidebarFooter")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(20, 8, 20, 18)
        fl.setSpacing(10)
        summary = QHBoxLayout()
        self.summary_photos = QLabel()
        self.summary_photos.setObjectName("summary")
        self.summary_pages = QLabel()
        self.summary_pages.setObjectName("summary")
        summary.addWidget(self.summary_photos)
        summary.addStretch(1)
        summary.addWidget(self.summary_pages)
        fl.addLayout(summary)
        self.export_btn = QPushButton()
        self.export_btn.setObjectName("export")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.setIconSize(QSize(18, 18))
        self.export_btn.clicked.connect(self._export)
        fl.addWidget(self.export_btn)
        bottom = QHBoxLayout()
        self.clear_btn = QPushButton()
        self.clear_btn.setObjectName("dangerLink")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear)
        bottom.addWidget(self.clear_btn)
        bottom.addStretch(1)
        lang = QFrame()
        lang.setObjectName("segmentGroup")
        lang.setProperty("small", True)
        lang_l = QHBoxLayout(lang)
        lang_l.setContentsMargins(3, 3, 3, 3)
        lang_l.setSpacing(2)
        self.lang_group = QButtonGroup(self)
        for i, (code, language) in enumerate((("FR", Language.FRENCH), ("EN", Language.ENGLISH))):
            btn = QPushButton(code)
            btn.setCheckable(True)
            btn.setFixedWidth(42)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setChecked(Translations.get_language() == language)
            btn.clicked.connect(lambda _=False, l=language: self._set_language(l))
            self.lang_group.addButton(btn, i)
            lang_l.addWidget(btn)
        bottom.addWidget(lang)
        fl.addLayout(bottom)
        self.formats_label = QLabel()
        self.formats_label.setObjectName("mutedLabel")
        self.formats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fl.addWidget(self.formats_label)
        outer.addWidget(footer)

        parent.addWidget(sidebar)

    def _setup_content(self, parent: QHBoxLayout) -> None:
        content = QWidget()
        content.setObjectName("content")
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        # Header
        header = QWidget()
        header.setObjectName("header")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setFixedHeight(64)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(28, 0, 20, 0)
        hl.setSpacing(16)
        self.preview_label = QLabel()
        self.preview_label.setObjectName("previewTitle")
        hl.addWidget(self.preview_label)
        self.preview_hint = QLabel()
        self.preview_hint.setObjectName("mutedLabel")
        hl.addWidget(self.preview_hint)
        hl.addStretch(1)
        self.loaded_label = QLabel()
        self.loaded_label.setObjectName("mutedLabel")
        hl.addWidget(self.loaded_label)

        self.selection_pill = QFrame()
        self.selection_pill.setObjectName("selectionPill")
        pl = QHBoxLayout(self.selection_pill)
        pl.setContentsMargins(14, 5, 5, 5)
        pl.setSpacing(6)
        self.selection_label = QLabel()
        self.selection_label.setObjectName("selectionLabel")
        pl.addWidget(self.selection_label)
        pl.addSpacing(4)
        self.rotate_sel_btn = QPushButton()
        self.rotate_sel_btn.setObjectName("iconBtn")
        self.rotate_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rotate_sel_btn.clicked.connect(self._rotate_selection)
        pl.addWidget(self.rotate_sel_btn)
        self.delete_sel_btn = QPushButton()
        self.delete_sel_btn.setObjectName("iconDanger")
        self.delete_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_sel_btn.clicked.connect(self._delete_selection)
        pl.addWidget(self.delete_sel_btn)
        self.clear_sel_btn = QPushButton("×")
        self.clear_sel_btn.setObjectName("iconBtn")
        self.clear_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_sel_btn.clicked.connect(self._selection.clear)
        pl.addWidget(self.clear_sel_btn)
        self.selection_pill.hide()
        hl.addWidget(self.selection_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        col.addWidget(header)

        # Scrollable grid
        self.scroll_area = AutoScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.viewport().installEventFilter(self)

        self.grid_container = SelectableContainer()
        self.grid_container.setObjectName("gridContainer")
        self.grid_container.selection = self._selection
        self.grid_container.cards_provider = lambda: self._cards
        cl = QVBoxLayout(self.grid_container)
        cl.setContentsMargins(28, 20, 28, 28)
        cl.setSpacing(16)

        self.grid_widget = QWidget()
        self.grid_widget.setObjectName("grid")
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_layout.setHorizontalSpacing(14)
        self.grid_layout.setVerticalSpacing(14)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        cl.addWidget(self.grid_widget)

        self.load_more_btn = LoadMoreButton("")
        self.load_more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.load_more_btn.clicked.connect(self._load_more)
        self.load_more_btn.load_triggered.connect(self._load_more)
        self.load_more_btn.hide()
        cl.addWidget(self.load_more_btn)

        # Empty state
        self.empty_state = QWidget()
        el = QVBoxLayout(self.empty_state)
        el.setContentsMargins(0, 120, 0, 0)
        el.setSpacing(8)
        self.empty_icon = QLabel()
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title = QLabel()
        self.empty_title.setObjectName("emptyTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_text = QLabel()
        self.empty_text.setObjectName("emptyText")
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        el.addWidget(self.empty_icon)
        el.addWidget(self.empty_title)
        el.addWidget(self.empty_text)
        cl.addWidget(self.empty_state)
        cl.addStretch(1)
        cl.addSpacing(60)  # room above the bottom auto-scroll zone while dragging

        self.scroll_area.setWidget(self.grid_container)
        self.grid_container.attach_scroll_area(self.scroll_area)
        col.addWidget(self.scroll_area, 1)

        # Moving photos with the mouse (wheel + edge auto-scroll stay active)
        self._mover = PhotoMover(self, self.scroll_area, self.load_more_btn, self._move_photos)
        PhotoCard.mover = self._mover
        PhotoCard.cards_provider = staticmethod(lambda: self._cards)
        parent.addWidget(content, 1)

    def _setup_shortcuts(self) -> None:
        for keys, slot in (
            (QKeySequence(QKeySequence.StandardKey.Delete), self._delete_selection),
            (QKeySequence("R"), self._rotate_selection),
            (QKeySequence(QKeySequence.StandardKey.SelectAll), self._select_all),
            (QKeySequence("Esc"), self._selection.clear),
            (QKeySequence(QKeySequence.StandardKey.Open), self._add_files),
            (QKeySequence("Ctrl+E"), self._export),
        ):
            shortcut = QShortcut(keys, self)
            shortcut.activated.connect(slot)

    # --------------------------------------------------------------- theme

    def _toggle_theme(self) -> None:
        set_theme(LIGHT if Colors.THEME == DARK else DARK)
        self.settings.setValue("theme", Colors.THEME)
        self._apply_theme()

    def _logo_pixmap(self, size: int) -> QPixmap:
        dpr = self.devicePixelRatioF()
        px = QPixmap(int(size * dpr), int(size * dpr))
        px.setDevicePixelRatio(dpr)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(Colors.PRIMARY))
        p.drawRoundedRect(0, 0, size, size, size * 0.28, size * 0.28)
        inset = int(size * 0.22)
        p.drawPixmap(inset, inset, icons.pixmap("logo", "#FFFFFF", size - 2 * inset))
        p.end()
        return px

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        app.setPalette(palette())
        app.setStyleSheet(Styles.app())
        c = Colors
        self.logo.setPixmap(self._logo_pixmap(36))
        self.setWindowIcon(QIcon(self._logo_pixmap(64)))
        self.theme_btn.setIcon(icons.icon("sun" if c.THEME == DARK else "moon", c.TEXT, 18))
        self.folder_btn.setIcon(icons.icon("folder", "#FFFFFF", 16))
        self.files_btn.setIcon(icons.icon("image", c.TEXT, 16))
        self.export_btn.setIcon(icons.icon("export", "#FFFFFF", 18))
        self.rotate_sel_btn.setIcon(icons.icon("rotate", c.TEXT, 16))
        self.delete_sel_btn.setIcon(icons.icon("trash", c.DANGER, 16))
        self.empty_icon.setPixmap(icons.pixmap("image", c.TEXT_MUTED, 40, 1.5))
        self._retranslate_theme_button()
        self._card_actions.refresh_theme()
        for card in self._card_by_photo.values():
            card.refresh_theme()
        for w in self._page_headers + self.ppp_group.buttons():
            w.update()

    def _retranslate_theme_button(self) -> None:
        text = tr("theme_light") if Colors.THEME == DARK else tr("theme_dark")
        self.theme_btn.setToolTip(text)
        self.theme_btn.setAccessibleName(text)

    # ------------------------------------------------------------ language

    def _set_language(self, language: Language) -> None:
        Translations.set_language(language)
        self.settings.setValue("language", language.value)

    def _on_language_changed(self) -> None:
        self.title_label.setText(tr("app_title"))
        self.subtitle_label.setText(tr("app_subtitle"))
        self.add_section_label.setText(tr("add_photos").upper())
        self.drop_hint.setText(tr("drop_hint"))
        self.folder_btn.setText(tr("folder"))
        self.files_btn.setText(tr("files"))
        self.ppp_section_label.setText(tr("photos_per_page").upper())
        self.size_section_label.setText(tr("image_size").upper())
        for key in SIZE_KEYS:
            self.size_buttons[key].setText(tr(f"size_{key}"))
            self.size_buttons[key].setToolTip(tr(f"size_{key}_tip"))
        self.export_btn.setText(tr("export_word"))
        self.clear_btn.setText(tr("clear_all"))
        self.formats_label.setText(tr("supported_formats"))
        self.preview_label.setText(tr("preview"))
        self.preview_hint.setText(tr("preview_hint"))
        self.rotate_sel_btn.setToolTip(tr("rotate"))
        self.rotate_sel_btn.setAccessibleName(tr("rotate"))
        self.delete_sel_btn.setToolTip(tr("delete"))
        self.delete_sel_btn.setAccessibleName(tr("delete"))
        self.clear_sel_btn.setToolTip(tr("clear_selection"))
        self.clear_sel_btn.setAccessibleName(tr("clear_selection"))
        self.empty_title.setText(tr("empty_title"))
        self.empty_text.setText(tr("empty_text"))
        is_fr = Translations.get_language() == Language.FRENCH
        self.lang_group.button(0 if is_fr else 1).setChecked(True)
        self._retranslate_theme_button()
        self._card_actions.retranslate()
        for header in self._page_headers:
            header.update()
        self._update_summary()
        self._update_loaded_label()
        self._update_load_more()
        self._on_selection_changed()

    # -------------------------------------------------------------- photos

    def _add_folder(self) -> None:
        start = self.settings.value("last_folder", "")
        folder = QFileDialog.getExistingDirectory(self, tr("select_folder"), start)
        if folder:
            self.settings.setValue("last_folder", folder)
            self._add_photos(scan_folder(folder))

    def _add_files(self) -> None:
        start = self.settings.value("last_folder", "")
        files, _ = QFileDialog.getOpenFileNames(self, tr("select_photos"), start, FILE_DIALOG_FILTER)
        if files:
            self.settings.setValue("last_folder", os.path.dirname(files[0]))
            self._add_photos(files)

    def _add_photos(self, files: Iterable[str]) -> None:
        existing = {_norm(p.path) for p in self.photos}
        new_photos = []
        for f in files:
            key = _norm(f)
            if key not in existing:
                existing.add(key)
                new_photos.append(PhotoItem(os.path.normpath(f)))
        if not new_photos:
            return
        self.photos.extend(new_photos)
        # Keep what was already shown, and show at least one batch
        self._photos_displayed = min(len(self.photos), max(self._photos_displayed, PHOTOS_BATCH_SIZE))
        self._selection.clear()
        self._update_view()

    def _remove_indices(self, indices: Iterable[int]) -> None:
        doomed = {i for i in indices if 0 <= i < len(self.photos)}
        if not doomed:
            return
        for i in doomed:
            self._thumbs.forget(self.photos[i])
            self.photos[i].clear()
        self.photos = [p for i, p in enumerate(self.photos) if i not in doomed]
        self._photos_displayed = min(self._photos_displayed, len(self.photos))
        self._selection.clear()
        self._update_view()

    def _delete_photo(self, index: int) -> None:
        # The hover button acts on the whole selection when this card is part of it
        if self._selection.is_selected(index) and self._selection.count() > 1:
            self._remove_indices(self._selection.selected())
        else:
            self._remove_indices([index])

    def _delete_selection(self) -> None:
        self._remove_indices(self._selection.selected())

    def _rotate_photo(self, index: int) -> None:
        """Called after a card rotated its own photo"""

    def _rotate_selection(self) -> None:
        for i in self._selection.selected():
            if 0 <= i < len(self.photos):
                self.photos[i].rotate()
                card = self._card_by_photo.get(id(self.photos[i]))
                if card is not None:
                    card.refresh_image()

    def _select_all(self) -> None:
        self._selection.set_selection(range(min(self._photos_displayed, len(self.photos))))

    def _view_photo(self, index: int) -> None:
        if not (0 <= index < len(self.photos)):
            return

        def rotated(photo: PhotoItem) -> None:
            card = self._card_by_photo.get(id(photo))
            if card is not None:
                card.refresh_image()

        ImageViewerDialog(self.photos, index, self, on_rotate=rotated).exec()

    def _move_photos(self, source_indices: List[int], to_index: int) -> None:
        """Move one or several photos as a block to the target position."""
        n = len(self.photos)
        sources = sorted({i for i in source_indices if 0 <= i < n})
        if not sources or not (0 <= to_index < n) or to_index in sources:
            return
        target_photo = self.photos[to_index]
        moved = [self.photos[i] for i in sources]
        selected = {id(self.photos[i]) for i in self._selection.selected() if i < n}
        source_set = set(sources)
        remaining = [p for i, p in enumerate(self.photos) if i not in source_set]
        insert_at = remaining.index(target_photo)
        self.photos = remaining[:insert_at] + moved + remaining[insert_at:]
        # The selection follows its photos to their new places
        self._refresh_grid()
        self._selection.set_selection(i for i, p in enumerate(self.photos) if id(p) in selected)

    def _load_more(self) -> None:
        self._photos_displayed = min(len(self.photos), self._photos_displayed + PHOTOS_BATCH_SIZE)
        self._refresh_grid()

    def _clear(self) -> None:
        if not self.photos:
            return
        reply = QMessageBox.question(
            self, tr("confirm"), tr("confirm_clear"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._thumbs.cancel_all()
            for p in self.photos:
                p.clear()
            self.photos = []
            self._photos_displayed = 0
            self._selection.clear()
            self._update_view()

    # ------------------------------------------------------------ settings

    def _photos_per_page(self) -> int:
        return self.ppp_group.checkedId() if self.ppp_group.checkedId() > 0 else 6

    def _image_size(self) -> str:
        i = self.size_group.checkedId()
        return SIZE_KEYS[i] if 0 <= i < len(SIZE_KEYS) else 'full'

    def _on_ppp_changed(self, ppp: int, checked: bool) -> None:
        if checked:
            self.settings.setValue("photos_per_page", ppp)
            self._update_summary()
            self._refresh_grid()

    def _on_size_changed(self, i: int, checked: bool) -> None:
        if checked:
            self.settings.setValue("image_size", SIZE_KEYS[i])

    # -------------------------------------------------------------- display

    def _update_view(self) -> None:
        self._update_summary()
        self._refresh_grid()

    def _update_summary(self) -> None:
        n = len(self.photos)
        pages = math.ceil(n / self._photos_per_page()) if n else 0
        self.summary_photos.setText(tr("summary_photo") if n == 1 else tr("summary_photos", n=n))
        self.summary_pages.setText(tr("summary_page") if pages == 1 else tr("summary_pages", n=pages))
        running = self.export_thread is not None and self.export_thread.isRunning()
        self.export_btn.setEnabled(n > 0 and not running)
        self.clear_btn.setEnabled(n > 0)

    def _update_loaded_label(self) -> None:
        shown, total = min(self._photos_displayed, len(self.photos)), len(self.photos)
        self.loaded_label.setText(tr("shown_of", shown=shown, total=total) if shown < total else "")
        self.loaded_label.setVisible(shown < total)

    def _update_load_more(self) -> None:
        remaining = len(self.photos) - min(self._photos_displayed, len(self.photos))
        if remaining > 0:
            self.load_more_btn.setText(f"{tr('load_more')} ({remaining})")
            self.load_more_btn.show()
        else:
            self.load_more_btn.hide()

    def _on_selection_changed(self) -> None:
        for card in self._cards:
            card.set_selected(self._selection.is_selected(card.index))
        n = self._selection.count()
        self.selection_pill.setVisible(n > 0)
        self.preview_hint.setVisible(n == 0 and bool(self.photos))
        if n:
            self.selection_label.setText(tr("selected_one") if n == 1 else tr("selected_many", n=n))

    def _grid_geometry(self):
        """(columns, card width) filling the available width"""
        margins = self.grid_container.layout().contentsMargins()
        available = self.scroll_area.viewport().width() - margins.left() - margins.right()
        spacing = self.grid_layout.horizontalSpacing()
        cols = max(1, (available + spacing) // (PhotoCard.MIN_WIDTH + spacing))
        width = max(PhotoCard.MIN_WIDTH, min(260, (available - (cols - 1) * spacing) // cols))
        return cols, width

    def _refresh_grid(self) -> None:
        """Lay out the grid, reusing existing cards, with a header per Word page"""
        shown = self.photos[:min(self._photos_displayed, len(self.photos))]

        # Drop cards whose photo is gone or no longer displayed
        wanted = {id(p): p for p in shown}
        for key, card in list(self._card_by_photo.items()):
            if wanted.get(key) is not card.photo:
                del self._card_by_photo[key]
                self._card_actions.detach(card)
                card.hide()
                card.deleteLater()

        self.grid_widget.setUpdatesEnabled(False)
        while self.grid_layout.count():
            self.grid_layout.takeAt(0)
        self._cards = []

        cols, card_w = self._grid_geometry()
        self._grid_cols = (cols, card_w)
        ppp = self._photos_per_page()
        pages = math.ceil(len(shown) / ppp) if shown else 0
        while len(self._page_headers) < pages:
            self._page_headers.append(PageHeader(len(self._page_headers) + 1, self.grid_widget))
        for i, header in enumerate(self._page_headers):
            header.setVisible(i < pages)

        row = 0
        for page in range(pages):
            self.grid_layout.addWidget(self._page_headers[page], row, 0, 1, cols)
            row += 1
            page_photos = shown[page * ppp:(page + 1) * ppp]
            for j, photo in enumerate(page_photos):
                i = page * ppp + j
                card = self._card_by_photo.get(id(photo))
                if card is None:
                    card = PhotoCard(photo, i, self._delete_photo, self._rotate_photo,
                                     self._move_photos, self._selection, self._view_photo)
                    self._card_by_photo[id(photo)] = card
                    self._thumbs.request(photo)
                card.index = i
                card.set_card_width(card_w)
                card.set_selected(self._selection.is_selected(i))
                self.grid_layout.addWidget(card, row + j // cols, j % cols)
                card.show()
                self._cards.append(card)
            row += math.ceil(len(page_photos) / cols)
        self.grid_widget.setUpdatesEnabled(True)

        has_photos = bool(self.photos)
        self.grid_widget.setVisible(has_photos)
        self.empty_state.setVisible(not has_photos)
        self.preview_hint.setVisible(has_photos and self._selection.count() == 0)
        self._update_loaded_label()
        self._update_load_more()

    def _on_thumbnail_loaded(self, photo: PhotoItem) -> None:
        card = self._card_by_photo.get(id(photo))
        if card is not None and card.photo is photo:
            card.refresh_image()

    def _relayout_if_needed(self) -> None:
        if self.photos and self._grid_geometry() != self._grid_cols:
            self._refresh_grid()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.scroll_area.viewport() and event.type() == QEvent.Type.Resize:
            self._relayout_timer.start()
        return super().eventFilter(obj, event)

    # --------------------------------------------------- drop from explorer

    @staticmethod
    def _local_paths(mime) -> List[str]:
        if not mime.hasUrls():
            return []
        return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]

    def _set_drop_active(self, active: bool) -> None:
        self.drop_zone.setProperty("active", active)
        self.drop_zone.style().unpolish(self.drop_zone)
        self.drop_zone.style().polish(self.drop_zone)

    def dragEnterEvent(self, event) -> None:
        paths = self._local_paths(event.mimeData())
        if any(os.path.isdir(p) or p.lower().endswith(SUPPORTED_FORMATS) for p in paths):
            event.acceptProposedAction()
            self._set_drop_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_drop_active(False)

    def dropEvent(self, event) -> None:
        self._set_drop_active(False)
        files = []
        for path in self._local_paths(event.mimeData()):
            if os.path.isdir(path):
                files.extend(scan_folder(path))
            elif path.lower().endswith(SUPPORTED_FORMATS) and os.path.isfile(path):
                files.append(path)
        if files:
            event.acceptProposedAction()
            self._add_photos(files)

    # --------------------------------------------------------------- export

    def _export(self) -> None:
        if not self.photos:
            QMessageBox.warning(self, tr("warning"), tr("no_photos"))
            return
        if self.export_thread is not None and self.export_thread.isRunning():
            return

        start_dir = self.settings.value("last_export_dir", "")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("save_document"), os.path.join(start_dir, "photos.docx"), tr("word_document")
        )
        if not path:
            return
        if not path.lower().endswith(".docx"):
            path += ".docx"
        self.settings.setValue("last_export_dir", os.path.dirname(path))

        progress = QProgressDialog(self)
        progress.setWindowTitle(tr("export_word"))
        progress.setLabelText(tr("generating_word"))
        progress.setCancelButton(None)
        progress.setRange(0, 100)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setMinimumWidth(400)
        progress.setValue(0)
        progress.show()

        self.export_btn.setEnabled(False)
        self.export_thread = WordExporter(self.photos, path, self._photos_per_page(), self._image_size())
        self.export_thread.progress.connect(progress.setValue)
        self.export_thread.completed.connect(lambda p: self._export_done(p, progress))
        self.export_thread.error.connect(lambda e: self._export_error(e, progress))
        self.export_thread.finished.connect(self._update_summary)
        self.export_thread.start()

    def _export_done(self, path: str, progress: QProgressDialog) -> None:
        progress.close()
        box = QMessageBox(QMessageBox.Icon.Information, tr("export_success"),
                          f"{tr('export_success_msg')}\n\n{path}", parent=self)
        open_btn = box.addButton(tr("open_file"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _export_error(self, error: str, progress: QProgressDialog) -> None:
        progress.close()
        QMessageBox.critical(self, tr("export_error"), tr("file_locked") if error == "file_locked" else error)

    # ----------------------------------------------------------- lifecycle

    def _restore_geometry(self) -> None:
        geometry = self.settings.value("geometry")
        if isinstance(geometry, QByteArray) and self.restoreGeometry(geometry):
            return
        screen = self.screen().availableGeometry()
        w, h = min(1300, int(screen.width() * 0.92)), min(850, int(screen.height() * 0.92))
        self.resize(w, h)
        self.move(screen.center().x() - w // 2, screen.center().y() - h // 2)

    def closeEvent(self, event) -> None:
        if self._mover.active:
            self._mover.cancel()
        if self.export_thread is not None and self.export_thread.isRunning():
            self.export_thread.wait()
        self.settings.setValue("geometry", self.saveGeometry())
        Translations.remove_listener(self._on_language_changed)
        self._thumbs.shutdown()
        super().closeEvent(event)
