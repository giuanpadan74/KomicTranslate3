# -*- coding: utf-8 -*-
"""QPlainTextEdit che cresce in altezza seguendo la lunghezza del testo."""
from __future__ import annotations

import math

from PySide6 import QtCore, QtGui, QtWidgets


class AutoGrowPlainTextEdit(QtWidgets.QPlainTextEdit):
    def __init__(self, parent=None, *, read_only: bool = False, min_lines: int = 2):
        super().__init__(parent)
        self._min_lines = max(1, int(min_lines))
        self._pending = False

        self.setReadOnly(bool(read_only))
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum
        )
        option = self.document().defaultTextOption()
        option.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        self.document().setDefaultTextOption(option)

        self.document().documentLayout().documentSizeChanged.connect(
            self._schedule_adjust
        )
        self.textChanged.connect(self._schedule_adjust)
        self._schedule_adjust()

    def adjust_height_now(self):
        self._adjust_height_now()

    def set_min_lines(self, min_lines: int):
        self._min_lines = max(1, int(min_lines))
        self._schedule_adjust()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_adjust()

    def _schedule_adjust(self):
        if self._pending:
            return
        self._pending = True
        QtCore.QTimer.singleShot(0, self._adjust_height_now)

    def _adjust_height_now(self):
        self._pending = False
        metrics = QtGui.QFontMetrics(self.font())
        line_height = metrics.lineSpacing()
        min_height = int(line_height * self._min_lines)

        self.document().setTextWidth(max(0, self.viewport().width()))
        doc_height = float(self.document().size().height())
        desired = int(math.ceil(doc_height * line_height)) + self.frameWidth() * 2 + 12

        margins = self.contentsMargins()
        desired += int(margins.top() + margins.bottom())
        desired = max(min_height, desired)

        if desired != self.height():
            self.setFixedHeight(desired)
        self.verticalScrollBar().setValue(0)
