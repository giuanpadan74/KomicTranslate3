import math
import os

from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtCore import QEvent, QLineF, Qt, QPointF
from PySide6.QtGui import QTransform, QEventPoint
from PySide6.QtWidgets import QGraphicsPixmapItem, QGraphicsPathItem

from .text_item import TextBlockItem, TextBlockState
from .rectangle import MoveableRectItem, RectState
from .svg_item import SvgItem
from .shape_item import ShapeItem
from .svg_selection_overlay import RESIZE_HANDLES


class EventHandler:
    """Handles all Qt events for the ImageViewer using composition."""
    
    def __init__(self, viewer):
        self.viewer = viewer
        self.dragged_item = None
        self.last_scene_pos = None
        self._svg_interaction = None
        self._svg_hover_active = False
    
    # Main Event Handlers

    def handle_mouse_press(self, event: QtGui.QMouseEvent):
        scene_pos = self.viewer.mapToScene(event.position().toPoint())
        clicked_item = self._resolve_top_level_item(self.viewer.itemAt(event.pos()))
        ctrl_pressed = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        
        # Delegate page change detection to the appropriate manager
        if self.viewer.webtoon_mode:
            self.viewer.webtoon_manager.update_page_on_click(scene_pos)

        # Secchiello: ha priorità assoluta su qualsiasi item sopra la foto.
        if self.viewer.current_tool == 'bucket':
            self.viewer.apply_bucket_fill(scene_pos)
            return True

        # Riempimento baloon: clic dentro un baloon per campionare il colore
        # e sovrapporre una forma con i bordi rilevati.
        if self.viewer.current_tool == 'baloon_fill':
            self.viewer.apply_baloon_fill(scene_pos)
            return True

        # Con i tool di painting (pennello, gomma, penna, secchiello, baloon)
        # il click non deve essere inoltrato alle caselle di testo: altrimenti
        # i text item rubano gli eventi e il tratto si interrompe (come nella v2).
        painting_tool_active = self.viewer.current_tool in (
            'brush', 'eraser', 'pen', 'bucket', 'baloon_fill', 'svg',
            'line', 'rect', 'ellipse'
        )

        # Se si clicca su una casella di testo con altro tool di pittura attivo,
        # disattiva il tool di pittura e passa alla selezione del testo.
        if isinstance(clicked_item, TextBlockItem) and painting_tool_active:
            self.viewer.window().set_tool(None)
            painting_tool_active = False

        # Le maniglie SVG/forma sono disegnate dall'overlay: vanno controllate prima
        # di itemAt/deselezione, altrimenti i click fuori dal boundingRect
        # dell'item (o sopra il testo) non arrivano mai alla forma.
        if (event.button() == Qt.LeftButton
                and self.viewer.current_tool in (None, 'svg', 'line', 'rect', 'ellipse')):
            item, handle = self.viewer.shape_overlay.handle_at(event.position())
            if item is not None:
                self._press_shape_item(item, handle, scene_pos, ctrl_pressed)
                event.accept()
                return True

        # Click sul corpo di una forma geometrica (non sulle maniglie overlay):
        # seleziona la forma, identico al comportamento SVG.
        if (event.button() == Qt.LeftButton
                and self.viewer.current_tool in (None, 'svg', 'line', 'rect', 'ellipse')):
            shape_item = self.viewer.shape_item_at(scene_pos)
            if shape_item is not None:
                self._press_shape_item(shape_item, None, scene_pos, ctrl_pressed)
                event.accept()
                return True

        if not painting_tool_active and isinstance(clicked_item, (TextBlockItem, MoveableRectItem)):
            # Selezionare testo/rettangolo rende inattiva la selezione SVG.
            self.viewer.deselect_svg_items()
            if isinstance(clicked_item, TextBlockItem):
                if ctrl_pressed and not clicked_item.editing_mode:
                    if clicked_item.selected:
                        clicked_item.handleDeselection()
                    else:
                        clicked_item.selected = True
                        clicked_item.setSelected(True)
                        try:
                            clicked_item.last_selection = clicked_item.textCursor().selection()
                        except Exception:
                            clicked_item.last_selection = None
                        clicked_item.item_selected.emit(clicked_item)
                elif not clicked_item.selected:
                    self.viewer.deselect_all()
                    clicked_item.selected = True 
                    clicked_item.setSelected(True)
                    # Record the current text selection state so we can detect changes on release
                    try:
                        clicked_item.last_selection = clicked_item.textCursor().selection()
                    except Exception:
                        clicked_item.last_selection = None
                    if not clicked_item.editing_mode:
                        clicked_item.item_selected.emit(clicked_item)
                elif (
                    clicked_item.selected
                    and len(self.viewer.get_selected_text_items()) > 1
                    and not clicked_item.editing_mode
                ):
                    for item in self.viewer.get_selected_text_items():
                        if item is not clicked_item:
                            item.handleDeselection()
                    clicked_item.item_selected.emit(clicked_item)
            elif isinstance(clicked_item, MoveableRectItem):
                if ctrl_pressed:
                    if clicked_item.selected:
                        self.viewer.deselect_rect(clicked_item)
                    else:
                        self.viewer.interaction_manager.add_rectangle_to_selection(clicked_item)
                elif clicked_item.selected and len(self.viewer.get_selected_rectangles()) > 1:
                    for item in self.viewer.get_selected_rectangles():
                        if item is not clicked_item:
                            self.viewer.deselect_rect(item)
                    self.viewer.selected_rect = clicked_item
                    self.viewer.rectangle_selected.emit(clicked_item.mapRectToScene(clicked_item.rect()))
                elif not clicked_item.selected:
                    self.viewer.select_rectangle(clicked_item)
        
        if event.button() == Qt.LeftButton:
            # Order is important: check for handles, then drag, then general deselection.
            # Questi passaggi sono sospesi con i tool di painting.
            if not painting_tool_active:
                if self._press_handle_resize(event, scene_pos): return
                if self._press_handle_rotation(event, scene_pos): return
                if self._press_handle_drag(event, scene_pos): return
                self._press_handle_deselection(clicked_item, ctrl_pressed)

            if self.viewer.current_tool == 'tastiera' and self.viewer.hasPhoto():
                if self._is_on_image(scene_pos):
                    self.viewer.tastiera_place_requested.emit(scene_pos)
                    return True

            if self.viewer.current_tool == 'box' and not isinstance(clicked_item, (TextBlockItem, MoveableRectItem)):
                if self._is_on_image(scene_pos):
                    self._press_handle_new_box(scene_pos)
                    return # Stop further processing

            # If we're interacting with a text item in editing mode, let Qt handle text selection/caret
            if (not painting_tool_active and isinstance(clicked_item, TextBlockItem)
                    and clicked_item.editing_mode):
                QtWidgets.QGraphicsView.mousePressEvent(self.viewer, event)
                return

            # Secchiello: un click applica il flood fill, non c'e' drag.
            if self.viewer.current_tool == 'bucket':
                self.viewer.apply_bucket_fill(scene_pos)
                return True

            # Canvas/SVG: click sul corpo di una forma = seleziona/sposta;
            # click sul vuoto con il tool SVG = apre il file dialog.
            if self.viewer.current_tool in (None, 'svg'):
                if isinstance(clicked_item, SvgItem):
                    self._press_svg_item(
                        clicked_item, None, scene_pos, ctrl_pressed
                    )
                    return True
                if self.viewer.current_tool == 'svg':
                    self._insert_svg_dialog(scene_pos)
                    return True

        if event.button() == Qt.MiddleButton:
            self._press_handle_pan(event)
            return

        if self.viewer.current_tool in ['brush', 'eraser', 'pen'] and self.viewer.hasPhoto():
            if event.button() == Qt.LeftButton and self._is_on_image(scene_pos):
                self.viewer.drawing_manager.start_stroke(scene_pos)

        # Strumenti di forma: click su forma esistente = seleziona;
        # click sul vuoto + trascinamento = disegna nuova forma.
        if self.viewer.current_tool in ('line', 'rect', 'ellipse') and self.viewer.hasPhoto():
            if event.button() == Qt.LeftButton:
                # Click sulle maniglie di selezione (overlay).
                shape_item, shape_handle = self.viewer.shape_overlay.handle_at(event.position())
                if shape_item is not None:
                    self._press_shape_item(shape_item, shape_handle, scene_pos, ctrl_pressed)
                    event.accept()
                    return True
                # Click sul corpo di una forma geometrica (non sulle maniglie).
                shape_item = self.viewer.shape_item_at(scene_pos)
                if shape_item is not None:
                    self._press_shape_item(shape_item, None, scene_pos, ctrl_pressed)
                    event.accept()
                    return True
                # Click sul vuoto: memorizza il punto di partenza per il disegno.
                if self._is_on_image(scene_pos):
                    self.viewer.drawing_manager.begin_shape(self.viewer.current_tool, scene_pos)

        # Only pass to QGraphicsView for panning or tool-specific interactions, not our items
        scroll = self.viewer.dragMode() == QtWidgets.QGraphicsView.DragMode.ScrollHandDrag
        if self.viewer.current_tool == 'pan' or scroll:
            QtWidgets.QGraphicsView.mousePressEvent(self.viewer, event)
    
    def handle_mouse_move(self, event: QtGui.QMouseEvent):
        scene_pos = self.viewer.mapToScene(event.position().toPoint())

        if self._svg_interaction is not None:
            self._move_handle_svg(event)
            self.last_scene_pos = scene_pos
            return

        # Explicitly handle dragging our items first
        if self._move_handle_drag(event, scene_pos):
            self.last_scene_pos = scene_pos
            return

        # Then handle other interactions like resize/rotate hover
        if self._move_handle_item_interaction(scene_pos): 
            return

        # Cursori sulle maniglie/corpo delle forme SVG.
        if self._update_svg_hover(event.position(), scene_pos):
            self.last_scene_pos = scene_pos
            return

        # Let QGraphicsView handle its default behaviors (like ScrollHandDrag)
        QtWidgets.QGraphicsView.mouseMoveEvent(self.viewer, event)

        if self.viewer.panning: 
            self._move_handle_pan(event)
            return
        
        if self.viewer.current_tool in ['brush', 'eraser', 'pen'] and self.viewer.drawing_manager.current_path:
            if event.buttons() & Qt.LeftButton and self._is_on_image(scene_pos):
                self.viewer.drawing_manager.continue_stroke(scene_pos)

        # Strumenti di forma: aggiorna l'anteprima durante il trascinamento
        if self.viewer.current_tool in ('line', 'rect', 'ellipse') and self.viewer.drawing_manager.shape_start is not None:
            if event.buttons() & Qt.LeftButton and self._is_on_image(scene_pos):
                self.viewer.drawing_manager.update_shape(scene_pos)

        if self.viewer.current_tool == 'box':
            self._move_handle_box_resize(scene_pos)

        self.last_scene_pos = scene_pos

    def handle_mouse_release(self, event: QtGui.QMouseEvent):
        if self._svg_interaction is not None and event.button() == Qt.LeftButton:
            self._release_handle_svg()
            event.accept()
            return

        interaction_finished = False # Flag to track if we handled the event

        if event.button() == Qt.LeftButton:
            interaction_finished = self._release_handle_item_interaction()

            # If a custom drag, resize, or rotate was just finished, stop the event here
            # to prevent the base QGraphicsView from deselecting the item.
            if interaction_finished:
                self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                # If we handled the interaction, also check selection changes on TextBlockItem
                blk_item, rect_item = self.viewer.sel_rot_item()
                sel_item = blk_item or rect_item
                if isinstance(sel_item, TextBlockItem):
                    try:
                        current_selection = sel_item.textCursor().selection()
                        if current_selection != getattr(sel_item, 'last_selection', None):
                            sel_item.on_selection_changed()
                        sel_item.last_selection = current_selection
                    except Exception:
                        pass
                return

            if self.viewer.current_tool in ['brush', 'eraser', 'pen']:
                self.viewer.drawing_manager.end_stroke()

            # Strumenti di forma: finalizza la forma al rilascio del tasto
            if self.viewer.current_tool in ('line', 'rect', 'ellipse'):
                self.viewer.drawing_manager.end_shape()

        # Let QGraphicsView handle its release events (e.g., for ScrollHandDrag)
        QtWidgets.QGraphicsView.mouseReleaseEvent(self.viewer, event)

        if event.button() == Qt.MiddleButton:
            self._release_handle_pan()
            return
        
        if self.viewer.current_tool == 'box':
            self._release_handle_box_creation()

    def handle_wheel(self, event: QtGui.QWheelEvent):
        if not self.viewer.hasPhoto(): 
            return
        
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            factor = 1.25 if event.angleDelta().y() > 0 else 1 / 1.25
            self.viewer.scale(factor, factor)
            self.viewer.zoom += 1 if factor > 1 else -1
        else:
            # Call QGraphicsView's wheelEvent directly
            QtWidgets.QGraphicsView.wheelEvent(self.viewer, event)
            
            # Handle lazy webtoon manager scroll events
            if self.viewer.webtoon_mode:
                self.viewer.webtoon_manager.on_scroll()

    def handle_viewport_event(self, event: QtCore.QEvent):
        if event.type() in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            touch_points = event.points()
            if len(touch_points) == 2:
                touchPoint0, touchPoint1 = touch_points[0], touch_points[1]
                current_scale_factor = (
                    QLineF(touchPoint0.pos(), touchPoint1.pos()).length() /
                    QLineF(touchPoint0.startPos(), touchPoint1.startPos()).length()
                )
                if any(tp.state() == QEventPoint.State.Released for tp in touch_points):
                    self.viewer.total_scale_factor *= current_scale_factor
                    current_scale_factor = 1.0
                scale_factor = self.viewer.total_scale_factor * current_scale_factor
                self.viewer.setTransform(QTransform.fromScale(scale_factor, scale_factor))
                return True
        if event.type() == QEvent.Type.Gesture:
            return self._handle_gesture_event(event)
        return QtWidgets.QGraphicsView.viewportEvent(self.viewer, event)

    def _handle_gesture_event(self, event):
        if pan := event.gesture(Qt.GestureType.PanGesture): 
            return self._handle_pan_gesture(pan)
        if pinch := event.gesture(Qt.GestureType.PinchGesture): 
            return self._handle_pinch_gesture(pinch)
        return False

    # Event Handler Helpers 

    def _resolve_top_level_item(self, item):
        """Walk up the parent chain to find a top-level TextBlockItem, MoveableRectItem, or QGraphicsPathItem."""
        cur = item
        while cur is not None and not isinstance(
            cur, (TextBlockItem, MoveableRectItem, QGraphicsPixmapItem,
                  QGraphicsPathItem, SvgItem)):
            cur = cur.parentItem()
        return cur

    def _is_on_image(self, scene_pos: QPointF) -> bool:
        if self.viewer.webtoon_mode:
            return any(item.contains(item.mapFromScene(scene_pos)) for item in self.viewer.webtoon_manager.image_items.values())
        photo = self.viewer.photo
        if photo is None:
            return False
        # mapFromScene converte le coordinate di scena in coordinate locali
        # del photo item, altrimenti contains() confronta coordinate
        # eterogenee e fallisce (soprattutto con zoom/pan attivi).
        local_pos = photo.mapFromScene(scene_pos)
        return photo.boundingRect().contains(local_pos)

    # --- Canvas / SVG ------------------------------------------------------
    def _press_shape_item(self, item, handle, scene_pos: QPointF, ctrl_pressed: bool):
        """Wrapper per _press_svg_item: gestisce sia SVG che forme geometriche."""
        self._press_svg_item(item, handle, scene_pos, ctrl_pressed)

    def _press_svg_item(self, item, handle, scene_pos: QPointF, ctrl_pressed: bool):
        """Seleziona una forma e prepara move/resize/rotate."""
        if ctrl_pressed and handle is None:
            if item.isSelected():
                # Ctrl+click sul corpo di una forma gia' selezionata: la toglie
                # dalla selezione senza iniziare un drag.
                item.setSelected(False)
                self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                self.viewer.viewport().update()
                return
            # Ctrl: mantieni le altre forme, ma non mescolare testo/SVG.
            self.viewer.interaction_manager.deselect_all(include_svg=False)
            item.setSelected(True)
        else:
            # Un click su una maniglia o senza Ctrl seleziona una sola forma.
            self.viewer.interaction_manager.deselect_all()
            item.setSelected(True)

        mode = 'move'
        if handle == 'rotation':
            mode = 'rotate'
        elif handle in RESIZE_HANDLES:
            mode = 'resize'

        old_state = item.transform_state()
        anchor_scene = None
        if mode == 'resize':
            anchor_scene = item.mapToScene(
                self._svg_anchor_for_size(
                    item.size().width(), item.size().height(), handle
                )
            )

        center_scene = None
        start_angle = None
        if mode == 'rotate':
            center_scene = item.mapToScene(item.boundingRect().center())
            start_angle = math.degrees(math.atan2(
                scene_pos.y() - center_scene.y(),
                scene_pos.x() - center_scene.x(),
            ))

        self._svg_interaction = {
            'item': item,
            'mode': mode,
            'handle': handle,
            'start_scene': QPointF(scene_pos),
            'start_state': old_state,
            'anchor_scene': anchor_scene,
            'center_scene': center_scene,
            'start_angle': start_angle,
            'aspect': old_state['size'][0] / max(1.0, old_state['size'][1]),
            'moved': False,
        }

        if mode == 'move':
            cursor = Qt.CursorShape.ClosedHandCursor
        elif mode == 'resize':
            cursor = self.viewer.shape_overlay.cursor_for(item, handle)
        else:
            cursor = self.viewer.shape_overlay.cursor_for(item, 'rotation')
        self.viewer.viewport().setCursor(cursor)
        self.viewer.viewport().update()

    def _insert_svg_dialog(self, scene_pos: QPointF):
        """Chiede un file SVG e lo inserisce nella posizione cliccata."""
        if not self._is_on_image(scene_pos):
            return

        default_dir = os.path.abspath(os.path.join(
            os.path.dirname(__file__), '..', '..', '..', 'resources', 'baloons'
        ))
        if not os.path.isdir(default_dir):
            default_dir = ""
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.viewer,
            self.viewer.tr("Seleziona file SVG"),
            default_dir,
            self.viewer.tr("SVG files (*.svg)"),
        )
        if not path:
            return

        try:
            item = SvgItem(svg_path=path)
        except Exception:
            return

        # Come nella v2: una forma non deve superare meta' della pagina.
        pixmap = self.viewer.photo.pixmap()
        if pixmap is not None and not pixmap.isNull():
            max_w, max_h = pixmap.width() * 0.5, pixmap.height() * 0.5
            size = item.size()
            if size.width() > max_w or size.height() > max_h:
                factor = min(max_w / max(1.0, size.width()),
                             max_h / max(1.0, size.height()))
                item.set_size(size.width() * factor, size.height() * factor)

        self.viewer.interaction_manager.deselect_all()
        item.setPos(scene_pos)
        self.viewer.add_svg_item(item)
        item.setSelected(True)

        from app.ui.commands.svg import InsertSvgCommand
        self.viewer.command_emitted.emit(InsertSvgCommand(self.viewer, item))

        # Inserita una forma, il tool si disattiva (comportamento v2).
        main_window = self.viewer.window()
        if main_window is not None and hasattr(main_window, 'set_tool'):
            main_window.set_tool(None)

    @staticmethod
    def _svg_anchor_for_size(width, height, handle):
        """Punto locale dell'ancora opposta all'handle trascinato."""
        points = {
            'top_left': QPointF(width, height),
            'top': QPointF(width / 2.0, height),
            'top_right': QPointF(0, height),
            'right': QPointF(0, height / 2.0),
            'bottom_right': QPointF(0, 0),
            'bottom': QPointF(width / 2.0, 0),
            'bottom_left': QPointF(width, 0),
            'left': QPointF(width, height / 2.0),
        }
        return points.get(handle, QPointF(0, 0))

    def _view_scale(self):
        transform = self.viewer.transform()
        return max(0.01, math.hypot(transform.m11(), transform.m12()))

    def _update_svg_hover(self, view_pos, scene_pos):
        """Aggiorna il cursore sopra maniglie o corpo di una forma SVG/geometrica."""
        if self.viewer.current_tool not in (None, 'svg', 'line', 'rect', 'ellipse'):
            return False

        item, handle = self.viewer.shape_overlay.handle_at(view_pos)
        if item is not None:
            self.viewer.viewport().setCursor(
                self.viewer.shape_overlay.cursor_for(item, handle)
            )
            self._svg_hover_active = True
            return True

        hovered = self._resolve_top_level_item(
            self.viewer.itemAt(view_pos.toPoint())
        )
        if isinstance(hovered, (SvgItem, ShapeItem)):
            self.viewer.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            self._svg_hover_active = True
            return True

        if self._svg_hover_active:
            self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self._svg_hover_active = False
        return False

    def _move_handle_svg(self, event: QtGui.QMouseEvent):
        data = self._svg_interaction
        if not data:
            return

        item = data['item']
        try:
            if item.scene() is not self.viewer._scene:
                return
        except RuntimeError:
            return

        scene_pos = self.viewer.mapToScene(event.position().toPoint())
        delta = scene_pos - data['start_scene']

        # Soglia in pixel schermo: evita micro-spostamenti al primo click.
        if not data['moved']:
            if math.hypot(delta.x(), delta.y()) * self._view_scale() < 3.0:
                return
            data['moved'] = True

        if data['mode'] == 'move':
            x, y = data['start_state']['position']
            item.setPos(QPointF(x + delta.x(), y + delta.y()))
        elif data['mode'] == 'resize':
            self._resize_svg_item(item, data, scene_pos)
        elif data['mode'] == 'rotate':
            self._rotate_svg_item(item, data, scene_pos, event.modifiers())

        # La cornice e le maniglie sono disegnate in drawForeground e possono
        # sporgere dal boundingRect dell'item: un repaint del solo item
        # lascerebbe scie durante il trascinamento.
        self.viewer.viewport().update()

    def _resize_svg_item(self, item, data, scene_pos):
        start = data['start_state']
        w0, h0 = start['size']
        rotation = start.get('rotation', 0.0)
        handle = data['handle']

        delta = scene_pos - data['start_scene']
        angle = math.radians(-rotation)
        lx = delta.x() * math.cos(angle) - delta.y() * math.sin(angle)
        ly = delta.x() * math.sin(angle) + delta.y() * math.cos(angle)

        min_size = 8.0
        nw, nh = w0, h0
        if handle in ('left', 'top_left', 'bottom_left'):
            nw = w0 - lx
        elif handle in ('right', 'top_right', 'bottom_right'):
            nw = w0 + lx
        if handle in ('top', 'top_left', 'top_right'):
            nh = h0 - ly
        elif handle in ('bottom', 'bottom_left', 'bottom_right'):
            nh = h0 + ly

        nw = max(min_size, nw)
        nh = max(min_size, nh)

        if handle in ('top_left', 'top_right', 'bottom_right', 'bottom_left'):
            # Angoli: proporzioni bloccate, come nella v2.
            scale = max(
                abs(nw / max(1e-6, w0)),
                abs(nh / max(1e-6, h0)),
                min_size / max(1e-6, w0),
                min_size / max(1e-6, h0),
            )
            nw = w0 * scale
            nh = h0 * scale

        item.set_size(nw, nh)

        # Riallinea l'ancora opposta: vale anche per forme ruotate, perche'
        # setPos() e' una traslazione nello spazio del parent.
        anchor_scene = data['anchor_scene']
        if anchor_scene is not None:
            new_anchor = self._svg_anchor_for_size(nw, nh, handle)
            mapped_anchor = item.mapToScene(new_anchor)
            item.setPos(item.pos() + (anchor_scene - mapped_anchor))

    def _rotate_svg_item(self, item, data, scene_pos, modifiers):
        center = data['center_scene']
        if center is None:
            return
        angle = math.degrees(math.atan2(
            scene_pos.y() - center.y(),
            scene_pos.x() - center.x(),
        ))
        delta = angle - data['start_angle']
        while delta > 180.0:
            delta -= 360.0
        while delta < -180.0:
            delta += 360.0

        rotation = data['start_state'].get('rotation', 0.0) + delta
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            rotation = round(rotation / 15.0) * 15.0
        item.set_rotation(rotation)

    def _release_handle_svg(self):
        data = self._svg_interaction
        self._svg_interaction = None
        self._svg_hover_active = False
        self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if not data:
            return
        try:
            item = data['item']
            if item.scene() is not self.viewer._scene:
                return
            new_state = item.transform_state()
            if data['moved'] and new_state != data['start_state']:
                from app.ui.commands.svg import SvgTransformCommand
                self.viewer.command_emitted.emit(
                    SvgTransformCommand(
                        self.viewer, item, data['start_state'], new_state
                    )
                )
        except (RuntimeError, AttributeError):
            pass
        self.viewer.viewport().update()
    
    def _press_handle_drag(self, event: QtGui.QMouseEvent, scene_pos: QPointF) -> bool:
        """Checks if a drag should be initiated on a custom item."""
        blk_item, rect_item = self.viewer.sel_rot_item()
        sel_item = blk_item or rect_item

        if isinstance(sel_item, TextBlockItem) and sel_item.editing_mode:
            return False

        if not sel_item:
            return False

        local_pos = sel_item.mapFromScene(scene_pos)
        if sel_item.boundingRect().contains(local_pos):
            self.dragged_item = sel_item
            # Store the initial position for drag calculations
            self.last_scene_pos = scene_pos
            # Record state for undo purposes (instead of calling mousePressEvent which expects QGraphicsSceneMouseEvent)
            if isinstance(sel_item, TextBlockItem):
                sel_item.old_state = TextBlockState.from_item(sel_item)
            elif isinstance(sel_item, MoveableRectItem):
                sel_item.old_state = RectState.from_item(sel_item)
            # Set cursor for drag operation
            self.viewer.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return True

        return False

    def _press_handle_resize(self, event, scene_pos) -> bool:
        blk_item, rect_item = self.viewer.sel_rot_item()
        sel_item = blk_item or rect_item
        if isinstance(sel_item, TextBlockItem) and sel_item.editing_mode:
            return False
        if sel_item and self.viewer.interaction_manager._in_resize_area(sel_item, scene_pos):
            local_pos = sel_item.mapFromScene(scene_pos)
            handle = self.viewer.interaction_manager.get_resize_handle(sel_item, local_pos)
            if handle:
                sel_item.resize_handle = handle
                sel_item.init_resize(scene_pos)
                # Record state for undo purposes (instead of calling mousePressEvent which expects QGraphicsSceneMouseEvent)
                if isinstance(sel_item, TextBlockItem):
                    sel_item.old_state = TextBlockState.from_item(sel_item)
                elif isinstance(sel_item, MoveableRectItem):
                    sel_item.old_state = RectState.from_item(sel_item)
                # Set cursor for resize operation
                cursor = self.viewer.interaction_manager.get_resize_cursor(sel_item, local_pos)
                self.viewer.viewport().setCursor(cursor)
                event.accept()
                return True
        return False

    def _press_handle_rotation(self, event, scene_pos) -> bool:
        blk_item, rect_item = self.viewer.sel_rot_item()
        sel_item = blk_item or rect_item
        if isinstance(sel_item, TextBlockItem) and sel_item.editing_mode:
            return False
        if sel_item and self.viewer.interaction_manager._in_rotate_ring(sel_item, scene_pos):
            angle = sel_item.rotation()
            inner_rect = sel_item.boundingRect()
            outer_rect = inner_rect.adjusted(-self.viewer.interaction_manager.rotate_margin_max, 
                                           -self.viewer.interaction_manager.rotate_margin_max, 
                                           self.viewer.interaction_manager.rotate_margin_max, 
                                           self.viewer.interaction_manager.rotate_margin_max)
            sel_item.rot_handle = self.viewer.interaction_manager.get_rotate_handle(outer_rect, sel_item.mapFromScene(scene_pos), angle)
            if sel_item.rot_handle:
                sel_item.init_rotation(scene_pos)
                # Record state for undo purposes (instead of calling mousePressEvent which expects QGraphicsSceneMouseEvent)
                if isinstance(sel_item, TextBlockItem):
                    sel_item.old_state = TextBlockState.from_item(sel_item)
                elif isinstance(sel_item, MoveableRectItem):
                    sel_item.old_state = RectState.from_item(sel_item)
                # Set cursor for rotation operation
                local_pos = sel_item.mapFromScene(scene_pos)
                cursor = self.viewer.interaction_manager.get_rotation_cursor(outer_rect, local_pos, angle)
                self.viewer.viewport().setCursor(cursor)
                event.accept()
                return True
        return False

    def _press_handle_deselection(self, clicked_item, ctrl_pressed: bool = False):
        # Un click su testo/rettangolo/pennello o sul vuoto toglie la
        # selezione alle forme SVG; un click su una forma la gestisce invece
        # _press_svg_item().
        if not isinstance(clicked_item, SvgItem):
            self.viewer.deselect_svg_items()

        if clicked_item is None or isinstance(clicked_item, QGraphicsPixmapItem):
            self.viewer.clear_text_edits.emit()
            self.viewer.deselect_all()
        elif isinstance(clicked_item, QGraphicsPathItem):
            # When clicking on a path item (brush stroke/segmentation), only deselect other items
            # but don't clear text edits or call deselect_all
            for item in self.viewer._scene.items():
                if isinstance(item, (TextBlockItem, MoveableRectItem)):
                    if isinstance(item, TextBlockItem): 
                        item.handleDeselection()
                    else: 
                        self.viewer.deselect_rect(item)
        elif not ctrl_pressed:
            for item in self.viewer._scene.items():
                if isinstance(item, (TextBlockItem, MoveableRectItem)) and item != clicked_item:
                    if isinstance(item, TextBlockItem): 
                        item.handleDeselection()
                    else: 
                        self.viewer.deselect_rect(item)

    def _press_handle_pan(self, event):
        self.viewer.panning = True
        self.viewer.pan_start_pos = event.position()
        self.viewer.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def _press_handle_new_box(self, scene_pos):
        self.viewer.start_point = scene_pos
        self.viewer.current_rect = self.viewer.create_rect_item(QtCore.QRectF(0, 0, 0, 0))
        self.viewer.current_rect.setPos(scene_pos)

    def _move_handle_drag(self, event: QtGui.QMouseEvent, scene_pos: QPointF) -> bool:
        """Performs a drag by calling the item's specific move method."""
        if not self.dragged_item:
            return False

        sel_item = self.dragged_item

        # Get positions needed by the item's move method
        local_pos = sel_item.mapFromScene(scene_pos)
        # Use stored last position instead of event.lastScenePos() which doesn't exist
        last_scene_pos = self.last_scene_pos if self.last_scene_pos else scene_pos
        last_local_pos = sel_item.mapFromScene(last_scene_pos)

        # Call the appropriate move method
        sel_item.move_item(local_pos, last_local_pos)

        event.accept()
        return True

    def _move_handle_item_interaction(self, scene_pos) -> bool:
        blk_item, rect_item = self.viewer.sel_rot_item()
        sel_item = blk_item or rect_item

        if isinstance(sel_item, TextBlockItem) and sel_item.editing_mode:
            return False

        if not sel_item: 
            return False

        # Handle active dragging operations first
        if sel_item.resizing:
            sel_item.resize_item(scene_pos)
            return True
        
        if sel_item.rotating and sel_item.center_scene_pos:
            sel_item.rotate_item(scene_pos)
            return True
        
        # Then, handle hover states for cursor updates
        local_pos = sel_item.mapFromScene(scene_pos)

        if self.viewer.interaction_manager._in_resize_area(sel_item, scene_pos):
            cursor = self.viewer.interaction_manager.get_resize_cursor(sel_item, local_pos)
            self.viewer.viewport().setCursor(cursor)
            return True
        
        if self.viewer.interaction_manager._in_rotate_ring(sel_item, scene_pos):
            outer_rect = sel_item.boundingRect().adjusted(-self.viewer.interaction_manager.rotate_margin_max, 
                                           -self.viewer.interaction_manager.rotate_margin_max, 
                                           self.viewer.interaction_manager.rotate_margin_max, 
                                           self.viewer.interaction_manager.rotate_margin_max)
            cursor = self.viewer.interaction_manager.get_rotation_cursor(outer_rect, local_pos, sel_item.rotation())
            self.viewer.viewport().setCursor(cursor)
            return True
        
        if sel_item.boundingRect().contains(local_pos):
            self.viewer.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            return True

        self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        return False

    def _move_handle_pan(self, event):
        delta = event.position() - self.viewer.pan_start_pos
        self.viewer.horizontalScrollBar().setValue(self.viewer.horizontalScrollBar().value() - delta.x())
        self.viewer.verticalScrollBar().setValue(self.viewer.verticalScrollBar().value() - delta.y())
        self.viewer.pan_start_pos = event.position()
        event.accept()

    def _move_handle_box_resize(self, scene_pos):
        if not self.viewer.start_point or not self.viewer.current_rect:
            return
        end_point = self.viewer.constrain_point(scene_pos)
        width = end_point.x() - self.viewer.start_point.x()
        height = end_point.y() - self.viewer.start_point.y()
        pos_x, pos_y = self.viewer.start_point.x(), self.viewer.start_point.y()
        if width < 0:
            pos_x = end_point.x()
            width = abs(width)
        if height < 0:
            pos_y = end_point.y() 
            height = abs(height)
        
        self.viewer.current_rect.setPos(QPointF(pos_x, pos_y))
        self.viewer.current_rect.setRect(QtCore.QRectF(0, 0, width, height))
        
    def _release_handle_item_interaction(self) -> bool: # Add return type hint for clarity
        blk_item, rect_item = self.viewer.sel_rot_item()
        sel_item = blk_item or rect_item
        if sel_item:
            # Reset flags
            was_resizing = bool(getattr(sel_item, 'resizing', False))
            sel_item.resizing = False
            sel_item.resize_handle = None
            sel_item.resize_start = None
            sel_item.rotating = False
            sel_item.center_scene_pos = None
            sel_item.rot_handle = None
            if self.dragged_item:
                self.dragged_item = None

            if isinstance(sel_item, TextBlockItem) and was_resizing:
                # Allargare la casella rimuove automaticamente gli a capo.
                sel_item.finish_resize()

            if isinstance(sel_item, TextBlockItem) and sel_item.old_state:
                new_state = TextBlockState.from_item(sel_item)
                if new_state != sel_item.old_state:
                    sel_item.change_undo.emit(sel_item.old_state, new_state)
            elif isinstance(sel_item, MoveableRectItem) and sel_item.old_state:
                new_state = RectState.from_item(sel_item)
                if new_state != sel_item.old_state:
                    sel_item.signals.change_undo.emit(sel_item.old_state, new_state)

            # Reset cursor after resize/rotate operation
            self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True 

        self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        return False 

    def _release_handle_pan(self):
        self.viewer.panning = False
        self.viewer.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def _release_handle_box_creation(self):
        if self.viewer.current_rect and self.viewer.current_rect.rect().width() > 0 and self.viewer.current_rect.rect().height() > 0:
            self.viewer.rectangles.append(self.viewer.current_rect)
            self.viewer.rectangle_created.emit(self.viewer.current_rect)
        elif self.viewer.current_rect:
            self.viewer._scene.removeItem(self.viewer.current_rect)
        self.viewer.current_rect = None

    def _handle_pan_gesture(self, gesture):
        delta = gesture.delta().toPoint()
        new_pos = self.viewer.last_pan_pos + delta
        self.viewer.horizontalScrollBar().setValue(self.viewer.horizontalScrollBar().value() - (new_pos.x() - self.viewer.last_pan_pos.x()))
        self.viewer.verticalScrollBar().setValue(self.viewer.verticalScrollBar().value() - (new_pos.y() - self.viewer.last_pan_pos.y()))
        self.viewer.last_pan_pos = new_pos
        return True

    def _handle_pinch_gesture(self, gesture):
        scale = gesture.scaleFactor()
        if gesture.state() == Qt.GestureState.GestureStarted:
            self.viewer._pinch_center = self.viewer.mapToScene(gesture.centerPoint().toPoint())
        if scale != 1.0:
            self.viewer.scale(scale, scale)
            self.viewer.zoom += (scale - 1)
        if gesture.state() == Qt.GestureState.GestureFinished:
            self.viewer._pinch_center = QPointF()
        return True
        
    def _enable_page_detection(self):
        self.viewer._programmatic_scroll = False

    def _enable_page_detection_after_delay(self):
        self.viewer._programmatic_scroll = True
        if not hasattr(self.viewer, '_programmatic_scroll_timer'):
            self.viewer._programmatic_scroll_timer = QtCore.QTimer()
            self.viewer._programmatic_scroll_timer.setSingleShot(True)
            self.viewer._programmatic_scroll_timer.timeout.connect(self._enable_page_detection)
        self.viewer._programmatic_scroll_timer.start(200)
