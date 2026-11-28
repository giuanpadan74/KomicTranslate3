# -*- coding: utf-8 -*-
"""Finestra per modificare le traduzioni di tutte le pagine caricate.

Le righe si allungano automaticamente con il testo. Le pagine non sono piu'
in scorrimento continuo: si naviga con i pulsanti Precedente/Successiva. Le
modifiche fatte in una pagina vengono conservate nei "draft" quando si passa
alla pagina successiva.
"""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from app.ui.widgets.auto_grow_plain_text_edit import AutoGrowPlainTextEdit


class TranslationRowWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum
        )
        self._entry = None

        self.index_label = QtWidgets.QLabel("")
        self.index_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTop
        )
        self.index_label.setMinimumWidth(30)

        self.source_edit = AutoGrowPlainTextEdit(read_only=True, min_lines=2)
        self.target_edit = AutoGrowPlainTextEdit(read_only=False, min_lines=2)
        self.source_edit.setTabChangesFocus(True)
        self.target_edit.setTabChangesFocus(True)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.index_label)
        layout.addWidget(self.source_edit, 1)
        layout.addWidget(self.target_edit, 1)

    def set_entry(self, entry):
        self._entry = entry

    def set_index(self, index: int):
        self.index_label.setText(f"{index}.")

    def set_texts(self, source_text: str, target_text: str):
        self.source_edit.setPlainText(source_text or "")
        self.target_edit.setPlainText(target_text or "")
        self.source_edit.adjust_height_now()
        self.target_edit.adjust_height_now()

    def get_target_text(self) -> str:
        return self.target_edit.toPlainText()


class TranslationEditorDialog(QtWidgets.QDialog):
    def __init__(self, entries, parent=None):
        super().__init__(parent)
        # entries: [(page_label, page_path, blk), ...]
        self.entries = list(entries or [])

        self.page_paths: list[str] = []
        self.entries_by_page: dict[str, list] = {}
        self.page_labels: dict[str, str] = {}
        self._drafts: dict[str, dict] = {}
        for label, path, blk in self.entries:
            if path not in self.entries_by_page:
                self.page_paths.append(path)
                self.entries_by_page[path] = []
                self.page_labels[path] = label
                self._drafts[path] = {}
            self.entries_by_page[path].append((label, path, blk))
            self._drafts[path][id(blk)] = str(getattr(blk, 'translation', '') or '')

        self._page_index = 0
        self._current_rows: list[TranslationRowWidget] = []
        self._setup_ui()
        if self.page_paths:
            self._show_page(0)

    def _setup_ui(self):
        self.setWindowTitle(self.tr("Modifica Traduzioni"))
        self.setModal(True)
        self.setMinimumSize(780, 480)
        self.resize(1040, 720)

        layout = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel(
            self.tr(
                "Modifica le traduzioni di tutte le pagine: a sinistra il testo "
                "sorgente (sola lettura), a destra la traduzione modificabile"
            )
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        nav = QtWidgets.QHBoxLayout()
        self.prev_button = QtWidgets.QPushButton(self.tr("◀ Precedente"))
        self.prev_button.clicked.connect(self._previous_page)
        self.next_button = QtWidgets.QPushButton(self.tr("Successiva ▶"))
        self.next_button.clicked.connect(self._next_page)
        self.page_info_label = QtWidgets.QLabel("")
        self.page_info_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(self.prev_button)
        nav.addWidget(self.page_info_label, 1)
        nav.addWidget(self.next_button)
        layout.addLayout(nav)

        self.scroll_area = QtWidgets.QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        layout.addWidget(self.scroll_area, 1)

        rows_container = QtWidgets.QWidget()
        self.rows_layout = QtWidgets.QVBoxLayout(rows_container)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(10)
        self.rows_layout.addStretch(1)
        self.scroll_area.setWidget(rows_container)

        buttons = QtWidgets.QHBoxLayout()
        cancel_button = QtWidgets.QPushButton(self.tr("Annulla"))
        cancel_button.clicked.connect(self.reject)
        buttons.addWidget(cancel_button)
        ok_button = QtWidgets.QPushButton("OK")
        ok_button.clicked.connect(self.accept)
        ok_button.setDefault(True)
        buttons.addWidget(ok_button)
        layout.addLayout(buttons)

    @property
    def row_widgets(self):
        """Righe della pagina correntemente mostrata."""
        return list(self._current_rows)

    def _clear_rows(self):
        for widget in self._current_rows:
            self.rows_layout.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()
        self._current_rows.clear()

    def _save_current_drafts(self):
        path = self.page_paths[self._page_index] if self.page_paths else None
        if path is None:
            return
        for widget in self._current_rows:
            entry = widget._entry
            if entry is not None:
                self._drafts[path][id(entry[2])] = widget.get_target_text()

    def _show_page(self, index: int):
        self._save_current_drafts()
        self._clear_rows()
        self._page_index = max(0, min(index, len(self.page_paths) - 1))
        path = self.page_paths[self._page_index]
        entries = self.entries_by_page[path]

        insert_at = max(0, self.rows_layout.count() - 1)
        for row, entry in enumerate(entries):
            _label, _path, blk = entry
            widget = TranslationRowWidget()
            widget.set_entry(entry)
            widget.set_index(row + 1)
            widget.set_texts(
                str(getattr(blk, 'text', '') or ''),
                self._drafts[path].get(id(blk), str(getattr(blk, 'translation', '') or '')),
            )
            self.rows_layout.insertWidget(insert_at + row, widget)
            self._current_rows.append(widget)

        total = len(self.page_paths)
        self.page_info_label.setText(
            f"{self.tr('Pagina')} {self._page_index + 1} / {total}"
        )
        self.prev_button.setEnabled(self._page_index > 0)
        self.next_button.setEnabled(self._page_index < total - 1)
        self.scroll_area.verticalScrollBar().setValue(0)

    def _previous_page(self):
        self._show_page(self._page_index - 1)

    def _next_page(self):
        self._show_page(self._page_index + 1)

    def accept(self):
        self._save_current_drafts()
        super().accept()

    def changes(self):
        """Restituisce [(page_path, blk, old, new)] dei blocchi cambiati."""
        self._save_current_drafts()
        out = []
        for label, path, blk in self.entries:
            old = str(getattr(blk, 'translation', '') or '')
            new = self._drafts[path].get(id(blk), old)
            if new != old:
                out.append((path, blk, old, new))
        return out
