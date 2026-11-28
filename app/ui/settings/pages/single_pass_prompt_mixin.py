# -*- coding: utf-8 -*-
"""Mixin con l'editor del 'Prompt un-passaggio' (area OCR, Impostazioni > Strumenti).

Il prompt personalizzato viene letto a runtime da
modules/ocr/browser_ocr.py::_load_saved_single_pass_prompt (chiave
'single_pass_prompt' in config/prompts.json) e usato dal flusso
un-passaggio (OCR browser + traduttore browser: una sola chiamata).

ATTENZIONE: SINGLE_PASS_PROMPT_DEFAULT e' la controparte "utente" del
default in browser_ocr.py (senza il wrapper [KEYED_JSON], che l'automator
aggiunge da solo, e senza [IMAGE_PATH]). Se cambi il testo qui, allinealo
anche li' (e viceversa).
"""
from .prompt_editor import PromptEditor, PromptSpec

SINGLE_PASS_PROMPT_DEFAULT = """Compito: trascrivi e traduci i testi di una pagina di fumetto.
L'immagine contiene badge numerati (cerchi rossi con numero bianco) posizionati accanto ai testi da lavorare.
Per OGNI numero N visibile:
- "orig": trascrivi ESATTAMENTE il testo originale collegato al badge N, alla lettera, nella sua lingua originale: nessuna correzione, nessuna parafrasi, nessun commento. Le interruzioni di riga diventano uno spazio. Se il testo è illeggibile o il badge non ha testo: "".
- "transl": traduci quel testo in {target_lang}, con stile fumetto naturale, coerente col registro del personaggio e con la scena.
Rispondi SOLO con un oggetto JSON: {"block_1": {"orig": "...", "transl": "..."}, "block_2": {...}, ...} per TUTTI gli {n} badge, senza markdown e senza spiegazioni.
FORMATO: l'oggetto JSON su UNA SOLA RIGA, compatto, senza a capo e senza indentazione (l'output multi-riga rompe l'acquisizione)."""

SINGLE_PASS_PROMPT_SPEC = PromptSpec(
    prompt_key='single_pass_prompt',
    presets_key='single_pass_prompt_presets',
    active_key='single_pass_prompt_active',
    default_text=SINGLE_PASS_PROMPT_DEFAULT,
    title='Prompt un-passaggio:',
    desc=("Prompt del flusso un-passaggio (OCR browser + traduttore browser: "
          "una sola chiamata per pagina). Segnaposto: {n} = numero di badge, "
          "{target_lang} = lingua di destinazione; se assenti vengono "
          "aggiunti in coda automaticamente."),
    with_load_button=True,
    min_height=140,
)


class SinglePassPromptMixin:
    """Editor del prompt un-passaggio (delega a PromptEditor)."""

    def _create_single_pass_prompt_section(self):
        self._single_pass_prompt_editor = PromptEditor(self, SINGLE_PASS_PROMPT_SPEC)
        self.single_pass_prompt_edit = self._single_pass_prompt_editor.prompt_edit
        self.single_pass_preset_combo = self._single_pass_prompt_editor.preset_combo
        self.single_pass_prompt_status = self._single_pass_prompt_editor.prompt_status
        return self._single_pass_prompt_editor.widget

    def get_single_pass_prompt(self) -> str:
        """Prompt attivo persistito (o default). Sola lettura runtime."""
        if hasattr(self, '_single_pass_prompt_editor'):
            return self._single_pass_prompt_editor.get_text()
        return SINGLE_PASS_PROMPT_DEFAULT
