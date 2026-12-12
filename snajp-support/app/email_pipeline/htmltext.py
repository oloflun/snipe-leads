"""Texten ur ett mejl som bara har en HTML-del.

Outlook i mobilen, ärendesystem och en del webbmejl skickar svar utan
textdel. Inläsningen (connectors/imap.py) tog då HTML-koden som den stod, och
konversationen visade taggar och stilar i stället för svaret (Snajp
2026-12-11: ett svar från Outlook i mobilen). Den här modulen läser ut texten
så som mottagaren ser den: stycken och radbrytningar kvar, ingenting annat.

Stdlibs HTMLParser, inget nytt paket: samma val som signatur_html.py.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

#: Taggar vars innehåll aldrig är text för en läsare.
_BORT = frozenset({"script", "style", "head", "title", "template", "noscript", "svg", "math", "object", "embed", "iframe"})
#: Taggar som bryter raden före och efter.
_RAD = frozenset({
    "div", "tr", "li", "ul", "ol", "table", "section", "article", "header", "footer",
    "address", "dt", "dd", "dl", "hr", "pre", "center", "figure", "figcaption",
})
#: Taggar som är ett eget stycke: en tom rad före och efter.
_STYCKE = frozenset({"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"})

#: Blanktecken som HTML slår ihop, och de osynliga tecken nyhetsbrev fyller
#: förhandsraden med (nollbredd, mjukt bindestreck).
_BLANK = re.compile(r"[ \t\r\n\f\v\xa0\u200b\u200c\u200d\u2060\ufeff\u034f\xad]+")

#: Så ser en text ut som är HTML fast delen säger "text/plain" (ärendesystem
#: gör så): en blocktagg som öppnas, eller dokumentets början.
_SER_UT_SOM_HTML = re.compile(
    r"<(?:!doctype\s+html|html[\s>]|body[\s>]|(?:div|p|table|span|br)(?:\s[^<>]*)?/?>)", re.IGNORECASE
)
_SLUTTAGG = re.compile(r"</(?:div|p|table|span|html|body|td|a)\s*>", re.IGNORECASE)


class _Lasare(HTMLParser):
    """Bygger texten rad för rad. En blocktagg ser till att nästa text börjar
    på ny rad, ett stycke att det står en tom rad före; två block i följd ger
    alltså en radbrytning, inte två. `<br>` är alltid en egen radbrytning, så
    att `<div><br></div>` blir den tomma rad avsändaren skrev."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ut: list[str] = []
        self._tyst = 0
        self._radslut = 0  # antal radbrytningar sist i texten
        self._lank: list[tuple[str, int]] = []

    def _skriv(self, text: str) -> None:
        if self._radslut or not self.ut:
            text = text.lstrip(" ")
        if text:
            self.ut.append(text)
            self._radslut = 0

    def _bryt(self, minst: int) -> None:
        if not self.ut:
            return
        while self._radslut < minst:
            self.ut.append("\n")
            self._radslut += 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BORT:
            self._tyst += 1
        elif self._tyst:
            return
        elif tag == "br":
            if self.ut:
                self.ut.append("\n")
                self._radslut += 1
        elif tag in _STYCKE:
            self._bryt(2)
        elif tag in _RAD:
            self._bryt(1)
        elif tag in ("td", "th"):
            self._skriv(" ")
        elif tag == "a":
            href = next((v or "" for k, v in attrs if k == "href"), "").strip()
            self._lank.append((href, len(self.ut)))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in _BORT:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in _BORT:
            self._tyst = max(0, self._tyst - 1)
        elif self._tyst:
            return
        elif tag in _STYCKE:
            self._bryt(2)
        elif tag in _RAD:
            self._bryt(1)
        elif tag == "a" and self._lank:
            href, start = self._lank.pop()
            synligt = "".join(self.ut[start:]).strip()
            # Adressen följer med när länktexten inte redan säger den: "Boka
            # här" utan adress hade inte gått att följa i konversationen.
            if synligt and href.lower().startswith(("http://", "https://")):
                vard = urlsplit(href).netloc.lower().removeprefix("www.")
                if vard and vard not in synligt.lower():
                    self._skriv(f" ({href})")

    def handle_data(self, data: str) -> None:
        if not self._tyst:
            self._skriv(_BLANK.sub(" ", data))


def html_till_text(html: str) -> str:
    """HTML-delen som läsbar text: en rad per rad, högst en tom rad i följd."""
    lasare = _Lasare()
    try:
        lasare.feed(html or "")
        lasare.close()
    except Exception:  # noqa: BLE001 — trasig HTML: det som hann läsas är bättre än taggarna
        pass
    rader = [" ".join(rad.split()) for rad in "".join(lasare.ut).split("\n")]
    ut: list[str] = []
    for rad in rader:
        if not rad and (not ut or not ut[-1]):
            continue
        ut.append(rad)
    while ut and not ut[-1]:
        ut.pop()
    return "\n".join(ut)


def ser_ut_som_html(text: str) -> bool:
    """Sant när texten är HTML-kod: en öppnad blocktagg OCH en sluttagg. En
    vanlig text med `<namn@bolag.se>` eller ett ensamt `<` är det inte."""
    return bool(text) and bool(_SER_UT_SOM_HTML.search(text)) and bool(_SLUTTAGG.search(text))


def som_text(innehall: str, *, ar_html: bool = False) -> str:
    """Delens text. HTML läses ut, också när delen säger sig vara vanlig text
    men bär HTML-kod; vanlig text lämnas som den står."""
    if ar_html or ser_ut_som_html(innehall):
        return html_till_text(innehall)
    return innehall
