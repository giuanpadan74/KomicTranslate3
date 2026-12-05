"""Cornice di selezione e maniglie per le forme SVG e le forme geometriche.

La cornice viene disegnata dalla view in coordinate viewport, sopra tutti gli
item della scena. In questo modo le maniglie restano grandi uguali a qualsiasi
zoom e non vengono coperte da testo o rettangoli, indipendentemente dallo
z-order dell'item.
"""

import math

from PySide6 import QtGui
from PySide6.QtCore import QPointF, QRectF, Qt

# Ordine voluto: prima gli angoli (che hanno priorita' sui lati quando i
# rettangoli di hit-test si sovrappongono), poi i lati.
RESIZE_HANDLES = (
    'top_left', 'top_right', 'bottom_right', 'bottom_left',
    'top', 'right', 'bottom', 'left',
)

HANDLE_SIZE = 10.0
HIT_MARGIN = 3.0
ROTATION_OFFSET = 24.0
ROTATION_RADIUS = 5.0

_RESIZE_CURSORS = {
    'top_left': Qt.CursorShape.SizeFDiagCursor,
    'top_right': Qt.CursorShape.SizeBDiagCursor,
    'bottom_right': Qt.CursorShape.SizeFDiagCursor,
    'bottom_left': Qt.CursorShape.SizeBDiagCursor,
    'top': Qt.CursorShape.SizeVerCursor,
    'bottom': Qt.CursorShape.SizeVerCursor,
    'left': Qt.CursorShape.SizeHorCursor,
    'right': Qt.CursorShape.SizeHorCursor,
}


class ShapeSelectionOverlay:
    """Disegna e intercetta le maniglie delle forme SVG e geometriche selezionate."""

    def __init__(self, viewer):
        self.viewer = viewer

    # --- geometria ---------------------------------------------------------
    def _local_points(self, item):
        size = item.size()
        w, h = size.width(), size.height()
        return {
            'top_left': QPointF(0, 0),
            'top_right': QPointF(w, 0),
            'bottom_right': QPointF(w, h),
            'bottom_left': QPointF(0, h),
            'top': QPointF(w / 2.0, 0),
            'right': QPointF(w, h / 2.0),
            'bottom': QPointF(w / 2.0, h),
            'left': QPointF(0, h / 2.0),
        }

    def _to_view(self, item, local_point):
        scene_point = item.mapToScene(local_point)
        return self.viewer.viewportTransform().map(scene_point)

    def handle_points(self, item):
        """Restituisce i 9 punti handle in coordinate viewport."""
        local = self._local_points(item)
        points = {
            name: self._to_view(item, point)
            for name, point in local.items()
        }

        top = points['top']
        center = self._to_view(item, QPointF(
            item.size().width() / 2.0,
            item.size().height() / 2.0,
        ))
        direction = top - center
        length = math.hypot(direction.x(), direction.y())
        if length < 1e-6:
            direction = QPointF(0, -1)
        else:
            direction = QPointF(
                direction.x() / length, direction.y() / length
            )
        points['rotation'] = top + direction * ROTATION_OFFSET
        return points

    @staticmethod
    def _hit_rect(point):
        half = (HANDLE_SIZE + 2.0 * HIT_MARGIN) / 2.0
        return QRectF(point.x() - half, point.y() - half, half * 2.0, half * 2.0)

    def selected_items(self):
        result = []
        for item in self.viewer.get_selected_svg_items():
            try:
                if item.scene() is self.viewer._scene:
                    result.append(item)
            except RuntimeError:
                continue
        for item in self.viewer.get_selected_shape_items():
            try:
                if item.scene() is self.viewer._scene:
                    result.append(item)
            except RuntimeError:
                continue
        return result

    def handle_at(self, view_pos):
        """Restituisce ``(item, handle)`` sotto il punto viewport, o ``(None, None)``."""
        items = sorted(
            self.selected_items(),
            key=lambda item: item.zValue(),
            reverse=True,
        )
        for item in items:
            try:
                points = self.handle_points(item)
            except RuntimeError:
                continue

            if self._hit_rect(points['rotation']).contains(view_pos):
                return item, 'rotation'
            for name in RESIZE_HANDLES:
                if self._hit_rect(points[name]).contains(view_pos):
                    return item, name
        return None, None

    @staticmethod
    def _rotation_steps(item):
        return int(round((item.rotation() % 360.0) / 45.0)) % 8

    def cursor_for(self, item, handle):
        steps = self._rotation_steps(item)
        if handle == 'rotation':
            names = (
                'top', 'top_right', 'right', 'bottom_right',
                'bottom', 'bottom_left', 'left', 'top_left',
            )
            return self.viewer.rotate_cursors.get_cursor(names[steps])
        base = _RESIZE_CURSORS.get(handle)
        if base is None:
            return Qt.CursorShape.SizeAllCursor
        return self.viewer.interaction_manager.rotate_cursor(base, steps)

    # --- disegno -----------------------------------------------------------
    def paint(self, painter):
        items = self.selected_items()
        if not items:
            return

        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        border_pen = QtGui.QPen(
            QtGui.QColor(255, 150, 0), 1, Qt.DashLine
        )
        handle_pen = QtGui.QPen(QtGui.QColor(0, 0, 0), 1)
        handle_brush = QtGui.QBrush(QtGui.QColor(255, 160, 0))
        rotation_brush = QtGui.QBrush(QtGui.QColor(255, 255, 255))

        for item in items:
            try:
                points = self.handle_points(item)
            except RuntimeError:
                continue

            polygon = QtGui.QPolygonF([
                points['top_left'],
                points['top_right'],
                points['bottom_right'],
                points['bottom_left'],
            ])
            painter.setPen(border_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPolygon(polygon)

            painter.drawLine(points['top'], points['rotation'])

            painter.setPen(handle_pen)
            painter.setBrush(handle_brush)
            half = HANDLE_SIZE / 2.0
            for name in RESIZE_HANDLES:
                point = points[name]
                painter.drawRect(QRectF(
                    point.x() - half, point.y() - half,
                    HANDLE_SIZE, HANDLE_SIZE,
                ))

            painter.setBrush(rotation_brush)
            painter.drawEllipse(
                points['rotation'], ROTATION_RADIUS, ROTATION_RADIUS
            )

        painter.restore()
