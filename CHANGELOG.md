# Changelog — Ringtone API

Formatul: [Keep a Changelog](https://keepachangelog.com/ro/1.1.0/). Versiunile urmează SemVer. Contractul API se schimbă doar compatibil.

## [Nepublicat]
### Adăugat
- `GET /api/v1/meta`: albumul, anul și coperta unei piese fără tag-uri, din YouTube Music sau iTunes, doar când e sigur aceeași piesă (artist, titlu, durată ±15 s).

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
