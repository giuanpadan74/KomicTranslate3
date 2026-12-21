import os

from PySide6 import QtGui, QtWidgets
from PySide6.QtGui import QFontDatabase

from .constants import user_font_path


class ToolStateMixin:
    def toggle_pan_tool(self):
        if self.pan_button.isChecked():
            self.set_tool("pan")
        else:
            self.set_tool(None)

    def toggle_box_tool(self):
        if self.box_button.isChecked():
            self.set_tool("box")
        else:
            self.set_tool(None)

    def toggle_tastiera_tool(self):
        if self.tastiera_button.isChecked():
            self.set_tool("tastiera")
        else:
            self.set_tool(None)

    def toggle_brush_tool(self):
        if self.brush_button.isChecked():
            self.set_tool("brush")
            size = self.image_viewer.brush_size
            self.sync_brush_eraser_size(size)
        else:
            self.set_tool(None)

    def toggle_eraser_tool(self):
        if self.eraser_button.isChecked():
            self.set_tool("eraser")
            size = self.image_viewer.eraser_size
            self.sync_brush_eraser_size(size)
        else:
            self.set_tool(None)

    def toggle_pen_tool(self):
        if self.pen_button.isChecked():
            self.set_tool("pen")
            size = self.image_viewer.pen_size
            if hasattr(self, "pen_size_spinbox"):
                self.pen_size_spinbox.blockSignals(True)
                self.pen_size_spinbox.setValue(size)
                self.pen_size_spinbox.blockSignals(False)
        else:
            self.set_tool(None)

    def toggle_bucket_tool(self):
        if self.bucket_button.isChecked():
            self.set_tool("bucket")
        else:
            self.set_tool(None)

    def toggle_baloon_fill_tool(self):
        if self.baloon_fill_button.isChecked():
            self.set_tool("baloon_fill")
        else:
            self.set_tool(None)

    def toggle_line_tool(self):
        if self.shape_line_button.isChecked():
            self.set_tool("line")
            size = self.image_viewer.pen_size
            if hasattr(self, "pen_size_spinbox"):
                self.pen_size_spinbox.blockSignals(True)
                self.pen_size_spinbox.setValue(size)
                self.pen_size_spinbox.blockSignals(False)
        else:
            self.set_tool(None)

    def toggle_rect_tool(self):
        if self.shape_rect_button.isChecked():
            self.set_tool("rect")
            size = self.image_viewer.pen_size
            if hasattr(self, "pen_size_spinbox"):
                self.pen_size_spinbox.blockSignals(True)
                self.pen_size_spinbox.setValue(size)
                self.pen_size_spinbox.blockSignals(False)
        else:
            self.set_tool(None)

    def toggle_ellipse_tool(self):
        if self.shape_ellipse_button.isChecked():
            self.set_tool("ellipse")
            size = self.image_viewer.pen_size
            if hasattr(self, "pen_size_spinbox"):
                self.pen_size_spinbox.blockSignals(True)
                self.pen_size_spinbox.setValue(size)
                self.pen_size_spinbox.blockSignals(False)
        else:
            self.set_tool(None)

    def toggle_svg_tool(self):
        if self.svg_button.isChecked():
            self.set_tool("svg")
        else:
            self.set_tool(None)

    def _on_painting_color_changed(self, color):
        """Colore condiviso da penna e secchiello."""
        self.image_viewer.painting_color = color

    def _on_pen_size_changed(self, value):
        self.set_pen_size(value)

    def _on_shape_fill_color_changed(self, color):
        """Colore di riempimento per le forme geometriche."""
        self.image_viewer.drawing_manager.set_shape_fill_color(color)

    def _on_bucket_tolerance_changed(self, value):
        self.image_viewer.bucket_fill_tolerance = value

    def _on_baloon_fill_tolerance_changed(self, value):
        self.image_viewer.drawing_manager.baloon_fill_tolerance = int(value)

    def set_pen_size(self, size: int):
        self.image_viewer.pen_size = size
        if self.image_viewer.hasPhoto():
            image = self.image_viewer.get_image_array()
            if image is not None:
                h, w = image.shape[:2]
                scaled_size = self.scale_size(size, w, h)
                self.image_viewer.drawing_manager.set_pen_size(size, scaled_size)
                if self.image_viewer.current_tool == "pen":
                    self.image_viewer.setCursor(
                        self.image_viewer.drawing_manager.pen_cursor
                    )
        if hasattr(self, "pen_size_spinbox") and self.pen_size_spinbox.value() != size:
            self.pen_size_spinbox.blockSignals(True)
            self.pen_size_spinbox.setValue(size)
            self.pen_size_spinbox.blockSignals(False)

    def sync_brush_eraser_size(self, size: int):
        self.brush_eraser_size_combo.blockSignals(True)
        self.brush_eraser_size_combo.setCurrentText(str(size))
        self.brush_eraser_size_combo.blockSignals(False)

    def set_brush_eraser_size_from_combo(self, text: str):
        try:
            size = int(text)
        except (TypeError, ValueError):
            return
        self.set_brush_eraser_size(size)

    def set_tool(self, tool_name: str):
        self.image_viewer.unsetCursor()
        self.image_viewer.set_tool(tool_name)

        # Quando si attiva pennello o secchiello, disattiva tutte le caselle di testo
        # selezionate ed esce da ogni modalità di modifica testo. I due modi di lavoro
        # (testo vs pittura) restano esclusivi.
        if tool_name in ('brush', 'bucket', 'pen', 'baloon_fill', 'line', 'rect', 'ellipse'):
            self.image_viewer.deselect_all()
            self.image_viewer.clear_text_edits.emit()
            # Forza la deselezione visibile di ogni text item (deselect_all potrebbe
            # non coprire tutti i casi, es. editing mode attivo).
            for item in self.image_viewer.text_items:
                try:
                    item.setSelected(False)
                    item.editing_mode = False
                    item.setTextInteractionFlags(
                        QtCore.Qt.TextInteractionFlag.NoTextInteraction
                    )
                except Exception:
                    pass

        for name, button in self.tool_buttons.items():
            if name != tool_name:
                button.setChecked(False)
            elif tool_name is not None:
                button.setChecked(True)

        if not tool_name:
            for button in self.tool_buttons.values():
                button.setChecked(False)
            self.image_viewer.setDragMode(QtWidgets.QGraphicsView.DragMode.NoDrag)

    def set_brush_eraser_size(self, size: int):
        try:
            current_tool = self.image_viewer.current_tool
        except Exception:
            current_tool = None

        if current_tool == "brush":
            self.image_viewer.brush_size = size
        elif current_tool == "eraser":
            self.image_viewer.eraser_size = size
        else:
            self.image_viewer.brush_size = size
            self.image_viewer.eraser_size = size

        if self.image_viewer.hasPhoto():
            image = self.image_viewer.get_image_array()
            if image is not None:
                h, w = image.shape[:2]
                scaled_size = self.scale_size(size, w, h)

                if current_tool in {"brush", "eraser"}:
                    self.image_viewer.set_br_er_size(size, scaled_size)
                else:
                    self.image_viewer.drawing_manager.set_brush_size(size, scaled_size)
                    self.image_viewer.drawing_manager.set_eraser_size(size, scaled_size)

    def scale_size(self, base_size, image_width, image_height):
        image_diagonal = (image_width**2 + image_height**2) ** 0.5
        reference_diagonal = 1000
        scaling_factor = image_diagonal / reference_diagonal
        scaled_size = base_size * scaling_factor
        return scaled_size

    def _ensure_custom_font_caches(self) -> None:
        if not hasattr(self, "_custom_font_path_to_family"):
            self._custom_font_path_to_family = {}
        if not hasattr(self, "_custom_font_family_cache"):
            self._custom_font_family_cache = {}
        if not hasattr(self, "_custom_font_miss_cache"):
            self._custom_font_miss_cache = set()

    def _load_custom_font_file(self, font_path: str) -> str | None:
        self._ensure_custom_font_caches()
        if not font_path or not os.path.isfile(font_path):
            return None

        font_path = os.path.normpath(font_path)
        if font_path in self._custom_font_path_to_family:
            return self._custom_font_path_to_family[font_path]

        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id == -1:
            return None

        families = QFontDatabase.applicationFontFamilies(font_id)
        if not families:
            return None

        primary = families[0]
        self._custom_font_path_to_family[font_path] = primary
        for family in families:
            self._custom_font_family_cache[family.casefold()] = family
        return primary

    def ensure_custom_font_loaded(self, font_input: str) -> str:
        if not isinstance(font_input, str):
            return font_input

        requested = font_input.strip()
        if not requested:
            return requested

        self._ensure_custom_font_caches()
        lower = requested.casefold()
        if lower in self._custom_font_family_cache:
            return self._custom_font_family_cache[lower]
        if lower in self._custom_font_miss_cache:
            return requested

        ext = os.path.splitext(requested)[1].lower()
        if ext in [".ttf", ".ttc", ".otf", ".woff", ".woff2"]:
            loaded = self._load_custom_font_file(requested)
            return loaded or requested

        for family in QFontDatabase().families():
            if family.casefold() == lower:
                self._custom_font_family_cache[lower] = family
                return family

        if os.path.isdir(user_font_path):
            for name in os.listdir(user_font_path):
                if os.path.splitext(name)[1].lower() not in [".ttf", ".ttc", ".otf", ".woff", ".woff2"]:
                    continue
                path = os.path.join(user_font_path, name)
                loaded = self._load_custom_font_file(path)
                if loaded and loaded.casefold() == lower:
                    return loaded

        self._custom_font_miss_cache.add(lower)
        return requested

    def get_font_family(self, font_input: str) -> str:
        return self.ensure_custom_font_loaded(font_input)

    def add_custom_font(self, font_input: str):
        if os.path.splitext(font_input)[1].lower() in [".ttf", ".ttc", ".otf", ".woff", ".woff2"]:
            self._load_custom_font_file(font_input)

    def get_color(self):
        default_color = QtGui.QColor("#000000")
        color_dialog = QtWidgets.QColorDialog()
        color_dialog.setCurrentColor(default_color)
        if color_dialog.exec() == QtWidgets.QDialog.Accepted:
            return color_dialog.selectedColor()

    def set_font(self, font_family: str):
        resolved_family = self.ensure_custom_font_loaded(font_family)
        self.font_dropdown.setCurrentFont(QtGui.QFont(resolved_family))
        if self.font_dropdown.currentText() != resolved_family:
            self.font_dropdown.setCurrentText(resolved_family)

    def update_font_dropdown(self):
        """Show only the font families enabled in Settings -> Text rendering.

        The "Carattere" dropdown must list exactly the fonts the user enabled in
        Impostazioni | Rendering testo (Available Fonts), nothing more: it must
        never fall back to showing every system font.
        """
        settings_page = getattr(self, "settings_page", None)
        if settings_page is None:
            return

        selected_fonts = settings_page.get_selected_fonts() or []
        available = set(QtGui.QFontDatabase().families())

        current_font = self.font_dropdown.currentText()
        self.font_dropdown.blockSignals(True)
        try:
            self.font_dropdown.clear()
            # Preserve the order shown in the settings page; skip families that
            # are no longer available to Qt.
            for family in selected_fonts:
                if family in available:
                    self.font_dropdown.addItem(family)
        finally:
            self.font_dropdown.blockSignals(False)

        index = self.font_dropdown.findText(current_font)
        if index >= 0:
            self.font_dropdown.setCurrentIndex(index)
        elif self.font_dropdown.count() > 0:
            self.font_dropdown.setCurrentIndex(0)
