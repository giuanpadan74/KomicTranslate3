# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec per KomicTranslate3 su macOS.

Uso:  pyinstaller installer/ct-mac.spec
Produce: dist/Comic Translate.app

Le icone vengono da resources/icons (generate da KT3.webp con make_icons.py).
"""

import os

block_cipher = None

ROOT = os.getcwd()
APP_NAME = "Comic Translate"
ICON_ICO = os.path.join(ROOT, "resources", "icons", "icon.ico")
ICON_ICNS = os.path.join(ROOT, "resources", "icons", "icon.icns")

# PyInstaller risolve i percorsi relativi dei datas rispetto alla cartella
# del .spec (installer/), quindi qui servono percorsi assoluti basati su ROOT.
datas = [
    (os.path.join(ROOT, "resources"), "resources"),
    (os.path.join(ROOT, "app", "ui", "dayu_widgets"), os.path.join("app", "ui", "dayu_widgets")),
    (os.path.join(ROOT, "imkit"), "imkit"),
]

hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtSvg",
    "PySide6.QtNetwork",
    "webview",
    "webview.platforms.cocoa",
    "cv2",
    "numpy",
    "PIL",
    "onnxruntime",
    "py7zr",
    "rarfile",
    "pypdfium2",
    "keyring",
    "jaconv",
    "shapely",
    "pyclipper",
    "PhotoshopAPI",
    "requests",
    "certifi",
    "msgpack",
    "mahotas",
]

a = Analysis(
    [os.path.join(ROOT, "comic.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="comic",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON_ICO,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)

app = BUNDLE(
    coll,
    name=APP_NAME + ".app",
    icon=ICON_ICNS,
    bundle_identifier="com.komictranslate.kt3",
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": "3.0.1",
        "CFBundleVersion": "3.0.1",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
    },
)
