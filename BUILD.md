# Build & Distribuzione — KomicTranslate3

Come costruire i due distribuibili di KomicTranslate3, basata su
`ogkalu2/comic-translate` v2.8.9:

| File | Piattaforma | Cosa contiene |
|------|-------------|----------------|
| `kt-3.0.2-win-setup.exe` | Windows | **Installer guidato**: scarica Python se manca, crea `venv`, installa `requirements.txt`, verifica l'ambiente. |
| `kt-3.0.2-mac.dmg` | macOS **Apple Silicon (arm64)** | **App bundle** PyInstaller (`.app`) dentro un DMG, trascinabile in `/Applications`. |
| `kt-3.0.2-mac-intel.dmg` | macOS **Intel (x86_64)** | Stesso bundle, costruito su runner Intel. |

> Nota: il `.exe` Windows è un *setup* (come nell'originale KomicTranslate),
> mentre il `.dmg` macOS è un'app autonoma (come nel repo upstream). Sono i
> due formati che si vedono nei release assets di v2.8.9.

---

## Come si può fare — panoramica

Entrambi usano **PyInstaller**, ma con strategie diverse per piattaforma:

```
         WINDOWS                              macOS
   crea_setup.bat                     .github/workflows/build-macos-dmg.yml
   ├─ avvia.exe (launcher splash)     ├─ pyinstaller installer/ct-mac.spec
   ├─ backup.zip (sorgenti)           │     -> dist/Comic Translate.app
   └─ installer_exe.py + payload      └─ installer/builddmg.sh
        -> kt-3.0.2-win-setup.exe           -> kt-3.0.2-mac.dmg
```

---

## 1. Windows — `crea_setup.bat`

### Prerequisiti (solo macchina di build)
- Python 3.11+ (quello in `venv` va benissimo)
- Internet alla prima build (installa PyInstaller una volta)
- I file icona in `resources/icons/` (generati da `KT3.webp`)

### Comando
```bat
crea_setup.bat
```

### Cosa fa, passo passo
1. **Prepara PyInstaller** in `venv` (se manca lo installa).
2. **Compila `avvia.exe`** da `installer/launcher.py`: splash con il logo
   KT3 e avvio di `comic.py` col Python del `venv`.
3. **FASE 1 — backup**: copia le cartelle sorgente
   (`app docs imkit installer modules pipeline resources tests`) e i file
   root (`*.py *.bat *.txt *.md *.json LICENSE ...`) escludendo `venv`,
   `__pycache__`, `dist`, `build`; crea `Backups\KomicTranslate3_<DATA>.zip`
   (tiene gli ultimi 5).
4. **FASE 2 — exe**: incorpora lo zip come `payload.zip` dentro
   `installer/installer_exe.py` e compila
   `dist\KomicTranslate3_<DATA>.exe`.
5. **Self-test** dell'exe (`--self-test`) per verificare che il payload
   sia integro.

### Uso dell'exe sul nuovo PC
- Doppio click → guida grafica:
  - mostra i requisiti (Python, RAM, disco, GPU, WebView2);
  - se Python 3.11+ manca, lo scarica e installa da solo (per-utente);
  - chiede cartella di destinazione;
  - estrae i sorgenti, crea `venv`, installa `requirements.txt`,
    verifica gli import e crea `avvia.exe`.
- Avvio: doppio click su `avvia.exe`.

### Variante con zip già pronto
```bat
crea_setup.bat Backups\KomicTranslate3_20261126_1500.zip
```
Salta il backup e compila solo l'exe.

---

## 2. macOS — GitHub Actions

Il `.dmg` **non si può costruire su Windows**: serve un Mac. Il modo più
semplice è il workflow già pronto:

```
.github/workflows/build-macos-dmg.yml
```

### Come lanciarlo
1. Pusha il repo su GitHub.
2. Vai su **Actions → Build macOS DMG → Run workflow**.
   (Scatta anche automaticamente quando pushi un tag `v*`.)

### Cosa fa il workflow
Il job usa una **matrix a due runner**:

| Runner | Architettura | DMG | Artefatto |
|--------|--------------|-----|-----------|
| `macos-latest` | arm64 (Apple Silicon) | `kt-3.0.2-mac.dmg` | `KomicTranslate3-macOS` |
| `macos-15-intel` | x86_64 (Intel) | `kt-3.0.2-mac-intel.dmg` | `KomicTranslate3-macOS-Intel` |

Per ciascun runner:
1. Checkout + Python 3.12 + `pip install -r requirements.txt` + PyInstaller.
2. `brew install create-dmg`.
3. Rigenera le icone da `KT3.webp` (`installer/make_icons.py`).
4. `pyinstaller installer/ct-mac.spec` → `dist/Comic Translate.app`
   (con `MACOSX_DEPLOYMENT_TARGET=12.0`).
5. `installer/builddmg.sh 3.0.2 [suffisso]` → `dist/kt-3.0.2-mac[-intel].dmg`.
6. Upload dell'artefatto corrispondente.

> ⚠️ La versione minima **dichiarata** è macOS 12.0 (Monterey); il bundle non è
> firmato/notarizzato: su Mac recenti aprire con clic destro → Apri oppure
> `System Settings → Privacy & Security → Open Anyway`. I binari arm64 non
> girano su Mac Intel e viceversa: usa il DMG corrispondente alla tua CPU.
> I percorsi `datas` dello `.spec` sono assoluti (risolti da `ROOT`) perché
> PyInstaller li interpreta relativamente alla cartella `installer/`.
> Nella build Intel `PhotoshopAPI` viene escluso: le versioni ≥0.9.1 hanno
> solo wheel macOS arm64, e il supporto PSD è opzionale
> (`app/controllers/psd_support.py`). Gli altri motori di inferenza hanno
> wheel x86_64.

### Variante locale (su un Mac)
```bash
python -m pip install -r requirements.txt pyinstaller
python installer/make_icons.py
pyinstaller installer/ct-mac.spec
chmod +x installer/builddmg.sh && ./installer/builddmg.sh 3.0.2          # arm64
chmod +x installer/builddmg.sh && ./installer/builddmg.sh 3.0.2 -intel  # Intel
```

`builddmg.sh` usa `create-dmg` se disponibile, altrimenti ripiega su
`hdiutil` (nativo macOS, sempre presente).

---

## 3. GitHub Actions — Windows (opzionale)

`.github/workflows/build-windows.yml` fa la stessa cosa di `crea_setup.bat`
su `windows-latest` e carica l'artefatto `KomicTranslate3-Windows`.
Serve se vuoi produrre l'exe dal cloud invece che in locale.

---

## 4. Icone (logo KT3)

Tutte le icone derivano da `resources/icons/KT3.webp` (lo scudo KT3):

```bat
venv\Scripts\python.exe installer\make_icons.py
```

Genera:
- `resources/icons/icon.ico` e `file_icon.ico` (multi-size 16→256, Windows)
- `resources/icons/icon.icns` e `file_icon.icns` (macOS)
- `installer/logo.png` (splash tkinter dell'installer)

`crea_setup.bat` e i workflow rigenerano le icone in automatico.

---

## 5. Check rapido prima di distribuire

```bat
venv\Scripts\python.exe installer\launcher.py --check
dist\KomicTranslate3_<DATA>.exe --self-test
```

- `launcher.py --check` verifica che `venv` e `comic.py` siano a posto.
- `--self-test` verifica l'integrità del payload dentro l'exe.

---

## Note importanti

- **Non distribuire `venv`**: l'installer lo crea sul PC dell'utente.
  Il payload contiene solo sorgenti + `avvia.exe`.
- **Versione**: aggiorna `APP_VERSION` in `installer/installer_exe.py`,
  la versione nello spec (`CFBundleShortVersionString`) e i nomi dei workflow
  quando rilasci una nuova versione.
- **Dipendenze native**: `opencv-python`, `pywebview`, `PySide6` sono
  installate da `requirements.txt` sul PC dell'utente: niente DLL da
  impacchettare a mano nel payload Windows.
- **Prima build**: serve internet (PyInstaller e, per macOS, `create-dmg`).
