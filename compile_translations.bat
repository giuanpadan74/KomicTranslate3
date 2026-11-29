@echo off
setlocal
set LRELEASE=%~dp0venv\Lib\site-packages\PySide6\lrelease.exe
set SRCDIR=%~dp0resources\translations
set OUTDIR=%SRCDIR%\compiled

if not exist "%LRELEASE%" (
    echo lrelease non trovato: %LRELEASE%
    goto :error
)

for %%L in (de es fr it ja ko ru tr zh-CN) do (
    echo Compiling ct_%%L.ts ...
    "%LRELEASE%" "%SRCDIR%\ct_%%L.ts" -qm "%OUTDIR%\ct_%%L.qm" || goto :error
)
echo Done.
exit /b 0

:error
echo Translation compilation failed.
exit /b 1
