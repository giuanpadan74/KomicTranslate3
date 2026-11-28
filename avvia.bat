@echo off
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [AVVIA] ERRORE: venv non trovato in "%cd%\venv"
    echo [AVVIA] Crea il venv con: python -m venv venv
    echo [AVVIA] Poi installa le dipendenze: venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

call venv\Scripts\activate

rem Preflight: dipendenze critiche installate PRIMA di avviare.
rem Un ImportError a meta' pipeline e' molto piu' difficile da capire.
rem Nota: il package pip si chiama "pywebview", il modulo "webview".
venv\Scripts\python.exe -c "import cv2, PySide6, webview" 2>nul
if errorlevel 1 (
    echo [AVVIA] ERRORE: mancano dipendenze nel venv:
    venv\Scripts\python.exe -c "import importlib.util as u; [print('   MANCA', m, '->  venv\\Scripts\\python.exe -m pip install', {'cv2':'opencv-python','webview':'pywebview','PySide6':'pyside6-essentials'}.get(m,m)) for m in ('cv2','PySide6','webview') if u.find_spec(m) is None]"
    echo [AVVIA] Oppure reinstalla tutto:
    echo         venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

rem Nota: "python comic.py" usa l'interprete di sistema (py.exe); usare
rem sempre python.exe del venv per garantire cv2/pywebview/PySide6.
venv\Scripts\python.exe comic.py
pause
