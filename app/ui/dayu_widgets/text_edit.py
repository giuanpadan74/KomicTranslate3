#!/usr/bin/env python
# -*- coding: utf-8 -*-
###################################################################
# Author: Mu yanru
# Date  : 2019.6
# Email : muyanru345@163.com
###################################################################

# Import future modules
from __future__ import absolute_import
from __future__ import division
from __future__ import print_function

# Import third-party modules
from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets


def _has_foreground(fmt):
    """True se il QTextCharFormat ha un foreground esplicito."""
    try:
        return fmt.foreground().style() != QtCore.Qt.BrushStyle.NoBrush
    except Exception:
        try:
            return fmt.hasProperty(QtGui.QTextFormat.Property.ForegroundBrush)
        except Exception:
            return False


class MSizeGrip(QtWidgets.QSizeGrip):
    def __init__(self, parent=None):
        super(MSizeGrip, self).__init__(parent)


class MTextEdit(QtWidgets.QTextEdit):
    def __init__(self, parent=None):
        super(MTextEdit, self).__init__(parent)
        self.setWindowFlags(QtCore.Qt.SubWindow)
        self._size_grip = MSizeGrip(self)
        layout = QtWidgets.QGridLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._size_grip, 0, 0, QtCore.Qt.AlignBottom | QtCore.Qt.AlignRight)
        self.setLayout(layout)
        self._size_grip.setVisible(False)

    # --- Colore del testo coerente con il tema --------------------------
    # Porting del fix v2: l'HTML incollato porta un QTextCharFormat con
    # foreground nero che ha precedenza sul QSS. Incolliamo testo semplice
    # e normalizziamo i frammenti troppo scuri in dark mode.

    def _is_dark_mode(self):
        """Rileva il tema da dayu_theme (v3 applica il tema solo via QSS).

        La palette del widget non riflette il tema: `apply_theme()` cambia
        solo il foglio di stile.Usiamo quindi il colore di sfondo dei campi
        del tema corrente (#3a3a3a in dark, #ffffff in light).
        """
        try:
            from . import dayu_theme

            bg = QtGui.QColor(str(dayu_theme.background_in_color))
            if bg.isValid():
                return bg.lightness() < 128
        except Exception:
            pass
        # Fallback: palette del widget (comportamento della v2).
        try:
            bg = self.palette().color(QtGui.QPalette.ColorRole.Base)
            if not bg.isValid():
                bg = self.palette().color(QtGui.QPalette.ColorRole.Window)
            if not bg.isValid():
                return True
            return bg.lightness() < 128
        except Exception:
            return True

    def _theme_text_color(self):
        return QtGui.QColor("#ffffff") if self._is_dark_mode() else QtGui.QColor("#262626")

    def _reset_current_char_format(self):
        """Rimuove un foreground residuo e allinea il colore di digitazione."""
        cursor = self.textCursor()
        fmt = cursor.charFormat()
        if _has_foreground(fmt):
            fmt.clearForeground()
            cursor.setCharFormat(fmt)
            self.setTextCursor(cursor)
        self.setTextColor(self._theme_text_color())

    def _normalize_document_colors(self):
        """Forza un foreground leggibile sui frammenti gia' presenti."""
        doc = self.document()
        if doc is None or doc.isEmpty():
            self._reset_current_char_format()
            return

        dark = self._is_dark_mode()
        target = self._theme_text_color()
        target_fmt = QtGui.QTextCharFormat()
        target_fmt.setForeground(QtGui.QBrush(target))

        self.blockSignals(True)
        try:
            block = doc.begin()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid():
                        fmt = frag.charFormat()
                        if _has_foreground(fmt):
                            try:
                                color = fmt.foreground().color()
                            except Exception:
                                color = None
                            if color is not None and color.isValid():
                                bad = color.lightness() < 100 if dark else color.lightness() > 200
                                if bad:
                                    tmp = QtGui.QTextCursor(doc)
                                    tmp.setPosition(frag.position())
                                    tmp.setPosition(
                                        frag.position() + frag.length(),
                                        QtGui.QTextCursor.MoveMode.KeepAnchor,
                                    )
                                    tmp.mergeCharFormat(target_fmt)
                    it += 1
                block = block.next()
        finally:
            self.blockSignals(False)
        self._reset_current_char_format()

    def focusInEvent(self, event):
        super(MTextEdit, self).focusInEvent(event)
        # Non sovrascrivere lo stylesheet: v3 usa MTextEdit:focus del tema.
        try:
            self._normalize_document_colors()
        except Exception:
            pass

    def insertFromMimeData(self, source):
        """Incolla testo semplice: niente colori dall'HTML degli appunti."""
        try:
            if source is not None and source.hasText():
                text = source.text()
                if text:
                    cursor = self.textCursor()
                    # Impostiamo esplicitamente il foreground del testo che
                    # stiamo per inserire: settarlo solo dopo l'inserimento
                    # non cambierebbe il colore del testo gia' incollato.
                    fmt = cursor.charFormat()
                    fmt.clearForeground()
                    fmt.setForeground(QtGui.QBrush(self._theme_text_color()))
                    cursor.setCharFormat(fmt)
                    cursor.insertText(text)
                    self.setTextCursor(cursor)
                    self.setTextColor(self._theme_text_color())
                    return
        except Exception:
            pass
        super(MTextEdit, self).insertFromMimeData(source)

    def setHtml(self, text):
        super(MTextEdit, self).setHtml(text)
        try:
            self._normalize_document_colors()
        except Exception:
            pass

    def autosize(self):
        self.textChanged.connect(self._autosize_text_edit)
        return self

    def _autosize_text_edit(self):
        # w = self.width()
        doc = self.document()
        print(self.width(), doc.lineCount(), doc.idealWidth())

    def resizeable(self):
        """Show the size grip on bottom right. User can use it to resize MTextEdit"""
        self._size_grip.setVisible(True)
        return self
