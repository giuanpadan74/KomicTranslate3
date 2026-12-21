"""Log di sessione su file: replica la console di avvio.

All'avvio del programma il file viene troncato, quindi ogni sessione ha
il suo contenuto (`logs/session.log`).

Cattura:
- le righe scritte da `logging` (il root logger usa StreamHandler su stderr,
  che viene intercettato dal tee);
- i `print(...)` su stdout/stderr;
- i messaggi di Qt (via `qInstallMessageHandler`, altrimenti scritti in C
  direttamente su stderr e quindi invisibili al file);
- i traceback delle eccezioni non gestite (vengono stampati su stderr).

Nota: il tee va installato PRIMA di `logging.basicConfig`, altrimenti
l'handler della console punta allo stream originale e non viene catturato.

Best-effort: qualsiasi errore qui non deve mai rompere l'applicazione.
"""

from __future__ import annotations

import os
import sys
import threading
from datetime import datetime

_LOCK = threading.Lock()
_FILE = None  # riferimento globale: impedisce il GC e permette flush all'uscita


def _default_base_dir() -> str:
    """Cartella radice del progetto (o della exe se compilato con PyInstaller)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    # modules/utils/session_log.py -> root = 3 livelli sopra
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Tee:
    """Specchio di uno stream: scrive sia sulla console sia sul file di log."""

    def __init__(self, stream, file_obj):
        self._stream = stream
        self._file = file_obj

    def write(self, text):
        if text:
            try:
                self._stream.write(text)
            except Exception:
                pass
            with _LOCK:
                try:
                    self._file.write(text)
                except Exception:
                    pass
        return len(text) if isinstance(text, str) else 0

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        try:
            self._stream.flush()
        except Exception:
            pass
        with _LOCK:
            try:
                self._file.flush()
            except Exception:
                pass

    def isatty(self):
        try:
            return bool(self._stream.isatty())
        except Exception:
            return False

    @property
    def encoding(self):
        return getattr(self._stream, "encoding", None) or "utf-8"

    @property
    def errors(self):
        return getattr(self._stream, "errors", None) or "replace"

    def fileno(self):
        return self._stream.fileno()

    def __getattr__(self, name):
        # Qualsiasi altro attributo (closed, buffer, ...) viene delegato.
        return getattr(self._stream, name)


_QT_LEVEL_NAMES = {
    "QtDebugMsg": "DEBUG",
    "QtInfoMsg": "INFO",
    "QtWarningMsg": "WARNING",
    "QtCriticalMsg": "CRITICAL",
    "QtFatalMsg": "FATAL",
}

# Valori interi di QtMsgType (per sicurezza, se l'enum non fosse disponibile).
_QT_LEVEL_VALUES = {
    0: "QtDebugMsg",
    1: "QtWarningMsg",
    2: "QtCriticalMsg",
    3: "QtFatalMsg",
    4: "QtInfoMsg",
}


def _qt_message_handler(mode, context, message) -> None:
    """Instrada i messaggi di Qt su stderr (-> tee -> console + file di log)."""
    try:
        text = str(message).rstrip()
        if not text:
            return
        name = getattr(mode, "name", None)
        if not name:
            name = _QT_LEVEL_VALUES.get(int(mode), "")
        prefix = _QT_LEVEL_NAMES.get(name, "QT")
        print(f"{prefix} [Qt] {text}", file=sys.stderr)
    except Exception:
        # Un errore nel handler non deve mai far crashare Qt.
        pass


_QT_HANDLER_REF = None  # riferimento globale: PySide6 potrebbe non tenerlo vivo


def install_qt_message_handler() -> bool:
    """Cattura i messaggi di Qt (scritti in C direttamente su stderr)."""
    global _QT_HANDLER_REF
    try:
        from PySide6 import QtCore  # type: ignore

        _QT_HANDLER_REF = _qt_message_handler
        QtCore.qInstallMessageHandler(_QT_HANDLER_REF)
        return True
    except Exception:
        _QT_HANDLER_REF = None
        return False


def setup_session_log(base_dir: str | None = None, filename: str = "session.log") -> str | None:
    """Tronca/crea il file di log di sessione e intercetta stdout/stderr.

    Ritorna il percorso del file, oppure `None` se non e' stato possibile
    impostarlo (l'app continua a funzionare lo stesso).
    """
    global _FILE

    if _FILE is not None:
        # Già inizializzato: non troncare il file una seconda volta.
        return getattr(_FILE, "name", None)

    try:
        root = base_dir or _default_base_dir()
        log_dir = os.path.join(root, "logs")
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, filename)

        file_obj = open(path, "w", encoding="utf-8", errors="replace", buffering=1)

        now = datetime.now()
        header = (
            "=" * 70 + "\n"
            f" KomicTranslate - log di sessione\n"
            f" avvio : {now.strftime('%Y-%m-%d %H:%M:%S')} (PID {os.getpid()})\n"
            f" python: {sys.version.split()[0]} | piattaforma: {sys.platform}\n"
            f" file  : {path}\n"
            f" (azzerato a ogni avvio del programma)\n"
            + "=" * 70 + "\n\n"
        )
        file_obj.write(header)
        file_obj.flush()

        _FILE = file_obj

        # Tee su stdout/stderr. Se sono None (build "windowed" senza console)
        # non c'e' nulla da intercettare.
        if sys.stdout is not None:
            sys.stdout = _Tee(sys.stdout, file_obj)
        if sys.stderr is not None:
            sys.stderr = _Tee(sys.stderr, file_obj)

        return path
    except Exception:
        return None
