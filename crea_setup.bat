@echo off
REM ============================================================
REM  KomicTranslate3 - Crea il distribuibile Windows in un colpo solo
REM
REM  Uso:  crea_setup.bat [percorso_backup.zip]
REM  Senza argomenti: crea il backup (Backups\KomicTranslate3_DATA_ORA.zip)
REM  e poi compila dist\kt-3.0.1-win-setup.exe con dentro il backup.
REM  Con un .zip esistente: salta il backup e compila solo l'exe.
REM
REM  Sul nuovo PC basta il singolo exe: guida, Python 3.12 automatico
REM  se manca, venv, dipendenze e verifica finale.
REM  Prima build richiede internet (installa PyInstaller una volta sola).
REM  --ci : modalita' automatica, nessuna pausa (per script/CI).
REM ============================================================
setlocal
cd /d "%~dp0"

set "PAUSE_CMD=pause"
if /I "%~1"=="--ci" (
    set "PAUSE_CMD=rem"
    shift
)

if "%~1"=="--help" goto :help
if "%~1"=="/?" goto :help

set "SRC=%~1"
if defined SRC (
    if not exist "%SRC%" (
        echo ERRORE: file non trovato: "%SRC%"
        %PAUSE_CMD%
        exit /b 1
    )
    echo Uso zip esistente, salto il backup: "%SRC%"
    goto :exe_phase
)

REM ---------- Python di build + PyInstaller (servono a entrambe le fasi) ----------
set "PYEXE="
if exist "venv\Scripts\python.exe" set "PYEXE=venv\Scripts\python.exe"
if "%PYEXE%"=="" (
    where python >nul 2>nul
    if %ERRORLEVEL% EQU 0 set "PYEXE=python"
)
if "%PYEXE%"=="" (
    echo ERRORE: nessun Python trovato (venv o PATH^).
    %PAUSE_CMD%
    exit /b 1
)

%PYEXE% -m PyInstaller --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Installo PyInstaller ^(serve internet, solo macchina di build^)...
    %PYEXE% -m pip install pyinstaller
    if %ERRORLEVEL% NEQ 0 (
        echo ERRORE: impossibile installare PyInstaller.
        %PAUSE_CMD%
        exit /b 1
    )
)

set "ICONARG="
if exist "resources\icons\icon.ico" set "ICONARG=--icon resources\icons\icon.ico"
set "LOGOARG="
if exist "installer\logo.png" set "LOGOARG=--add-data installer\logo.png;."

REM ---------- launcher avvia.exe (splash con logo KT3) ----------
echo Preparo avvia.exe...
%PYEXE% -m PyInstaller --noconfirm --clean --onefile --noconsole --name avvia %ICONARG% %LOGOARG% installer\launcher.py
if %ERRORLEVEL% NEQ 0 (
    echo ERRORE nella compilazione di avvia.exe.
    %PAUSE_CMD%
    exit /b 1
)
copy /y "dist\avvia.exe" "avvia.exe" >nul
del "dist\avvia.exe" 2>nul
if exist "avvia.spec" del "avvia.spec"
echo avvia.exe pronto.

REM ================= FASE 1: backup =================
echo.
echo  ===== FASE 1/2: backup =====
echo.
set "BACKUPDIR=%~dp0Backups"
if not exist "%BACKUPDIR%" (
    mkdir "%BACKUPDIR%"
    echo Cartella Backups creata.
)

for /f "delims=" %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set "TS=%%T"
set "ZIP=%BACKUPDIR%\KomicTranslate3_%TS%.zip"
set "STAGE=%BACKUPDIR%\Temp_%TS%"
if exist "%STAGE%" rmdir /s /q "%STAGE%"
mkdir "%STAGE%"

echo Raccolta file in corso...
echo Esclusioni: venv __pycache__ logs dist build .git
echo.

REM Rigenera le icone dal logo KT3 (Pillow e' in requirements.txt)
echo Aggiorno icone da resources\icons\KT3.webp...
%PYEXE% installer\make_icons.py

for %%D in (app docs imkit installer modules pipeline resources tests) do (
    if exist "%%D" call :rcopy "%%D"
)

for %%P in (*.py *.bat *.ps1 *.txt *.md *.json *.ttf *.otf *.woff *.woff2 LICENSE) do (
    if exist "%%P" copy /y "%%P" "%STAGE%\" >nul
)
REM launcher distribuito (il pattern sopra non copre .exe)
if exist "avvia.exe" copy /y "avvia.exe" "%STAGE%\" >nul

if not exist "%STAGE%\requirements.txt" (
    echo ERRORE: requirements.txt assente dallo staging, backup annullato.
    rmdir /s /q "%STAGE%"
    %PAUSE_CMD%
    exit /b 1
)
if not exist "%STAGE%\comic.py" (
    echo ERRORE: comic.py assente dallo staging, backup annullato.
    rmdir /s /q "%STAGE%"
    %PAUSE_CMD%
    exit /b 1
)
if not exist "%STAGE%\resources\icons\icon.ico" (
    echo AVVISO: nel backup manca resources\icons\icon.ico
)

echo.
echo Compressione in: "%ZIP%"
powershell -NoProfile -Command "Compress-Archive -Path '%STAGE%\*' -DestinationPath '%ZIP%' -Force"
if %ERRORLEVEL% NEQ 0 (
    echo ERRORE nella compressione.
    rmdir /s /q "%STAGE%"
    %PAUSE_CMD%
    exit /b 1
)
rmdir /s /q "%STAGE%"

if not exist "%ZIP%" (
    echo ERRORE: zip non creato.
    %PAUSE_CMD%
    exit /b 1
)
for %%S in ("%ZIP%") do echo Backup completato: %%~nxS ^(%%~zS byte^)
REM potatura: tieni gli ultimi 5 backup, elimina i piu' vecchi
set "KEPT=0"
for /f "delims=" %%Z in ('dir /b /o-d /a-d "%BACKUPDIR%\KomicTranslate3_*.zip" 2^>nul') do (
    set /a KEPT+=1 >nul
    call :prune_one "%%Z"
)
set "SRC=%ZIP%"

REM ================= FASE 2: exe =================
:exe_phase
echo.
echo  ===== FASE 2/2: eseguibile =====
echo.
echo Backup: "%SRC%"
REM nome exe = nome backup (cosi' la versione si distingue)
for %%B in ("%SRC%") do set "BNAME=%%~nB"
set "EXE=dist\%BNAME%.exe"
echo Exe: "%EXE%"
REM (Python di build gia' rilevato a inizio script)

if not exist "build_exe" mkdir "build_exe"
echo Copio il backup come payload...
copy /y "%SRC%" "build_exe\payload.zip" >nul
if %ERRORLEVEL% NEQ 0 (
    echo ERRORE nella copia del payload.
    %PAUSE_CMD%
    exit /b 1
)

echo.
echo Compilo l'exe (pochi minuti)...
%PYEXE% -m PyInstaller --noconfirm --clean --onefile --name "%BNAME%" %ICONARG% --add-data "build_exe\payload.zip;." %LOGOARG% installer\installer_exe.py
if %ERRORLEVEL% NEQ 0 (
    echo ERRORE nella compilazione.
    %PAUSE_CMD%
    exit /b 1
)

if not exist "%EXE%" (
    echo ERRORE: exe non generato.
    %PAUSE_CMD%
    exit /b 1
)

echo.
echo Self-test dell'exe (verifica payload incluso)...
"%EXE%" --self-test
if %ERRORLEVEL% NEQ 0 (
    echo ERRORE: self-test fallito, l'exe non e' affidabile.
    %PAUSE_CMD%
    exit /b 1
)

echo.
echo  ================================================
echo   EXE PRONTO: "%~dp0%EXE%"
for %%S in ("%EXE%") do echo   Dimensione: %%~zS byte
echo   Distribuisci questo singolo file sul nuovo PC:
echo   doppio click e segui la guida (se manca Python 3.12
echo   lo scarica e installa da solo^).
echo  ================================================
REM pulizia artefatti temporanei di build (exe e backup restano)
if exist "build" rmdir /s /q "build"
if exist "build_exe\payload.zip" del "build_exe\payload.zip"
if exist "%BNAME%.spec" del "%BNAME%.spec"
%PAUSE_CMD%
exit /b 0

:rcopy
robocopy "%~1" "%STAGE%\%~1" /E /XD venv .venv __pycache__ logs dist build /NFL /NDL /NJH /NJS /NP
if %ERRORLEVEL% GEQ 8 echo AVVISO: robocopy %~1, codice %ERRORLEVEL%
exit /b 0

:prune_one
if %KEPT% GTR 5 del "%BACKUPDIR%\%~1"
exit /b 0

:help
echo Uso: crea_setup.bat [--ci] [percorso_backup.zip]
echo   Senza argomenti: backup + exe in sequenza.
echo   Con uno .zip: salta il backup, compila solo l'exe.
echo   --ci: nessuna pausa, adatto a script automatici.
exit /b 0
