"""Den formaterade signaturen (Inställningar › Mejl › Signatur, Sebbe 2026-12-10).

Kunden skriver signaturen i en editor som i Gmail: fetstil, färg, storlek,
länkar, bilder och filer från datorn. Editorn lämnar HTML, och HTML från en
webbläsare är aldrig betrodd: den här modulen bygger om den ur en tillåtelse-
lista, så att det som når ett mejl bara är taggar, attribut och stilar som
mejlklienter visar och som inte kan köra något.

Två saker kommer ut:

* `sanera(html)`: den rena HTML:en, som läggs i mejlets HTML-del.
* `som_text(ren)`: textversionen. Den köas, granskas och skickas som textdel,
  precis som den fältbyggda signaturens text (signatur.py: bygg_signaturtext).
  `bygg_html` känner igen blocket i den granskade texten och byter det mot
  HTML:en, så att text och HTML aldrig säger olika saker.

Bilderna och filerna som laddas upp lagras hos oss (`signaturfiler`, migration
210) och nås på `/epost/signatur/<id>` på webbens domän. Adressen sparas
relativ i HTML:en och görs absolut med `PUBLIK_BAS_URL` först när mejlet
byggs (`absoluta_adresser`), så att samma signatur fungerar i varje miljö.

Ingen extern beroende: stdlibs HTMLParser räcker för en tillåtelselista, och
ett nytt paket i backenden är en ny sak att hålla uppdaterad.
"""

from __future__ import annotations

import html as _html
import re
from html.parser import HTMLParser

#: Längsta HTML som sparas. En signatur med bild och tio rader är ~2 kB.
MAX_HTML = 20_000

#: Taggar som får stå kvar. Allt annat packas upp (texten behålls).
_TILLATNA = frozenset({"p", "div", "br", "span", "b", "strong", "i", "em", "u", "s", "a", "img", "ul", "ol", "li", "hr"})
#: Taggar vars innehåll aldrig ska synas.
_BORT_MED_INNEHALL = frozenset({"script", "style", "head", "title", "iframe", "object", "embed", "svg", "math", "template", "noscript", "textarea", "select", "button"})
_TOMMA = frozenset({"br", "img", "hr"})
_BLOCK = frozenset({"p", "div", "li", "ul", "ol", "hr"})

#: Stilar som mejlklienter visar och som editorn sätter.
_STILAR = frozenset({
    "color", "background-color", "font-size", "font-weight", "font-style", "font-family",
    "text-decoration", "text-align", "line-height", "width", "height", "max-width",
    "margin", "margin-top", "margin-bottom", "vertical-align",
})
_STILNAMN = {"text-decoration-line": "text-decoration"}
_STILVARDE = re.compile(r"^[#a-zA-Z0-9 .,%()'\"\-]{1,120}$")

#: Bildens bredd i pixlar: reglaget i editorn går mellan de här.
MIN_BREDD, MAX_BREDD = 16, 600

#: Våra egna filer, relativt webbens domän (app/epost/signatur/[id]/route.ts).
_EGEN_FIL = re.compile(r"^/epost/signatur/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _ren_href(varde: str) -> str | None:
    v = varde.strip()
    if _EGEN_FIL.match(v):
        return v
    lagre = v.lower()
    if lagre.startswith(("https://", "http://", "mailto:", "tel:")) and not any(c in v for c in "\"<> \n\r\t"):
        return v[:500]
    return None


def _ren_src(varde: str) -> str | None:
    v = varde.strip()
    if _EGEN_FIL.match(v):
        return v
    if v.lower().startswith("https://") and not any(c in v for c in "\"<> \n\r\t"):
        return v[:500]
    return None


def _ren_stil(varde: str) -> str:
    delar: list[str] = []
    for deklaration in varde.split(";"):
        if ":" not in deklaration:
            continue
        namn, _, v = deklaration.partition(":")
        namn = namn.strip().lower()
        # Webbläsarens understrykning (`execCommand` med CSS) heter text-decoration-line;
        # mejlklienterna, Outlook först, läser text-decoration.
        namn = _STILNAMN.get(namn, namn)
        v = v.strip()
        if namn not in _STILAR or not _STILVARDE.match(v):
            continue
        # url(...) och expression(...) släpps aldrig igenom, i någon stil.
        if "(" in v and not re.match(r"^rgba?\([0-9 ,.%]+\)$", v.lower()):
            continue
        delar.append(f"{namn}:{v}")
    return ";".join(delar)


def _bredd(varde: str | None) -> int | None:
    if not varde:
        return None
    m = re.match(r"^\s*(\d{1,4})(?:px)?\s*$", varde)
    if not m:
        return None
    return max(MIN_BREDD, min(MAX_BREDD, int(m.group(1))))


class _Sanerare(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ut: list[str] = []
        self.oppna: list[str] = []
        self.dold = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _BORT_MED_INNEHALL:
            if tag not in _TOMMA:
                self.dold += 1
            return
        if self.dold or tag not in _TILLATNA:
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        delar = [tag]
        stil = _ren_stil(a.get("style", ""))
        if tag == "a":
            href = _ren_href(a.get("href", ""))
            if href:
                delar.append(f'href="{_html.escape(href, quote=True)}"')
        if tag == "img":
            src = _ren_src(a.get("src", ""))
            if not src:
                return
            delar.append(f'src="{_html.escape(src, quote=True)}"')
            delar.append(f'alt="{_html.escape(a.get("alt", "")[:200], quote=True)}"')
            m = re.search(r"(?:^|;)width:(\d+)px", stil)
            bredd = _bredd(a.get("width")) or _bredd(m.group(1) if m else None)
            if bredd:
                delar.append(f'width="{bredd}"')
                # Bredden står både som attribut (Outlook) och som stil (resten).
                stil = ";".join(
                    s for s in stil.split(";") if s and not s.startswith(("width:", "height:", "max-width:"))
                )
                stil = f"{stil};width:{bredd}px;max-width:100%;height:auto".lstrip(";")
            stil = f"{stil};border:0".lstrip(";")
        if stil:
            delar.append(f'style="{_html.escape(stil, quote=True)}"')
        self.ut.append(f"<{' '.join(delar)}>")
        if tag not in _TOMMA:
            self.oppna.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _TOMMA and tag.lower() in _TILLATNA and not self.dold:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _BORT_MED_INNEHALL:
            if self.dold:
                self.dold -= 1
            return
        if self.dold or tag not in _TILLATNA or tag in _TOMMA:
            return
        if tag in self.oppna:
            # Stäng allt som öppnats efter taggen också: trasig nästling rättas.
            while self.oppna:
                t = self.oppna.pop()
                self.ut.append(f"</{t}>")
                if t == tag:
                    break

    def handle_data(self, data: str) -> None:
        if not self.dold:
            self.ut.append(_html.escape(data, quote=False))

    def resultat(self) -> str:
        while self.oppna:
            self.ut.append(f"</{self.oppna.pop()}>")
        return "".join(self.ut)


def sanera(html: str) -> str:
    """Den rena HTML:en ur editorns. Tom sträng när inget användbart finns."""
    s = _Sanerare()
    s.feed((html or "")[: MAX_HTML * 2])
    s.close()
    ren = s.resultat().strip()
    return ren[:MAX_HTML] if len(ren) <= MAX_HTML else ""


class _Textare(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ut: list[str] = []

    def _ny_rad(self) -> None:
        # En blockgräns är en radbrytning, inte två: "<div>A</div><div>B</div>"
        # är två rader, som i editorn. Ett tomt block ("<div><br></div>") ger
        # den tomma raden genom sin <br>.
        if self.ut and not self.ut[-1].endswith("\n"):
            self.ut.append("\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.ut.append("\n")
        elif tag in _BLOCK:
            self._ny_rad()

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK:
            self._ny_rad()

    def handle_data(self, data: str) -> None:
        self.ut.append(" ".join(data.replace(" ", " ").split(" ")))


def som_text(ren: str) -> str:
    """Textversionen av den rena HTML:en: en rad per rad, högst en tom rad i följd.

    Tomma stycken i editorn ("<p><br></p>") blir en tom rad, som en blankrad
    i Gmail. Bilder har ingen text och syns bara i HTML-delen."""
    t = _Textare()
    t.feed(ren or "")
    t.close()
    rader = [" ".join(r.split()) for r in "".join(t.ut).split("\n")]
    ut: list[str] = []
    for rad in rader:
        if not rad and (not ut or not ut[-1]):
            continue
        ut.append(rad)
    while ut and not ut[-1]:
        ut.pop()
    return "\n".join(ut)


_RELATIV = re.compile(r'(src|href)="(/epost/signatur/[0-9a-f-]{36})"')


def absoluta_adresser(ren: str, bas: str) -> str:
    """Våra egna fil- och bildadresser absoluta, för mejlet. Utan bas står de kvar."""
    bas = (bas or "").rstrip("/")
    if not bas:
        return ren
    return _RELATIV.sub(lambda m: f'{m.group(1)}="{_html.escape(bas, quote=True)}{m.group(2)}"', ren)


def filer_i(ren: str) -> list[str]:
    """Id:n för våra egna filer som signaturen använder."""
    return re.findall(r"/epost/signatur/([0-9a-f-]{36})", ren or "")
