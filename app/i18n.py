"""All user-visible texts (ro = default, en). Keys: error.<CODE>, section.<kind>."""

from typing import Literal

Lang = Literal["ro", "en"]
LANGS: tuple[Lang, ...] = ("ro", "en")

MESSAGES: dict[str, dict[str, str]] = {
    "ro": {
        "error.UNAUTHORIZED": "Token API lipsă sau greșit.",
        "error.RATE_LIMITED": "Prea multe cereri. Reîncearcă peste un minut.",
        "error.VALIDATION": "Date de intrare invalide: {detail}",
        "error.JOB_NOT_FOUND": "Jobul nu există sau a expirat.",
        "error.LYRICS_NOT_FOUND": "Nu am găsit versurile acestei melodii.",
        "error.META_NOT_FOUND": "Nu am găsit albumul și coperta acestei melodii.",
        "error.PARSE_NOT_FOUND": "Nu am putut citi artistul și titlul din numele fișierului.",
        "error.AI_UNAVAILABLE": "Niciun serviciu AI nu e disponibil acum (oprit, fără cheie sau credit).",
        "error.JOB_NOT_READY": "Jobul nu este încă gata.",
        "error.INSTRUMENTAL_NOT_REQUESTED": (
            "Negativul nu a fost cerut pentru această piesă sau nu a reușit; cere-l din nou."
        ),
        "error.QUERY_INVALID": "Acceptăm doar linkuri YouTube sau text de căutare.",
        "error.DOWNLOAD_FAILED": "Descărcarea a eșuat: {reason}",
        "error.NO_AUDIO": "Nu am găsit nicio melodie pentru această căutare.",
        "error.RANGE_INVALID": "Intervalul ales nu este valid: {detail}",
        "error.TOO_LONG": "Durata depășește limita de {max} s.",
        "error.INTERRUPTED": "Jobul a fost întrerupt de o repornire. Trimite-l din nou.",
        "error.INTERNAL": "Eroare internă a serverului.",
        "section.intro": "Intro",
        "section.verse": "Strofa",
        "section.pre_chorus": "Pre-refren",
        "section.chorus": "Refren",
        "section.bridge": "Bridge",
        "section.instrumental": "Instrumental",
        "section.outro": "Outro",
    },
    "en": {
        "error.UNAUTHORIZED": "Missing or wrong API token.",
        "error.RATE_LIMITED": "Too many requests. Try again in a minute.",
        "error.VALIDATION": "Invalid input: {detail}",
        "error.JOB_NOT_FOUND": "Job not found or expired.",
        "error.LYRICS_NOT_FOUND": "Lyrics not found for this song.",
        "error.META_NOT_FOUND": "Album and cover not found for this song.",
        "error.PARSE_NOT_FOUND": "Could not read the artist and title from the file name.",
        "error.AI_UNAVAILABLE": "No AI service is available now (disabled, no key or no credit).",
        "error.JOB_NOT_READY": "Job is not ready yet.",
        "error.INSTRUMENTAL_NOT_REQUESTED": (
            "No instrumental was requested for this song, or it failed; request it again."
        ),
        "error.QUERY_INVALID": "Only YouTube links or search text are accepted.",
        "error.DOWNLOAD_FAILED": "Download failed: {reason}",
        "error.NO_AUDIO": "No song found for this search.",
        "error.RANGE_INVALID": "Invalid range: {detail}",
        "error.TOO_LONG": "Duration exceeds the {max} s limit.",
        "error.INTERRUPTED": "The job was interrupted by a restart. Submit it again.",
        "error.INTERNAL": "Internal server error.",
        "section.intro": "Intro",
        "section.verse": "Verse",
        "section.pre_chorus": "Pre-chorus",
        "section.chorus": "Chorus",
        "section.bridge": "Bridge",
        "section.instrumental": "Instrumental",
        "section.outro": "Outro",
    },
}


def pick_lang(accept_language: str | None) -> Lang:
    if not accept_language:
        return "ro"
    for part in accept_language.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LANGS:
            return code  # type: ignore[return-value]
    return "ro"


def t(key: str, lang: str, **params) -> str:
    msg = MESSAGES.get(lang, MESSAGES["ro"]).get(key)
    if msg is None:
        return key
    try:
        return msg.format(**params)
    except (KeyError, IndexError):
        return msg
