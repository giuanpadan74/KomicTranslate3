# 🛠️ KomicTranslate3 — Fork Feature Guide (English)

> 🍴 **KomicTranslate3** is a community fork of [ogkalu2/comic-translate](https://github.com/ogkalu2/comic-translate), based on upstream **v2.8.9** (commit `8977b91`). Distributables carry version **3.0.4**.
>
> 🎯 **Goal:** make the OCR → translation → rendering pipeline faster, cheaper and easier to correct — including a browser-driven route that needs **no API key**.
>
> 🗓️ Development log: 26–28 November 2026. Maintainer: the KomicTranslate3 fork author.
>
> 🇮🇹 [Versione italiana](FORK_IT.md) · 🏠 [Back to README](../README.md)

---

## 📑 Table of contents

1. [🧭 At a glance](#-at-a-glance)
2. [🖥️ Workspace & workflow](#️-workspace--workflow)
3. [🌐 Browser OCR & translation (no API key)](#-browser-ocr--translation-no-api-key)
4. [🖌️ Painting & Canvas tools](#️-painting--canvas-tools)
5. [✍️ Text editing & rendering](#️-text-editing--rendering)
6. [📚 ComicInfo metadata](#-comicinfo-metadata)
7. [👁️ View toggles & markers](#️-view-toggles--markers)
8. [⌨️ Keyboard shortcuts](#️-keyboard-shortcuts)
9. [📦 Builds, installers & CI](#-builds-installers--ci)
10. [🌍 Localization, icons & tests](#-localization-icons--tests)
11. [🗓️ Changelog](#️-changelog)
12. [⚠️ Notes & limitations](#️-notes--limitations)
13. [🚀 Getting started](#-getting-started)

---

## 🧭 At a glance

| Area | 🆕 What was added | ✨ Why it matters |
|---|---|---|
| 🖥️ UI | Reorderable right sidebar, movable operation buttons, Detect All | Build a workspace that matches *your* routine |
| 🌐 Translation | "Gemini browser" OCR/translator, single-pass mode | Use your own logged-in browser session — **no API key, no credits** |
| 🖌️ Editing | Pen, bucket fill, SVG shapes, free-text "Tastiera" tool | Fix leftovers and add speech bubbles without leaving the app |
| ✍️ Text | Multi-select, remove line breaks, auto-center, batch translation editor | Less manual fiddling with every balloon |
| 📚 Metadata | ComicInfo card + search on MangaDex / ComicsBox / Bedetheque | Ship properly tagged CBZ archives |
| 👁️ View | Hide text, Original overlay, numbered markers, fit/scroll | Compare result vs. original at a glance |
| 📦 Packaging | Windows setup `.exe`, macOS `.dmg`, GitHub Actions | One-click install on both platforms |
| 🌍 i18n | 191 new Italian UI strings, new icon set | Fully localized new features |

---

## 🖥️ 1. Workspace & workflow

### 🔀 Reorderable sidebar
The right sidebar is no longer a fixed stack. Sections can be **dragged to reorder** and the layout is remembered in `QSettings` (`ui/right_sidebar_order`). Available sections:

`Operazioni` · `Lingue e testo` · `Rendering del testo` · `Box Drawing` · `Inpainting` · `Painting` · `Canvas` · `GVB` · `Vista`

### ↔️ Operations: top bar *or* sidebar
A small toggle moves the six pipeline buttons and their options between the top toolbar and a 2×3 grid in the sidebar (`ui/operations_in_sidebar`):

1. 🔍 **Rileva** (detect) 2. 🧾 **Riconosci** (OCR) 3. 🌐 **Traduci** (translate)
4. ✂️ **Segmenta** 5. 🧽 **Pulisci** (inpaint) 6. 🎨 **Renderizza** (render)

### 🔍 Detect All / 🌐 Translate All
* **Detect All** runs text detection once across all pages, caches the boxes and shows a summary toast (boxes / pages). It is automatically disabled once done, and manual edits invalidate it so deleted boxes do not come back. Not available in Webtoon mode.
* **Translate All** is similarly guarded against double runs; a batch gate resets when you open a new project or change the image list.
* Failed or cancelled batches no longer show a false "translation complete" message.

### 🥇 Gold-border progress feedback
Completed manual operations get a cumulative **gold border** (`3px solid #FFD700`, just like v2) on the corresponding button; later steps stay dimmed until reached. New/open project or an error clears the highlights. `RectItem` edits, text edits and saves keep the state in sync.

### 🕘 History panel
A new button in the left rail opens a modal viewer for `history.txt` — the human-readable development log. It is read-only by default; editing is protected by a password. Buttons: `Modifica`, `Salva`, `Chiudi`.

### 🖼️ Navigation helpers
New left-rail buttons: **fit width**, **fit height**, **scroll up**, **scroll down** (¼ viewport per step) and a checkable **Pan Image** tool. The Save button now suggests the current image's filename instead of `untitled.*`.

---

## 🌐 2. Browser OCR & translation (no API key)

This is the core of the fork: instead of paying per API call, the app drives **your own logged-in Gemini tab** through a pywebview window, reads the answer from the DOM/clipboard and writes it back into the project. The session is persisted (`%APPDATA%\KomicTranslate\gemini_session`), so you log in once.

### 🤖 A new engine in the dropdowns
* **OCR**: `Gemini browser` — transcription from a numbered page or a labelled collage.
* **Translator**: `Gemini browser` — translation with full-page context and, optionally, the image itself.
* Both appear as local, zero-credit entries in Settings and survive remote catalog refreshes. The factories check the browser engines *before* the API-key/token engines, so "Gemini" does not steal the browser key.
* Login/API-key validation is skipped for browser sites (`pipeline_config.py`).

### ⚡ Single-pass mode (OCR + translation in one call)
When the browser OCR **and** a browser translator with image support are selected, and all blocks are empty, the pipeline merges the two steps:

1. a **copy of the page** is drawn with red numbered circles (`block_N` badges placed on/above each bubble);
2. the page is JPEG-compressed to ≤ 1.5 MB;
3. one prompt asks for `{"block_N": {"orig": "...", "transl": "..."}}`;
4. results are written straight into `blk.text` **and** `blk.translation`;
5. a quality report flags `filled / missing / empty_transl / suspicious` (Unicode range check against paraphrases);
6. empty blocks can be rescued with the local OCR engine as a fallback.

Used in batch, webtoon batch and manual workflows; results are cached so re-runs skip completed pages.

### 🧾 Transcription-only route
An alternative collage (`modules/ocr/collage.py`) crops each bubble and lays it out with a red label; the model returns `{"block_N": "original text"}` and only `blk.text` is filled.

### 📋 Robust response handling
* **Copy guard** (`gemini_copy_guard.py`) waits for the *response* copy button, never the prompt copy button, and verifies the click before continuing.
* **Clipboard fallback** (`gemini_clipboard_fallback.py`) re-reads the clipboard several times when the DOM selector drifts.
* **JSON repair** (`gemini_translation_payload.py`, `translator_utils.py`): code fences, unquoted `block_N` keys, truncated JSON, unescaped quotes, 0-based vs 1-based keys and enclosing quotes (`«…»`, `“…”`) are all recovered; a regex last resort salvages individual blocks.
* **Self-healing browser loop**: on repeated JS failures the page reloads and state resets; dynamic timeout `600s + 30s × (blocks−1)` (max 40 min); stop/copy/consent selectors are handled, plus a fresh-chat click to avoid stale context.
* **Cross-thread crash fix**: pywebview calls are marshalled onto the Qt main thread (`modules/utils/main_thread.py`), fixing "Translate All" crashes after Gemini JSON.
* Image attachment tries, in order: **Windows clipboard + real Ctrl+V** (with foreground-focus verification) → **direct DataTransfer** into the `input[type=file]` already in the DOM (no "+" click) → **synthetic paste/drop events** on the composer → as a last resort the "+" click, searched only inside the composer toolbar and keyword-scored (survives Gemini label/language changes). Attachment is verified with several independent signals, with explicit DOM diagnostics on failure.

### 🎛️ Prompt editors (Settings)
Four editable prompts, each with presets and **Carica / Salva con nome / Salva / Elimina** (`config/prompts.json`):

| 🔧 Prompt | 🎯 Used for | 🔤 Placeholders |
|---|---|---|
| Prompt di rileva | OCR / transcription | `{n}` |
| Prompt un-passaggio | single-pass OCR+translation | `{n}`, `{target_lang}` |
| Prompt di traduzione | browser translation | `{t_lang}` |
| Prompt di rilevamento | detector | — |

Defaults are Italian instructions that demand compact single-line JSON `{"block_1": ...}`.

### 🧩 Site registry & diagnostics
`modules/browser_sites/` describes sites as data (selectors, image support, delays). Gemini is the visible default (`https://gemini.google.com/app?hl=it`, 8 s between pages); a hidden experimental `Dola` adapter is present with unverified selectors. `python -m modules.browser_sites.probe Gemini` opens the same persisted profile and reports which selectors match — without sending anything.

### 🪟 GVB — Gemini region patch
A separate browser tool for **image-to-image fixes**:

1. 🪄 click **region select**, drag a rectangle on the page (rubber band);
2. 🖼️ the crop is attached automatically to a Gemini window, with an optional saved prompt (`PROMPT` button);
3. 💬 you edit/generate the image in Gemini and **copy the result image**;
4. 📥 click **apply region** → the clipboard image is composited back at the original rectangle, with **undo** support and signature checks to avoid re-applying the source image.

The GVB row lives in the right sidebar: `magic-select` · `stamp-post` · `PROMPT` · `Gemini Browser`.

---

## 🖌️ 3. Painting & Canvas tools

### 🖊️ Pen
Draw free-hand strokes on the page in a chosen colour **with alpha**, with a live semi-transparent cursor preview and adjustable size (1–50). Strokes are undoable (`BrushStrokeCommand`) and are explicitly *not* mistaken for inpainting masks.

### 🪣 Bucket fill
Flood fill with `cv2.floodFill` (fixed range), configurable tolerance (0–100, default 32), undoable (`BucketFillCommand`), with the controller image data kept in sync.

### 🧩 Canvas / SVG shapes
Click the Canvas tool and then click empty page space to pick an SVG from `resources/baloons/` (rectangles, ellipses, comic-style "dig"/"marvel"/"perga" balloons, watermarks, QR). Shapes can be **moved, resized, recoloured** (fill/border/width), raised/lowered (`bring_to_front`, `send_to_back`), saved back to SVG, deleted, and are included in exported PNGs. 13 new SVG assets ship with the fork. Undo commands cover insert, delete, transform, style and z-order.

### ⌨️ "Tastiera" (free text)
A checkable tool: click anywhere on the page to drop a free text box ("testo qui") using the **current** font, size, alignment, outline and bold/italic/underline settings. It enters edit mode immediately with the placeholder selected and creates a single undo step.

---

## ✍️ 4. Text editing & rendering

* ☑️ **Select all boxes** — multi-select every text item and change font attributes for all of them at once; the fields show `[N caselle selezionate]`.
* ↵ **Remove line breaks** — normalises `\r`, `\n`, U+2028/2029 into spaces in the selected items or the TARGET field, preserving character formatting.
* 🎯 **Auto-centering** — after rendering, text is re-centred on the visual middle of its balloon (works with rotation/scale); a manual **Centra** button and `Ctrl+Shift+C` are also available. The balloon centre is persisted in the project (`block_center`).
* 📝 **La Traduzione** — opens a page-by-page translation editor (read-only source, editable target, auto-growing rows, drafts kept while navigating) and commits all changes in one undoable batch.
* 🌙 **Dark-mode paste fix** — pasting into TARGET no longer turns text dark/invisible in dark theme.
* 🔤 Arrow keys move a selected text/box item by 5 px (1 px with Shift) with undo; without a selection they still flip pages.
* 💾 **Save all images** — exports every page with readable names (`archive label + pageNNN`), asking whether to save the current page or all pages; export to CBZ/ZIP can embed `ComicInfo.xml`.

---

## 📚 5. ComicInfo metadata

* 🃏 **Scheda fumetto** (`Ctrl+I`) — a form for Series, Volume, Title, Writer, Penciller, CoverArtist, Publisher, Year, PageCount, Genre, LanguageISO, Summary, Manga, Translator.
* 🔎 **Title search** with MangaDex / ComicsBox / Bedetheque checkboxes, progress bar, candidate list, a diff view against existing metadata and merge/suggest buttons.
* 💾 Reads/writes the `ComicInfo.xml` sidecar next to the archive (with case-insensitive reuse), guesses `Series`/`Writer` from folder names, infers page count and language from the current project, and embeds the XML in exported archives. In `.ctpr` projects the XML is stored **inside the project** (no external folder prompt), and an existing sidecar is imported automatically on load.
* The data is persisted in the project manifest and survives legacy project migration.

---

## 👁️ 6. View toggles & markers

| 🎛️ Control | 📖 Effect |
|---|---|
| **Nascondi / Mostra Testo** | Hide all text on every page (remembered per page and in the project) |
| **Original** | Overlay of the untouched source image with a red "ORIGINAL" badge |
| **Marcatori** | Numbered **red circle badges** on detected boxes (replacing the old yellow borders), kept in sync after edits |
| **Centra** | Re-centre all text on balloons |
| **Fit width / height**, **scroll up / down**, **Pan** | Faster reading/navigation |

---

## ⌨️ 7. Keyboard shortcuts

| ⌨️ Shortcut | 🛠️ Action |
|---|---|
| `S` | Insert / toggle SVG shape tool |
| `Shift+Delete` | Delete selected SVG shape |
| `Ctrl+F` | Bring selected shape to front |
| `Ctrl+B` | Send selected shape to back |
| `Ctrl+Shift+C` | Centre all text boxes on balloons |
| `Ctrl+I` | Open the ComicInfo card |
| `← / →` | Previous / next page (move selected item with arrows instead) |
| `Ctrl + mouse wheel` | Zoom |

All new actions respect text-edit focus and require an active workspace.

---

## 📦 8. Builds, installers & CI

* 🪟 **Windows** — `crea_setup.bat` builds `dist/KomicTranslate3_<date>.exe`: a guided installer (KT3 splash) that downloads Python if missing, creates the venv, installs `requirements.txt`, verifies imports and creates `avvia.exe`. `avvia.bat` is a lightweight source launcher.
* 🍎 **macOS** — `.github/workflows/build-macos-dmg.yml` (also on `v*` tags) builds **two** DMGs via a matrix: `kt-3.0.4-mac.dmg` (Apple Silicon, `macos-latest`) and `kt-3.0.4-mac-intel.dmg` (Intel, `macos-15-intel`), using `installer/ct-mac.spec` + `builddmg.sh` (`create-dmg` or native `hdiutil`). Bundle id `com.komictranslate.kt3`, deployment target macOS 12+; unsigned, so use right-click → Open on first launch.
* ☁️ **CI** — new `.github/workflows/build-windows.yml` produces the same installer in the cloud; artifacts `KomicTranslate3-Windows` / `KomicTranslate3-macOS`.
* 🎨 **Branding** — new KT3 shield (`KT3.webp`) generates all `.ico`, `.icns` and splash images via `installer/make_icons.py`.
* 📖 **BUILD.md** (Italian) documents the full release procedure. Build artifacts (`dist/`, `Backups/`, `avvia.exe`, dated `.spec`) are git-ignored.
* 📦 New dependencies: `opencv-python>=4.9.0`, `pywebview>=6.0.0`.

---

## 🌍 9. Localization, icons & tests

* 🇮🇹 `ct_it.ts` grew by ~191 messages (no removals) covering every new dialog and button; all nine `.ts`/`.qm` pairs were regenerated.
* 🔣 New SVG icons: `pen-line`, `paint-bucket`, `enter-crossed`, `keyboard`, `magic-select`, `stamp-post`, `fit-width-max`, `fit-height-max`, `history_icon`, `bring_to_front`, `send_to_back`, `delete`.
* 🧪 New `tests/` suite covers ComicInfo, arrow movement, text centering, keyboard styling, the translation editor, browser factory/window, single-pass routing and JSON helpers.

---

## 🗓️ 10. Changelog (from `history.txt`)

**28 Nov 2026** — Painting tools · Canvas tools · new markers · quote fix in OCR · auto-centering at render · manual center button · Tastiera uses current font settings · "La Traduzione" batch editor · ComicInfo card · optional top→right toolbar buttons · reorderable sections.

**27 Nov 2026** — marker highlight button · Tastiera free text · white TARGET paste in dark theme · cumulative gold borders · one-click multi-select with font changes · fix for "Translate All" crash after Gemini JSON · multi-image JPG/PNG save with original names · single-pass · ↵ remove line breaks · full GVB in right sidebar · Hide Text / Original buttons · numbered boxes instead of old markers.

**26 Nov 2026** — History button in left rail · Gemini Browser in OCR and segmentation · Detect All + Translate All.

---

## ⚠️ 11. Notes & limitations

* Some infrastructure modules (`gemini_browser_pipeline/*`, `automator_bridge`, hidden `Dola` site, `MiniBrowser`) are available but **not wired into the main production path**; they are exercised by tests and useful for experimentation.
* Bucket fill is currently synchronous (undoable, but may pause on very large pages).
* The History edit password is hard-coded in `window.py`.
* GVB patches are applied with the explicit **apply region** button, not automatically when the browser closes.
* The fork targets the desktop app; upstream's browser extension is unchanged.
* Browser automation depends on Gemini's DOM: selectors are centralized in `modules/browser_sites/` and `gemini_response_js_*` and may need updating when the site changes.

---

## 🚀 12. Getting started

```bash
git clone https://github.com/giuanpadan74/KomicTranslate3.git
cd comic-translate
uv init --python 3.12
uv add -r requirements.txt --compile-bytecode
uv run comic.py
```

Then open **Settings → OCR / Translator → Gemini browser**, sign in once in the browser window, and try **Detect All → single-pass translate**. See [BUILD.md](../BUILD.md) for ready-made installers and `history.txt` for the original development notes.
