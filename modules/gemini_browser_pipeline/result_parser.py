import json
import re
from typing import Optional, List, Dict, Any
from .types import VisionFailureReason


def _escape_inner_quotes(text: str) -> str:
    """Mette in escape le `"` interne ai valori JSON (non i terminatori).

    Una virgolette e' un terminatore solo se seguita da `,`, `}`, `:` o
    dalla fine della stringa. Le altre appartengono al testo del balloon.
    """
    out = []
    in_str = False
    esc = False
    for i, ch in enumerate(text):
        if esc:
            out.append(ch)
            esc = False
            continue
        if in_str and ch == '\\':
            out.append(ch)
            esc = True
            continue
        if ch == '"':
            if not in_str:
                in_str = True
            else:
                j = i + 1
                while j < len(text) and text[j].isspace():
                    j += 1
                nxt = text[j] if j < len(text) else ''
                if nxt in (',', '}', ':', ''):
                    in_str = False
                else:
                    out.append('\\')
        out.append(ch)
    return ''.join(out)


def _decode_escaped(value: str) -> str:
    """Decodifica \\" e \\n nei valori catturati dal fallback regex."""
    if '\\' not in value:
        return value
    try:
        return str(json.loads('"' + value + '"'))
    except Exception:
        return value


def parse_json_response(raw_text: str) -> Optional[List[Dict[str, Any]]]:
    cleaned = raw_text.strip()
    if "```json" in cleaned:
        cleaned = cleaned.split("```json")[1].split("```")[0]
    elif "```" in cleaned:
        cleaned = cleaned.split("```")[1].split("```")[0]
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1:
        cleaned = cleaned[start : end + 1]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Virgolette grezze nei valori: ripara prima di arrendersi al regex.
        repaired = _escape_inner_quotes(cleaned)
        try:
            data = json.loads(repaired)
        except json.JSONDecodeError:
            return _try_fallback_parse(repaired)
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return data
    return None


def _try_fallback_parse(text: str) -> Optional[List[Dict[str, Any]]]:
    block_pattern = re.compile(
        r'["\']?id["\']?\s*:\s*["\']?(block_\d+)["\']?', re.IGNORECASE
    )
    fr_pattern = re.compile(r'["\']?fr["\']?\s*:\s*["\']([^"\']+)["\']', re.IGNORECASE)
    it_pattern = re.compile(r'["\']?it["\']?\s*:\s*["\']([^"\']+)["\']', re.IGNORECASE)
    matches = block_pattern.finditer(text)
    results = []
    for m in matches:
        block_id = m.group(1)
        fr = ""
        it = ""
        fr_m = re.search(fr_pattern, text[m.end() : m.end() + 500])
        if fr_m:
            fr = _decode_escaped(fr_m.group(1))
        it_m = re.search(it_pattern, text[m.end() : m.end() + 500])
        if it_m:
            it = _decode_escaped(it_m.group(1))
        results.append({"id": block_id, "fr": fr, "it": it})
    return results if results else None


def validate_completeness(
    data: List[Dict[str, Any]], expected_count: int
) -> tuple[bool, VisionFailureReason]:
    if not data:
        return False, VisionFailureReason.JSON_NOT_FOUND
    found = sum(1 for item in data if item.get("id"))
    if found < expected_count:
        return False, VisionFailureReason.JSON_INCOMPLETE
    return True, VisionFailureReason.JSON_NOT_FOUND


def normalize_keys(data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    normalized = []
    for item in data:
        entry = {}
        raw_id = item.get("id") or item.get("block_id") or item.get("block") or ""
        entry["id"] = _normalize_id(raw_id)
        entry["fr"] = item.get("fr") or item.get("text") or item.get("source") or ""
        entry["it"] = item.get("it") or item.get("translation") or item.get("target") or ""
        entry["note"] = item.get("note") or item.get("notes") or None
        normalized.append(entry)
    return normalized


def _normalize_id(raw_id: str) -> str:
    if isinstance(raw_id, int):
        return f"block_{raw_id}"
    raw_id = str(raw_id).strip()
    if raw_id.startswith("block_"):
        return raw_id
    return f"block_{raw_id}"


def parse_and_validate(
    raw_text: str, expected_count: int
) -> tuple[Optional[List[Dict[str, Any]]], VisionFailureReason]:
    data = parse_json_response(raw_text)
    if data is None:
        return None, VisionFailureReason.JSON_PARSE_ERROR
    data = normalize_keys(data)
    is_complete, reason = validate_completeness(data, expected_count)
    if not is_complete:
        return data, reason
    return data, VisionFailureReason.JSON_NOT_FOUND