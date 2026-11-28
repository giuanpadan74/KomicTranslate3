"""Mixin UI del tool GVB (Gemini in browser).

Porting della versione v2: pulsante verde GVB, selezione regione, PROMPT e
applicazione della patch. Apre Gemini con pywebview mantenendo la sessione di
login in una cartella persistente.
"""

from PySide6 import QtCore, QtWidgets

from app.controllers.region_gvb_controller import RegionGvbController
from app.ui.gvb_prompt_dialog import GvbPromptDialog
from app.ui.messages import Messages
from modules.gvb_prompt_store import load_gvb_prompt_text, save_gvb_prompt_text


class GeminiBrowserMixin:
    """Azioni GVB della barra laterale destra."""

    # --- browser semplice --------------------------------------------------
    def open_simple_gemini_browser(self, return_window=False, on_loaded=None, on_closed=None):
        """Apre pywebview su gemini.google.com senza automazione (come in v2)."""
        try:
            import os
            import tempfile
            import webview

            storage_path = os.path.join(tempfile.gettempdir(), 'komictranslate_gemini')
            os.makedirs(storage_path, exist_ok=True)

            window = webview.create_window(
                "Gemini Browser",
                "https://gemini.google.com/",
                width=1100,
                height=850,
                resizable=True,
            )
            self._active_gvb_window = window

            if on_loaded is not None:
                try:
                    window.events.loaded += on_loaded
                except Exception:
                    pass
            if on_closed is not None:
                try:
                    def _closed_dispatcher():
                        self._active_gvb_window = None
                        QtCore.QTimer.singleShot(0, on_closed)
                    window.events.closed += _closed_dispatcher
                except Exception:
                    pass

            webview.start(
                storage_path=storage_path,
                debug=False,
                private_mode=False,
                http_server=True,
                http_port=18766,
            )
            return window if return_window else None
        except Exception as e:
            print(f"[GVB Simple] Errore: {e}")
            QtCore.QTimer.singleShot(
                0,
                lambda: Messages.show_error(self, "Errore Browser", f"Impossibile aprire il browser: {e}"),
            )
            return None

    # --- regione -----------------------------------------------------------
    def _ensure_region_gvb_controller(self):
        controller = getattr(self, '_region_gvb_controller', None)
        if controller is None:
            controller = RegionGvbController(self)
            self._region_gvb_controller = controller
        return controller

    def start_region_gvb_selection(self):
        self._ensure_region_gvb_controller().start_selection()

    def apply_region_from_gvb_clipboard(self):
        self._ensure_region_gvb_controller().apply_region_from_clipboard()

    # --- prompt ------------------------------------------------------------
    def open_prompt_editor_dialog(self):
        current_text = load_gvb_prompt_text("")
        dialog = GvbPromptDialog(initial_text=current_text, parent=self)
        if dialog.exec() == QtWidgets.QDialog.Accepted:
            new_text = dialog.prompt_text()
            save_gvb_prompt_text(new_text)
            if new_text and new_text.strip():
                Messages.show_info(
                    self,
                    'Prompt salvato',
                    "Il prompt è stato salvato e verrà usato automaticamente insieme alla selezione dell'immagine.",
                    duration=4,
                )
            else:
                Messages.show_info(
                    self,
                    'Prompt rimosso',
                    'Il prompt è stato cancellato. Non verrà inviato alcun testo automatico a Gemini.',
                    duration=4,
                )

    def _gvb_error(self, exc: Exception) -> None:
        try:
            Messages.show_error_with_copy(
                None,
                self.tr("Gemini Browser"),
                self.tr("Errore nell'apertura del browser: {0}").format(exc),
                str(exc),
            )
        except Exception:
            QtWidgets.QMessageBox.critical(
                None, "Gemini Browser", f"Errore nell'apertura del browser: {exc}"
            )
