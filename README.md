# Ringtone API

Serviciu self-hosted (Docker / Cosmos Cloud) care, pornind de la un link YouTube sau de la „artist titlu”:

1. descarcă melodia (doar audio, cu [yt-dlp](https://github.com/yt-dlp/yt-dlp));
2. găsește versurile sincronizate ([LRCLIB](https://lrclib.net) sau subtitrările YouTube);
3. împarte melodia pe **secțiuni**: intro, strofe, refren, bridge, outro. Secțiunile vin din repetiția versurilor și din structura audio;
4. întoarce forma de undă și audio-ul pentru previzualizare;
5. **taie ringtone-ul** ales (m4a/mp3/ogg), cu fade și normalizare.

E backend-ul unei aplicații Android de creat ringtone-uri. Vezi [`docs/API.md`](docs/API.md) (contractul) și [`docs/ANDROID.md`](docs/ANDROID.md) (ghid Kotlin).

## Instalare

### Cosmos Cloud
Importă [`cosmos/cosmos-compose.json`](cosmos/cosmos-compose.json) ca aplicație (ServApp → Import compose / marketplace custom) și completează formularul:
- tokenul API, de cel puțin 24 de caractere, generat cu `openssl rand -hex 24`;
- portul (implicit 8790).

Ruta HTTPS din Cosmos e opțională; o folosești pentru acces din afara rețelei locale.

### Docker Compose
```bash
cp .env.example .env && chmod 600 .env   # set API_TOKEN
docker compose up -d
curl http://localhost:8790/api/v1/health
```

## Configurare (variabile de mediu)
| Variabilă | Implicit | |
|---|---|---|
| `API_TOKEN` | — | **obligatoriu**, cel puțin 24 de caractere; fără el containerul nu pornește |
| `APP_PORT` | 8790 | portul din container |
| `MAX_JOBS` | 2 | joburi procesate în paralel |
| `ANALYSIS_THREADS` | 12 | fire pentru analiza audio (împărțite între joburi) |
| `JOB_TTL_HOURS` | 24 | după cât timp se șterg joburile |
| `MAX_STORAGE_GB` | 20 | plafonul de spațiu pentru `/data` |
| `MAX_RINGTONE_SECONDS` | 60 | durata maximă a unui ringtone |
| `MAX_SONG_MINUTES` | 15 | durata maximă a unei melodii |
| `RATE_LIMIT_JOBS_PER_MIN` / `RATE_LIMIT_PER_MIN` | 20 / 300 | limitele pe token |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` sau `ERROR`; la `DEBUG` apar și sursele încercate și cererile ieșite |
| `LLM_PROVIDER_ORDER` | `deepseek,openrouter,opencode` | ordinea furnizorilor AI pentru `GET /parse` |
| `DEEPSEEK_ENABLED` / `DEEPSEEK_API_KEY` | `true` / — | DeepSeek (plătit, cu credit verificat); fără cheie e sărit |
| `DEEPSEEK_MODELS` | `deepseek-flash` | modelele, în ordine, separate prin virgulă |
| `OPENROUTER_ENABLED` / `OPENROUTER_API_KEY` | `true` / — | OpenRouter, doar modele gratuite (`:free`); fără cheie e sărit |
| `OPENROUTER_MODELS` | `google/gemma-4-26b-a4b-it:free,dots-studio/dots-3-note-preview:free` | |
| `OPENCODE_ENABLED` / `OPENCODE_API_KEY` | `true` / — | OpenCode Zen, doar modele gratuite (`-free`, `big-pickle`); merge și fără cheie |
| `OPENCODE_MODELS` | `deepseek-v4.1-flash-free,glm-5.3-flash-free` | |
| `LLM_TIMEOUT_S` | 20 | cât se așteaptă un răspuns AI |

## Dezvoltare
Testele rulează într-un container care are ffmpeg:
```bash
bash tools/dev.sh pytest -q        # unit + contract
bash tools/check.sh                # poarta completă: lint, teste, build imagine, smoke test
bash tools/dev.sh pytest -m live   # manual: atinge YouTube și LRCLIB
```

## Notă legală
Serviciul e pentru **uz personal**, pe instanța ta, protejată cu token. Descărcarea de conținut de pe YouTube poate încălca Termenii YouTube, iar melodiile și versurile sunt protejate de drepturi de autor. Tu răspunzi de ce descarci și de cum folosești fișierele. Proiectul nu găzduiește și nu distribuie conținut.

## Licență
[MIT](LICENSE). Componentele terțe și licențele lor sunt în [`docs/STACK-OSS.md`](docs/STACK-OSS.md).
