"""Mixin per i pulsanti di vista della barra laterale destra.

Porting dalla v2: "Nascondi/Mostra Testo" e "Originale" (overlay non
distruttivo dell'immagine sorgente).
"""

from PySide6 import QtWidgets

import imkit as imk

from app.path_materialization import ensure_path_materialized
from app.ui.dayu_widgets.message import MMessage


class ViewTogglesMixin:
    # --- Nascondi / Mostra testo -------------------------------------------
    def toggle_text_boxes(self):
        """Mostra/nasconde le caselle di testo su tutte le pagine del progetto."""
        viewer = getattr(self, "image_viewer", None)
        button = getattr(self, "toggle_text_boxes_button", None)
        if viewer is None or button is None:
            return

        text_items = getattr(viewer, "text_items", []) or []
        any_visible = any(
            getattr(item, "isVisible", lambda: True)() for item in text_items
        )
        new_visible = not any_visible

        changed = viewer.set_text_boxes_visible(new_visible)
        if not changed and not text_items:
            return

        for image_path in getattr(self, "image_files", []) or []:
            state = (getattr(self, "image_states", {}) or {}).get(image_path)
            if state is None:
                continue
            state.setdefault("viewer_state", {})["text_boxes_hidden"] = not new_visible

        self.sync_toggle_text_boxes_label()
        if hasattr(self, "mark_project_dirty"):
            self.mark_project_dirty()

    def sync_toggle_text_boxes_label(self):
        button = getattr(self, "toggle_text_boxes_button", None)
        viewer = getattr(self, "image_viewer", None)
        if button is None or viewer is None:
            return
        hidden = bool(getattr(viewer, "text_boxes_hidden", False))
        button.setText(self.tr("Mostra\nTesto") if hidden else self.tr("Nascondi\nTesto"))

    # --- Originale (overlay) -----------------------------------------------
    def _get_original_rgb_image(self):
        if (
            not self.image_viewer.hasPhoto()
            or self.curr_img_idx < 0
            or self.curr_img_idx >= len(self.image_files)
        ):
            return None
        current_file = self.image_files[self.curr_img_idx]
        try:
            ensure_path_materialized(current_file)
            return imk.read_image(current_file)
        except Exception:
            return None

    def _set_original_button_checked(self, checked: bool):
        button = getattr(self, "original_button", None)
        if button is None:
            return
        try:
            button.blockSignals(True)
            if hasattr(button, "setChecked"):
                button.setChecked(bool(checked))
        finally:
            button.blockSignals(False)

    def toggle_original_view(self, checked: bool):
        if checked:
            original_image = self._get_original_rgb_image()
            if original_image is None:
                self._set_original_button_checked(False)
                MMessage.warning(
                    text=self.tr("Immagine originale non disponibile"),
                    parent=self,
                    duration=3000,
                    closable=True,
                )
                return
            if not self.image_viewer.show_original_overlay(original_image):
                self._set_original_button_checked(False)
                return
        else:
            self.image_viewer.hide_original_overlay()

    def show_original_image(self, checked: bool = False):
        """Compatibilita' con la v2."""
        self.toggle_original_view(bool(checked))

    # --- Marcatori (evidenziazione caselle rilevate) -------------------
    def _set_markers_button_checked(self, checked: bool):
        button = getattr(self, "markers_button", None)
        if button is None:
            return
        try:
            button.blockSignals(True)
            button.setChecked(bool(checked))
        finally:
            button.blockSignals(False)

    def set_detected_boxes_highlight_from_flag(self):
        """Riapplica l'evidenziazione dopo un cambio pagina/progetto."""
        viewer = getattr(self, "image_viewer", None)
        if viewer is None:
            return
        enabled = bool(getattr(viewer, "_detected_boxes_highlight", False))
        viewer.set_detected_boxes_highlight(enabled)
        self._set_markers_button_checked(enabled)

    def toggle_markers(self, checked=None):
        """Accende/spegne i marcatori numerati sulle caselle rilevate."""
        viewer = getattr(self, "image_viewer", None)
        if viewer is None:
            return
        enabled = (
            bool(checked) if checked is not None
            else not getattr(viewer, "_detected_boxes_highlight", False)
        )
        viewer.set_detected_boxes_highlight(enabled)
        self._set_markers_button_checked(enabled)
