import numpy as np
from typing import List, Dict

from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtWidgets import QGraphicsPathItem
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QBrush, QPen, QPainterPath, QCursor, QPixmap, QImage, QPainter

from app.ui.commands.brush import BrushStrokeCommand, ClearBrushStrokesCommand, \
                            SegmentBoxesCommand, EraseUndoCommand
from app.ui.commands.base import PathCommandBase as pcb
import imkit as imk
from modules.utils.paths import get_user_data_dir
from modules.utils.image_utils import build_block_mask_data, clip_mask_to_bubble, clip_mask_components_to_bubble
from modules.utils.textblock import adjust_text_line_coordinates
from modules.detection.utils.content import detect_content_mask_in_bbox
from .shape_item import ShapeItem


class DrawingManager:
    """Manages all drawing-related tools and state."""

    def __init__(self, viewer):
        self.viewer = viewer
        self._scene = viewer._scene

        self.brush_color = QColor(255, 0, 0, 100)
        self.brush_size = 25
        self.eraser_size = 25

        # Painting (penna / secchiello), porting da v2.
        self.painting_color = QColor(0, 0, 0, 255)
        self.pen_size = 5
        self.pen_scaled_size = 5
        self.shape_fill_color = QColor(255, 255, 255, 255)
        self.bucket_fill_tolerance = 32
        self.baloon_fill_tolerance = 32

        self.brush_cursor = self.create_inpaint_cursor('brush', self.brush_size)
        self.eraser_cursor = self.create_inpaint_cursor('eraser', self.eraser_size)
        self.pen_cursor = self.create_inpaint_cursor('pen', self.pen_size)

        self.current_path = None
        self.current_path_item = None
        
        # Shape drawing state (linea, rettangolo, ellisse)
        self.shape_start = None
        self.shape_type = None
        self.shape_preview_item = None

        self.before_erase_state = []
        self.after_erase_state = []

    def start_stroke(self, scene_pos: QPointF):
        """Starts a new drawing or erasing stroke."""
        self.viewer.drawing_path = QPainterPath() # drawing_path is on viewer in original
        self.viewer.drawing_path.moveTo(scene_pos)
        
        self.current_path = QPainterPath()
        self.current_path.moveTo(scene_pos)

        if self.viewer.current_tool == 'brush':
            pen = QPen(self.brush_color, self.brush_size,
                       Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            self.current_path_item = self._scene.addPath(self.current_path, pen)
            self.current_path_item.setZValue(0.8)

        elif self.viewer.current_tool == 'pen':
            # La penna disegna tratti vettoriali come il brush, ma con il
            # colore scelto dall'utente (alpha incluso) e la sua dimensione.
            pen = QPen(self.painting_color, self.pen_size,
                       Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            self.current_path_item = self._scene.addPath(self.current_path, pen)
            self.current_path_item.setZValue(0.8)

        elif self.viewer.current_tool == 'eraser':
            # Capture the current state before starting erase operation
            self.before_erase_state = []
            try:
                photo_item = getattr(self.viewer, 'photo', None)
                for item in self._scene.items():
                    if (isinstance(item, QGraphicsPathItem) and 
                        item != photo_item and
                        hasattr(item, 'path')):  # Ensure item has path method
                        props = pcb.save_path_properties(item)
                        if props:  # Only add valid properties
                            self.before_erase_state.append(props)
            except Exception as e:
                print(f"Warning: Error capturing before_erase_state: {e}")
                import traceback
                traceback.print_exc()
                self.before_erase_state = []

    def continue_stroke(self, scene_pos: QPointF):
        """Continues an existing drawing or erasing stroke."""
        if not self.current_path:
            return

        self.current_path.lineTo(scene_pos)
        if self.viewer.current_tool in ('brush', 'pen') and self.current_path_item:
            self.current_path_item.setPath(self.current_path)
        elif self.viewer.current_tool == 'eraser':
            self.erase_at(scene_pos)

    def end_stroke(self):
        """Finalizes the current stroke and creates an undo command."""
        if self.current_path_item:
            if self.viewer.current_tool in ('brush', 'pen'):
                command = BrushStrokeCommand(self.viewer, self.current_path_item)
                self.viewer.command_emitted.emit(command)

        if self.viewer.current_tool == 'eraser':
            # Capture the current state after erase operation
            self.after_erase_state = []
            try:
                photo_item = getattr(self.viewer, 'photo', None)
                for item in self._scene.items():
                    if (isinstance(item, QGraphicsPathItem) and 
                        item != photo_item and
                        hasattr(item, 'path')):  # Ensure item has path method
                        props = pcb.save_path_properties(item)
                        if props:  # Only add valid properties
                            self.after_erase_state.append(props)
            except Exception as e:
                print(f"Warning: Error capturing after_erase_state: {e}")
                import traceback
                traceback.print_exc()
                self.after_erase_state = []
            
            # Only create undo command if we have valid before/after states
            if hasattr(self, 'before_erase_state'):
                # Create copies of the lists before passing them to avoid clearing issues
                before_copy = list(self.before_erase_state)
                after_copy = list(self.after_erase_state)
                command = EraseUndoCommand(self.viewer, before_copy, after_copy)
                self.viewer.command_emitted.emit(command)
                self.before_erase_state.clear()
                self.after_erase_state.clear()
            else:
                print("Warning: No before_erase_state found, skipping undo command creation")
        
        self.current_path = None
        self.current_path_item = None
        self.viewer.drawing_path = None

    # --- Strumenti di forma (linea, rettangolo, ellisse) ------------------
    def begin_shape(self, shape_type: str, scene_pos: QtCore.QPointF):
        """Memorizza il punto di partenza per un eventuale disegno forma.

        L'item ShapeItem viene creato solo al primo movimento (in
        ``update_shape``), cosi' un click singolo sul vuoto non lascia
        forme fantasma e permette di selezionare forme esistenti.
        """
        self.shape_type = shape_type
        self.shape_start = scene_pos
        self.shape_preview_item = None

    def update_shape(self, scene_pos: QtCore.QPointF):
        """Aggiorna l'anteprima (rubber band) durante il trascinamento.

        Crea l'item ShapeItem al primo movimento se non esiste ancora.
        """
        if self.shape_start is None or self.shape_type is None:
            return

        # Crea l'item al primo movimento se non esiste ancora.
        if self.shape_preview_item is None:
            item = ShapeItem(shape_type=self.shape_type)
            item.setPos(self.shape_start)
            item.setZValue(0.85)
            item.set_border_width(self.pen_size)
            main = self.viewer.window()
            fill_checkbox = getattr(main, "shape_filled_checkbox", None)
            if fill_checkbox is not None and fill_checkbox.isChecked():
                item.set_show_fill(True)
                item.set_fill_color(self.shape_fill_color)
            else:
                item.set_show_fill(False)
            self._scene.addItem(item)
            self.viewer.add_shape_item(item)
            self.shape_preview_item = item

        item = self.shape_preview_item
        try:
            if item.scene() is not self._scene:
                return
        except RuntimeError:
            return

        x1, y1 = self.shape_start.x(), self.shape_start.y()
        x2, y2 = scene_pos.x(), scene_pos.y()
        left = min(x1, x2)
        top = min(y1, y2)
        w = max(1.0, abs(x2 - x1))
        h = max(1.0, abs(y2 - y1))

        item.setPos(left, top)
        item.set_size(w, h)

        # Per le linee ricalcola il path con gli offset corretti rispetto
        # all'angolo top-left del bounding box.
        if self.shape_type == 'line':
            item._build_path(
                line_start=QtCore.QPointF(x1 - left, y1 - top),
                line_end=QtCore.QPointF(x2 - left, y2 - top),
            )

    def end_shape(self):
        """Finalizza la forma corrente e crea un comando undo."""
        if self.shape_preview_item is not None:
            from app.ui.commands.baloon_fill import BaloonFillCommand
            command = BaloonFillCommand(self.viewer, self.shape_preview_item, added=True)
            self.viewer.command_emitted.emit(command)

        self.shape_start = None
        self.shape_type = None
        self.shape_preview_item = None

    def shape_filled(self) -> bool:
        """Restituisce se le forme devono essere disegnate riempite."""
        main = self.viewer.window()
        checkbox = getattr(main, "shape_filled_checkbox", None)
        if checkbox is not None:
            return checkbox.isChecked()
        return True

    def erase_at(self, pos: QPointF):
        erase_path = QPainterPath()
        erase_path.addEllipse(pos, self.eraser_size, self.eraser_size)

        for item in self._scene.items(erase_path):
            if isinstance(item, QGraphicsPathItem) and item != self.viewer.photo:
                self._erase_item_path(item, erase_path, pos)

    def _erase_item_path(self, item, erase_path, pos):
        path = item.path()
        new_path = QPainterPath()
        
        brush_color = QColor(item.brush().color().name(QColor.HexArgb))
        if brush_color == "#80ff0000":  # Generated (filled) segmentation path
            # Map erase shape into item's local coordinates to ensure robust boolean ops
            try:
                local_erase_path = item.mapFromScene(erase_path)
            except Exception:
                # Fallback: translate by item position if mapping isn't available
                local_erase_path = QPainterPath(erase_path)
                local_erase_path.translate(-item.pos().x(), -item.pos().y())

            # Ensure consistent fill rule for robust subtraction of filled polygons
            path.setFillRule(Qt.FillRule.WindingFill)
            local_erase_path.setFillRule(Qt.FillRule.WindingFill)

            result = path.subtracted(local_erase_path)
            if not result.isEmpty():
                new_path = result
        else: # Human-drawn stroke
            element_count = path.elementCount()
            i = 0
            while i < element_count:
                e = path.elementAt(i)
                point = QPointF(e.x, e.y)
                if not erase_path.contains(point):
                    if e.type == QPainterPath.ElementType.MoveToElement: new_path.moveTo(point)
                    elif e.type == QPainterPath.ElementType.LineToElement: new_path.lineTo(point)
                    elif e.type == QPainterPath.ElementType.CurveToElement:
                        if i + 2 < element_count:
                            c1, c2 = path.elementAt(i + 1), path.elementAt(i + 2)
                            c1_p, c2_p = QPointF(c1.x, c1.y), QPointF(c2.x, c2.y)
                            if not (erase_path.contains(c1_p) or erase_path.contains(c2_p)):
                                new_path.cubicTo(point, c1_p, c2_p)
                        i += 2
                else:
                    if (i + 1) < element_count:
                        next_e = path.elementAt(i + 1)
                        next_p = QPointF(next_e.x, next_e.y)
                        if not erase_path.contains(next_p):
                            new_path.moveTo(next_p)
                            if next_e.type == QPainterPath.ElementType.CurveToDataElement:
                                i += 2
                i += 1

        if new_path.isEmpty():
            self._scene.removeItem(item)
        else:
            item.setPath(new_path)

    def set_brush_size(self, size, scaled_size):
        self.brush_size = size
        self.brush_cursor = self.create_inpaint_cursor("brush", scaled_size)

    def set_eraser_size(self, size, scaled_size):
        self.eraser_size = size
        self.eraser_cursor = self.create_inpaint_cursor("eraser", scaled_size)

    def set_pen_size(self, size, scaled_size):
        self.pen_size = size
        self.pen_scaled_size = scaled_size
        self.pen_cursor = self.create_inpaint_cursor("pen", scaled_size)
        if self.viewer.current_tool == 'pen':
            self.viewer.setCursor(self.pen_cursor)

    def set_pen_color(self, color):
        """Imposta il colore della penna (e del secchiello) e aggiorna il cursore."""
        self.painting_color = QColor(color)
        self.pen_cursor = self.create_inpaint_cursor("pen", self.pen_scaled_size)
        if self.viewer.current_tool == 'pen':
            self.viewer.setCursor(self.pen_cursor)

    def set_shape_fill_color(self, color):
        """Imposta il colore di riempimento delle forme geometriche."""
        self.shape_fill_color = QColor(color)

    def create_inpaint_cursor(self, cursor_type, size):
        size = max(1, size)
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        if cursor_type == "brush":
            painter.setBrush(QBrush(QColor(255, 0, 0, 127)))
            painter.setPen(Qt.PenStyle.NoPen)
        elif cursor_type == "eraser":
            painter.setBrush(QBrush(QColor(0, 0, 0, 0)))
            painter.setPen(QColor(0, 0, 0, 127))
        elif cursor_type == "pen":
            # Anteprima del colore scelto, con bordo nero per leggerla su
            # sfondi chiari (stesso comportamento della v2).
            color = QColor(self.painting_color)
            color.setAlpha(127)
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(QColor(0, 0, 0, 200), 1))
        else:
            painter.setBrush(QBrush(QColor(0, 0, 0, 127)))
            painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(0, 0, (size - 1), (size - 1))
        painter.end()
        return QCursor(pixmap, size // 2, size // 2)
    
    def save_brush_strokes(self) -> List[Dict]:
        strokes = []
        
        # Also collect any currently visible strokes
        for item in self._scene.items():
            # Le forme utente ShapeItem non sono QGraphicsPathItem: vanno
            # salvate separatamente in save_shape_strokes.
            if not isinstance(item, QGraphicsPathItem) or item == self.viewer.photo:
                continue
            # Le forme utente (linea, rettangolo, ellisse) vengono salvate
            # separatamente in save_shape_strokes per non duplicarle.
            if getattr(item, "_is_shape", False):
                continue
            # Il colore del pennello e' significativo solo per i riempimenti
            # baloon e per le maschere di segmentazione (#80ff0000). I tratti
            # disegnati a mano con la penna/il pennello di Painting non hanno
            # un riempimento reale: il QBrush predefinito e' NoBrush ma con
            # colore nero '#ff000000', che verrebbe interpretato come un
            # riempimento nero nell'esportazione (CBZ/ZIP/PDF/PSD), facendo
            # apparire le pennellate nere invece che del colore scelto.
            # Lo normalizziamo a trasparente cosi' il tratto viene
            # rasterizzato solo come contorno col colore della penna.
            brush_color = item.brush().color().name(QColor.HexArgb)
            is_baloon = bool(getattr(item, '_baloon_fill', False))
            if not is_baloon and brush_color != "#80ff0000":
                brush_color = "#00000000"
            strokes.append({
                    'path': item.path(),
                    'pen': item.pen().color().name(QColor.HexArgb),
                    'brush': brush_color,
                    'width': item.pen().width(),
                    'z': item.zValue(),
                    # Forme del riempimento baloon: vanno ricaricate con
                    # riempimento e senza contorno (pen NoPen).
                    'baloon_fill': is_baloon,
                })
        return strokes

    def load_brush_strokes(self, strokes: List[Dict]):
        self.clear_brush_strokes(page_switch=True)
        for stroke in reversed(strokes):
            is_baloon_fill = bool(stroke.get('baloon_fill', False))
            if is_baloon_fill:
                pen = QPen(Qt.PenStyle.NoPen)
                pen.setWidth(0)
                brush = QBrush(QColor(stroke['brush']))
                item = self._scene.addPath(stroke['path'], pen, brush)
            else:
                pen = QPen()
                pen.setColor(QColor(stroke['pen']))
                pen.setWidth(stroke['width'])
                pen.setStyle(Qt.SolidLine)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                brush = QBrush(QColor(stroke['brush']))
                if brush.color() == QColor("#80ff0000"):
                    item = self._scene.addPath(stroke['path'], pen, brush)
                else:
                    item = self._scene.addPath(stroke['path'], pen)
            # I tratti appena disegnati hanno zValue 0.8 (vedi start_stroke):
            # senza questo, quelli ricaricati finiscono sotto la foto (zValue 0)
            # e non si vedono, pur essendo correttamente nel modello.
            item.setZValue(stroke.get('z', 0.8))
            if is_baloon_fill:
                item._baloon_fill = True
        self._scene.update()

    def clear_brush_strokes(self, page_switch=False):
        if page_switch:      
            items_to_remove = [item for item in self._scene.items()
                               if (isinstance(item, (QGraphicsPathItem, ShapeItem))
                                   and item != self.viewer.photo)]
            for item in items_to_remove:
                self._scene.removeItem(item)
            self.viewer.shape_items.clear()
            self._scene.update()
        else:
            command = ClearBrushStrokesCommand(self.viewer)
            self.viewer.command_emitted.emit(command)
            
    # --- Forme utente (linea, rettangolo, ellisse) -------------------------
    def save_shape_strokes(self) -> List[Dict]:
        """Serializza solo le forme disegnate dall'utente (linea, rettangolo, ellisse).

        I brush strokes e i segmenti di segmentazione restano in
        ``brush_strokes``: qui raccogliamo esclusivamente gli item ``ShapeItem``.
        """
        strokes = []
        for item in self._scene.items():
            if isinstance(item, ShapeItem):
                strokes.append(item.to_state())
        return strokes

    def load_shape_strokes(self, strokes: List[Dict]):
        """Ricrea le forme utente nella scena."""
        if not strokes:
            return
        for stroke in strokes:
            try:
                item = ShapeItem.from_state(stroke)
                self._scene.addItem(item)
                self.viewer.add_shape_item(item)
            except Exception:
                continue
        self._scene.update()
            
    def clear_brush_strokes_in_scene_rects(self, scene_rects):
        """Clear only strokes covered by completed webtoon inpainting patches."""
        if not scene_rects:
            return
        self.viewer.command_emitted.emit(ClearBrushStrokesCommand(self.viewer, scene_rects))

    # --- Secchiello (bucket fill) ------------------------------------------
    def flood_fill_at(self, scene_pos: QPointF):
        """Flood fill sul pixmap della pagina (porting da v2, esecuzione sincrona).

        La versione asincrona con rate-limiting sara' aggiunta in un secondo
        momento; per ora l'operazione e' comunque annullabile tramite
        ``BucketFillCommand`` sullo stack undo della pagina corrente.
        """
        if not self.viewer.hasPhoto():
            return
        pixmap = self.viewer.photo.pixmap()
        if pixmap is None or pixmap.isNull():
            return

        local_pos = self.viewer.photo.mapFromScene(scene_pos)
        x, y = int(local_pos.x()), int(local_pos.y())
        width, height = pixmap.width(), pixmap.height()
        if not (0 <= x < width and 0 <= y < height):
            return

        try:
            import cv2
        except ImportError:
            return

        # QPixmap/QImage restano sul thread GUI; solo cv2 lavora sull'array.
        qimage = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB888)
        ptr = qimage.bits()
        arr = np.array(ptr).reshape((height, qimage.bytesPerLine()))
        arr = arr[:, :width * 3].reshape((height, width, 3)).copy()
        arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

        color = self.painting_color
        fill_bgr = (color.blue(), color.green(), color.red())
        tol = int(self.bucket_fill_tolerance)
        mask = np.zeros((height + 2, width + 2), np.uint8)
        cv2.floodFill(
            arr, mask, (x, y), fill_bgr,
            (tol, tol, tol), (tol, tol, tol), cv2.FLOODFILL_FIXED_RANGE
        )
        arr = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)

        new_qimage = QImage(arr.data, width, height, width * 3, QImage.Format.Format_RGB888)
        new_pixmap = QPixmap.fromImage(new_qimage.copy())
        if new_pixmap.isNull():
            return

        old_pixmap = pixmap.copy()
        self.viewer.photo.setPixmap(new_pixmap)
        self._scene.update()
        self._sync_image_data(new_pixmap)

        from app.ui.commands.bucket import BucketFillCommand
        command = BucketFillCommand(self.viewer, old_pixmap, new_pixmap)
        self.viewer.command_emitted.emit(command)

    # --- Riempimento baloon (alternativa al secchiello) -------------------
    def baloon_fill_at(self, scene_pos: QPointF):
        """Clic dentro un baloon: identifica i bordi del baloon e sovrappone
        una forma con il colore selezionato in "Colore Penna/Secchiello".

        È un'operazione non distruttiva: crea un QGraphicsPathItem sovrapposto
        al pixmap anziché riscrivere i pixel dell'immagine.
        """
        if not self.viewer.hasPhoto():
            return
        # La modalità webtoon ha uno stato immagine dedicato: per ora il
        # riempimento baloon lavora solo sul photo singolo.
        if getattr(self.viewer, "webtoon_mode", False):
            return
        photo = self.viewer.photo
        if photo is None:
            return
        pixmap = photo.pixmap()
        if pixmap is None or pixmap.isNull():
            return

        local_pos = photo.mapFromScene(scene_pos)
        x, y = int(local_pos.x()), int(local_pos.y())
        width, height = pixmap.width(), pixmap.height()
        if not (0 <= x < width and 0 <= y < height):
            return

        try:
            import cv2
        except ImportError:
            return

        qimage = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB888)
        ptr = qimage.bits()
        arr = np.array(ptr).reshape((height, qimage.bytesPerLine()))
        arr = arr[:, :width * 3].reshape((height, width, 3)).copy()
        arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

        # 1) Colore di riempimento: quello scelto in "Colore Penna/Secchiello"
        fill_color = QColor(self.painting_color)

        # 2) Flood fill limitato ai colori simili: resta dentro i bordi del baloon
        tol = max(0, int(getattr(self, "baloon_fill_tolerance",
                                 self.bucket_fill_tolerance)))
        seed_mask = np.zeros((height + 2, width + 2), np.uint8)
        tmp = arr.copy()
        cv2.floodFill(tmp, seed_mask, (x, y), (0, 0, 0),
                      (tol, tol, tol), (tol, tol, tol), cv2.FLOODFILL_FIXED_RANGE)
        region = (seed_mask[1:-1, 1:-1] * 255).astype(np.uint8)

        # 3) Chiude micro-buchi (tratto di testo, antialiasing)
        region = cv2.morphologyEx(region, cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))

        # 4) Contorno esterno dell'area
        contours, _ = cv2.findContours(region.copy(), cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return
        cnt = max(contours, key=cv2.contourArea)
        pts = cnt.squeeze(1)
        if pts.ndim != 2 or pts.shape[0] < 3:
            return

        # 5) Forma sovrapposta con il colore campionato
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        x0, y0 = [int(v) for v in pts[0]]
        path.moveTo(x0, y0)
        for px, py in pts[1:]:
            path.lineTo(int(px), int(py))
        path.closeSubpath()

        item = QtWidgets.QGraphicsPathItem(path)
        item.setPen(QPen(Qt.PenStyle.NoPen))
        item.setBrush(QBrush(fill_color))
        item.setZValue(0.9)
        item._baloon_fill = True

        self._scene.addItem(item)
        self._scene.update()

        from app.ui.commands.baloon_fill import BaloonFillCommand
        self.viewer.command_emitted.emit(BaloonFillCommand(self.viewer, item, added=True))

    def _sync_image_data(self, pixmap):
        """Mantiene ``controller.image_data`` allineato al pixmap mostrato."""
        try:
            viewer = self.viewer
            if getattr(viewer, "webtoon_mode", False):
                return  # la modalita' webtoon ha uno stato immagine dedicato
            controller = viewer.window()
            if controller is None or not hasattr(controller, "image_data"):
                return
            files = getattr(controller, "image_files", None)
            idx = getattr(controller, "curr_img_idx", -1)
            if not files or idx < 0 or idx >= len(files):
                return
            qimage = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB888)
            w, h = qimage.width(), qimage.height()
            ptr = qimage.bits()
            arr = np.array(ptr).reshape((h, qimage.bytesPerLine()))
            controller.image_data[files[idx]] = arr[:, :w * 3].reshape((h, w, 3)).copy()
        except Exception:
            pass

    def _is_inpaint_stroke(self, item):
        """Distingue i tratti che devono diventare maschera di inpainting.

        Come nella v2 contano solo i tratti generati dalla segmentazione
        (fill ``#80ff0000``) e quelli disegnati con il pennello inpainting
        (penna rossa semitrasparente). I tratti della penna di Painting sono
        annotazioni visive e non devono cancellare l'immagine.
        """
        try:
            generated = (
                QColor(item.brush().color().name(QColor.HexArgb)) == "#80ff0000"
            )
            manual = (
                item.pen().color().name(QColor.HexArgb)
                == QColor(self.brush_color).name(QColor.HexArgb)
            )
            return generated or manual
        except Exception:
            return False

    def has_drawn_elements(self):
        for item in self._scene.items():
            if (isinstance(item, QGraphicsPathItem)
                    and item != self.viewer.photo
                    and self._is_inpaint_stroke(item)):
                return True
        return False

    def generate_mask_from_strokes(self):
        if not self.viewer.hasPhoto(): 
            return None
        
        # Check if there are any brush strokes to process
        if not self.has_drawn_elements():
            return None

        # Handle webtoon mode vs regular mode for getting dimensions
        is_webtoon_mode = self.viewer.webtoon_mode
        if is_webtoon_mode:
            # In webtoon mode, use visible area dimensions
            visible_image, mappings = self.viewer.get_visible_area_image()
            if visible_image is None:
                return None
            height, width = visible_image.shape[:2]
        else:
            # Regular mode - use photo dimensions
            image_rect = self.viewer.photo.boundingRect()
            width, height = int(image_rect.width()), int(image_rect.height())
        
        # Ensure we have valid dimensions
        if width <= 0 or height <= 0:
            return None
        
        human_qimg = QImage(width, height, QImage.Format_Grayscale8)
        gen_qimg = QImage(width, height, QImage.Format_Grayscale8)
        human_qimg.fill(0)
        gen_qimg.fill(0)

        human_painter, gen_painter = QPainter(human_qimg), QPainter(gen_qimg)
        
        # Get transformation values for debug logging
        visible_scene_top = 0
        visible_scene_left = 0
        
        # Set up coordinate transformation for webtoon mode
        if is_webtoon_mode:
            
            # Don't use viewport bounds - use the actual visible area bounds from the mappings
            visible_image, mappings = self.viewer.get_visible_area_image()
            if mappings:
                # Get the top-left corner of the visible area in scene coordinates
                # Use scene_y_start which is the actual scene coordinate where the visible area starts
                visible_scene_top = mappings[0]['scene_y_start']
                visible_scene_left = 0  # Assuming webtoon width starts at 0
                
                # Transform from scene coordinates to visible area image coordinates
                human_painter.translate(-visible_scene_left, -visible_scene_top)
                gen_painter.translate(-visible_scene_left, -visible_scene_top)
            else:
                # Fallback: no transformation if no mappings
                print(f"[DEBUG] No mappings available, using direct scene coordinates")
        
        human_pen = QPen(QColor(255, 255, 255), self.brush_size)
        # Generated segmentation paths already encode the dilated automatic
        # mask.  Rasterize their fill only: adding an outline and dilating it
        # again makes manual Clean cover substantially more than Automatic.
        gen_pen = QPen(Qt.PenStyle.NoPen)
        human_painter.setPen(human_pen)
        gen_painter.setPen(gen_pen)
        brush = QBrush(QColor(255, 255, 255))
        human_painter.setBrush(brush)
        gen_painter.setBrush(brush)

        for item in self._scene.items():
            if (isinstance(item, QGraphicsPathItem)
                    and item != self.viewer.photo
                    and self._is_inpaint_stroke(item)):
                generated = QColor(item.brush().color().name(QColor.HexArgb)) == "#80ff0000"
                painter = gen_painter if generated else human_painter
                # Get the path bounding rect to see where the stroke is
                item_pos = item.pos()
                # Draw the path - the painter already has the transformation applied
                # We need to draw at the item position + path coordinates
                painter.save()
                painter.translate(item_pos)
                painter.drawPath(item.path())
                painter.restore()
        
        human_painter.end()
        gen_painter.end()
        
        def qimage_to_np(qimg):
            # Check for valid dimensions
            if qimg.width() <= 0 or qimg.height() <= 0:
                return np.zeros((max(1, qimg.height()), max(1, qimg.width())), dtype=np.uint8)
            
            ptr = qimg.constBits()
            arr = np.array(ptr).reshape(qimg.height(), qimg.bytesPerLine())
            return arr[:, :qimg.width()]
            
        human_mask = qimage_to_np(human_qimg)
        gen_mask = qimage_to_np(gen_qimg)

        # Human brush strokes are intentionally expanded for forgiving manual
        # cleanup.  Generated segmentation paths must retain their original
        # automatic-mask geometry.
        # A one-pixel halo catches antialiased edges without making the actual
        # cleanup area noticeably wider than the brush the user painted.
        human_mask = imk.dilate(human_mask, np.ones((3, 3), np.uint8), iterations=1)

        # Combine masks (bitwise_or equivalent)
        final_mask = np.where((human_mask > 0) | (gen_mask > 0), 255, 0).astype(np.uint8)
        return final_mask
    
    def draw_segmentation_lines(self, text_bbox, image=None, stroke=None):
        if stroke is None:
            stroke = self.make_segmentation_stroke_data(text_bbox, image)
        if stroke is None:
            return

        # Wrap in one GraphicsPathItem & emit
        fill_color = QtGui.QColor(255, 0, 0, 128)  # Semi-transparent red
        outline_color = QtGui.QColor(255, 0, 0)    # Solid red
        item = QtWidgets.QGraphicsPathItem(stroke['path'])
        item.setPen(QtGui.QPen(outline_color, 2, QtCore.Qt.SolidLine))
        item.setBrush(QtGui.QBrush(fill_color))

        self.viewer.command_emitted.emit(SegmentBoxesCommand(self.viewer, [item]))
        
        # Ensure the rectangles are visible
        self.viewer._scene.update()

    def make_segmentation_stroke_data(self, text_bbox, image=None):
        blk = text_bbox if hasattr(text_bbox, "xyxy") else None
        bbox = blk.xyxy if blk is not None else text_bbox
        if bbox is None or len(bbox) < 4:
            return None

        # 1) Use text_bbox coordinates directly
        min_x, min_y, max_x, max_y = [int(v) for v in bbox]
        w, h = max_x - min_x + 1, max_y - min_y + 1

        # 2) Get the image
        visible_scene_top = 0
        visible_scene_left = 0
        if image is None:
            if self.viewer.webtoon_mode:
                visible_image, mappings = self.viewer.get_visible_area_image()
                if visible_image is not None and mappings:
                    image = visible_image
                    visible_scene_top = mappings[0]['scene_y_start']
                    visible_scene_left = 0
                    img_min_x = int(min_x - visible_scene_left)
                    img_min_y = int(min_y - visible_scene_top)
                    img_max_x = int(max_x - visible_scene_left)
                    img_max_y = int(max_y - visible_scene_top)
                else:
                    image = None
            else:
                image = self.viewer.get_image_array()
        else:
            # Image is provided directly (e.g. from background or multi-page worker)
            if self.viewer.webtoon_mode:
                img_min_x = min_x
                img_min_y = min_y
                img_max_x = max_x
                img_max_y = max_y

        crop_mask = None
        cx1, cy1 = 0, 0
        if image is not None:
            try:
                if blk is not None and not self.viewer.webtoon_mode:
                    crop_mask, bounds = build_block_mask_data(
                        image,
                        blk,
                        default_padding=5,
                        require_text_or_translation=False,
                        clip_to_bubble=True,
                    )
                    if crop_mask is not None and bounds is not None:
                        cx1, cy1, _cx2, _cy2 = [int(v) for v in bounds]
                else:
                    if self.viewer.webtoon_mode:
                        crop_bbox = [img_min_x, img_min_y, img_max_x, img_max_y]
                    else:
                        crop_bbox = [min_x, min_y, max_x, max_y]

                    cx1, cy1, cx2, cy2 = adjust_text_line_coordinates(crop_bbox, 10, 10, image)
                    crop = image[cy1:cy2, cx1:cx2]

                    crop_mask = detect_content_mask_in_bbox(crop)
                    if crop_mask is not None and np.any(crop_mask):
                        close_kernel = imk.get_structuring_element(imk.MORPH_RECT, (3, 3))
                        crop_mask = imk.morphology_ex(crop_mask, imk.MORPH_CLOSE, close_kernel)
                        dil_kernel = np.ones((5, 5), np.uint8)
                        crop_mask = imk.dilate(crop_mask, dil_kernel, iterations=1)
            except Exception as e:
                print(f"Failed to generate pixel-accurate mask in make_segmentation_stroke_data: {e}")
                crop_mask = None

        if crop_mask is not None and np.any(crop_mask):
            contours, _ = imk.find_contours(crop_mask)
            path = QtGui.QPainterPath()
            path.setFillRule(Qt.FillRule.WindingFill)
            for cnt in contours:
                pts = cnt.squeeze(1)
                if pts.ndim != 2 or pts.shape[0] < 3:
                    continue
                x0, y0 = pts[0]
                offset_x = cx1 + visible_scene_left
                offset_y = cy1 + visible_scene_top
                path.moveTo(x0 + offset_x, y0 + offset_y)
                for x, y in pts[1:]:
                    path.lineTo(x + offset_x, y + offset_y)
                path.closeSubpath()
        else:
            # Fallback to block bounding box if crop mask generation fails
            path = QtGui.QPainterPath()
            path.addRect(min_x, min_y, w, h)

        if path.isEmpty():
            return None

        stroke = {
            'path': path,
            'pen': QColor(255, 0, 0).name(QColor.HexArgb),
            'brush': QColor(255, 0, 0, 128).name(QColor.HexArgb),
            'width': 2,
        }
        return stroke

    # def draw_segmentation_lines(self, bboxes, layers: int = 1, scale_factor: float = 1.0):
    #     if not self.viewer.hasPhoto() or not bboxes: return
        
    #     all_points = np.array(bboxes).reshape(-1, 2)
    #     centroid = np.mean(all_points, axis=0)

    #     scaled_segments = []
    #     for x1, y1, x2, y2 in bboxes:
    #         p1 = (np.array([x1, y1]) - centroid) * scale_factor + centroid
    #         p2 = (np.array([x2, y2]) - centroid) * scale_factor + centroid
    #         scaled_segments.append((*p1, *p2))
            
    #     fill_color = QColor(255, 0, 0, 128)
    #     outline_color = QColor(255, 0, 0)
    #     pen = QPen(outline_color, 2, Qt.SolidLine)
    #     brush = QBrush(fill_color)

    #     items = []
    #     for _ in range(layers):
    #         for x1, y1, x2, y2 in scaled_segments:
    #             path = QPainterPath()
    #             path.addRect(QtCore.QRectF(x1, y1, x2 - x1, y2 - y1))
    #             path_item = QGraphicsPathItem(path)
    #             path_item.setPen(pen)
    #             path_item.setBrush(brush)
    #             items.append(path_item)
        
    #     if items:
    #         command = SegmentBoxesCommand(self.viewer, items)
    #         self.viewer.command_emitted.emit(command)
