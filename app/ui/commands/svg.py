"""Comandi undo/redo per le forme SVG della sezione Canvas.

A differenza della v2 (dove questi comandi esistevano ma non venivano mai
spinti), in v3 vengono emessi tramite ``ImageViewer.command_emitted`` e finiscono
nello stack undo della pagina corrente.
"""

from PySide6.QtGui import QUndoCommand


class InsertSvgCommand(QUndoCommand):
    """Inserimento di una nuova forma SVG (l'item e' gia' nella scena)."""

    def __init__(self, viewer, item):
        super().__init__()
        self.viewer = viewer
        self.item = item

    def redo(self):
        self.viewer.add_svg_item(self.item)

    def undo(self):
        self.viewer.remove_svg_item(self.item)


class DeleteSvgItemsCommand(QUndoCommand):
    """Cancellazione di una o piu' forme SVG (gia' rimosse dalla scena)."""

    def __init__(self, viewer, items):
        super().__init__()
        self.viewer = viewer
        self.items = list(items)

    def redo(self):
        for item in self.items:
            self.viewer.remove_svg_item(item)

    def undo(self):
        for item in self.items:
            self.viewer.add_svg_item(item)


class DeleteShapeItemsCommand(QUndoCommand):
    """Cancellazione di una o piu' forme geometriche (linea, rettangolo, ellisse)."""

    def __init__(self, viewer, items):
        super().__init__()
        self.viewer = viewer
        self.items = list(items)

    def redo(self):
        for item in self.items:
            self.viewer.remove_shape_item(item)

    def undo(self):
        for item in self.items:
            self.viewer.add_shape_item(item)


class SvgTransformCommand(QUndoCommand):
    """Spostamento o ridimensionamento di una forma."""

    def __init__(self, viewer, item, old_state, new_state):
        super().__init__()
        self.viewer = viewer
        self.item = item
        self.old_state = dict(old_state)
        self.new_state = dict(new_state)

    def _apply(self, state):
        self.item.apply_transform_state(state)
        # Le maniglie di selezione sono disegnate dalla view, fuori dal
        # boundingRect dell'item: serve un repaint completo del viewport.
        try:
            self.viewer.viewport().update()
        except (AttributeError, RuntimeError):
            pass

    def redo(self):
        self._apply(self.new_state)

    def undo(self):
        self._apply(self.old_state)


class SvgStyleCommand(QUndoCommand):
    """Cambio di bordo/riempimento di una forma."""

    def __init__(self, viewer, item, old_state, new_state):
        super().__init__()
        self.viewer = viewer
        self.item = item
        self.old_state = dict(old_state)
        self.new_state = dict(new_state)

    def redo(self):
        self.item.apply_style_state(self.new_state)

    def undo(self):
        self.item.apply_style_state(self.old_state)


class SvgZOrderCommand(QUndoCommand):
    """Cambio di z-order di una o piu' forme.

    ``changes`` e' una lista di tuple ``(item, old_z, new_z)``.
    """

    def __init__(self, viewer, changes):
        super().__init__()
        self.viewer = viewer
        self.changes = list(changes)

    def _apply(self, index):
        for item, old_z, new_z in self.changes:
            item.setZValue(old_z if index == 0 else new_z)

    def redo(self):
        self._apply(1)

    def undo(self):
        self._apply(0)
