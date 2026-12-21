import os
import logging
import requests
import numpy as np
import shutil
import tempfile
from typing import Callable, Tuple

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import QCoreApplication, QThreadPool, QTimer
from PySide6.QtGui import QUndoGroup, QUndoStack, QIcon

logger = logging.getLogger(__name__)

from app.ui.dayu_widgets.qt import MPixmap
from app.ui.main_window import ComicTranslateUI
from app.ui.messages import Messages
from app.ui.dayu_widgets.message import MMessage

from app.ui.canvas.text_item import TextBlockItem
from app.ui.commands.box import DeleteBoxesCommand, DeleteFreeTextItemCommand

from modules.utils.textblock import TextBlock
from modules.utils.file_handler import FileHandler
from modules.utils.pipeline_config import validate_settings
from modules.utils.download import mandatory_models, set_download_callback, ensure_mandatory_models
from pipeline.main_pipeline import ComicTranslatePipeline
from pipeline.webtoon_utils import get_first_visible_block

from app.controllers.image import ImageStateController
from app.controllers.rect_item import RectItemController
from app.controllers.projects import ProjectController
from app.controllers.text import TextController
from app.controllers.webtoons import WebtoonController
from app.controllers.search_replace import SearchReplaceController
from app.controllers.shortcuts import ShortcutController
from app.controllers.task_runner import TaskRunnerController
from app.controllers.batch_report import BatchReportController
from app.controllers.batch_gate import (
    BatchGateController,
    BATCH_ACTION_DETECT_ALL,
    BATCH_ACTION_TRANSLATE_ALL,
)
from app.controllers.manual_workflow import ManualWorkflowController
from app.controllers.svg_controller import SvgController

from modules.utils.exceptions import InsufficientCreditsException, ContentFlaggedException


# Ensure any pre-declared mandatory models
ensure_mandatory_models()

# Toggle memory logging.
ENABLE_MEMLOGGER = False

class ComicTranslate(ComicTranslateUI):
    image_processed = QtCore.Signal(int, object, str)
    patches_processed = QtCore.Signal(list, str)
    progress_update = QtCore.Signal(int, int, int, int, bool)
    image_skipped = QtCore.Signal(str, str, str)
    blk_rendered = QtCore.Signal(str, int, object, str)
    render_state_ready = QtCore.Signal(str)
    download_event = QtCore.Signal(str, str)  # status, name

    def __init__(self, parent=None):
        super(ComicTranslate, self).__init__(parent)
        self.setWindowTitle("Project1.ctpr[*]")

        # Memory logging toggle for local diagnostics.
        # Start as early as possible after QWidget init so we can attribute idle RSS.
        self._memlogger = None
        if ENABLE_MEMLOGGER:
            try:
                from modules.utils.memlog import MemLogger

                self._memlogger = MemLogger(self)
                self._memlogger.start()
                self._memlogger.emit("after_super_init")
            except Exception:
                self._memlogger = None

        # Explicitly set window icon to ensure it persists after splash screen
        current_file_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = os.path.join(current_file_dir, 'resources', 'icons', 'icon.ico')
        self.setWindowIcon(QIcon(icon_path))

        self.blk_list: list[TextBlock] = []   
        self.curr_tblock: TextBlock = None
        self.curr_tblock_item: TextBlockItem = None     

        self.image_files = []
        self.selected_batch = []
        self.curr_img_idx = -1
        self.image_states = {}
        self.image_data = {}  # Store the latest version of each image
        self.image_history = {}  # Store file path history for all images
        self.in_memory_history = {}  # Store image history for recent images
        self.current_history_index = {}  # Current position in the history for each image
        self.displayed_images = set()  # Set to track displayed images
        self.image_patches = {}  # Store patches for each image
        self.in_memory_patches = {}  # Store patches in memory for each image
        self.max_images_in_memory = 5
        self.loaded_images = []

        self.undo_group = QUndoGroup(self)
        self.undo_stacks: dict[str, QUndoStack] = {}
        self.project_file = None
        self.comic_info: dict = {}
        self.temp_dir = tempfile.mkdtemp()
        self._manual_dirty = False
        self._dirty_revision = 0
        self._skip_close_prompt = False

        self.pipeline = ComicTranslatePipeline(self)
        try:
            if self._memlogger is not None:
                self._memlogger.emit("after_pipeline_init")
        except Exception:
            pass
        self.file_handler = FileHandler()
        self.threadpool = QThreadPool()
        self.current_worker = None
        self._batch_active = False
        self._batch_cancel_requested = False
        self._detect_all_shown_pages: set[str] = set()
        self._current_manual_operation: int | None = None

        self.image_ctrl = ImageStateController(self)
        self.rect_item_ctrl = RectItemController(self)
        self.project_ctrl = ProjectController(self)
        self.text_ctrl = TextController(self)
        self.webtoon_ctrl = WebtoonController(self)
        self.search_ctrl = SearchReplaceController(self)
        self.shortcut_ctrl = ShortcutController(self)
        self.task_runner_ctrl = TaskRunnerController(self)
        self.batch_report_ctrl = BatchReportController(self)
        self.batch_gate_ctrl = BatchGateController(self)
        self.manual_workflow_ctrl = ManualWorkflowController(self)
        self.svg_ctrl = SvgController(self)
        try:
            if self._memlogger is not None:
                self._memlogger.emit("after_controllers_init")
        except Exception:
            pass

        self.image_skipped.connect(self.image_ctrl.on_image_skipped)
        self.image_processed.connect(self.image_ctrl.on_image_processed)
        self.patches_processed.connect(self.image_ctrl.on_inpaint_patches_processed)
        self.progress_update.connect(self.update_progress)
        self.blk_rendered.connect(self.text_ctrl.on_blk_rendered)
        self.render_state_ready.connect(self.image_ctrl.on_render_state_ready)
        self.render_state_ready.connect(self.project_ctrl._on_batch_page_done)
        self.download_event.connect(self.on_download_event)

        self.connect_ui_elements()
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        self.project_ctrl.load_main_page_settings()
        self.settings_page.load_settings()
        self.update_font_dropdown()
        self.project_ctrl.initialize_autosave()

        # Populate the home screen with any previously-saved recent projects
        self.startup_home.populate(self.project_ctrl.get_recent_projects())
        
        # Controllo aggiornamenti all'avvio disattivato: l'utente può sempre
        # avviarlo manualmente dal pulsante "Check Update" nelle impostazioni.
        # self.settings_page.check_for_updates(is_background=True)

        self._processing_page_change = False  # Flag to prevent recursive page change handling

        # Hook the global download callback so utils can notify us
        def _dl_cb(status: str, name: str):
            # Ensure cross-thread safe emit
            try:
                self.download_event.emit(status, name)
            except Exception:
                pass
        set_download_callback(_dl_cb)

    # ------------------------------------------------------------------
    # Deferred image-state save (used by patch appliers / undo commands)
    # ------------------------------------------------------------------
    def _schedule_save_current_image_state(self, delay_ms: int = 100) -> None:
        """Debounce the save of the current page state."""
        timer = getattr(self, "_image_state_save_timer", None)
        if timer is None:
            timer = QtCore.QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._execute_deferred_save)
            self._image_state_save_timer = timer
        timer.stop()
        timer.start(int(delay_ms))

    def _execute_deferred_save(self):
        try:
            self.image_ctrl.save_current_image_state()
        except Exception:
            pass

    def connect_ui_elements(self):
        # Browsers
        self.image_browser_button.sig_files_changed.connect(self.image_ctrl.thread_load_images)
        self.document_browser_button.sig_files_changed.connect(self.image_ctrl.thread_load_images)
        self.archive_browser_button.sig_files_changed.connect(self.image_ctrl.thread_load_images)
        self.comic_browser_button.sig_files_changed.connect(self.image_ctrl.thread_load_images)
        self.project_browser_button.sig_file_changed.connect(self.project_ctrl.thread_load_project)
        self.insert_browser_button.sig_files_changed.connect(self.image_ctrl.thread_insert)

        self.save_browser.set_save_choice_handler(self._on_save_choice_clicked)
        self.save_browser.sig_save_with_choice.connect(self._on_save_with_choice)
        self.save_browser.sig_file_changed.connect(self.image_ctrl.save_current_image)
        self.save_all_browser.sig_file_changed.connect(self.project_ctrl.save_and_make)
        self.save_project_button.clicked.connect(self.project_ctrl.thread_save_project)
        self.save_as_project_button.clicked.connect(self.project_ctrl.thread_save_as_project)
        self.title_bar.project_target_requested.connect(self.project_ctrl.thread_change_project_file)
        self.drag_browser.sig_files_changed.connect(self._guarded_thread_load_images)
       
        self.manual_radio.clicked.connect(self.manual_mode_selected)
        self.automatic_radio.clicked.connect(self.batch_mode_selected)
        
        # Webtoon mode toggle
        self.webtoon_toggle.clicked.connect(self.webtoon_ctrl.toggle_webtoon_mode)

        # Connect buttons from button_groups (comportamento classico sempre attivo)
        self.hbutton_group.get_button_group().buttons()[0].clicked.connect(lambda: self.block_detect())
        self.hbutton_group.get_button_group().buttons()[1].clicked.connect(self.ocr)
        self.hbutton_group.get_button_group().buttons()[2].clicked.connect(self.translate_image)
        self.hbutton_group.get_button_group().buttons()[3].clicked.connect(self.load_segmentation_points)
        self.hbutton_group.get_button_group().buttons()[4].clicked.connect(self.inpaint_and_set)
        self.hbutton_group.get_button_group().buttons()[5].clicked.connect(self.render_manual_text)

        self.undo_tool_group.get_button_group().buttons()[0].clicked.connect(self.undo_group.undo)
        self.undo_tool_group.get_button_group().buttons()[1].clicked.connect(self.undo_group.redo)

        # Connect other buttons and widgets
        self.detect_all_button.clicked.connect(self.detect_all)
        self.translate_button.clicked.connect(self.start_batch_process)
        self.cancel_button.clicked.connect(self.cancel_current_task)
        self.batch_report_button.clicked.connect(self.show_latest_batch_report)
        self.set_all_button.clicked.connect(self.text_ctrl.set_src_trg_all)
        self.open_translation_editor_button.clicked.connect(
            self.text_ctrl.open_translation_editor
        )
        self.toggle_text_boxes_button.clicked.connect(self.toggle_text_boxes)
        self.original_button.toggled.connect(self.toggle_original_view)
        self.markers_button.toggled.connect(self.toggle_markers)
        self.center_text_button.clicked.connect(self.text_ctrl.center_all_text)
        self.clear_rectangles_button.clicked.connect(self.image_viewer.clear_rectangles)
        self.clear_brush_strokes_button.clicked.connect(self.image_viewer.clear_brush_strokes)

        # Canvas / SVG (forme vettoriali)
        self.fill_color_button.colorChanged.connect(self.svg_ctrl._on_svg_fill_color_changed)
        self.border_color_button.colorChanged.connect(self.svg_ctrl._on_svg_border_color_changed)
        self.svg_border_width_selector.currentTextChanged.connect(
            self.svg_ctrl._on_svg_border_width_changed
        )
        self.reset_styles_button.clicked.connect(self.svg_ctrl._on_reset_styles_clicked)
        self.width_input.editingFinished.connect(self.svg_ctrl._on_width_input_changed)
        self.height_input.editingFinished.connect(self.svg_ctrl._on_height_input_changed)
        self.bring_front_button.clicked.connect(self.svg_ctrl._on_bring_to_front_clicked)
        self.send_back_button.clicked.connect(self.svg_ctrl._on_send_to_back_clicked)
        self.save_svg_button.clicked.connect(self.svg_ctrl._on_save_svg_clicked)
        self.svg_delete_button.clicked.connect(self.svg_ctrl._on_delete_shape_clicked)
        self.image_viewer._scene.selectionChanged.connect(self.svg_ctrl.sync_shape_controls)
        # All'avvio nessuna forma e' selezionata: W/H partono disabilitati.
        self.svg_ctrl.sync_shape_controls()

        self.draw_blklist_blks.clicked.connect(self.restore_text_blocks)
        self.select_all_boxes_button.clicked.connect(self.text_ctrl.select_all_text_items)
        self.change_all_blocks_size_dec.clicked.connect(lambda: self.text_ctrl.change_all_blocks_size(-int(self.change_all_blocks_size_diff.text())))
        self.change_all_blocks_size_inc.clicked.connect(lambda: self.text_ctrl.change_all_blocks_size(int(self.change_all_blocks_size_diff.text())))
        self.delete_button.clicked.connect(self.delete_selected_box)

        # Connect text edit widgets
        self.s_text_edit.textChanged.connect(self.text_ctrl.update_text_block)
        self.t_text_edit.textChanged.connect(self.text_ctrl.update_text_block_from_edit)

        self.s_combo.currentTextChanged.connect(self.text_ctrl.save_src_trg)
        self.t_combo.currentTextChanged.connect(self.text_ctrl.save_src_trg)

        # Connect image viewer signals for both modes
        self.image_viewer.rectangle_selected.connect(self.rect_item_ctrl.handle_rectangle_selection)
        self.image_viewer.rectangle_created.connect(self.rect_item_ctrl.handle_rectangle_creation)
        self.image_viewer.rectangle_deleted.connect(self.rect_item_ctrl.handle_rectangle_deletion)
        self.image_viewer.command_emitted.connect(self.push_command)
        self.image_viewer.connect_rect_item.connect(self.rect_item_ctrl.connect_rect_item_signals)
        self.image_viewer.connect_text_item.connect(self.text_ctrl.connect_text_item_signals)
        self.image_viewer.tastiera_place_requested.connect(self.text_ctrl.insert_text_box_at)
        self.image_viewer.page_changed.connect(self.webtoon_ctrl.on_page_changed)
        self.image_viewer.clear_text_edits.connect(self.text_ctrl.clear_text_edits)

        try:
            if self._memlogger is not None:
                self._memlogger.emit("after_signal_wiring")
        except Exception:
            pass

        # Rendering
        self.font_dropdown.currentTextChanged.connect(self.text_ctrl.on_font_dropdown_change)
        self.font_size_dropdown.currentTextChanged.connect(self.text_ctrl.on_font_size_change)
        self.line_spacing_dropdown.currentTextChanged.connect(self.text_ctrl.on_line_spacing_change)
        self.block_font_color_button.clicked.connect(self.text_ctrl.on_font_color_change)
        self.alignment_tool_group.get_button_group().buttons()[0].clicked.connect(self.text_ctrl.left_align)
        self.alignment_tool_group.get_button_group().buttons()[1].clicked.connect(self.text_ctrl.center_align)
        self.alignment_tool_group.get_button_group().buttons()[2].clicked.connect(self.text_ctrl.right_align)
        self.bold_button.clicked.connect(self.text_ctrl.bold)
        self.italic_button.clicked.connect(self.text_ctrl.italic)
        self.underline_button.clicked.connect(self.text_ctrl.underline)
        self.remove_newlines_button.clicked.connect(self.text_ctrl.remove_newlines_from_target)
        self.outline_font_color_button.clicked.connect(self.text_ctrl.on_outline_color_change)
        self.outline_width_dropdown.currentTextChanged.connect(self.text_ctrl.on_outline_width_change)
        self.outline_checkbox.stateChanged.connect(self.text_ctrl.toggle_outline_settings)

        # Page List
        self.page_list.currentItemChanged.connect(self.image_ctrl.on_page_list_current_item_changed)
        self.page_list.order_changed.connect(self.image_ctrl.handle_image_reorder)
        self.page_list.del_img.connect(self.image_ctrl.handle_image_deletion)
        self.page_list.insert_browser.sig_files_changed.connect(self.image_ctrl.thread_insert)
        self.page_list.toggle_skip_img.connect(self.image_ctrl.handle_toggle_skip_images)
        self.page_list.translate_imgs.connect(self.batch_translate_selected)
        self.page_list.rename_img.connect(self.image_ctrl.handle_image_rename)

        # New project and safety confirmations
        self.new_project_button.clicked.connect(self._on_new_project_clicked)

        # Home screen signals
        self.startup_home.sig_open_files.connect(self._guarded_thread_load_images)
        self.startup_home.sig_open_project.connect(self._open_project_from_home)
        self.startup_home._sig_remove_one.connect(self._on_home_remove_recent)
        self.startup_home._sig_clear_all.connect(self._on_home_clear_recent)
        self.startup_home._sig_pin.connect(
            lambda path, pinned: self.project_ctrl.toggle_pin_project(path, pinned)
        )

    def _guarded_thread_load_images(self, paths: list[str]):
        """Wrap thread_load_images with unsaved-project confirmation and clear state."""
        if not paths:
            # Empty list = "New Project" action from the home screen
            self._on_new_project_clicked()
            return
        if not self._confirm_start_new_project():
            return
        self.image_ctrl.thread_load_images(paths)

    def _on_new_project_clicked(self):
        """Clear the app to initial state after confirmation."""
        if not self._confirm_start_new_project():
            return
        self.project_ctrl.clear_recovery_checkpoint()
        # Clear state and switch to the main editor showing the drag area
        self.image_ctrl.clear_state()
        self.central_stack.setCurrentWidget(self.drag_browser)
        self.show_main_page()
        self.project_ctrl.ensure_autosave_project_file_for_new_project()
        # Reset webtoon mode UI state
        if self.webtoon_mode:
            self.webtoon_toggle.setChecked(False)
        self.webtoon_mode = False

    # Home screen helper methods

    def _open_project_from_home(self, path: str):
        """Load a .ctpr project selected on the home screen."""
        if not self._confirm_start_new_project():
            return
        if not path or not path.lower().endswith(".ctpr"):
            # Treat as generic files
            self._guarded_thread_load_images([path])
            return
        self.project_ctrl.thread_load_project(path, on_success=self.show_main_page)

    def _on_home_remove_recent(self, path: str):
        """Persist removal of one entry from the recent list."""
        self.project_ctrl.remove_recent_project(path)

    def _on_home_clear_recent(self):
        """Persist clearing of the entire recent list."""
        self.project_ctrl.clear_recent_projects()

    def connect_rect_item_signals(self, rect_item, force_reconnect: bool = False): return self.rect_item_ctrl.connect_rect_item_signals(rect_item, force_reconnect=force_reconnect)
    def apply_inpaint_patches(self, patches): return self.image_ctrl.apply_inpaint_patches(patches)
    def render_settings(self): return self.text_ctrl.render_settings()

    def open_comic_info_dialog(self):
        """Apre la Scheda fumetto (ComicInfo.xml)."""
        from app.controllers.comic_info_controller import open_comic_info_dialog
        return open_comic_info_dialog(self)
    def load_image(self, file_path: str) -> np.ndarray: return self.image_ctrl.load_image(file_path)
    def get_selected_page_paths(self) -> list[str]:
        selected_paths: list[str] = []
        seen: set[str] = set()
        for item in self.page_list.selectedItems():
            path = item.data(QtCore.Qt.ItemDataRole.UserRole)
            if not isinstance(path, str) or path not in self.image_files:
                idx = self.page_list.row(item)
                if 0 <= idx < len(self.image_files):
                    path = self.image_files[idx]
            if isinstance(path, str) and path in self.image_files and path not in seen:
                selected_paths.append(path)
                seen.add(path)
        return selected_paths

    def restore_text_blocks(self):
        if not self.webtoon_mode:
            if self.blk_list:
                self.pipeline.load_box_coords(self.blk_list)
            return

        manager = getattr(self.image_viewer, "webtoon_manager", None)
        page_idx = self.curr_img_idx
        if manager is None or not (0 <= page_idx < len(self.image_files)):
            if self.blk_list:
                self.pipeline.load_box_coords(self.blk_list)
            return

        page_y = manager.image_positions[page_idx]
        page_bottom = page_y + manager.image_heights[page_idx]

        current_page_blocks = []
        for blk in self.blk_list:
            if blk.xyxy is None or len(blk.xyxy) < 4:
                continue
            blk_y = blk.xyxy[1]
            blk_bottom = blk.xyxy[3]
            if (
                (blk_y >= page_y and blk_y < page_bottom)
                or (blk_bottom > page_y and blk_bottom <= page_bottom)
                or (blk_y < page_y and blk_bottom > page_bottom)
            ):
                current_page_blocks.append(blk)

        if current_page_blocks:
            self.pipeline.load_box_coords(current_page_blocks)
            return

        return

    def _any_undo_dirty(self) -> bool:
        for stack in self.undo_stacks.values():
            try:
                if stack and not stack.isClean():
                    return True
            except Exception:
                continue
        return False

    def has_unsaved_changes(self) -> bool:
        return bool(self._manual_dirty) or self._any_undo_dirty()

    def _bump_dirty_revision(self, *_):
        self._dirty_revision += 1
        try:
            self.project_ctrl.notify_project_dirty_revision_changed()
        except Exception:
            pass

    def mark_project_dirty(self):
        self._bump_dirty_revision()
        self._manual_dirty = True
        self._update_window_modified()

    def mark_current_page_blocks_edited(self):
        """Segna che l'utente ha modificato a mano le caselle della pagina.

        Il batch non deve ri-rilevare una pagina curata manualmente (il
        rilevamento reintegrerebbe le caselle cancellate dall'utente).
        """
        if 0 <= self.curr_img_idx < len(self.image_files):
            state = self.image_states.setdefault(self.image_files[self.curr_img_idx], {})
            state["blocks_edited"] = True

    def set_project_clean(self):
        self._manual_dirty = False
        for stack in self.undo_stacks.values():
            try:
                stack.setClean()
            except Exception:
                continue
        self._update_window_modified()

    def _update_window_modified(self):
        try:
            self.setWindowModified(self.has_unsaved_changes())
        except Exception:
            pass

    def _finish_close_after_save(self):
        self._skip_close_prompt = True
        self.close()

    def ensure_active_undo_stack(self):
        """Return a usable undo stack, activating the current page's stack if needed.

        QUndoGroup.addStack() does not select an active stack and removeStack()
        clears it when the removed stack was active, so activeStack() can be
        None even while an image is being edited.
        """
        stack = self.undo_group.activeStack()
        if stack is not None:
            return stack
        if 0 <= self.curr_img_idx < len(self.image_files):
            candidate = self.undo_stacks.get(self.image_files[self.curr_img_idx])
            if candidate is not None:
                self.undo_group.setActiveStack(candidate)
        return self.undo_group.activeStack()

    def begin_undo_macro(self, name: str) -> None:
        stack = self.ensure_active_undo_stack()
        if stack is not None:
            stack.beginMacro(name)

    def end_undo_macro(self) -> None:
        stack = self.undo_group.activeStack()
        if stack is not None:
            stack.endMacro()

    def push_command(self, command):
        stack = self.ensure_active_undo_stack()
        if stack is not None:
            stack.push(command)

    def _selected_delete_targets(self):
        targets = []
        seen = set()

        for rect_item in self.image_viewer.get_selected_rectangles():
            rect_coords = rect_item.mapRectToScene(rect_item.rect()).getCoords()
            blk = self.rect_item_ctrl.find_corresponding_text_block(rect_coords, 0.5)
            text_item = None
            for candidate in self.image_viewer.text_items:
                if self.text_ctrl._find_text_block_for_item(candidate) is blk:
                    text_item = candidate
                    break

            key = ("blk", id(blk)) if blk is not None else ("rect", id(rect_item))
            if key in seen:
                continue
            seen.add(key)
            targets.append((rect_item, text_item, blk))

        for text_item in self.image_viewer.get_selected_text_items():
            blk = self.text_ctrl._find_text_block_for_item(text_item)
            rect_item = self.rect_item_ctrl.find_corresponding_rect(blk, 0.5) if blk else None
            key = ("blk", id(blk)) if blk is not None else ("text", id(text_item))
            if key in seen:
                continue
            seen.add(key)
            targets.append((rect_item, text_item, blk))

        if not targets and self.curr_tblock:
            targets.append((
                self.image_viewer.selected_rect,
                self.curr_tblock_item,
                self.curr_tblock,
            ))

        return targets

    def delete_selected_box(self):
        all_targets = self._selected_delete_targets()
        targets = [target for target in all_targets if target[2] is not None]
        # Le caselle libere create con "Tastiera" non hanno un blocco OCR:
        # vanno cancellate con un comando dedicato.
        free_items = [
            target[1] for target in all_targets
            if target[2] is None and target[1] is not None
        ]
        if not targets and not free_items:
            return

        self.mark_current_page_blocks_edited()
        stack = self.ensure_active_undo_stack()
        if stack is None:
            return

        total = len(targets) + len(free_items)
        if total > 1:
            stack.beginMacro("delete_selected_boxes")
        try:
            for rect_item, text_item, blk in targets:
                command = DeleteBoxesCommand(
                    self,
                    rect_item,
                    text_item,
                    blk,
                    self.blk_list,
                )
                stack.push(command)
            for text_item in free_items:
                stack.push(DeleteFreeTextItemCommand(self.image_viewer, text_item))
        finally:
            if total > 1:
                stack.endMacro()

    def batch_mode_selected(self):
        self._render_chain = []
        self.disable_hbutton_group()
        self.batch_gate_ctrl.apply()
        self.cancel_button.setEnabled(True)

    def manual_mode_selected(self):
        self._render_chain = []
        self.enable_hbutton_group()
        self.batch_gate_ctrl.apply()
        self.cancel_button.setEnabled(False)

    def on_manual_finished(self):
        self.loading.setVisible(False)
        self.enable_hbutton_group()

        # Bordo cumulativo sui pulsanti operativi (come nella v2): viene
        # applicato solo alle operazioni manuali riuscite.
        operation = getattr(self, "_current_manual_operation", None)
        if operation is not None:
            self._current_manual_operation = None
            manual = getattr(self, "manual_radio", None)
            if manual is None or manual.isChecked():
                self.highlight_operation(operation)

        # Continue a chained Render (Segment -> Clean -> Render) once the
        # previous step finished and the UI is usable again.
        if getattr(self, "_render_chain", None):
            QtCore.QTimer.singleShot(0, self, self._run_render_chain_step)

    def run_threaded(self, callback: Callable, result_callback: Callable=None,
                    error_callback: Callable=None, finished_callback: Callable=None,
                    *args, **kwargs):
        return self.task_runner_ctrl.run_threaded(
            callback, result_callback, error_callback, finished_callback, *args, **kwargs
        )

    def run_threaded_immediate(self, callback: Callable, result_callback: Callable=None,
                              error_callback: Callable=None, finished_callback: Callable=None,
                              *args, **kwargs):
        return self.task_runner_ctrl.run_threaded_immediate(
            callback, result_callback, error_callback, finished_callback, *args, **kwargs
        )

    def clear_operation_queue(self):
        self.task_runner_ctrl.clear_operation_queue()

    def cancel_current_task(self):
        self._render_chain = []
        self.task_runner_ctrl.cancel_current_task()

    def run_finish_only(self, finished_callback: Callable, error_callback: Callable = None):
        self.task_runner_ctrl.run_finish_only(finished_callback, error_callback)

    def default_error_handler(self, error_tuple: Tuple):
        # A failed step must not let a chained Render continue.
        self._render_chain = []
        exctype, value, traceback_str = error_tuple
        
        # Handle specific exceptions
        if exctype is InsufficientCreditsException:
            Messages.show_insufficient_credits_error(self, details=str(value))
            
        elif exctype is ContentFlaggedException:
            err_msg = str(value)
            reason = err_msg.split(": ")[-1] if ": " in err_msg else err_msg
            context = getattr(value, 'context', 'Operation')
            Messages.show_content_flagged_error(self, details=reason, context=context)
        
        # Handle HTTP Errors (Server-side)
        elif issubclass(exctype, requests.exceptions.HTTPError):
            response = value.response
            if response is not None:
                status_code = response.status_code
                
                # Content Flagged / Moderation Blocked
                if status_code == 400:
                    try:
                        detail = response.json().get('detail', {})
                        err_type = detail.get('type') if isinstance(detail, dict) else ""
                        if err_type == 'CONTENT_FLAGGED_UNSAFE':
                            Messages.show_content_flagged_error(self)
                            self.loading.setVisible(False)
                            self.enable_hbutton_group()
                            return
                    except Exception:
                        pass # Fall through if parsing fails
                        
                # Server Errors (5xx)
                if 500 <= status_code < 600:
                    # Try to determine context from error type for better messaging
                    context = None
                    try:
                        detail = response.json().get('detail', {})
                        if isinstance(detail, dict):
                            err_type = detail.get('type', '')
                            if 'OCR' in err_type:
                                context = 'ocr'
                            elif 'TRANSLAT' in err_type:
                                context = 'translation'
                    except Exception:
                        pass
                    
                    Messages.show_server_error(self, status_code, context)
                    self.loading.setVisible(False)
                    self.enable_hbutton_group()
                    return

            # If not handled above, fall through to generic error (with traceback)
            error_msg = f"An error occurred:\n{exctype.__name__}: {value}"
            error_msg_trcbk = f"An error occurred:\n{exctype.__name__}: {value}\n\nTraceback:\n{traceback_str}"
            Messages.show_error_with_copy(self, self.tr("Error"), error_msg, error_msg_trcbk)

        # Handle Network Errors (Connection, Timeout, etc.)
        elif issubclass(exctype, requests.exceptions.RequestException):
            Messages.show_network_error(self)

        else:
            error_msg = f"An error occurred:\n{exctype.__name__}: {value}"
            error_msg_trcbk = f"An error occurred:\n{exctype.__name__}: {value}\n\nTraceback:\n{traceback_str}"
            print(error_msg_trcbk)
            Messages.show_error_with_copy(self, self.tr("Error"), error_msg, error_msg_trcbk)

        # I completion handler dei worker vengono chiamati anche dopo un errore
        # (GenericWorker emette 'error' e poi 'finished'): senza questo flag un
        # batch fallito verrebbe segnato come completato.
        self._batch_error = True
        # Un'operazione fallita non deve lasciare il bordo "completato":
        # GenericWorker emette 'finished' anche dopo 'error'.
        self._current_manual_operation = None
        self.loading.setVisible(False)
        self.enable_hbutton_group()

    def _can_run_batch_action(self, action: str, show_message: bool = True) -> bool:
        return self.batch_gate_ctrl.can_run(action, show_message=show_message)

    def _mark_batch_action_completed(self, action: str):
        self.batch_gate_ctrl.mark(action)

    def reset_batch_action_gate(self):
        """Sblocca Rileva Tutto / Traduci Tutto per il nuovo progetto."""
        self._detect_all_shown_pages.clear()
        self.batch_gate_ctrl.reset()

    def _clear_detect_all_boxes(self):
        """Nasconde le caselle disegnate da Rileva Tutto a fine batch.

        Il rilevamento separato disegna i rettangoli sulla pagina corrente per
        mostrare il risultato. Dopo la traduzione le caselle non devono restare
        visibili: vengono tolte dal viewer e dallo stato salvato della pagina,
        cosi' non ricompaiono quando si torna sulla pagina.
        """
        paths = list(getattr(self, "_detect_all_shown_pages", ()))
        if not paths:
            return

        current_path = None
        if 0 <= self.curr_img_idx < len(self.image_files):
            current_path = self.image_files[self.curr_img_idx]

        for path in paths:
            state = self.image_states.get(path)
            if state is not None:
                state.setdefault("viewer_state", {})["rectangles"] = []
            if path == current_path:
                self.image_viewer.clear_rectangles(page_switch=True)

        self._detect_all_shown_pages.clear()
        self.mark_project_dirty()

    def _start_batch_report(self, batch_paths: list[str]):
        self.batch_report_ctrl.start_batch_report(batch_paths)

    def _finalize_batch_report(self, was_cancelled: bool):
        return self.batch_report_ctrl.finalize_batch_report(was_cancelled)

    def show_latest_batch_report(self):
        self.batch_report_ctrl.show_latest_batch_report()

    def register_batch_skip(self, image_path: str, skip_reason: str, error: str):
        self.batch_report_ctrl.register_batch_skip(image_path, skip_reason, error)

    # Salvataggio immagini (comportamento della v2) -------------------------
    def _on_save_choice_clicked(self):
        """La presenza di questo handler abilita il dialog di scelta."""
        pass

    def _on_save_with_choice(self, suggested_filename: str):
        if len(self.image_files) <= 1:
            self.save_browser.trigger_save_dialog(suggested_filename)
            return

        from app.ui.save_image_choice_dialog import SaveImageChoiceDialog

        dialog = SaveImageChoiceDialog(len(self.image_files), self)
        if dialog.exec() != QtWidgets.QDialog.Accepted:
            return
        if dialog.get_choice() == "current":
            self.save_browser.trigger_save_dialog(suggested_filename)
        else:
            self._ask_and_save_all_images()

    def _ask_and_save_all_images(self):
        start_dir = self.save_browser._last_directory or (
            os.path.dirname(self.image_files[0]) if self.image_files else os.path.expanduser("~")
        )
        output_dir = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            self.tr("Seleziona cartella per salvare tutte le immagini"),
            start_dir,
        )
        if not output_dir:
            return
        self.save_browser._last_directory = output_dir

        names = [
            self.image_ctrl.save_all_output_name(i, path)
            for i, path in enumerate(self.image_files)
        ]
        existing = [n for n in names if os.path.exists(os.path.join(output_dir, n))]
        if existing:
            reply = QtWidgets.QMessageBox.question(
                self,
                self.tr("Conferma sovrascrittura"),
                self.tr("{count} file(s) esistono già nella cartella.\nVuoi sovrascrivere tutti?").format(
                    count=len(existing)
                ),
            )
            if reply != QtWidgets.QMessageBox.StandardButton.Yes:
                return

        # Snapshot dello stato sul thread UI, poi salvataggio in background.
        # I brush_strokes vivono al livello superiore di image_states (non dentro
        # viewer_state), quindi vanno passati esplicitamente al renderer, altrimenti
        # spariscono da "Salva tutto", ZIP/CBZ e PDF.
        # NON usare deepcopy: image_states contiene oggetti Qt non copiabili
        # (QPainterPath nei brush_strokes). Una copia superficiale della lista
        # basta perché i tratti non vengono modificati durante il salvataggio.
        self.image_ctrl.save_current_image_state()
        states = {}
        for path in self.image_files:
            state = self.image_states.get(path) or {}
            states[path] = {
                "viewer_state": dict(state.get("viewer_state") or {}),
                "brush_strokes": list(state.get("brush_strokes") or []),
                "shape_strokes": list(state.get("shape_strokes") or []),
            }
        self.loading.setVisible(True)
        self.run_threaded(
            lambda: self.image_ctrl.save_all_images(output_dir, True, states),
            self._on_save_all_finished,
            self.default_error_handler,
            self._on_save_all_cleanup,
        )

    def _on_save_all_finished(self, result):
        success_count, errors = result
        if errors:
            message = self.tr(
                "Salvataggio completato: {count} immagini.\nErrori: {errors}"
            ).format(count=success_count, errors=len(errors))
            message += "\n\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                message += self.tr("\n... e altri {count} errori").format(count=len(errors) - 5)
            QtWidgets.QMessageBox.warning(self, self.tr("Salvataggio con errori"), message)
        elif success_count:
            QtWidgets.QMessageBox.information(
                self,
                self.tr("Salvataggio completato"),
                self.tr("{count} immagine(i) salvata(e) con successo.").format(count=success_count),
            )

    def _on_save_all_cleanup(self):
        self.loading.setVisible(False)

    def detect_all(self):
        """Rileva le caselle di tutte le pagine prima della traduzione batch."""
        if self._batch_active or not self.image_files:
            return
        if not self._can_run_batch_action(BATCH_ACTION_DETECT_ALL):
            return
        self._detect_all_shown_pages.clear()
        if self.webtoon_mode:
            MMessage.info(
                text=self.tr(
                    "Detect All is not available in Webtoon mode. "
                    "Disable Webtoon mode to detect boxes on all pages."
                ),
                parent=self,
                duration=5,
                closable=True,
            )
            return

        # Non sovrascrivere le modifiche non ancora salvate della pagina corrente.
        if self.curr_img_idx >= 0:
            self.image_ctrl.save_current_image_state()

        self._batch_error = False
        self._batch_active = True
        self._batch_cancel_requested = False
        self.detect_all_button.setEnabled(False)
        self.translate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.progress_bar.setVisible(True)

        self.run_threaded(
            self.pipeline.detect_all_text_boxes,
            self.on_detect_all_finished,
            self.default_error_handler,
            self.on_detect_all_cleanup,
        )

    def on_detect_all_finished(self, results: dict):
        self._mark_batch_action_completed(BATCH_ACTION_DETECT_ALL)
        self.progress_bar.setVisible(False)

        current_path = None
        if 0 <= self.curr_img_idx < len(self.image_files):
            current_path = self.image_files[self.curr_img_idx]
        current_blocks = None

        # Il rilevamento viene eseguito su tutte le pagine: salva le caselle
        # nello stato di ogni pagina (viewer_state.rectangles), non solo in
        # quello della pagina corrente. In questo modo le caselle compaiono
        # quando si passa da una pagina all'altra e vengono incluse nel
        # progetto salvato.
        for image_path, blk_list in (results or {}).items():
            if blk_list is None:
                continue
            state = self.image_states.setdefault(image_path, {})
            state["blk_list"] = blk_list
            state["detection_completed"] = True
            state["blocks_edited"] = False
            state.setdefault("viewer_state", {})["rectangles"] = (
                self.manual_workflow_ctrl._serialize_rectangles_from_blocks(blk_list)
            )
            self._detect_all_shown_pages.add(image_path)
            if image_path == current_path:
                current_blocks = blk_list

        if current_blocks is not None:
            self.blk_list = current_blocks
            self.pipeline.load_box_coords(current_blocks)

        self.mark_project_dirty()
        count = sum(len(blks or []) for blks in results.values())
        MMessage.info(
            text=self.tr("Detect all completed: {count} text boxes on {pages} pages.").format(
                count=count, pages=len(results)
            ),
            parent=self,
            duration=4,
            closable=True,
        )
        self.project_ctrl.autosave_project(prefer_project_file=True)

    def on_detect_all_cleanup(self):
        """Ripristina i pulsanti dopo il completamento o la cancellazione."""
        self._batch_active = False
        self._batch_cancel_requested = False
        self.progress_bar.setVisible(False)
        self.cancel_button.setEnabled(True)
        self.batch_gate_ctrl.apply()

    def start_batch_process(self):
        try:
            if self._memlogger is not None:
                self._memlogger.emit("batch_start_all")
        except Exception:
            pass
        self._run_batch_for_paths(self.image_files)

    def batch_translate_selected(self, selected_file_names: list[str]):
        try:
            if self._memlogger is not None:
                self._memlogger.emit("batch_start_selected")
        except Exception:
            pass
        # map base‐name back to full paths
        selected_paths = [
            p for p in self.image_files
            if os.path.basename(p) in selected_file_names
        ]
        self._run_batch_for_paths(selected_paths)

    def retry_skipped_batch_images(self):
        report = getattr(self.batch_report_ctrl, "_latest_batch_report", None)
        if not report:
            return

        skipped_entries = report.get("skipped_entries", [])
        retry_paths = [
            entry.get("image_path")
            for entry in skipped_entries
            if isinstance(entry.get("image_path"), str)
            and entry.get("image_path") in self.image_files
        ]
        self._run_batch_for_paths(retry_paths, check_gate=False)

    def _run_batch_for_paths(self, batch_paths: list[str], check_gate: bool = True):
        if check_gate and not self._can_run_batch_action(BATCH_ACTION_TRANSLATE_ALL):
            return
        unique_paths: list[str] = []
        seen: set[str] = set()
        for path in batch_paths or []:
            if not isinstance(path, str):
                continue
            if path not in self.image_files or path in seen:
                continue
            seen.add(path)
            unique_paths.append(path)

        if not unique_paths:
            return

        for path in unique_paths:
            tgt = self.image_states[path]['target_lang']
            if not validate_settings(self, tgt):
                return

        self.image_ctrl.clear_page_skip_errors_for_paths(unique_paths)
        self._start_batch_report(unique_paths)
        self.selected_batch = [] if len(unique_paths) == len(self.image_files) else unique_paths

        if self.manual_radio.isChecked():
            self.automatic_radio.setChecked(True)
            self.batch_mode_selected()
        self._batch_active = True
        self._batch_cancel_requested = False
        self._batch_error = False
        self.translate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.save_as_project_button.setEnabled(False)
        self.webtoon_toggle.setEnabled(False)
        self.progress_bar.setVisible(True)

        if self.webtoon_mode:
            if len(unique_paths) == len(self.image_files):
                self.run_threaded(
                    self.pipeline.webtoon_batch_process,
                    None,
                    self.default_error_handler,
                    self.on_batch_process_finished,
                )
            else:
                self.run_threaded(
                    lambda: self.pipeline.webtoon_batch_process(unique_paths),
                    None,
                    self.default_error_handler,
                    self.on_batch_process_finished,
                )
        else:
            if len(unique_paths) == len(self.image_files):
                self.run_threaded(
                    self.pipeline.batch_process,
                    None,
                    self.default_error_handler,
                    self.on_batch_process_finished,
                )
            else:
                self.run_threaded(
                    lambda: self.pipeline.batch_process(unique_paths),
                    None,
                    self.default_error_handler,
                    self.on_batch_process_finished,
                )

    def on_batch_process_finished(self):
        try:
            if self._memlogger is not None:
                self._memlogger.emit("batch_finished")
        except Exception:
            pass
        was_cancelled = self._batch_cancel_requested
        had_error = bool(getattr(self, "_batch_error", False))
        report = self._finalize_batch_report(was_cancelled)
        if not was_cancelled and not had_error:
            self._mark_batch_action_completed(BATCH_ACTION_TRANSLATE_ALL)
            self._clear_detect_all_boxes()
        self._batch_active = False
        self._batch_cancel_requested = False
        self.progress_bar.setVisible(False)
        self.batch_gate_ctrl.apply()
        self.cancel_button.setEnabled(True)
        self.save_as_project_button.setEnabled(True)
        self.webtoon_toggle.setEnabled(True)
        self.selected_batch = []
        if report and report["skipped_count"] > 0:
            Messages.show_batch_skipped_summary(self, report["skipped_count"])
        elif not was_cancelled and not had_error:
            Messages.show_translation_complete(self)

        # Drop cached models/sessions after batch to keep RAM bounded.
        try:
            if self.pipeline is not None:
                self.pipeline.release_model_caches()
            if self._memlogger is not None:
                self._memlogger.emit("model_caches_released")
        except Exception:
            pass

        # Trigger autosave after batch to persist batch report
        if report:
            self.project_ctrl.autosave_project(prefer_project_file=True)

    def disable_hbutton_group(self):
        for button in self.hbutton_group.get_button_group().buttons():
            button.setEnabled(False)

    def enable_hbutton_group(self):
        for button in self.hbutton_group.get_button_group().buttons():
            button.setEnabled(True)

    def _begin_manual_operation(self, index: int):
        """Prepara l'evidenziazione cumulativa (come highlight_button v2)."""
        self._current_manual_operation = index
        # I pulsanti successivi vengono "spenti": quelli gia' completati
        # restano bordati, mostrando l'avanzamento della pipeline.
        self.clear_operations_after(index)

    def block_detect(self, load_rects: bool = True):
        self._begin_manual_operation(0)
        # New boxes make any previous inpaint result obsolete.
        for file_path in self.get_selected_page_paths():
            state = self.image_states.get(file_path)
            if state is not None:
                state["clean_done"] = False
        self.manual_workflow_ctrl.block_detect(load_rects)

    def finish_ocr_translate(self, single_block=False):
        self.manual_workflow_ctrl.finish_ocr_translate(single_block)

    def ocr(self, single_block=False):
        self._begin_manual_operation(1)
        self.manual_workflow_ctrl.ocr(single_block)

    def translate_image(self, single_block=False):
        self._begin_manual_operation(2)
        self.manual_workflow_ctrl.translate_image(single_block)

    def render_manual_text(self):
        """Render, running the missing prep steps first when necessary."""
        prep = self._render_prep_needed()
        if not prep:
            self._begin_manual_operation(5)
            self.text_ctrl.render_text()
            return
        self._render_chain = prep + ["render"]
        self._run_render_chain_step()

    def _render_prep_needed(self) -> list[str]:
        """Which of Segment/Clean still need to run before Render."""
        paths = self.get_selected_page_paths()
        if not paths or not self.image_viewer.hasPhoto():
            return []
        states = [self.image_states.get(path, {}) for path in paths]
        if all(state.get("clean_done") for state in states):
            return []
        if all(state.get("brush_strokes") for state in states):
            return ["clean"]
        return ["segment", "clean"]

    def _run_render_chain_step(self):
        chain = getattr(self, "_render_chain", None)
        if not chain:
            return
        step = chain.pop(0)
        if step == "segment":
            self._begin_manual_operation(3)
            self.manual_workflow_ctrl.load_segmentation_points()
        elif step == "clean":
            self._begin_manual_operation(4)
            self.manual_workflow_ctrl.inpaint_and_set()
        else:  # render
            if not self.image_viewer.hasPhoto():
                self.on_manual_finished()
                return
            self._begin_manual_operation(5)
            self.text_ctrl.render_text()

    def _get_visible_text_items(self):
        return self.manual_workflow_ctrl._get_visible_text_items()

    def update_translated_text_items(self, single_blk: bool):
        self.manual_workflow_ctrl.update_translated_text_items(single_blk)

    def inpaint_and_set(self):
        self._begin_manual_operation(4)
        self.manual_workflow_ctrl.inpaint_and_set()

    def blk_detect_segment(self, result): 
        self.manual_workflow_ctrl.blk_detect_segment(result)

    def load_segmentation_points(self):
        self._begin_manual_operation(3)
        self.manual_workflow_ctrl.load_segmentation_points()
                
    def _on_segmentation_bboxes_ready(self, results):
        self.manual_workflow_ctrl._on_segmentation_bboxes_ready(results)

    def update_progress(self, index: int, total_images: int, step: int, total_steps: int, change_name: bool):
        if self._batch_cancel_requested:
            return

        # Assign weights to image processing and archiving (adjust as needed)
        image_processing_weight = 0.9
        archiving_weight = 0.1

        archive_info_list = self.file_handler.archive_info
        total_archives = len(archive_info_list)
        image_list = self.selected_batch if self.selected_batch else self.image_files

        # Emissione finale senza archivi (es. fine di "Rileva Tutto"): non c'e'
        # alcuna fase di archiviazione, quindi non si deve dividere per 0.
        is_final_emit = (
            total_images > 0 and total_archives == 0
            and index >= total_images and step >= total_steps
        )

        if change_name:
            if index < total_images:
                im_path = image_list[index]
                im_name = os.path.basename(im_path)
                self.progress_bar.setFormat(QCoreApplication.translate('Messages', 'Processing:') + f" {im_name} . . . %p%")
            elif not is_final_emit:
                archive_index = index - total_images
                self.progress_bar.setFormat(QCoreApplication.translate('Messages', 'Archiving:') + f" {archive_index + 1}/{total_archives} . . . %p%")

        if is_final_emit:
            progress = 100.0
        elif index < total_images:
            # Image processing progress
            task_progress = (index / total_images) * image_processing_weight
            step_progress = (step / total_steps) * (1 / total_images) * image_processing_weight
            progress = (task_progress + step_progress) * 100
        else:
            # Archiving progress
            archive_index = index - total_images
            task_progress = image_processing_weight + (archive_index / total_archives) * archiving_weight
            step_progress = (step / total_steps) * (1 / total_archives) * archiving_weight
            progress = (task_progress + step_progress) * 100

        self.progress_bar.setValue(int(min(progress, 100.0)))

    def on_download_event(self, status: str, name: str):
        """Show a loading-type MMessage while models/files are being downloaded."""
        # Keep a counter of active downloads to handle multiple files
        if not hasattr(self, "_active_downloads"):
            self._active_downloads = 0
        if not hasattr(self, "_download_message"):
            self._download_message = None

        if status == 'start':
            self._active_downloads += 1
            # Create a persistent loading message if not already shown
            if self._download_message is None:
                try:
                    # Extract just the filename and use it in the initial message
                    import os
                    filename = os.path.basename(name)
                    # Use a specific message with the filename
                    self._download_message = MMessage.loading(self.tr(f"Downloading model file: {filename}"), parent=self)
                except Exception:
                    # If loading message cannot be shown, do nothing; avoid touching global spinner here
                    pass
            else:
                # Optionally update text with the most recent file name
                try:
                    # Extract just the filename from the path/name and format the message
                    import os
                    filename = os.path.basename(name)
                    # Access the internal label to update text
                    self._download_message._content_label.setText(self.tr(f"Downloading model file: {filename}"))
                except Exception:
                    pass
        elif status == 'end':
            self._active_downloads = max(0, self._active_downloads - 1)
            if self._active_downloads == 0:
                # Close the loading message
                try:
                    if self._download_message is not None:
                        self._download_message.close()
                finally:
                    self._download_message = None
                # Do not change the main window loading spinner here; it's managed by the running task lifecycle

    ARROW_KEYS = (
        QtCore.Qt.Key_Left,
        QtCore.Qt.Key_Right,
        QtCore.Qt.Key_Up,
        QtCore.Qt.Key_Down,
    )

    def handle_arrow_key(self, event):
        """Gestisce le frecce per la casella selezionata.

        Ritorna True se l'evento e' stato consumato.  Viene chiamato sia da
        ``keyPressEvent`` della finestra sia dall'ImageViewer, che altrimenti
        consumerebbe le frecce senza propagarle alla finestra principale.
        """
        key = event.key()
        if key not in self.ARROW_KEYS:
            return False

        # Se l'utente sta scrivendo in un campo, le frecce servono al
        # cursore di testo e non devono spostare la casella.
        focus = QtWidgets.QApplication.focusWidget()
        if isinstance(focus, (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit,
                              QtWidgets.QTextEdit, QtWidgets.QAbstractSpinBox,
                              QtWidgets.QKeySequenceEdit)):
            return False

        try:
            blk_item, rect_item = self.image_viewer.sel_rot_item()
        except RuntimeError:
            blk_item = rect_item = None
        item = blk_item if blk_item is not None else rect_item

        if item is not None:
            if getattr(item, 'editing_mode', False):
                # Durante la modifica del testo le frecce muovono il cursore.
                return False
            try:
                if item.scene() is not self.image_viewer._scene:
                    item = None
            except RuntimeError:
                item = None

        if item is None:
            # Nessuna casella di testo/rettangolo: prova con una forma SVG.
            svg_items = self.image_viewer.get_selected_svg_items()
            if len(svg_items) == 1:
                svg_item = svg_items[0]
                try:
                    valid = svg_item.scene() is self.image_viewer._scene
                except RuntimeError:
                    valid = False
                if valid:
                    step = 1 if event.modifiers() & QtCore.Qt.ShiftModifier else 5
                    delta = {
                        QtCore.Qt.Key_Left: (-step, 0),
                        QtCore.Qt.Key_Right: (step, 0),
                        QtCore.Qt.Key_Up: (0, -step),
                        QtCore.Qt.Key_Down: (0, step),
                    }[key]
                    old_state = svg_item.transform_state()
                    pos = svg_item.pos()
                    svg_item.setPos(QtCore.QPointF(
                        pos.x() + delta[0], pos.y() + delta[1]
                    ))
                    from app.ui.commands.svg import SvgTransformCommand
                    command = SvgTransformCommand(
                        self.image_viewer, svg_item,
                        old_state, svg_item.transform_state(),
                    )
                    self.push_command(command)
                    if self.ensure_active_undo_stack() is None:
                        command.redo()
                    event.accept()
                    return True

            # Nessuna casella selezionata: le frecce sinistra/destra
            # continuano a navigare tra le pagine (comportamento storico).
            if key == QtCore.Qt.Key_Left:
                self.image_ctrl.navigate_images(-1)
                event.accept()
                return True
            if key == QtCore.Qt.Key_Right:
                self.image_ctrl.navigate_images(1)
                event.accept()
                return True
            return False

        step = 1 if event.modifiers() & QtCore.Qt.ShiftModifier else 5
        delta = {
            QtCore.Qt.Key_Left: (-step, 0),
            QtCore.Qt.Key_Right: (step, 0),
            QtCore.Qt.Key_Up: (0, -step),
            QtCore.Qt.Key_Down: (0, step),
        }[key]
        pos = item.pos()
        old_pos = (pos.x(), pos.y())
        new_pos = (old_pos[0] + delta[0], old_pos[1] + delta[1])
        item.setPos(QtCore.QPointF(*new_pos))

        from app.ui.commands.text_centering import TextItemsPositionCommand
        command = TextItemsPositionCommand(
            [{'item': item, 'old': old_pos, 'new': new_pos}],
            controller=self,
        )
        self.push_command(command)
        if self.ensure_active_undo_stack() is None:
            # Nessuna pila (es. test senza pagina): applica comunque
            # il salvataggio dello stato.
            command.redo()
        event.accept()
        return True

    def keyPressEvent(self, event):
        # Cancella la forma SVG selezionata con il tasto Canc/Backspace.
        if event.key() in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
            svg_items = self.image_viewer.get_selected_svg_items()
            if svg_items:
                items = list(svg_items)
                for item in items:
                    self.image_viewer.remove_svg_item(item)
                from app.ui.commands.svg import DeleteSvgItemsCommand
                self.push_command(DeleteSvgItemsCommand(self.image_viewer, items))
                event.accept()
                return
        if self.handle_arrow_key(event):
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        try:
            self.text_ctrl._commit_pending_text_command()
        except Exception:
            pass
        if not getattr(self, "_skip_close_prompt", False):
            if self.has_unsaved_changes():
                msg_box = QtWidgets.QMessageBox(self)
                msg_box.setIcon(QtWidgets.QMessageBox.Question)
                msg_box.setWindowTitle(self.tr("Unsaved Changes"))
                msg_box.setText(self.tr("Save changes to this file?"))
                save_btn = msg_box.addButton(self.tr("Save"), QtWidgets.QMessageBox.ButtonRole.AcceptRole)
                msg_box.addButton(self.tr("Don't Save"), QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
                cancel_btn = msg_box.addButton(self.tr("Cancel"), QtWidgets.QMessageBox.ButtonRole.RejectRole)
                msg_box.setDefaultButton(save_btn)
                msg_box.exec()
                clicked = msg_box.clickedButton()

                if clicked == save_btn:
                    self.project_ctrl.thread_save_project(
                        post_save_callback=self._finish_close_after_save
                    )
                    event.ignore()
                    return
                if clicked == cancel_btn or clicked is None:
                    event.ignore()
                    return
        else:
            self._skip_close_prompt = False

        self.project_ctrl.shutdown_autosave(clear_recovery=True)
        self.shutdown()

        # Save all settings when the application is closed
        self.settings_page.save_settings()
        self.project_ctrl.save_main_page_settings()
        self.image_ctrl.cleanup()
        
        # Delete temp archive folders
        for archive in self.file_handler.archive_info:
            temp_dir = archive['temp_dir']
            if os.path.exists(temp_dir): 
                shutil.rmtree(temp_dir)  

        for root, dirs, files in os.walk(self.temp_dir, topdown=False):
            for name in files:
                os.remove(os.path.join(root, name))
            for name in dirs:
                os.rmdir(os.path.join(root, name))
        os.rmdir(self.temp_dir)

        super().closeEvent(event)

    def shutdown(self):
        if getattr(self, "_is_shutting_down", False):
            return
        self._is_shutting_down = True

        self.batch_report_ctrl.shutdown()

        try:
            self.cancel_current_task()
        except Exception:
            pass

        try:
            self.threadpool.clear()
            self.threadpool.waitForDone(2000)
        except Exception:
            pass

        try:
            self.settings_page.shutdown()
        except Exception:
            pass
