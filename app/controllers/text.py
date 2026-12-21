from __future__ import annotations

import os
import re
import copy
import numpy as np
from typing import TYPE_CHECKING

from PySide6 import QtCore, QtWidgets
from PySide6.QtGui import QColor, QTextCursor

from app.ui.dayu_widgets.message import MMessage
from app.ui.translation_editor_dialog import TranslationEditorDialog
from app.ui.commands.translation import TranslationBatchCommand
from app.ui.commands.textformat import TextFormatCommand
from app.ui.commands.box import AddTextItemCommand, ResizeBlocksCommand
from app.ui.commands.text_edit import TextEditCommand
from app.ui.canvas.text_item import TextBlockItem
from app.ui.canvas.text.text_item_properties import TextItemProperties

from modules.utils.textblock import TextBlock
from modules.rendering.render import TextRenderingSettings, manual_wrap, is_vertical_block, pyside_word_wrap
from modules.utils.pipeline_config import font_selected
from modules.utils.language_utils import get_language_code, get_layout_direction, is_no_space_lang
from modules.utils.language_utils import to_canonical_language_name
from modules.utils.image_utils import get_smart_text_color
from modules.utils.common_utils import is_close
from modules.utils.translator_utils import format_translations, is_renderable_translation
from app.controllers.text_centering import (
    block_center, centered_position, center_text_item_on_block,
    find_block_for_item,
)

if TYPE_CHECKING:
    from controller import ComicTranslate


# QTextDocument usa caratteri di separazione di paragrafo diversi da '\n'
# (a seconda della versione di Qt puo' essere U+2029). Rimuoviamo tutti.
_NEWLINE_RE = re.compile(r'[\r\n\u2028\u2029]+')


def normalize_newlines(text: str) -> str:
    """Sostituisce ogni sequenza di a capo con un singolo spazio."""
    if not text:
        return text
    return _NEWLINE_RE.sub(' ', text)


def _safe_float(value, fallback: float) -> float:
    """Parse tollerante per i combo editabili (testo vuoto o non numerico)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


class TextController:
    def __init__(self, main: ComicTranslate):
        self.main = main

        # List of widgets to block signals for during manual rendering
        self.widgets_to_block = [
            self.main.font_dropdown,
            self.main.font_size_dropdown,
            self.main.line_spacing_dropdown,
            self.main.block_font_color_button,
            self.main.outline_font_color_button,
            self.main.outline_width_dropdown,
            self.main.outline_checkbox
        ]
        self._text_change_timer = QtCore.QTimer(self.main)
        self._text_change_timer.setSingleShot(True)
        self._text_change_timer.setInterval(400)
        self._text_change_timer.timeout.connect(self._commit_pending_text_command)
        self._pending_text_command = None
        self._last_item_text = {}
        self._last_item_html = {}
        self._suspend_text_command = False
        self._is_updating_from_edit = False
        self._render_macro_stack = None

    def connect_text_item_signals(self, text_item: TextBlockItem, force_reconnect: bool = False):
        if getattr(text_item, "_ct_signals_connected", False) and not force_reconnect:
            return

        if force_reconnect:
            try:
                text_item.item_selected.disconnect(self.on_text_item_selected)
            except (TypeError, RuntimeError):
                pass
            try:
                text_item.item_deselected.disconnect(self.on_text_item_deselected)
            except (TypeError, RuntimeError):
                pass
            if hasattr(text_item, "_ct_text_changed_slot"):
                try:
                    text_item.text_changed.disconnect(text_item._ct_text_changed_slot)
                except (TypeError, RuntimeError):
                    pass
            try:
                text_item.text_highlighted.disconnect(self.set_values_from_highlight)
            except (TypeError, RuntimeError):
                pass
            try:
                text_item.change_undo.disconnect(self.main.rect_item_ctrl.rect_change_undo)
            except (TypeError, RuntimeError):
                pass
            try:
                text_item.resize_widened.disconnect(self.on_resize_widened)
            except (TypeError, RuntimeError):
                pass

        if not hasattr(text_item, "_ct_text_changed_slot"):
            text_item._ct_text_changed_slot = (
                lambda text, ti=text_item: self.update_text_block_from_item(ti, text)
            )

        text_item.item_selected.connect(self.on_text_item_selected)
        text_item.item_deselected.connect(self.on_text_item_deselected)
        text_item.text_changed.connect(text_item._ct_text_changed_slot)
        text_item.text_highlighted.connect(self.set_values_from_highlight)
        text_item.change_undo.connect(self.main.rect_item_ctrl.rect_change_undo)
        text_item.resize_widened.connect(self.on_resize_widened)
        self._last_item_text[text_item] = text_item.toPlainText()
        self._last_item_html[text_item] = text_item.document().toHtml()
        text_item._ct_signals_connected = True

    def clear_text_edits(self):
        self.main.curr_tblock = None
        self.main.curr_tblock_item = None
        self.main.s_text_edit.clear()
        self.main.t_text_edit.clear()

    def select_all_text_items(self) -> int:
        """Seleziona tutte le caselle di testo rilevate (come CTRL+click su ognuna)."""
        viewer = self.main.image_viewer
        if not viewer.hasPhoto():
            MMessage.info(
                text="Non ci sono caselle di testo rilevate da selezionare.",
                parent=self.main,
                duration=3,
                closable=True,
            )
            return 0

        viewer.deselect_all()
        selected = []
        for item in list(viewer.text_items):
            try:
                from shiboken6 import isValid
                if not isValid(item) or item.scene() is None:
                    continue
            except (RuntimeError, ImportError):
                continue
            # Include anche le caselle libere create con "Tastiera": non
            # hanno un blocco OCR associato ma sono comunque text item.
            item.selected = True
            item.setSelected(True)
            selected.append(item)

        count = len(selected)
        if not count:
            MMessage.info(
                text="Non ci sono caselle di testo rilevate da selezionare.",
                parent=self.main,
                duration=3,
                closable=True,
            )
            return 0

        # Multi-selezione: nessun blocco corrente, come nella v2.
        self.main.curr_tblock = None
        self.main.curr_tblock_item = None
        label = f"[{count} caselle selezionate]"
        for edit in (self.main.s_text_edit, self.main.t_text_edit):
            edit.blockSignals(True)
            edit.setPlainText(label)
            edit.blockSignals(False)
        return count

    def insert_text_box_at(self, scene_pos):
        """Tastiera: crea una casella di testo libera nel punto cliccato.

        La casella nasce con le impostazioni correnti di Carattere, gia'
        in editing con il segnaposto selezionato, e viene aggiunta alla pila
        undo con un solo passo.
        """
        viewer = self.main.image_viewer
        if not viewer.hasPhoto() or not font_selected(self.main):
            return

        settings = self.render_settings()
        font_size = _safe_float(self.main.font_size_dropdown.currentText(), 20.0)
        if font_size <= 0:
            font_size = 20.0

        # Stesse caratteristiche della casella renderizzata: allineamento
        # scelto nella sezione Carattere e contorno con i suoi parametri.
        alignment = self.main.button_to_alignment.get(
            settings.alignment_id, QtCore.Qt.AlignmentFlag.AlignCenter
        )
        outline_enabled = bool(settings.outline)
        outline_color = (
            QColor(settings.outline_color)
            if outline_enabled and settings.outline_color else None
        )
        outline_width = _safe_float(settings.outline_width, 1.0)

        properties = TextItemProperties(
            text="testo qui",
            font_family=settings.font_family,
            font_size=font_size,
            text_color=QColor(settings.color),
            alignment=alignment,
            line_spacing=_safe_float(settings.line_spacing, 1.2),
            outline_color=outline_color,
            outline_width=outline_width,
            outline=outline_enabled,
            bold=settings.bold,
            italic=settings.italic,
            underline=settings.underline,
            direction=settings.direction,
            position=(scene_pos.x(), scene_pos.y()),
        )

        item = viewer.add_text_item(properties)
        # `add_text_item` memorizza gli attributi ma non li applica al
        # QTextDocument: senza questa chiamata il segnaposto resta con font,
        # colore, contorno e B/I/U di default (e l'aspetto cambia dopo un
        # save/reload o un undo/redo, quando l'item viene ricreato via HTML).
        item.set_plain_text("testo qui")
        # `update_text_format` salta il colore globale quando `toHtml()` contiene
        # tag (Qt li genera sempre): lo riapplichiamo con una selezione attiva,
        # cosi' il documento riceve il colore della sezione Carattere.
        cursor = item.textCursor()
        cursor.select(cursor.SelectionType.Document)
        item.setTextCursor(cursor)
        item.set_color(QColor(settings.color))
        cursor.clearSelection()
        item.setTextCursor(cursor)
        try:
            natural_width = max(0.0, item.document().size().width())
        except Exception:
            natural_width = 0.0
        # Larghezza minima: le maniglie di ridimensionamento restano
        # afferrabili anche con il solo segnaposto. Va riapplicata DOPO
        # `set_plain_text`, che richiama `update_text_width()`.
        item.setTextWidth(max(natural_width, 200.0))

        self.main.push_command(AddTextItemCommand(self.main, item))
        item.enter_editing_mode()
        cursor = item.textCursor()
        cursor.select(cursor.SelectionType.Document)
        item.setTextCursor(cursor)
        # Aggiorna TARGET, pulsanti di formattazione e blocco corrente.
        item.item_selected.emit(item)
        self.main.set_tool(None)
        self.main.mark_project_dirty()
        self.main.mark_current_page_blocks_edited()
        self._persist_image_state_safe()

    def on_blk_rendered(self, text: str, font_size: int, blk: TextBlock, image_path: str):
        if not self.main.webtoon_mode:
            if self.main.curr_img_idx < 0 or self.main.curr_img_idx >= len(self.main.image_files):
                return
            current_file = self.main.image_files[self.main.curr_img_idx]
            if os.path.normcase(current_file) != os.path.normcase(image_path):
                return

        if not self.main.image_viewer.hasPhoto():
            print("No main image to add to.")
            return

        target_lang = self.main.lang_mapping.get(self.main.t_combo.currentText(), None)
        trg_lng_cd = get_language_code(target_lang)

        render_settings = self.render_settings()
        font_family = render_settings.font_family
        text_color_str = render_settings.color
        text_color = QColor(text_color_str)

        # Smart Color Override
        text_color = get_smart_text_color(blk.font_color, text_color)

        id = render_settings.alignment_id
        alignment = self.main.button_to_alignment[id]
        line_spacing = float(render_settings.line_spacing)
        outline_color_str = render_settings.outline_color
        outline_color = QColor(outline_color_str) if self.main.outline_checkbox.isChecked() else None
        outline_width = float(render_settings.outline_width)
        bold = render_settings.bold
        italic = render_settings.italic
        underline = render_settings.underline
        direction = render_settings.direction
        vertical = is_vertical_block(blk, trg_lng_cd)

        properties = TextItemProperties(
            text=text,
            font_family=font_family,
            font_size=font_size,
            text_color=text_color,
            alignment=alignment,
            line_spacing=line_spacing,
            outline_color=outline_color,
            outline_width=outline_width,
            bold=bold,
            italic=italic,
            underline=underline,
            direction=direction,
            position=(blk.xyxy[0], blk.xyxy[1]),
            rotation=blk.angle,
            vertical=vertical,
            block_center=block_center(blk),
        )

        text_item = self.main.image_viewer.add_text_item(properties)
        text_item.set_plain_text(text)
        # Centratura automatica a fine rendering (come nella v2).
        center_text_item_on_block(text_item, blk)

        # Il pulsante "Nascondi/Mostra Testo" diventa disponibile quando
        # vengono create le caselle (come nella v2).
        if hasattr(self.main, "toggle_text_boxes_button"):
            self.main.toggle_text_boxes_button.setEnabled(True)
            self.main.sync_toggle_text_boxes_label()
        if hasattr(self.main, "center_text_button"):
            self.main.center_text_button.setEnabled(True)

        # Update or append the block in the main controller's blk_list
        existing_idx = next(
            (
                i for i, b in enumerate(self.main.blk_list)
                if is_close(b.xyxy[0], blk.xyxy[0], 5) and is_close(b.xyxy[1], blk.xyxy[1], 5)
                and is_close(b.angle, blk.angle, 1)
            ),
            None
        )
        if existing_idx is not None:
            self.main.blk_list[existing_idx] = blk
        else:
            self.main.blk_list.append(blk)

        command = AddTextItemCommand(self.main, text_item)
        self.main.push_command(command)

    def on_text_item_selected(self, text_item: TextBlockItem):
        self._commit_pending_text_command()
        self.main.curr_tblock_item = text_item
        self._last_item_text[text_item] = text_item.toPlainText()
        self._last_item_html[text_item] = text_item.document().toHtml()

        self.main.curr_tblock = find_block_for_item(
            text_item, self.main.blk_list
        )

        # Update both s_text_edit and t_text_edit
        if self.main.curr_tblock:
            self.main.s_text_edit.blockSignals(True)
            self.main.s_text_edit.setPlainText(self.main.curr_tblock.text)
            self.main.s_text_edit.blockSignals(False)

        self.main.t_text_edit.blockSignals(True)
        self.main.t_text_edit.setPlainText(text_item.toPlainText())
        self.main.t_text_edit.blockSignals(False)

        self.set_values_for_blk_item(text_item)

    def on_text_item_deselected(self):
        self._commit_pending_text_command()
        selected_items = self.main.image_viewer.get_selected_text_items()
        if selected_items:
            if self.main.curr_tblock_item not in selected_items:
                self.on_text_item_selected(selected_items[-1])
            return
        self.clear_text_edits()

    def _selected_text_items(self) -> list[TextBlockItem]:
        selected_items = self.main.image_viewer.get_selected_text_items()
        if selected_items:
            return selected_items
        return [self.main.curr_tblock_item] if self.main.curr_tblock_item else []

    def _apply_format_to_selected(self, macro_name: str, apply_fn):
        items = self._selected_text_items()
        if not items:
            return

        commands = []
        for item in items:
            command = TextFormatCommand(self.main.image_viewer, item)
            apply_fn(item)
            command.finalize_new_state()
            commands.append(command)

        stack = self.main.undo_group.activeStack()
        if stack is None:
            return

        if len(commands) > 1:
            stack.beginMacro(macro_name)
        try:
            for command in commands:
                stack.push(command)
        finally:
            if len(commands) > 1:
                stack.endMacro()

        if self.main.curr_tblock_item in items:
            self.set_values_for_blk_item(self.main.curr_tblock_item)

    def update_text_block(self):
        if self.main.curr_tblock:
            self.main.curr_tblock.text = self.main.s_text_edit.toPlainText()
            self.main.curr_tblock.translation = self.main.t_text_edit.toPlainText()
            self.main.mark_project_dirty()

    def update_text_block_from_edit(self):
        self._is_updating_from_edit = True
        try:
            new_text = self.main.t_text_edit.toPlainText()
            old_translation = None
            old_item_text = None
            if self.main.curr_tblock:
                old_translation = self.main.curr_tblock.translation
                self.main.curr_tblock.translation = new_text

            if self.main.curr_tblock_item and self.main.curr_tblock_item in self.main.image_viewer._scene.items():
                old_item_text = self.main.curr_tblock_item.toPlainText()
                cursor_position = self.main.t_text_edit.textCursor().position()
                self._apply_text_item_text_delta(self.main.curr_tblock_item, new_text)

                # Restore cursor position
                cursor = self.main.t_text_edit.textCursor()
                cursor.setPosition(cursor_position)
                self.main.t_text_edit.setTextCursor(cursor)

            # Persist subito così l'esportazione CBZ/ZIP/PDF (che legge da
            # image_states) vede la modifica fatta dalla barra laterale.
            self._persist_image_state_safe()
            if (old_translation is None or old_translation == new_text) and (
                old_item_text is None or old_item_text == new_text
            ):
                return
        finally:
            self._is_updating_from_edit = False

    def update_text_block_from_item(self, text_item: TextBlockItem, new_text: str):
        if self._suspend_text_command:
            return
        blk = self._find_text_block_for_item(text_item)
        if blk:
            blk.translation = new_text

        # Persist immediatamente su image_states: l'esportazione CBZ/ZIP/PDF
        # ricostruisce le pagine da image_states (non dalla scena live), quindi
        # senza questo passaggio una modifica al testo fatta sulla scena andrebbe
        # persa se l'export avviene prima che il comando differito (400ms) venga
        # committato.
        self._persist_image_state_safe()

        if self.main.curr_tblock_item == text_item and not self._is_updating_from_edit:
            self.main.curr_tblock = blk
            self.main.t_text_edit.blockSignals(True)
            self.main.t_text_edit.setPlainText(new_text)
            self.main.t_text_edit.blockSignals(False)

        self._schedule_text_change_command(text_item, new_text, blk)

    def _apply_text_item_text_delta(self, text_item: TextBlockItem, new_text: str):
        old_text = text_item.toPlainText()
        if old_text == new_text:
            return

        prefix = 0
        max_prefix = min(len(old_text), len(new_text))
        while prefix < max_prefix and old_text[prefix] == new_text[prefix]:
            prefix += 1

        suffix = 0
        max_suffix = min(len(old_text) - prefix, len(new_text) - prefix)
        while suffix < max_suffix and old_text[-(suffix + 1)] == new_text[-(suffix + 1)]:
            suffix += 1

        old_mid_end = len(old_text) - suffix
        new_mid_end = len(new_text) - suffix
        old_mid = old_text[prefix:old_mid_end]
        new_mid = new_text[prefix:new_mid_end]

        doc = text_item.document()
        cursor = QTextCursor(doc)
        insert_format = None

        if old_text:
            if prefix < len(old_text):
                cursor.setPosition(prefix)
                insert_format = cursor.charFormat()
            elif prefix > 0:
                cursor.setPosition(prefix - 1)
                insert_format = cursor.charFormat()

        cursor.beginEditBlock()
        if old_mid:
            cursor.setPosition(prefix)
            cursor.setPosition(prefix + len(old_mid), QTextCursor.KeepAnchor)
            cursor.removeSelectedText()
        if new_mid:
            cursor.setPosition(prefix)
            if insert_format is not None:
                cursor.setCharFormat(insert_format)
            cursor.insertText(new_mid)
        cursor.endEditBlock()

    def save_src_trg(self):
        source_lang = to_canonical_language_name(self.main.s_combo.currentText(), self.main.lang_mapping)
        target_lang = to_canonical_language_name(self.main.t_combo.currentText(), self.main.lang_mapping)
        
        if self.main.curr_img_idx >= 0:
            current_file = self.main.image_files[self.main.curr_img_idx]
            self.main.image_states[current_file]['source_lang'] = source_lang
            self.main.image_states[current_file]['target_lang'] = target_lang

        target_en = self.main.lang_mapping.get(target_lang, target_lang)
        t_direction = get_layout_direction(target_en)
        t_text_option = self.main.t_text_edit.document().defaultTextOption()
        t_text_option.setTextDirection(t_direction)
        self.main.t_text_edit.document().setDefaultTextOption(t_text_option)

        if self.main.curr_img_idx >= 0:
            self.main.mark_project_dirty()

    def set_src_trg_all(self):
        source_lang = to_canonical_language_name(self.main.s_combo.currentText(), self.main.lang_mapping)
        target_lang = to_canonical_language_name(self.main.t_combo.currentText(), self.main.lang_mapping)
        for image_path in self.main.image_files:
            self.main.image_states[image_path]['source_lang'] = source_lang
            self.main.image_states[image_path]['target_lang'] = target_lang
        if self.main.image_files:
            self.main.mark_project_dirty()

    def change_all_blocks_size(self, diff: int):
        if len(self.main.blk_list) == 0:
            return
        self.main.mark_current_page_blocks_edited()
        command = ResizeBlocksCommand(self.main, self.main.blk_list, diff)
        stack = self.main.undo_group.activeStack()
        if stack:
            stack.push(command)
        else:
            command.redo()
            self.main.mark_project_dirty()

    def _find_text_block_for_item(self, text_item: TextBlockItem) -> TextBlock | None:
        return find_block_for_item(text_item, self.main.blk_list)

    def _schedule_text_change_command(self, text_item: TextBlockItem, new_text: str, blk: TextBlock | None):
        if self._suspend_text_command:
            return

        pending = self._pending_text_command
        if pending and pending['item'] is not text_item:
            self._commit_pending_text_command()
            pending = None

        new_html = text_item.document().toHtml()
        if pending is None:
            old_text = self._last_item_text.get(text_item, new_text)
            old_html = self._last_item_html.get(text_item, new_html)
            if old_text == new_text:
                self._last_item_text[text_item] = new_text
                self._last_item_html[text_item] = new_html
                return
            pending = {
                'item': text_item,
                'old_text': old_text,
                'new_text': new_text,
                'old_html': old_html,
                'new_html': new_html,
                'blk': blk,
            }
            self._pending_text_command = pending
        else:
            pending['new_text'] = new_text
            pending['new_html'] = new_html
            pending['blk'] = blk

        self._last_item_text[text_item] = new_text
        self._last_item_html[text_item] = new_html
        self._text_change_timer.start()

    def _commit_pending_text_command(self):
        if not self._pending_text_command:
            return
        self._text_change_timer.stop()
        pending = self._pending_text_command
        self._pending_text_command = None

        if pending['old_text'] == pending['new_text']:
            return

        command = TextEditCommand(
            self.main,
            pending['item'],
            pending['old_text'],
            pending['new_text'],
            old_html=pending.get('old_html'),
            new_html=pending.get('new_html'),
            blk=pending['blk']
        )
        stack = self.main.undo_group.activeStack()
        if stack:
            stack.push(command)
        else:
            command.redo()
            self.main.mark_project_dirty()

    def _persist_image_state_safe(self) -> None:
        """Salva lo stato della pagina corrente senza far mai fallire l'editing.

        Il salvataggio è una pura operazione di persistenza: un suo errore
        (indice fuori intervallo, scena assente, ...) non deve interrompere
        lo slot che sta applicando la modifica di testo.
        """
        try:
            self.main.image_ctrl.save_current_image_state()
        except Exception as exc:
            print(f"[text] save_current_image_state non riuscita: {exc!r}")

    def apply_text_from_command(self, text_item: TextBlockItem, text: str,
                                html: str | None = None, blk: TextBlock | None = None):
        self._suspend_text_command = True
        try:
            if text_item and text_item in self.main.image_viewer._scene.items():
                if html is not None:
                    if text_item.document().toHtml() != html:
                        text_item.document().setHtml(html)
                elif text_item.toPlainText() != text:
                    text_item.set_plain_text(text)
            if blk is None:
                blk = self._find_text_block_for_item(text_item)
            if blk:
                blk.translation = text
            if self.main.curr_tblock_item == text_item:
                self.main.curr_tblock = blk
                # Only update if the text is actually different to avoid cursor reset
                if self.main.t_text_edit.toPlainText() != text:
                    self.main.t_text_edit.blockSignals(True)
                    self.main.t_text_edit.setPlainText(text)
                    self.main.t_text_edit.blockSignals(False)
        finally:
            self._suspend_text_command = False
        if text_item:
            self._last_item_text[text_item] = text
            self._last_item_html[text_item] = text_item.document().toHtml()

        # Mantieni image_states sincronizzato con la scena live subito dopo
        # ogni modifica al testo. L'esportazione CBZ/ZIP/PDF (e "salva tutte")
        # ricostruisce le pagine da image_states, mentre il salvataggio
        # immagine singola renderizza la scena live: senza questo passaggio
        # la correzione di una casella di testo andrebbe persa in export.
        if text_item:
            self._persist_image_state_safe()

    # Formatting actions
    def on_font_dropdown_change(self, font_family: str):
        if self._selected_text_items() and font_family:
            font_size = _safe_float(self.main.font_size_dropdown.currentText(), 20.0)
            self._apply_format_to_selected(
                "change_text_font",
                lambda item: item.set_font(font_family, font_size),
            )

    def on_font_size_change(self, font_size: str):
        if self._selected_text_items() and font_size:
            size = _safe_float(font_size, 20.0)
            self._apply_format_to_selected(
                "change_text_font_size",
                lambda item: item.set_font_size(size),
            )

    def on_line_spacing_change(self, line_spacing: str):
        if self._selected_text_items() and line_spacing:
            spacing = _safe_float(line_spacing, 1.2)
            self._apply_format_to_selected(
                "change_line_spacing",
                lambda item: item.set_line_spacing(spacing),
            )

    def on_font_color_change(self):
        font_color = self.main.get_color()
        if font_color and font_color.isValid():
            self.main.block_font_color_button.setStyleSheet(
                f"background-color: {font_color.name()}; border: none; border-radius: 5px;"
            )
            self.main.block_font_color_button.setProperty('selected_color', font_color.name())
            if self._selected_text_items():
                self._apply_format_to_selected(
                    "change_text_color",
                    lambda item: item.set_color(font_color),
                )

    def left_align(self):
        self._apply_format_to_selected(
            "change_alignment",
            lambda item: item.set_alignment(QtCore.Qt.AlignmentFlag.AlignLeft),
        )

    def center_align(self):
        self._apply_format_to_selected(
            "change_alignment",
            lambda item: item.set_alignment(QtCore.Qt.AlignmentFlag.AlignCenter),
        )

    def right_align(self):
        self._apply_format_to_selected(
            "change_alignment",
            lambda item: item.set_alignment(QtCore.Qt.AlignmentFlag.AlignRight),
        )

    def center_all_text(self):
        """Centra tutte le caselle di testo della pagina sui rispettivi balloon."""
        moves = []
        for text_item in list(self.main.image_viewer.text_items):
            blk = find_block_for_item(text_item, self.main.blk_list)
            if blk is None:
                continue
            old, new = center_text_item_on_block(text_item, blk)
            if old != new:
                moves.append({'item': text_item, 'old': old, 'new': new})

        if moves:
            from app.ui.commands.text_centering import TextItemsPositionCommand
            self.main.push_command(
                TextItemsPositionCommand(
                    moves, controller=self.main, text="Centra testi"
                )
            )
            self.main.mark_project_dirty()

    def open_translation_editor(self):
        """Apre il popup 'La Traduzione' con le traduzioni di TUTTE le pagine."""
        entries = []
        viewer = self.main.image_viewer
        files = self.main.image_files or []
        try:
            idx = self.main.curr_img_idx
            current_file = files[idx] if 0 <= idx < len(files) else None
        except (TypeError, ValueError):
            current_file = None

        for page_number, file_path in enumerate(files, start=1):
            state = self.main.image_states.get(file_path, {}) or {}
            if file_path is not None and current_file is not None and \
                    os.path.normcase(file_path) == os.path.normcase(current_file):
                # Pagina visibile: usa le caselle in scena + blk_list corrente.
                page_blocks = []
                seen = set()
                for item in viewer.text_items:
                    blk = find_block_for_item(item, self.main.blk_list)
                    if blk is None or id(blk) in seen:
                        continue
                    seen.add(id(blk))
                    page_blocks.append(blk)
                for blk in self.main.blk_list:
                    if id(blk) not in seen:
                        seen.add(id(blk))
                        page_blocks.append(blk)
            else:
                page_blocks = state.get('blk_list') or state.get('text_blocks') or []

            page_label = f"{self.main.tr('Page')} {page_number}"
            for blk in page_blocks:
                entries.append((page_label, file_path, blk))

        if not entries:
            QtWidgets.QMessageBox.information(
                self.main,
                self.main.tr("Nessun blocco"),
                self.main.tr("Nessun blocco di testo rilevato."),
            )
            return

        dialog = TranslationEditorDialog(entries, self.main)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return

        changes = dialog.changes()
        if not changes:
            return
        self.main.push_command(TranslationBatchCommand(changes, self.main))

        # Aggiorna il campo TARGET se il blocco corrente e' stato modificato.
        current = self.main.curr_tblock
        if current is not None:
            self.main.t_text_edit.blockSignals(True)
            self.main.t_text_edit.setPlainText(
                str(getattr(current, 'translation', '') or '')
            )
            self.main.t_text_edit.blockSignals(False)

    def bold(self):
        state = self.main.bold_button.isChecked()
        self._apply_format_to_selected(
            "change_bold",
            lambda item: item.set_bold(state),
        )

    def italic(self):
        state = self.main.italic_button.isChecked()
        self._apply_format_to_selected(
            "change_italic",
            lambda item: item.set_italic(state),
        )

    def underline(self):
        state = self.main.underline_button.isChecked()
        self._apply_format_to_selected(
            "change_underline",
            lambda item: item.set_underline(state),
        )

    # Rimozione degli a capo dal campo TARGET -----------------------------
    def _remove_newlines_from_item(self, text_item: TextBlockItem) -> bool:
        """Toglie tutti gli a capo dal testo di una casella (e dal suo blocco)."""
        old_text = text_item.toPlainText()
        new_text = normalize_newlines(old_text)
        if new_text == old_text:
            return False

        # Delta basato sul documento: conserva il Grassetto/Corsivo/Sottolineato
        # applicato alle parti di testo che non vengono modificate.
        self._apply_text_item_text_delta(text_item, new_text)
        self.update_text_block_from_item(text_item, new_text)
        return True

    def remove_newlines_from_target(self):
        """Pulsante 'a capo': pulisce il testo TARGET delle caselle selezionate."""
        items = self._selected_text_items()
        if not items:
            # Nessuna casella selezionata: agisce comunque sul campo TARGET.
            edit = self.main.t_text_edit
            old_text = edit.toPlainText()
            new_text = normalize_newlines(old_text)
            if new_text == old_text:
                return
            edit.blockSignals(True)
            edit.setPlainText(new_text)
            edit.blockSignals(False)
            if self.main.curr_tblock:
                self.main.curr_tblock.translation = new_text
            self.main.mark_project_dirty()
            return

        stack = self.main.undo_group.activeStack()
        macro = bool(stack) and len(items) > 1
        changed = False
        try:
            if macro:
                stack.beginMacro("remove_newlines")
            for item in items:
                if item and item in self.main.image_viewer._scene.items():
                    changed = self._remove_newlines_from_item(item) or changed
            if changed:
                self._commit_pending_text_command()
        finally:
            if macro:
                stack.endMacro()
        if changed:
            self.main.mark_project_dirty()

    def on_resize_widened(self, text_item: TextBlockItem):
        """Allargando una casella si tolgono automaticamente tutti gli a capo."""
        if self._remove_newlines_from_item(text_item):
            self._commit_pending_text_command()
            self.main.mark_project_dirty()

    def on_outline_color_change(self):
        outline_color = self.main.get_color()
        if outline_color and outline_color.isValid():
            self.main.outline_font_color_button.setStyleSheet(
                f"background-color: {outline_color.name()}; border: none; border-radius: 5px;"
            )
            self.main.outline_font_color_button.setProperty('selected_color', outline_color.name())
            if self._selected_text_items() and self.main.outline_checkbox.isChecked():
                outline_width = _safe_float(self.main.outline_width_dropdown.currentText(), 1.0)
                self._apply_format_to_selected(
                    "change_outline_color",
                    lambda item: item.set_outline(outline_color, outline_width),
                )

    def on_outline_width_change(self, outline_width):
        if self._selected_text_items() and self.main.outline_checkbox.isChecked():
            width = _safe_float(self.main.outline_width_dropdown.currentText(), 1.0)
            color_str = self.main.outline_font_color_button.property('selected_color')
            color = QColor(color_str)
            self._apply_format_to_selected(
                "change_outline_width",
                lambda item: item.set_outline(color, width),
            )

    def toggle_outline_settings(self, state):
        enabled = state == 2
        if not self._selected_text_items():
            return
        if not enabled:
            self._apply_format_to_selected(
                "change_outline_settings",
                lambda item: item.set_outline(None, None),
            )
            return
        width = _safe_float(self.main.outline_width_dropdown.currentText(), 1.0)
        color_str = self.main.outline_font_color_button.property('selected_color')
        color = QColor(color_str)
        self._apply_format_to_selected(
            "change_outline_settings",
            lambda item: item.set_outline(color, width),
        )

    # Widget helpers
    def block_text_item_widgets(self, widgets):
        # Block signals
        for widget in widgets:
            widget.blockSignals(True)

        # Block Signals is buggy for these, so use disconnect/connect
        self.main.bold_button.clicked.disconnect(self.bold)
        self.main.italic_button.clicked.disconnect(self.italic)
        self.main.underline_button.clicked.disconnect(self.underline)

        self.main.alignment_tool_group.get_button_group().buttons()[0].clicked.disconnect(self.left_align)
        self.main.alignment_tool_group.get_button_group().buttons()[1].clicked.disconnect(self.center_align)
        self.main.alignment_tool_group.get_button_group().buttons()[2].clicked.disconnect(self.right_align)

    def unblock_text_item_widgets(self, widgets):
        # Unblock signals
        for widget in widgets:
            widget.blockSignals(False)

        self.main.bold_button.clicked.connect(self.bold)
        self.main.italic_button.clicked.connect(self.italic)
        self.main.underline_button.clicked.connect(self.underline)

        self.main.alignment_tool_group.get_button_group().buttons()[0].clicked.connect(self.left_align)
        self.main.alignment_tool_group.get_button_group().buttons()[1].clicked.connect(self.center_align)
        self.main.alignment_tool_group.get_button_group().buttons()[2].clicked.connect(self.right_align)

    def set_values_for_blk_item(self, text_item: TextBlockItem):

        self.block_text_item_widgets(self.widgets_to_block)

        try:
            # Set values
            self.main.set_font(text_item.font_family)
            self.main.font_size_dropdown.setCurrentText(str(int(text_item.font_size)))

            self.main.line_spacing_dropdown.setCurrentText(str(text_item.line_spacing))

            self.main.block_font_color_button.setStyleSheet(
                f"background-color: {text_item.text_color.name()}; border: none; border-radius: 5px;"
            )
            self.main.block_font_color_button.setProperty('selected_color', text_item.text_color.name())

            if text_item.outline_color is not None:
                self.main.outline_font_color_button.setStyleSheet(
                    f"background-color: {text_item.outline_color.name()}; border: none; border-radius: 5px;"
                )
                self.main.outline_font_color_button.setProperty('selected_color', text_item.outline_color.name())
            else:
                self.main.outline_font_color_button.setStyleSheet(
                    "background-color: white; border: none; border-radius: 5px;"
                )
                self.main.outline_font_color_button.setProperty('selected_color', '#ffffff')

            self.main.outline_width_dropdown.setCurrentText(str(text_item.outline_width))
            self.main.outline_checkbox.setChecked(text_item.outline)

            self.main.bold_button.setChecked(text_item.bold)
            self.main.italic_button.setChecked(text_item.italic)
            self.main.underline_button.setChecked(text_item.underline)

            alignment_to_button = {
                QtCore.Qt.AlignmentFlag.AlignLeft: 0,
                QtCore.Qt.AlignmentFlag.AlignCenter: 1,
                QtCore.Qt.AlignmentFlag.AlignRight: 2,
            }

            alignment = text_item.alignment
            button_group = self.main.alignment_tool_group.get_button_group()

            if alignment in alignment_to_button:
                button_index = alignment_to_button[alignment]
                button_group.buttons()[button_index].setChecked(True)

        finally:
            self.unblock_text_item_widgets(self.widgets_to_block)

    def set_values_from_highlight(self, item_highlighted = None):

        self.block_text_item_widgets(self.widgets_to_block)

        # Attributes
        font_family = item_highlighted['font_family']
        font_size = item_highlighted['font_size']
        text_color =  item_highlighted['text_color']

        outline_color = item_highlighted['outline_color']
        outline_width =  item_highlighted['outline_width']
        outline = item_highlighted['outline']

        bold = item_highlighted['bold']
        italic =  item_highlighted['italic']
        underline = item_highlighted['underline']

        alignment = item_highlighted['alignment']

        try:
            # Set values
            self.main.set_font(font_family) if font_family else None
            self.main.font_size_dropdown.setCurrentText(str(int(font_size))) if font_size else None

            if text_color is not None:
                self.main.block_font_color_button.setStyleSheet(
                    f"background-color: {text_color}; border: none; border-radius: 5px;"
                )
                self.main.block_font_color_button.setProperty('selected_color', text_color)

            if outline_color is not None:
                self.main.outline_font_color_button.setStyleSheet(
                    f"background-color: {outline_color}; border: none; border-radius: 5px;"
                )
                self.main.outline_font_color_button.setProperty('selected_color', outline_color)
            else:
                self.main.outline_font_color_button.setStyleSheet(
                    "background-color: white; border: none; border-radius: 5px;"
                )
                self.main.outline_font_color_button.setProperty('selected_color', '#ffffff')

            self.main.outline_width_dropdown.setCurrentText(str(outline_width)) if outline_width else None
            self.main.outline_checkbox.setChecked(outline)

            self.main.bold_button.setChecked(bold)
            self.main.italic_button.setChecked(italic)
            self.main.underline_button.setChecked(underline)

            alignment_to_button = {
                QtCore.Qt.AlignmentFlag.AlignLeft: 0,
                QtCore.Qt.AlignmentFlag.AlignCenter: 1,
                QtCore.Qt.AlignmentFlag.AlignRight: 2,
            }

            button_group = self.main.alignment_tool_group.get_button_group()

            if alignment in alignment_to_button:
                button_index = alignment_to_button[alignment]
                button_group.buttons()[button_index].setChecked(True)

        finally:
            self.unblock_text_item_widgets(self.widgets_to_block)

    # Rendering
    def _begin_render_macro(self):
        if self._render_macro_stack is not None:
            return

        stack = self.main.undo_group.activeStack()
        if stack is None:
            return

        stack.beginMacro("render_text")
        self._render_macro_stack = stack

    def _end_render_macro(self):
        stack = self._render_macro_stack
        self._render_macro_stack = None
        if stack is None:
            return

        try:
            stack.endMacro()
        except RuntimeError:
            pass

    def _handle_render_error(self, error_tuple: tuple):
        self._end_render_macro()
        self.main.default_error_handler(error_tuple)

    def render_text(self):
        selected_paths = self.main.get_selected_page_paths()
        if self.main.image_viewer.hasPhoto() and len(selected_paths) > 1:
            self.main.set_tool(None)
            if not font_selected(self.main):
                return
            self.clear_text_edits()
            self.main.loading.setVisible(True)
            self.main.disable_hbutton_group()

            context = self.main.manual_workflow_ctrl._prepare_multi_page_context(selected_paths)
            render_settings = self.render_settings()
            upper = render_settings.upper_case
            line_spacing = float(self.main.line_spacing_dropdown.currentText())
            font_family = self.main.font_dropdown.currentText()
            outline_width = float(self.main.outline_width_dropdown.currentText())
            bold = self.main.bold_button.isChecked()
            italic = self.main.italic_button.isChecked()
            underline = self.main.underline_button.isChecked()
            align_id = self.main.alignment_tool_group.get_dayu_checked()
            alignment = self.main.button_to_alignment[align_id]
            direction = render_settings.direction
            max_font_size = int(self.main.max_font_spinbox.value())
            min_font_size = int(self.main.min_font_spinbox.value())
            setting_font_color = QColor(render_settings.color)
            outline_color = (
                QColor(render_settings.outline_color)
                if render_settings.outline
                else None
            )

            def render_selected_pages() -> set[str]:
                updated_paths: set[str] = set()
                target_lang_fallback = self.main.t_combo.currentText()
                for file_path in selected_paths:
                    state = self.main.image_states.get(file_path, {})
                    blk_list = state.get("blk_list", [])
                    if not blk_list:
                        continue

                    target_lang = state.get("target_lang", target_lang_fallback)
                    target_lang_en = self.main.lang_mapping.get(target_lang, None)
                    trg_lng_cd = get_language_code(target_lang_en)
                    format_translations(blk_list, trg_lng_cd, upper_case=upper)

                    viewer_state = state.setdefault("viewer_state", {})
                    existing_text_items = list(viewer_state.get("text_items_state", []))
                    existing_keys = {
                        (
                            int(item.get("position", (0, 0))[0]),
                            int(item.get("position", (0, 0))[1]),
                            float(item.get("rotation", 0)),
                        )
                        for item in existing_text_items
                    }

                    new_text_items_state = []
                    for blk in blk_list:
                        blk_key = (int(blk.xyxy[0]), int(blk.xyxy[1]), float(blk.angle))
                        if blk_key in existing_keys:
                            continue

                        x1, y1, block_width, block_height = blk.xywh
                        translation = blk.translation
                        if not is_renderable_translation(translation):
                            continue

                        vertical = is_vertical_block(blk, trg_lng_cd)
                        wrapped, font_size, rendered_width, rendered_height = pyside_word_wrap(
                            translation,
                            font_family,
                            block_width,
                            block_height,
                            line_spacing,
                            outline_width,
                            bold,
                            italic,
                            underline,
                            alignment,
                            direction,
                            max_font_size,
                            min_font_size,
                            vertical,
                            is_no_space_lang(trg_lng_cd),
                            return_metrics=True,
                        )

                        font_color = get_smart_text_color(blk.font_color, setting_font_color)
                        text_props = TextItemProperties(
                            text=wrapped,
                            font_family=font_family,
                            font_size=font_size,
                            text_color=font_color,
                            alignment=alignment,
                            line_spacing=line_spacing,
                            outline_color=outline_color,
                            outline_width=outline_width,
                            bold=bold,
                            italic=italic,
                            underline=underline,
                            direction=direction,
                            position=centered_position(blk, rendered_width, rendered_height),
                            rotation=blk.angle,
                            scale=1.0,
                            transform_origin=blk.tr_origin_point if blk.tr_origin_point else (0, 0),
                            width=rendered_width,
                            height=rendered_height,
                            vertical=vertical,
                            block_center=block_center(blk),
                        )
                        new_text_items_state.append(text_props.to_dict())

                    if new_text_items_state:
                        viewer_state["text_items_state"] = existing_text_items + new_text_items_state
                        viewer_state["push_to_stack"] = True
                        state["blk_list"] = blk_list
                        updated_paths.add(file_path)

                return updated_paths

            def on_selected_render_ready(updated_paths: set[str]) -> None:
                if not updated_paths:
                    return

                current_file = context["current_file"]
                if current_file in updated_paths:
                    if self.main.webtoon_mode:
                        self.main.manual_workflow_ctrl._set_current_blocks_from_page_state(
                            self.main.image_states.get(current_file, {}).get("blk_list", []),
                            current_page_unloaded=context["current_page_unloaded"],
                        )
                    else:
                        self.main.blk_list = self.main.image_states.get(current_file, {}).get("blk_list", []).copy()
                        self.main.image_ctrl.on_render_state_ready(current_file)

                self.main.mark_project_dirty()

            self.main.run_threaded(
                render_selected_pages,
                on_selected_render_ready,
                self.main.default_error_handler,
                self.main.on_manual_finished,
            )
            return

        if self.main.image_viewer.hasPhoto() and self.main.blk_list:
            self.main.set_tool(None)
            if not font_selected(self.main):
                return
            self.clear_text_edits()
            self.main.loading.setVisible(True)
            self.main.disable_hbutton_group()

            # Add items to the scene if they're not already present
            for item in self.main.image_viewer.text_items:
                if item not in self.main.image_viewer._scene.items():
                    self.main.image_viewer._scene.addItem(item)

            # Create a dictionary to map text items to their positions and rotations
            existing_text_items = {item: (int(item.pos().x()), int(item.pos().y()), item.rotation()) for item in self.main.image_viewer.text_items}

            # Identify new blocks based on position and rotation
            new_blocks = [
                blk for blk in self.main.blk_list
                if (int(blk.xyxy[0]), int(blk.xyxy[1]), blk.angle) not in existing_text_items.values()
            ]

            self.main.image_viewer.clear_rectangles()
            self.main.curr_tblock = None
            self.main.curr_tblock_item = None

            render_settings = self.render_settings()
            upper = render_settings.upper_case

            line_spacing = float(self.main.line_spacing_dropdown.currentText())
            font_family = self.main.font_dropdown.currentText()
            outline_width = float(self.main.outline_width_dropdown.currentText())

            bold = self.main.bold_button.isChecked()
            italic = self.main.italic_button.isChecked()
            underline = self.main.underline_button.isChecked()

            target_lang = self.main.t_combo.currentText()
            target_lang_en = self.main.lang_mapping.get(target_lang, None)
            trg_lng_cd = get_language_code(target_lang_en)

            self.main.run_threaded(
            lambda: format_translations(self.main.blk_list, trg_lng_cd, upper_case=upper)
            )

            min_font_size = int(self.main.min_font_spinbox.value())
            max_font_size = int(self.main.max_font_spinbox.value())

            align_id = self.main.alignment_tool_group.get_dayu_checked()
            alignment = self.main.button_to_alignment[align_id]
            direction = render_settings.direction

            # Retrieve current image path to fix blk_rendered error
            image_path = ""
            if 0 <= self.main.curr_img_idx < len(self.main.image_files):
                image_path = self.main.image_files[self.main.curr_img_idx]

            if new_blocks:
                self._begin_render_macro()

            self.main.run_threaded(
                manual_wrap, 
                self.on_render_complete, 
                self._handle_render_error,
                None, 
                self.main, 
                new_blocks, 
                image_path,
                font_family, 
                line_spacing, 
                outline_width,
                bold, 
                italic, 
                underline, 
                alignment, 
                direction, 
                max_font_size,
                min_font_size
            )

    def on_render_complete(self, rendered_image: np.ndarray):
        # self.main.set_image(rendered_image)
        self.main.loading.setVisible(False)
        self.main.enable_hbutton_group()
        self._end_render_macro()
        # Anche il render a pagina singola passa da qui: applica il bordo
        # cumulativo come le altre operazioni manuali.
        if hasattr(self.main, "on_manual_finished"):
            self.main.on_manual_finished()

    def render_settings(self) -> TextRenderingSettings:
        target_lang = self.main.lang_mapping.get(self.main.t_combo.currentText(), None)
        direction = get_layout_direction(target_lang)

        return TextRenderingSettings(
            alignment_id = self.main.alignment_tool_group.get_dayu_checked(),
            font_family = self.main.font_dropdown.currentText(),
            min_font_size = int(self.main.min_font_spinbox.value()),
            max_font_size = int(self.main.max_font_spinbox.value()),
            color = self.main.block_font_color_button.property('selected_color'),
            upper_case = self.main.settings_page.ui.uppercase_checkbox.isChecked(),
            outline = self.main.outline_checkbox.isChecked(),
            outline_color = self.main.outline_font_color_button.property('selected_color'),
            outline_width = self.main.outline_width_dropdown.currentText(),
            bold = self.main.bold_button.isChecked(),
            italic = self.main.italic_button.isChecked(),
            underline = self.main.underline_button.isChecked(),
            line_spacing = self.main.line_spacing_dropdown.currentText(),
            direction = direction
        )
