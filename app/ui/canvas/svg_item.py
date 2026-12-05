"""Item SVG "snello" per la sezione Canvas.

Supporta: rendering di un file SVG, spostamento, ridimensionamento, rotazione,
stili di bordo/riempimento (modificando il DOM SVG) e salvataggio del SVG
modificato.

La cornice di selezione e le maniglie sono disegnate dall'overlay della view
(``svg_selection_overlay.py``), non da questo item: cosi' restano sopra testo e
rettangoli e mantengono una dimensione costante a qualsiasi zoom.
"""

import os
import xml.etree.ElementTree as ET

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtSvg import QSvgRenderer

# Z delle forme importate: sopra i tratti (0.8), sotto caselle/testo (1.0).
SVG_Z_DEFAULT = 0.9
SVG_Z_MIN = 0.85
SVG_Z_MAX = 0.99

_STYLE_TAGS = {
    'path', 'circle', 'ellipse', 'rect', 'polygon', 'polyline', 'line', 'g'
}


class SvgItem(QtWidgets.QGraphicsObject):
    """QGraphicsItem che disegna un SVG e ne permette la modifica base."""

    sizeChanged = QtCore.Signal(float, float)
    rotationChanged = QtCore.Signal(float)

    MIN_SIZE = 1.0

    def __init__(self, svg_path=None, svg_content=None, parent=None):
        super().__init__(parent)
        self._source_path = svg_path
        if svg_content is None:
            if not svg_path or not os.path.isfile(svg_path):
                raise ValueError(f"File SVG non trovato: {svg_path}")
            with open(svg_path, 'r', encoding='utf-8', errors='replace') as f:
                svg_content = f.read()

        self._original_content = svg_content
        self._svg_content = svg_content
        self._renderer = QSvgRenderer(
            QtCore.QByteArray(self._svg_content.encode('utf-8'))
        )
        if not self._renderer.isValid():
            raise ValueError("SVG non valido")

        # --- dimensione naturale -------------------------------------------
        # QSvgRenderer.defaultSize() si basa su width/height del root <svg>.
        # Se il file usa solo viewBox (o width/height in cm/mm/in), la
        # dimensione di default puo' non coincidere con il disegno visibile.
        # Preferiamo il viewBox quando e' valido, e memorizziamo l'offset per
        # ridisegnare il contenuto partendo da (0,0) locale.
        view_box = self._renderer.viewBoxF()
        if (
            view_box.isValid()
            and view_box.width() > 0
            and view_box.height() > 0
        ):
            self._size = QtCore.QSizeF(
                float(view_box.width()), float(view_box.height())
            )
            self._svg_offset = view_box.topLeft()
        else:
            default_size = self._renderer.defaultSize()
            self._size = QtCore.QSizeF(
                float(default_size.width()), float(default_size.height())
            )
            self._svg_offset = QtCore.QPointF(0.0, 0.0)

        if self._size.width() <= 0 or self._size.height() <= 0:
            self._size = QtCore.QSizeF(100, 100)
            self._svg_offset = QtCore.QPointF(0.0, 0.0)

        # Stili (in v2 default: bordo nero 2, fill bianco con alpha 180).
        self._border_color = QtGui.QColor(0, 0, 0, 255)
        self._fill_color = QtGui.QColor(255, 255, 255, 180)
        self._border_width = 2.0
        self._show_border = False
        self._show_fill = False

        self.setFlags(
            QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        # La rotazione avviene attorno al centro della forma.
        self.setTransformOriginPoint(
            self._size.width() / 2.0, self._size.height() / 2.0
        )
        self.setZValue(SVG_Z_DEFAULT)

    # --- geometria ---------------------------------------------------------
    def boundingRect(self):
        return QtCore.QRectF(0, 0, self._size.width(), self._size.height())

    def size(self):
        return QtCore.QSizeF(self._size)

    def set_size(self, width, height, keep_center=False):
        """Imposta la dimensione dell'SVG.

        ``keep_center`` mantiene fermo il centro in coordinate scena: viene
        usato dai campi W/H della sidebar per non far "saltare" la forma
        quando e' ruotata. Il resize interattivo lo lascia a False e riallinea
        poi l'ancora opposta.
        """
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

        if old_center is not None:
            new_center = self.mapToScene(self.boundingRect().center())
            self.setPos(self.pos() + (old_center - new_center))

        self.update()
        self.sizeChanged.emit(width, height)

    def set_rotation(self, angle):
        """Imposta la rotazione (gradi) ed emette ``rotationChanged``."""
        angle = float(angle)
        if abs(angle - self.rotation()) < 1e-9:
            return
        self.setRotation(angle)
        self.rotationChanged.emit(angle)

    # --- rendering ---------------------------------------------------------
    def paint(self, painter, option, widget=None):
        painter.save()
        # Compensa l'offset del viewBox cosi' il disegno parte da (0,0) locale
        # e coincide con il rettangolo di selezione / maniglie arancioni.
        if not self._svg_offset.isNull():
            painter.translate(-self._svg_offset.x(), -self._svg_offset.y())
        self._renderer.render(
            painter,
            QtCore.QRectF(0, 0, self._size.width(), self._size.height()),
        )
        painter.restore()

    # --- stili -------------------------------------------------------------
    def _apply_styles_to_svg(self):
        """Ricostruisce il DOM dall'originale applicando solo gli stili attivi."""
        try:
            ET.register_namespace('', 'http://www.w3.org/2000/svg')
            root = ET.fromstring(self._original_content)
            for element in root.iter():
                tag = element.tag.split('}')[-1] if '}' in element.tag else element.tag
                if tag not in _STYLE_TAGS:
                    continue
                if self._show_border and self._border_width > 0:
                    element.set('stroke', self._border_color.name())
                    element.set('stroke-width', str(self._border_width))
                    alpha = self._border_color.alpha() / 255.0
                    if alpha < 1.0:
                        element.set('stroke-opacity', f'{alpha:.3f}')
                    else:
                        element.attrib.pop('stroke-opacity', None)
                else:
                    element.attrib.pop('stroke', None)
                    element.attrib.pop('stroke-width', None)
                    element.attrib.pop('stroke-opacity', None)

                if self._show_fill:
                    element.set('fill', self._fill_color.name())
                    alpha = self._fill_color.alpha() / 255.0
                    if alpha < 1.0:
                        element.set('fill-opacity', f'{alpha:.3f}')
                    else:
                        element.attrib.pop('fill-opacity', None)
                else:
                    element.attrib.pop('fill', None)
                    element.attrib.pop('fill-opacity', None)

            self._svg_content = ET.tostring(root, encoding='unicode')
            self._renderer.load(
                QtCore.QByteArray(self._svg_content.encode('utf-8'))
            )
            self.update()
        except ET.ParseError:
            # SVG non parseabile: si lascia il contenuto originale.
            self._svg_content = self._original_content

    def set_border_color(self, color):
        self._border_color = QtGui.QColor(color)
        self._show_border = True
        self._apply_styles_to_svg()

    def set_border_width(self, width):
        self._border_width = max(0.0, float(width))
        if self._border_width > 0:
            self._show_border = True
        self._apply_styles_to_svg()

    def set_fill_color(self, color):
        self._fill_color = QtGui.QColor(color)
        self._show_fill = True
        self._apply_styles_to_svg()

    def reset_styles(self):
        self._show_border = False
        self._show_fill = False
        self._border_color = QtGui.QColor(0, 0, 0, 255)
        self._fill_color = QtGui.QColor(255, 255, 255, 180)
        self._border_width = 2.0
        self._svg_content = self._original_content
        self._renderer.load(
            QtCore.QByteArray(self._svg_content.encode('utf-8'))
        )
        self.update()

    def style_state(self):
        return {
            'border_color': self._border_color.name(QtGui.QColor.HexArgb),
            'fill_color': self._fill_color.name(QtGui.QColor.HexArgb),
            'border_width': self._border_width,
            'show_border': self._show_border,
            'show_fill': self._show_fill,
            'svg_content': self._svg_content,
        }

    def apply_style_state(self, state):
        self._border_color = QtGui.QColor(state['border_color'])
        self._fill_color = QtGui.QColor(state['fill_color'])
        self._border_width = float(state['border_width'])
        self._show_border = bool(state['show_border'])
        self._show_fill = bool(state['show_fill'])
        self._svg_content = state['svg_content']
        self._renderer.load(
            QtCore.QByteArray(self._svg_content.encode('utf-8'))
        )
        self.update()

    def transform_state(self):
        pos = self.pos()
        return {
            'position': (pos.x(), pos.y()),
            'size': (self._size.width(), self._size.height()),
            'rotation': self.rotation(),
            'z': self.zValue(),
        }

    def apply_transform_state(self, state):
        x, y = state['position']
        # Azzera la rotazione prima di posizionare/ridimensionare: cosi' il
        # ripristino e' indipendente dall'ordine delle trasformazioni.
        self.setRotation(0.0)
        self.setPos(QtCore.QPointF(x, y))
        w, h = state['size']
        self.set_size(w, h)
        self.set_rotation(state.get('rotation', 0.0))
        self.setZValue(state['z'])

    # --- I/O ---------------------------------------------------------------
    def svg_content(self):
        return self._svg_content

    def export_svg_content(self):
        """Contenuto SVG da salvare, con la rotazione applicata al DOM.

        La rotazione vive nello stato dell'item (e quindi nel progetto .ctpr).
        Quando pero' si esporta un singolo SVG conviene "cuocerla" nel file,
        come faceva la v2: altrimenti la forma salvata perderebbe l'orientamento.
        Il contenuto in memoria non viene modificato.
        """
        rotation = self.rotation()
        if abs(rotation) < 0.01:
            return self._svg_content

        try:
            ET.register_namespace('', 'http://www.w3.org/2000/svg')
            root = ET.fromstring(self._svg_content)
        except ET.ParseError:
            return self._svg_content

        box = self._renderer.viewBoxF()
        if box.width() > 0 and box.height() > 0:
            center = box.center()
        else:
            size = self._renderer.defaultSize()
            center = QtCore.QPointF(size.width() / 2.0, size.height() / 2.0)

        rotate = (
            f'rotate({rotation:.4f} {center.x():.4f} {center.y():.4f})'
        )
        existing = root.get('transform', '').strip()
        root.set('transform', f'{rotate} {existing}'.strip())
        return ET.tostring(root, encoding='unicode')

    def source_path(self):
        return self._source_path

    def filename(self):
        return os.path.basename(self._source_path) if self._source_path else 'shape.svg'

    def save_to_file(self, path):
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.export_svg_content())

    @staticmethod
    def from_state(data):
        """Ricostruisce un item da un dizionario serializzato."""
        item = SvgItem(
            svg_path=data.get('source_path'),
            svg_content=data.get('svg_content'),
        )
        item.apply_style_state(data.get('style', item.style_state()))
        item.apply_transform_state(data.get('transform', item.transform_state()))
        return item

    def to_state(self):
        return {
            'source_path': self._source_path,
            'style': self.style_state(),
            'transform': self.transform_state(),
        }
