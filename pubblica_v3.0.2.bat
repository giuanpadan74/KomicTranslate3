@echo off
REM ============================================================
REM  Pubblica KomicTranslate3 v3.0.2 su GitHub
REM  Richiede GitHub CLI (gh) autenticato come giuanpadan74.
REM  Se non autenticato, il primo avvio chiedera' il login.
REM ============================================================

cd /d "%~dp0"

echo [1/4] Verifica autenticazione GitHub...
gh auth status
if errorlevel 1 (
    echo.
    echo GitHub CLI non autenticato. Avvio login...
    gh auth login --git-protocol https --web
)

echo.
echo [2/4] Commit modifiche...
git add -A
git commit -m "v3.0.2: fix pennello/GVB e disattiva update check automatico"

echo.
echo [3/4] Push su origin/main...
git push origin main

echo.
echo [4/4] Creazione release v3.0.2...
gh release create v3.0.2 --title "KomicTranslate3 v3.0.2" --notes-file RELEASE_NOTES_3.0.2.md

echo.
echo Fatto! Release pubblicata su:
echo https://github.com/giuanpadan74/KomicTranslate3/releases/tag/v3.0.2
pause
