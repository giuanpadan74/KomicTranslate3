from modules.gemini_response_scripts import _copy_button_helpers


def get_js_extract(expected_count: int, keyed_mode: bool = False) -> str:
    return f"""
        (function() {{
            const expectedCount = {expected_count};
            const keyedMode = {str(keyed_mode).lower()};
            {_copy_button_helpers()}

            function extractJson(text) {{
                if (!text) return null;
                const startIdx = text.indexOf('{{');
                const endIdx = text.lastIndexOf('}}');
                if (startIdx !== -1 && endIdx !== -1 && endIdx > startIdx) {{
                    const possibleJson = text.substring(startIdx, endIdx + 1);
                    if (possibleJson.includes('"block_1"')) return possibleJson;
                }}
                return null;
            }}

            function isCompleteResult(parsed) {{
                if (!parsed || typeof parsed !== 'object') return false;
                const keys = Object.keys(parsed).filter(k => /^block_\\d+$/.test(k));
                if (keyedMode) {{
                    // Completezza per conteggio (bug trovato dal POC OCR, Stadio A
                    // 2026-11-14): con block_1 da solo un JSON troncato a meta'
                    // streaming (block_1..block_k, k<N) veniva accettato come
                    // completo e l'automator finalizzava presto perdendo i blocchi
                    // restanti. Con expectedCount noto servono TUTTE le chiavi
                    // block_1..block_N — presenza, non contenuto: un OCR puo'
                    // legittimamente restituire "" per un blocco illeggibile.
                    if (expectedCount > 0) {{
                        for (let i = 1; i <= expectedCount; i++) {{
                            const key = `block_${{i}}`;
                            if (!keys.includes(key)) return false;
                            // Ultimo blocco in streaming: la chiave c'e' ma il
                            // valore oggetto puo' essere troncato (manca
                            // "transl" e la graffa). Non e' ancora completo.
                            const value = parsed[key];
                            let dual = null;
                            if (typeof value === 'string' && value.trim().startsWith('{{')) {{
                                try {{ dual = JSON.parse(value); }}
                                catch (error) {{ return false; }}
                            }} else if (value && typeof value === 'object') {{
                                dual = value;
                            }}
                            if (dual && !(('transl' in dual) || ('translation' in dual)
                                          || ('it' in dual) || ('text' in dual))) {{
                                return false;
                            }}
                        }}
                        return true;
                    }}
                    return keys.includes('block_1');
                }}
                if (!keys.length || expectedCount <= 0) return keys.length > 0;
                for (let i = 1; i <= expectedCount; i++) {{
                    const value = parsed[`block_${{i}}`];
                    if (typeof value === 'string') {{
                        if (!value.trim()) return false;
                        continue;
                    }}
                    if (!value || typeof value !== 'object') return false;
                    if (!('it' in value) && !('text' in value)) return false;
                }}
                return true;
            }}

            function resolveCandidate(text) {{
                if (!text) return null;
                const jsonCandidate = extractJson(text);
                if (jsonCandidate) {{
                    try {{
                        JSON.parse(jsonCandidate);
                        return jsonCandidate;
                    }} catch (error) {{
                        // Recupero: prima si riprova con le virgolette
                        // normalizzate (spesso e' l'unica rottura), poi la
                        // scansione bilanciata, infine i vecchi fallback.
                        try {{
                            const normalized = normalizeQuotes(jsonCandidate);
                            JSON.parse(normalized);
                            return normalized;
                        }} catch (error2) {{
                            // Virgolette doppie grezze dentro i valori: Lexer
                            // JSON le legge come chiusura e il testo viene
                            // troncato. Mettiamo in escape solo quelle che non
                            // sono veri terminatori (, }} : fine stringa).
                            try {{
                                const escaped = escapeInnerQuotes(normalized);
                                JSON.parse(escaped);
                                return escaped;
                            }} catch (error3) {{
                                const recovered = extractBlocksBalanced(text) || extractStructuredBlocks(text) || parsePlainBlocks(text);
                                if (recovered) {{
                                    // Il recupero puo' aver rimesso virgolette
                                    // grezze nei valori-oggetto: ripara anche
                                    // qui prima di restituire il JSON.
                                    try {{ JSON.parse(recovered); return recovered; }}
                                    catch (error4) {{ return escapeInnerQuotes(recovered); }}
                                }}
                                return jsonCandidate;
                            }}
                        }}
                    }}
                }}
                return extractBlocksBalanced(text) || extractStructuredBlocks(text) || parsePlainBlocks(text);
            }}

            function extractStructuredBlocks(text) {{
                if (!text || !text.includes('block_1')) return null;
                const blocks = {{}};
                const regex = /"?block_(\\d+)"?\\s*[:=]\\s*"([\\s\\S]*?)(?="\\s*,\\s*"block_\\d+"\\s*:|"$|\\n\\s*"?block_\\d+"?\\s*[:=]|\\n\\s*}}|\\s*}}\\s*$)/g;
                let match;
                while ((match = regex.exec(text)) !== null) blocks[`block_${{match[1]}}`] = match[2].replace(/\\\\n/g, '\\n').replace(/\\\\r/g, '\\r').replace(/\\\\t/g, '\\t').replace(/\\"/g, '"').replace(/\\\\\\\\/g, '\\\\').trim();
                return Object.keys(blocks).length ? JSON.stringify(blocks) : null;
            }}

            function parsePlainBlocks(text) {{
                if (!text || !text.includes('block_1')) return null;
                const blocks = {{}};
                const regex = /"?block_(\\d+)"?\\s*[:=]\\s*["']?(.+?)["']?(?:,?$)/gm;
                let match;
                while ((match = regex.exec(text)) !== null) blocks[`block_${{match[1]}}`] = match[2].trim();
                return Object.keys(blocks).length ? JSON.stringify(blocks) : null;
            }}

            // Recupero a scansione bilanciata (16-11-2026). I valori possono
            // essere OGGETTI annidati ({{"orig": ..., "transl": ...}}) su
            // piu' righe: le regex riga-based qui sotto troncavano al primo
            // a capo e il valore spezzato non decodificava piu' lato Python
            // (sintomo: testi letteralmente "{{..."). Scan manuale: chiave
            // block_N, poi valore tra virgolette (con escape) o oggetto
            // bilanciato.
            function extractBlocksBalanced(rawText) {{
                const text = normalizeQuotes(rawText);
                if (!text || text.indexOf('block_1') === -1) return null;
                const blocks = {{}};
                const keyRegex = /["\\u201C\\u201D']?block_(\\d+)["\\u201C\\u201D']?\\s*[:=]/g;
                let m;
                while ((m = keyRegex.exec(text)) !== null) {{
                    let i = keyRegex.lastIndex;
                    while (i < text.length && /\\s/.test(text[i])) i++;
                    let value = null;
                    if (text[i] === '{{') {{
                        let depth = 0, inStr = false, esc = false, j = i;
                        for (; j < text.length; j++) {{
                            const ch = text[j];
                            if (inStr) {{
                                if (esc) esc = false;
                                else if (ch === '\\\\') esc = true;
                                else if (ch === '"') {{
                                    // Solo un terminatore reale chiude la
                                    // stringa: una virgoletta interna al testo
                                    // (es. HE SAID "CIAO" ORA) non deve farlo.
                                    let k = j + 1;
                                    while (k < text.length && /\\s/.test(text[k])) k++;
                                    const nx = text[k];
                                    if (nx === ',' || nx === '}}' || nx === ':' || k >= text.length) inStr = false;
                                }}
                                continue;
                            }}
                            if (ch === '"') inStr = true;
                            else if (ch === '{{') depth++;
                            else if (ch === '}}') {{
                                depth--;
                                if (depth === 0) {{ j++; break; }}
                            }}
                        }}
                        value = escapeInnerQuotes(text.substring(i, j));
                        keyRegex.lastIndex = Math.max(j, i + 1);
                    }} else if (text[i] === '"') {{
                        let j = i + 1, esc = false;
                        for (; j < text.length; j++) {{
                            const ch = text[j];
                            if (esc) esc = false;
                            else if (ch === '\\\\') esc = true;
                            else if (ch === '"') {{
                                let k = j + 1;
                                while (k < text.length && /\\s/.test(text[k])) k++;
                                const nx = text[k];
                                if (nx === ',' || nx === '}}' || nx === ':' || k >= text.length) {{ j++; break; }}
                            }}
                        }}
                        value = text.substring(i, j);
                        // Il valore e' stato catturato grezzo (con le
                        // virgolette avvolgenti): lo-normalizza come fa
                        // extractStructuredBlocks, altrimenti lato Python
                        // arrivano le virgolette dentro al testo.
                        if (value.length >= 2 && value[0] === '"' && value[value.length - 1] === '"') {{
                            value = value.slice(1, -1);
                        }}
                        value = value.replace(/\\n/g, '\\n').replace(/\\r/g, '\\r').replace(/\\t/g, '\\t').replace(/\\"/g, '"').replace(/\\\\/g, '\\\\');
                        keyRegex.lastIndex = Math.max(j, i + 1);
                    }} else {{
                        let j = i;
                        while (j < text.length && text[j] !== '\\n' && text[j] !== ',') j++;
                        value = text.substring(i, j).trim();
                        keyRegex.lastIndex = Math.max(j, i + 1);
                    }}
                    if (value) blocks[`block_${{m[1]}}`] = value;
                }}
                return Object.keys(blocks).length ? JSON.stringify(blocks) : null;
            }}

            function normalizeQuotes(text) {{
                // Il renderer del chat puo' trasformare le virgolette dritte
                // in tipografiche: JSON.parse muore e si finisce nel recupero.
                // Normalizzazione best effort solo nel percorso di recupero
                // (sul JSON valido non serve e non deve toccare il contenuto).
                return String(text)
                    .replace(/[\\u201C\\u201D]/g, '"')
                    .replace(/[\\u2018\\u2019]/g, "'");
            }}

            // Escape delle virgolette interne ai valori: una `"` e' un
            // terminatore solo se seguita da , }} : o fine della stringa.
            // Le altre virgolette fanno parte del testo del balloon.
            function escapeInnerQuotes(text) {{
                const s = String(text);
                let out = '';
                let inStr = false;
                let esc = false;
                for (let i = 0; i < s.length; i++) {{
                    const ch = s[i];
                    if (esc) {{ out += ch; esc = false; continue; }}
                    if (inStr && ch === '\\\\') {{ out += ch; esc = true; continue; }}
                    if (ch === '"') {{
                        if (!inStr) {{ inStr = true; }}
                        else {{
                            let k = i + 1;
                            while (k < s.length && /\\s/.test(s[k])) k++;
                            const nx = s[k];
                            if (nx === ',' || nx === '}}' || nx === ':' || k >= s.length) {{
                                inStr = false;
                            }} else {{
                                out += '\\\\';  // virgoletta interna: escape
                            }}
                        }}
                    }}
                    out += ch;
                }}
                return out;
            }}

            // Hook test offline (node): senza document l'orchestrazione DOM
            // non ha senso — si espongono le funzioni pure e si esce prima
            // di toccare il DOM.
            if (typeof document === 'undefined') {{
                globalThis.__extractFns = {{ extractJson, resolveCandidate,
                    extractBlocksBalanced, extractStructuredBlocks,
                    parsePlainBlocks, isCompleteResult, normalizeQuotes,
                    escapeInnerQuotes }};
                return null;
            }}

            // ESTRAZIONE PRIMA: un JSON completo block_1..block_N nel DOM e' di
            // per se' la prova che la generazione e' finita. Prima si verificava
            // prima l'euristica di fine generazione (bottone copia / pollici /
            // Invia attivo senza Stop): se i selettori di quegli elementi
            // divergevano dal DOM corrente, restituiva "NOT_FINISHED" a ciclo
            // infinito anche con il JSON gia' mostrato a schermo, e l'automator
            // non premeva mai Copia, non chiudeva la finestra e non restituiva
            // nulla al programma.
            let resultData = null;
            for (const block of document.querySelectorAll('pre, code, .code-block-body')) {{
                resultData = resolveCandidate(block.innerText);
                if (resultData) break;
            }}

            if (!resultData) {{
                for (const selector of ['.message-content', '[data-testid="response-container"]', '.markdown']) {{
                    const elements = document.querySelectorAll(selector);
                    if (elements.length > 0) {{
                        const lastText = elements[elements.length - 1].innerText;
                        resultData = resolveCandidate(lastText);
                        if (resultData) break;
                    }}
                }}
            }}

            if (resultData) {{
                try {{
                    return isCompleteResult(JSON.parse(resultData)) ? resultData : "INCOMPLETE_JSON";
                }} catch (error) {{
                    return "INVALID_JSON";
                }}
            }}

            // Nessun JSON estrabile: l'euristica di fine generazione decide
            // solo se vale la pena continuare a sondare il DOM.
            function isGenerationFinished() {{
                const copyState = buildState(false);
                const copyPresent = (
                    copyState.ready
                    || (
                        copyState.status !== 'missing'
                        && copyState.visible
                        && copyState.enabled
                        && copyState.rendered
                        && (
                            copyState.associated_with_response
                            || copyState.in_response_container
                            || copyState.response_container_found
                        )
                    )
                );
                const feedbackIcons = document.querySelector('button[aria-label*="Buona risposta"]') ||
                    document.querySelector('button[aria-label*="Good response"]') ||
                    document.querySelector('[data-testid="thumbs-up-button"]') ||
                    document.querySelector('mat-icon[svgicon*="thumb_up"]');
                const stopBtn = document.querySelector('button[aria-label*="Interrompi"]') ||
                    document.querySelector('button[aria-label*="Stop"]');
                const sendBtn = document.querySelector('button[aria-label*="Invia"]') ||
                    document.querySelector('button[aria-label*="Send"]');
                return copyPresent || feedbackIcons !== null || (sendBtn && !sendBtn.disabled && !stopBtn);
            }}
            if (!isGenerationFinished()) return "NOT_FINISHED";
            return "JSON_NOT_FOUND";
        }})();
    """
