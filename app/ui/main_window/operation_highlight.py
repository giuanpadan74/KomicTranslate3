"""Evidenziazione dei pulsanti operativi (porting della v2).

Quando un'operazione manuale termina, il pulsante resta bordato in oro.
I bordi sono cumulativi: mostrano l'avanzamento della pipeline, come nella
v2 (``HIGHLIGHT_BORDER_CSS`` in constants.py).
"""

HIGHLIGHT_BORDER_CSS = "border: 3px solid #FFD700; border-radius: 4px;"


class OperationHighlightMixin:
    """Gestisce il bordo dei 6 pulsanti della pipeline operativa.

    I pulsanti possono trovarsi nella barra in alto o nella colonna destra:
    il mixin lavora sul QButtonGroup, indipendentemente dalla loro posizione.
    """

    def _operation_buttons(self):
        group = getattr(self, "hbutton_group", None)
        if group is None:
            return []
        try:
            return list(group.get_button_group().buttons())
        except Exception:
            return []

    def clear_operations_after(self, index: int):
        """Rimuove il bordo dai pulsanti successivi a ``index`` (come v2)."""
        for button in self._operation_buttons()[index + 1 :]:
            button.setStyleSheet("")

    def highlight_operation(self, index: int):
        """Evidenzia il pulsante ``index`` mantenendo i precedenti (cumulativo)."""
        buttons = self._operation_buttons()
        if 0 <= index < len(buttons):
            buttons[index].setStyleSheet(HIGHLIGHT_BORDER_CSS)

    def clear_operation_highlights(self):
        """Rimuove tutti i bordi (nuovo progetto / apertura progetto)."""
        for button in self._operation_buttons():
            button.setStyleSheet("")
