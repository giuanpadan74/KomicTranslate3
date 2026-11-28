# -*- coding: utf-8 -*-
"""Centratura delle caselle di testo sui balloon (porting da v2).

La centratura cambia solo la posizione dell'item, mai ``blk.xyxy``: quest'ultimo
e' l'area del balloon usata da wrapping, inpainting e rilevamento.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF

from modules.utils.common_utils import is_close

CENTER_TOLERANCE = 8.0
ANGLE_TOLERANCE = 2.0


def block_center(blk) -> tuple[float, float]:
    x1, y1, x2, y2 = blk.xyxy
    return (x1 + x2) / 2.0, (y1 + y2) / 2.0


def centered_position(blk, rendered_w: float, rendered_h: float) -> tuple[float, float]:
    """Posizione (x, y) di un testo di date dimensioni centrato nel blocco."""
    cx, cy = block_center(blk)
    return cx - rendered_w / 2.0, cy - rendered_h / 2.0


def center_text_item_at(item, target: QPointF) -> tuple[tuple, tuple]:
    """Porta il centro VISIVO dell'item su ``target`` e ritorna (old, new).

    L'iterazione su ``mapToScene`` rende la correzione esatta anche quando
    l'item ha rotazione, scala o un transform origin non centrato (casi che
    la formula di v2 ignorava).
    """
    old = (item.pos().x(), item.pos().y())
    local_center = item.boundingRect().center()
    item.setPos(target.x() - local_center.x(), target.y() - local_center.y())
    for _ in range(4):
        delta = target - item.mapToScene(local_center)
        if abs(delta.x()) < 0.01 and abs(delta.y()) < 0.01:
            break
        item.setPos(item.pos() + delta)
    return old, (item.pos().x(), item.pos().y())


def center_text_item_on_block(item, blk) -> tuple[tuple, tuple]:
    """Centra l'item sul blocco e salva sul link il centro del blocco."""
    cx, cy = block_center(blk)
    moves = center_text_item_at(item, QPointF(cx, cy))
    item.block_center = (cx, cy)
    return moves


def _match_by_center(blk_list, cx: float, cy: float, rotation: float):
    return next(
        (
            blk for blk in blk_list or []
            if hasattr(blk, 'xyxy') and blk.xyxy is not None
            and is_close(block_center(blk)[0], cx, CENTER_TOLERANCE)
            and is_close(block_center(blk)[1], cy, CENTER_TOLERANCE)
            and is_close(getattr(blk, 'angle', 0), rotation, ANGLE_TOLERANCE)
        ),
        None,
    )


def find_block_for_item(item, blk_list):
    """Associa un item al suo TextBlock dopo la centratura.

    1. link esplicito (``item.block_center``, persistito nello stato);
    2. centro corrente dell'item;
    3. angolo in alto a sinistra (comportamento storico, item non centrati).
    """
    if item is None:
        return None

    linked = getattr(item, 'block_center', None)
    if linked:
        found = _match_by_center(blk_list, linked[0], linked[1], item.rotation())
        if found is not None:
            return found

    center = item.mapToScene(item.boundingRect().center())
    found = _match_by_center(blk_list, center.x(), center.y(), item.rotation())
    if found is not None:
        return found

    x1, y1 = item.pos().x(), item.pos().y()
    return next(
        (
            blk for blk in blk_list or []
            if hasattr(blk, 'xyxy') and blk.xyxy is not None
            and is_close(blk.xyxy[0], x1, 5)
            and is_close(blk.xyxy[1], y1, 5)
            and is_close(getattr(blk, 'angle', 0), item.rotation(), 1)
        ),
        None,
    )
