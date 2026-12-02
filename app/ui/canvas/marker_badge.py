# -*- coding: utf-8 -*-
"""Badge circolare numerato disegnato sopra le caselle del canvas.

Usato sia dai rettangoli di rilevamento sia dalle caselle di testo renderizzate,
cosi' i marcatori restano visibili (e attivabili) anche dopo il rendering,
quando i rettangoli vengono rimossi dalla scena.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen


def draw_marker_badge(painter, rect: QRectF, rotation: float, number: int) -> None:
    """Disegna il cerchio rosso con il numero, fuori dal lato sinistro."""
    diameter = min(108.0, max(36.0, min(rect.width(), rect.height()) * 0.42))
    cx = rect.left() - diameter / 2 - 2
    cy = rect.top() + diameter / 2

    painter.save()
    painter.translate(cx, cy)
    # Il badge resta dritto anche se la casella e' ruotata.
    painter.rotate(-rotation)
    circle = QRectF(-diameter / 2, -diameter / 2, diameter, diameter)
    painter.setBrush(QBrush(QColor(255, 0, 0)))
    painter.setPen(QPen(Qt.white, 1))
    painter.drawEllipse(circle)
    painter.setFont(QFont("Arial", max(6, int(diameter / 2.2)), QFont.Bold))
    painter.setPen(QPen(Qt.white))
    painter.drawText(circle, Qt.AlignCenter, str(number))
    painter.restore()
