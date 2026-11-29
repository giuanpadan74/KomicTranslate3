## KomicTranslate3 v3.0.2

Questa release corregge la persistenza degli strumenti della Canvas nei progetti `.ctpr` e disattiva il controllo aggiornamenti automatico all'avvio.

### 🐛 Correzioni

- **Pennello (tratti vettoriali)**: i tratti ora vengono memorizzati correttamente nei progetti `.ctpr`. La causa era lo `zValue`: i tratti ricaricati avevano valore predefinito 0 e finivano **sotto l'immagine di sfondo**, sembrando spariti. Ora lo z-value viene salvato e ripristinato (0.8).
- **Undo/Redo del pennello**: anche i comandi di annullamento (`BrushStrokeCommand`, `ClearBrushStrokesCommand`, `EraseUndoCommand`) ora salvano e ripristinano lo z-value, così i tratti restano visibili dopo Undo/Redo.
- **Immagine incollata da GVB (Gemini Browser)**: la patch ora aggiorna `image_data` e `image_history`, quindi sopravvive al cambio pagina e al salvataggio/riapertura del progetto.
- **Controllo aggiornamenti all'avvio**: disattivato il controllo automatico in background. Resta disponibile il pulsante manuale **"Check Update"** nelle impostazioni.

### 🔧 Aggiornamenti tecnici

- Versione aggiornata a **3.0.2** in tutti i file di build, documentazione e workflow (`app/version.py`, installer, spec macOS, script DMG, GitHub Actions, `BUILD.md`, `docs/FORK_*`).
- Changelog aggiornato in `history.txt`.

### 📦 Download

- **Windows**: `kt-3.0.2-win-setup.exe` (installer guidato)
- **macOS Apple Silicon**: `kt-3.0.2-mac.dmg`
- **macOS Intel**: `kt-3.0.2-mac-intel.dmg`
