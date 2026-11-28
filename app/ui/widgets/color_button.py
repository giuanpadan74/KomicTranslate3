"""Widget pulsante per la selezione del colore (porting da v2).

Pulsante con anteprima del colore corrente: apre un QColorDialog con supporto
all'alpha ed emette ``colorChanged`` quando l'utente conferma un colore.
"""

from PySide6 import QtCore, QtGui, QtWidgets


class MColorToolButton(QtWidgets.QToolButton):
    """Pulsante per la selezione del colore con anteprima del colore selezionato."""

    colorChanged = QtCore.Signal(QtGui.QColor)

    def __init__(self, tooltip="", parent=None):
        super().__init__(parent)
        self._color = QtGui.QColor(0, 0, 0, 255)  # nero opaco di default
        self.setToolTip(tooltip)
        self.setFixedSize(32, 32)
        self.clicked.connect(self._on_clicked)

    def _on_clicked(self):
        initial_color = QtGui.QColor(self._color)
        initial_color.setAlpha(255)
        color = QtWidgets.QColorDialog.getColor(
            initial_color,
            self,
            self.toolTip(),
            QtWidgets.QColorDialog.ShowAlphaChannel,
        )
        if color.isValid():
            self.set_color(color)

    def set_color(self, color):
        if isinstance(color, str):
            color = QtGui.QColor(color)
        self._color = color
        self.update()
        self.colorChanged.emit(color)

    def color(self):
        return self._color

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        rect = QtCore.QRect(4, 4, self.width() - 8, self.height() - 8)

        # Sfondo a scacchiera per rendere visibile la trasparenza.
        if self._color.alpha() < 255:
            checkerboard = QtGui.QPixmap(16, 16)
            checkerboard.fill(QtCore.Qt.white)
            painter2 = QtGui.QPainter(checkerboard)
            painter2.fillRect(0, 0, 8, 8, QtCore.Qt.lightGray)
            painter2.fillRect(8, 8, 8, 8, QtCore.Qt.lightGray)
            painter2.end()
            painter.drawTiledPixmap(rect, checkerboard)

        painter.setPen(QtCore.Qt.black)
        painter.setBrush(QtGui.QBrush(self._color))
        painter.drawRoundedRect(rect, 4, 4)
        painter.end()
