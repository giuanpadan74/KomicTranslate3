"""Comando undo/redo per lo strumento secchiello (bucket fill)."""

from PySide6.QtGui import QUndoCommand, QPixmap


class BucketFillCommand(QUndoCommand):
    """Salva il pixmap prima e dopo il flood fill.

    Il tratto del secchiello e' una modifica dell'immagine, non un path item:
    per questo il comando scambia il pixmap del ``photo`` item mantenendo
    intatta la scena (caselle di testo e tratti vettoriali inclusi).
    """

    def __init__(self, viewer, old_pixmap: QPixmap, new_pixmap: QPixmap):
        super().__init__()
        self.viewer = viewer
        self.old_pixmap = old_pixmap
        self.new_pixmap = new_pixmap
        self.first = True

    def _is_photo_valid(self):
        try:
            photo = self.viewer.photo
            return (
                photo is not None
                and photo.scene() is not None
                and not photo.pixmap().isNull()
            )
        except (RuntimeError, AttributeError):
            return False

    def _apply(self, pixmap):
        self.viewer.photo.setPixmap(pixmap)
        self.viewer._scene.update()
        try:
            self.viewer.drawing_manager._sync_image_data(pixmap)
        except Exception:
            pass

    def redo(self):
        if self.first:
            self.first = False
            return
        if self._is_photo_valid():
            self._apply(self.new_pixmap)

    def undo(self):
        if self._is_photo_valid():
            self._apply(self.old_pixmap)
