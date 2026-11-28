# -*- coding: utf-8 -*-
"""Editor di prompt riutilizzabile (Traduttore + Prompt di rileva OCR).

Un'unica implementazione al posto di due mixin gemelli: la vecchia logica
di TxtPromptMixin (preset nominati in config/prompts.json, guardia sulle
modifiche non salvate, Default di fabbrica non sovrascrivibile) e' qui
parametrizzata da PromptSpec. Ogni sezione dell' UI crea la propria
istanza di PromptEditor: nessun attributo condiviso sulla SettingsPageUI,
quindi due editor possono convivere senza collisioni di MRO.

Pulsanti (in quest'ordine, richiesta 15-11-2026):
    Carica | Salva con nome | Salva | Elimina

'Carica' ricarica nell'editor il preset attivo dal salvato, scartando le
modifiche non salvate (utile dopo che il file e' stato toccato a mano o
per annullare al volo).

Il vecchio controllo "ATTENZIONE: manca {t_lang}" e' stato rimosso: la
sostituzione del segnaposto avviene comunque a runtime (get_txt_prompt),
quindi il warning era solo un falso allarme.
"""
import os
import json

from PySide6 import QtWidgets

from ...dayu_widgets.label import MLabel
from ...dayu_widgets.text_edit import MTextEdit
from ...dayu_widgets.push_button import MPushButton
from ...dayu_widgets.message import MMessage

# Nome interno (stabile, non tradotto) del preset di fabbrica. Non e' un
# file a parte: e' la voce fissa del combo che restituisce default_text e
# non si puo' sovrascrivere/eliminare.
DEFAULT_PRESET_NAME = "Default"


def load_saved_prompts() -> dict:
    """Legge config/prompts.json: stato in memoria condiviso dagli editor."""
    path = os.path.normpath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "..", "..", "..", "..", "config", "prompts.json"))
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


class PromptSpec:
    """Parametri di un editor di prompt.

    prompt_key / presets_key / active_key: chiavi su config/prompts.json e
    su SettingsPageUI.saved_prompts (presets = dict nome->testo).
    """

    __slots__ = (
        'prompt_key', 'presets_key', 'active_key', 'default_text',
        'title', 'desc', 'with_load_button', 'min_height',
    )

    def __init__(self, prompt_key, presets_key, active_key, default_text,
                 title, desc, with_load_button=False, min_height=200):
        self.prompt_key = prompt_key
        self.presets_key = presets_key
        self.active_key = active_key
        self.default_text = default_text
        self.title = title
        self.desc = desc
        self.with_load_button = with_load_button
        self.min_height = min_height


class PromptEditor:
    """Un editor di prompt con preset (uno per sezione UI)."""

    def __init__(self, host, spec: PromptSpec):
        self.host = host          # SettingsPageUI (per .tr, .saved_prompts, dialoghi)
        self.spec = spec
        self._loading = False
        self._original = ''
        self._active_preset = DEFAULT_PRESET_NAME
        self.widget = self._build_ui()
        self.load_initial()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> QtWidgets.QWidget:
        spec = self.spec
        container = QtWidgets.QWidget()
        container_layout = QtWidgets.QVBoxLayout(container)
        container_layout.setContentsMargins(0, 10, 0, 10)

        title_label = MLabel(self.host.tr(spec.title))
        title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        container_layout.addWidget(title_label)

        desc_label = MLabel(self.host.tr(spec.desc))
        desc_label.setStyleSheet("color: gray; font-size: 11px;")
        desc_label.setWordWrap(True)
        container_layout.addWidget(desc_label)

        # --- Riga preset: combo per ricaricare + elimina ---
        preset_row = QtWidgets.QHBoxLayout()
        preset_label = MLabel(self.host.tr("Preset:"))
        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.setMinimumWidth(200)
        self.preset_combo.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.preset_combo.setToolTip(
            self.host.tr("Seleziona un preset salvato per caricarlo nell'editor."))
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)
        preset_row.addWidget(preset_label)
        preset_row.addWidget(self.preset_combo, 1)
        container_layout.addLayout(preset_row)

        self.prompt_edit = MTextEdit()
        self.prompt_edit.setMinimumHeight(spec.min_height)
        self.prompt_edit.textChanged.connect(self._on_text_changed)
        container_layout.addWidget(self.prompt_edit)

        # --- Riga stato: solo conteggio (il vecchio warning {t_lang} e'
        # stato rimosso: la sostituzione avviene comunque a runtime). ---
        self.prompt_status = MLabel("")
        self.prompt_status.setStyleSheet("color: gray; font-size: 11px;")
        self.prompt_status.setWordWrap(True)
        container_layout.addWidget(self.prompt_status)

        btn_layout = QtWidgets.QHBoxLayout()

        if spec.with_load_button:
            # "Carica" per primo, come richiesto (prima di Salva con nome).
            self.btn_load = MPushButton(self.host.tr("Carica"))
            self.btn_load.setToolTip(self.host.tr(
                "Ricarica dall'editor il preset attivo salvato, scartando le modifiche non salvate."))
            self.btn_load.clicked.connect(self.on_load)

        self.btn_save_as = MPushButton(self.host.tr("Salva con nome"))
        self.btn_save_as.setProperty("class", "default")
        self.btn_save_as.setToolTip(
            self.host.tr("Salva il testo corrente come nuovo preset con un nome a scelta."))
        self.btn_save_as.clicked.connect(self.on_save_as)

        self.btn_save = MPushButton(self.host.tr("Salva"))
        self.btn_save.setProperty("class", "primary")
        self.btn_save.setEnabled(False)
        self.btn_save.setToolTip(
            self.host.tr("Sovrascrivi il preset selezionato con il testo corrente."))
        self.btn_save.clicked.connect(self.on_save)

        self.btn_delete = MPushButton(self.host.tr("Elimina"))
        self.btn_delete.setProperty("class", "danger")
        self.btn_delete.setToolTip(
            self.host.tr("Elimina il preset selezionato (il Default di fabbrica non si puo' eliminare)."))
        self.btn_delete.clicked.connect(self.on_delete)

        if spec.with_load_button:
            btn_layout.addWidget(self.btn_load)
        btn_layout.addWidget(self.btn_save_as)
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()

        container_layout.addLayout(btn_layout)
        return container

    # ------------------------------------------------------------------
    # Persistenza
    # ------------------------------------------------------------------
    def _prompts_file(self) -> str:
        # pages/ -> settings -> ui -> app -> root : servono 4 livelli.
        return os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "..", "..", "config", "prompts.json"))

    def _get_presets(self) -> dict:
        if hasattr(self.host, 'saved_prompts'):
            presets = self.host.saved_prompts.get(self.spec.presets_key)
            if isinstance(presets, dict):
                return dict(presets)
        return {}

    def _get_active_preset_name(self) -> str:
        if hasattr(self.host, 'saved_prompts'):
            name = self.host.saved_prompts.get(self.spec.active_key)
            if isinstance(name, str) and name:
                return name
        return DEFAULT_PRESET_NAME

    def _preset_names_sorted(self) -> list:
        """Default sempre per primo, poi gli utenti in ordine alfabetico."""
        names = [n for n in self._get_presets() if n != DEFAULT_PRESET_NAME]
        return [DEFAULT_PRESET_NAME] + sorted(names, key=str.lower)

    def _save_all_to_config(self, active_name: str, active_text: str, presets: dict):
        # Aggiorna prima lo stato in memoria (la UI resta coerente anche se
        # il disco fallisce), poi prova a persistere su prompts.json.
        if hasattr(self.host, 'saved_prompts'):
            self.host.saved_prompts[self.spec.prompt_key] = active_text
            self.host.saved_prompts[self.spec.presets_key] = dict(presets)
            self.host.saved_prompts[self.spec.active_key] = active_name
        try:
            prompts_file = self._prompts_file()
            os.makedirs(os.path.dirname(prompts_file), exist_ok=True)
            existing_prompts = {}
            if os.path.exists(prompts_file):
                try:
                    with open(prompts_file, "r", encoding="utf-8") as f:
                        existing_prompts = json.load(f)
                except Exception:
                    existing_prompts = {}
            existing_prompts[self.spec.prompt_key] = active_text
            existing_prompts[self.spec.presets_key] = presets
            existing_prompts[self.spec.active_key] = active_name
            with open(prompts_file, "w", encoding="utf-8") as f:
                json.dump(existing_prompts, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Errore nel salvare il prompt: {str(e)}")

    def _refresh_preset_combo(self, select: str = None):
        combo = self.preset_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(self._preset_names_sorted())
        target = select or self._get_active_preset_name()
        idx = combo.findText(target)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    # ------------------------------------------------------------------
    # Caricamento
    # ------------------------------------------------------------------
    def load_initial(self):
        """Carica il preset attivo nell'editor."""
        active = self._get_active_preset_name()
        if active != DEFAULT_PRESET_NAME and active in self._get_presets():
            text = self._get_presets()[active]
        else:
            text = self.spec.default_text
            if active != DEFAULT_PRESET_NAME:
                # preset attivo orfano (file modificato a mano): ripiega
                self._save_all_to_config(DEFAULT_PRESET_NAME, text, self._get_presets())
                active = DEFAULT_PRESET_NAME

        self._loading = True
        try:
            self._refresh_preset_combo(select=active)
            self.prompt_edit.setPlainText(text)
            self._original = text
            self._active_preset = active
        finally:
            self._loading = False
        self._update_state()

    # ------------------------------------------------------------------
    # Stato UI (Salva abilitato, Elimina, status)
    # ------------------------------------------------------------------
    def _update_state(self):
        current = self.prompt_edit.toPlainText()
        dirty = current != self._original
        active = self._active_preset

        # Sul Default di fabbrica "Salva" e' disabilitato: il default non si
        # sovrascrive, bisogna usare "Salva con nome". Sugli altri preset
        # "Salva" sovrascrive solo se ci sono modifiche.
        if active == DEFAULT_PRESET_NAME:
            self.btn_save.setEnabled(False)
            self.btn_save.setToolTip(
                self.host.tr("Il preset Default non si puo' sovrascrivere: usa 'Salva con nome'."))
        else:
            self.btn_save.setEnabled(dirty and bool(current.strip()))
            self.btn_save.setToolTip(
                self.host.tr("Sovrascrivi il preset selezionato con il testo corrente."))

        self.btn_delete.setEnabled(active != DEFAULT_PRESET_NAME)
        self.prompt_status.setText(self.host.tr(f"{len(current)} caratteri"))

    def _on_text_changed(self):
        if self._loading:
            return
        self._update_state()

    # ------------------------------------------------------------------
    # Cambio preset con guardia modifiche non salvate
    # ------------------------------------------------------------------
    def _on_preset_changed(self, name: str):
        if self._loading or not name:
            return
        if name == self._active_preset:
            return
        current = self.prompt_edit.toPlainText()
        if current != self._original:
            box = QtWidgets.QMessageBox(self.host)
            box.setWindowTitle(self.host.tr("Modifiche non salvate"))
            box.setText(self.host.tr(f"Passare al preset '{name}' senza salvare?"))
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            btn_save = box.addButton(self.host.tr("Salva prima"),
                                     QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            btn_discard = box.addButton(self.host.tr("Scarta modifiche"),
                                        QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
            box.exec()
            clicked = box.clickedButton()
            if clicked == btn_save:
                if not self._save_current_over_active():
                    self._refresh_preset_combo(select=self._active_preset)
                    return
            elif clicked != btn_discard:
                self._refresh_preset_combo(select=self._active_preset)
                return

        presets = self._get_presets()
        text = presets.get(name, self.spec.default_text) if name != DEFAULT_PRESET_NAME else self.spec.default_text
        self._loading = True
        try:
            self._active_preset = name
            self.prompt_edit.setPlainText(text)
            self._original = text
            self._save_all_to_config(name, text, presets)
        finally:
            self._loading = False
        self._update_state()

    # ------------------------------------------------------------------
    # Azioni
    # ------------------------------------------------------------------
    def _save_current_over_active(self) -> bool:
        """Sovrascrive il preset attivo. Ritorna False se annullato."""
        active = self._active_preset
        if active == DEFAULT_PRESET_NAME:
            MMessage.info(
                self.host.tr("Il preset Default non si puo' sovrascrivere: usa 'Salva con nome'."),
                parent=self.host)
            return False
        current = self.prompt_edit.toPlainText().strip()
        if not current:
            MMessage.warning(self.host.tr("Il prompt non può essere vuoto!"), parent=self.host)
            return False
        presets = self._get_presets()
        presets[active] = self.prompt_edit.toPlainText()
        self._save_all_to_config(active, self.prompt_edit.toPlainText(), presets)
        self._original = self.prompt_edit.toPlainText()
        self._update_state()
        return True

    def on_save_as(self):
        current = self.prompt_edit.toPlainText()
        if not current.strip():
            MMessage.warning(self.host.tr("Il prompt non può essere vuoto!"), parent=self.host)
            return
        active = self._active_preset
        suggestion = "" if active == DEFAULT_PRESET_NAME else active
        name, ok = QtWidgets.QInputDialog.getText(
            self.host, self.host.tr("Salva con nome"),
            self.host.tr("Nome del preset:"),
            text=suggestion)
        if not ok:
            return
        name = name.strip()
        if not name:
            MMessage.warning(self.host.tr("Il nome non può essere vuoto!"), parent=self.host)
            return
        if name == DEFAULT_PRESET_NAME:
            MMessage.warning(
                self.host.tr("'Default' e' riservato al prompt di fabbrica: scegli un altro nome."),
                parent=self.host)
            return
        presets = self._get_presets()
        if name in presets and name != active:
            box = QtWidgets.QMessageBox(self.host)
            box.setWindowTitle(self.host.tr("Sovrascrivere?"))
            box.setText(self.host.tr(f"Il preset '{name}' esiste già. Sovrascriverlo?"))
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setStandardButtons(
                QtWidgets.QMessageBox.StandardButton.Yes |
                QtWidgets.QMessageBox.StandardButton.Cancel)
            if box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        presets[name] = current
        self._active_preset = name
        self._save_all_to_config(name, current, presets)
        self._original = current
        self._refresh_preset_combo(select=name)
        self._update_state()
        MMessage.success(self.host.tr(f"Preset '{name}' salvato!"), parent=self.host)

    def on_save(self):
        if self._active_preset == DEFAULT_PRESET_NAME:
            MMessage.info(
                self.host.tr("Il preset Default non si puo' sovrascrivere: usa 'Salva con nome'."),
                parent=self.host)
            return
        if self._save_current_over_active():
            MMessage.success(self.host.tr("Preset aggiornato!"), parent=self.host)

    def on_delete(self):
        active = self._active_preset
        if active == DEFAULT_PRESET_NAME:
            return
        box = QtWidgets.QMessageBox(self.host)
        box.setWindowTitle(self.host.tr("Elimina preset"))
        box.setText(self.host.tr(f"Eliminare il preset '{active}'?"))
        box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Yes |
            QtWidgets.QMessageBox.StandardButton.Cancel)
        if box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        presets = self._get_presets()
        presets.pop(active, None)
        self._active_preset = DEFAULT_PRESET_NAME
        self._save_all_to_config(
            DEFAULT_PRESET_NAME, self.spec.default_text, presets)
        self._loading = True
        try:
            self._refresh_preset_combo(select=DEFAULT_PRESET_NAME)
            self.prompt_edit.setPlainText(self.spec.default_text)
            self._original = self.spec.default_text
        finally:
            self._loading = False
        self._update_state()
        MMessage.success(self.host.tr(f"Preset '{active}' eliminato."), parent=self.host)

    def on_load(self):
        """'Carica': ricarica il preset attivo dal salvato.

        Scarta le modifiche non salvate (dopo conferma se dirty): e' il
        modo rapido di riportare l'editor al testo persistito.
        """
        current = self.prompt_edit.toPlainText()
        if current != self._original:
            box = QtWidgets.QMessageBox(self.host)
            box.setWindowTitle(self.host.tr("Modifiche non salvate"))
            box.setText(self.host.tr(
                "Ricaricare il prompt salvato scarterà le modifiche non salvate. Continuare?"))
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setStandardButtons(
                QtWidgets.QMessageBox.StandardButton.Yes |
                QtWidgets.QMessageBox.StandardButton.Cancel)
            if box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self._loading = True
        try:
            active = self._get_active_preset_name()
            if active != DEFAULT_PRESET_NAME and active in self._get_presets():
                text = self._get_presets()[active]
            else:
                text = self.spec.default_text
            self._refresh_preset_combo(select=active)
            self.prompt_edit.setPlainText(text)
            self._original = text
            self._active_preset = active
        finally:
            self._loading = False
        self._update_state()

    def reset(self):
        """Torna al Default di fabbrica (usato dai vecchi alias)."""
        self._loading = True
        try:
            self._active_preset = DEFAULT_PRESET_NAME
            self._refresh_preset_combo(select=DEFAULT_PRESET_NAME)
            self.prompt_edit.setPlainText(self.spec.default_text)
            self._original = self.spec.default_text
            self._save_all_to_config(
                DEFAULT_PRESET_NAME, self.spec.default_text, self._get_presets())
        finally:
            self._loading = False
        self._update_state()

    # ------------------------------------------------------------------
    # Lettura runtime
    # ------------------------------------------------------------------
    def get_text(self, t_lang: str = None) -> str:
        """Testo del preset attivo (persistito), default in assenza.

        Con t_lang sostituisce literalmente {t_lang} (niente str.format:
        i prompt contengono spesso '{...}' di esempio).
        """
        presets = self._get_presets()
        active = self._get_active_preset_name()
        if active != DEFAULT_PRESET_NAME and active in presets:
            text = presets[active]
        else:
            text = self.spec.default_text
        if t_lang is not None and '{t_lang}' in text:
            text = text.replace('{t_lang}', t_lang)
        return text
