"""Esecuzione di funzioni bloccanti sul main thread Qt.

pywebview richiede il main thread ("pywebview must be run on a main thread"),
ma i processor della pipeline (OCR/Traduzione) girano in worker thread.
Questa utility fa da ponte: se la chiamata arriva da un worker, viene
programmata sul main thread con QMetaObject.invokeMethod + Qt.QueuedConnection
e il worker attende il risultato con un threading.Event.

Perche' threading.Event e non QEventLoop: un QEventLoop creato nel worker non
puo' essere sbloccato in modo affidabile dal main thread (quit() cross-thread
non risveglia il loop). threading.Event.wait() e' thread-safe e non dipende
dagli event loop di Qt.

L'esecutore Qt e' UNICO e persistente: crearne uno temporaneo per ogni
chiamata e lasciarlo distruggere dal worker thread mentre il main thread sta
ancora uscendo dallo slot causa use-after-free di QObject (access violation
0xC0000005 in lettura a 0x8, vista nel dump del 27/11/2026).
"""

import logging
import threading
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QThread, Qt, QMetaObject, Slot
from PySide6.QtWidgets import QApplication

logger = logging.getLogger(__name__)


class _MainThreadExecutor(QObject):
    """QObject persistente, di proprieta' del main thread, che esegue callable."""

    def __init__(self):
        super().__init__()
        self._fn: Callable = lambda: None
        self._args: tuple = ()
        self._kwargs: dict = {}
        self._holder: dict = {}
        self._done_event: Optional[threading.Event] = None

    @Slot()
    def execute(self) -> None:
        """Slot invocato sul main thread tramite QMetaObject.invokeMethod."""
        event = self._done_event
        try:
            self._holder["value"] = self._fn(*self._args, **self._kwargs)
        except BaseException as exc:  # propagata al chiamante
            self._holder["error"] = exc
            logger.warning(
                "[MainThread] %s fallita: %s",
                getattr(self._fn, "__name__", self._fn),
                exc,
            )
        finally:
            self._holder["done"] = True
            # Sblocca il worker thread in attesa (thread-safe).
            # L'esecutore e' persistente: nessun QObject viene distrutto
            # mentre il main thread sta ancora finendo questo metodo.
            if event is not None:
                event.set()


_executor_lock = threading.RLock()
_executor: Optional[_MainThreadExecutor] = None


def _get_executor() -> _MainThreadExecutor:
    """Restituisce l'esecutore persistente, spostato sul main thread."""
    global _executor
    if _executor is None:
        app = QApplication.instance()
        _executor = _MainThreadExecutor()
        if app is not None:
            _executor.moveToThread(app.thread())
    return _executor


def call_on_main_thread(
    fn: Callable,
    *args,
    timeout_ms: Optional[int] = None,
    **kwargs,
) -> Any:
    """Esegue ``fn(*args, **kwargs)`` sul main thread e ne restituisce il valore.

    Se siamo gia' sul main thread (o non c'e' un QApplication), esegue
    direttamente. Altrimenti schedula l'esecuzione con
    ``QMetaObject.invokeMethod(executor, "execute", Qt.QueuedConnection)``
    e attende il risultato con un threading.Event.

    Le chiamate da worker thread sono serializzate da un lock: l'esecutore e'
    condiviso e i suoi campi verrebbero altrimenti sovrascritti da chiamate
    concorrenti.

    Returns:
        Il valore restituito da ``fn``

    Raises:
        Exception: l'eventuale eccezione sollevata da ``fn``
        RuntimeError: se il timeout scade prima del completamento
    """
    app = QApplication.instance()
    if app is None or QThread.currentThread() is app.thread():
        return fn(*args, **kwargs)

    with _executor_lock:
        executor = _get_executor()
        done_event = threading.Event()
        holder: dict = {"done": False, "value": None, "error": None}

        executor._fn = fn
        executor._args = args
        executor._kwargs = kwargs
        executor._holder = holder
        executor._done_event = done_event

        QMetaObject.invokeMethod(executor, "execute", Qt.QueuedConnection)

        # Nessun QTimer: il timeout e' gestito dal wait del worker, che e'
        # thread-safe e non richiede oggetti Qt temporanei.
        timeout_s = timeout_ms / 1000.0 if timeout_ms is not None else None
        finished = done_event.wait(timeout=timeout_s)

        if holder["error"] is not None:
            raise holder["error"]
        if not finished or not holder["done"]:
            raise RuntimeError("Timeout attendendo l'esecuzione sul main thread")
        return holder["value"]
