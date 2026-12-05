"""Item geometrica (linea, rettangolo, ellisse) selezionabile e ridimensionabile.

Supporta: spostamento, ridimensionamento, rotazione, stili di bordo/riempimento
e salvataggio nello stato della pagina (.ctpr) ed export (PDF/CBZ/ZIP/PSD).

La cornice di selezione e le maniglie sono disegnate dall'overlay della view
(``svg_selection_overlay.py``), condiviso con le forme SVG.
"""

from PySide6 import QtCore, QtGui, QtWidgets

# Z delle forme utente: sopra i tratti (0.8), sotto caselle/testo (1.0).
SHAPE_Z_DEFAULT = 0.85


class ShapeItem(QtWidgets.QGraphicsObject):
    """QGraphicsItem che disegna una forma geometrica e ne permette la modifica."""

    sizeChanged = QtCore.Signal(float, float)
    rotationChanged = QtCore.Signal(float)

    MIN_SIZE = 1.0

    def __init__(self, shape_type: str = 'rect', parent=None):
        super().__init__(parent)
        self._shape_type = shape_type  # 'line', 'rect', 'ellipse'
        self._size = QtCore.QSizeF(100, 100)

        # Stili (coerenti con il colore penna/secchiello dell'app).
        self._border_color = QtGui.QColor(0, 0, 0, 255)
        self._fill_color = QtGui.QColor(255, 255, 255, 0)  # trasparente di default
        self._border_width = 2.0
        self._show_fill = False

        self.setFlags(
            QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setTransformOriginPoint(
            self._size.width() / 2.0, self._size.height() / 2.0
        )
        self.setZValue(SHAPE_Z_DEFAULT)

        self._build_path()

    # --- geometria ---------------------------------------------------------
    def _build_path(self):
        """Costruisce il QPainterPath in base al tipo e alle dimensioni attuali."""
        path = QtGui.QPainterPath()
        w, h = self._size.width(), self._size.height()

        if self._shape_type == 'line':
            path.moveTo(0, 0)
            path.lineTo(w, h)
        elif self._shape_type == 'rect':
            path.addRect(0, 0, w, h)
        elif self._shape_type == 'ellipse':
            path.addEllipse(0, 0, w, h)

        self._path = path
        self.prepareGeometryChange()
        self.update()

    def shape_type(self):
        return self._shape_type

    def boundingRect(self):
        # Include lo spessore del bordo per hit-test accurati.
        extra = self._border_width / 2.0 + 2.0
        return QtCore.QRectF(
            -extra, -extra,
            self._size.width() + 2 * extra,
            self._size.height() + 2 * extra,
        )

    def size(self):
        return QtCore.QSizeF(self._size)

    def set_size(self, width, height, keep_center=False):
        width = max(self.MIN_SIZE, float(width))
        height = max(self.MIN_SIZE, float(height))
        if width == self._size.width() and height == self._size.height():
            return

        old_center = None
        if keep_center and self.scene() is not None:
            old_center = self.mapToScene(self.boundingRect().center())

        self.prepareGeometryChange()
        self._size = QtCore.QSizeF(width, height)
        self.setTransformOriginPoint(width / 2.0, height / 2.0)
        self._build_path()

        if old_center is not None:
            new_center = self.mapToScene(self.boundingRect().center())
            self.setPos(self.pos() + (old_center - new_center))

        self.update()
        self.sizeChanged.emit(width, height)

    def set_rotation(self, angle):
        angle = float(angle)
        if abs(angle - self.rotation()) < 1e-9:
            return
        self.setRotation(angle)
        self.rotationChanged.emit(angle)

    # --- rendering ---------------------------------------------------------
    def paint(self, painter, option, widget=None):
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        pen = QtGui.QPen(self._border_color, self._border_width,
                         QtCore.Qt.SolidLine, QtCore.Qt.RoundCap,
                         QtCore.Qt.RoundJoin)
        painter.setPen(pen)

        if self._show_fill:
            painter.setBrush(QtGui.QBrush(self._fill_color))
        else:
            painter.setBrush(QtCore.Qt.NoBrush)

        painter.drawPath(self._path)
        painter.restore()

    # --- stili -------------------------------------------------------------
    def set_border_color(self, color):
        self._border_color = QtGui.QColor(color)
        self.update()

    def set_border_width(self, width):
        self._border_width = max(0.0, float(width))
        self.update()

    def set_fill_color(self, color):
        self._fill_color = QtGui.QColor(color)
        self._show_fill = True
        self.update()

    def set_show_fill(self, show: bool):
        self._show_fill = bool(show)
        self.update()

    def style_state(self):
        return {
            'border_color': self._border_color.name(QtGui.QColor.HexArgb),
            'fill_color': self._fill_color.name(QtGui.QColor.HexArgb),
            'border_width': self._border_width,
            'show_fill': self._show_fill,
            'shape_type': self._shape_type,
        }

    def apply_style_state(self, state):
        self._border_color = QtGui.QColor(state.get('border_color', '#000000ff'))
        self._fill_color = QtGui.QColor(state.get('fill_color', '#00000000'))
        self._border_width = float(state.get('border_width', 2.0))
        self._show_fill = bool(state.get('show_fill', False))
        self._shape_type = state.get('shape_type', self._shape_type)
        self._build_path()
        self.update()

    # --- trasformazioni ----------------------------------------------------
    def transform_state(self):
        pos = self.pos()
        return {
            'position': (pos.x(), pos.y()),
            'size': (self._size.width(), self._size.height()),
            'rotation': self.rotation(),
            'z': self.zValue(),
        }

    def apply_transform_state(self, state):
        self.setRotation(0.0)
        x, y = state['position']
        self.setPos(QtCore.QPointF(x, y))
        w, h = state['size']
        self.set_size(w, h)
        self.set_rotation(state.get('rotation', 0.0))
        self.setZValue(state.get('z', SHAPE_Z_DEFAULT))

    # --- I/O ---------------------------------------------------------------
    def to_state(self):
        return {
            'shape_type': self._shape_type,
            'style': self.style_state(),
            'transform': self.transform_state(),
        }

    @staticmethod
    def from_state(data):
        item = ShapeItem(shape_type=data.get('shape_type', 'rect'))
        item.apply_style_state(data.get('style', item.style_state()))
        item.apply_transform_state(data.get('transform', item.transform_state()))
        return item
