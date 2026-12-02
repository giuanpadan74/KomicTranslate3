"""Controller della sezione Canvas (forme SVG) — porting della v2.

Le forme sono item vettoriali nella scena dell'ImageViewer; qui stanno i
comandi della sidebar (stili, dimensioni, z-order, salvataggio, eliminazione)
e la sincronizzazione dei controlli con la selezione corrente.
"""

import os

from PySide6 import QtWidgets
from shiboken6 import isValid

from app.ui.canvas.svg_item import SVG_Z_MAX, SVG_Z_MIN
from app.ui.commands.svg import (
    DeleteSvgItemsCommand,
    SvgStyleCommand,
    SvgTransformCommand,
    SvgZOrderCommand,
)


class SvgController:
    def __init__(self, main):
        self.main = main
        self._syncing = False
        self._current_svg_item = None

    @property
    def viewer(self):
        return self.main.image_viewer

    def _selected(self):
        return self.viewer.get_selected_svg_items()

    def _push(self, command):
        self.main.push_command(command)

    # --- stili -------------------------------------------------------------
    def _apply_style(self, field, value):
        for item in self._selected():
            old = item.style_state()
            if field == 'border_color':
                item.set_border_color(value)
            elif field == 'fill_color':
                item.set_fill_color(value)
            elif field == 'border_width':
                item.set_border_width(value)
            self._push(SvgStyleCommand(self.viewer, item, old, item.style_state()))

    def _on_svg_border_color_changed(self, color):
        if not self._syncing:
            self._apply_style('border_color', color)

    def _on_svg_fill_color_changed(self, color):
        if not self._syncing:
            self._apply_style('fill_color', color)

    def _on_svg_border_width_changed(self, text):
        if self._syncing:
            return
        try:
            width = float(text)
        except (TypeError, ValueError):
            return
        self._apply_style('border_width', width)

    def _on_reset_styles_clicked(self):
        for item in self._selected():
            old = item.style_state()
            item.reset_styles()
            self._push(SvgStyleCommand(self.viewer, item, old, item.style_state()))

    # --- dimensioni --------------------------------------------------------
    def _apply_size(self, width=None, height=None):
        for item in self._selected():
            old = item.transform_state()
            size = item.size()
            item.set_size(
                width if width is not None else size.width(),
                height if height is not None else size.height(),
                # Con una rotazione attiva, cambiare W/H dal pannello deve
                # mantenere fermo il centro della forma.
                keep_center=abs(item.rotation()) > 0.01,
            )
            self._push(
                SvgTransformCommand(self.viewer, item, old, item.transform_state())
            )

    def _on_width_input_changed(self):
        if self._syncing:
            return
        try:
            width = float(self.main.width_input.text())
        except (TypeError, ValueError):
            return
        if width > 0:
            self._apply_size(width=width)

    def _on_height_input_changed(self):
        if self._syncing:
            return
        try:
            height = float(self.main.height_input.text())
        except (TypeError, ValueError):
            return
        if height > 0:
            self._apply_size(height=height)

    # --- z-order / delete / save ------------------------------------------
    def _on_bring_to_front_clicked(self):
        items = self._selected()
        if not items:
            return
        max_z = max((i.zValue() for i in self.viewer.svg_items), default=0.0)
        changes = []
        for item in items:
            old_z = item.zValue()
            new_z = min(SVG_Z_MAX, max_z + 0.01)
            item.setZValue(new_z)
            max_z = new_z
            changes.append((item, old_z, new_z))
        self._push(SvgZOrderCommand(self.viewer, changes))

    def _on_send_to_back_clicked(self):
        items = self._selected()
        if not items:
            return
        min_z = min((i.zValue() for i in self.viewer.svg_items), default=SVG_Z_MIN)
        changes = []
        for item in items:
            old_z = item.zValue()
            new_z = max(SVG_Z_MIN, min_z - 0.01)
            item.setZValue(new_z)
            min_z = new_z
            changes.append((item, old_z, new_z))
        self._push(SvgZOrderCommand(self.viewer, changes))

    def _on_delete_shape_clicked(self):
        items = self._selected()
        if not items:
            return
        for item in items:
            self.viewer.remove_svg_item(item)
        self._push(DeleteSvgItemsCommand(self.viewer, items))

    def _on_save_svg_clicked(self):
        items = self._selected()
        if not items:
            QtWidgets.QMessageBox.information(
                self.main, self.main.tr("Canvas"),
                self.main.tr("Nessuna forma SVG selezionata.")
            )
            return
        default_dir = os.path.abspath(os.path.join(
            os.path.dirname(__file__), '..', '..', 'resources', 'baloons'
        ))
        if not os.path.isdir(default_dir):
            default_dir = ""
        item = items[0]
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self.main, self.main.tr("Salva SVG"),
            os.path.join(default_dir, item.filename()),
            self.main.tr("SVG files (*.svg)"),
        )
        if not path:
            return
        try:
            item.save_to_file(path)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(
                self.main, self.main.tr("Canvas"), str(exc)
            )

    # --- sincronizzazione UI ----------------------------------------------
    def _ui_alive(self):
        """True se i widget della sidebar esistono ancora.

        Durante la chiusura della finestra Qt distrugge i figli C++ prima
        dell'oggetto Python: il segnale di selezione puo' quindi arrivare
        quando i campi W/H non sono piu' validi.
        """
        try:
            for name in (
                'width_input', 'height_input',
                'border_color_button', 'fill_color_button',
                'svg_border_width_selector',
            ):
                getattr(self.main, name).isEnabled()
        except (RuntimeError, AttributeError):
            return False
        return True

    def _on_svg_size_changed(self, width, height):
        """Aggiorna i campi W/H mentre la forma viene ridimensionata."""
        if self._syncing or not self._ui_alive():
            return
        self._syncing = True
        try:
            for field, value in (
                (self.main.width_input, width),
                (self.main.height_input, height),
            ):
                field.blockSignals(True)
                field.setText(f"{value:.1f}")
                field.blockSignals(False)
        except RuntimeError:
            pass
        finally:
            self._syncing = False

    def _disconnect_current_item(self):
        item = self._current_svg_item
        self._current_svg_item = None
        if item is None or not isValid(item):
            return
        try:
            item.sizeChanged.disconnect(self._on_svg_size_changed)
        except (RuntimeError, TypeError):
            pass

    def sync_shape_controls(self):
        """Allinea i controlli della sidebar alla forma selezionata."""
        if not self._ui_alive():
            self._disconnect_current_item()
            return
        items = self._selected()
        item = items[0] if len(items) == 1 else None

        if item is not self._current_svg_item:
            self._disconnect_current_item()
            if item is not None and not isValid(item):
                item = None
            self._current_svg_item = item
            if item is not None:
                try:
                    item.sizeChanged.connect(self._on_svg_size_changed)
                except RuntimeError:
                    self._current_svg_item = None
                    item = None

        self._syncing = True
        try:
            if item is None:
                self.main.width_input.blockSignals(True)
                self.main.height_input.blockSignals(True)
                self.main.width_input.clear()
                self.main.height_input.clear()
                self.main.width_input.blockSignals(False)
                self.main.height_input.blockSignals(False)
                self.main.width_input.setEnabled(False)
                self.main.height_input.setEnabled(False)
                return

            self.main.width_input.setEnabled(True)
            self.main.height_input.setEnabled(True)
            self.main.border_color_button.set_color(item._border_color)
            self.main.fill_color_button.set_color(item._fill_color)
            self.main.svg_border_width_selector.blockSignals(True)
            self.main.svg_border_width_selector.setCurrentText(
                f"{item._border_width:g}"
            )
            self.main.svg_border_width_selector.blockSignals(False)
            size = item.size()
            self.main.width_input.blockSignals(True)
            self.main.height_input.blockSignals(True)
            self.main.width_input.setText(f"{size.width():.1f}")
            self.main.height_input.setText(f"{size.height():.1f}")
            self.main.width_input.blockSignals(False)
            self.main.height_input.blockSignals(False)
        finally:
            self._syncing = False
