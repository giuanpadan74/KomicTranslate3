"""Traduzione via Gemini Browser (finestra pywebview su gemini.google.com).

Alternativa gratuita ai motori LLM/API: usa la stessa finestra di
``modules.gemini_automator`` dell'OCR browser, senza chiavi API.

Porting da KomicTranslate: pipeline._translate_with_browser_automator +
modules/ocr/browser_ocr.py
"""

import logging

import numpy as np

from .base import LLMTranslation
from ..utils.textblock import TextBlock, sort_blk_list
from ..utils.main_thread import call_on_main_thread

logger = logging.getLogger(__name__)


def _build_prompt(target_lang: str, settings=None) -> str:
    """Prompt di traduzione: usa quello salvato in Impostazioni > Traduttore.

    Il testo dell'utente e' la system instruction; il wrapper [KEYED_JSON]
    e il formato block_N sono aggiunti dal trasporto, cosi' l'automator sa
    come estrarre le traduzioni. Se le impostazioni non sono raggiungibili
    si ripiega sul default dell'editor.
    """
    custom = ""
    try:
        getter = getattr(settings, "get_txt_prompt", None) if settings is not None else None
        if callable(getter):
            custom = getter(target_lang)
    except Exception as exc:  # noqa: BLE001 - il prompt e' best-effort
        logger.warning("Prompt di traduzione personalizzato non leggibile: %s", exc)

    if not isinstance(custom, str) or not custom.strip():
        from app.ui.settings.tools_page import TXT_PROMPT_DEFAULT
        custom = TXT_PROMPT_DEFAULT.replace("{t_lang}", target_lang)

    text = custom.strip()
    if "[KEYED_JSON]" not in text:
        text = "[KEYED_JSON]\n" + text
    text += (
        "\n\nFormato obbligatorio: rispondi SOLO con un oggetto JSON con una "
        'chiave per ogni blocco numerato: {"block_1": "traduzione...", '
        '"block_2": "traduzione...", ...}. Nessun markdown, nessuna spiegazione.'
    )
    return text


class GeminiBrowserTranslation(LLMTranslation):
    """Translation engine driven by the Gemini browser window."""

    MODEL_KEY = "Gemini browser"

    def __init__(self):
        self.settings = None
        self.source_lang = "English"
        self.target_lang = "Italian"
        self.expansion_percentage = 5
        self.jpeg_quality = 85

    def initialize(self, settings, source_lang: str, target_lang: str,
                   translator_key: str = MODEL_KEY, **kwargs) -> None:
        """Nessuna API key richiesta: autenticazione tramite il browser."""
        self.settings = settings
        self.source_lang = source_lang or "English"
        self.target_lang = target_lang or "Italian"
        self.expansion_percentage = int(kwargs.get("expansion_percentage", 5))
        self.jpeg_quality = int(kwargs.get("jpeg_quality", 85))
        self.site_key = kwargs.get("site_key")

    def translate(self, blk_list: list[TextBlock], image: np.ndarray = None,
                  extra_context: str = "") -> list[TextBlock]:
        translatable = [b for b in blk_list if (getattr(b, "text", "") or "").strip()]
        if not translatable:
            logger.warning("[GVB Translation] nessun blocco traducibile")
            return blk_list

        blocks_sorted = sort_blk_list(translatable, right_to_left=False)
        n = len(blocks_sorted)

        # Debug: verifica identità oggetti
        logger.debug("[GVB Translation] blk_list IDs: %s", [id(b) for b in blk_list])
        logger.debug("[GVB Translation] blocks_sorted IDs: %s", [id(b) for b in blocks_sorted])

        # Immagine numerata come contesto (facoltativa, come nel single-pass).
        upload_path = None
        if image is not None:
            upload_path = self._prepare_numbered_image(image, blocks_sorted)

        full_text = self._build_full_text(blocks_sorted, upload_path, extra_context)

        def _work():
            from modules.gemini_automator import create_gemini_automator
            automator = create_gemini_automator(getattr(self, "site_key", None))
            return automator.translate_blocks(
                [{"id": f"block_{i + 1}", "text": ""} for i in range(n)],
                full_text=full_text,
                expected_count=n,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
                cleanup_image=True,
            )

        try:
            result = call_on_main_thread(_work, timeout_ms=15 * 60 * 1000)
        except Exception as exc:  # noqa: BLE001 - errore di browser non blocca
            logger.error("[GVB Translation] traduzione fallita: %s", exc)
            return blk_list

        # Debug: log risultato grezzo
        logger.debug("[GVB Translation] result keys: %s", list(result.keys()) if result else "None")
        logger.debug("[GVB Translation] result sample: %s", {k: str(v)[:40] for k, v in (result or {}).items()})

        # ---- IMPORT JSON NEL PROGRAMMA (come da KomicTranslate originale) ----
        # L'originale acquisisce il JSON generato, lo converte in stringa,
        # normalizza le chiavi e lo importa nei blocchi via set_texts_from_json.
        # Questa e' l'operazione che mancava: il JSON veniva creato ma mai
        # importato nelle caselle di traduzione.
        import json as _json
        from ..utils.translator_utils import (
            set_texts_from_json,
            normalize_json_keys_to_zero_based,
        )

        if isinstance(result, dict) and result:
            # dict -> stringa JSON (come fa _run_browser_automation_sync)
            json_string = _json.dumps(result, ensure_ascii=False)
            # normalizza block_1 -> block_0
            normalized = normalize_json_keys_to_zero_based(json_string)
            # IMPORTA nei blocchi ordinati (scrive blk.translation).
            # IMPORTANTE: i keys block_N del JSON si riferiscono all'ordine
            # di blocks_sorted usato per costruire il prompt, NON all'ordine
            # originale di blk_list. Applicare a blocks_sorted (stesse
            # referenze oggetto) come fa l'originale KomicTranslate.
            set_texts_from_json(blocks_sorted, normalized)
            logger.info("[GVB Translation] JSON importato: %s chiavi normalize -> %s",
                        len(result), normalized[:80])
        else:
            # Fallback: applicazione diretta se risultato non e' un dict valido
            applied = self._apply_result(blocks_sorted, result or {})
            logger.info("[GVB Translation] fallback _apply_result: %s", applied)

        # Verifica scrittura (controlla sia blocks_sorted che blk_list:
        # condividono le stesse referenze, quindi devono essere entrambi pieni)
        written = sum(1 for b in blocks_sorted if getattr(b, 'translation', ''))
        logger.info("[GVB Translation] blocchi=%s tradotti=%s", n, written)
        return blk_list

    # ------------------------------------------------------------------
    def _prepare_numbered_image(self, image: np.ndarray, blocks_sorted) -> str:
        """Crea il JPEG con i balloon numerati e ne restituisce il percorso."""
        try:
            from modules.ocr import browser_ocr
            numbered = browser_ocr.build_numbered_page(image, blocks_sorted)
            return browser_ocr.save_jpeg_for_upload(numbered, quality=self.jpeg_quality)
        except Exception as exc:  # noqa: BLE001 - il contesto immagine è opzionale
            logger.warning("[GVB Translation] contesto immagine non disponibile: %s", exc)
            return None

    def _build_full_text(self, blocks_sorted, upload_path, extra_context) -> str:
        lines = [f"block_{i + 1}: {(getattr(b, 'text', '') or '').strip()}"
                 for i, b in enumerate(blocks_sorted)]

        if upload_path:
            lines.append("[IMAGE_PATH]")
            lines.append(upload_path)
            lines.append("[/IMAGE_PATH]")

        parts = "\n".join(lines)
        parts += "\n\n" + "=" * 50 + "\n"
        parts += "TRANSLATION PROMPT (System Instruction):\n"
        parts += "=" * 50 + "\n\n"
        parts += _build_prompt(self.target_lang, self.settings)
        if extra_context:
            parts += f"\n\nContext: {extra_context}"
        return parts

    @staticmethod
    def _apply_result(blocks_sorted, result: dict) -> int:
        """Scrive le traduzioni ricevute (block_N, 1-based) sui blocchi."""
        applied = 0
        for key, value in result.items():
            try:
                idx = int(str(key).replace("block_", "").strip()) - 1
            except (ValueError, AttributeError):
                continue
            if 0 <= idx < len(blocks_sorted) and value:
                blocks_sorted[idx].translation = str(value).strip()
                applied += 1
        return applied
