# 🛠️ KomicTranslate3 — Guida alle funzionalità del fork (Italiano)

> 🍴 **KomicTranslate3** è un fork comunitario di [ogkalu2/comic-translate](https://github.com/ogkalu2/comic-translate), basato sulla versione upstream **v2.8.9** (commit `8977b91`). I distribuibili portano il numero di versione **3.0.4**.
>
> 🎯 **Obiettivo:** rendere la catena OCR → traduzione → rendering più rapida, economica e facile da correggere — incluso un percorso basato sul browser che **non richiede chiavi API**.
>
> 🗓️ Sviluppo: 26–28 novembre 2026. Manutentore: l'autore del fork KomicTranslate3.
>
> 🇬🇧 [English version](FORK_EN.md) · 🏠 [Torna al README](../README.md)

---

## 📑 Indice

1. [🧭 Panoramica](#-panoramica)
2. [🖥️ Area di lavoro e flusso operativo](#️-area-di-lavoro-e-flusso-operativo)
3. [🌐 OCR e traduzione via browser (senza chiave API)](#-ocr-e-traduzione-via-browser-senza-chiave-api)
4. [🖌️ Strumenti Painting e Canvas](#️-strumenti-painting-e-canvas)
5. [✍️ Modifica e rendering del testo](#️-modifica-e-rendering-del-testo)
6. [📚 Metadati ComicInfo](#-metadati-comicinfo)
7. [👁️ Toggles di vista e marcatori](#️-toggles-di-vista-e-marcatori)
8. [⌨️ Scorciatoie da tastiera](#️-scorciatoie-da-tastiera)
9. [📦 Build, installer e CI](#-build-installer-e-ci)
10. [🌍 Localizzazione, icone e test](#-localizzazione-icone-e-test)
11. [🗓️ Registro modifiche](#️-registro-modifiche)
12. [⚠️ Note e limitazioni](#️-note-e-limitazioni)
13. [🚀 Come iniziare](#-come-iniziare)

---

## 🧭 Panoramica

| Area | 🆕 Cosa è stato aggiunto | ✨ Perché è utile |
|---|---|---|
| 🖥️ Interfaccia | Barra laterale riordinabile, pulsanti operativi spostabili, Rileva tutto | Un workspace costruito sul *tuo* flusso di lavoro |
| 🌐 Traduzione | Motore OCR/traduttore "Gemini browser", modalità un-passaggio | Usi la tua sessione browser già autenticata — **nessuna chiave API, nessun credito** |
| 🖌️ Modifica | Penna, secchiello, forme SVG, testo libero "Tastiera" | Correggi residui e aggiungi fumetti senza uscire dall'app |
| ✍️ Testo | Multi-selezione, rimozione a capo, centratura, editor traduzioni multiple | Meno lavoro manuale su ogni nuvola |
| 📚 Metadati | Scheda fumetto + ricerca su MangaDex / ComicsBox / Bedetheque | CBZ correttamente etichettati |
| 👁️ Vista | Nascondi testo, overlay Originale, marcatori numerati, adatta/scorri | Confronti subito risultato e originale |
| 📦 Distribuzione | Setup Windows `.exe`, `.dmg` macOS, GitHub Actions | Installazione in un clic su entrambe le piattaforme |
| 🌍 i18n | 191 nuove stringhe italiane, nuovo set di icone | Tutte le nuove funzioni sono localizzate |

---

## 🖥️ 1. Area di lavoro e flusso operativo

### 🔀 Barra laterale riordinabile
La barra destra non è più un blocco fisso: le sezioni si possono **trascinare per riordinarle** e l'ordine viene salvato in `QSettings` (`ui/right_sidebar_order`). Sezioni disponibili:

`Operazioni` · `Lingue e testo` · `Rendering del testo` · `Box Drawing` · `Inpainting` · `Painting` · `Canvas` · `GVB` · `Vista`

### ↔️ Operazioni: barra superiore *oppure* barra laterale
Un piccolo pulsante freccia sposta i sei pulsanti della pipeline e le loro opzioni tra la barra superiore e una griglia 2×3 nella barra laterale (`ui/operations_in_sidebar`):

1. 🔍 **Rileva** 2. 🧾 **Riconosci** 3. 🌐 **Traduci**
4. ✂️ **Segmenta** 5. 🧽 **Pulisci** 6. 🎨 **Renderizza**

### 🔍 Rileva tutto / 🌐 Traduci tutto
* **Rileva tutto** esegue il rilevamento del testo una sola volta su tutte le pagine, memorizza le caselle e mostra un riepilogo (caselle / pagine). Dopo il completamento viene disabilitato; le modifiche manuali lo invalidano così le caselle eliminate non ricompaiono. Non disponibile in modalità Webtoon.
* **Traduci tutto** è analogamente protetto da doppie esecuzioni; il "batch gate" si azzera quando apri un nuovo progetto o cambi l'elenco immagini.
* I batch falliti o annullati non mostrano più un falso messaggio di "traduzione completata".

### 🥇 Feedback visivo con bordo dorato
Le operazioni manuali completate ricevono un **bordo dorato cumulativo** (`3px solid #FFD700`, come nella v2) sul pulsante corrispondente; i passaggi successivi restano attenuati finché non vengono raggiunti. Nuovo progetto, apertura o errore azzerano le evidenziature. Modifiche a caselle, testo e salvataggi mantengono lo stato sincronizzato.

### 🕘 Pannello History
Un nuovo pulsante nella barra sinistra apre una finestra modale che mostra `history.txt`, il registro di sviluppo leggibile dall'utente. È in sola lettura; la modifica è protetta da password. Pulsanti: `Modifica`, `Salva`, `Chiudi`.

### 🖼️ Aiuti alla navigazione
Nuovi pulsanti nella barra sinistra: **adatta alla larghezza**, **adatta all'altezza**, **scorri su**, **scorri giù** (¼ della vista per passo) e lo strumento **Pan Image** selezionabile. Il pulsante Salva ora suggerisce il nome dell'immagine corrente invece di `untitled.*`.

---

## 🌐 2. OCR e traduzione via browser (senza chiave API)

È il cuore del fork: invece di pagare ogni chiamata API, l'app guida **la tua scheda Gemini già autenticata** in una finestra pywebview, legge la risposta dal DOM/degli appunti e la riscrive nel progetto. La sessione viene persistita (`%APPDATA%\KomicTranslate\gemini_session`): fai il login una sola volta.

### 🤖 Un nuovo motore nei menu
* **OCR**: `Gemini browser` — trascrizione da pagina numerata o collage etichettato.
* **Traduttore**: `Gemini browser` — traduzione con contesto di pagina intera e, opzionalmente, dell'immagine stessa.
* Entrambi compaiono come voci locali a zero crediti nelle Impostazioni e sopravvivono all'aggiornamento del catalogo remoto. Le factory controllano i motori browser **prima** di quelli con chiave API/token, così "Gemini" non ruba la chiave al browser.
* Per i siti browser la validazione login/chiave API viene saltata (`pipeline_config.py`).

### ⚡ Modalità un-passaggio (OCR + traduzione in una sola chiamata)
Quando sono selezionati sia l'OCR browser sia un traduttore browser con supporto immagine, e tutte le caselle sono vuote, la pipeline unisce i due passaggi:

1. una **copia della pagina** viene disegnata con cerchi rossi numerati (`block_N` posizionati dentro/sopra ogni nuvola);
2. la pagina viene compressa in JPEG fino a ≤ 1,5 MB;
3. un unico prompt chiede `{"block_N": {"orig": "...", "transl": "..."}}`;
4. i risultati vengono scritti direttamente in `blk.text` **e** `blk.translation`;
5. un report di qualità segnala `filled / missing / empty_transl / suspicious` (controllo degli intervalli Unicode contro parafrasi);
6. le caselle vuote possono essere recuperate con l'OCR locale come fallback.

Usato nei flussi batch, webtoon batch e manuale; i risultati vengono memorizzati nella cache, quindi le riesecuzioni saltano le pagine già completate.

### 🧾 Percorso di sola trascrizione
Un collage alternativo (`modules/ocr/collage.py`) ritaglia ogni nuvola e la dispone con un'etichetta rossa; il modello restituisce `{"block_N": "testo originale"}` e viene compilato solo `blk.text`.

### 📋 Gestione robusta della risposta
* **Copy guard** (`gemini_copy_guard.py`) attende il pulsante "Copia risposta", mai quello "Copia prompt", e verifica il clic prima di proseguire.
* **Fallback appunti** (`gemini_clipboard_fallback.py`) rilegge gli appunti più volte quando i selettori DOM cambiano.
* **Riparazione JSON** (`gemini_translation_payload.py`, `translator_utils.py`): vengono recuperati code fence, chiavi `block_N` non quotate, JSON troncato, virgolette non escape, chiavi 0-based vs 1-based e virgolette avvolgenti (`«…»`, `“…”`); come ultima risorsa un regex salva i singoli blocchi.
* **Loop browser autoriparante**: dopo ripetuti errori JS la pagina si ricarica e lo stato si azzera; timeout dinamico `600s + 30s × (blocchi−1)` (max 40 min); gestione dei pulsanti stop/copia/consenso e clic "nuova chat" per evitare contesto stale.
* **Fix del crash cross-thread**: le chiamate pywebview vengono indirizzate al thread principale Qt (`modules/utils/main_thread.py`), risolvendo i crash di "Traduci tutto" dopo la ricezione del JSON da Gemini.
* L'allegato immagine prova in ordine: **clipboard di Windows + Ctrl+V reale** (con verifica del focus della finestra) → **DataTransfer diretto** sull'`input[type=file]` già presente nel DOM (senza cliccare "+") → **eventi sintetici paste/drop** sul composer → come ultima riserva il click sul "+" del composer, cercato solo dentro la sua toolbar e con punteggio per parole chiave (resiste ai cambi di etichetta/lingua di Gemini). Verifica dell'allegato con più segnali indipendenti e diagnostica DOM esplicita al fallimento.

### 🎛️ Editor di prompt (Impostazioni)
Quattro prompt modificabili, ciascuno con preset e pulsanti **Carica / Salva con nome / Salva / Elimina** (`config/prompts.json`):

| 🔧 Prompt | 🎯 Utilizzo | 🔤 Segnaposto |
|---|---|---|
| Prompt di rileva | OCR / trascrizione | `{n}` |
| Prompt un-passaggio | OCR+traduzione in un colpo | `{n}`, `{target_lang}` |
| Prompt di traduzione | traduzione browser | `{t_lang}` |
| Prompt di rilevamento | detector | — |

I valori predefiniti sono istruzioni in italiano che richiedono JSON compatto su una sola riga: `{"block_1": ...}`.

### 🧩 Registry dei siti e diagnostica
`modules/browser_sites/` descrive i siti come dati (selettori, supporto immagine, ritardi). Gemini è il predefinito visibile (`https://gemini.google.com/app?hl=it`, 8 s tra pagine); è presente un adattatore `Dola` nascosto e sperimentale con selettori non verificati. `python -m modules.browser_sites.probe Gemini` apre lo stesso profilo persistente e riporta quali selettori corrispondono — senza inviare nulla.

### 🪟 GVB — ritaglio di regione con Gemini
Uno strumento browser separato per correzioni **immagine → immagine**:

1. 🪄 clicchi **seleziona regione** e tracci un rettangolo sull'immagine;
2. 🖼️ il ritaglio viene allegato automaticamente a una finestra Gemini, con un prompt facoltativo salvato tramite il pulsante **PROMPT**;
3. 💬 modifichi/generi l'immagine in Gemini e **copi l'immagine risultante**;
4. 📥 clicchi **applica regione** → l'immagine negli appunti viene ricomposta nel rettangolo originale, con **annulla** e controlli di firma per evitare di riapplicare l'immagine sorgente.

La sezione GVB nella barra laterale contiene: `magic-select` · `stamp-post` · `PROMPT` · `Gemini Browser`.

---

## 🖌️ 3. Strumenti Painting e Canvas

### 🖊️ Penna
Disegna tratti a mano libera sulla pagina nel colore scelto **con alfa**, con anteprima del cursore semitrasparente e dimensione regolabile (1–50). I tratti sono annullabili (`BrushStrokeCommand`) e non vengono confusi con le maschere di inpainting.

### 🪣 Secchiello
Riempimento con `cv2.floodFill` ( intervallo fisso), tolleranza configurabile (0–100, predefinito 32), annullabile (`BucketFillCommand`), con i dati immagine del controller mantenuti sincronizzati.

### 🧩 Canvas / forme SVG
Attivi lo strumento Canvas e cliccate su un'area vuota della pagina: si apre il selettore di un SVG da `resources/baloons/` (rettangoli, ellissi, nuvole comic "dig"/"marvel"/"perga", filigrane, QR). Le forme si possono **spostare, ridimensionare, ricolorare** (riempimento/bordo/spessore), portare avanti/indietro (`bring_to_front`, `send_to_back`), salvare di nuovo in SVG, eliminare e compaiono anche nel PNG esportato. Il fork include 13 nuove risorse SVG. I comandi di annulla coprono inserimento, eliminazione, trasformazione, stile e z-order.

### ⌨️ "Tastiera" (testo libero)
Strumento selezionabile: cliccando in un punto qualsiasi della pagina si inserisce una casella di testo libera ("testo qui") usando **le impostazioni correnti** di font, dimensione, allineamento, contorno e grassetto/corsivo/sottolineato. Entra subito in modifica con il segnaposto selezionato e crea un solo passaggio di annulla.

---

## ✍️ 4. Modifica e rendering del testo

* ☑️ **Seleziona tutte le caselle** — multi-seleziona tutti i item di testo e cambia gli attributi del font per tutti insieme; i campi mostrano `[N caselle selezionate]`.
* ↵ **Rimuovi a capo** — normalizza `\r`, `\n`, U+2028/2029 in spazi negli elementi selezionati o nel campo TARGET, preservando la formattazione dei caratteri.
* 🎯 **Centratura automatica** — dopo il rendering il testo viene ricentrato sul centro visivo della nuvola (funziona anche con rotazione/scala); sono disponibili anche il pulsante manuale **Centra** e `Ctrl+Shift+C`. Il centro della nuvola viene salvato nel progetto (`block_center`).
* 📝 **La Traduzione** — apre un editor di traduzioni pagina per pagina (sorgente in sola lettura, target modificabile, righe ad altezza automatica, bozze conservate durante la navigazione) e applica tutte le modifiche in un unico passaggio annullabile.
* 🌙 **Fix incolla in tema scuro** — incollare nel TARGET non produce più testo scuro/invisibile.
* 🔤 I tasti freccia spostano l'elemento selezionato di 5 px (1 px con Shift) con annulla; senza selezione mantengono la navigazione tra pagine.
* 💾 **Salva tutte le immagini** — esporta ogni pagina con nomi leggibili (`etichetta archivio + pageNNN`), chiedendo se salvare la pagina corrente o tutte; l'esportazione CBZ/ZIP può includere `ComicInfo.xml`.

---

## 📚 5. Metadati ComicInfo

* 🃏 **Scheda fumetto** (`Ctrl+I`) — modulo con Series, Volume, Number, Title, Writer, Penciller, CoverArtist, Publisher, Year, PageCount, Genre, LanguageISO, Summary, Manga, Translator.
* 🔎 **Ricerca titolo** con checkbox MangaDex / ComicsBox / Bedetheque, barra di avanzamento, elenco risultati, vista diff rispetto ai dati esistenti e pulsanti di unione/suggerimento.
* 💾 Legge/scrive il sidecar `ComicInfo.xml` accanto all'archivio (con riutilizzo case-insensitive), deduce `Series`/`Writer` dai nomi delle cartelle, inferisce numero di pagine e lingua dal progetto corrente e incorpora l'XML negli archivi esportati. Nei progetti `.ctpr` l'XML viene salvato **dentro il progetto** (nessuna richiesta di cartella esterna) e un sidecar esistente viene importato automaticamente in carico.
* I dati vengono serializzati nel manifest del progetto e sopravvivono alla migrazione da progetti legacy.

---

## 👁️ 6. Toggles di vista e marcatori

| 🎛️ Controllo | 📖 Effetto |
|---|---|
| **Nascondi / Mostra Testo** | Nasconde tutto il testo in tutte le pagine (stato memorizzato per pagina e nel progetto) |
| **Originale** | Overlay dell'immagine sorgente intatta con badge rosso "ORIGINAL" |
| **Marcatori** | **Cerchi rossi numerati** sulle caselle rilevate (al posto dei vecchi bordi gialli), sincronizzati dopo le modifiche |
| **Centra** | Ricentra tutto il testo sulle nuvolette |
| **Adatta larghezza/altezza**, **scorri su/giù**, **Pan** | Lettura e navigazione più rapide |

---

## ⌨️ 7. Scorciatoie da tastiera

| ⌨️ Scorciatoia | 🛠️ Azione |
|---|---|
| `S` | Attiva/disattiva lo strumento forme SVG |
| `Shift+Delete` | Elimina la forma SVG selezionata |
| `Ctrl+F` | Porta in primo piano la forma selezionata |
| `Ctrl+B` | Porta in secondo piano la forma selezionata |
| `Ctrl+Shift+C` | Centra tutte le caselle di testo nelle nuvolette |
| `Ctrl+I` | Apri la scheda fumetto |
| `← / →` | Pagina precedente / successiva (con un elemento selezionato lo sposta) |
| `Ctrl + rotellina` | Zoom |

Tutte le nuove azioni rispettano il focus dei campi di testo e richiedono un'area di lavoro attiva.

---

## 📦 8. Build, installer e CI

* 🪟 **Windows** — `crea_setup.bat` crea `dist/KomicTranslate3_<data>.exe`: installer guidato (splash KT3) che scarica Python se manca, crea il venv, installa `requirements.txt`, verifica gli import e crea `avvia.exe`. `avvia.bat` è un launcher leggero dai sorgenti.
* 🍎 **macOS** — `.github/workflows/build-macos-dmg.yml` (attivo anche sui tag `v*`) crea **due** DMG tramite matrix: `kt-3.0.4-mac.dmg` (Apple Silicon, `macos-latest`) e `kt-3.0.4-mac-intel.dmg` (Intel, `macos-15-intel`), usando `installer/ct-mac.spec` + `builddmg.sh` (`create-dmg` o `hdiutil` nativo). Bundle id `com.komictranslate.kt3`, deployment target macOS 12+; non firmato, quindi al primo avvio usare clic destro → Apri.
* ☁️ **CI** — nuovo `.github/workflows/build-windows.yml` produce lo stesso installer nel cloud; artefatti `KomicTranslate3-Windows` / `KomicTranslate3-macOS`.
* 🎨 **Branding** — nuovo scudo KT3 (`KT3.webp`) da cui `installer/make_icons.py` genera tutte le icone `.ico`, `.icns` e lo splash.
* 📖 **BUILD.md** (in italiano) documenta la procedura di rilascio completa. Gli artefatti di build (`dist/`, `Backups/`, `avvia.exe`, `.spec` datati) sono esclusi da git.
* 📦 Nuove dipendenze: `opencv-python>=4.9.0`, `pywebview>=6.0.0`.

---

## 🌍 9. Localizzazione, icone e test

* 🇮🇹 `ct_it.ts` è cresciuto di circa 191 messaggi (nessuno rimosso) coprendo tutte le nuove finestre e pulsanti; tutte e nove le coppie `.ts`/`.qm` sono state rigenerate.
* 🔣 Nuove icone SVG: `pen-line`, `paint-bucket`, `enter-crossed`, `keyboard`, `magic-select`, `stamp-post`, `fit-width-max`, `fit-height-max`, `history_icon`, `bring_to_front`, `send_to_back`, `delete`.
* 🧪 Nuova suite `tests/` che copre ComicInfo, spostamento con frecce, centratura del testo, stile della Tastiera, editor traduzioni, factory/finestra browser, routing un-passaggio e helper JSON.

---

## 🗓️ 10. Registro modifiche (da `history.txt`)

**28 novembre 2026** — Strumenti Painting · strumenti Canvas · nuovi marcatori · fix delle virgolette in Riconosci · centratura automatica a fine rendering · pulsante centratura manuale · Tastiera che usa le impostazioni carattere correnti · editor "La Traduzione" · Scheda fumetto · pulsanti barra superiore spostabili nella barra destra · sezioni riordinabili.

**27 novembre 2026** — pulsante marcatori · Tastiera per caselle libere · incolla nel TARGET sempre bianco in tema scuro · bordature cumulative dei pulsanti manuali · selezione multipla con un tasto e cambio font su tutti · fix crash "Traduci tutto" dopo JSON Gemini · salvataggio multiplo JPG/PNG con nomi originali · un-passaggio · ↵ rimuovi a capo · GVB completo nella barra laterale_destra · tasti Nascondi testo e Originale · caselle evidenziate al posto dei vecchi marcatori.

**26 novembre 2026** — pulsante History nella barra sinistra · Gemini Browser in Riconosci e Segmenta · Rileva tutto e Traduci tutto.

---

## ⚠️ 11. Note e limitazioni

* Alcuni moduli di infrastruttura (`gemini_browser_pipeline/*`, `automator_bridge`, il sito nascosto `Dola`, `MiniBrowser`) sono presenti ma **non collegati al percorso principale** di produzione; sono usati dai test e utili per sperimentazioni.
* Il secchiello è attualmente sincronico (annullabile, ma può bloccare su pagine molto grandi).
* La password per modificare History è codificata in `window.py`.
* Le patch GVB si applicano con il pulsante esplicito **applica regione**, non automaticamente alla chiusura del browser.
* Il fork riguarda l'app desktop; l'estensione browser upstream è invariata.
* L'automazione browser dipende dal DOM di Gemini: i selettori sono centralizzati in `modules/browser_sites/` e `gemini_response_js_*` e potrebbero richiedere aggiornamenti quando il sito cambia.

---

## 🚀 12. Come iniziare

```bash
git clone https://github.com/giuanpadan74/KomicTranslate3.git
cd comic-translate
uv init --python 3.12
uv add -r requirements.txt --compile-bytecode
uv run comic.py
```

Poi apri **Impostazioni → OCR / Traduttore → Gemini browser**, accedi una volta nella finestra browser e prova **Rileva tutto → traduzione un-passaggio**. Vedi [BUILD.md](../BUILD.md) per gli installer pronti e `history.txt` per le note di sviluppo originali.
