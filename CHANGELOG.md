# Changelog — Ringtone API

Formatul: [Keep a Changelog](https://keepachangelog.com/ro/1.1.0/). Versiunile urmează SemVer. Contractul API se schimbă doar compatibil.

## [Nepublicat]

## [0.6.1] — 2026-12-06
### Reparat
- `GET /api/v1/parse`: când furnizorul AI atinsese limita de cereri sau nu răspundea, numele fișierului era ținut minte ca necitit până la repornire. Acum se ține minte doar un răspuns real al modelului.

## [0.6.0] — 2026-12-06
### Adăugat
- `GET /api/v1/meta`: albumul, anul și coperta unei piese fără tag-uri, din YouTube Music sau iTunes, doar când e sigur aceeași piesă (artist, titlu, durată ±15 s).
- `GET /api/v1/parse`: artistul și titlul din numele unui fișier, citite de un model AI. Furnizorii se încearcă în ordinea DeepSeek, OpenRouter, OpenCode, fiecare doar dacă e pornit, are cheie și credit. La OpenRouter și OpenCode se folosesc doar modele gratuite. Se trimite doar numele, iar răspunsul trebuie să folosească cuvintele lui.
- `GET /api/v1/ai/status`: care furnizor AI e gata de folosit și, dacă nu e, de ce. Cheile nu apar niciodată.
- `GET /api/v1/lyrics/versions`: toate variantele de versuri găsite după titlu, cu primele 4 versuri și textul întreg. Variantele artistului cerut apar primele.
- Logging pe durata probelor (`LOG_LEVEL`, implicit `INFO`): o linie pentru fiecare cerere, plus ce au căutat versurile, metadatele și joburile și de unde a venit răspunsul.
- Erori noi: `PARSE_NOT_FOUND` și `AI_UNAVAILABLE`.

### Schimbat
- Negativul se descarcă acum ca **MP3** (`audio/mpeg`). Bitrate-ul e ales după sursă, între 128 și 320 kbps. Volumul se corectează doar când e nevoie. Negativele M4A făcute înainte se pot descărca în continuare până expiră jobul.

## [0.5.0] — 2026-12-06
### Adăugat
- Joburile iau versurile întâi din YouTube Music (`lyrics.source: "ytmusic"`), prin `ytmusicapi` (MIT, fără cont).
  - Ordinea: YouTube Music cu timpi, LRCLIB sincronizat, YouTube Music fără timpi, apoi sursele de până acum.
  - Se poate opri cu `YTMUSIC_LYRICS=false`.

## [0.4.0] — 2026-12-06
### Adăugat
- Negativul (piesa fără voce): `POST /api/v1/jobs/{id}/instrumental` pornește separarea cu Demucs (`htdemucs`, CPU), iar `GET /api/v1/jobs/{id}/instrumental` dă fișierul `(negativ).m4a`. Progresul e în câmpul nou `instrumental` al jobului. Se face o separare odată, cu limita `MAX_INSTRUMENTAL_MINUTES` (implicit 10).
- Eroare nouă: `INSTRUMENTAL_NOT_REQUESTED`.

## [0.3.0] — 2026-12-06
### Adăugat
- Versurile vin cu diacritice românești corecte: caracterele stricate de codare se repară, formele cu sedilă devin forme cu virgulă, iar diacriticele lipsă se adaugă din dicționar, doar fără ambiguitate și doar la textele românești. Câmp nou: `lyrics.diacritics_restored`.
- Date: `app/data/ro_words.tsv` (CC-BY-SA-4.0, derivat din FrequencyWords/OpenSubtitles).

## [0.2.0] — 2026-12-06
### Adăugat
- `GET /api/v1/lyrics?artist=&title=&duration=`: versurile unei melodii pe care clientul o are deja, fără descărcare. Eroare nouă: `LYRICS_NOT_FOUND`.
- Versuri românești din versuri.org, versmuzica.com și versuri.ro (text fără timpi), încercate după LRCLIB, atât la `/lyrics`, cât și la joburi.
- Câmpuri noi în `lyrics`: `text` (tot textul, un vers pe linie) și `url` (pagina sursă). Surse noi: `versuri_org`, `versmuzica`, `versuri_ro`.
- Adresa `/` duce acum la documentația `/docs`, în loc de 404.

## [0.1.0] — 2026-12-05
### Adăugat
- API v1 (FastAPI), protejat cu token: joburi (`POST/GET/DELETE /api/v1/jobs`), audio cu `Range`, formă de undă, tăiere de ringtone (m4a/mp3/ogg, fade, normalizare).
- Descărcare audio cu yt-dlp, din link YouTube sau text de căutare.
- Versuri sincronizate din LRCLIB (verificate după durată), cu rezervă pe subtitrările YouTube (json3/VTT).
- Secțiuni de melodie: intro, strofă, pre-refren, refren, bridge, instrumental, outro. Vin din repetiția versurilor și din structura audio (librosa); fiecare are sursa și încrederea ei.
- Mesaje și etichete în română și engleză (`Accept-Language`).
- Imagine Docker (amd64/arm64) pe GHCR, reconstruită săptămânal cu yt-dlp la zi; manifest pentru Cosmos Cloud.
- Documentație: `docs/API.md` și `docs/ANDROID.md` (Kotlin).
