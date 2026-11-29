"""Comando undo/redo per la patch GVB Region.

L'operazione "Apply GVB Region" sostituisce l'immagine corrente con la
patch ricevuta da GVB, senza alcun comando undo. Questo comando la rende
annullabile.
"""
from PySide6.QtGui import QUndoCommand, QPixmap


class RegionPatchCommand(QUndoCommand):
    def __init__(self, controller, old_pixmap, new_pixmap,
                 text="Patch GVB Region", skip_redo=False):
        super().__init__(text)
        self.controller = controller
        self.old_pixmap = old_pixmap
        self.new_pixmap = new_pixmap
        self.skip_redo = skip_redo

    def _apply(self, pixmap):
        if pixmap is None or pixmap.isNull():
            return
        self.controller.image_viewer.setPhoto(pixmap)
        # Mantieni image_data allineata al pixmap, altrimenti al cambio pagina
        # verrebbe ricaricata l'immagine vecchia e la patch (o l'undo) sparirebbe.
        try:
            self.controller.image_viewer.drawing_manager._sync_image_data(pixmap)
        except Exception:
            pass

    def redo(self):
        if self.skip_redo:
            self.skip_redo = False
            return
        self._apply(self.new_pixmap)

    def undo(self):
        self._apply(self.old_pixmap)