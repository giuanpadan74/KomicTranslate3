@echo off
setlocal
set VENV=%~dp0venv\Scripts\pyside6-lrelease.exe
set SRCDIR=%~dp0resources\translations
set OUTDIR=%SRCDIR%\compiled

for %%L in (de es fr it ja ko ru tr zh-CN) do (
    echo Compiling ct_%%L.ts ...
    "%VENV%" "%SRCDIR%\ct_%%L.ts" -qm "%OUTDIR%\ct_%%L.qm" || goto :error
)
echo Done.
exit /b 0

:error
echo Translation compilation failed.
exit /b 1
