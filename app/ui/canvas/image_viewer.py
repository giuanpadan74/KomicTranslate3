import numpy as np
from typing import List, Dict, Tuple

from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtWidgets import QGraphicsView, QGraphicsPixmapItem, QGraphicsScene
from PySide6.QtCore import Signal, Qt, QRectF, QPointF

from .text_item import TextBlockItem
from .text.text_item_properties import TextItemProperties
from .rectangle import MoveableRectItem
from .rotate_cursor import RotateHandleCursors
from .drawing_manager import DrawingManager
from .webtoons.webtoon_manager import LazyWebtoonManager
from .interaction_manager import InteractionManager
from .event_handler import EventHandler
from .svg_item import SvgItem
from .svg_selection_overlay import ShapeSelectionOverlay
from .shape_item import ShapeItem
from app.controllers.text_centering import find_block_for_item
from app.ui.commands.svg import DeleteSvgItemsCommand, DeleteShapeItemsCommand


class ImageViewer(QGraphicsView):
    # Signals
    rectangle_created = Signal(MoveableRectItem)
    rectangle_selected = Signal(QRectF)
    rectangle_deleted = Signal(QRectF)
    command_emitted = Signal(QtGui.QUndoCommand)
    connect_rect_item = Signal(MoveableRectItem)
    connect_text_item =  Signal(TextBlockItem)
    # Tastiera: click sull'immagine mentre il tool e' attivo.
    tastiera_place_requested = Signal(object)
    page_changed = Signal(int)
    clear_text_edits = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        
        # Core Setup
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.photo = QGraphicsPixmapItem()
        self.photo.setShapeMode(QGraphicsPixmapItem.BoundingRectShape)
        self._scene.addItem(self.photo)

        # Managers using Composition
        self.drawing_manager = DrawingManager(self)
        self.webtoon_manager = LazyWebtoonManager(self)
        self.interaction_manager = InteractionManager(self)
        self.event_handler = EventHandler(self)

        # Viewer Properties
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setBackgroundBrush(QtGui.QBrush(QtGui.QColor(30, 30, 30)))
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
        self.viewport().grabGesture(Qt.GestureType.PanGesture)
        # Default to NoDrag; only enable ScrollHandDrag when explicit 'pan' tool is active
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        
        # State
        self.empty = True
        self.zoom = 0
        self.current_tool = None
        self.panning = False
        self.pan_start_pos = None
        self.last_pan_pos = QtCore.QPoint()
        self.total_scale_factor = 0.2 
        self.rotate_cursors = RotateHandleCursors()
        self.webtoon_view_state = {}

        # Page detection state (used by webtoon and event handlers)
        self._programmatic_scroll = False
        
        # Item lists
        self.rectangles: list[MoveableRectItem] = []
        self.text_items: list[TextBlockItem] = []
        self.svg_items: list[SvgItem] = []
        self.shape_items: list[ShapeItem] = []
        self.selected_rect: MoveableRectItem = None
        self.shape_overlay = ShapeSelectionOverlay(self)
        self._scene.selectionChanged.connect(self.viewport().update)

        # View toggles (porting dalla v2)
        self.text_boxes_hidden = False
        self._detected_boxes_highlight = False
        self._original_overlay = None
        
        # Box drawing state
        self.start_point: QPointF = None
        self.current_rect: MoveableRectItem = None

    # Properties to maintain public API
    @property
    def webtoon_mode(self):
        """Read-only proxy to check if webtoon mode is active."""
        return self.webtoon_manager.is_active()

    # Public API
    def hasPhoto(self) -> bool:
        if self.webtoon_mode:
            return not self.empty and len(self.webtoon_manager.loaded_pages) > 0
        return not self.empty
    
    def load_images_webtoon(self, file_paths: List[str], current_page: int = 0) -> bool:
        """Load images using lazy loading strategy."""
        return self.webtoon_manager.load_images_lazy(file_paths, current_page)

    def scroll_to_page(self, page_index: int, position='top'):
        if self.webtoon_mode:
            self.webtoon_manager.scroll_to_page(page_index, position)

    def fitInView(self):
        # Handle lazy webtoon manager
        if self.webtoon_mode:
            if not self.empty and self.webtoon_manager.image_items:
                # Use first loaded image or fallback to first position
                first_item = None
                for i in range(len(self.webtoon_manager.image_file_paths)):
                    if i in self.webtoon_manager.image_items:
                        first_item = self.webtoon_manager.image_items[i]
                        break
                
                if first_item:
                    image_rect = QRectF(first_item.pos(), first_item.boundingRect().size())
                else:
                    # Fallback to estimated first page bounds
                    y_pos = self.webtoon_manager.image_positions[0] if self.webtoon_manager.image_positions else 100
                    height = self.webtoon_manager.image_heights[0] if self.webtoon_manager.image_heights else 1000
                    width = self.webtoon_manager.webtoon_width
                    image_rect = QRectF(0, y_pos, width, height)
                
                if not image_rect.isNull():
                    padding = 20
                    padded_rect = image_rect.adjusted(-padding, -padding, padding, padding)
                    
                    self.setSceneRect(padded_rect)
                    unity = self.transform().mapRect(QRectF(0, 0, 1, 1))
                    self.scale(1 / unity.width(), 1 / unity.height())
                    viewrect = self.viewport().rect()
                    scenerect = self.transform().mapRect(padded_rect)
                    factor = min(viewrect.width() / scenerect.width(),
                                 viewrect.height() / scenerect.height())
                    self.scale(factor, factor)
                    self.centerOn(image_rect.center())
                    
                    # Set the full scene rect for scrolling
                    self.setSceneRect(0, 0, self.webtoon_manager.webtoon_width, self.webtoon_manager.total_height)

        elif self.hasPhoto():
            rect = self.photo.boundingRect()
            if not rect.isNull():
                self.setSceneRect(rect)
                unity = self.transform().mapRect(QRectF(0, 0, 1, 1))
                self.scale(1 / unity.width(), 1 / unity.height())
                viewrect = self.viewport().rect()
                scenerect = self.transform().mapRect(rect)
                factor = min(viewrect.width() / scenerect.width(),
                             viewrect.height() / scenerect.height())
                self.scale(factor, factor)
                self.centerOn(rect.center())

    def _fit_target_rect(self) -> QRectF:
        """Rettangolo dell'immagine da adattare (anche in modalità webtoon)."""
        if self.webtoon_mode:
            items = self.webtoon_manager.image_items
            for i in range(len(self.webtoon_manager.image_file_paths)):
                if i in items:
                    item = items[i]
                    return QRectF(item.pos(), item.boundingRect().size())
            y_pos = self.webtoon_manager.image_positions[0] if self.webtoon_manager.image_positions else 100
            height = self.webtoon_manager.image_heights[0] if self.webtoon_manager.image_heights else 1000
            return QRectF(0, y_pos, self.webtoon_manager.webtoon_width, height)
        return self.photo.boundingRect()

    def fit_to_width(self):
        """Adatta l'immagine alla massima larghezza possibile."""
        try:
            if not self.hasPhoto():
                return
            rect = self._fit_target_rect()
            if rect.isNull():
                return
            self.setSceneRect(rect)
            unity = self.transform().mapRect(QRectF(0, 0, 1, 1))
            if unity.width() > 0 and unity.height() > 0:
                self.scale(1 / unity.width(), 1 / unity.height())
                viewrect = self.viewport().rect()
                scenerect = self.transform().mapRect(rect)
                if scenerect.width() > 0:
                    factor = viewrect.width() / scenerect.width()
                    self.scale(factor, factor)
                    self.centerOn(rect.center())
        except Exception as e:
            print(f"Error in fit_to_width: {str(e)}")

    def fit_to_height(self):
        """Adatta l'immagine alla massima altezza possibile."""
        try:
            if not self.hasPhoto():
                return
            rect = self._fit_target_rect()
            if rect.isNull():
                return
            self.setSceneRect(rect)
            unity = self.transform().mapRect(QRectF(0, 0, 1, 1))
            if unity.width() > 0 and unity.height() > 0:
                self.scale(1 / unity.width(), 1 / unity.height())
                viewrect = self.viewport().rect()
                scenerect = self.transform().mapRect(rect)
                if scenerect.height() > 0:
                    factor = viewrect.height() / scenerect.height()
                    self.scale(factor, factor)
                    self.centerOn(rect.center())
        except Exception as e:
            print(f"Error in fit_to_height: {str(e)}")

    def scroll_up(self):
        """Scorre l'immagine verso l'alto."""
        step = self.viewport().height() // 4
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() - step)

    def scroll_down(self):
        """Scorre l'immagine verso il basso."""
        step = self.viewport().height() // 4
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + step)

    def set_tool(self, tool: str):
        self.current_tool = tool
        if tool == 'pan':
            self.setDragMode(QGraphicsView.ScrollHandDrag)
        elif tool in ['brush', 'eraser']:
            self.setDragMode(QGraphicsView.NoDrag)
            if tool == 'brush':
                cursor = self.drawing_manager.brush_cursor
            else:
                cursor = self.drawing_manager.eraser_cursor
            self.setCursor(cursor)
        elif tool == 'pen':
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(self.drawing_manager.pen_cursor)
        elif tool == 'bucket':
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        elif tool == 'baloon_fill':
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        elif tool == 'svg':
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        elif tool == 'tastiera':
            self.setDragMode(QGraphicsView.NoDrag)
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.NoDrag)

    @property
    def brush_size(self):
        return self.drawing_manager.brush_size

    @brush_size.setter
    def brush_size(self, size: int):
        try:
            self.drawing_manager.set_brush_size(size, size)
        except Exception:
            self.drawing_manager.brush_size = size

    @property
    def eraser_size(self):
        return self.drawing_manager.eraser_size

    @eraser_size.setter
    def eraser_size(self, size: int):
        try:
            self.drawing_manager.set_eraser_size(size, size)
        except Exception:
            self.drawing_manager.eraser_size = size

    # --- Painting (penna / secchiello) -------------------------------------
    @property
    def painting_color(self):
        return self.drawing_manager.painting_color

    @painting_color.setter
    def painting_color(self, color):
        self.drawing_manager.set_pen_color(color)

    @property
    def pen_size(self):
        return self.drawing_manager.pen_size

    @pen_size.setter
    def pen_size(self, size: int):
        self.drawing_manager.set_pen_size(size, size)

    @property
    def bucket_fill_tolerance(self):
        return self.drawing_manager.bucket_fill_tolerance

    @bucket_fill_tolerance.setter
    def bucket_fill_tolerance(self, value):
        self.drawing_manager.bucket_fill_tolerance = int(value)

    def apply_bucket_fill(self, scene_pos):
        """Esegue il flood fill del secchiello nella posizione indicata.

        Tutti gli item sopra il photo (caselle di testo, rettangoli, forme SVG,
        tratti del pennello, ecc.) vengono nascosti temporaneamente così il
        flood fill raggiunge il pixmap della foto anche dove c'è sovrapposizione.
        Al termine vengono ripristinati. Le caselle di testo hanno sfondo
        trasparente, quindi il colore applicato resta visibile attraverso di esse.
        """
        photo = self.photo
        if photo is None:
            return

        overlay_items = [
            item for item in self._scene.items()
            if item is not photo
        ]
        for item in overlay_items:
            try:
                item.setVisible(False)
            except RuntimeError:
                pass

        try:
            self.drawing_manager.flood_fill_at(scene_pos)
        finally:
            for item in overlay_items:
                try:
                    item.setVisible(True)
                except RuntimeError:
                    pass

    def apply_baloon_fill(self, scene_pos):
        """Esegue il riempimento baloon nella posizione indicata.

        Campiona il colore del punto cliccato, identifica l'area racchiusa
        dai bordi e sovrappone una forma di quel colore (non distrugge il
        pixmap della foto).
        """
        photo = self.photo
        if photo is None:
            return
        self.drawing_manager.baloon_fill_at(scene_pos)

    # --- Canvas / SVG ------------------------------------------------------
    def add_svg_item(self, item):
        """Aggiunge una forma SVG alla scena e alla lista di tracking."""
        self._scene.addItem(item)
        if item not in self.svg_items:
            self.svg_items.append(item)
        self.viewport().update()
        return item

    def remove_svg_item(self, item):
        try:
            if item.scene() is self._scene:
                self._scene.removeItem(item)
        except RuntimeError:
            pass
        if item in self.svg_items:
            self.svg_items.remove(item)
        self.viewport().update()

    def get_selected_svg_items(self):
        result = []
        for item in list(self.svg_items):
            try:
                if item.isSelected() and item.scene() is self._scene:
                    result.append(item)
            except RuntimeError:
                continue
        return result

    def deselect_svg_items(self, except_item=None):
        """Deseleziona tutte le forme SVG, salvo quella indicata."""
        for item in list(self.svg_items):
            if item is except_item:
                continue
            try:
                if item.isSelected():
                    item.setSelected(False)
            except RuntimeError:
                continue

    def clear_svg_items(self):
        for item in list(self.svg_items):
            try:
                if item.scene() is self._scene:
                    self._scene.removeItem(item)
            except RuntimeError:
                pass
        self.svg_items.clear()
        self.viewport().update()

    def add_shape_item(self, item: ShapeItem):
        self.shape_items.append(item)

    def remove_shape_item(self, item: ShapeItem):
        try:
            if item.scene() is self._scene:
                self._scene.removeItem(item)
        except RuntimeError:
            pass
        if item in self.shape_items:
            self.shape_items.remove(item)
        self.viewport().update()

    def clear_shape_items(self):
        for item in list(self.shape_items):
            try:
                if item.scene() is self._scene:
                    self._scene.removeItem(item)
            except RuntimeError:
                pass
        self.shape_items.clear()
        self.viewport().update()

    def get_selected_shape_items(self):
        result = []
        for item in list(self.shape_items):
            try:
                if item.isSelected() and item.scene() is self._scene:
                    result.append(item)
            except RuntimeError:
                continue
        return result

    def deselect_shape_items(self, except_item=None):
        """Deseleziona tutte le forme, salvo quella indicata."""
        for item in list(self.shape_items):
            if item is except_item:
                continue
            try:
                if item.isSelected():
                    item.setSelected(False)
            except RuntimeError:
                continue

    def shape_item_at(self, scene_pos: QPointF):
        """Trova la forma geometrica sotto il punto scena."""
        for item in reversed(self.shape_items):
            try:
                if item.scene() is not self._scene:
                    continue
                item_pos = item.mapFromScene(scene_pos)
                if item.shape().contains(item_pos):
                    return item
            except RuntimeError:
                continue
        return None

    # Event Handler Methods (Delegated to EventHandler)
    def mousePressEvent(self, event):
        self.event_handler.handle_mouse_press(event)

    def mouseMoveEvent(self, event):
        self.event_handler.handle_mouse_move(event)

    def mouseReleaseEvent(self, event):
        self.event_handler.handle_mouse_release(event)

    def wheelEvent(self, event):
        self.event_handler.handle_wheel(event)

    def viewportEvent(self, event):
        return self.event_handler.handle_viewport_event(event)

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        overlay = getattr(self, 'shape_overlay', None)
        if overlay is not None:
            overlay.paint(painter)

    def keyPressEvent(self, event):
        # Cancella forme geometriche e SVG selezionate con Canc o Backspace.
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            shape_items = self.get_selected_shape_items()
            svg_items = self.get_selected_svg_items()
            if not shape_items and not svg_items:
                super().keyPressEvent(event)
                return
            items = list(shape_items) + list(svg_items)
            for item in items:
                if isinstance(item, ShapeItem):
                    self.remove_shape_item(item)
                elif isinstance(item, SvgItem):
                    self.remove_svg_item(item)
            if shape_items:
                self.command_emitted.emit(DeleteShapeItemsCommand(self, shape_items))
            if svg_items:
                self.command_emitted.emit(DeleteSvgItemsCommand(self, svg_items))
            event.accept()
            return

        # QGraphicsView consuma le frecce senza propagarle alla finestra
        # principale: le inoltriamo al gestore comune per spostare la casella
        # selezionata anche quando il canvas ha il focus.
        if event.key() in (QtCore.Qt.Key_Left, QtCore.Qt.Key_Right,
                           QtCore.Qt.Key_Up, QtCore.Qt.Key_Down):
            handler = getattr(self.window(), 'handle_arrow_key', None)
            if callable(handler) and handler(event):
                return
        super().keyPressEvent(event)

    def set_br_er_size(self, size, scaled_size):
        if self.current_tool == 'brush':
            self.drawing_manager.set_brush_size(size, scaled_size)
            self.setCursor(self.drawing_manager.brush_cursor)
        elif self.current_tool == 'eraser':
            self.drawing_manager.set_eraser_size(size, scaled_size)
            self.setCursor(self.drawing_manager.eraser_cursor)

    def constrain_point(self, point: QPointF) -> QPointF:
        if self.webtoon_mode:
            return QPointF(
                max(0, min(point.x(), self.webtoon_manager.webtoon_width)),
                max(0, min(point.y(), self.webtoon_manager.total_height))
            )

        elif self.hasPhoto():
            return QPointF(
                max(0, min(point.x(), self.photo.pixmap().width())),
                max(0, min(point.y(), self.photo.pixmap().height()))
            )
        return point

    def get_image_array(self, paint_all=False, include_patches=True):
        """
        Get image array data. In webtoon mode, returns the visible area image.
        In regular mode, returns the single photo image with optional patches/scene items.
        """
        if not self.hasPhoto():
            return None

        # Handle webtoon mode using the webtoon manager's specialized logic
        if self.webtoon_mode:
            result, _ = self.webtoon_manager.get_visible_area_image(paint_all, include_patches)
            return result

        # Handle regular single image mode
        if self.photo.pixmap() is None:
            return None

        qimage = None
        if paint_all:
            # Create a high-resolution QImage
            scale_factor = 2 # Increase this for higher resolution
            pixmap = self.photo.pixmap()
            original_size = pixmap.size()
            scaled_size = original_size * scale_factor

            qimage = QtGui.QImage(scaled_size, QtGui.QImage.Format_ARGB32)
            qimage.fill(Qt.transparent)

            # Create a QPainter with antialiasing
            painter = QtGui.QPainter(qimage)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
            

            original_transform = self.transform()
            self._scene.views()[0].resetTransform()
            self._scene.setSceneRect(0, 0, original_size.width(), original_size.height())
            self._render_scene_fixed(painter)
            painter.end()


            # Scale down the image to the original size
            qimage = qimage.scaled(
                original_size, 
                QtCore.Qt.AspectRatioMode.KeepAspectRatio, 
                QtCore.Qt.TransformationMode.SmoothTransformation
            )

            # Restore the original transformation
            self._scene.views()[0].setTransform(original_transform)
        
        elif include_patches:
            pixmap = self.photo.pixmap()
            qimage = QtGui.QImage(pixmap.size(), QtGui.QImage.Format_ARGB32)
            qimage.fill(Qt.transparent)
            painter = QtGui.QPainter(qimage)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(0, 0, pixmap)
            
            # Updated patch detection logic - patches are now added directly to scene
            for item in self._scene.items():
                if isinstance(item, QGraphicsPixmapItem) and item != self.photo:
                    # Check if this is a patch item (has the hash key data)
                    if item.data(0) is not None:  # HASH_KEY = 0 from PatchCommandBase
                        pos = item.pos()
                        painter.drawPixmap(int(pos.x()), int(pos.y()), item.pixmap())
            painter.end()
        else:
            qimage = self.photo.pixmap().toImage()

        # Convert QImage to image
        qimage = qimage.convertToFormat(QtGui.QImage.Format.Format_RGB888)
        width = qimage.width()
        height = qimage.height()
        bytes_per_line = qimage.bytesPerLine()

        byte_count = qimage.sizeInBytes()
        expected_size = height * bytes_per_line  # bytes per line can include padding

        if byte_count != expected_size:
            print(f"QImage sizeInBytes: {byte_count}, Expected size: {expected_size}")
            print(f"Image dimensions: ({width}, {height}), Format: {qimage.format()}")
            raise ValueError(f"Byte count mismatch: got {byte_count} but expected {expected_size}")

        ptr = qimage.bits()

        # Convert memoryview to a numpy array considering the complete data with padding
        arr = np.array(ptr).reshape((height, bytes_per_line))
        # Exclude the padding bytes, keeping only the relevant image data
        arr = arr[:, :width * 3]
        # Reshape to the correct dimensions without the padding bytes
        arr = arr.reshape((height, width, 3))

        return arr

    def _render_scene_fixed(self, painter: QtGui.QPainter):
        """Renderizza la scena evitando che ``QGraphicsScene.render`` riempia i
        ``QGraphicsPathItem`` col colore nero del ``QBrush`` predefinito.

        I tratti disegnati con la penna/il pennello di Painting vengono creati
        con ``scene.addPath(path, pen)`` e nessun pennello: il ``QBrush`` di
        default è ``NoBrush`` ma con colore ``#ff000000`` (nero). Su un
        ``QImage``, ``scene.render`` riempie comunque il path di quel colore
        nero, facendo apparire le pennellate bianche come nere nell'esportazione
        immagine singola (``save_current_image``).

        Impostando temporaneamente il pennello a trasparente prima del render e
        ripristinandolo dopo, il tratto viene tracciato solo col colore della
        penna (es. bianco), senza effetti collaterali sulla scena visualizzata.
        """
        path_items = [
            it for it in self._scene.items()
            if isinstance(it, QtWidgets.QGraphicsPathItem) and it != self.photo
        ]
        saved = {id(it): it.brush() for it in path_items}
        try:
            for it in path_items:
                it.setBrush(QtGui.QBrush(QtCore.Qt.transparent))
            self._scene.render(painter)
        finally:
            for it in path_items:
                it.setBrush(saved[id(it)])

    def qimage_from_array(self, img_array: np.ndarray):
        height, width, channel = img_array.shape
        bytes_per_line = 3 * width
        qimage = QtGui.QImage(img_array.data, width, height, bytes_per_line, QtGui.QImage.Format.Format_RGB888)
        return qimage

    def display_image_array(self, img_array: np.ndarray, fit: bool = True):
        qimage = self.qimage_from_array(img_array)
        pixmap = QtGui.QPixmap.fromImage(qimage)
        self.clear_scene()
        self.setPhoto(pixmap, fit=fit)

    def clear_scene(self):
        self.webtoon_manager.clear() 
        self._scene.clear()
        self._original_overlay = None
        self.rectangles.clear()
        self.text_items.clear()
        self.svg_items.clear()
        self.selected_rect = None
        self.photo = QGraphicsPixmapItem()
        self.photo.setShapeMode(QGraphicsPixmapItem.BoundingRectShape)
        self._scene.addItem(self.photo)

    def setPhoto(self, pixmap: QtGui.QPixmap = None, fit: bool = True):
        if pixmap and not pixmap.isNull():
            self.empty = False
            self.photo.setPixmap(pixmap)
            if fit:
                self.fitInView()
        else:
            self.empty = True
            self.photo.setPixmap(QtGui.QPixmap())
        self.zoom = 0

    def get_mask_for_inpainting(self):
        mask = self.drawing_manager.generate_mask_from_strokes()
        return mask
    
    def create_rect_item(self, rect: QRectF, scene_pos: QPointF = None) -> MoveableRectItem:
        rect_item = MoveableRectItem(rect, None)
        self._scene.addItem(rect_item)
        return rect_item

    def add_rectangle(self, rect: QRectF, position: QPointF, rotation: float = 0, origin: QPointF = None) -> MoveableRectItem:
        rect_item = self.create_rect_item(rect)
        rect_item.setPos(position)
        rect_item.setRotation(rotation)
        if origin:
            rect_item.setTransformOriginPoint(origin)
        self.connect_rect_item.emit(rect_item)
        self.rectangles.append(rect_item)
        if getattr(self, "_detected_boxes_highlight", False):
            # Rinumera tutti i badge: nuove caselle, numeri sempre sequenziali.
            self.set_detected_boxes_highlight(True)
        return rect_item

    def _active_rectangles(self):
        """Rettangoli ancorapresenti nella scena (i comandi di undo/redo
        possono lasciare riferimenti ormai rimossi in ``self.rectangles``)."""
        active = []
        for rect_item in list(self.rectangles):
            try:
                if rect_item.scene() is self._scene:
                    active.append(rect_item)
            except RuntimeError:
                continue
        return active

    def _marker_numbers_for_text_items(self):
        """Associa ogni casella di testo al numero del suo blocco rilevato.

        Dopo il rendering i blocchi restano in ``blk_list`` ma i rettangoli
        non ci sono piu': i marcatori vanno allora sulle caselle di testo,
        mantenendo la stessa numerazione dei blocchi.
        """
        main = self.parent()
        blk_list = list(getattr(main, 'blk_list', None) or [])
        active = []
        for item in list(self.text_items):
            try:
                if item.scene() is self._scene:
                    active.append(item)
            except RuntimeError:
                continue

        item_blocks = {}
        for item in active:
            try:
                item_blocks[item] = find_block_for_item(item, blk_list)
            except RuntimeError:
                item_blocks[item] = None

        numbers = {}
        used = set()
        # Prima i blocchi noti, nell'ordine del rilevamento.
        for index, blk in enumerate(blk_list, start=1):
            for item in active:
                if item in numbers:
                    continue
                if item_blocks.get(item) is blk:
                    numbers[item] = index
                    used.add(index)
                    break
        # Poi le caselle libere (Tastiera), con i primi numeri disponibili.
        number = 1
        for item in active:
            if item in numbers:
                continue
            while number in used:
                number += 1
            numbers[item] = number
            used.add(number)
            number += 1
        return numbers

    def set_detected_boxes_highlight(self, enabled: bool):
        """Mostra/nasconde i marcatori rotondi numerati sulle caselle.

        Con i rettangoli presenti i badge vanno su di essi; dopo il rendering,
        quando i rettangoli sono stati rimossi, vanno sulle caselle di testo
        cosi' il pulsante "Marcatori" continua a funzionare da on/off.
        """
        self._detected_boxes_highlight = bool(enabled)
        active_rects = self._active_rectangles()

        if active_rects:
            for number, rect_item in enumerate(active_rects, start=1):
                try:
                    rect_item.set_detected_highlight(
                        self._detected_boxes_highlight, number=number
                    )
                except (RuntimeError, AttributeError):
                    continue
            for item in list(self.text_items):
                try:
                    item.set_detected_highlight(False)
                except (RuntimeError, AttributeError):
                    continue
        else:
            for item, number in self._marker_numbers_for_text_items().items():
                try:
                    item.set_detected_highlight(
                        self._detected_boxes_highlight, number=number
                    )
                except (RuntimeError, AttributeError):
                    continue
        self._scene.update()
    
    def add_text_item(self, properties) -> TextBlockItem:
        """
        Create and add a TextBlockItem to the scene using TextItemProperties.
        
        Args:
            properties: TextItemProperties dataclass containing all text item settings
            
        Returns:
            TextBlockItem: The created text item
        """
        
        # If properties is a dict, convert to TextItemProperties
        if isinstance(properties, dict):
            properties = TextItemProperties.from_dict(properties)
        
        # Create the TextBlockItem with the most up-to-date construction logic
        # Based on the load_state function which has the most complete setup
        item = TextBlockItem(
            text=properties.text, 
            font_family=properties.font_family,
            font_size=properties.font_size, 
            render_color=properties.text_color,
            alignment=properties.alignment, 
            line_spacing=properties.line_spacing,
            outline_color=properties.outline_color, 
            outline_width=properties.outline_width,
            bold=properties.bold, 
            italic=properties.italic, 
            underline=properties.underline,
            direction=properties.direction,
        )
        
        # Apply width if specified
        if properties.width is not None:
            item.set_text(properties.text, properties.width)
        
        # Set direction if specified
        item.set_direction(properties.direction)
        
        # Set transform origin if specified
        if properties.transform_origin:
            item.setTransformOriginPoint(QPointF(*properties.transform_origin))
        
        # Set position, rotation, and scale
        item.setPos(QPointF(*properties.position))
        item.setRotation(properties.rotation)
        item.setScale(properties.scale)

        item.set_vertical(bool(properties.vertical))
        item.set_color(properties.text_color)

        # Link persistente al blocco, usato per ritrovarlo dopo la centratura.
        item.block_center = getattr(properties, 'block_center', None)

        # Set selection outlines
        item.selection_outlines = properties.selection_outlines.copy()
        
        # Update the item
        item.update()

        # Add to scene and track
        self._scene.addItem(item)
        self.text_items.append(item)
        
        # Emit the connect signal for the text item
        self.connect_text_item.emit(item)

        # Rispetta lo stato "Nascondi testo" per le caselle appena create.
        if getattr(self, "text_boxes_hidden", False):
            item.setVisible(False)

        if getattr(self, "_detected_boxes_highlight", False):
            # Dopo il rendering i marcatori vivono sulle caselle di testo.
            self.set_detected_boxes_highlight(True)

        return item

    # --- Vista: caselle di testo ------------------------------------------
    def set_text_boxes_visible(self, visible: bool) -> bool:
        """Mostra/nasconde tutte le caselle di testo; True se cambiato qualcosa."""
        from shiboken6 import isValid

        self.text_boxes_hidden = not bool(visible)
        any_changed = False
        for text_item in getattr(self, "text_items", []):
            try:
                if not text_item or not isValid(text_item):
                    continue
            except RuntimeError:
                continue
            text_item.setVisible(bool(visible))
            any_changed = True
        return any_changed

    # --- Vista: immagine originale (overlay non distruttivo) --------------
    def show_original_overlay(self, rgb_array: np.ndarray) -> bool:
        self.hide_original_overlay()
        if rgb_array is None or not self.hasPhoto():
            return False
        try:
            qimage = self.qimage_from_array(rgb_array)
            pixmap = QtGui.QPixmap.fromImage(qimage)
            if pixmap.isNull():
                return False
            self._paint_original_label(pixmap)
            overlay = QtWidgets.QGraphicsPixmapItem()
            overlay.setShapeMode(QtWidgets.QGraphicsPixmapItem.BoundingRectShape)
            overlay.setPixmap(pixmap)
            overlay.setPos(0, 0)
            overlay.setZValue(1000.0)
            overlay.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
            overlay.setAcceptHoverEvents(False)
            overlay.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
            overlay.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable, False)
            overlay.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, False)
            self._scene.addItem(overlay)
            self._original_overlay = overlay
            return True
        except Exception as e:
            print(f"Error in show_original_overlay: {e}")
            return False

    @staticmethod
    def _paint_original_label(pixmap: QtGui.QPixmap):
        text = "ORIGINAL"
        margin = max(8, int(pixmap.width() * 0.01))
        font_size = max(14, int(pixmap.height() * 0.03))
        font = QtGui.QFont("Arial", font_size, QtGui.QFont.Weight.Bold)
        painter = QtGui.QPainter(pixmap)
        try:
            painter.setFont(font)
            metrics = painter.fontMetrics()
            text_w = metrics.horizontalAdvance(text)
            text_h = metrics.height()
            box = QtCore.QRect(
                pixmap.width() - text_w - margin * 3,
                margin,
                text_w + margin * 2,
                text_h + margin,
            )
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(176, 48, 48, 220))
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QtGui.QColor(255, 255, 255))
            painter.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        finally:
            painter.end()

    def hide_original_overlay(self):
        overlay = getattr(self, "_original_overlay", None)
        if overlay is not None:
            try:
                if overlay.scene() is self._scene:
                    self._scene.removeItem(overlay)
            except (RuntimeError, AttributeError):
                pass
            self._original_overlay = None

    def is_showing_original_overlay(self) -> bool:
        overlay = getattr(self, "_original_overlay", None)
        if overlay is None:
            return False
        try:
            return overlay.scene() is self._scene
        except (RuntimeError, AttributeError):
            self._original_overlay = None
            return False

    def get_selected_text_items(self) -> list[TextBlockItem]:
        return [item for item in self.text_items if item.selected]

    def get_selected_rectangles(self) -> list[MoveableRectItem]:
        return [item for item in self.rectangles if item.selected]
    
    # InteractionManager proxy methods
    def sel_rot_item(self):
        return self.interaction_manager.sel_rot_item()
    
    def select_rectangle(self, rect: MoveableRectItem):
        return self.interaction_manager.select_rectangle(rect)
    
    def deselect_rect(self, rect: MoveableRectItem):
        return self.interaction_manager.deselect_rect(rect)
    
    def deselect_all(self):
        return self.interaction_manager.deselect_all()
    
    def clear_rectangles(self, page_switch=False):
        result = self.interaction_manager.clear_rectangles(page_switch)
        if getattr(self, "_detected_boxes_highlight", False):
            self.set_detected_boxes_highlight(True)
        return result

    def clear_rectangles_in_visible_area(self):
        """Clear rectangles that are within the currently visible viewport area."""
        result = self.interaction_manager.clear_rectangles_in_visible_area()
        if getattr(self, "_detected_boxes_highlight", False):
            self.set_detected_boxes_highlight(True)
        return result
    
    def clear_text_items(self, delete=True):
        result = self.interaction_manager.clear_text_items(delete)
        if getattr(self, "_detected_boxes_highlight", False):
            self.set_detected_boxes_highlight(True)
        return result
    
    # DrawingManager proxy methods
    def clear_brush_strokes(self, page_switch=False):
        self.drawing_manager.clear_brush_strokes(page_switch)

    def load_brush_strokes(self, strokes: List[Dict]):
        self.drawing_manager.load_brush_strokes(strokes)

    def save_brush_strokes(self) -> List[Dict]:
        return self.drawing_manager.save_brush_strokes()

    def save_shape_strokes(self) -> List[Dict]:
        return self.drawing_manager.save_shape_strokes()

    def load_shape_strokes(self, strokes: List[Dict]):
        self.drawing_manager.load_shape_strokes(strokes)

    def draw_segmentation_lines(self, text_bbox, image=None, stroke=None):
        self.drawing_manager.draw_segmentation_lines(text_bbox, image, stroke)

    def has_drawn_elements(self) -> bool:
        return self.drawing_manager.has_drawn_elements()

    def scene_to_page_coordinates(self, scene_pos: QPointF) -> Tuple[int, QPointF]:
        if self.webtoon_mode:
            return self.webtoon_manager.layout_manager.scene_to_page_coordinates(scene_pos)

    def page_to_scene_coordinates(self, page_index: int, local_pos: QPointF) -> QPointF:
        if self.webtoon_mode:
            return self.webtoon_manager.layout_manager.page_to_scene_coordinates(page_index, local_pos)

    def get_visible_area_image(self, paint_all=False, include_patches=True) -> Tuple[np.ndarray, list]:
        if self.webtoon_mode:
            return self.webtoon_manager.get_visible_area_image(paint_all, include_patches)
        
    # State Management
    def save_state(self) -> Dict:
        transform = self.transform()
        center = self.mapToScene(self.viewport().rect().center())
        
        rectangles_state = []
        for item in self._scene.items():
            if isinstance(item, MoveableRectItem):
                rectangles_state.append({
                    'rect': (item.pos().x(), item.pos().y(), item.boundingRect().width(), item.boundingRect().height()),
                    'rotation': item.rotation(),
                    'transform_origin': (item.transformOriginPoint().x(), item.transformOriginPoint().y())
                })
            
        text_items_state = []
        for item in self._scene.items():
            if isinstance(item, TextBlockItem):
                # Use TextItemProperties for consistent serialization
                text_props = TextItemProperties.from_text_item(item)
                text_items_state.append(text_props.to_dict())

        return {
            'rectangles': rectangles_state,
            'transform': (transform.m11(), transform.m12(), transform.m13(),
                          transform.m21(), transform.m22(), transform.m23(),
                          transform.m31(), transform.m32(), transform.m33()),
            'center': (center.x(), center.y()),
            'scene_rect': (self.sceneRect().x(), self.sceneRect().y(), 
                           self.sceneRect().width(), self.sceneRect().height()),
            'text_items_state': text_items_state,
            'svg_items_state': [
                item.to_state() for item in self.svg_items
                if item.scene() is self._scene
            ],
            'text_boxes_hidden': bool(getattr(self, 'text_boxes_hidden', False)),
        }

    def load_state(self, state: Dict):
        # Rispetta lo stato "Nascondi testo" salvato per questa pagina.
        self.text_boxes_hidden = bool(state.get('text_boxes_hidden', False))

        scene_rect = state.get('scene_rect')
        if scene_rect:
            self.setSceneRect(QRectF(*scene_rect))

        transform = state.get('transform')
        if transform:
            self.setTransform(QtGui.QTransform(*transform))

        center = state.get('center')
        if center:
            self.centerOn(QPointF(*center))

        for data in state['rectangles']:
            x, y, w, h = data['rect']
            origin = QPointF(*data.get('transform_origin', (0,0))) if 'transform_origin' in data else None
            self.add_rectangle(QRectF(0,0,w,h), QPointF(x,y), data.get('rotation', 0), origin)

        for data in state.get('text_items_state', []):
            # Use the new add_text_item function for consistency
            self.add_text_item(data)

        for data in state.get('svg_items_state', []):
            try:
                self.add_svg_item(SvgItem.from_state(data))
            except Exception:
                continue
