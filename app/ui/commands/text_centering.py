# -*- coding: utf-8 -*-
"""Undo/redo per la centratura in blocco delle caselle di testo."""
from PySide6.QtGui import QUndoCommand


class TextItemsPositionCommand(QUndoCommand):
    """Fotografa vecchia e nuova posizione di ogni casella di testo."""

    def __init__(self, moves, controller=None, text="Sposta caselle di testo"):
        super().__init__(text)
        self.moves = [dict(m) for m in moves if m.get('item') is not None]
        self.controller = controller

    def _apply(self, key):
        for move in self.moves:
            item = move.get('item')
            pos = move.get(key)
            if pos is None:
                continue
            try:
                item.setPos(*pos)
            except RuntimeError:
                continue
        if self.controller is not None:
            image_ctrl = getattr(self.controller, "image_ctrl", None)
            saver = getattr(image_ctrl, "save_current_image_state", None)
            if callable(saver):
                try:
                    saver()
                except Exception:
                    pass

    def redo(self):
        self._apply('new')

    def undo(self):
        self._apply('old')


# Retrocompatibilita' con il codice di centratura esistente.
CenterTextItemsCommand = TextItemsPositionCommand
