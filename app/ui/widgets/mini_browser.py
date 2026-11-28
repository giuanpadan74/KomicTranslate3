"""Gemini Browser integrato (QtWebEngine) per KomicTranslate3.

Finestra/browser con gemini.google.com, usata sia come semplice navigazione
(manuale) sia come sessione sottostante per ``gemini_browser_pipeline``.

Nota: QtWebEngine inizializza il processo Chromium alla prima creazione di un
``QWebEngineView``; le flag vanno quindi settate prima di quel momento.
"""

import os
import sys
import logging

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QUrl

logger = logging.getLogger(__name__)

GEMINI_URL = "https://gemini.google.com/app?hl=it"

# Disabilita WebAuthn/Passkey: su Windows il prompt di Windows Hello puo'
# bloccare l'automazione e il focus della finestra.
WEBENGINE_FLAGS = (
    "--disable-features=WebAuthentication,WebAuth,WebAuthn,"
    "PasswordGeneration,Translate --no-first-run"
)


def ensure_webengine_flags() -> None:
    """Applica le flag Chromium a QTWEBENGINE_CHROMIUM_FLAGS (idempotente)."""
    if sys.platform == "win32":
        os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.fonts.warning=false")
    current = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "WebAuthentication" in current:
        return
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
        f"{current} {WEBENGINE_FLAGS}".strip() if current else WEBENGINE_FLAGS
    )


def _btn_style() -> str:
    return """
        QPushButton {
            background-color: #444;
            color: white;
            border: none;
            border-radius: 3px;
            padding: 2px;
        }
        QPushButton:hover { background-color: #666; }
        QPushButton:pressed { background-color: #333; }
        QPushButton:disabled { background-color: #2a2a2a; color: #555; }
    """


class MiniBrowser(QtWidgets.QWidget):
    """Browser minimale con toolbar di navigazione."""

    def __init__(self, parent=None, url: str = GEMINI_URL):
        ensure_webengine_flags()
        super().__init__(parent)

        self.is_expanded = False
        self._original_parent = None
        self._original_layout = None
        self._original_index = -1

        self.setMinimumHeight(200)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # --- Toolbar ---
        toolbar = QtWidgets.QHBoxLayout()
        toolbar.setContentsMargins(5, 5, 5, 5)
        toolbar.setSpacing(5)
        style = _btn_style()

        self.btn_back = self._make_btn("◀", "Indietro", style, self.webview_back)
        self.btn_forward = self._make_btn("▶", "Avanti", style, self.webview_forward)
        self.btn_refresh = self._make_btn("↻", "Aggiorna", style, self.webview_reload)
        self.btn_expand = self._make_btn("⛶", "Schermo intero", style, self.toggle_expand)
        self.btn_external = self._make_btn("↗", "Apri nel browser predefinito", style, self.open_external)

        toolbar.addWidget(self.btn_back)
        toolbar.addWidget(self.btn_forward)
        toolbar.addWidget(self.btn_refresh)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_external)
        toolbar.addWidget(self.btn_expand)

        toolbar_widget = QtWidgets.QWidget()
        toolbar_widget.setStyleSheet(
            "background-color: #222; border-top-left-radius: 8px; border-top-right-radius: 8px;"
        )
        toolbar_widget.setLayout(toolbar)
        layout.addWidget(toolbar_widget)

        # --- WebEngine view ---
        from PySide6 import QtWebEngineWidgets

        self.webview = QtWebEngineWidgets.QWebEngineView()
        self.webview.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        settings = self.webview.settings()
        settings.setAttribute(settings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(settings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(settings.WebAttribute.JavascriptCanAccessClipboard, True)
        settings.setAttribute(settings.WebAttribute.Accelerated2dCanvasEnabled, True)
        settings.setAttribute(settings.WebAttribute.WebGLEnabled, True)
        settings.setAttribute(settings.WebAttribute.ScrollAnimatorEnabled, True)

        # User Agent Linux: evita i prompt Passkey/Windows Hello di Windows.
        profile = self.webview.page().profile()
        profile.setHttpUserAgent(
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        self.webview.setUrl(QUrl(url))
        self.webview.setStyleSheet("background-color: white;")
        layout.addWidget(self.webview)

        # --- Overlay di caricamento ---
        self.loading_label = QtWidgets.QLabel(self)
        self.loading_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.loading_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 150); color: white; font-weight: bold;"
            " border-radius: 4px; padding: 8px;"
        )
        self.loading_label.setText(self.tr("Caricamento..."))
        self.loading_label.hide()

        self.webview.loadStarted.connect(self._on_load_started)
        self.webview.loadFinished.connect(self._on_load_finished)
        self.webview.urlChanged.connect(lambda *_: self.update_buttons())

        self.update_buttons()

        self.setStyleSheet("MiniBrowser { border: 1px solid #444; border-radius: 8px; }")

        shadow = QtWidgets.QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QtGui.QColor(0, 0, 0, 100))
        shadow.setOffset(0, 2)
        self.setGraphicsEffect(shadow)

    # --- Helpers ---
    def _make_btn(self, text: str, tooltip: str, style: str, slot) -> QtWidgets.QPushButton:
        btn = QtWidgets.QPushButton(text)
        btn.setFixedSize(24, 24)
        btn.setStyleSheet(style)
        btn.setToolTip(tooltip)
        btn.clicked.connect(slot)
        return btn

    # --- Navigazione ---
    def webview_back(self):
        self.webview.back()

    def webview_forward(self):
        self.webview.forward()

    def webview_reload(self):
        self.webview.reload()

    def open_external(self):
        QtGui.QDesktopServices.openUrl(self.webview.url())

    def goto(self, url: str = GEMINI_URL):
        self.webview.setUrl(QUrl(url))

    # --- Stato ---
    def _on_load_started(self):
        self.loading_label.show()
        self.loading_label.raise_()
        self._update_loading_pos()

    def _on_load_finished(self, success: bool):
        self.loading_label.hide()
        self.update_buttons()
        if not success:
            logger.warning("[GVB] Caricamento non riuscito: %s", self.webview.url().toString())

    def update_buttons(self):
        history = self.webview.history()
        self.btn_back.setEnabled(history.canGoBack())
        self.btn_forward.setEnabled(history.canGoForward())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_loading_pos()

    def _update_loading_pos(self):
        if self.loading_label.isVisible():
            self.loading_label.setGeometry(self.webview.geometry())

    # --- Espansione ---
    def toggle_expand(self):
        if not self.is_expanded:
            self._original_parent = self.parent()
            if self._original_parent is not None:
                self._original_layout = self._original_parent.layout()
                if self._original_layout is not None:
                    self._original_index = self._original_layout.indexOf(self)

            self.setParent(None)
            self.setWindowFlags(QtCore.Qt.WindowType.Window)
            self.showMaximized()
            self.is_expanded = True
            self.btn_expand.setText("↙")
            self.btn_expand.setToolTip(self.tr("Ripristina"))
        else:
            self.setWindowFlags(QtCore.Qt.WindowType.Widget)
            if self._original_parent is not None:
                self.setParent(self._original_parent)
                if self._original_layout is not None and self._original_index >= 0:
                    self._original_layout.insertWidget(self._original_index, self)
            self.show()
            self.is_expanded = False
            self.btn_expand.setText("⛶")
            self.btn_expand.setToolTip(self.tr("Schermo intero"))

    def closeEvent(self, event):
        if self.is_expanded:
            event.ignore()
            self.toggle_expand()
        else:
            super().closeEvent(event)

    # --- Sessione per la pipeline ---
    def get_session(self):
        """Restituisce la QtWebEngineSession agganciata a questa webview."""
        from modules.gemini_browser_pipeline.qtwebengine_session import QtWebEngineSession
        return QtWebEngineSession(self.webview)


class GeminiBrowserDialog(QtWidgets.QDialog):
    """Finestra autonoma che ospita il MiniBrowser (istanza singola)."""

    _instance: "GeminiBrowserDialog | None" = None

    def __init__(self, parent=None, url: str = GEMINI_URL):
        ensure_webengine_flags()
        super().__init__(parent)
        self.setWindowTitle("Gemini Browser")
        self.setModal(False)
        self.resize(1100, 850)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.browser = MiniBrowser(self, url=url)
        layout.addWidget(self.browser)

    @classmethod
    def open_dialog(cls, parent=None, url: str = GEMINI_URL) -> "GeminiBrowserDialog":
        """Apre il browser, riutilizzando la finestra gia' aperta se esiste."""
        dlg = cls._instance
        if dlg is not None and isinstance(dlg, QtWidgets.QWidget) and dlg.isVisible():
            dlg.raise_()
            dlg.activateWindow()
            return dlg

        dlg = cls(parent=parent, url=url)
        dlg.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, False)
        dlg.destroyed.connect(lambda *_: setattr(cls, "_instance", None))
        cls._instance = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def accept(self):
        self.hide()

    def reject(self):
        self.hide()

    @property
    def webview(self):
        return self.browser.webview
