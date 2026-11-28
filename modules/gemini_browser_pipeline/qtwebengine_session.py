"""Sessione BrowserSession basata su QtWebEngine (QWebEngineView).

Nota importante (PySide6 >= 6.x): ``QWebEnginePage.runJavaScript(script)``
senza callback restituisce ``None``: il valore esiste solo tramite il callback.
Tutte le chiamate passano quindi da :meth:`_run_js`, che esegue il JS e attende
il risultato elaborando gli eventi Qt (senza bloccare l'interfaccia con
``time.sleep``).
"""

import time
from typing import Optional, Any

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from .browser_session import BrowserSession
from .types import VisionFailureReason


GEMINI_URL = "https://gemini.google.com/app?hl=it"

JS_CHECK_READY = '''
(function() {
    const input = document.querySelector('textarea') ||
                  document.querySelector('[role="textbox"]') ||
                  document.querySelector('.ql-editor') ||
                  document.querySelector('div[contenteditable="true"]');
    return input !== null && input.getBoundingClientRect().width > 0;
})();
'''

JS_INJECT = '''
(function() {
    const input = document.querySelector('textarea') ||
                  document.querySelector('[role="textbox"]') ||
                  document.querySelector('.ql-editor') ||
                  document.querySelector('div[contenteditable="true"]');
    if (input) {
        input.focus();
        const proto = input.tagName === 'TEXTAREA'
            ? window.HTMLTextAreaElement.prototype
            : window.HTMLElement.prototype;
        const setter = Object.getOwnPropertyDescriptor(proto, 'value');
        if (setter && setter.set) {
            setter.set.call(input, %s);
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
        } else if (input.isContentEditable) {
            input.textContent = %s;
            input.dispatchEvent(new InputEvent('input', { bubbles: true }));
        }
        return true;
    }
    return false;
})();
'''

JS_WAIT_SEND = '''
(function() {
    const btn = document.querySelector('button[aria-label*="Invia"]') ||
                document.querySelector('button[aria-label*="Send"]') ||
                document.querySelector('button[aria-label*="Run"]') ||
                document.querySelector('[data-testid="send-button"]');
    if (btn && !btn.disabled && btn.offsetParent !== null) {
        btn.click();
        return true;
    }
    return false;
})();
'''

JS_EXTRACT = '''
(function() {
    const codeBlocks = document.querySelectorAll('pre code, pre');
    for (const block of codeBlocks) {
        const text = block.textContent || '';
        if (text.includes('"id"') || text.includes("'id'") || text.includes('block_')) {
            return text;
        }
    }
    const containers = document.querySelectorAll(
        '[data-testid="response-container"], .response-block, model-response'
    );
    if (containers.length > 0) {
        const last = containers[containers.length - 1];
        return last.textContent || '';
    }
    return '';
})();
'''

JS_COPY_RESPONSE = '''
(function() {
    const selectors = [
        'button[aria-label*="Copia risposta"]',
        'button[aria-label*="Copy response"]',
        'button[aria-label*="Copia"]',
        'button[aria-label*="Copy"]',
    ];
    for (const sel of selectors) {
        const btn = document.querySelector(sel);
        if (btn && !btn.disabled && btn.offsetParent !== null) {
            btn.scrollIntoView({ block: 'center' });
            btn.click();
            return true;
        }
    }
    return false;
})();
'''


class QtWebEngineSession(BrowserSession):
    def __init__(self, webview, url: str = GEMINI_URL, js_timeout_ms: int = 8000):
        self._webview = webview
        self._url = url
        self._js_timeout_ms = js_timeout_ms
        self._ready = False
        self._pending_result = ""
        self._error: Optional[str] = None

    # ------------------------------------------------------------------
    # Esecuzione JavaScript attesa (callback + event loop locale)
    # ------------------------------------------------------------------
    def _run_js(self, script: str, timeout_ms: Optional[int] = None) -> Any:
        """Esegue JS e restituisce il valore, attendendo al massimo ``timeout_ms``."""
        page = self._webview.page()
        timeout = self._js_timeout_ms if timeout_ms is None else timeout_ms

        holder: dict = {"value": None, "done": False}
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (holder.__setitem__("done", True), loop.quit()))

        def _cb(value):
            holder["value"] = value
            holder["done"] = True
            loop.quit()

        try:
            page.runJavaScript(script, _cb)
        except Exception:
            return None

        if not holder["done"]:
            timer.start(timeout)
            loop.exec()
            timer.stop()

        return holder["value"] if holder["done"] else None

    def _sleep(self, seconds: float) -> None:
        """Pausa che mantiene reattivo il loop degli eventi Qt."""
        if seconds <= 0:
            return
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    # ------------------------------------------------------------------
    # BrowserSession
    # ------------------------------------------------------------------
    def is_ready(self) -> bool:
        try:
            result = self._run_js(JS_CHECK_READY, timeout_ms=4000)
            self._ready = bool(result)
            return self._ready
        except Exception:
            return False

    def inject_prompt(self, prompt: str) -> bool:
        try:
            js = JS_INJECT % (repr(prompt), repr(prompt))
            return bool(self._run_js(js))
        except Exception:
            return False

    def click_send(self) -> bool:
        try:
            return bool(self._run_js(JS_WAIT_SEND))
        except Exception:
            return False

    def wait_response(self, timeout_seconds: int) -> str:
        start = time.time()
        while time.time() - start < timeout_seconds:
            try:
                text = self._run_js(JS_EXTRACT, timeout_ms=5000)
                if text and len(text) > 10 and ("block_" in text or '"id"' in text):
                    self._pending_result = text
                    return text
            except Exception:
                pass
            self._sleep(1.0)
        self._error = "Timeout waiting for response"
        return self._pending_result

    def copy_response(self) -> bool:
        try:
            return bool(self._run_js(JS_COPY_RESPONSE))
        except Exception:
            return False

    def get_clipboard_text(self) -> Optional[str]:
        try:
            clipboard = QApplication.clipboard()
            return clipboard.text()
        except Exception:
            return None

    def reload(self) -> None:
        self._webview.setUrl(self._url)
        self._sleep(2.0)

    def close(self) -> None:
        pass

    @property
    def last_error(self) -> Optional[str]:
        return self._error
