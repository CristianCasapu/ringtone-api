# Ringtone API — contractul API (v1)

Toate căile încep cu `/api/v1`. Răspunsurile sunt JSON (UTF-8), în afară de fișierele audio. Schema completă e generată automat la `/docs` (Swagger) și `/openapi.json`.

Contractul se schimbă doar **compatibil**: câmpurile noi se adaugă, iar cele existente nu se redenumesc și nu-și schimbă tipul. Clienții trebuie să ignore câmpurile pe care nu le cunosc.

## Autentificare și limite
- Fiecare cerere, în afară de `/health`, are antetul `Authorization: Bearer <API_TOKEN>`. Tokenul se setează la instalare (Cosmos sau `.env`).
- Fiecare răspuns autentificat are antetul `X-RateLimit-Remaining`. Limitele implicite pe token:
  - 300 de cereri pe minut în total (`RATE_LIMIT_PER_MIN`);
  - 20 de joburi noi pe minut (`RATE_LIMIT_JOBS_PER_MIN`).
  
  Peste limită primești `429` `RATE_LIMITED`.
- Limba mesajelor și a etichetelor de secțiune se alege cu `Accept-Language`: `ro` (implicit) sau `en`.

## Erori
Orice eroare are aceeași formă:

```json
{ "error": { "code": "TOO_LONG", "message": "Durata depășește limita de 60 s." } }
```

Aplicația decide după `code`, care e stabil. `message` e doar pentru afișat.

| Cod | HTTP | Când |
|---|---|---|
| `UNAUTHORIZED` | 401 | Tokenul lipsește sau e greșit. |
| `RATE_LIMITED` | 429 | Limita pe minut e depășită. |
| `VALIDATION` | 422 | Corpul cererii nu respectă schema (câmp lipsă, tip greșit, format necunoscut). |
| `QUERY_INVALID` | 422 | `query` e un link, dar nu de YouTube. |
| `JOB_NOT_FOUND` | 404 | Id-ul nu există sau jobul a expirat (după 24 h). |
| `JOB_NOT_READY` | 409 | Ceri audio, formă de undă sau ringtone înainte ca jobul să fie `done`, sau ștergi un job care încă rulează. |
| `RANGE_INVALID` | 422 | Ringtone: `end <= start`, `end` trece de durată, sau fade-urile sunt mai lungi decât clipul. |
| `TOO_LONG` | 422 | Ringtone peste `MAX_RINGTONE_SECONDS` (implicit 60 s), sau melodie peste `MAX_SONG_MINUTES` (implicit 15 min, apare în job), sau negativ cerut pentru o piesă peste `MAX_INSTRUMENTAL_MINUTES` (implicit 10 min). |
| `DOWNLOAD_FAILED` | 502 | yt-dlp nu a putut descărca melodia (apare în `job.error`; `details.reason` dă motivul). |
| `NO_AUDIO` | 404 | Căutarea nu a găsit nimic (apare în `job.error`). |
| `LYRICS_NOT_FOUND` | 404 | `GET /lyrics` sau `GET /lyrics/versions`: nicio sursă nu are versurile piesei. |
| `META_NOT_FOUND` | 404 | `GET /meta`: nici YouTube Music, nici iTunes nu au piesa (sau nu sigur aceeași). |
| `PARSE_NOT_FOUND` | 404 | `GET /parse`: AI-ul nu a putut citi artistul și titlul (sau a răspuns cu cuvinte care nu sunt în nume). |
| `AI_UNAVAILABLE` | 503 | `GET /parse`: niciun furnizor AI nu poate fi folosit (oprit, fără cheie, fără credit sau limitat). |
| `INSTRUMENTAL_NOT_REQUESTED` | 404 | `GET /jobs/{id}/instrumental`: negativul nu a fost cerut sau nu a reușit; îl ceri din nou cu `POST`. |
| `INTERRUPTED` | — | Serverul a repornit în timpul jobului (apare în `job.error`). Trimite din nou același `query`. |
| `INTERNAL` | 500 | Eroare neașteptată pe server. |

Erorile din timpul procesării nu vin ca răspuns HTTP. Le găsești în job: `status: "failed"`, iar `error` are `code`, `message` și `details`.

## Ciclul de viață al unui job

`queued` → `downloading` → `lyrics` → `analyzing` → `done`. Din orice stare se poate ajunge la `failed`.

`progress` merge de la 0 la 100. Un job durează de obicei 15–60 s pe o piesă de 3–5 minute. Jobul și fișierele lui se șterg după 24 h (`expires_at`).

**Polling recomandat:** după `POST`, întrebi `GET /jobs/{id}` la 1 s. Apoi crești intervalul de 1,5 ori la fiecare pas, până la cel mult 5 s. Te oprești la `done` sau `failed`.

---

## GET /api/v1/health
Public, fără token.

```json
{ "status": "ok", "version": "0.3.0", "yt_dlp_version": "2026.11.20", "audio_engine": "librosa" }
```

## POST /api/v1/jobs
Pornește un job.

```bash
curl -X POST https://ringtone.example.lan/api/v1/jobs \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"query": "Imagine Dragons Believer"}'
```

| Câmp | Tip | Note |
|---|---|---|
| `query` | string, 2–300 | Link YouTube (`youtube.com/watch?v=`, `youtu.be/`, `music.youtube.com`, `shorts/`) sau text de căutare („artist titlu”). |

- `202 Accepted` → obiectul `Job` (status `queued`), cu antetul `Location: /api/v1/jobs/{id}`.
- `200 OK` → un link spre un video deja procesat (job `done`, încă valabil) întoarce jobul existent. Nu se descarcă din nou.

## GET /api/v1/jobs/{job_id}
Starea și rezultatul. Exemplu real de job terminat (`Accept-Language: ro`), scurtat: versurile sunt înlocuite cu text neutru.

```json
{
  "id": "4f7cc8187619",
  "status": "done",
  "progress": 100,
  "query": "Imagine Dragons Believer",
  "created_at": "2026-12-05T09:52:38.679722Z",
  "expires_at": "2026-12-06T09:52:38.679722Z",
  "error": null,
  "meta": {
    "title": "Imagine Dragons - Believer (Official Music Video)",
    "artist": null,
    "track": null,
    "duration": 216.545,
    "video_id": "7wtfhZwyrcc",
    "source_url": "https://www.youtube.com/watch?v=7wtfhZwyrcc",
    "thumbnail": "https://i.ytimg.com/vi_webp/7wtfhZwyrcc/maxresdefault.webp"
  },
  "lyrics": {
    "source": "lrclib",
    "synced": true,
    "lines": [
      { "start": 7.8, "end": 9.07, "text": "<versul 1>" },
      { "start": 9.07, "end": 11.92, "text": "<versul 2>" }
    ]
  },
  "sections": [
    { "id": "s1", "kind": "intro",  "index": 1, "label": "Intro",    "start": 0.0,   "end": 7.8,   "source": "lyrics", "confidence": 0.9,  "line_ids": [] },
    { "id": "s2", "kind": "verse",  "index": 1, "label": "Strofa 1", "start": 7.8,   "end": 54.7,  "source": "both",   "confidence": 0.8,  "line_ids": [0, 1, 2] },
    { "id": "s3", "kind": "chorus", "index": 1, "label": "Refren",   "start": 54.7,  "end": 84.1,  "source": "both",   "confidence": 0.95, "line_ids": [19, 20, 21] },
    { "id": "s4", "kind": "verse",  "index": 2, "label": "Strofa 2", "start": 84.1,  "end": 116.1, "source": "both",   "confidence": 0.8,  "line_ids": [33, 34, 35] }
  ],
  "links": {
    "self": "/api/v1/jobs/4f7cc8187619",
    "audio": "/api/v1/jobs/4f7cc8187619/audio",
    "waveform": "/api/v1/jobs/4f7cc8187619/waveform",
    "ringtone": "/api/v1/jobs/4f7cc8187619/ringtone"
  }
}
```

**Câmpurile jobului:**
- `meta.duration` e durata reală a fișierului, în secunde. `artist` și `track` vin doar pentru piesele recunoscute de YouTube Music; altfel afișezi `title`.
- `lyrics.source`: `ytmusic` (doar la joburi: versurile din YouTube Music, cu timpi când există, altfel text cu `synced: false`), `lrclib` (versuri sincronizate), `versuri_org`, `versmuzica` sau `versuri_ro` (versuri românești, text fără timpi: `synced: false`, `lines: []`), `youtube_subs` (subtitrări YouTube) sau `none` (fără versuri; `synced: false`, `lines: []`).
- `lyrics.text`: tot textul, câte un vers pe linie, cu o linie goală între strofe. Lipsește doar la `none`.
- `lyrics.url`: pagina de unde vine textul, la sursele fără timpi.
- **Diacriticele** se corectează în `text` și în `lines[].text`, la toate sursele:
  - caracterele stricate de codare sunt reparate (`Ã®` → `î`);
  - formele cu sedilă devin forme cu virgulă (s și t cu sedilă devin ș și ț, iar a cu tildă devine ă);
  - diacriticele lipsă se adaugă din dicționar, doar pentru cuvintele fără ambiguitate („esti” → „ești”, dar „fata” rămâne „fata”) și doar în textele românești fără diacritice.
- `lyrics.diacritics_restored`: `true` când s-au adăugat diacritice.
- `lyrics.lines[]`: fiecare rând are `start`, `end` (secunde) și `text`, sortate după `start`.

**Câmpurile secțiunilor (`sections[]`):** secțiunile sunt sortate, nu se suprapun și acoperă exact intervalul `[0, meta.duration]`.
- `kind` e unul dintre `intro`, `verse`, `pre_chorus`, `chorus`, `bridge`, `instrumental`, `outro`.
- `index`: a câta apariție de acel tip (Strofa 1, 2…).
- `label`: textul gata de afișat, în limba din `Accept-Language`.
- `source`:
  - `lyrics`: secțiunea vine din versuri;
  - `audio`: vine doar din analiza audio (piese fără versuri);
  - `both`: versurile și granițele audio sunt de acord.
- `confidence`, între 0 și 1:
  - `both` are de obicei 0,8–1;
  - doar din versuri, 0,6–0,9;
  - doar din audio, 0,4–0,5. Prezint-o ca „aproximativ”.
- `line_ids`: indicii din `lyrics.lines` care cad în secțiune.

## GET /api/v1/lyrics
Versurile unei melodii pe care clientul o are deja (de exemplu un fișier de pe telefon). Nu descarcă nimic și răspunde direct, fără job, de obicei în 1–5 s.

```bash
curl -G https://ringtone.example.lan/api/v1/lyrics -H "Authorization: Bearer $TOKEN" \
  --data-urlencode "artist=Smiley" --data-urlencode "title=Melancolie" --data-urlencode "duration=214"
```

| Parametru | Tip | Note |
|---|---|---|
| `title` | string, 1–200 | obligatoriu |
| `artist` | string, ≤ 200 | opțional, dar crește mult șansa de potrivire |
| `duration` | number, 0–3600 | opțional, în secunde; la LRCLIB alege varianta cu durata potrivită (±2 s) |

Sursele se încearcă în ordine:
1. **LRCLIB**, cu versuri sincronizate (`synced: true`, `lines` cu timpi);
2. **versuri.org**;
3. **versmuzica.com**;
4. **versuri.ro**, doar când `artist` e dat (căutarea merge prin pagina artistului).

Ultimele trei au versuri românești ca text simplu: `synced: false`, `lines: []`, `text` și `url`. Un rezultat se acceptă doar dacă artistul și titlul se potrivesc (fără diacritice, prag 0,8). Altfel răspunsul e `404` `LYRICS_NOT_FOUND`, ca să nu primești versurile altei piese.

```json
{ "source": "versuri_org", "synced": false, "lines": [],
  "text": "<versul 1>\n<versul 2>\n\n<versul 3>", "url": "https://versuri.org/..." }
```

## GET /api/v1/lyrics/versions
Toate variantele de versuri găsite pentru un **titlu**. Un negativ e cântat des de altcineva decât artistul originalului, așa că se caută după titlu, iar `artist` (opțional) doar pune primele variantele acelui artist. Clientul le arată cu `preview` și o salvează pe cea aleasă (`lyrics` vine întreg, fără altă cerere).

Parametri: `title` (obligatoriu, ≤ 200), `artist` (opțional, ≤ 200), `duration` (opțional, secunde, ≤ 3600; la egalitate urcă variantele cu durata potrivită ±3 s).

Surse, căutate în paralel: LRCLIB (sincronizate sau text simplu), versuri.org, versmuzica.com și, când e dat `artist`, versuri.ro. Cel mult 4 variante pe sursă și 12 în total; textele identice apar o singură dată. Ordinea: întâi artistul cerut, apoi cele sincronizate, apoi cele cu durata potrivită. Fără nicio variantă: `404` `LYRICS_NOT_FOUND`.

```json
[{"id": "1", "artist": "Cargo", "title": "Daca ploaia s-ar opri", "same_artist": true,
  "preview": "<versul 1>\n<versul 2>\n<versul 3>\n<versul 4>",
  "lyrics": {"source": "lrclib", "synced": true, "lines": [{"start": 12.3, "end": 15.0, "text": "<versul 1>"}],
             "text": "<versul 1>\n...", "url": null, "diacritics_restored": false}}]
```

## GET /api/v1/meta
Albumul, anul și coperta pentru o piesă pe care clientul o are deja (fără descărcare). E pentru fișierele fără tag-uri.

Parametri: `title` (obligatoriu, ≤ 200), `artist` (opțional, ≤ 200), `duration` (secunde, opțional, ≤ 3600).

Sursele, în ordine: YouTube Music (`ytmusicapi`), apoi iTunes Search API. Niciuna nu cere cont sau cheie. Un rezultat se acceptă doar dacă titlul se potrivește și, când sunt date, artistul (fără diacritice, prag 0,8) și durata (±15 s). Dintre potriviri se alege cea cu durata cea mai apropiată. Altfel răspunsul e `404` `META_NOT_FOUND`, ca să nu primești coperta altei piese.

Răspuns `200`:
```json
{"title": "Ochii tăi", "artist": "Holograf", "album": "Undeva departe", "year": null,
 "cover_url": "https://lh3.googleusercontent.com/...=w544-h544-l90-rj", "source": "ytmusic"}
```
- `source`: `ytmusic` sau `itunes`.
- `cover_url`: imagine pătrată publică (544 px sau 600 px), descărcată direct de client; poate lipsi (`null`).
- `year`, `album`: pot lipsi (`null`).

## GET /api/v1/parse
Artistul și titlul din numele unui fișier, citite de un model AI. E pentru numele pe care regulile aplicației nu le pot despărți (fără „ - ”, cu artistul lipit de titlu, inversate). Se trimite la furnizor **doar numele**.

Parametru: `name` (obligatoriu, 1–300), numele fișierului cu sau fără extensie.

Furnizorii se încearcă în ordinea `LLM_PROVIDER_ORDER` (implicit `deepseek,openrouter,opencode`). Unul e folosit doar dacă e pornit (`*_ENABLED`), are cheia de care are nevoie (`DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`; OpenCode merge și fără) și are credit: la DeepSeek se verifică `/user/balance`, iar un răspuns `402` (fără credit) sau `429` (limită) pune furnizorul deoparte o vreme (`Retry-After`, altfel 60 s; la `402` o oră). La OpenRouter și OpenCode se folosesc **doar modele gratuite** (`:free`, `-free`, `big-pickle`). Răspunsul e acceptat doar dacă artistul și titlul sunt luate din cuvintele numelui (modelul nu are voie să inventeze). Răspunsurile se țin în memorie.

```json
{"artist": "Constantin Enceanu", "title": "Hora ca la Romanati", "source": "ai", "provider": "deepseek", "model": "deepseek-flash"}
```
`artist` poate fi `null`. Fără niciun furnizor disponibil: `503` `AI_UNAVAILABLE`; fără un răspuns bun: `404` `PARSE_NOT_FOUND`.

## GET /api/v1/ai/status
Diagnostic: furnizorii AI în ordinea în care s-ar încerca, fiecare cu `enabled`, `has_key` (fără cheia însăși), `models`, `usable` și `reason` (`disabled`, `no API key`, `no models`, `paused`, `no credit`).

## GET /api/v1/jobs/{job_id}/audio
Melodia întreagă, `audio/mp4` (AAC). Suportă `Range` (`206 Partial Content`), deci ExoPlayer/MediaPlayer pot derula direct. Dacă jobul nu e `done` → `409` `JOB_NOT_READY`.

## GET /api/v1/jobs/{job_id}/waveform
```json
{ "per_second": 100, "peaks": [0, 3, 17, 120, 255, ...] }
```
`peaks[i]` (0–255) e amplitudinea maximă în fereastra `[i/100, (i+1)/100)` secunde. Răspunsul are `Cache-Control: private, max-age=86400`.

## POST /api/v1/jobs/{job_id}/ringtone
Taie și întoarce fișierul de ringtone.

```bash
curl -X POST .../api/v1/jobs/4f7cc8187619/ringtone \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"start": 54.7, "end": 84.1, "fade_in": 0.5, "fade_out": 1.5, "format": "m4a"}' \
  -o ringtone.m4a
```

| Câmp | Tip | Implicit | Note |
|---|---|---|---|
| `start` | number ≥ 0 | — | secunde |
| `end` | number > `start` | — | cel mult `meta.duration`; `end - start` ≤ `MAX_RINGTONE_SECONDS` (implicit 60) |
| `fade_in` | 0–5 | 0.5 | secunde |
| `fade_out` | 0–5 | 1.0 | secunde; `fade_in + fade_out ≤ end - start` |
| `format` | `m4a` \| `mp3` \| `ogg` | `m4a` | AAC 192k / MP3 192k / Vorbis q5, 44,1 kHz |
| `normalize` | bool | `true` | normalizare de volum (EBU R128, −14 LUFS) |

Răspunsul `200` are `Content-Type` `audio/mp4`, `audio/mpeg` sau `audio/ogg` și `Content-Disposition: attachment; filename*=UTF-8''Artist%20-%20Titlu%20(ringtone).m4a`. Aceeași cerere repetată întoarce fișierul din cache, fără să-l mai taie o dată.

## POST /api/v1/jobs/{job_id}/instrumental
Pornește **negativul**: piesa fără voce, separată cu Demucs (`htdemucs`, două canale: voce și restul). Jobul trebuie să fie `done`, altfel răspunsul e `409` `JOB_NOT_READY`.

- **Răspunsul:**
  - `202` cu jobul, unde `instrumental.status` este `queued`;
  - dacă negativul e deja cerut sau gata, `200` cu jobul neschimbat, fără o a doua separare;
  - după un eșec, cererea pornește din nou separarea.
- **Limite:**
  - piesele mai lungi de `MAX_INSTRUMENTAL_MINUTES` (implicit 10) dau `422` `TOO_LONG`;
  - se face o singură separare odată, iar celelalte așteaptă la rând;
  - cererea se numără la limita de joburi pe minut.
- **Durata:** separarea rulează pe procesor și durează cam cât piesa (circa 3 minute pentru 4 minute de muzică pe 12 nuclee).
- **Progresul** se urmărește în `GET /api/v1/jobs/{job_id}`, câmpul `instrumental`:

```json
"instrumental": { "status": "separating", "progress": 40, "error": null }
```

`instrumental.status` poate fi `queued`, `separating`, `done` sau `failed`. Când e `failed`, `instrumental.error` are forma erorilor de mai sus. Piesa însăși rămâne `done` și utilizabilă. La gata, `links.instrumental` apare în job. La repornirea serverului, o separare în curs devine `failed` cu `INTERRUPTED`.

## GET /api/v1/jobs/{job_id}/instrumental
Negativul, `audio/mpeg` (MP3), cu `Content-Disposition: attachment; filename*=UTF-8''Artist%20-%20Titlu%20(negativ).mp3`. Suportă `Range`. Rata e aleasă după sursă, între 128 și 320 kbps (cea mai mică rată MP3 standard de cel puțin 1,25 × rata sursei; necunoscută: 192). Tăria sunetului se măsoară (EBU R128) și se corectează la -14 LUFS / -1,5 dBTP doar dacă vârfurile trec de -1 dBTP sau tăria e sub -20 ori peste -9 LUFS. Negativele făcute înainte de 2026-12-06 rămân `audio/mp4` (`.m4a`) până expiră jobul.

- Separarea încă rulează → `409` `JOB_NOT_READY`.
- Negativul nu a fost cerut sau a eșuat → `404` `INSTRUMENTAL_NOT_REQUESTED`.

## DELETE /api/v1/jobs/{job_id}
Șterge jobul și fișierele lui → `204`. Dacă jobul încă rulează → `409` `JOB_NOT_READY`.

---

## Instalare (pe scurt)
- **Cosmos:** instalezi din `cosmos/cosmos-compose.json` (marketplace custom sau import). Formularul cere tokenul și portul (implicit 8790).
- **Docker Compose:** copiezi `.env.example` în `.env`, setezi `API_TOKEN` (`openssl rand -hex 24`) și rulezi `docker compose up -d`.
- Imaginea e `ghcr.io/cristiancasapu/ringtone-api:latest` (amd64/arm64) și se reconstruiește săptămânal cu yt-dlp la zi.
