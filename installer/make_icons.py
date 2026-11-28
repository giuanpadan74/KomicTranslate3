# -*- coding: utf-8 -*-
"""Genera icone .ico / .icns / logo.png da resources/icons/KT3.webp.

Uso:  python installer/make_icons.py
Richiede Pillow (presente in requirements.txt).
"""

import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "resources", "icons", "KT3.webp")
ICO = os.path.join(ROOT, "resources", "icons", "icon.ico")
FILE_ICO = os.path.join(ROOT, "resources", "icons", "file_icon.ico")
ICNS = os.path.join(ROOT, "resources", "icons", "icon.icns")
FILE_ICNS = os.path.join(ROOT, "resources", "icons", "file_icon.icns")
LOGO = os.path.join(ROOT, "installer", "logo.png")

SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def main():
    if not os.path.isfile(SRC):
        print(f"ERRORE: sorgente mancante: {SRC}")
        return 1

    im = Image.open(SRC)
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    # Ridimensiona con Lanczos (alta qualità) per ogni dimensione
    variants = [im.resize(s, Image.LANCZOS) for s in SIZES]

    # .ico multi-size (Windows)
    im.save(ICO, format="ICO", sizes=SIZES)
    im.save(FILE_ICO, format="ICO", sizes=SIZES)
    print(f"Generato: {ICO}")
    print(f"Generato: {FILE_ICO}")

    # .icns (macOS) — Pillow lo scrive in pure Python
    try:
        im.save(ICNS, format="ICNS")
        im.save(FILE_ICNS, format="ICNS")
        print(f"Generato: {ICNS}")
        print(f"Generato: {FILE_ICNS}")
    except Exception as exc:  # noqa: BLE001
        print(f"AVVISO: ICNS non generato ({exc}); userò ico su macOS")

    # Logo PNG per tkinter (splash dell'installer)
    im.save(LOGO, format="PNG")
    print(f"Generato: {LOGO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
