"""Registro dei siti "browser" automatizzabili.

Un registro, non una lista sparsa: aggiungere un sito significa creare un
file in questo package e registrarlo qui sotto.
"""
from typing import Dict, List

from .base import BrowserSite
from .gemini import GEMINI
from .dola import DOLA

# Chiave -> sito. La chiave e' anche il translator_key usato nel config.
SITES: Dict[str, BrowserSite] = {
    GEMINI.key: GEMINI,
    DOLA.key: DOLA,
}

# Chiavi usate nelle versioni precedenti del programma, mappate su quelle
# attuali. Serve perche' il translator scelto viene salvato nel registry di
# Windows: un utente che aveva "TXT" deve continuare a funzionare.
LEGACY_KEYS: Dict[str, str] = {
    "TXT": "Gemini",
}

GROUP_LABEL = "── Chat via browser ──"


# Etichette -> chiavi: i dropdown mostrano l'etichetta (es. 'Gemini
# browser') ma la chiave persistita e' un'altra (es. 'Gemini'). Con questa
# mappa get_site/resolve_key/is_browser_site accettano ENTRAMBE (rinomina
# 15-11-2026: prima etichetta e chiave coincidevano e nessuno se ne
# accorgeva; dopo, validate_translator scambiava il sito per il modello
# Gemini via API e chiedeva una API key inesistente).
_LABEL_TO_KEY: Dict[str, str] = {s.label: k for k, s in SITES.items()}


def get_site(key: str):
    """Ritorna l'adapter del sito, risolvendo anche chiavi legacy ed etichette."""
    if key is None:
        return None
    resolved = LEGACY_KEYS.get(key, key)
    if resolved not in SITES:
        resolved = _LABEL_TO_KEY.get(resolved, resolved)
    return SITES.get(resolved)


def resolve_key(key: str):
    """'TXT' -> 'Gemini', 'Gemini browser' -> 'Gemini'. Per chiavi gia'
    valide restituisce la stessa chiave."""
    if key is None:
        return None
    if key in LEGACY_KEYS:
        return LEGACY_KEYS[key]
    if key in SITES:
        return key
    return _LABEL_TO_KEY.get(key, key)


def is_browser_site(key: str) -> bool:
    """True se la chiave identifica un sito browser (quindi va automatizzato)."""
    return get_site(key) is not None


def _visible():
    """Solo i siti non nascosti: quelli che finiscono nel dropdown."""
    return {k: s for k, s in SITES.items() if not s.hidden}


def site_keys(include_hidden: bool = False) -> List[str]:
    src = SITES if include_hidden else _visible()
    return list(src)


def site_labels(include_hidden: bool = False) -> List[str]:
    src = SITES if include_hidden else _visible()
    return [s.label for s in src.values()]


__all__ = [
    "BrowserSite",
    "SITES",
    "LEGACY_KEYS",
    "GROUP_LABEL",
    "GEMINI",
    "DOLA",
    "get_site",
    "resolve_key",
    "is_browser_site",
    "site_keys",
    "site_labels",
]