## KomicTranslate3 v3.0.4

Questa release migliora la sezione Canvas/SVG, aggiunge il riempimento dei baloon
e raccoglie le correzioni a pennello, salvataggi e interfaccia delle ultime
settimane.

### Canvas / SVG

- Nuova cornice di selezione con 8 maniglie disegnate sopra tutti gli elementi:
  restano visibili e della stessa dimensione a qualsiasi zoom.
- Ridimensionamento con angoli proporzionali e angolo opposto fisso; i lati
  modificano una sola dimensione. Funziona anche con le forme ruotate.
- Rotazione attorno al centro con snap a 15° tenendo premuto Shift.
- Campi Larghezza/Altezza aggiornati in tempo reale durante il resize e
  disabilitati quando nessuna forma è selezionata.
- Con una forma ruotata, cambiare Larghezza/Altezza dalla sidebar mantiene
  fermo il centro.
- Rotazione salvata nel progetto `.ctpr` e inclusa negli export SVG, PNG e PDF.
- Selezione esclusiva tra forme SVG, caselle di testo e rettangoli.
- Le frecce spostano la forma selezionata (5 px, 1 px con Shift) con undo.

### Novità e correzioni

- Nuovo strumento **Riempi baloon**: campiona il colore e riempie l'area
  racchiusa dai bordi senza distruggere il pixmap della pagina.
- Pennello: tratti correttamente inclusi nei salvataggi `.cbz`, `.zip` e `.pdf`.
- Fast clean in inpainting disponibile solo in modalità manuale.
- Larghezza delle barre laterali memorizzata tra le sessioni.
- Caselle di testo con sfondo trasparente.
- Undo/redo per penna e secchiello.
- Penna e secchiello vengono disarmati quando si seleziona una casella.
- `comicsinfo.xml` salvato dentro il progetto `.ctpr`.
- Spostamento delle caselle con i tasti direzionali (Shift = passo fine).
- Marcatori numerati anche sulle caselle di testo dopo il rendering.

### Aggiornamenti tecnici

- Versione aggiornata a **3.0.4** in `app/version.py`, installer Windows/macOS,
  script DMG, workflow GitHub Actions, `BUILD.md` e `docs/FORK_*`.
- Changelog aggiornato in `history.txt`.
- Aggiunto test locale `tests/test_svg_interaction.py` per overlay, resize,
  rotazione, stato, undo ed export.

### Download

- **Windows**: `kt-3.0.4-win-setup.exe` (installer guidato)
- **macOS Apple Silicon**: `kt-3.0.4-mac.dmg`
- **macOS Intel**: `kt-3.0.4-mac-intel.dmg`

Gli installer vengono costruiti dai workflow GitHub Actions al push del tag
`v3.0.4`.
