"""Internationalization module for the application"""

from typing import Dict, Callable, List
from enum import Enum


class Language(Enum):
    """Supported languages"""
    ENGLISH = "en"
    FRENCH = "fr"


class Translations:
    """Translation strings for all supported languages"""

    _strings: Dict[str, Dict[str, str]] = {
        'app_title': {'en': 'Photo Manager', 'fr': 'Photo Manager'},
        'app_subtitle': {'en': 'Export your photos to Word', 'fr': 'Exportez vos photos en Word'},
        'add_photos': {'en': 'Add photos', 'fr': 'Ajouter des photos'},
        'drop_hint': {'en': 'Drop photos or a folder here', 'fr': 'Glissez vos photos ou un dossier ici'},
        'folder': {'en': 'Folder', 'fr': 'Dossier'},
        'files': {'en': 'Files', 'fr': 'Fichiers'},
        'photos_per_page': {'en': 'Photos per page', 'fr': 'Photos par page'},
        'image_size': {'en': 'Photo size', 'fr': 'Taille des photos'},
        'size_half': {'en': '½ page', 'fr': '½ page'},
        'size_three_quarter': {'en': '¾ page', 'fr': '¾ page'},
        'size_full': {'en': 'Full', 'fr': 'Pleine'},
        'size_half_tip': {'en': 'Photos at 50% of their cell', 'fr': 'Photos à 50 % de leur case'},
        'size_three_quarter_tip': {'en': 'Photos at 75% of their cell', 'fr': 'Photos à 75 % de leur case'},
        'size_full_tip': {'en': 'Photos at 90% of their cell', 'fr': 'Photos à 90 % de leur case'},
        'summary_photos': {'en': '{n} photos', 'fr': '{n} photos'},
        'summary_photo': {'en': '1 photo', 'fr': '1 photo'},
        'summary_pages': {'en': '{n} A4 pages', 'fr': '{n} pages A4'},
        'summary_page': {'en': '1 A4 page', 'fr': '1 page A4'},
        'export_word': {'en': 'Export to Word', 'fr': 'Exporter en Word'},
        'clear_all': {'en': 'Clear all', 'fr': 'Tout effacer'},
        'supported_formats': {'en': 'JPG, PNG, WEBP, BMP, TIFF', 'fr': 'JPG, PNG, WEBP, BMP, TIFF'},
        'theme_dark': {'en': 'Dark theme', 'fr': 'Thème sombre'},
        'theme_light': {'en': 'Light theme', 'fr': 'Thème clair'},
        'preview': {'en': 'Preview', 'fr': 'Aperçu'},
        'preview_hint': {'en': 'click to select · drag to move', 'fr': 'cliquez pour sélectionner · glissez pour déplacer'},
    'clear_selection': {'en': 'Clear selection', 'fr': 'Tout désélectionner'},
        'shown_of': {'en': '{shown} of {total} shown', 'fr': '{shown} sur {total} affichées'},
        'page_label': {'en': 'Page {n}', 'fr': 'Page {n}'},
        'selected_one': {'en': '1 selected', 'fr': '1 sélectionnée'},
        'selected_many': {'en': '{n} selected', 'fr': '{n} sélectionnées'},
        'rotate': {'en': 'Rotate', 'fr': 'Pivoter'},
        'delete': {'en': 'Remove', 'fr': 'Retirer'},
        'view': {'en': 'View', 'fr': 'Voir'},
        'empty_title': {'en': 'No photos yet', 'fr': "Aucune photo pour l'instant"},
        'empty_text': {'en': 'Add a folder or files, or drop your photos here.', 'fr': 'Ajoutez un dossier ou des fichiers, ou glissez vos photos ici.'},
        'load_more': {'en': 'Load more', 'fr': 'Charger plus'},
        'select_folder': {'en': 'Select a folder', 'fr': 'Sélectionner un dossier'},
        'select_photos': {'en': 'Select photos', 'fr': 'Sélectionner des photos'},
        'confirm': {'en': 'Confirm', 'fr': 'Confirmer'},
        'confirm_clear': {'en': 'Do you really want to clear all photos?', 'fr': 'Voulez-vous vraiment effacer toutes les photos ?'},
        'warning': {'en': 'Warning', 'fr': 'Attention'},
        'no_photos': {'en': 'No photos to export.', 'fr': 'Aucune photo à exporter.'},
        'save_document': {'en': 'Save document', 'fr': 'Enregistrer le document'},
        'word_document': {'en': 'Word Document (*.docx)', 'fr': 'Document Word (*.docx)'},
        'generating_word': {'en': 'Generating Word document...', 'fr': 'Génération du document Word...'},
        'export_success': {'en': 'Export successful', 'fr': 'Export réussi'},
        'export_success_msg': {'en': 'Document exported successfully:', 'fr': 'Le document a été exporté avec succès :'},
        'export_error': {'en': 'Export error', 'fr': "Erreur d'export"},
        'file_locked': {'en': "The file can't be written. It is probably open in Word: close it and try again.", 'fr': "Impossible d'écrire le fichier. Il est sans doute ouvert dans Word : fermez-le et réessayez."},
        'open_file': {'en': 'Open', 'fr': 'Ouvrir'},
        'close': {'en': 'Close', 'fr': 'Fermer'},
        'press_esc': {'en': 'Esc to close · ← → to browse', 'fr': 'Échap pour fermer · ← → pour naviguer'},
        'loading_error': {'en': 'Loading error', 'fr': 'Erreur de chargement'},
        'error': {'en': 'Error', 'fr': 'Erreur'},
    }

    _current_language: Language = Language.FRENCH
    _listeners: List[Callable[[], None]] = []

    @classmethod
    def get(cls, key: str) -> str:
        """Get translated string for the current language"""
        if key in cls._strings:
            return cls._strings[key].get(cls._current_language.value, key)
        return key

    @classmethod
    def get_language(cls) -> Language:
        """Get current language"""
        return cls._current_language

    @classmethod
    def set_language(cls, language: Language) -> None:
        """Set the current language and notify listeners"""
        if cls._current_language != language:
            cls._current_language = language
            cls._notify_listeners()

    @classmethod
    def toggle_language(cls) -> None:
        """Toggle between English and French"""
        if cls._current_language == Language.ENGLISH:
            cls.set_language(Language.FRENCH)
        else:
            cls.set_language(Language.ENGLISH)

    @classmethod
    def add_listener(cls, callback: Callable[[], None]) -> None:
        """Add a listener for language changes"""
        if callback not in cls._listeners:
            cls._listeners.append(callback)

    @classmethod
    def remove_listener(cls, callback: Callable[[], None]) -> None:
        """Remove a language change listener"""
        if callback in cls._listeners:
            cls._listeners.remove(callback)

    @classmethod
    def _notify_listeners(cls) -> None:
        """Notify all listeners of language change"""
        for listener in cls._listeners:
            try:
                listener()
            except Exception:
                pass


# Shortcut function
def tr(key: str, **values) -> str:
    """Shortcut for Translations.get(), with optional {placeholders}"""
    text = Translations.get(key)
    return text.format(**values) if values else text
