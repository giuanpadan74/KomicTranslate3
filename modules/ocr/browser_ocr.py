# -*- coding: utf-8 -*-
"""OCR e OCR+traduzione via minibrowser Gemini (piano OCRgemini.md, Stadio B).

Due modalità:

- `run_single_pass` (PRIMARIA): pagina intera con badge numerati disegnati su
  una COPIA -> una chiamata browser -> `{block_N: {orig, transl}}` -> riempie
  `blk.text` e `blk.translation` insieme. Dimezza le chiamate e dà alla
  traduzione il contesto visivo della pagina. Regola di sequenza: da usare
  solo su blocchi VUOTI (blocchi con testo -> sola traduzione, flusso attuale).

- `run_transcription` (SECONDARIA, in discesa): collage numerato dei crop ->
  `{block_N: orig}` -> riempie solo `blk.text`. Per il caso "traduttore non è
  il browser Gemini".

Trasporto: l'automator del minibrowser (stesso flusso di "Traduci con
Gemini", upload immagini via menu DOM + fallback Ctrl+V). Queste funzioni
aprono la finestra e bloccano fino al risultato: chiamabili da worker/script
(webview.start ha un loop proprio; l'unica dipendenza Qt è la clipboard del
fallback). L'aggancio al thread GUI (QMetaObject) resta nel pipeline: a Stadio
C il ramo di `_translate_with_browser_automator` cambia solo prompt e
interpretazione del risultato.

Payload dual senza toccare l'automator: `parse_translation_payload`, per
valori-dizionario senza chiavi it/text, fa `json.dumps(value)` — quindi
`{block_N: {orig, transl}}` viaggia come stringa JSON e `decode_dual_value`
lo decodifica. Stringa senza JSON = solo traduzione (orig assente).
"""
import json
import os
import re
import shutil
import string
import tempfile
import time

import cv2
import numpy as np

from ..utils.textblock import sort_blk_list
from . import collage

logger = None  # logging lazy: il modulo è usato anche fuori dall'app


# ---------------------------------------------------------------- prompts

SINGLE_PASS_PROMPT = (
    "[KEYED_JSON]\n"
    "Compito: trascrivi e traduci i testi di una pagina di fumetto.\n"
    "L'immagine contiene badge numerati (cerchi rossi con numero bianco) "
    "posizionati accanto ai testi da lavorare.\n"
    "Per OGNI numero N visibile:\n"
    '- "orig": trascrivi ESATTAMENTE il testo originale collegato al badge N, '
    "alla lettera, nella sua lingua originale: nessuna correzione, nessuna "
    "parafrasi, nessun commento. Le interruzioni di riga diventano uno spazio. "
    'Se il testo è illeggibile o il badge non ha testo: "".\n'
    '- "transl": traduci quel testo in {target_lang}, con stile fumetto '
    "naturale, coerente col registro del personaggio e con la scena.\n"
    "Rispondi SOLO con un oggetto JSON: "
    '{{"block_1": {{"orig": "...", "transl": "..."}}, "block_2": {{...}}, ...}} '
    "per TUTTI gli {n} badge, senza markdown e senza spiegazioni.\n"
    "FORMATO: l'oggetto JSON su UNA SOLA RIGA, compatto, senza a capo e "
    "senza indentazione (l'output multi-riga rompe l'acquisizione).\n"
)

TRANSCRIPTION_PROMPT = (
    "[KEYED_JSON]\n"
    "OCR task. L'immagine è un collage di ritagli di un fumetto, ognuno con "
    "un'etichetta numerata rossa.\n"
    "Trascrivi ESATTAMENTE il testo di ogni blocco numerato.\n"
    "Regole:\n"
    "- Trascrivi il testo ORIGINALE alla lettera, nella sua lingua: NESSUNA "
    "traduzione, nessuna correzione, nessuna parafrasi.\n"
    "- Conserva maiuscole/minuscole, accenti, punteggiatura, numeri, simboli. "
    "Le interruzioni di riga diventano uno spazio.\n"
    '- Non inventare testo illeggibile: se un blocco è vuoto o illeggibile '
    'scrivi "".\n'
    "- Rispondi SOLO con un oggetto JSON: "
    '{{"block_1": "...", "block_2": "...", ...}} '
    "per tutti gli {n} blocchi, senza markdown e senza spiegazioni.\n"
)


def build_single_pass_prompt(n_blocks: int, target_lang: str, image_path: str) -> str:
    """Prompt un-passaggio con i marker dell'automator.

    Usa il prompt salvato dall'utente (se presente), altrimenti il default.
    NB: niente str.format() — i prompt personalizzati contengono spesso
    '{...}' (esempi JSON): sostituzione letterale dei soli segnaposto.
    Se nel prompt salvato manca un segnaposto essenziale ({target_lang} o
    {n}), la relativa informazione viene aggiunta in coda (la traduzione
    senza lingua di destinazione non ha senso).
    """
    saved = _load_saved_single_pass_prompt()
    if saved:
        base = saved.strip()
        if "{target_lang}" in base:
            base = base.replace("{target_lang}", target_lang)
        else:
            base = f"{base}\nTraduci ogni testo in {target_lang}."
        if "{n}" in base:
            base = base.replace("{n}", str(n_blocks))
        else:
            base = f"{base}\nLa pagina contiene esattamente {n_blocks} badge numerati."
        return f"[KEYED_JSON]\n{base}\n[IMAGE_PATH]{image_path}[/IMAGE_PATH]"
    prompt = SINGLE_PASS_PROMPT.format(target_lang=target_lang, n=n_blocks)
    return f"{prompt}[IMAGE_PATH]{image_path}[/IMAGE_PATH]"


def _load_saved_ocr_prompt():
    """Legge il prompt di rileva salvato (Impostazioni > Strumenti > OCR).

    File: config/prompts.json, chiave 'ocr_prompt' (editor 'Prompt di
    rileva'). Ritorna None se assente/vuoto: si usa il default.
    """
    try:
        import json as _json
        path = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "config", "prompts.json"))
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        text = data.get("ocr_prompt")
        if isinstance(text, str) and text.strip():
            return text.strip()
    except Exception:
        pass
    return None


def _load_saved_single_pass_prompt():
    """Legge il prompt un-passaggio salvato (Impostazioni > Strumenti > OCR).

    File: config/prompts.json, chiave 'single_pass_prompt' (editor 'Prompt
    un-passaggio'). Ritorna None se assente/vuoto: si usa il default.
    """
    try:
        import json as _json
        path = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "config", "prompts.json"))
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = _json.load(f)
        text = data.get("single_pass_prompt")
        if isinstance(text, str) and text.strip():
            return text.strip()
    except Exception:
        pass
    return None


def build_transcription_prompt(n_blocks: int, image_path: str, base_text: str = None) -> str:
    """Prompt trascrizione con i marker dell'automator.

    Usa il prompt salvato dall'utente (se presente), altrimenti il default.
    NB: niente str.format() — i prompt personalizzati contengono spesso
    '{...}' (esempi JSON): sostituzione letterale del solo segnaposto {n}.
    """
    saved = base_text or _load_saved_ocr_prompt()
    if saved:
        base = saved.strip()
        if "{n}" in base:
            base = base.replace("{n}", str(n_blocks))
        else:
            base = f"{base}\nIl collage contiene esattamente {n_blocks} blocchi numerati."
        return f"[KEYED_JSON]\n{base}\n[IMAGE_PATH]{image_path}[/IMAGE_PATH]"
    prompt = TRANSCRIPTION_PROMPT.format(n=n_blocks)
    return f"{prompt}[IMAGE_PATH]{image_path}[/IMAGE_PATH]"


# --------------------------------------------------------- pagina numerata

def build_numbered_page(img: np.ndarray, blk_list_sorted) -> np.ndarray:
    """Copia dell'immagine con badge numerati accanto ai blocchi (D11).

    Badge: cerchio rosso con numero bianco. Con bubble disponibile si appoggia
    nell'angolo alto-sinistra della bubble (tipicamente spazio vuoto); per
    blocchi senza bubble (testo nudo) sopra il box, fuori dal testo.
    L'originale non viene toccato: la copia serve solo all'upload.
    """
    vis = img.copy()
    h_img, w_img = img.shape[:2]
    radius = max(10, int(min(h_img, w_img) / 100))
    for i, blk in enumerate(blk_list_sorted):
        n = str(i + 1)
        box = getattr(blk, "bubble_xyxy", None)
        has_bubble = box is not None
        if box is None:
            box = getattr(blk, "xyxy", None)
        if box is None:
            continue
        try:
            x1, y1, x2, y2 = [int(v) for v in box]
        except (TypeError, ValueError):
            continue
        if x2 <= x1 or y2 <= y1:
            continue
        cx = x1 + radius
        cy = (y1 + radius) if has_bubble else (y1 - radius)
        cy = max(radius, min(cy, h_img - radius))
        cx = max(radius, min(cx, w_img - radius))
        cv2.circle(vis, (cx, cy), radius, (0, 0, 210), -1, cv2.LINE_AA)
        fs = radius / (14.0 + 3.0 * max(0, len(n) - 1))
        thickness = max(1, int(fs * 3))
        (tw, th), _ = cv2.getTextSize(n, cv2.FONT_HERSHEY_SIMPLEX, fs, thickness)
        cv2.putText(vis, n, (cx - tw // 2, cy + th // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255),
                    thickness, cv2.LINE_AA)
    return vis


def save_jpeg_for_upload(img: np.ndarray, quality: int = 85,
                         max_bytes: int = 1_500_000) -> str:
    """Salva l'immagine come JPEG temporaneo per l'upload.

    Riduce qualità e poi lato lungo se supera max_bytes (upload più veloce e
    script base64 più corti). Il caller è responsabile della cancellazione.
    """
    scale = 1.0
    for _ in range(4):
        current = img if scale >= 1.0 else cv2.resize(
            img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        for q in (quality, 80, 70):
            ok, buf = cv2.imencode(
                ".jpg", current, [int(cv2.IMWRITE_JPEG_QUALITY), q])
            if ok and len(buf) <= max_bytes:
                break
        if ok and len(buf) <= max_bytes:
            break
        scale *= 0.8
    else:
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
    fd, path = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    with open(path, "wb") as fh:
        fh.write(buf.tobytes())
    return path


# ------------------------------------------------------- payload dual

def _flatten_newlines(s: str) -> str:
    """A capo reali -> spazio. Nei valori-stringa di un JSON sono illegali
    (il prompt stesso li prevede: le interruzioni di riga diventano uno
    spazio); fuori dalle stringhe sono solo whitespace.

    Le virgolette NON vengono toccate: convertirle tutte in apostrofi
    rendeva il JSON non valido e impediva il recupero con json.loads.
    Le virgolette interne grezze sono gestite da ``_rescue_dual_keys``.
    """
    return re.sub(r'\r\n|\r|\n', ' ', s)


def _rescue_dual_keys(s: str):
    """Recupera (orig, transl) da un frammento JSON non parsabile (a capo
    reali nei valori, tagli di streaming, graffe mancanti): cerca i valori
    per chiave con regex tollerante, unendo gli a capo.

    None se non trova neppure una chiave: al chiamante il fallback (s, s).
    """
    # Chiavi che possono seguire un valore nel payload duale.
    _dual_keys = r"(?:orig|original|source|transl|translation|it|target|text)"

    def grab(names):
        for k in names:
            # Cattura ancorata al CONFINE del campo successivo (o alla graffa
            # di chiusura / fine stringa): una `"` grezza dentro il testo non
            # tronca piu' il valore, diversamente dal vecchio [^"\\].
            pattern = (
                r'"%s"\s*:\s*"(.*?)"\s*'
                r'(?:,\s*"' + _dual_keys + r'"\s*:|,\s*"[^"]+"\s*:|\}|\s*$)'
            ) % k
            m = re.search(pattern, s, re.IGNORECASE | re.DOTALL)
            if not m:
                # Frammento con una sola chiave e virgolette bilanciate.
                m = re.search(r'"%s"\s*:\s*"?([^"\\]*)"?' % k, s,
                              re.IGNORECASE | re.DOTALL)
            if m:
                v = re.sub(r'\s*\r\n\s*|\s*\n\s*|\s*\r\s*', ' ', m.group(1))
                if '\\' in v:
                    try:
                        v = json.loads('"' + v + '"')  # decodifica \n e \"
                    except Exception:
                        pass
                return str(v).strip()
        return ""

    orig = grab(("orig", "original", "source"))
    transl = grab(("transl", "translation", "it", "target", "text"))
    if not orig and not transl:
        return None
    return orig, transl


def decode_dual_value(value):
    """(orig, transl) da un valore block_N dell'automator.

    Il normalizzatore del payload serializza con json.dumps i valori-dizionario
    senza chiavi it/text: qui si decodificano. Una stringa senza JSON viene
    interpretata come sola traduzione (orig assente).

    Reti di recupero (bug 16-11-2026, ultimo blocco): un valore con a capo
    REALI dentro le stringhe non e' JSON valido — prima si appiattiscono i
    newline, poi si recuperano orig/transl per chiave dal frammento; senza
    nessuna delle due si ritorna (s, s) come prima.
    """
    data = None
    if isinstance(value, dict):
        data = value
    else:
        s = str(value).strip()
        if s.startswith("{"):
            try:
                data = json.loads(s)
            except Exception:
                data = None
            if data is None:
                try:
                    data = json.loads(_flatten_newlines(s))
                except Exception:
                    data = None
                if data is None:
                    rescued = _rescue_dual_keys(s)
                    if rescued:
                        return rescued
        if data is None:
            return s, s
    if not isinstance(data, dict):
        s = str(data).strip()
        return s, s

    def pick(keys):
        for k in keys:
            v = data.get(k)
            if v is not None and str(v).strip():
                return str(v).strip()
        return ""

    orig = pick(("orig", "original", "source"))
    transl = pick(("transl", "translation", "it", "target", "text"))

    # Le virgolette interne sono parte del testo: non vengono piu' convertite
    # in apostrofi. Il troncamento e' evitato a monte dal recupero
    # boundary-aware di `_rescue_dual_keys` / dal parser JSON riparato.
    # Virgolette di chiusura spurie: Gemini a volte "cita" la traduzione
    # (17-11-2026); il balloon deve ricevere il testo nudo. L'orig resta
    # trascrizione fedele (le virgolette dell'originale sono legittime).
    from ..utils.translator_utils import strip_enclosing_quotes
    return orig, strip_enclosing_quotes(transl)


def parse_dual_payload(translations, expected_count: int):
    """{block_N: valore} -> {idx0: (orig, transl)}, scartando chiavi estranee."""
    out = {}
    for key, value in (translations or {}).items():
        m = re.match(r"^block_(\d+)$", str(key).strip().lower())
        if not m:
            continue
        idx = int(m.group(1)) - 1
        if 0 <= idx < expected_count:
            out[idx] = decode_dual_value(value)
    return out


# -------------------------------------------------------- sanity check

_RANGES = {
    "ja": [(0x3040, 0x309F), (0x30A0, 0x30FF), (0x4E00, 0x9FFF), (0xFF66, 0xFF9D)],
    "zh": [(0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0x3000, 0x303F), (0xFF00, 0xFFEF)],
    "ko": [(0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F)],
    "ru": [(0x0400, 0x04FF)],
}

# NB: Ì e Ò capitali incluse (falsi positivi corretti dopo lo Stadio A)
_LATIN_EXTRA = (
    "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞß"
    "àáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿœŒ«»„“”…–—‑′’‘"
)
_BASE_PUNCT = " .,;:!?()[]{}'\"\\-_/\\+*=<>#@&%$€£°|~^`¡¿§"


def char_set_violations(text: str, lang_code: str):
    """Caratteri fuori dal set atteso per la lingua (anti-parafrasi, §3.3)."""
    allowed = set(string.ascii_letters + string.digits + _BASE_PUNCT
                  + _LATIN_EXTRA + "\n\t\r ")
    ranges = _RANGES.get(lang_code, [])
    if ranges:
        allowed |= set(_LATIN_EXTRA)  # nomi propri latini anche su pagine CJK
    bad = set()
    for ch in (text or ""):
        if ch in allowed:
            continue
        o = ord(ch)
        if any(lo <= o <= hi for lo, hi in ranges):
            continue
        bad.add(ch)
    return sorted(bad)


# ----------------------------------------------------------- applicazione

def apply_single_pass(blk_list_sorted, dual, lang_code: str) -> dict:
    """Scrive orig/transl nei blocchi (stessi oggetti, lista ordinata).

    Returns:
        stats: {'filled', 'missing', 'empty_transl', 'suspicious'} — il caller
        decide il fallback sui blocchi 'missing'/'suspicious'/'empty_transl'.
    """
    stats = {"filled": 0, "missing": [], "empty_transl": [], "suspicious": []}
    for i, blk in enumerate(blk_list_sorted):
        pair = dual.get(i)
        if pair is None:
            stats["missing"].append(i)
            continue
        orig, transl = pair
        viol = char_set_violations(orig, lang_code)
        if viol:
            stats["suspicious"].append(
                {"block": i + 1, "chars": "".join(viol)[:30], "orig": orig[:60]})
        blk.text = orig
        blk.translation = transl
        if orig:
            stats["filled"] += 1
        if not transl:
            stats["empty_transl"].append(i)
    return stats


def sort_blocks(blk_list):
    return sort_blk_list(blk_list, right_to_left=False)


def _lang_code(source_lang: str) -> str:
    from ..utils.language_utils import language_codes
    return language_codes.get(source_lang, "en")


# ------------------------------------------------------------ orchestrazione

def _build_blocks_payload(n: int):
    return [{"id": f"block_{i + 1}", "text": ""} for i in range(n)]


def run_single_pass(img: np.ndarray, blk_list, source_lang: str, target_lang: str,
                    site_key: str = None, jpeg_quality: int = 85,
                    upload_copy_dir: str = None, debug_raw: dict = None):
    """Modalità primaria: OCR + traduzione in una chiamata browser.

    Chiamabile da worker/script: apre la finestra del minibrowser e blocca
    fino al risultato (stesso comportamento dello slot di traduzione).
    L'originale non viene toccato (badge su copia).

    Args:
        upload_copy_dir: se impostato, copia il file inviato qui (diagnostica:
            verifica a posteriori CHE immagine ha visto Gemini).
        debug_raw: se è un dict, vi scrive il risultato grezzo dell'automator.

    Returns:
        (blk_list_sorted, stats, timings) — i blocchi sono gli stessi oggetti
        ricevuti (sort_blk_list non copia): text/translation già scritti.
    """
    from modules.gemini_automator import create_gemini_automator

    blocks_sorted = sort_blocks(blk_list)
    n = len(blocks_sorted)
    timings = {"n_blocks": n, "gemini_s": 0.0}
    if n == 0:
        return blocks_sorted, apply_single_pass(blocks_sorted, {}, _lang_code(source_lang)), timings

    numbered = build_numbered_page(img, blocks_sorted)
    upload_path = save_jpeg_for_upload(numbered, quality=jpeg_quality)
    if upload_copy_dir:
        try:
            os.makedirs(upload_copy_dir, exist_ok=True)
            shutil.copyfile(upload_path, os.path.join(
                upload_copy_dir, f"sent_{int(time.time())}.jpg"))
        except OSError:
            pass
    try:
        prompt = build_single_pass_prompt(n, target_lang, upload_path)
        automator = create_gemini_automator(site_key)
        t0 = time.perf_counter()
        result = automator.translate_blocks(
            _build_blocks_payload(n),
            full_text=prompt,
            expected_count=n,
            source_lang=source_lang,
            target_lang=target_lang,
            progress_callback=None,
        )
        timings["gemini_s"] = round(time.perf_counter() - t0, 2)
    finally:
        try:
            if os.path.exists(upload_path):
                os.remove(upload_path)
        except OSError:
            pass

    if isinstance(debug_raw, dict):
        debug_raw.clear()
        debug_raw.update(result or {})

    dual = parse_dual_payload(result or {}, n)
    stats = apply_single_pass(blocks_sorted, dual, _lang_code(source_lang))
    return blocks_sorted, stats, timings


def run_transcription(img: np.ndarray, blk_list, source_lang: str,
                      site_key: str = None, expansion_percentage: int = 5,
                      jpeg_quality: int = 85):
    """Modalità secondaria: solo trascrizione via collage numerato.

    Returns:
        (blk_list_sorted, stats, timings) — stats['filled'] = blocchi con
        testo scritto; 'missing' = blocchi senza risposta.
    """
    from modules.gemini_automator import create_gemini_automator

    blocks_sorted = sort_blocks(blk_list)
    n = len(blocks_sorted)
    timings = {"n_blocks": n, "gemini_s": 0.0}
    stats = {"filled": 0, "missing": list(range(n)), "empty_transl": [], "suspicious": []}
    if n == 0:
        return blocks_sorted, stats, timings

    crops, positions, skipped = collage.extract_crops(
        img, blocks_sorted, expansion_percentage)
    if not crops:
        stats["missing"] = list(range(n))
        return blocks_sorted, stats, timings

    # etichette 1-based su POSIZIONE (non indice di crop): block_N <-> posizione N-1
    canvas, _ = collage.create_collage(crops, [p + 1 for p in positions])
    fd, upload_path = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    cv2.imwrite(upload_path, canvas, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
    try:
        prompt = build_transcription_prompt(n, upload_path)
        automator = create_gemini_automator(site_key)
        t0 = time.perf_counter()
        result = automator.translate_blocks(
            _build_blocks_payload(n),
            full_text=prompt,
            expected_count=n,
            source_lang=source_lang,
            target_lang=source_lang,
            progress_callback=None,
        )
        timings["gemini_s"] = round(time.perf_counter() - t0, 2)
    finally:
        try:
            if os.path.exists(upload_path):
                os.remove(upload_path)
        except OSError:
            pass

    # result: {block_N: testo} (stringhe piatte) — mapping per posizione
    answered = {}
    for key, value in (result or {}).items():
        m = re.match(r"^block_(\d+)$", str(key).strip().lower())
        if not m:
            continue
        idx = int(m.group(1)) - 1
        if 0 <= idx < n:
            answered[idx] = str(value or "").strip()
    stats = {"filled": 0, "missing": [], "empty_transl": [], "suspicious": []}
    lang_code = _lang_code(source_lang)
    for i, blk in enumerate(blocks_sorted):
        text = answered.get(i, "")
        if not text:
            if i not in skipped:
                stats["missing"].append(i)
            continue
        viol = char_set_violations(text, lang_code)
        if viol:
            stats["suspicious"].append(
                {"block": i + 1, "chars": "".join(viol)[:30], "orig": text[:60]})
        blk.text = text
        stats["filled"] += 1
    return blocks_sorted, stats, timings
