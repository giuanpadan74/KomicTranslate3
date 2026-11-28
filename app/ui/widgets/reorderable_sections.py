"""Sezioni riordinabili tramite trascinamento verticale.

Usata dalla barra laterale destra: ogni area e' una DraggableSection con
un'intestazione trascinabile. Il pannello gestisce il drop, l'indicatore
di inserimento e la persistenza dell'ordine.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QSettings

SECTION_MIME = "application/x-komictranslate-section"
_ORGANIZATION = "ComicLabs"
_APPLICATION = "ComicTranslate"


class _SectionHandle(QtWidgets.QFrame):
    """Intestazione di una sezione: trascinandola si sposta la sezione."""

    def __init__(self, section: "DraggableSection") -> None:
        super().__init__()
        self._section = section
        self._drag_origin = QtCore.QPoint()
        self.setObjectName("sidebarSectionHandle")
        self.setCursor(QtCore.Qt.CursorShape.SizeVerCursor)
        self.setFixedHeight(20)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(6)

        self._title = QtWidgets.QLabel()
        self._title.setObjectName("sidebarSectionTitle")
        self._title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        grip = QtWidgets.QLabel("\u2195")
        grip.setObjectName("sidebarSectionGrip")
        grip.setFixedWidth(16)
        grip.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)

        # Spaziatore simmetrico alla freccia: il titolo resta centrato
        # nell'intera intestazione, con la freccia allineata a destra.
        layout.addSpacing(16)
        layout.addStretch(1)
        layout.addWidget(self._title, 0)
        layout.addStretch(1)
        layout.addWidget(grip, 0)

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._drag_origin = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:  # noqa: N802
        if (
            event.buttons() & QtCore.Qt.MouseButton.LeftButton
            and not self._drag_origin.isNull()
            and (event.position().toPoint() - self._drag_origin).manhattanLength()
            >= QtWidgets.QApplication.startDragDistance()
        ):
            self._drag_origin = QtCore.QPoint()
            panel = self._section.panel()
            if panel is not None:
                panel.start_drag(self._section, self)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:  # noqa: N802
        self._drag_origin = QtCore.QPoint()
        super().mouseReleaseEvent(event)


class DraggableSection(QtWidgets.QFrame):
    """Una sezione della barra laterale, spostabile con il drag dell'header."""

    def __init__(self, section_id: str, title: str, parent=None) -> None:
        super().__init__(parent)
        self._id = section_id
        self._panel: ReorderablePanel | None = None

        self.setObjectName(f"sidebarSection_{section_id}")
        # Le sezioni non devono crescere in verticale: altrimenti il layout
        # distribuisce lo spazio extra creando vuoti sopra/sotto l'header.
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Fixed,
        )
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._handle = _SectionHandle(self)
        self._handle.set_title(title)
        outer.addWidget(self._handle)

        self._content_layout = QtWidgets.QVBoxLayout()
        self._content_layout.setContentsMargins(3, 1, 3, 2)
        self._content_layout.setSpacing(2)
        outer.addLayout(self._content_layout)

    def section_id(self) -> str:
        return self._id

    def panel(self) -> "ReorderablePanel | None":
        return self._panel

    def set_panel(self, panel: "ReorderablePanel | None") -> None:
        self._panel = panel

    def add_content_layout(self, layout: QtWidgets.QLayout) -> None:
        self._content_layout.addLayout(layout)

    def add_content_widget(self, widget: QtWidgets.QWidget) -> None:
        self._content_layout.addWidget(widget)


class ReorderablePanel(QtWidgets.QWidget):
    """Contenitore delle sezioni: gestisce drag, drop e persistenza."""

    orderChanged = QtCore.Signal(list)

    def __init__(self, settings_key: str, parent=None) -> None:
        super().__init__(parent)
        self._settings_key = settings_key
        self._sections: list[DraggableSection] = []
        self._drag_section: DraggableSection | None = None

        self.setAcceptDrops(True)
        self._layout = QtWidgets.QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        # Le sezioni stanno in un host compatto; lo stretch finale assorbe
        # l'altezza in eccesso del viewport invece di distribuirla tra loro.
        self._sections_host = QtWidgets.QWidget(self)
        self._sections_layout = QtWidgets.QVBoxLayout(self._sections_host)
        self._sections_layout.setContentsMargins(0, 0, 0, 0)
        self._sections_layout.setSpacing(2)
        self._layout.addWidget(self._sections_host)
        self._layout.addStretch(1)

        self._drop_line = QtWidgets.QFrame(self)
        self._drop_line.setFixedHeight(2)
        self._drop_line.setStyleSheet("background-color: #1890ff;")
        self._drop_line.hide()

    # --- Costruzione -------------------------------------------------------

    def add_section(self, section: DraggableSection) -> DraggableSection:
        section.set_panel(self)
        self._sections.append(section)
        self._sections_layout.addWidget(section)
        return section

    def section_ids(self) -> list[str]:
        return [section.section_id() for section in self._sections]

    # --- Ordine ------------------------------------------------------------

    def apply_saved_order(self) -> None:
        settings = QSettings(_ORGANIZATION, _APPLICATION)
        raw = settings.value(self._settings_key, "")
        if isinstance(raw, str) and raw:
            ids = [item.strip() for item in raw.split(",") if item.strip()]
            self.reorder(ids, save=False)

    def save_order(self) -> None:
        settings = QSettings(_ORGANIZATION, _APPLICATION)
        settings.setValue(self._settings_key, ",".join(self.section_ids()))

    def reorder(self, ids: list[str], save: bool = True) -> None:
        """Riordina seguendo `ids`; le sezioni mancanti restano in fondo."""
        by_id = {section.section_id(): section for section in self._sections}
        ordered = [by_id[item] for item in ids if item in by_id]
        ordered.extend(section for section in self._sections if section not in ordered)
        if ordered == self._sections:
            return

        self._sections = ordered
        for index, section in enumerate(ordered):
            self._sections_layout.insertWidget(index, section)
        if save:
            self.save_order()
        self.orderChanged.emit(self.section_ids())

    def reorder_before(self, section_id: str, before_id: str | None) -> None:
        """Sposta `section_id` subito prima di `before_id` (None = in fondo)."""
        by_id = {section.section_id(): section for section in self._sections}
        source = by_id.get(section_id)
        if source is None:
            return

        sections = [section for section in self._sections if section is not source]
        if before_id is None:
            sections.append(source)
        else:
            index = next(
                (i for i, section in enumerate(sections)
                 if section.section_id() == before_id),
                len(sections),
            )
            sections.insert(index, source)

        self._sections = sections
        for index, section in enumerate(sections):
            self._sections_layout.insertWidget(index, section)
        self.save_order()
        self.orderChanged.emit(self.section_ids())

    # --- Drag & drop -------------------------------------------------------

    def start_drag(
        self, section: DraggableSection, handle: QtWidgets.QWidget
    ) -> None:
        mime = QtCore.QMimeData()
        mime.setData(SECTION_MIME, section.section_id().encode("utf-8"))

        drag = QtGui.QDrag(handle)
        drag.setMimeData(mime)
        drag.setPixmap(handle.grab())
        drag.setHotSpot(QtCore.QPoint(12, handle.height() // 2))

        self._drag_section = section
        drag.exec(QtCore.Qt.DropAction.MoveAction)
        self._drag_section = None
        self._hide_drop_line()

    def _before_id_at(self, position: QtCore.QPoint) -> str | None:
        for section in self._sections:
            if not section.isVisible():
                continue
            if position.y() < section.geometry().center().y():
                return section.section_id()
        return None

    def _show_drop_line(self, before_id: str | None) -> None:
        by_id = {section.section_id(): section for section in self._sections}
        y = 0
        if before_id is not None and before_id in by_id:
            section = by_id[before_id]
            y = section.mapTo(self, QtCore.QPoint(0, 0)).y()
        else:
            visible = [s for s in self._sections if s.isVisible()]
            if visible:
                last = visible[-1]
                y = last.mapTo(self, QtCore.QPoint(0, last.height())).y()

        self._drop_line.setGeometry(0, max(0, y - 1), self.width(), 2)
        self._drop_line.show()
        self._drop_line.raise_()

    def _hide_drop_line(self) -> None:
        self._drop_line.hide()

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasFormat(SECTION_MIME):
            event.setDropAction(QtCore.Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QtGui.QDragMoveEvent) -> None:  # noqa: N802
        if event.mimeData().hasFormat(SECTION_MIME):
            event.setDropAction(QtCore.Qt.DropAction.MoveAction)
            event.accept()
            self._show_drop_line(self._before_id_at(event.position().toPoint()))
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:  # noqa: N802
        self._hide_drop_line()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if not mime.hasFormat(SECTION_MIME):
            event.ignore()
            return

        source = bytes(mime.data(SECTION_MIME)).decode("utf-8")
        self.reorder_before(source, self._before_id_at(event.position().toPoint()))
        event.acceptProposedAction()
        self._hide_drop_line()
