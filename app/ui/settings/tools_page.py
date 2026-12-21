from PySide6 import QtWidgets, QtCore
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl

from ..dayu_widgets.label import MLabel
from ..dayu_widgets.check_box import MCheckBox
from ..dayu_widgets.combo_box import MComboBox
from ..dayu_widgets.spin_box import MSpinBox
from ..dayu_widgets.text_edit import MTextEdit
from ..dayu_widgets.push_button import MPushButton
from ..dayu_widgets.message import MMessage

# from modules.utils.model_manager import model_manager  # non presente in V3
# from modules.utils.translator_utils import refresh_model_map  # non presente in V3
from .pages.prompt_editor import PromptEditor, PromptSpec, DEFAULT_PRESET_NAME
from .utils import create_title_and_combo, set_combo_box_width
from modules.utils.device import is_gpu_available


# ---------------------------------------------------------------
# Prompt specifications (mirror legacy mixins)
# ---------------------------------------------------------------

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
- Use SINGLE QUOTES for quoted speech inside translations (e.g., 'said "你好"') or escape double quotes with backslash (\\")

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
    with_load_button=True,
    min_height=200,
)


# Detector prompt spec (generic placeholder — key 'detector_prompt')
DETECTOR_PROMPT_DEFAULT = """Detection task: identify text regions in the comic panel.
Return bounding boxes and confidence scores for each detected text area.
Format: JSON array of objects with x, y, width, height, confidence."""

DETECTOR_PROMPT_SPEC = PromptSpec(
    prompt_key='detector_prompt',
    presets_key='detector_prompt_presets',
    active_key='detector_prompt_active',
    default_text=DETECTOR_PROMPT_DEFAULT,
    title='Prompt di rilevamento:',
    desc=("Prompt usato dal rilevatore di testo (detection). "
          "Il segnaposto {n} viene sostituito col numero di regioni."),
    with_load_button=True,
    min_height=140,
)


# ---------------------------------------------------------------
class ToolsPage(QtWidgets.QWidget):
    
    def __init__(
        self,
        translators: list[str],
        ocr_engines: list[str],
        detectors: list[str],
        inpainters: list[str],
        inpaint_strategy: list[str],
        parent=None
    ):
        super().__init__(parent)
        self.translators = translators
        self.ocr_engines = ocr_engines
        self.detectors = detectors
        self.inpainters = inpainters
        self.inpaint_strategy = inpaint_strategy

        layout = QtWidgets.QVBoxLayout(self)

        # --- Riconoscimento testo (Text Recognition / OCR) ---
        ocr_widget, self.ocr_combo = create_title_and_combo(self.tr("Text Recognition"), self.ocr_engines, h4=True)
        set_combo_box_width(self.ocr_combo, self.ocr_engines)
        # Prompt riconoscimento (OCR): "Prompt di rileva" -> OcrPromptMixin
        self.ocr_prompt_widget = self._create_ocr_prompt_section()
        ocr_widget.layout().addWidget(self.ocr_prompt_widget)
        # Prompt un-passaggio (single pass): "Prompt un-passaggio" -> SinglePassPromptMixin
        self.single_pass_prompt_widget = self._create_single_pass_prompt_section()
        ocr_widget.layout().addWidget(self.single_pass_prompt_widget)
        ocr_section = self._create_section_container(self.tr("Text Recognition"), ocr_widget)

        # --- Rilevatore di testo (Text Detector) ---
        detector_widget, self.detector_combo = create_title_and_combo(self.tr("Text Detector"), self.detectors, h4=True)
        set_combo_box_width(self.detector_combo, self.detectors)
        # Prompt rilevatore (detector): "Prompt di rilevamento"
        detector_widget.layout().addWidget(self._create_detector_prompt_section())
        detector_section = self._create_section_container(self.tr("Text Detector"), detector_widget)

        # --- Traduttore (Translator) ---
        translator_widget, self.translator_combo = create_title_and_combo(self.tr("Translator"), self.translators, h4=True)
        set_combo_box_width(self.translator_combo, self.translators)
        # Prompt traduzione (TXT): "Prompt di traduzione" -> TxtPromptMixin
        translator_widget_layout = translator_widget.layout()
        self.txt_prompt_widget = self._create_txt_prompt_section()
        translator_widget_layout.addWidget(self.txt_prompt_widget)
        translator_section = self._create_section_container(self.tr("Traduttore"), translator_widget)

        # --- Inpainting ---
        inpainting_label = MLabel(self.tr("Image Cleaning")).h4()
        inpainter_widget, self.inpainter_combo = create_title_and_combo(self.tr("Inpainter"), self.inpainters, h4=False)
        set_combo_box_width(self.inpainter_combo, self.inpainters)
        self.inpainter_combo.setCurrentText(self.tr("AOT"))
        self.inpainter_combo.currentTextChanged.connect(self._on_inpainter_changed)

        inpaint_strategy_widget, self.inpaint_strategy_combo = create_title_and_combo(self.tr("HD Strategy"), self.inpaint_strategy, h4=False)
        set_combo_box_width(self.inpaint_strategy_combo, self.inpaint_strategy)
        self.inpaint_strategy_combo.setCurrentText(self.tr("Resize"))

        # HD Strategy detail widgets
        self.hd_strategy_widgets = QtWidgets.QWidget()
        self.hd_strategy_layout = QtWidgets.QVBoxLayout(self.hd_strategy_widgets)

        # Resize panel
        self.resize_widget = QtWidgets.QWidget()
        about_resize_layout = QtWidgets.QVBoxLayout(self.resize_widget)
        resize_layout = QtWidgets.QHBoxLayout()
        resize_label = MLabel(self.tr("Resize Limit:"))
        about_resize_label = MLabel(self.tr("Resize the longer side of the image to a specific size,\nthen do inpainting on the resized image."))
        self.resize_spinbox = MSpinBox().small()
        self.resize_spinbox.setFixedWidth(70)
        self.resize_spinbox.setMaximum(3000)
        self.resize_spinbox.setValue(960)

        resize_layout.addWidget(resize_label)
        resize_layout.addWidget(self.resize_spinbox)
        resize_layout.addStretch()

        about_resize_layout.addWidget(about_resize_label)
        about_resize_layout.addLayout(resize_layout)
        about_resize_layout.addStretch()

        # Crop panel
        self.crop_widget = QtWidgets.QWidget()
        crop_layout = QtWidgets.QVBoxLayout(self.crop_widget)
        crop_layout.setContentsMargins(5, 5, 5, 5)

        about_crop_label = MLabel(self.tr("Crop masking area from the original image to do inpainting."))

        crop_margin_layout = QtWidgets.QHBoxLayout()
        crop_margin_label = MLabel(self.tr("Crop Margin:"))
        self.crop_margin_spinbox = MSpinBox()
        self.crop_margin_spinbox.setRange(0, 512)
        self.crop_margin_spinbox.setValue(64)
        crop_margin_layout.addWidget(crop_margin_label)
        crop_margin_layout.addWidget(self.crop_margin_spinbox)
        crop_margin_layout.addStretch()

        crop_trigger_layout = QtWidgets.QHBoxLayout()
        crop_trigger_label = MLabel(self.tr("Crop Trigger Size:"))
        self.crop_trigger_spinbox = MSpinBox()
        self.crop_trigger_spinbox.setRange(256, 4096)
        self.crop_trigger_spinbox.setValue(1024)
        crop_trigger_layout.addWidget(crop_trigger_label)
        crop_trigger_layout.addWidget(self.crop_trigger_spinbox)
        crop_trigger_layout.addStretch()

        crop_layout.addWidget(about_crop_label)
        crop_layout.addLayout(crop_margin_layout)
        crop_layout.addLayout(crop_trigger_layout)

        self.hd_strategy_layout.addWidget(self.resize_widget)
        self.hd_strategy_layout.addWidget(self.crop_widget)

        self.resize_widget.show()
        self.crop_widget.hide()
        self.inpaint_strategy_combo.currentIndexChanged.connect(self._update_hd_strategy_widgets)

        self.use_gpu_checkbox = MCheckBox(self.tr("Use GPU"))
        if not is_gpu_available():
            self.use_gpu_checkbox.setVisible(False)

        layout.addWidget(detector_widget)
        layout.addSpacing(10)
        layout.addWidget(ocr_widget)
        layout.addSpacing(10)
        layout.addWidget(translator_widget)
        layout.addSpacing(10)
        layout.addWidget(inpainting_label)
        layout.addWidget(inpainter_widget)
        layout.addWidget(inpaint_strategy_widget)
        layout.addWidget(self.hd_strategy_widgets)
        layout.addSpacing(10)
        layout.addWidget(self.use_gpu_checkbox)
        layout.addStretch(1)

        # Collegamenti per show/hide dinamico dei prompt
        self.ocr_combo.currentTextChanged.connect(self._update_prompt_visibility)
        self.translator_combo.currentTextChanged.connect(self._update_prompt_visibility)

        # Stato iniziale
        self._update_prompt_visibility()

        self._update_hd_strategy_widgets(self.inpaint_strategy_combo.currentIndex())

    def _update_hd_strategy_widgets(self, index: int):
        strategy = self.inpaint_strategy_combo.itemText(index)
        self.resize_widget.setVisible(strategy == self.tr("Resize"))
        self.crop_widget.setVisible(strategy == self.tr("Crop"))
        if strategy == self.tr("Original"):
            self.hd_strategy_widgets.setFixedHeight(0)
        else:
            self.hd_strategy_widgets.setFixedHeight(self.hd_strategy_widgets.sizeHint().height())

    def _on_inpainter_changed(self, text: str):
        if text == "Fast Clean":
            MMessage.warning(
                text=self.tr(
                    "Fast Clean non usa reti neurali: è veloce, ma può lasciare macchie "
                    "su sfondi complessi o dettagliati. Usa LaMa o AOT per risultati migliori."
                ),
                parent=self,
                duration=6,
                closable=True,
            )

    def _create_section_container(self, title: str, widget: QtWidgets.QWidget) -> QtWidgets.QGroupBox:
        container = QtWidgets.QGroupBox(title)
        container.setStyleSheet("""
            QGroupBox {
                border: 1px solid #3a3a3a;
                border-radius: 8px;
                margin-top: 15px;
                padding: 15px;
                background-color: #252525;
                font-weight: bold;
                color: #e0e0e0;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
        """)
        layout = QtWidgets.QVBoxLayout(container)
        layout.setContentsMargins(5, 15, 5, 5)
        layout.setSpacing(10)
        layout.addWidget(widget)
        return container

    # --- Prompt sections ---

    def _create_ocr_prompt_section(self):
        self._ocr_prompt_editor = PromptEditor(self, OCR_PROMPT_SPEC)
        self.ocr_prompt_edit = self._ocr_prompt_editor.prompt_edit
        self.ocr_preset_combo = self._ocr_prompt_editor.preset_combo
        self.ocr_prompt_status = self._ocr_prompt_editor.prompt_status
        return self._ocr_prompt_editor.widget

    def _create_single_pass_prompt_section(self):
        self._single_pass_prompt_editor = PromptEditor(self, SINGLE_PASS_PROMPT_SPEC)
        self.single_pass_prompt_edit = self._single_pass_prompt_editor.prompt_edit
        self.single_pass_preset_combo = self._single_pass_prompt_editor.preset_combo
        self.single_pass_prompt_status = self._single_pass_prompt_editor.prompt_status
        return self._single_pass_prompt_editor.widget

    def _create_detector_prompt_section(self):
        self._detector_prompt_editor = PromptEditor(self, DETECTOR_PROMPT_SPEC)
        self.detector_prompt_edit = self._detector_prompt_editor.prompt_edit
        self.detector_preset_combo = self._detector_prompt_editor.preset_combo
        self.detector_prompt_status = self._detector_prompt_editor.prompt_status
        return self._detector_prompt_editor.widget

    def _create_txt_prompt_section(self):
        self._txt_prompt_editor = PromptEditor(self, TXT_PROMPT_SPEC)
        self.txt_prompt_edit = self._txt_prompt_editor.prompt_edit
        self.txt_preset_combo = self._txt_prompt_editor.preset_combo
        self.txt_prompt_status = self._txt_prompt_editor.prompt_status
        return self._txt_prompt_editor.widget

    def _update_prompt_visibility(self):
        """Mostra/nasconde le sezioni prompt in base ai dropdown selezionati."""
        pass

    # --- Runtime getters ---

    def get_ocr_prompt(self) -> str:
        if hasattr(self, '_ocr_prompt_editor'):
            return self._ocr_prompt_editor.get_text()
        return OCR_PROMPT_DEFAULT

    def get_single_pass_prompt(self) -> str:
        if hasattr(self, '_single_pass_prompt_editor'):
            return self._single_pass_prompt_editor.get_text()
        return SINGLE_PASS_PROMPT_DEFAULT

    def get_txt_prompt(self, t_lang='English') -> str:
        if hasattr(self, '_txt_prompt_editor'):
            return self._txt_prompt_editor.get_text(t_lang)
        return TXT_PROMPT_DEFAULT
