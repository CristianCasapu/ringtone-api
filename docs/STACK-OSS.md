# Stack și licențe — Ringtone API

În imagine intră doar licențe permisive (MIT, BSD, Apache-2.0, ISC, MPL-2.0, Unlicense, LGPL legate dinamic). Excepțiile sunt trecute mai jos. Inventarul a fost verificat pe 2026-12-05, din metadatele pachetelor din imagine.

| Componentă | Versiune (lock) | Licență | Rol |
|---|---|---|---|
| Python | 3.13 (python:3.13-slim) | PSF-2.0 | runtime |
| FastAPI / Starlette | 0.165 / 1.10 | MIT / BSD-3-Clause | API HTTP |
| uvicorn (+ uvloop, httptools, watchfiles, websockets) | 0.55 | BSD-3-Clause / MIT | server ASGI |
| pydantic / pydantic-settings | 2.14 / 2.16 | MIT | modele, configurare |
| httpx | 0.29 | BSD-3-Clause | client LRCLIB |
| yt-dlp | 2026.11 | Unlicense | descărcare audio și subtitrări |
| ytmusicapi | 1.12 | MIT | versurile, albumul și coperta din YouTube Music, fără cont |
| iTunes Search API | — | serviciu public Apple, fără cheie | albumul și coperta la `GET /meta`, rezervă după YouTube Music |
| yt-dlp-ejs | 0.8 | Unlicense AND MIT AND ISC | provocările JS ale YouTube |
| deno | 2.9.8 | MIT | runtime JS cerut de yt-dlp-ejs |
| librosa | 1.0 | ISC | analiza structurii audio |
| demucs (model `htdemucs`) | 4.0.1 | MIT | negativul: separarea vocii |
| torch / torchaudio (CPU) | 2.8.0+cpu | BSD-3-Clause / BSD-2-Clause | rețeaua neuronală Demucs |
| numpy / scipy / scikit-learn | 2.5 / 1.18 / 1.9 | BSD-3-Clause | calcul numeric, clustering |
| numba / llvmlite | 0.68 / 0.50 | BSD-2-Clause, Apache-2.0 WITH LLVM-exception | dependențe librosa |
| soundfile | 0.14 | BSD-3-Clause | citire audio (librosa) |
| soxr | 1.2 | LGPL-2.1-or-later | resampling (librosa), legat dinamic |
| threadpoolctl, joblib, pooch, lazy-loader, decorator, msgpack, platformdirs | — | BSD / Apache-2.0 / MIT | dependențe indirecte |
| certifi | 2026.11 | MPL-2.0 | certificate CA |
| ffmpeg (Debian 13) | 7.1.5 | **GPL-2.0-or-later** (build cu `--enable-gpl`) | conversie și tăiere audio, rulat ca proces separat |

**Servicii externe folosite la rulare:** YouTube (prin yt-dlp) și LRCLIB (`lrclib.net`, API gratuit, fără cheie).

## Excepții
| Componentă | Licență | De ce | Decizia |
|---|---|---|---|
| ffmpeg (pachetul Debian) | GPL-2.0-or-later | Program separat, nemodificat, apelat ca proces (agregare, nu legare). Sursa e disponibilă din Debian. Alternativa e un build LGPL static. | aprobată de proprietar, 2026-12-05 (D-0008) |


## Date incluse
| Ce | Licență | Cum îl folosim | Stare |
|---|---|---|---|
| `app/data/ro_words.tsv`, derivat din FrequencyWords (Hermit Dave, OpenSubtitles 2018, `ro_full.txt`) | CC-BY-SA-4.0 | Fișier de date separat, pentru restaurarea diacriticelor; licența și atribuirea sunt în `app/data/README.md`. Fișierul derivat păstrează CC-BY-SA; codul rămâne MIT. | adăugat 2026-12-06 |

## Excluse
- `mutagen` (GPL-2.0-or-later), adus de `yt-dlp[default]`: eliminat; dependențele yt-dlp sunt declarate explicit, fără extra `default`.
- `allin1` / NATTEN: nu se instalează pe Python 3.13 (D-0006).
