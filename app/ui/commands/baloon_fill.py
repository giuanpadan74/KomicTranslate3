"""Comando undo/redo per lo strumento riempimento baloon."""

from PySide6.QtGui import QUndoCommand


class BaloonFillCommand(QUndoCommand):
    """Aggiunge/rimuove la forma sovrapposta del riempimento baloon.

    La forma è un QGraphicsPathItem sovrapposto al pixmap della pagina:
    non modifica i pixel dell'immagine sottostante, quindi si può spostare,
    modificare e annullare singolarmente come gli altri oggetti vettoriali.
    """

    def __init__(self, viewer, item, added=True):
        super().__init__()
        self.viewer = viewer
        self.item = item
        self.added = added
        self.first = True

    def _valid(self):
        try:
            return (
                self.item is not None
                and self.item.scene() is self.viewer._scene
            )
        except RuntimeError:
            return False

    def redo(self):
        if self.first:
            self.first = False
            return  # già inserito quando il comando è stato eseguito
        if self.added:
            self.viewer._scene.addItem(self.item)
        else:
            try:
                self.viewer._scene.removeItem(self.item)
            except RuntimeError:
                pass
        self.viewer._scene.update()

    def undo(self):
        if not self._valid():
            return
        if self.added:
            try:
                self.viewer._scene.removeItem(self.item)
            except RuntimeError:
                pass
        else:
            self.viewer._scene.addItem(self.item)
        self.viewer._scene.update()
