def get_js_attach_and_upload_image(temp_path: str) -> str:
    """Restituisce diagnostica stabile su attach/input file di Gemini."""
    escaped = temp_path.replace("\\", "\\\\").replace("'", "\\'")
    return f'''
        (function() {{
            const filePath = '{escaped}';
            const result = {{
                step: 'start',
                attachSelector: null,
                fileInputFound: false,
                fileInputCount: 0,
                filePath: filePath,
                inputAccept: null,
                inputDisabled: null,
                previewFound: false,
                valueSetterExists: false,
                composerFound: false,
                composerClicked: false,
                visibleButtonLabels: [],
                menuTexts: [],
                createImageFound: false,
                error: null
            }};

            try {{
                const composer = document.querySelector('textarea') ||
                                 document.querySelector('[role="textbox"]') ||
                                 document.querySelector('[contenteditable="true"]');
                if (composer) {{
                    result.composerFound = true;
                    if (typeof composer.focus === 'function') {{
                        composer.focus();
                    }}
                    if (typeof composer.click === 'function') {{
                        composer.click();
                        result.composerClicked = true;
                    }}
                }}

                const visibleButtons = Array.from(document.querySelectorAll('button, [role="button"]'))
                    .filter(el => el.offsetParent !== null)
                    .map(el => (el.getAttribute('aria-label') || el.textContent || '').trim())
                    .filter(text => text)
                    .slice(0, 20);
                result.visibleButtonLabels = visibleButtons;

                const attachSelectors = [
                    'button[aria-label="Plus"]',
                    'button[aria-label="Più"]',
                    'button[aria-label="+"]',
                    'button[aria-label*="plus" i]',
                    '[role="button"][aria-label="Plus"]',
                    '[role="button"][aria-label="Più"]',
                    '[role="button"][aria-label="+"]',
                    '[role="button"][aria-label*="plus" i]',
                    'button[aria-label*="attach" i]',
                    'button[aria-label*="aggiungi" i]',
                    'button[aria-label*="allega" i]',
                    '[data-testid="attach-button"]',
                    'button[type="button"][aria-label*="upload" i]',
                    'button[type="button"]',
                    '[role="button"]'
                ];

                for (const sel of attachSelectors) {{
                    const buttons = Array.from(document.querySelectorAll(sel));
                    for (const btn of buttons) {{
                        const label = (btn.getAttribute('aria-label') || btn.textContent || '').trim();
                        const isPlusButton = label === '+' || label.toLowerCase() === 'plus' || label.toLowerCase() === 'più';
                        const isUploadButton = /attach|aggiungi|allega|upload|carica/i.test(label);
                        if (btn.disabled || (!isPlusButton && !isUploadButton && (sel === 'button[type="button"]' || sel === '[role="button"]'))) {{
                            continue;
                        }}
                        btn.click();
                        result.attachSelector = sel + ' => ' + label;
                        result.step = isPlusButton ? 'plus_clicked' : 'attach_clicked';
                        break;
                    }}
                    if (result.attachSelector) {{
                        break;
                    }}
                }}

                const menuCandidates = Array.from(document.querySelectorAll('[role="menuitem"], [role="button"], button, div, li, span'))
                    .map(el => (el.textContent || '').trim())
                    .filter(text => text)
                    .filter(text => /carica file|create image|crea immagine/i.test(text));
                result.menuTexts = menuCandidates.slice(0, 10);
                result.createImageFound = menuCandidates.some(text => /create image|crea immagine/i.test(text));

                const uploadEntry = Array.from(document.querySelectorAll('[role="menuitem"], [role="button"], button, div, li, span'))
                    .find(el => /carica file/i.test((el.textContent || '').trim()));
                if (uploadEntry) {{
                    uploadEntry.click();
                    result.step = 'upload_menu_clicked';
                }}

                const inputs = Array.from(document.querySelectorAll('input[type="file"]'));
                result.fileInputCount = inputs.length;
                const fileInput = inputs.find(el => !el.disabled) || inputs[0] || null;

                if (!fileInput) {{
                    if (result.step === 'upload_menu_clicked') {{
                        result.step = 'upload_menu_clicked_no_input';
                    }} else if (result.attachSelector) {{
                        result.step = 'attach_clicked_no_input';
                    }} else {{
                        result.step = 'no_attach_no_input';
                    }}
                    return JSON.stringify(result);
                }}

                result.fileInputFound = true;
                result.inputAccept = fileInput.getAttribute('accept');
                result.inputDisabled = !!fileInput.disabled;
                result.step = 'file_input_found';

                const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
                result.valueSetterExists = !!(descriptor && descriptor.set);

                const preview = document.querySelector('img[src*="blob"], img[src*="data:image"]');
                result.previewFound = !!preview;
                result.step = preview ? 'preview_already_present' : 'file_input_ready';
                return JSON.stringify(result);

            }} catch(e) {{
                result.step = 'exception';
                result.error = String(e && e.message ? e.message : e);
                return JSON.stringify(result);
            }}
        }})();
    '''


def get_js_focus_composer() -> str:
    return '''
        (function() {
            const composer = document.querySelector('textarea') ||
                             document.querySelector('[role="textbox"]') ||
                             document.querySelector('[contenteditable="true"]');
            if (!composer) {
                return JSON.stringify({ found: false, clicked: false, active: false });
            }
            if (typeof composer.focus === 'function') composer.focus();
            if (typeof composer.click === 'function') composer.click();
            const rect = composer.getBoundingClientRect();
            const cx = rect.left + rect.width / 2;
            const cy = rect.top + rect.height / 2;
            composer.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, clientX: cx, clientY: cy }));
            composer.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, clientX: cx, clientY: cy }));
            composer.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: cx, clientY: cy }));
            return JSON.stringify({
                found: true,
                clicked: true,
                active: document.activeElement === composer,
                tag: composer.tagName,
                ariaLabel: composer.getAttribute('aria-label') || ''
            });
        })();
    '''


def get_js_check_ready_for_input() -> str:
    """Verifica se il campo input è pronto."""
    return '''
        (function() {
            const input = document.querySelector('textarea') ||
                          document.querySelector('[role="textbox"]') ||
                          document.querySelector('[contenteditable="true"]');
            return input !== null && input.getBoundingClientRect().width > 0;
        })();
    '''


def get_js_inject_text(text: str) -> str:
    escaped = text.replace('\\', '\\\\').replace("'", "\\'")
    escaped = escaped.replace('\\n', '\\\\n').replace('\\r', '\\\\r')
    return f'''
        (function() {{
            const input = document.querySelector('textarea') ||
                          document.querySelector('[role="textbox"]') ||
                          document.querySelector('[contenteditable="true"]');
            if (!input) return false;
            
            input.focus();
            const setter = Object.getOwnPropertyDescriptor(
                window.HTMLTextAreaElement.prototype, 'value'
            ).set;
            setter.call(input, '{escaped}');
            input.dispatchEvent(new Event('input', {{ bubbles: true }}));
            return true;
        }})();
    '''


def get_js_is_send_enabled() -> str:
    return '''
        (function() {
            const btn = document.querySelector('button[aria-label*="Invia"]') ||
                        document.querySelector('button[aria-label*="Send"]') ||
                        document.querySelector('button[aria-label*="Run"]') ||
                        document.querySelector('[data-testid="send-button"]') ||
                        document.querySelector('button[type="submit"]');
            if (!btn) {
                return false;
            }
            const visible = btn.offsetParent !== null
                         || (btn.offsetWidth > 0 && btn.offsetHeight > 0)
                         || getComputedStyle(btn).visibility !== 'hidden';
            return !btn.disabled && visible;
        })();
    '''


def get_js_has_image_attachment() -> str:
    return '''
(function() {
    var removeLabels = [
        'Remove file', 'Remove attachment', 'Delete file',
        'Rimuovi file', 'Rimuovi allegato', 'Elimina file',
        'Rimuovi'
    ];
    var allBtns = document.querySelectorAll('button[aria-label]');
    var removeCount = 0;
    for (var bi = 0; bi < allBtns.length; bi++) {
        var b = allBtns[bi];
        var lab = (b.getAttribute('aria-label') || '').toLowerCase();
        var matched = false;
        for (var li = 0; li < removeLabels.length; li++) {
            if (lab.indexOf(removeLabels[li].toLowerCase()) !== -1) {
                matched = true;
                break;
            }
        }
        if (!matched) continue;
        var rect = b.getBoundingClientRect();
        if (b.offsetParent !== null || (rect.width > 0 && rect.height > 0)) {
            removeCount++;
        }
    }
    if (removeCount > 0) {
        return { ok: true, count: removeCount, marker: 'remove_file' };
    }

    var sendBtn = document.querySelector('button[aria-label*="Invia"]') ||
                  document.querySelector('button[aria-label*="Send"]') ||
                  document.querySelector('[data-testid="send-button"]') ||
                  document.querySelector('button[type="submit"]');
    var container = null;
    if (sendBtn) {
        var cur = sendBtn;
        for (var lv = 0; lv < 12 && cur; lv++, cur = cur.parentElement) {
            if (cur.querySelector) {
                var hasTa = !!cur.querySelector('textarea');
                var hasCe = !!cur.querySelector('[contenteditable="true"]');
                var hasTb = !!cur.querySelector('[role="textbox"]');
                if (hasTa || hasCe || hasTb) {
                    container = cur;
                    break;
                }
            }
        }
    }
    var root = container || document.body;
    var imgs = root.querySelectorAll('img');
    var imgCount = 0;
    for (var ii = 0; ii < imgs.length; ii++) {
        var img = imgs[ii];
        var src = img.src || '';
        var box = img.getBoundingClientRect();
        var isBlob = (src.indexOf('blob:') === 0);
        var isData = (src.indexOf('data:image') === 0);
        if (isBlob || isData) {
            if (box.width > 20 && box.height > 20) {
                imgCount++;
            }
        }
    }
    if (imgCount > 0) {
        return {
            ok: true,
            count: imgCount,
            marker: 'image_inside_composer',
            container_found: !!container
        };
    }
    return {
        ok: false,
        count: 0,
        marker: 'none',
        container_found: !!container
    };
})();
'''


def get_js_click_send_button() -> str:
    return '''
        (function() {
            const btn = document.querySelector('button[aria-label*="Invia"]') ||
                        document.querySelector('button[aria-label*="Send"]') ||
                        document.querySelector('button[aria-label*="Run"]') ||
                        document.querySelector('[data-testid="send-button"]') ||
                        document.querySelector('button[type="submit"]');
            if (btn && !btn.disabled && btn.offsetParent !== null) {
                btn.click();
                return true;
            }
            return false;
        })();
    '''


def get_js_is_image_in_input() -> str:
    return '''
        (function() {
            // Cerca immagini caricate nell'input
            const imgs = document.querySelectorAll('img');
            for (const img of imgs) {
                const src = img.src || '';
                if (src.includes('blob') || src.includes('data:image')) {
                    return true;
                }
            }
            
            // Cerca indicatori di upload
            const uploading = document.querySelector('[class*="upload"], [class*="loading"]');
            return uploading !== null;
        })();
    '''


def get_js_click_new_chat() -> str:
    """Clicca 'Nuova chat' (best-effort): garantisce una conversazione pulita.

    Motivo (Stadio B, POC un-passaggio): se /app ripristina una conversazione
    precedente, vecchie immagini/JSON restano nel DOM e la risposta può
    contaminarsi (o l'estrazione leggere il primo JSON storico). Una chat
    nuova isola il contesto. Chiamante: automator, prima dell'iniezione.
    """
    return '''
        (function() {
            const candidates = Array.from(document.querySelectorAll('button, a, [role="button"]'))
                .filter(el => el.offsetParent !== null);
            const btn = candidates.find(el => {
                const label = ((el.getAttribute('aria-label') || '') + ' ' +
                               (el.textContent || '')).trim().toLowerCase();
                return /(^|\\s)(nuova chat|new chat)(\\s|$)/.test(label);
            });
            if (!btn) {
                return JSON.stringify({ found: false });
            }
            btn.click();
            return JSON.stringify({
                found: true,
                tag: btn.tagName,
                label: ((btn.getAttribute('aria-label') || btn.textContent) || '').trim().slice(0, 40)
            });
        })();
    '''


def get_js_close_menus() -> str:
    """Chiude menu/overlay aperti (es. 'Caricamento e strumenti' rimasto aperto
    dopo un tentativo di upload fallito): Escape su document, come farebbe
    l'utente. Gli overlay di Angular Material reagiscono a Escape a livello
    document."""
    return '''
        (function() {
            try {
                const ev = new KeyboardEvent('keydown', {
                    key: 'Escape', code: 'Escape', keyCode: 27, which: 27,
                    bubbles: true, cancelable: true
                });
                document.body.dispatchEvent(ev);
                document.dispatchEvent(ev);
                return JSON.stringify({ ok: true });
            } catch (e) {
                return JSON.stringify({ ok: false, reason: String(e && e.message || e) });
            }
        })();
    '''


def get_js_click_upload_tools() -> str:
    """Clicca il bottone '+'/upload del composer di Gemini in modo robusto.

    Prova (2026-12-20): l'etichetta del bottone cambia con versione E lingua
    ('Caricamento e strumenti' vecchio, 'Apre il menu di input per selezionare
    gli strumenti e i tipi di caricamento' nuovo), quindi il match esatto su
    stringa localizzata e' una bomba a orologeria.

    Strategia:
      1. Fast path: etichette note (vecchie e nuove, it/en).
      2. Scope: si risale dal composer al primo contenitore che contiene anche
         dei bottoni (la toolbar) e si cerca SOLO li': niente piu' click su
         bottoni della sidebar (bug del 2026-12-20: il selettore a sottostringa
         'upload' agganciava il menu della chat 'Analisi Blocco Upload').
      3. Punteggio per parole chiave it/en con esclusioni dure (invia, voce):
         si clicca solo il migliore sopra soglia, altrimenti found:false con il
         dump dei bottoni per la diagnostica. Mai un click incerto.

    NB: il menu che si apre rende in ritardo (Angular): il chiamante deve
    attendere ~1s PRIMA di cercare gli input file.
    """
    return '''
        (function() {
            const info = {
                found: false, clicked: false, matchedBy: null, label: null,
                score: 0, nToolbarButtons: 0, toolbarLabels: [], candidates: []
            };

            const composer = document.querySelector('textarea') ||
                             document.querySelector('[contenteditable="true"]') ||
                             document.querySelector('[role="textbox"]');
            if (!composer) {
                info.error = 'no_composer';
                return JSON.stringify(info);
            }

            const visible = el => {
                const r = el.getBoundingClientRect();
                return el.offsetParent !== null || (r.width > 0 && r.height > 0);
            };

            // Salita al contenitore del composer che contiene anche dei bottoni
            let scope = null;
            for (let lv = 0, cur = composer; lv < 8 && cur; lv++, cur = cur.parentElement) {
                if (cur.querySelector && cur.querySelector('button, [role="button"]')) {
                    scope = cur;
                    break;
                }
            }
            scope = scope || composer.parentElement || document;

            const buttons = Array.from(scope.querySelectorAll('button, [role="button"]'))
                .filter(el => visible(el) && !el.disabled);
            const labelOf = b => (b.getAttribute('aria-label') || b.textContent || '').trim();
            info.nToolbarButtons = buttons.length;
            info.toolbarLabels = buttons.map(labelOf).filter(Boolean).slice(0, 20);

            const wanted = [
                'caricamento e strumenti',
                'upload and tools',
                'upload e strumenti',
                'apre il menu di input per selezionare gli strumenti e i tipi di caricamento',
                'opens the input menu to select tools and upload types'
            ];

            // Fast path: etichetta nota
            let btn = buttons.find(b => wanted.includes(labelOf(b).toLowerCase()));

            if (!btn) {
                const STRONG = ['carica', 'upload', 'allega', 'attach', 'aggiungi',
                                'add photo', 'foto', 'photo', 'immagine', 'image',
                                'media', 'document', 'allegato', 'attachment'];
                const MEDIUM = ['menu', 'strumenti', 'tools', 'input'];
                const HARD_EXCLUDE = ['invia', 'send', 'microfono', 'microphone', 'voice',
                                      'voce', 'dettatura', 'dictation', 'stop',
                                      'condividi', 'share'];
                const NEGATIVE = ['altre opzioni', 'more options', 'opzioni', 'options',
                                  'copia', 'copy'];

                let best = null, bestScore = 0;
                for (const b of buttons) {
                    const lab = labelOf(b);
                    if (!lab) continue;
                    const low = lab.toLowerCase();
                    if (HARD_EXCLUDE.some(k => low.indexOf(k) !== -1)) continue;
                    let score = 0;
                    if (lab === '+' || low === 'più' || low === 'plus') score += 4;
                    for (const k of STRONG) if (low.indexOf(k) !== -1) score += 3;
                    for (const k of MEDIUM) if (low.indexOf(k) !== -1) score += 1;
                    for (const k of NEGATIVE) if (low.indexOf(k) !== -1) score -= 2;
                    if (score > 0) info.candidates.push({ label: lab, score: score });
                    if (score > bestScore) { bestScore = score; best = b; }
                }
                info.candidates.sort((a, b) => b.score - a.score);
                info.candidates = info.candidates.slice(0, 5);
                // Soglia 4: 'Più'/'Plus' da solo vale 4; 'Strumenti' (menu
                // generico, non upload) vale 1 e NON viene cliccato.
                if (best && bestScore >= 4) {
                    btn = best;
                    info.matchedBy = 'scored';
                    info.score = bestScore;
                }
            } else {
                info.matchedBy = 'exact_label';
            }

            if (!btn) {
                return JSON.stringify(info);
            }
            btn.click();
            info.found = true;
            info.clicked = true;
            info.label = labelOf(btn);
            return JSON.stringify(info);
        })();
    '''


def get_js_inject_image_file(b64_data: str, filename: str = 'image.jpg') -> str:
    """Inietta un file immagine nell'input[type=file] aperto dal menu upload.

    La pagina non puo' leggere path del disco locale: il file viaggia come
    base64 dentro lo script e diventa un `File` vero via DataTransfer (stessa
    via di un upload manuale: Gemini lo processa come upload regolare).
    Seleziona l'input con accept contenente 'image' (reale: accept="image/*,video/*"),
    poi un input dentro il contenitore del composer, poi qualsiasi non
    disabilitato. Dispatch di 'change' e 'input' con bubbles, come farebbe il
    browser.
    """
    escaped_name = filename.replace("\\", "\\\\").replace("'", "\\'")
    return f'''
        (function() {{
            const inputs = Array.from(document.querySelectorAll('input[type="file"]'));
            if (!inputs.length) {{
                return JSON.stringify({{ ok: false, reason: 'no_file_input' }});
            }}
            // Contenitore del composer: per non iniettare in un input di
            // un'altra funzione (import, drive, ...) quando accept e' assente.
            const composer = document.querySelector('textarea') ||
                             document.querySelector('[contenteditable="true"]') ||
                             document.querySelector('[role="textbox"]');
            let root = null;
            for (let lv = 0, cur = composer; lv < 8 && cur; lv++, cur = cur.parentElement) {{
                if (cur.querySelector && cur.querySelector('button, [role="button"]')) {{
                    root = cur;
                    break;
                }}
            }}
            const inRoot = el => !!(root && root.contains && root.contains(el));
            const input = inputs.find(el => /image/i.test(el.getAttribute('accept') || '') && !el.disabled)
                        || (root ? inputs.find(el => inRoot(el) && !el.disabled) : null)
                        || inputs.find(el => !el.disabled)
                        || inputs[0];
            if (!input) {{
                return JSON.stringify({{ ok: false, reason: 'no_usable_input' }});
            }}
            try {{
                const b64 = '{b64_data}';
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                const file = new File([bytes], '{escaped_name}', {{ type: 'image/jpeg' }});
                const dt = new DataTransfer();
                dt.items.add(file);
                input.files = dt.files;
                input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                input.dispatchEvent(new Event('input', {{ bubbles: true }}));
                return JSON.stringify({{
                    ok: true,
                    size: file.size,
                    accept: input.getAttribute('accept'),
                    inComposerRoot: root ? root.contains(input) : null,
                    nFiles: input.files.length
                }});
            }} catch (e) {{
                // Anche in caso di errore si logga QUALE input era stato
                // scelto: fondamentale per capire un prossimo cambio di Gemini.
                return JSON.stringify({{
                    ok: false,
                    reason: String(e && e.message || e),
                    selectedAccept: input.getAttribute('accept'),
                    selectedInRoot: root ? root.contains(input) : null
                }});
            }}
        }})();
    '''


def get_js_image_attachment_state() -> str:
    """Stato dell'allegato immagine con piu' segnali indipendenti.

    Sostituisce i selettori obsoleti di get_js_check_image_loaded
    ('.chat-image img', '[data-testid="image-attachment"]'): anche un upload
    RIUSCITO veniva segnalato fallito se Gemini ha cambiato il markup. Qui si
    combinano:
      (1) file realmente presenti in un input[type=file],
      (2) bottone 'Rimuovi' del chip allegato (etichette it/en),
      (3) img blob/data dentro il contenitore del composer.
    'rootImages' (qualsiasi img del composer) resta solo diagnostico per non
    rischiare falsi positivi su icone/emoji.
    """
    return '''
        (function() {
            const state = { status: 'not_found', ok: false, count: 0, signals: {} };

            const inputs = Array.from(document.querySelectorAll('input[type="file"]'));
            const nFiles = inputs.reduce((n, i) => n + ((i.files && i.files.length) || 0), 0);
            state.signals.inputFiles = nFiles;

            const removeLabels = ['remove file', 'remove attachment', 'delete file',
                                  'rimuovi file', 'rimuovi allegato', 'elimina file',
                                  'rimuovi'];
            let removeCount = 0;
            document.querySelectorAll('button[aria-label]').forEach(b => {
                const lab = (b.getAttribute('aria-label') || '').toLowerCase();
                if (!removeLabels.some(r => lab.indexOf(r) !== -1)) return;
                const r = b.getBoundingClientRect();
                if (b.offsetParent !== null || (r.width > 0 && r.height > 0)) removeCount++;
            });
            state.signals.removeButtons = removeCount;

            const composer = document.querySelector('textarea') ||
                             document.querySelector('[contenteditable="true"]') ||
                             document.querySelector('[role="textbox"]');
            // Contenitore del composer: risalita dal pulsante Invia (come
            // get_js_has_image_attachment), in fallback catena del composer.
            let root = null;
            const sendBtn = document.querySelector('button[aria-label*="Invia"]') ||
                            document.querySelector('button[aria-label*="Send"]') ||
                            document.querySelector('button[type="submit"]');
            for (let lv = 0, cur = sendBtn; lv < 12 && cur; lv++, cur = cur.parentElement) {
                if (cur.querySelector && (cur.querySelector('textarea') ||
                    cur.querySelector('[contenteditable="true"]') ||
                    cur.querySelector('[role="textbox"]'))) {
                    root = cur;
                    break;
                }
            }
            if (!root && composer) {
                root = composer.parentElement || composer;
            }
            let blobImgs = 0, rootImgs = 0;
            if (root && root.querySelectorAll) {
                root.querySelectorAll('img').forEach(img => {
                    const src = img.src || '';
                    const r = img.getBoundingClientRect();
                    if (r.width <= 20 || r.height <= 20) return;
                    rootImgs++;
                    if (src.indexOf('blob:') === 0 || src.indexOf('data:image') === 0) blobImgs++;
                });
            }
            state.signals.composerImages = blobImgs;
            state.signals.rootImages = rootImgs;

            const uploading = document.querySelector('[data-testid="uploading-image"], .uploading-image');
            state.signals.uploadingIndicator = !!uploading;

            const attached = nFiles + removeCount + blobImgs;
            if (attached > 0) {
                state.status = 'loaded';
                state.ok = true;
                state.count = attached;
            } else if (uploading) {
                state.status = 'uploading';
            }
            return JSON.stringify(state);
        })();
    '''


def get_js_file_inputs_info() -> str:
    """Diagnostica/attesa sugli input[type=file] presenti nel DOM.

    Serve a verificare che esista un input su cui iniettare il file (anche
    senza aprire il menu '+': nel log del 2026-12-20 ce n'erano 3 gia' pronti).
    """
    return '''
        (function() {
            const inputs = Array.from(document.querySelectorAll('input[type="file"]'));
            return JSON.stringify({
                count: inputs.length,
                inputs: inputs.map(i => ({
                    accept: i.getAttribute('accept'),
                    disabled: !!i.disabled,
                    files: (i.files && i.files.length) || 0
                }))
            });
        })();
    '''


def get_js_drop_image_on_composer(b64_data: str, filename: str = 'image.jpg') -> str:
    """Spedisce l'immagine al composer con eventi sintetici paste/drop.

    Ultima riserva che non dipende ne' dal bottone '+' ne' dal focus OS: molti
    editor ascoltano 'paste' (ClipboardEvent) e 'drop' (DragEvent) con dentro
    un File, esattamente come per un incollaggio/trascinamento reale. Il
    DataTransfer porta il File con se', quindi non serve la clipboard.
    """
    escaped_name = filename.replace("\\", "\\\\").replace("'", "\\'")
    return f'''
        (function() {{
            const composer = document.querySelector('textarea') ||
                             document.querySelector('[contenteditable="true"]') ||
                             document.querySelector('[role="textbox"]');
            if (!composer) {{
                return JSON.stringify({{ ok: false, reason: 'no_composer' }});
            }}
            try {{
                const b64 = '{b64_data}';
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                const file = new File([bytes], '{escaped_name}', {{ type: 'image/jpeg' }});
                const dt = new DataTransfer();
                dt.items.add(file);

                const out = {{ nFiles: dt.files.length, paste: false, drop: false }};
                try {{
                    composer.dispatchEvent(new ClipboardEvent('paste', {{
                        clipboardData: dt, bubbles: true, cancelable: true
                    }}));
                    out.paste = true;
                }} catch (e) {{
                    out.pasteError = String(e && e.message || e);
                }}
                try {{
                    const rect = composer.getBoundingClientRect();
                    composer.dispatchEvent(new DragEvent('drop', {{
                        dataTransfer: dt, bubbles: true, cancelable: true,
                        clientX: rect.left + rect.width / 2,
                        clientY: rect.top + rect.height / 2
                    }}));
                    out.drop = true;
                }} catch (e) {{
                    out.dropError = String(e && e.message || e);
                }}
                out.ok = !!(out.paste || out.drop);
                return JSON.stringify(out);
            }} catch (e) {{
                return JSON.stringify({{ ok: false, reason: String(e && e.message || e) }});
            }}
        }})();
    '''


def get_js_upload_diagnostics() -> str:
    """Dump del DOM intorno a composer/upload da loggare al fallimento totale.

    Al prossimo cambio di Gemini basta leggere questa riga di log per capire
    cosa e' cambiato (etichette bottoni, accept degli input, markup del
    composer), senza iterazioni alla cieca.
    """
    return '''
        (function() {
            const out = {
                toolbarLabels: [], fileInputs: [], nVisibleButtons: 0,
                composerTag: null, composerHtml: null, error: null
            };
            try {
                const composer = document.querySelector('textarea') ||
                                 document.querySelector('[contenteditable="true"]') ||
                                 document.querySelector('[role="textbox"]');
                if (composer) {
                    out.composerTag = composer.tagName;
                    out.composerHtml = (composer.outerHTML || '').slice(0, 400);
                    let scope = null;
                    for (let lv = 0, cur = composer; lv < 8 && cur; lv++, cur = cur.parentElement) {
                        if (cur.querySelector && cur.querySelector('button, [role="button"]')) {
                            scope = cur;
                            break;
                        }
                    }
                    scope = scope || composer.parentElement || document;
                    const btns = Array.from(scope.querySelectorAll('button, [role="button"]'))
                        .filter(el => el.offsetParent !== null || (
                            el.getBoundingClientRect().width > 0 &&
                            el.getBoundingClientRect().height > 0));
                    out.nVisibleButtons = btns.length;
                    out.toolbarLabels = btns.map(b =>
                        (b.getAttribute('aria-label') || b.textContent || '').trim()
                    ).filter(Boolean).slice(0, 20);
                }
                out.fileInputs = Array.from(document.querySelectorAll('input[type="file"]')).map(i => ({
                    accept: i.getAttribute('accept'),
                    disabled: !!i.disabled,
                    files: (i.files && i.files.length) || 0
                }));
            } catch (e) {
                out.error = String(e && e.message ? e.message : e);
            }
            return JSON.stringify(out);
        })();
    '''
