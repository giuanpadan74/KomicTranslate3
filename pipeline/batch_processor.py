from __future__ import annotations

import os
import json
import requests
import logging
import traceback
import imkit as imk
import time
from typing import TYPE_CHECKING
from datetime import datetime
from typing import List
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QColor

from modules.detection.processor import TextBlockDetector
from modules.translation.processor import Translator
from modules.utils.textblock import sort_blk_list
from modules.utils.pipeline_config import get_config
from modules.utils.image_utils import generate_mask, get_smart_text_color
from modules.utils.language_utils import (
    get_language_code,
    is_no_space_lang,
    to_canonical_language_name,
)
from modules.utils.translator_utils import get_raw_translation, get_raw_text, format_translations, is_renderable_translation
from modules.rendering.render import get_best_render_area, pyside_word_wrap, is_vertical_block
from modules.utils.device import resolve_device
from modules.utils.exceptions import InsufficientCreditsException
from app.controllers.single_pass import use_single_pass, run_single_pass
from app.controllers.text_centering import block_center, centered_position
from app.path_materialization import ensure_path_materialized
from modules.browser_sites import resolve_key
from app.ui.canvas.text_item import OutlineInfo, OutlineType
from app.ui.canvas.text.text_item_properties import TextItemProperties
from app.ui.messages import Messages
from .cache_manager import CacheManager
from .block_detection import BlockDetectionHandler
from .inpainting import InpaintingHandler, call_inpaint_image
from .ocr_handler import OCRHandler

if TYPE_CHECKING:
    from controller import ComicTranslate

logger = logging.getLogger(__name__)


class BatchProcessor:
    """Handles batch processing of comic translation."""
    
    def __init__(
            self, 
            main_page: ComicTranslate, 
            cache_manager: CacheManager, 
            block_detection_handler: BlockDetectionHandler, 
            inpainting_handler: InpaintingHandler, 
            ocr_handler: OCRHandler 
        ):
        
        self.main_page = main_page
        self.cache_manager = cache_manager
        # Use shared handlers from the main pipeline
        self.block_detection = block_detection_handler
        self.inpainting = inpainting_handler
        self.ocr_handler = ocr_handler

    def skip_save(self, directory, timestamp, base_name, extension, archive_bname, image):
        logger.info("Skipping fallback translated image save for '%s'.", base_name)

    def emit_progress(self, index, total, step, steps, change_name):
        """Wrapper around main_page.progress_update.emit that logs a human-readable stage."""
        stage_map = {
            0: 'start-image',
            1: 'text-block-detection',
            2: 'ocr-processing',
            3: 'translation',
            5: 'pre-inpaint-setup',
            7: 'inpainting',
            9: 'text-rendering-prepare',
            10: 'save-and-finish',
        }
        stage_name = stage_map.get(step, f'stage-{step}')
        logger.info(f"Progress: image_index={index}/{total} step={step}/{steps} ({stage_name}) change_name={change_name}")
        self.main_page.progress_update.emit(index, total, step, steps, change_name)

    def log_skipped_image(self, directory, timestamp, image_path, reason="", full_traceback=""):
        # Deprecated: skip details are captured by batch reporting/UI signals.
        return

    def _is_cancelled(self) -> bool:
        worker = getattr(self.main_page, "current_worker", None)
        return bool(worker and worker.is_cancelled)

    def _are_blocks_valid(self, image_path: str) -> bool:
        """True se lo stato della pagina contiene caselle riutilizzabili."""
        state = self.main_page.image_states.get(image_path) or {}
        blocks = state.get("blk_list") or []
        if not blocks:
            return False
        valid = [
            blk for blk in blocks
            if getattr(blk, "xyxy", None) is not None and len(blk.xyxy) >= 4
        ]
        return bool(valid) and (len(valid) / len(blocks)) >= 0.5

    def detect_all_text_boxes(self, paths: List[str] = None) -> dict:
        """Rileva le caselle di testo di tutte le immagini, una sola volta.

        I risultati vengono salvati in ``image_states[path]['blk_list']`` con
        il marcatore ``detection_completed``: ``batch_process`` li riutilizza
        saltando il rilevamento. Le pagine gia' rilevate non vengono rifatte.
        """
        paths = paths or self.main_page.image_files
        results: dict = {}
        total_images = len(paths)
        if not total_images:
            return results

        try:
            if self.main_page.file_handler.should_pre_materialize(paths):
                count = self.main_page.file_handler.pre_materialize(paths)
                logger.info("Detect-all pre-materialized %d paths.", count)
        except Exception:
            logger.debug("Detect-all pre-materialization failed; continuing lazily.", exc_info=True)

        if self.block_detection.block_detector_cache is None:
            self.block_detection.block_detector_cache = TextBlockDetector(
                self.main_page.settings_page
            )

        for index, image_path in enumerate(paths):
            if self._is_cancelled():
                return results

            self.emit_progress(index, total_images, 1, 3, False)

            state = self.main_page.image_states.setdefault(image_path, {})
            state.setdefault(
                "source_lang",
                to_canonical_language_name(
                    self.main_page.s_combo.currentText(), self.main_page.lang_mapping
                ),
            )
            state.setdefault(
                "target_lang",
                to_canonical_language_name(
                    self.main_page.t_combo.currentText(), self.main_page.lang_mapping
                ),
            )

            if self._are_blocks_valid(image_path):
                blk_list = state["blk_list"]
                logger.info("Detect-all: riutilizzo %d caselle per %s", len(blk_list), image_path)
            else:
                ensure_path_materialized(image_path)
                image = imk.read_image(image_path)
                blk_list = self.block_detection.block_detector_cache.detect(image)
                if blk_list:
                    get_best_render_area(blk_list, image)
                    source_lang = state.get("source_lang") or to_canonical_language_name(
                        self.main_page.s_combo.currentText(), self.main_page.lang_mapping
                    )
                    self.block_detection.annotate_language_if_auto(image, blk_list, source_lang)
                    rtl = source_lang == "Japanese"
                    blk_list = sort_blk_list(blk_list, rtl)

                state.update({
                    "blk_list": blk_list,
                    "detection_completed": True,
                    "detection_timestamp": datetime.now().isoformat(),
                    "detection_method": "detect_all_text_boxes",
                    "blocks_edited": False,
                })
                logger.info(
                    "Detect-all: rilevate %d caselle per %s",
                    len(blk_list) if blk_list else 0,
                    image_path,
                )

            results[image_path] = blk_list

        self.emit_progress(total_images, total_images, 3, 3, True)
        return results

    def batch_process(self, selected_paths: List[str] = None):
        timestamp = datetime.now().strftime("%b-%d-%Y_%I-%M-%S%p")
        image_list = selected_paths if selected_paths is not None else self.main_page.image_files
        total_images = len(image_list)
        try:
            if self.main_page.file_handler.should_pre_materialize(image_list):
                count = self.main_page.file_handler.pre_materialize(image_list)
                logger.info("Batch pre-materialized %d paths before full-run processing.", count)
        except Exception:
            logger.debug("Batch pre-materialization failed; continuing lazily.", exc_info=True)

        for index, image_path in enumerate(image_list):
            if self._is_cancelled():
                return

            file_on_display = self.main_page.image_files[self.main_page.curr_img_idx]

            # index, step, total_steps, change_name
            self.emit_progress(index, total_images, 0, 10, True)

            settings_page = self.main_page.settings_page
            source_lang = self.main_page.image_states[image_path]['source_lang']
            target_lang = self.main_page.image_states[image_path]['target_lang']

            trg_lng_cd = get_language_code(target_lang)
            
            base_name = os.path.splitext(os.path.basename(image_path))[0].strip()
            extension = os.path.splitext(image_path)[1]
            directory = os.path.dirname(image_path)

            archive_bname = ""
            for archive in self.main_page.file_handler.archive_info:
                images = archive['extracted_images']
                archive_path = archive['archive_path']

                for img_pth in images:
                    if img_pth == image_path:
                        directory = os.path.dirname(archive_path)
                        archive_bname = os.path.splitext(os.path.basename(archive_path))[0].strip()

            ensure_path_materialized(image_path)
            image = imk.read_image(image_path)

            # skip UI-skipped images
            state = self.main_page.image_states.get(image_path, {})
            if state.get('skip', False):
                self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                self.log_skipped_image(directory, timestamp, image_path, "User-skipped")
                continue

            # Text Block Detection: riutilizza le caselle di "Rileva Tutto"
            # quando presenti, altrimenti rileva come nel flusso storico.
            self.emit_progress(index, total_images, 1, 10, False)
            if self._is_cancelled():
                return

            state = self.main_page.image_states.get(image_path, {})
            if state.get("blocks_edited") and not state.get("blk_list"):
                # L'utente ha svuotato a mano la pagina: non reintegrare cio'
                # che ha cancellato con un nuovo rilevamento automatico.
                blk_list = []
                logger.info("Batch: pagina svuotata manualmente, rilevamento saltato: %s", image_path)
            elif self._are_blocks_valid(image_path):
                blk_list = state["blk_list"]
                logger.info(
                    "Batch: riutilizzo %d caselle rilevate in precedenza: %s",
                    len(blk_list), image_path,
                )
            else:
                # Use the shared block detector from the handler
                if self.block_detection.block_detector_cache is None:
                    self.block_detection.block_detector_cache = TextBlockDetector(settings_page)

                blk_list = self.block_detection.block_detector_cache.detect(image)
                if blk_list:
                    get_best_render_area(blk_list, image)
                    self.block_detection.annotate_language_if_auto(image, blk_list, source_lang)

            self.emit_progress(index, total_images, 2, 10, False)
            if self._is_cancelled():
                return

            self.block_detection.annotate_language_if_auto(image, blk_list, source_lang)

            translator_key = settings_page.get_tool_selection('translator')
            site_key = resolve_key(translator_key)
            single_pass_done = False

            if blk_list and use_single_pass(settings_page, blk_list, site_key):
                # OCR 'Gemini browser' + traduttore browser: una sola chiamata
                # scrive sia blk.text (orig) sia blk.translation (transl).
                target_en = self.main_page.lang_mapping.get(target_lang, target_lang)
                try:
                    blk_list, stats, timings = run_single_pass(
                        image, blk_list, source_lang, target_en, site_key
                    )
                    single_pass_done = True
                    if not any(
                        (getattr(b, "text", "") or "").strip()
                        or (getattr(b, "translation", "") or "").strip()
                        for b in blk_list
                    ):
                        raise RuntimeError("Single-pass senza testo ne' traduzioni")
                    logger.info(
                        "Single-pass completato per %s: blocchi=%s mancanti=%s (%ss)",
                        image_path, timings.get('n_blocks'),
                        len(stats.get('missing', [])), timings.get('gemini_s'),
                    )
                    ocr_model = settings_page.get_tool_selection('ocr')
                    device = resolve_device(settings_page.is_gpu_enabled())
                    ocr_cache_key = self.cache_manager._get_ocr_cache_key(
                        image, source_lang, ocr_model, device
                    )
                    self.cache_manager._cache_ocr_results(ocr_cache_key, blk_list)
                except Exception as e:
                    err_msg = str(e)
                    logger.exception("Single-pass failed: %s", err_msg)
                    self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                    self.main_page.image_skipped.emit(image_path, "Translator", err_msg)
                    self.log_skipped_image(
                        directory, timestamp, image_path,
                        f"Single-pass: {err_msg}", traceback.format_exc(),
                    )
                    continue
            elif blk_list:
                # Get ocr cache key for batch processing
                ocr_model = settings_page.get_tool_selection('ocr')
                device = resolve_device(settings_page.is_gpu_enabled())
                cache_key = self.cache_manager._get_ocr_cache_key(image, source_lang, ocr_model, device)
                # Use the shared OCR processor from the handler
                self.ocr_handler.ocr.initialize(self.main_page, source_lang)
                try:
                    self.ocr_handler.ocr.process(image, blk_list)
                    # Cache the OCR results for potential future use
                    self.cache_manager._cache_ocr_results(cache_key, self.main_page.blk_list)
                    rtl = True if source_lang == 'Japanese' else False
                    blk_list = sort_blk_list(blk_list, rtl)
                    
                except InsufficientCreditsException:
                    raise
                except Exception as e:
                    # if it's a connection/network error, give a short message
                    if isinstance(e, requests.exceptions.ConnectionError):
                        err_msg = QCoreApplication.translate("Messages", "Unable to connect to the server.\nPlease check your internet connection.")
                    # if it's an HTTPError, try to pull the "error_description" field
                    elif isinstance(e, requests.exceptions.HTTPError):
                        status_code = e.response.status_code if e.response is not None else 500
                        if status_code >= 500:
                            err_msg = Messages.get_server_error_text(status_code, context='ocr')
                        else:
                            try:
                                err_json = e.response.json()
                                if "detail" in err_json and isinstance(err_json["detail"], dict):
                                    err_msg = err_json["detail"].get("error_description", str(e))
                                else:
                                    err_msg = err_json.get("error_description", str(e))
                            except Exception:
                                err_msg = str(e)
                    else:
                        err_msg = str(e)

                    logger.exception(f"OCR processing failed: {err_msg}")
                    reason = f"OCR: {err_msg}"
                    full_traceback = traceback.format_exc()
                    self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                    self.main_page.image_skipped.emit(image_path, "OCR", err_msg)
                    self.log_skipped_image(directory, timestamp, image_path, reason, full_traceback)
                    continue
            else:
                self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                self.main_page.image_skipped.emit(image_path, "Text Blocks", "")
                self.log_skipped_image(directory, timestamp, image_path, "No text blocks detected")
                continue

            self.emit_progress(index, total_images, 3, 10, False)
            if self._is_cancelled():
                return

            # Get Translations/ Export if selected
            extra_context = settings_page.get_llm_settings()['extra_context']

            # Get translation cache key for batch processing
            translation_cache_key = self.cache_manager._get_translation_cache_key(
                image, source_lang, target_lang, translator_key, extra_context
            )

            if single_pass_done:
                # Le traduzioni sono gia' nei blocchi (scritte da apply_single_pass).
                self.cache_manager._cache_translation_results(translation_cache_key, blk_list)
            else:
                translator = Translator(self.main_page, source_lang, target_lang)
                try:
                    translator.translate(blk_list, image, extra_context)
                    # Cache the translation results for potential future use
                    self.cache_manager._cache_translation_results(translation_cache_key, blk_list)
                except InsufficientCreditsException:
                    raise
                except Exception as e:
                    # if it's a connection/network error, give a short message
                    if isinstance(e, requests.exceptions.ConnectionError):
                        err_msg = QCoreApplication.translate("Messages", "Unable to connect to the server.\nPlease check your internet connection.")
                    # if it's an HTTPError, try to pull the "error_description" field
                    elif isinstance(e, requests.exceptions.HTTPError):
                        status_code = e.response.status_code if e.response is not None else 500
                        if status_code >= 500:
                            err_msg = Messages.get_server_error_text(status_code, context='translation')
                        else:
                            try:
                                err_json = e.response.json()
                                if "detail" in err_json and isinstance(err_json["detail"], dict):
                                    err_msg = err_json["detail"].get("error_description", str(e))
                                else:
                                    err_msg = err_json.get("error_description", str(e))
                            except Exception:
                                err_msg = str(e)
                    else:
                        err_msg = str(e)

                    logger.exception(f"Translation failed: {err_msg}")
                    reason = f"Translator: {err_msg}"
                    full_traceback = traceback.format_exc()
                    self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                    self.main_page.image_skipped.emit(image_path, "Translator", err_msg)
                    self.log_skipped_image(directory, timestamp, image_path, reason, full_traceback)
                    continue

            if self._is_cancelled():
                return

            entire_raw_text = get_raw_text(blk_list)
            entire_translated_text = get_raw_translation(blk_list)

            # Parse JSON strings and check if they're empty objects or invalid
            try:
                raw_text_obj = json.loads(entire_raw_text)
                translated_text_obj = json.loads(entire_translated_text)
                
                if (not raw_text_obj) or (not translated_text_obj):
                    self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                    self.main_page.image_skipped.emit(image_path, "Translator", "")
                    self.log_skipped_image(directory, timestamp, image_path, "Translator: empty JSON")
                    continue
            except json.JSONDecodeError as e:
                # Handle invalid JSON
                error_message = str(e)
                reason = f"Translator: JSONDecodeError: {error_message}"
                logger.exception(reason)
                full_traceback = traceback.format_exc()
                self.skip_save(directory, timestamp, base_name, extension, archive_bname, image)
                self.main_page.image_skipped.emit(image_path, "Translator", error_message)
                self.log_skipped_image(directory, timestamp, image_path, reason, full_traceback)
                continue

            export_settings = settings_page.get_export_settings()

            if export_settings['export_raw_text']:
                path = os.path.join(directory, f"comic_translate_{timestamp}", "raw_texts", archive_bname)
                if not os.path.exists(path):
                    os.makedirs(path, exist_ok=True)
                with open(
                    os.path.join(path, os.path.splitext(os.path.basename(image_path))[0] + "_raw.json"),
                    'w',
                    encoding='UTF-8',
                ) as file:
                    file.write(entire_raw_text)

            if export_settings['export_translated_text']:
                path = os.path.join(directory, f"comic_translate_{timestamp}", "translated_texts", archive_bname)
                if not os.path.exists(path):
                    os.makedirs(path, exist_ok=True)
                with open(
                    os.path.join(path, os.path.splitext(os.path.basename(image_path))[0] + "_translated.json"),
                    'w',
                    encoding='UTF-8',
                ) as file:
                    file.write(entire_translated_text)

            self.emit_progress(index, total_images, 5, 10, False)
            if self._is_cancelled():
                return

            # Clean Image of text
            config = get_config(settings_page)
            
            # Filter blocks to only inpaint if both OCR text and Translation are non-empty
            # and the translation will actually be rendered (single-character translations
            # like an echoed "?" are skipped at render time).
            inpaint_blk_list = [
                blk for blk in blk_list
                if blk.text and blk.text.strip() and blk.translation and blk.translation.strip()
                and is_renderable_translation(blk.translation)
            ]
            
            logger.info("pre-inpaint: generating mask (inpaint_blk_list=%d blocks out of %d)", len(inpaint_blk_list), len(blk_list))
            t0 = time.time()
            mask = generate_mask(image, inpaint_blk_list)
            t1 = time.time()
            logger.info("pre-inpaint: mask generated in %.2fs (mask shape=%s)", t1 - t0, getattr(mask, 'shape', None))

            self.emit_progress(index, total_images, 7, 10, False)
            if self._is_cancelled():
                return

            inpaint_input_img = call_inpaint_image(self.inpainting, image, mask, config, blk_list=inpaint_blk_list)
            inpaint_input_img = imk.convert_scale_abs(inpaint_input_img)

            # Saving cleaned image
            patches = self.inpainting.get_inpainted_patches(mask, inpaint_input_img)
            self.main_page.patches_processed.emit(patches, image_path)

            if export_settings['export_inpainted_image']:
                path = os.path.join(directory, f"comic_translate_{timestamp}", "cleaned_images", archive_bname)
                if not os.path.exists(path):
                    os.makedirs(path, exist_ok=True)
                imk.write_image(os.path.join(path, f"{base_name}_cleaned{extension}"), inpaint_input_img)

            self.emit_progress(index, total_images, 9, 10, False)
            if self._is_cancelled():
                return

            # Text Rendering
            render_settings = self.main_page.render_settings()
            upper_case = render_settings.upper_case
            outline = render_settings.outline
            format_translations(blk_list, trg_lng_cd, upper_case=upper_case)
            get_best_render_area(blk_list, image, inpaint_input_img)

            font = render_settings.font_family
            setting_font_color = QColor(render_settings.color)

            max_font_size = render_settings.max_font_size
            min_font_size = render_settings.min_font_size
            line_spacing = float(render_settings.line_spacing) 
            outline_width = float(render_settings.outline_width)
            outline_color = QColor(render_settings.outline_color) if outline else None
            bold = render_settings.bold
            italic = render_settings.italic
            underline = render_settings.underline
            alignment_id = render_settings.alignment_id
            alignment = self.main_page.button_to_alignment[alignment_id]
            direction = render_settings.direction
                
            text_items_state = []
            for blk in blk_list:
                x1, y1, block_width, block_height = blk.xywh

                translation = blk.translation
                if not is_renderable_translation(translation):
                    continue
                
                # Determine if this block should use vertical rendering
                vertical = is_vertical_block(blk, trg_lng_cd)

                translation, font_size, rendered_width, rendered_height = pyside_word_wrap(
                    translation, 
                    font, 
                    block_width, 
                    block_height,
                    line_spacing, 
                    outline_width, 
                    bold, 
                    italic, 
                    underline,
                    alignment, 
                    direction, 
                    max_font_size, 
                    min_font_size,
                    vertical,
                    is_no_space_lang(trg_lng_cd),
                    return_metrics=True
                )
                
                # Display text if on current page  
                if image_path == file_on_display:
                    self.main_page.blk_rendered.emit(translation, font_size, blk, image_path)

                # Smart Color Override
                font_color = get_smart_text_color(blk.font_color, setting_font_color)

                # Use TextItemProperties for consistent text item creation
                text_props = TextItemProperties(
                    text=translation,
                    font_family=font,
                    font_size=font_size,
                    text_color=font_color,
                    alignment=alignment,
                    line_spacing=line_spacing,
                    outline_color=outline_color,
                    outline_width=outline_width,
                    bold=bold,
                    italic=italic,
                    underline=underline,
                    position=centered_position(blk, rendered_width, rendered_height),
                    rotation=blk.angle,
                    scale=1.0,
                    transform_origin=blk.tr_origin_point,
                    width=rendered_width,
                    height=rendered_height,
                    direction=direction,
                    vertical=vertical,
                    block_center=block_center(blk),
                    selection_outlines=[
                        OutlineInfo(0, len(translation), 
                        outline_color, 
                        outline_width, 
                        OutlineType.Full_Document)
                    ] if outline else [],
                )
                text_items_state.append(text_props.to_dict())

            self.main_page.image_states[image_path]['viewer_state'].update({
                'text_items_state': text_items_state
                })
            
            self.main_page.image_states[image_path]['viewer_state'].update({
                'push_to_stack': True
                })
            
            self.emit_progress(index, total_images, 9, 10, False)
            if self._is_cancelled():
                return

            # Saving blocks with texts to history
            self.main_page.image_states[image_path].update({
                'blk_list': blk_list                   
            })

            # Notify UI that this page's render state is finalized.
            # This enables a deterministic refresh when the user navigates to this page
            # during processing and misses live blk_rendered events.
            self.main_page.render_state_ready.emit(image_path)

            if image_path == file_on_display:
                self.main_page.blk_list = blk_list

            self.emit_progress(index, total_images, 10, 10, False)

