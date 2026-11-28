# -*- coding: utf-8 -*-
"""Mixin con l'editor del 'Prompt di rileva' (area OCR, Impostazioni > Strumenti).

Il prompt personalizzato viene letto a runtime da
modules/ocr/browser_ocr.py::_load_saved_ocr_prompt (chiave 'ocr_prompt' in
config/prompts.json) e usato dalla trascrizione via browser Gemini.

ATTENZIONE: OCR_PROMPT_DEFAULT e' la controparte "utente" del default in
browser_ocr.py (senza il wrapper [KEYED_JSON], che l'automator aggiunge da
solo). Se cambi il testo qui, allinealo anche li' (e viceversa).
"""
from .prompt_editor import PromptEditor, PromptSpec

OCR_PROMPT_DEFAULT = """OCR task. L'immagine è un collage di ritagli di un fumetto, ognuno con un'etichetta numerata rossa.
Trascrivi ESATTAMENTE il testo di ogni blocco numerato.
Regole:
- Trascrivi il testo ORIGINALE alla lettera, nella sua lingua: NESSUNA traduzione, nessuna correzione, nessuna parafrasi.
- Conserva maiuscole/minuscole, accenti, punteggiatura, numeri, simboli. Le interruzioni di riga diventano uno spazio.
- Non inventare testo illeggibile: se un blocco è vuoto o illeggibile scrivi "".
- Rispondi SOLO con un oggetto JSON: {"block_1": "...", "block_2": "...", ...} per tutti gli {n} blocchi, senza markdown e senza spiegazioni."""

OCR_PROMPT_SPEC = PromptSpec(
    prompt_key='ocr_prompt',
    presets_key='ocr_prompt_presets',
    active_key='ocr_prompt_active',
    default_text=OCR_PROMPT_DEFAULT,
    title='Prompt di rileva:',
    desc=("Prompt usato dall'OCR via browser Gemini (modalità trascrizione). "
          "Il segnaposto {n} viene sostituito col numero di blocchi; se "
          "assente, il numero viene aggiunto in coda automaticamente."),
    with_load_button=True,
    min_height=140,
)


class OcrPromptMixin:
    """Editor del prompt di rileva (delega a PromptEditor)."""

    def _create_ocr_prompt_section(self):
        self._ocr_prompt_editor = PromptEditor(self, OCR_PROMPT_SPEC)
        self.ocr_prompt_edit = self._ocr_prompt_editor.prompt_edit
        self.ocr_preset_combo = self._ocr_prompt_editor.preset_combo
        self.ocr_prompt_status = self._ocr_prompt_editor.prompt_status
        return self._ocr_prompt_editor.widget

    def get_ocr_prompt(self) -> str:
        """Prompt attivo persistito (o default). Sola lettura runtime."""
        if hasattr(self, '_ocr_prompt_editor'):
            return self._ocr_prompt_editor.get_text()
        return OCR_PROMPT_DEFAULT
