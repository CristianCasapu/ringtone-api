"""Romanian lyrics from WordPress sites, through their public REST search."""

import logging
import re
from html.parser import HTMLParser

import httpx

from app.models import Lyrics
from app.pipeline.match import title_matches

log = logging.getLogger(__name__)
TIMEOUT = 8.0
BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
RO_SOURCES = [("versuri_org", "https://versuri.org"), ("versmuzica", "https://versmuzica.com")]

_SKIP_TAGS = {"script", "style", "iframe", "noscript", "h1", "h2", "h3", "h4", "h5", "h6", "fb:like"}
_VOID = {"br", "img", "hr", "input", "meta", "link"}
_SKIP_CLASS = re.compile(r"\b(post_st|innerads|adsdiv|fcbkbttn_\w+|fb-share-button|perfmatters\S*)\b")
_TITLE_LINE = re.compile(r"^.{0,120}\b(versuri|lyrics)\s*$", re.I)
_FOOTER_LINE = re.compile(r"^(face parte din album|melodie lansat|lansat[aă]? [iî]n anul)", re.I)
_CREDIT_LINE = re.compile(
    r"^((scris|compus|produs)[aă]? de|versuri|text|muzic[aă]|compozitor|produc[aă]tor|mix|master|video|regie)"
    r"\s*:",
    re.I,
)


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0  # depth inside an ignored element

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            if tag == "br" and not self.skip:
                self.out.append("\n")
            return
        if self.skip or tag in _SKIP_TAGS or _SKIP_CLASS.search(dict(attrs).get("class") or ""):
            self.skip += 1
            return
        if tag in ("p", "div"):
            self.out.append("\n\n")

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if self.skip:
            self.skip -= 1
        elif tag in ("p", "div"):
            self.out.append("\n\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data.replace("\n", " "))


def wp_html_to_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    lines = [" ".join(line.split()) for line in "".join(p.out).split("\n")]
    lines = [
        line
        for line in lines
        if not (line and (_TITLE_LINE.match(line) or _CREDIT_LINE.match(line) or _FOOTER_LINE.match(line)))
    ]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return text.strip("\n")


async def search_wp(
    client: httpx.AsyncClient, base_url: str, source: str, artist: str | None, title: str
) -> Lyrics | None:
    queries = [f"{artist} {title}", title] if artist else [title]
    try:
        for q in queries:
            r = await client.get(
                f"{base_url}/wp-json/wp/v2/posts",
                params={"search": q, "per_page": 20, "_fields": "title,link,content"},
                headers={"User-Agent": BROWSER_UA},
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                return None
            for post in r.json():
                if title_matches(artist, title, post["title"]["rendered"]):
                    text = wp_html_to_text(post["content"]["rendered"])
                    if text:
                        return Lyrics(source=source, synced=False, lines=[], text=text, url=post.get("link"))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        log.warning("%s lookup failed: %s", source, e)
    return None
