# -*- coding: utf-8 -*-
"""Comando undo/redo per la modifica in blocco delle traduzioni (multipagina)."""
import os

from PySide6.QtGui import QUndoCommand

from app.controllers.text_centering import find_block_for_item


class TranslationBatchCommand(QUndoCommand):
    """Applica vecchie/nuove traduzioni ai blocchi di tutte le pagine.

    ``changes`` e' una lista di ``(page_path, blk, old, new)``. Per la pagina
    correntemente visualizzata aggiorna anche le caselle in scena e salva lo
    stato del viewer; per le altre pagine aggiorna i blocchi gia' presenti in
    ``image_states`` (non si puo' usare ``save_image_state`` con un percorso
    diverso: quel metodo serializza sempre lo stato del viewer corrente).
    """

    def __init__(self, changes, main):
        super().__init__("Modifica traduzioni")
        self.changes = list(changes)
        self.main = main

    @staticmethod
    def _current_path(main):
        try:
            idx = main.curr_img_idx
            files = main.image_files or []
            if 0 <= idx < len(files):
                return files[idx]
        except (TypeError, ValueError):
            pass
        return None

    def _apply(self, key):
        main = self.main
        viewer = main.image_viewer
        current_path = self._current_path(main)
        current_norm = os.path.normcase(current_path) if current_path else None
        touched_pages = set()

        for page_path, blk, old, new in self.changes:
            value = old if key == 'old' else new
            setattr(blk, 'translation', value)
            touched_pages.add(page_path)

            if current_norm and os.path.normcase(page_path) == current_norm:
                for item in list(viewer.text_items):
                    try:
                        if find_block_for_item(item, main.blk_list) is not blk:
                            continue
                        # Evita che text_changed richiami handler di editing e
                        # sovrascriva il blocco corrente con questa modifica.
                        item.blockSignals(True)
                        item.set_plain_text(value)
                        item.blockSignals(False)
                    except (RuntimeError, AttributeError):
                        continue

        main.mark_project_dirty()
        # Solo la pagina corrente puo' essere riserializzata dal viewer.
        if current_path is not None and current_path in touched_pages:
            main.image_ctrl.save_current_image_state()

    def redo(self):
        self._apply('new')

    def undo(self):
        self._apply('old')
