# 🌐 KomicTranslate3 Web — guida server (Hetzner) / server guide

> ⚠️ **MVP**: traduzione automatica via API, con output in ZIP. Le funzioni manuali
> (penna, SVG, caselle di testo) e il motore "Gemini browser" restano disponibili
> solo nella app desktop: l'automazione DOM non funziona su un server headless.

---

## 🇮🇹 Installazione su Hetzner (Ubuntu 24.04)

```bash
# 1. DNS: punta kt3.tuodominio.com all'IP del server
# 2. Copia il repo sul server
git clone https://github.com/giuanpadan74/KomicTranslate3.git /opt/kt3
cd /opt/kt3

# 3. Configura environment
cat > .env <<'EOF'
KT3_WEB_TOKEN=scegli-una-password-lunga
KT3_TRANSLATOR=gemini
GEMINI_API_KEY=la-tua-chiave
EOF

# 4. Dominio reale nel Caddyfile
sed -i 's/kt3.example.com/kt3.tuodominio.com/' Caddyfile

# 5. Avvio
docker compose up -d --build
docker compose logs -f kt3
```

Apri `https://kt3.tuodominio.com` su PC, Android o iOS. Dal browser:
**Condividi → Aggiungi a schermata Home** per usarlo come PWA.

### Variabili

| Variabile | Significato |
|---|---|
| `KT3_WEB_TOKEN` | Password richiesta come `X-API-Key` (l'UI la chiede e la salva nel browser) |
| `KT3_TRANSLATOR` | `gemini`, `gpt` o `claude` |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | Chiave del motore scelto |
| `KT3_MAX_FILES` | Numero massimo di file per job (default 200) |
| `KT3_WEB_DATA` | Cartella dati persistente (default `/tmp/komictranslate-web`) |

### Sicurezza
* Non esporre mai il server senza `KT3_WEB_TOKEN` e HTTPS.
* Per accesso solo privato, rimuovi il servizio `caddy` e usa `ssh -L 8000:localhost:8000`.

---

## 🇬🇧 Hetzner setup (Ubuntu 24.04)

```bash
# 1. Point kt3.yourdomain.com to the server IP
git clone https://github.com/giuanpadan74/KomicTranslate3.git /opt/kt3
cd /opt/kt3
cat > .env <<'EOF'
KT3_WEB_TOKEN=choose-a-long-password
KT3_TRANSLATOR=gemini
GEMINI_API_KEY=your-key
EOF
sed -i 's/kt3.example.com/kt3.yourdomain.com/' Caddyfile
docker compose up -d --build
```

Then open `https://kt3.yourdomain.com` on any device and use **Add to Home Screen**
to install it as a PWA.

The API is authenticated with `X-API-Key` (token also accepted as `?token=` for downloads).
Endpoints: `GET /api/health`, `POST /api/jobs`, `GET /api/jobs/{id}`,
`GET /api/jobs/{id}/result`.

---

## 🔧 Local development

```bash
pip install -r requirements.txt -r webapp/requirements.txt
QT_QPA_PLATFORM=offscreen uvicorn webapp.app:app --reload --port 8000
```
