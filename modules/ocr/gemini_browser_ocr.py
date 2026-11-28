"""OCR via Gemini Browser (finestra pywebview su gemini.google.com).

Alternativa gratuita a un'API: apre la finestra di Gemini, invia un collage
numerato dei balloon e ne recupera la trascrizione dal DOM/clipboard.

Porting da KomicTranslate: modules/ocr/browser_ocr.py + modules/gemini_automator.py
"""

import logging

import numpy as np

from .base import OCREngine
from ..utils.textblock import TextBlock
from ..utils.main_thread import call_on_main_thread

logger = logging.getLogger(__name__)


class GeminiBrowserOCR(OCREngine):
    """OCR engine that drives gemini.google.com through a pywebview window."""

    MODEL_KEY = "Gemini browser"

    def __init__(self):
        self.settings = None
        self.expansion_percentage = 5
        self.source_lang = "English"
        self.jpeg_quality = 85
        self.site_key = None

    def initialize(self, settings=None, model: str = MODEL_KEY,
                   expansion_percentage: int = 5, source_lang: str = "English",
                   **kwargs) -> None:
        """Nessuna API key richiesta: autenticazione tramite il browser."""
        self.settings = settings
        self.expansion_percentage = expansion_percentage
        self.source_lang = source_lang or "English"
        if kwargs.get("jpeg_quality"):
            self.jpeg_quality = int(kwargs["jpeg_quality"])
        if kwargs.get("site_key"):
            self.site_key = kwargs["site_key"]

    def process_image(self, img: np.ndarray, blk_list: list[TextBlock]) -> list[TextBlock]:
        """Trascrive i blocchi della pagina via finestra Gemini.

        La finestra pywebview deve essere creata sul main thread: la chiamata
        viene quindi instradata con :func:`call_on_main_thread`.
        """
        if img is None or not blk_list:
            return blk_list

        try:
            from modules.ocr import browser_ocr
        except ImportError as exc:
            # cv2 (opencv-python) serve per il collage numerato: se il processo
            # e' stato avviato prima dell'installazione, non lo vede.
            logger.error(
                "[GVB OCR] dipendenza mancante: %s\n"
                "Riavvia l'app e verifica con: venv\\Scripts\\python.exe "
                "-m pip install -r requirements.txt", exc,
            )
            return blk_list

        source_lang = self._resolve_source_lang(blk_list)
        site_key = getattr(self, "site_key", None)

        def _work():
            return browser_ocr.run_transcription(
                img,
                blk_list,
                source_lang,
                site_key=site_key,
                expansion_percentage=self.expansion_percentage,
                jpeg_quality=self.jpeg_quality,
            )

        try:
            result = call_on_main_thread(_work, timeout_ms=15 * 60 * 1000)
        except Exception as exc:  # noqa: BLE001 - un errore di browser non deve
            # far esplodere l'intera pipeline OCR: si segnala e si lasciano i
            # blocchi invariati (come fa il legacy con stats['error']).
            logger.error("[GVB OCR] trascrizione fallita: %s", exc)
            return blk_list

        if result:
            blocks_sorted, stats, timings = result
            # run_transcription ha già scritto blk.text sui blocchi in blocks_sorted.
            # Poiché sort_blk_list restituisce le STESSE reference (nessuna copia),
            # blk_list contiene gli stessi oggetti: il testo è già presente.
            # Logghiamo per conferma e debug.
            logger.info(
                "[GVB OCR] blocchi=%s riempiti=%s mancanti=%s (%ss)",
                timings.get("n_blocks"),
                stats.get("filled"),
                len(stats.get("missing", [])),
                timings.get("gemini_s"),
            )
            # Verifica di sicurezza: se per qualche motivo i blocchi originali non hanno testo,
            # proviamo a mappare per identità (id(object)) anziché per indice.
            missing_in_original = sum(1 for blk in blk_list if not getattr(blk, "text", ""))
            if missing_in_original > 0 and blocks_sorted:
                # Crea mappa identità -> testo dai blocchi ordinati
                text_by_id = {id(blk): blk.text for blk in blocks_sorted if getattr(blk, "text", "")}
                for blk in blk_list:
                    if not getattr(blk, "text", "") and id(blk) in text_by_id:
                        blk.text = text_by_id[id(blk)]
        return blk_list

    def _resolve_source_lang(self, blk_list: list[TextBlock]) -> str:
        for blk in blk_list:
            lang = getattr(blk, "source_lang", "") or ""
            if lang and lang.lower() != "auto":
                return lang
        return self.source_lang
