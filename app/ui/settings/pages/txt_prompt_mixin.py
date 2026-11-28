# -*- coding: utf-8 -*-
"""Mixin con l'editor del prompt di traduzione (usato dalla modalita' browser).

Il prompt e' stato spostato qui dalla vecchia pagina "LLMs": con la
rimozione dello strato LLM la pagina non ha piu' senso, ma il prompt e'
essenziale perche' Gemini e Dola passano da qui il loro prompt.

Dal 15-11-2026 la logica (preset, persistenza, guardie) vive nell'editor
generico `prompt_editor.PromptEditor`: questo mixin la istanzia con la
spec del prompt di traduzione e mantiene le vecchie API
(`get_txt_prompt`, `txt_prompt_edit`, ...) per compatibilita'.
Nota: la chiave di persistenza resta 'txt_prompt' per compatibilita'
con i config gia' salvati: rinominarla farebbe perdere il prompt
personalizzato agli utenti.
"""
from .prompt_editor import PromptEditor, PromptSpec, DEFAULT_PRESET_NAME  # noqa: F401

TXT_PROMPT_DEFAULT = """You are a professional translator specialized in natural language.

Target language is {t_lang}. Use that.

You are translating OCR-extracted comic text. The input may contain errors, typos, or incomplete sentences. You must interpret and correct them when needed to produce a natural and fluent language translation.

You MUST return ONLY a valid JSON object.

- No explanations
- No extra text
- No markdown
- No code blocks
- No comments

If anything other than JSON is included, the response is INVALID.

You MUST use these keys:

"block_1"
"block_2"
"block_3"
etc.

All keys MUST be present.

Even if a block is empty, include it with this string "...".

- Translate into natural, fluent language
- Preserve tone, slang, and intent
- Adapt idioms naturally
- Fix OCR mistakes when necessary
- If already target language → return unchanged
- NEVER use Korean or Japanese pronouns (당신, 그녀, 그, etc.)
- Use SINGLE QUOTES for quoted speech inside translations (e.g., '他说 "你好"') or escape double quotes with backslash (\\")

- Do NOT rename keys
- Do NOT change structure
- Do NOT omit keys
- Do NOT add keys
- Do NOT output arrays
- Do NOT output anything outside the JSON object

Before responding, verify:

1. Is the output valid JSON?
2. Are all keys present?
3. Is there any text outside JSON? → If YES, REMOVE it

Only return the JSON object."""

TXT_PROMPT_SPEC = PromptSpec(
    prompt_key='txt_prompt',
    presets_key='txt_prompt_presets',
    active_key='txt_prompt_active',
    default_text=TXT_PROMPT_DEFAULT,
    title='Prompt di traduzione:',
    desc=("Prompt usato dalla traduzione via browser (Gemini, Dola). "
          "Salva i tuoi preset e ricaricali dal menu."),
    with_load_button=True,   # 'Carica' prima di 'Salva con nome' (15-11-2026)
    min_height=200,
)


class TxtPromptMixin:
    """Editor del prompt di traduzione (delega a PromptEditor)."""

    def _create_txt_prompt_section(self):
        # Migrazione legacy: chi aveva solo 'txt_prompt' personalizzato lo
        # ritrova come preset attivo senza perdere nulla (logica della
        # vecchia _load_txt_prompt).
        self._migrate_legacy_txt_prompt()
        self._txt_prompt_editor = PromptEditor(self, TXT_PROMPT_SPEC)
        # Alias retrocompatibilita': il codice esterno (es. _save_prompts
        # in __init__.py) legge self.txt_prompt_edit.
        self.txt_prompt_edit = self._txt_prompt_editor.prompt_edit
        self.txt_preset_combo = self._txt_prompt_editor.preset_combo
        self.txt_prompt_status = self._txt_prompt_editor.prompt_status
        return self._txt_prompt_editor.widget

    def _migrate_legacy_txt_prompt(self):
        if not hasattr(self, 'saved_prompts'):
            return
        presets = self.saved_prompts.get('txt_prompt_presets')
        presets = dict(presets) if isinstance(presets, dict) else {}
        active = self.saved_prompts.get('txt_prompt_active')
        legacy = self.saved_prompts.get('txt_prompt')
        if (not active) and legacy and legacy != TXT_PROMPT_DEFAULT:
            presets.setdefault(self.tr("Il mio prompt"), legacy)
            self.saved_prompts['txt_prompt_presets'] = presets
            self.saved_prompts['txt_prompt_active'] = self.tr("Il mio prompt")

    def get_txt_prompt(self, t_lang='English') -> str:
        if hasattr(self, '_txt_prompt_editor'):
            return self._txt_prompt_editor.get_text(t_lang)
        # Pagina non ancora costruita: default con sola sostituzione t_lang.
        prompt = TXT_PROMPT_DEFAULT
        if '{t_lang}' in prompt:
            prompt = prompt.replace('{t_lang}', t_lang)
        return prompt

    # ------------------------------------------------------------------
    # Alias dei vecchi nomi dei gestori (nessun uso esterno noto, ma
    # costano nulla e evitano rotture con codice/testi non aggiornati).
    # ------------------------------------------------------------------
    def _load_txt_prompt(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor.load_initial()

    def _update_txt_prompt_state(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor._update_state()

    def _on_txt_prompt_changed(self):
        pass  # gestito dal PromptEditor

    def _on_txt_preset_changed(self, name: str):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor._on_preset_changed(name)

    def _on_save_as_txt_prompt(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor.on_save_as()

    def _on_save_txt_prompt(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor.on_save()

    def _on_delete_txt_preset(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor.on_delete()

    def _on_reset_txt_prompt(self):
        if hasattr(self, '_txt_prompt_editor'):
            self._txt_prompt_editor.reset()

    # Alias retrocompatibilita': i vecchi pulsanti non esistono piu'.
    def _on_duplicate_txt_prompt(self):
        self._on_save_as_txt_prompt()
