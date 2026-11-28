from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication

from app.ui.dayu_widgets.message import MMessage

if TYPE_CHECKING:
    from controller import ComicTranslate


BATCH_ACTION_DETECT_ALL = "detect_all"
BATCH_ACTION_TRANSLATE_ALL = "translate_all"

_ACTION_LABELS = {
    BATCH_ACTION_DETECT_ALL: "Detect All",
    BATCH_ACTION_TRANSLATE_ALL: "Translate All",
}


class BatchGateController:
    """Blocca le azioni batch gia' completate per il file/progetto corrente.

    Le azioni completate vengono sbloccate quando viene caricato un nuovo
    progetto o quando cambia l'elenco delle immagini (vedi reset()).
    """

    def __init__(self, main: "ComicTranslate"):
        self.main = main
        self._completed_batch_actions: set[str] = set()

    def reset(self) -> None:
        self._completed_batch_actions.clear()
        self.apply()

    def mark(self, action: str) -> None:
        self._completed_batch_actions.add(action)
        self.apply()

    def is_completed(self, action: str) -> bool:
        return action in self._completed_batch_actions

    def can_run(self, action: str, show_message: bool = True) -> bool:
        if not self.is_completed(action):
            return True
        if show_message:
            label = _ACTION_LABELS.get(action, action)
            text = QCoreApplication.translate(
                "Messages",
                "{label} has already been completed for the current project.\n"
                "Open a new file or project to run it again.",
            ).format(label=label)
            MMessage.info(text=text, parent=self.main, duration=4, closable=True)
        return False

    def apply(self) -> None:
        """Sincronizza lo stato enabled dei pulsanti batch.

        La modalita' manuale continua a disabilitare le azioni batch, come
        nel comportamento storico di v3.
        """
        manual_mode = False
        radio = getattr(self.main, "manual_radio", None)
        if radio is not None:
            try:
                manual_mode = bool(radio.isChecked())
            except RuntimeError:
                manual_mode = False
        busy = bool(getattr(self.main, "_batch_active", False))

        batch_enabled = not manual_mode and not busy

        detect_button = getattr(self.main, "detect_all_button", None)
        if detect_button is not None:
            detect_button.setEnabled(
                batch_enabled and not self.is_completed(BATCH_ACTION_DETECT_ALL)
            )

        translate_button = getattr(self.main, "translate_button", None)
        if translate_button is not None:
            translate_button.setEnabled(
                batch_enabled and not self.is_completed(BATCH_ACTION_TRANSLATE_ALL)
            )
