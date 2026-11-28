# 📢 Community announcement — KomicTranslate3 fork

Publish **one** post in the upstream repository:
👉 <https://github.com/ogkalu2/comic-translate/discussions> → **New discussion** → category **Show and tell**
(fallback: **General** if "Show and tell" is unavailable).

> 🤝 Please keep it to a single post — no duplicate issues, no mass mentions. Credit the upstream project, be honest about what is a fork, and invite constructive feedback. URLs already point to `giuanpadan74/KomicTranslate3`.

---

## 🇬🇧 English version

**Title:** 🎨 KomicTranslate3 — a fork with browser-based translation (no API key) and manual comic-editing tools

**Body:**

Hi everyone 👋,

I've been using Comic Translate and ended up building a personal fork to make OCR and translation less costly and easier to correct. I'd like to share it with the community: **[KomicTranslate3](https://github.com/giuanpadan74/KomicTranslate3)** 🍴

It is based on upstream v2.8.9 (commit `8977b91`) — the distributables are currently branded `3.0.3` by the fork's build scripts — and it is **not** a replacement for the original project. Huge thanks to @ogkalu2 and all contributors for the excellent base 🙏.

**What the fork adds**

- 🌐 **"Gemini browser" OCR + translator** — uses your own logged-in browser session instead of API keys or credits, with a copy-guard, clipboard fallback and robust JSON repair.
- ⚡ **Single-pass mode** — one browser call performs both OCR and translation, writing `orig` and `transl` into the same block; results are cached and there is a local-OCR fallback.
- 🖌️ **Painting tools** — pen with alpha and flood-fill bucket (both undoable), plus 🧩 **SVG shape insertion** with move/resize/recolour/z-order and 13 new balloon assets.
- ✍️ **Text ergonomics** — multi-select formatting, ↵ remove line breaks, automatic + manual centering on balloons, "Tastiera" free-text boxes and a 📝 "La Traduzione" multi-page editor.
- 📚 **Scheda fumetto** — ComicInfo.xml editor with MangaDex / ComicsBox / Bedetheque lookup and diffing, embedded in exported CBZ.
- 🔍 **Detect All / Translate All**, cumulative 🥇 gold-border progress, a 🕘 in-app History viewer, draggable sidebar sections and 👁️ view toggles (hide text, original overlay, numbered markers).
- 📦 Ready-made **Windows setup .exe** and **macOS .dmg** via GitHub Actions, 🇮🇹 expanded Italian localization and a new icon set.

Full details: [🇬🇧 feature guide](https://github.com/giuanpadan74/KomicTranslate3/blob/main/docs/FORK_EN.md) · [🇮🇹 guida italiana](https://github.com/giuanpadan74/KomicTranslate3/blob/main/docs/FORK_IT.md) · [BUILD.md](https://github.com/giuanpadan74/KomicTranslate3/blob/main/BUILD.md).

I'm sharing this as a **Show and tell**: feedback, bug reports and ideas are very welcome. If any of these features would be useful upstream, I'm happy to discuss isolating them into pull requests.

Thanks for reading! 🙌

---

## 🇮🇹 Versione italiana

**Titolo:** 🎨 KomicTranslate3 — un fork con traduzione via browser (senza chiave API) e strumenti manuali per fumetti

**Corpo:**

Ciao a tutti 👋,

Usando Comic Translate ho creato un fork personale per rendere OCR e traduzione meno onerosi e più facili da correggere. Lo condivido con la community: **[KomicTranslate3](https://github.com/giuanpadan74/KomicTranslate3)** 🍴

È basato sulla versione upstream v2.8.9 (commit `8977b91`) — gli script di build etichettano i distribuibili come `3.0.3` — e **non** sostituisce il progetto originale. Un grande grazie a @ogkalu2 e a tutti i contributori per l'ottima base 🙏.

**Cosa aggiunge il fork**

- 🌐 **OCR e traduttore "Gemini browser"** — usano la tua sessione browser già autenticata invece di chiavi API o crediti, con copy-guard, fallback dagli appunti e riparazione JSON robusta.
- ⚡ **Modalità un-passaggio** — una sola chiamata al browser esegue sia OCR sia traduzione, scrivendo `orig` e `transl` nella stessa casella; i risultati sono in cache ed è previsto un fallback OCR locale.
- 🖌️ **Strumenti Painting** — penna con alfa e secchiello flood-fill (entrambi annullabili), più 🧩 **inserimento forme SVG** con sposta/ridimensiona/ricolora/z-order e 13 nuove nuvole.
- ✍️ **Ergonomia del testo** — formattazione multi-selezione, ↵ rimuovi a capo, centratura automatica e manuale sulle nuvole, caselle di testo libere "Tastiera" e editor 📝 "La Traduzione" multi-pagina.
- 📚 **Scheda fumetto** — editor ComicInfo.xml con ricerca su MangaDex / ComicsBox / Bedetheque e confronto differenze, incorporato nei CBZ esportati.
- 🔍 **Rileva tutto / Traduci tutto**, progresso con 🥇 bordi dorati cumulativi, visualizzatore 🕘 History integrato, sezioni della barra laterale trascinabili e 👁️ toggle di vista (nascondi testo, overlay originale, marcatori numerati).
- 📦 Installer **Windows .exe** e **macOS .dmg** pronti tramite GitHub Actions, 🇮🇹 localizzazione italiana ampliata e nuovo set di icone.

Dettagli completi: [🇬🇧 feature guide](https://github.com/giuanpadan74/KomicTranslate3/blob/main/docs/FORK_EN.md) · [🇮🇹 guida italiana](https://github.com/giuanpadan74/KomicTranslate3/blob/main/docs/FORK_IT.md) · [BUILD.md](https://github.com/giuanpadan74/KomicTranslate3/blob/main/BUILD.md).

Lo pubblico come **Show and tell**: feedback, bug report e idee sono benvenuti. Se alcune funzionalità fossero utili all'upstream, sono felice di discutere come isolarle in pull request.

Grazie per la lettura! 🙌

---

## ▶️ Pubblicazione con gh (dopo il login)

```powershell
# URL già aggiornati a giuanpadan74/KomicTranslate3
$body = Get-Content docs\ANNOUNCEMENT.md -Raw
# Copia manualmente il titolo e il corpo della sezione 🇬🇧 nella pagina:
# https://github.com/ogkalu2/comic-translate/discussions/new?category=show-and-tell
```

Puoi anche aprire direttamente il link qui sopra, incollare titolo e corpo e pubblicare. Non pubblicare entrambe le lingue come due discussion separate: se vuoi, metti la versione italiana **sotto la fine** della stessa discussione come seconda parte.
