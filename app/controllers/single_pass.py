"""Routing del flusso un-passaggio (OCR + traduzione in una sola chiamata).

Il motore di basso livello e' ``modules/ocr/browser_ocr.py``: questo modulo
contiene solo le decisioni (quando usarlo) e i piccoli helper di integrazione
con la pipeline di KomicTranslate3.

Invariante:
    OCR browser + traduttore browser con supporto immagini + blocchi vuoti
    => un-passaggio. Se i blocchi contengono gia' testo si fa solo la
    traduzione; se il traduttore non e' browser si fa OCR browser (collage)
    e traduzione separati.
"""
from __future__ import annotations

import logging
from typing import Iterable

from modules.browser_sites import get_site, is_browser_site, resolve_key, site_keys
from modules.ocr.processor import OCRProcessor

logger = logging.getLogger(__name__)

BROWSER_OCR_KEYS = {"Gemini browser", "gemini_browser_ocr"}


def is_browser_ocr_selected(settings_page) -> bool:
    """True se l'OCR selezionato e' quello via browser."""
    key = str(settings_page.get_tool_selection("ocr") or "").strip()
    return key in BROWSER_OCR_KEYS or is_browser_site(resolve_key(key))


def is_browser_translator_selected(settings_page) -> bool:
    """True se il traduttore selezionato e' un sito browser con immagini.

    Il dropdown puo' restituire la chiave persistita (``Gemini``) o
    l'etichetta mostrata (``Gemini browser``): vengono accettate entrambe.
    """
    key = str(settings_page.get_tool_selection("translator") or "").strip()
    site = get_site(key) or get_site(resolve_key(key))
    if site is None:
        lowered = key.lower()
        for candidate_key in site_keys(include_hidden=True):
            candidate = get_site(candidate_key)
            if candidate is not None and candidate.label.strip().lower() == lowered:
                site = candidate
                break
    return site is not None and bool(getattr(site, "supports_image", False))


def single_pass_pending(settings_page) -> bool:
    """L'OCR verra' fatto dalla stessa chiamata che traduce."""
    return is_browser_ocr_selected(settings_page) and is_browser_translator_selected(settings_page)


def use_single_pass(settings_page, blk_list: Iterable, translator_key: str) -> bool:
    """Vale solo se i blocchi sono tutti vuoti (nessun OCR precedente)."""
    if not single_pass_pending(settings_page):
        return False
    site = get_site(resolve_key(translator_key))
    if site is None or not getattr(site, "supports_image", False):
        return False
    blocks = list(blk_list or [])
    return bool(blocks) and all(
        not (getattr(blk, "text", "") or "").strip() for blk in blocks
    )


def run_single_pass(image, blk_list, source_lang: str, target_lang: str,
                    site_key: str, timeout_ms: int = 15 * 60 * 1000):
    """Esegue ``browser_ocr.run_single_pass`` sul main thread.

    Ritorna ``(blocks_sorted, stats, timings)``. La lista ordinata contiene
    le stesse reference dei blocchi passati, con ``text`` e ``translation``
    gia' compilati da ``apply_single_pass``.
    """
    from modules.ocr import browser_ocr
    from modules.utils.main_thread import call_on_main_thread

    def _work():
        return browser_ocr.run_single_pass(
            image, blk_list, source_lang, target_lang, site_key=site_key
        )

    return call_on_main_thread(_work, timeout_ms=timeout_ms)


def fallback_local_ocr_for_empty(main, image, blk_list, source_lang: str) -> int:
    """OCR locale di riserva sui soli blocchi vuoti.

    Usato nel percorso manuale quando l'un-passaggio non restituisce nulla:
    dopo aver riempito ``blk.text`` si puo' ripetere la sola traduzione.
    """
    empty = [blk for blk in (blk_list or [])
             if not (getattr(blk, "text", "") or "").strip()]
    if not empty or image is None:
        return 0

    ocr = OCRProcessor()
    try:
        ocr.initialize(main, source_lang)
        saved_key = getattr(ocr, "ocr_key", None)
        try:
            ocr.ocr_key = "Default"
            ocr.process(image, empty)
        finally:
            ocr.ocr_key = saved_key
    except Exception as exc:  # noqa: BLE001 - fallback best-effort
        logger.warning("Fallback OCR locale fallito: %s", exc)
        return 0

    filled = sum(1 for blk in empty if (getattr(blk, "text", "") or "").strip())
    logger.info("Fallback OCR locale: %s/%s blocchi riempiti", filled, len(empty))
    return filled

