import base64
import json
import re
import numpy as np
from typing import Any, Dict, Optional
from .textblock import TextBlock
import imkit as imk


MODEL_MAP = {
    "Custom": "",  
    "Deepseek": "deepseek-v4-flash", 
    "GPT-4.1": "gpt-4.1",
    "GPT-4.1-mini": "gpt-4.1-mini",
    "Claude-4.6-Sonnet": "claude-sonnet-4-6",
    "Claude-4.5-Haiku": "claude-haiku-4-5-20251001",
    "Gemini-2.5-Flash-Lite": "gemini-2.5-flash-lite",
    "Gemini-3.1-Flash-Lite": "gemini-3.1-flash-lite",
    "Gemini-2.5-Pro": "gemini-2.5-pro"
}

def encode_image_array(img_array: np.ndarray):
    img_bytes = imk.encode_image(img_array, ".png")
    return base64.b64encode(img_bytes).decode('utf-8')

def get_raw_text(blk_list: list[TextBlock]):
    rw_txts_dict = {}
    for idx, blk in enumerate(blk_list):
        block_key = f"block_{idx}"
        rw_txts_dict[block_key] = blk.text
    
    raw_texts_json = json.dumps(rw_txts_dict, ensure_ascii=False, indent=4)
    
    return raw_texts_json

def get_raw_translation(blk_list: list[TextBlock]):
    rw_translations_dict = {}
    for idx, blk in enumerate(blk_list):
        block_key = f"block_{idx}"
        rw_translations_dict[block_key] = blk.translation
    
    raw_translations_json = json.dumps(rw_translations_dict, ensure_ascii=False, indent=4)
    
    return raw_translations_json

def normalize_json_keys_to_zero_based(json_string: str) -> str:
    """Converts 1-based JSON keys (block_1, block_2...) to 0-based
    (block_0, block_1...) for compatibility with set_texts_from_json.

    Ported from KomicTranslate (pipeline._normalize_json_keys_to_zero_based).
    """
    import json as _json
    import re as _re
    try:
        data = _json.loads(json_string)
        normalized = {}
        for key, value in data.items():
            match = _re.match(r'block_(\d+)', str(key))
            if match:
                normalized[f"block_{int(match.group(1)) - 1}"] = value
            else:
                normalized[key] = value
        return _json.dumps(normalized, ensure_ascii=False)
    except (ValueError, TypeError):
        # Fallback: regex replacement
        def replace_key(match):
            return f'"block_{int(match.group(1)) - 1}"'
        return _re.sub(r'"block_(\d+)"', replace_key, json_string)


def set_texts_from_json(blk_list: list[TextBlock], json_string: str, img_used: bool = True):
    """Import translations from a JSON string into TextBlock objects.

    Ported from KomicTranslate. Accepts both 0-based (block_0) and 1-based
    (block_1) keys, strips enclosing quotes and repairs truncated JSON.
    """
    extracted = _extract_json_object(json_string)
    if not extracted and not img_used:
        # If image not used, try wrapping to recover incomplete JSON
        repaired = f"{{{json_string}}}"
        extracted = _extract_json_object(repaired)
    if not extracted:
        # Last resort: regex rescue on truncated/malformed JSON
        repaired_data = _repair_truncated_json(json_string)
        if repaired_data:
            for idx, blk in enumerate(blk_list):
                for key in (f"block_{idx}", f"block_{idx + 1}"):
                    if key in repaired_data:
                        blk.translation = strip_enclosing_quotes(repaired_data[key])
                        break
            return
        print("No JSON found in the input string.")
        return
    try:
        extracted = _escape_newlines_in_strings(extracted.strip())
        data = json.loads(extracted)
        if isinstance(data, dict) and "translation" in data and isinstance(data["translation"], dict):
            data = data["translation"]
        for idx, blk in enumerate(blk_list):
            # Accept both 0-based and 1-based keys
            for key in (f"block_{idx}", f"block_{idx + 1}"):
                if key in data:
                    blk.translation = strip_enclosing_quotes(data[key])
                    break
    except json.JSONDecodeError:
        repaired_data = _repair_truncated_json(json_string) or {}
        for idx, blk in enumerate(blk_list):
            for key in (f"block_{idx}", f"block_{idx + 1}"):
                if key in repaired_data:
                    blk.translation = strip_enclosing_quotes(repaired_data[key])
                    break

def set_upper_case(blk_list: list[TextBlock], upper_case: bool):
    for blk in blk_list:
        translation = blk.translation
        if translation is None:
            continue
        if upper_case and not translation.isupper():
            blk.translation = translation.upper() 
        elif not upper_case and translation.isupper():
            blk.translation = translation.lower().capitalize()
        else:
            blk.translation = translation

def format_translations(blk_list: list[TextBlock], trg_lng_cd: str, upper_case: bool = True):
    for blk in blk_list:
        translation = blk.translation
        if translation is None:
            continue
        if upper_case and not translation.isupper():
            blk.translation = translation.upper()
        elif not upper_case and translation.isupper():
            blk.translation = translation.lower().capitalize()
        else:
            blk.translation = translation

def is_there_text(blk_list: list[TextBlock]) -> bool:
    return any(blk.text for blk in blk_list)

def has_translatable_content(text: str | None) -> bool:
    """True when source text contains a letter or number worth translating."""
    if not text:
        return False
    return any(ch.isalnum() for ch in text)

def is_renderable_translation(translation: str | None) -> bool:
    """True if the render stage should draw this translation.

    Punctuation-only translations (an echoed "?", "!?", "...") aren't worth
    redrawing — the original artwork already shows the same thing. Anything
    gated on rendering (like inpainting) must skip them too, otherwise the
    bubble gets cleaned with nothing drawn over it. Unlike a length check,
    this keeps legitimate single-character translations (e.g. "何", "5").
    """
    return has_translatable_content(translation)


# ---------------------------------------------------------------------------
# Utilità di parsing dei payload Gemini / browser (portate da KomicTranslate)
# Usate da modules.gemini_translation_payload e modules.ocr.browser_ocr
# ---------------------------------------------------------------------------

# Virgolette di chiusura spurie: Gemini a volte avvolge le traduzioni in
# virgolette ("...«..» ecc.): il balloon finisce con "SEGUITEMI!" invece di
# SEGUITEMI!. Si toglie SOLO la coppia che racchiude l'intera stringa.
_QUOTE_PAIRS = (
    ('"', '"'),
    ('“', '”'),
    ('„', '“'),
    ('„', '”'),
    ('«', '»'),
    ('‹', '›'),
    ("'", "'"),
    ('‘', '’'),
)


def strip_enclosing_quotes(text):
    """Rimuove la coppia di virgolette che racchiude l'intera stringa.

    Idempotente (max 3 passate per doppi avvolgimenti), preserva le virgolette
    INTERNE ("GRIDAI: \\"NO!\\""), niente se la coppia non e' bilanciata o la
    stringa e' troppo corta. Non-stringa -> intoccata.
    """
    if not isinstance(text, str):
        return text
    s = text.strip()
    for _ in range(3):
        if len(s) < 2:
            break
        pair = next(((o, c) for o, c in _QUOTE_PAIRS
                     if s[0] == o and s[-1] == c), None)
        if pair is None:
            break
        s = s[1:-1].strip()
    return s


def _unescape_json_string(s: str) -> str:
    """Unescape delle sequenze di escape JSON più comuni."""
    return (
        s.replace('\\n', '\n')
        .replace('\\r', '\r')
        .replace('\\t', '\t')
        .replace("\\'", "'")
        .replace('\\"', '"')
        .replace('\\\\', '\\')
    )


def _escape_newlines_in_strings(s: str) -> str:
    out = []
    in_str = False
    esc = False
    for ch in s:
        if in_str:
            if ch == "\n":
                out.append("\\n")
                continue
            if ch == "\r":
                out.append("\\r")
                continue
        out.append(ch)
        if esc:
            esc = False
        else:
            if ch == "\\":
                esc = True
            elif ch == '"':
                in_str = not in_str
    return ''.join(out)


def _extract_json_object(text: str) -> Optional[str]:
    """Estrae l'oggetto JSON bilanciato (gestisce le code-fence ```json)."""
    fence_match = re.search(r"```(?:json|JSON)?\s*([\s\S]*?)\s*```", text)
    if fence_match:
        inner = fence_match.group(1)
        start = inner.find("{")
        if start != -1:
            result = _scan_balanced(inner, start)
            if result is not None:
                return result
    start = text.find("{")
    if start == -1:
        return None
    return _scan_balanced(text, start)


def _scan_balanced(text: str, start: int) -> Optional[str]:
    """Scansiona da ``start`` restituendo la sott-stringa fino a graffa pari."""
    brace = 0
    in_str = False
    esc = False
    for i, ch in enumerate(text[start:], start):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == '{':
                brace += 1
            elif ch == '}':
                brace -= 1
                if brace == 0:
                    return text[start:i + 1]
    return None


def _repair_truncated_last_block(text: str) -> Optional[dict]:
    """Ripara JSON con ultimo blocco troncato senza chiusura."""
    result = {}
    block_start_pattern = re.compile(r'"block_(\d+)"\s*:\s*"')

    pos = 0
    while pos < len(text):
        match = block_start_pattern.search(text, pos)
        if not match:
            break

        idx = match.group(1)
        value_start = match.end()
        remaining = text[value_start:]

        next_block_match = re.search(r'"\s*,\s*"block_(\d+)"\s*:', remaining)
        closing_brace_match = re.search(r'"\s*}', remaining)
        end_of_text_match = re.search(r'["\']?\s*$', remaining)

        if next_block_match and closing_brace_match:
            next_block_pos = next_block_match.start()
            closing_brace_pos = closing_brace_match.start()
            if next_block_pos < closing_brace_pos:
                value_end = value_start + next_block_pos
            else:
                value_end = value_start + closing_brace_pos
        elif next_block_match:
            value_end = value_start + next_block_match.start()
        elif closing_brace_match:
            value_end = value_start + closing_brace_match.start()
        elif end_of_text_match:
            value_end = value_start + end_of_text_match.start()
        else:
            value_end = len(text)

        raw_value = text[value_start:value_end]
        result[f"block_{idx}"] = _unescape_json_string(raw_value)
        pos = value_end

    return result if result else None


def _repair_json_with_unescaped_quotes(text: str) -> Optional[dict]:
    """Ripara JSON in cui le virgolette interne non sono state escaped."""
    result = {}
    block_start_pattern = re.compile(r'"block_(\d+)"\s*:\s*"')

    pos = 0
    while pos < len(text):
        match = block_start_pattern.search(text, pos)
        if not match:
            break

        idx = match.group(1)
        value_start = match.end()
        remaining = text[value_start:]

        next_block_match = re.search(r'"\s*,\s*"block_(\d+)"\s*:', remaining)
        closing_brace_match = re.search(r'"\s*}', remaining)

        if next_block_match and closing_brace_match:
            next_block_pos = next_block_match.start()
            closing_brace_pos = closing_brace_match.start()
            if next_block_pos < closing_brace_pos:
                value_end = value_start + next_block_pos
            else:
                value_end = value_start + closing_brace_pos
        elif next_block_match:
            value_end = value_start + next_block_match.start()
        elif closing_brace_match:
            value_end = value_start + closing_brace_match.start()
        else:
            value_end = len(text)

        raw_value = text[value_start:value_end]
        result[f"block_{idx}"] = _unescape_json_string(raw_value)
        pos = value_end

    return result if result else None


def _repair_truncated_json(text: str) -> Optional[dict]:
    """Estrae coppie block_N/valore tramite regex anche su JSON troncato.

    Viene chiamato solo se ``_extract_json_object`` fallisce.
    """
    pattern = re.compile(
        r'"block_(\d+)"\s*:\s*"((?:[^"\\]|\\.)*)"',
        re.DOTALL
    )
    result = {}
    for match in pattern.finditer(text):
        idx = match.group(1)
        result[f"block_{idx}"] = _unescape_json_string(match.group(2))

    repaired_quotes = _repair_json_with_unescaped_quotes(text) or {}
    repaired_last_block = _repair_truncated_last_block(text) or {}

    merged = {}
    for candidate in (result, repaired_quotes, repaired_last_block):
        for key, value in candidate.items():
            if key not in merged or (value and len(str(value).strip()) >= len(str(merged[key]).strip())):
                merged[key] = value

    return merged if merged else None


def validate_translation_integrity(data: Any, expected_count: int) -> Dict[str, Any]:
    """Valida l'integrità del risultato della traduzione.

    Verifica che siano presenti tutti i blocchi e che non ci siano troncamenti.
    """
    report = {
        "is_valid": True,
        "missing_blocks": [],
        "empty_blocks": [],
        "total_found": 0,
        "expected": expected_count,
        "error": None
    }

    try:
        if isinstance(data, str):
            data = json.loads(data)

        if not isinstance(data, dict):
            report["is_valid"] = False
            report["error"] = "Il risultato non è un dizionario JSON valido."
            return report

        if "translation" in data and isinstance(data["translation"], dict):
            data = data["translation"]

        found_blocks = {}
        for k, v in data.items():
            match = re.search(r"block_(\d+)", str(k))
            if match:
                found_blocks[int(match.group(1))] = v

        report["total_found"] = len(found_blocks)

        is_one_based = 0 not in found_blocks and expected_count in found_blocks
        start_idx = 1 if is_one_based else 0
        end_idx = expected_count + 1 if is_one_based else expected_count

        for i in range(start_idx, end_idx):
            if i not in found_blocks:
                report["missing_blocks"].append(f"block_{i}")
                report["is_valid"] = False
            else:
                val = str(found_blocks[i]).strip()
                if not val or val.lower() in ["null", "none", "n/a"]:
                    report["empty_blocks"].append(f"block_{i}")
                    report["is_valid"] = False

    except Exception as e:
        report["is_valid"] = False
        report["error"] = str(e)

    return report
